# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Fetch Antigravity quota from the CLI, desktop app, or Cloud Code quota API.

First runs ``agy usage --json`` (``agy -p /usage --output-format json`` before agy
1.5.22), which returns every quota group as JSON without a model call. If that
fails, queries the running desktop app's local quota service. The final fallback
reads the OAuth token that the Antigravity CLI stores in the platform
credential store (with its legacy token file as fallback), refreshes it through
Google's token endpoint when stale, then POSTs the internal
``retrieveUserQuotaSummary`` endpoint for the quota summary.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from base64 import b64decode
from binascii import Error as Base64Error
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from loaders import agy_desktop_quota
from loaders.cache_quarantine import quarantine, remove_if_unchanged
from usage_common.cli_lookup import resolve_cli
from usage_common.network import google_auth_reachable
from usage_common.no_browser import no_browser_cli_env
from usage_common.subprocess_utils import hidden_console_kwargs

CACHE_PATH = Path(os.path.expanduser("~/.usage/agy_quota_cache.json"))
AUTH_EXPIRED_PATH = CACHE_PATH.parent / "agy_auth_expired"
NOT_SIGNED_IN_PATH = CACHE_PATH.parent / "agy_not_signed_in"
CLI_SIGNED_OUT_PATH = CACHE_PATH.parent / "agy_cli_signed_out"
CLI_SIGNED_OUT_RECHECK_SECONDS = 6 * 3600
_CLI_LOG_PATH = CACHE_PATH.parent / "agy_usage_cli.log"
BACKGROUND_AGY_LOCK = threading.Lock()


def auth_expired() -> bool:
    return AUTH_EXPIRED_PATH.exists()


def not_signed_in() -> bool:
    return NOT_SIGNED_IN_PATH.exists()


def _mark_auth_expired() -> None:
    with suppress(OSError):
        AUTH_EXPIRED_PATH.parent.mkdir(parents=True, exist_ok=True)
        AUTH_EXPIRED_PATH.touch()


def mark_cli_signed_out(before: str | None) -> None:
    after = _credential_fingerprint()
    if after != before:
        return
    temporary: str | None = None
    try:
        CLI_SIGNED_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=CLI_SIGNED_OUT_PATH.parent,
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = handle.name
            handle.write(json.dumps({"fingerprint": after, "marked_at": time.time()}))
        os.replace(temporary, CLI_SIGNED_OUT_PATH)
        temporary = None
    except OSError:
        return
    finally:
        if temporary is not None and os.path.exists(temporary):
            with suppress(OSError):
                os.unlink(temporary)


def _clear_stale_cli_signed_out() -> None:
    """Clear the signed-out marker once fallback quota proves the credential works."""
    if not CLI_SIGNED_OUT_PATH.exists():
        return
    try:
        marker = json.loads(CLI_SIGNED_OUT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        return
    marked_at = marker.get("marked_at") if isinstance(marker, dict) else None
    if (
        isinstance(marked_at, bool)
        or not isinstance(marked_at, (int, float))
        or not math.isfinite(float(marked_at))
    ):
        return
    if time.time() - float(marked_at) >= CLI_SIGNED_OUT_RECHECK_SECONDS:
        with suppress(OSError):
            CLI_SIGNED_OUT_PATH.unlink(missing_ok=True)


def agy_cli_signed_in(timeout: float) -> bool:
    """Open the gate for a readable credential; bypass cooldown only for a known change."""
    global _cli_retry_after_monotonic
    if not CLI_SIGNED_OUT_PATH.exists():
        return True
    try:
        marker = json.loads(CLI_SIGNED_OUT_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return True
    except OSError:
        # Windows refuses the read while the marker is being replaced; keep the gate shut.
        return False
    except (ValueError, UnicodeError):
        marker = {}
    stored = marker.get("fingerprint") if isinstance(marker, dict) else None
    current = _credential_fingerprint()
    if current is None or current == stored:
        return False
    with suppress(OSError):
        CLI_SIGNED_OUT_PATH.unlink(missing_ok=True)
    if isinstance(stored, str):
        _cli_retry_after_monotonic = 0.0
    return True


# Legacy OAuth token written by older Antigravity CLI versions. Read-only: we
# never write back here (that is the CLI's home and could corrupt its login).
_TOKEN_PATH = Path(os.path.expanduser("~/.gemini/antigravity-cli/antigravity-oauth-token"))
_KEYCHAIN_SERVICE = "gemini"
_KEYCHAIN_ACCOUNT = "antigravity"
_KEYRING_BASE64_PREFIX = "go-keyring-base64:"

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_QUOTA_URL = "https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary"
_MODELS_URL = "https://daily-cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels"
# All endpoints return small JSON objects; cap the read so a broken endpoint
# cannot make us buffer an unbounded response.
_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
# Antigravity's installed-app public client constants (same values quotio ships).
# Plain text on purpose: RFC 8252 installed apps cannot keep a client secret
# confidential, so this is a public client, not a security boundary. It is not
# the user's credential and grants nothing on its own -- the authorization comes
# from the OAuth token already on their machine. Secret scanners flag the
# GOCSPX- prefix here by design; see SECURITY.md. If Google rotates these, the
# token request fails, the probe returns None, and only Antigravity quota
# disappears.
_CLIENT_ID = "1071006060591-tmhssin2h21lcre235vtolojh4g403ep.apps.googleusercontent.com"
_CLIENT_SECRET = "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"

_DEFAULT_RETRY_AFTER_SECONDS = 60.0
_MAX_RETRY_AFTER_SECONDS = 3600.0
_rate_limit_until_monotonic = 0.0
# A failed launch may open a browser sign-in page; don't repeat it every refresh.
_CLI_FAILURE_COOLDOWN_SECONDS = 1800.0
_cli_retry_after_monotonic = 0.0
# agy 1.5.22 added ``agy usage``. Older builds would take ``usage`` as a prompt and
# call the model, so the subcommand is used only after ``agy --version`` confirms it.
_USAGE_SUBCOMMAND_MIN_VERSION = (1, 5, 22)
_usage_subcommand_support: dict[tuple[str, int], bool] = {}
# When each group last appeared in a real API response; in memory only, reset on restart.
_group_seen_at: dict[str, datetime] = {}
_MISSING_GROUP_GRACE_MINUTES = 30
# CLI and fetchAvailableModels reset estimates can differ by ~9 minutes.
_WEEKLY_RESET_MATCH_TOLERANCE_SECONDS = 10 * 60
# Models omit the period; keep known weekly resets weekly near expiry.
# In memory only: after restart, unseen resets use the time heuristic again.
_weekly_reset_times: set[str] = set()
_PERIOD_DURATION_LABELS = {
    "weekly": r"\b(?:week(?:ly)?|7d|(?:7|seven)[ -]day)\b",
    "session": r"\b(?:5h|(?:5|five)[ -]hour)\b",
}


def _user_agent() -> str:
    """Build the Antigravity client identifier for the host platform."""
    return f"antigravity/1.11.3 {platform.system()}/{platform.machine()}"


_USER_AGENT = _user_agent()

# In-memory cache of a refreshed access token so each probe does not re-refresh.
# Holds the access token, its monotonic expiry and the account hash.
_token_cache: dict[str, object] = {}


@dataclass(frozen=True, slots=True)
class AgyQuotaWindow:
    """Remaining quota and its reported reset countdown."""

    remaining_percent: float
    resets_in: str | None
    resets_in_minutes: int | None
    resets_at: str | None = None
    reported_period: str | None = None


@dataclass(frozen=True, slots=True)
class AgyQuotaGroup:
    """Quota windows shared by a named group of Antigravity models."""

    name: str
    models: list[str]
    weekly: AgyQuotaWindow | None
    five_hour: AgyQuotaWindow | None
    weekly_fetched_at: str | None = None
    weekly_resets_at: str | None = None
    unknown_periods: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class AgyQuotaResult:
    """All model groups returned by one quota probe."""

    groups: list[AgyQuotaGroup]
    fetched_at: str
    carried_groups: frozenset[str] = frozenset()
    account: str | None = None


def _clear_auth_markers() -> None:
    for path in (AUTH_EXPIRED_PATH, NOT_SIGNED_IN_PATH):
        with suppress(OSError):
            path.unlink(missing_ok=True)


def _cli_login_status(agy: str, timeout: float) -> bool | None:
    """Return whether ``agy login --status`` sees a signed-in session, or None when unknown."""
    try:
        completed = subprocess.run(
            [agy, "login", "--status"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=min(5.0, timeout),
            stdin=subprocess.DEVNULL,
            env=no_browser_cli_env(agy),
            **hidden_console_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode == 0:
        return True
    if completed.returncode == 1:
        output = f"{completed.stdout or ''}\n{completed.stderr or ''}".lower()
        if "not signed in" in output:
            return False
    return None


def _record_login_status(timeout: float) -> None:
    agy = find_agy()
    if agy is None:
        return
    status = _cli_login_status(agy, timeout)
    if status is False:
        with suppress(OSError):
            NOT_SIGNED_IN_PATH.parent.mkdir(parents=True, exist_ok=True)
            NOT_SIGNED_IN_PATH.touch()
    elif status is True:
        with suppress(OSError):
            NOT_SIGNED_IN_PATH.unlink(missing_ok=True)


def probe_quota(timeout_seconds: float = 15) -> AgyQuotaResult | None:
    """Try the Antigravity CLI, desktop app, then the Cloud Code API."""
    if timeout_seconds <= 0:
        return None
    result = _probe_via_cli(timeout_seconds)
    if result is not None:
        _clear_auth_markers()
        return result
    for response in agy_desktop_quota.iter_quota_responses(timeout_seconds):
        desktop_groups = _extract_groups(response)
        if (
            desktop_groups
            and (result := _build_result(desktop_groups, require_reported_quota=True)) is not None
        ):
            _clear_auth_markers()
            return result
    access_token, account = _resolve_access_token(timeout_seconds)
    if access_token is None:
        _record_login_status(timeout_seconds)
        return None
    raw = _post_json(_QUOTA_URL, access_token, {}, timeout_seconds)
    if raw is None:
        _record_login_status(timeout_seconds)
        return None
    groups_raw = _extract_groups(raw)
    if not groups_raw:
        _record_login_status(timeout_seconds)
        return None
    models_raw = None
    if not _has_usable_gemini_bucket(groups_raw):
        models_raw = _post_json(_MODELS_URL, access_token, {}, timeout_seconds)
    result = _build_result(groups_raw, models_raw)
    if result is not None:
        _clear_auth_markers()
        _clear_stale_cli_signed_out()
        return replace(result, account=account)
    _record_login_status(timeout_seconds)
    return result


def _probe_via_cli(timeout: float) -> AgyQuotaResult | None:
    """Read all quota windows from ``agy usage`` JSON.

    Neither ``agy usage`` nor the older ``agy -p /usage`` makes a model call, and the
    subcommand skips the folder-trust prompt. ``--log-file`` reuses one file instead of
    leaving a new log in the CLI's log directory on every probe.
    """
    global _cli_retry_after_monotonic
    agy = find_agy()
    if agy is None:
        return None
    if not BACKGROUND_AGY_LOCK.acquire(blocking=False):
        return None
    try:
        if not agy_cli_signed_in(timeout) or time.monotonic() < _cli_retry_after_monotonic:
            return None
        # Offline, the CLI would open a browser sign-in page.
        if not google_auth_reachable():
            return None
        token = _read_stored_token()
        before = _token_fingerprint(token)
        account = _credential_account(token)
        log_offset = 0
        with suppress(OSError):
            log_offset = _CLI_LOG_PATH.stat().st_size
        result = _run_usage_command(agy, timeout, before, _supports_usage_subcommand(agy))
        if result is None:
            with suppress(OSError):
                with _CLI_LOG_PATH.open("rb") as log:
                    size = log.seek(0, os.SEEK_END)
                    start = log_offset if size >= log_offset else 0
                    log.seek(max(start, size - 65536))
                    tail = log.read()
                if (
                    b"Print mode: not authenticated" in tail
                    or b"triggering interactive OAuth" in tail
                ):
                    mark_cli_signed_out(before)
        _cli_retry_after_monotonic = (
            0.0 if result is not None else time.monotonic() + _CLI_FAILURE_COOLDOWN_SECONDS
        )
        return replace(result, account=account) if result is not None else None
    finally:
        BACKGROUND_AGY_LOCK.release()


def _supports_usage_subcommand(agy: str) -> bool:
    """Whether this agy build has the ``usage`` subcommand, cached per executable."""
    try:
        key = (agy, os.stat(agy).st_mtime_ns)
    except OSError:
        return False
    cached = _usage_subcommand_support.get(key)
    if cached is not None:
        return cached
    try:
        completed = subprocess.run(
            [agy, "--version"],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            stdin=subprocess.DEVNULL,
            env=no_browser_cli_env(agy),
            **hidden_console_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if completed.returncode != 0:
        return False
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", completed.stdout or "")
    if match is None:
        return False
    version = tuple(int(part) for part in match.groups())
    supported = version >= _USAGE_SUBCOMMAND_MIN_VERSION
    _usage_subcommand_support[key] = supported
    return supported


def _run_usage_command(
    agy: str, timeout: float, before: str | None, subcommand: bool = False
) -> AgyQuotaResult | None:
    # --log-file is a global flag: it must come before the subcommand.
    command = (
        [agy, "--log-file", str(_CLI_LOG_PATH), "usage", "--json"]
        if subcommand
        else [agy, "-p", "/usage", "--output-format", "json", "--log-file", str(_CLI_LOG_PATH)]
    )
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env=no_browser_cli_env(agy),
            **hidden_console_kwargs(),
        )
    except subprocess.TimeoutExpired as exc:
        if "Authentication required" in str(exc.stdout) or "Authentication required" in str(
            exc.stderr
        ):
            mark_cli_signed_out(before)
        return None
    except (OSError, subprocess.SubprocessError):
        return None
    if "Authentication required" in str(completed.stdout) or "Authentication required" in str(
        getattr(completed, "stderr", "")
    ):
        mark_cli_signed_out(before)
        return None
    if completed.returncode != 0:
        return None
    try:
        payload = json.loads(completed.stdout)
    except ValueError:
        return None
    command_info = payload.get("command") if isinstance(payload, dict) else None
    groups_raw = _extract_groups(
        command_info.get("data") if isinstance(command_info, dict) else None
    )
    if not groups_raw:
        return None
    return _build_result(groups_raw, require_reported_quota=True)


def find_agy() -> str | None:
    """Find the Antigravity CLI in PATH or common user installation paths."""
    return resolve_cli(
        "agy",
        (
            "~/.local/bin/agy",
            "/opt/homebrew/bin/agy",
            "/usr/local/bin/agy",
            "~/AppData/Local/agy/bin/agy.exe",
        ),
    )


def load_quota(max_age_minutes: float = 5) -> AgyQuotaResult | None:
    """Return fresh cached quota, otherwise probe and preserve stale fallback."""
    cached = _read_cache()
    if cached is not None and _is_fresh(cached, max_age_minutes):
        return cached
    if time.monotonic() < _rate_limit_until_monotonic:
        return cached

    probed = probe_quota()
    if probed is None:
        return cached
    if cached is not None:
        if cached.account is None or probed.account is None:
            # Missing groups can carry a weekly window too.
            cached = replace(
                cached,
                groups=[
                    replace(group, weekly=None, weekly_fetched_at=None, weekly_resets_at=None)
                    for group in cached.groups
                ],
            )
        elif cached.account != probed.account:
            cached = None
    probed = _carry_missing_weekly(probed, cached)
    probed = _carry_missing_groups(probed, cached)
    _write_cache(probed)
    return probed


def _matches_cached_weekly_reset(
    five_hour: AgyQuotaWindow | None,
    probed_at: datetime,
    cached_resets_at: datetime | None,
) -> bool:
    if (
        five_hour is None
        or five_hour.resets_in_minutes is None
        or five_hour.remaining_percent >= 100.0
        or cached_resets_at is None
    ):
        return False
    if cached_resets_at <= probed_at and five_hour.resets_in_minutes <= 0:
        return False
    five_hour_resets_at = probed_at + timedelta(minutes=five_hour.resets_in_minutes)
    return (
        abs((five_hour_resets_at - cached_resets_at).total_seconds())
        <= _WEEKLY_RESET_MATCH_TOLERANCE_SECONDS
    )


def _carry_missing_weekly(probed: AgyQuotaResult, cached: AgyQuotaResult | None) -> AgyQuotaResult:
    """Retain a missing weekly window until its cached reset, without refreshing its age."""
    if cached is None:
        return probed
    cached_at = _parse_timestamp(cached.fetched_at)
    probed_at = _parse_timestamp(probed.fetched_at)
    if cached_at is None or probed_at is None:
        return probed
    previous = {group.name: group for group in cached.groups}
    groups = []
    for group in probed.groups:
        old = previous.get(group.name)
        window = old.weekly if old is not None else None
        if (
            group.weekly is None
            and "weekly" not in group.unknown_periods
            and old is not None
            and window is not None
            and window.resets_in_minutes is not None
        ):
            resets_at = (
                _parse_timestamp(absolute_reset)
                if (absolute_reset := old.weekly_resets_at or window.resets_at) is not None
                else cached_at + timedelta(minutes=window.resets_in_minutes)
            )
            if _matches_cached_weekly_reset(group.five_hour, probed_at, resets_at):
                group = replace(
                    group,
                    weekly=group.five_hour,
                    five_hour=None,
                    weekly_fetched_at=None,
                    weekly_resets_at=None,
                )
            elif resets_at is not None and resets_at > probed_at:
                minutes = max(0, math.ceil((resets_at - probed_at).total_seconds() / 60))
                group = replace(
                    group,
                    weekly=replace(
                        window, resets_in_minutes=minutes, resets_in=_format_resets_in(minutes)
                    ),
                    weekly_fetched_at=old.weekly_fetched_at or cached.fetched_at,
                    weekly_resets_at=resets_at.isoformat(),
                )
        groups.append(group)
    return replace(probed, groups=groups)


def _age_window(window: AgyQuotaWindow | None, elapsed: int) -> AgyQuotaWindow | None:
    if window is None or window.resets_in_minutes is None or elapsed == 0:
        return window
    minutes = max(0, window.resets_in_minutes - elapsed)
    return replace(window, resets_in_minutes=minutes, resets_in=_format_resets_in(minutes))


def _carry_missing_groups(probed: AgyQuotaResult, cached: AgyQuotaResult | None) -> AgyQuotaResult:
    """Keep a group the API skipped this once, so the group toggle has something to show.

    Carry groups seen within the grace window unless their models now belong to
    groups in the latest response.
    """
    now = datetime.now(UTC)
    for group in probed.groups:
        _group_seen_at[group.name] = now
    if cached is None:
        return probed
    names = {group.name for group in probed.groups}
    current_models = {model for group in probed.groups for model in group.models}
    grace = timedelta(minutes=_MISSING_GROUP_GRACE_MINUTES)
    missing = [
        group
        for group in cached.groups
        if group.name not in names
        and group.name in _group_seen_at
        and now - _group_seen_at[group.name] <= grace
        and (not group.models or not current_models.issuperset(group.models))
    ]
    if not missing:
        return probed
    cached_at = _parse_timestamp(cached.fetched_at)
    probed_at = _parse_timestamp(probed.fetched_at)
    elapsed = (
        max(0, int((probed_at - cached_at).total_seconds() // 60))
        if cached_at is not None and probed_at is not None
        else 0
    )

    missing = [
        replace(
            group,
            weekly=_age_window(group.weekly, elapsed),
            five_hour=_age_window(group.five_hour, elapsed),
        )
        for group in missing
    ]
    order = {group.name: index for index, group in enumerate(cached.groups)}
    groups = sorted([*probed.groups, *missing], key=lambda group: order.get(group.name, 0))
    return replace(probed, groups=groups, carried_groups=frozenset(group.name for group in missing))


def _read_stored_token() -> dict[str, Any] | None:
    token_data: object = None
    if sys.platform == "darwin":
        token_data = _read_macos_credential()
    if not _has_usable_token(token_data):
        token_data = _read_token_file()
    if not _has_usable_token(token_data) and sys.platform == "win32":
        token_data = _read_windows_credential()
    token = token_data.get("token") if isinstance(token_data, dict) else None
    return token if isinstance(token, dict) else None


def _token_fingerprint(token: dict[str, Any] | None) -> str | None:
    if token is None:
        return None
    return hashlib.sha256(json.dumps(token, sort_keys=True).encode()).hexdigest()


def _credential_fingerprint() -> str | None:
    """Hash only the stored credential, without resolving or refreshing a token."""
    return _token_fingerprint(_read_stored_token())


def _credential_account(token: dict[str, Any] | None) -> str | None:
    """Identify the account using the stored refresh token across access token renewals."""
    refresh_token = token.get("refresh_token") if token is not None else None
    if isinstance(refresh_token, str) and refresh_token:
        return hashlib.sha256(refresh_token.encode(errors="surrogatepass")).hexdigest()[:16]
    return None


def _resolve_access_token(timeout: float) -> tuple[str | None, str | None]:
    """Return the usable access token and its account hash.

    Prefer a refreshed token still held in memory, then the on-disk token if its
    expiry is comfortably in the future, otherwise refresh via the token
    endpoint. Falls back to the on-disk access token (possibly expired) only if there
    is no refresh token, so a 401 surfaces naturally.
    """
    token = _read_stored_token()
    account = _credential_account(token)
    cached = _token_cache.copy()
    cached_token = cached.get("access_token")
    cached_expiry = cached.get("expires_monotonic")
    cached_account = cached.get("account")
    if (
        isinstance(cached_token, str)
        and isinstance(cached_expiry, (int, float))
        and time.monotonic() < float(cached_expiry) - 60
        and (token is None or account == cached_account)
    ):
        return cached_token, cached_account if isinstance(cached_account, str) else None

    if token is None:
        return None, None
    access_token = token.get("access_token")
    access_token = access_token if isinstance(access_token, str) else None
    expiry = token.get("expiry")
    if access_token is not None and isinstance(expiry, str) and _seconds_until(expiry) > 60:
        return access_token, account

    refresh_token = token.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        return access_token, account
    refreshed = _refresh_token(refresh_token, timeout)
    if refreshed is None:
        # The stored token is stale: sending it would earn a 401 and report a sign-out
        # even when the token endpoint is only briefly unavailable.
        return None, account
    new_token, expires_in = refreshed
    _token_cache.update(
        account=account,
        access_token=new_token,
        expires_monotonic=time.monotonic() + float(expires_in),
    )
    return new_token, account


def _read_token_file() -> object:
    """Read and parse the Antigravity OAuth token file (never writes back)."""
    try:
        with _TOKEN_PATH.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def _read_macos_credential() -> object:
    """Read the current Antigravity OAuth credential from macOS Keychain."""
    if sys.platform != "darwin":
        return None
    try:
        completed = subprocess.run(
            [
                "security",
                "find-generic-password",
                "-a",
                _KEYCHAIN_ACCOUNT,
                "-s",
                _KEYCHAIN_SERVICE,
                "-w",
            ],
            check=False,
            capture_output=True,
            timeout=5,
            stdin=subprocess.DEVNULL,
            **hidden_console_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return _parse_keyring_secret(completed.stdout)


def _parse_keyring_secret(secret: bytes) -> object:
    """Parse JSON stored directly or through go-keyring's Base64 wrapper."""
    prefix = _KEYRING_BASE64_PREFIX.encode("ascii")
    payload = secret.strip()
    if payload.startswith(prefix):
        try:
            payload = b64decode(payload[len(prefix) :], validate=True)
        except (Base64Error, ValueError):
            return None
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None


def _has_usable_token(token_data: object) -> bool:
    """Return whether a token payload has the fields needed to resolve access."""
    if not isinstance(token_data, dict):
        return False
    token = token_data.get("token")
    if not isinstance(token, dict):
        return False
    access_token = token.get("access_token")
    expiry = token.get("expiry")
    return (
        isinstance(access_token, str)
        and bool(access_token)
        and isinstance(expiry, str)
        and _parse_timestamp(expiry) is not None
    )


def _windows_ctypes() -> tuple[Any, Any]:
    """Lazily import Windows-only ctypes helpers so this module stays portable."""
    import ctypes
    from ctypes import wintypes

    return ctypes, wintypes


def _read_windows_credential() -> object:
    """Read the Antigravity OAuth credential from Windows Credential Manager.

    Read-only: we never write back to Credential Manager (that is the CLI's
    home and changing it would risk corrupting its login).
    """
    if sys.platform != "win32":
        return None

    ctypes, wintypes = _windows_ctypes()

    class _Credential(ctypes.Structure):  # type: ignore[name-defined, misc]
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(wintypes.BYTE)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", wintypes.LPVOID),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    credential = ctypes.POINTER(_Credential)()
    cred_read = ctypes.windll.advapi32.CredReadW
    cred_read.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.POINTER(_Credential)),
    ]
    cred_read.restype = wintypes.BOOL
    if not cred_read("gemini:antigravity", 1, 0, ctypes.byref(credential)):
        return None
    try:
        size = credential.contents.CredentialBlobSize
        blob = ctypes.string_at(credential.contents.CredentialBlob, size)
    finally:
        ctypes.windll.advapi32.CredFree(credential)
    return _parse_windows_credential_blob(blob)


def _parse_windows_credential_blob(blob: bytes) -> object:
    """Parse a CredentialBlob, normally UTF-16LE JSON written by the CLI."""
    parsed = _parse_keyring_secret(blob)
    if parsed is not None:
        return parsed
    for encoding in ("utf-16-le", "utf-8"):
        try:
            return json.loads(blob.decode(encoding).lstrip("\ufeff").rstrip("\x00"))
        except (UnicodeDecodeError, ValueError):
            continue
    return None


def _refresh_token(refresh_token: str, timeout: float) -> tuple[str, int] | None:
    """Exchange a refresh token for a fresh access token via the token endpoint."""
    body = urllib.parse.urlencode(
        {
            "client_id": _CLIENT_ID,
            "client_secret": _CLIENT_SECRET,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    request = Request(
        _TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise ValueError("token response exceeds the size limit")
        payload = json.loads(raw)
    except HTTPError as exc:
        _handle_http_error(exc)
        if exc.code == 401:
            _mark_auth_expired()
        elif exc.code == 400:
            try:
                raw_error = exc.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw_error) <= _MAX_RESPONSE_BYTES:
                    error_payload = json.loads(raw_error)
                    if (
                        isinstance(error_payload, dict)
                        and error_payload.get("error") == "invalid_grant"
                    ):
                        _mark_auth_expired()
            except (OSError, ValueError, HTTPException):
                pass
        return None
    except (URLError, OSError, ValueError, HTTPException):
        return None
    if not isinstance(payload, dict):
        return None
    access_token = payload.get("access_token")
    expires_in = payload.get("expires_in")
    if not isinstance(access_token, str) or isinstance(expires_in, bool):
        return None
    if not isinstance(expires_in, (int, float)):
        return None
    return access_token, int(expires_in)


def _post_json(url: str, access_token: str, body: dict[str, object], timeout: float) -> object:
    """POST a JSON body with the bearer token; return parsed JSON or None on failure."""
    request = Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "User-Agent": _USER_AGENT,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise ValueError("quota response exceeds the size limit")
        return json.loads(raw)
    except HTTPError as exc:
        _handle_http_error(exc)
        if exc.code == 401:
            _token_cache.clear()
            _mark_auth_expired()
        return None
    except (URLError, OSError, ValueError, HTTPException):
        return None


def _handle_http_error(exc: HTTPError) -> None:
    """Start a bounded in-memory backoff after an HTTP 429 response."""
    if exc.code != 429:
        return
    retry_after = exc.headers.get("Retry-After") if exc.headers is not None else None
    _set_rate_limit_backoff(retry_after)


def _set_rate_limit_backoff(retry_after: str | None) -> None:
    global _rate_limit_until_monotonic

    _rate_limit_until_monotonic = time.monotonic() + _parse_retry_after(retry_after)


def _parse_retry_after(retry_after: str | None) -> float:
    """Convert Retry-After seconds or an HTTP-date to a bounded delay."""
    delay = _DEFAULT_RETRY_AFTER_SECONDS
    if isinstance(retry_after, str):
        value = retry_after.strip()
        if value.isdigit():
            with suppress(ValueError, OverflowError):
                delay = float(value)
        elif value:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=UTC)
                delay = (retry_at.astimezone(UTC) - datetime.now(UTC)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                pass
    return max(0.0, min(delay, _MAX_RETRY_AFTER_SECONDS))


def _extract_groups(raw: object) -> list[dict[str, object]] | None:
    """Pull the groups array from any of its three known nesting locations."""
    if not isinstance(raw, dict):
        return None
    direct = raw.get("groups")
    if isinstance(direct, list):
        return [group for group in direct if isinstance(group, dict)]
    for wrapper_key in ("response", "summary"):
        wrapper = raw.get(wrapper_key)
        if isinstance(wrapper, dict):
            inner = wrapper.get("groups")
            if isinstance(inner, list):
                return [group for group in inner if isinstance(group, dict)]
    return None


def _has_usable_gemini_bucket(groups: list[dict[str, object]]) -> bool:
    for group in groups:
        buckets = group.get("buckets")
        if _group_id(group) != "gemini" or not isinstance(buckets, list):
            continue
        if any(
            isinstance(bucket, dict)
            and not _bucket_disabled(bucket)
            and _bucket_period(_bucket_label(bucket)) is not None
            and _bucket_to_window(bucket) is not None
            for bucket in buckets
        ):
            return True
    return False


def _build_result(
    groups_raw: list[dict[str, object]],
    models_raw: object = None,
    *,
    require_reported_quota: bool = False,
) -> AgyQuotaResult | None:
    """Classify buckets into the Gemini / Claude-GPT groups UI expects."""
    windows: dict[str, dict[str, AgyQuotaWindow | None]] = {}
    group_models: dict[str, list[str]] = {}
    for group in groups_raw:
        group_id = _group_id(group)
        if group_id is None:
            continue
        buckets = group.get("buckets")
        if not isinstance(buckets, list):
            continue
        description = _coerce_str(group.get("description")) or ""
        prefix, _, model_list = description.partition(":")
        if prefix == "Models within this group":
            models = [model for part in model_list.split(",") if (model := part.strip())]
            if models:
                group_models.setdefault(group_id, models)
        slot = windows.setdefault(group_id, {})
        for bucket in buckets:
            if not isinstance(bucket, dict) or _bucket_disabled(bucket):
                continue
            label = _bucket_label(bucket)
            period = _bucket_period(label)
            if period is None or slot.get(period) is not None:
                continue
            window = _bucket_to_window(bucket)
            if (
                window is not None
                and window.resets_at
                and re.search(_PERIOD_DURATION_LABELS[period], label)
            ):
                window = replace(window, reported_period=period)
            slot[period] = window
    if require_reported_quota and not any(
        window is not None and (group_id != "argon" or period == "weekly")
        for group_id, slot in windows.items()
        for period, window in slot.items()
    ):
        return None
    windows = {group_id: slot for group_id, slot in windows.items() if slot}
    result_groups = _assemble_groups(windows, group_models)
    if not _has_usable_gemini_bucket(groups_raw):
        gemini = _gemini_group_from_models(models_raw)
        if gemini is not None:
            result_groups = [
                gemini,
                *(group for group in result_groups if group.name != gemini.name),
            ]
    if not result_groups:
        return None
    return AgyQuotaResult(groups=result_groups, fetched_at=datetime.now(UTC).isoformat())


def _gemini_group_from_models(raw: object) -> AgyQuotaGroup | None:
    """Use the lowest reported Gemini fraction and classify its reset window."""
    models = raw.get("models") if isinstance(raw, dict) else None
    if not isinstance(models, dict):
        return None
    candidates: list[tuple[float, dict[str, object]]] = []
    for model_id, model in models.items():
        # Argon has its own quota group, see _group_id.
        if (
            not isinstance(model_id, str)
            or not model_id.startswith("gemini-")
            or "argon" in model_id
        ):
            continue
        info = model.get("quotaInfo") if isinstance(model, dict) else None
        if not isinstance(info, dict):
            continue
        fraction = _coerce_float(info.get("remainingFraction"))
        reset = _bucket_reset_time(info)
        if fraction is not None and reset is not None and _parse_timestamp(reset) is not None:
            candidates.append((fraction, info))
    if not candidates:
        return None
    _, bucket = min(candidates, key=lambda candidate: candidate[0])
    window = _bucket_to_window(bucket)
    reset = _bucket_reset_time(bucket)
    assert reset is not None
    _weekly_reset_times.difference_update(
        [seen for seen in _weekly_reset_times if _seconds_until(seen) <= 0]
    )
    session = reset not in _weekly_reset_times and _seconds_until(reset) <= 5 * 3600 + 5 * 60
    # A full bucket's reset time slides with every response, so only a spent one is remembered.
    if not session and window is not None and window.remaining_percent < 100.0:
        _weekly_reset_times.add(reset)
    template = _assemble_groups({"gemini": {}})[0]
    return AgyQuotaGroup(
        name=template.name,
        models=template.models,
        weekly=None if session else window,
        five_hour=window if session else None,
    )


def _assemble_groups(
    windows: dict[str, dict[str, AgyQuotaWindow | None]],
    group_models: dict[str, list[str]] | None = None,
) -> list[AgyQuotaGroup]:
    """Lay out UI groups in fixed order; Argon has no five-hour window."""
    group_models = group_models or {}
    full = AgyQuotaWindow(100.0, None, None)
    layout = (
        ("gemini", "GEMINI MODELS", ["Gemini Flash", "Gemini Pro"]),
        ("claude-gpt", "CLAUDE AND GPT MODELS", ["Claude Opus", "Claude Sonnet"]),
        ("argon", "GEMINI 4 ARGON", ["Gemini 4 Argon"]),
    )
    groups: list[AgyQuotaGroup] = []
    for group_id, name, models in layout:
        slot = windows.get(group_id)
        if slot is None:
            continue
        # A missing window counts as unused only next to one with a real reading.
        unreadable = bool(slot) and all(window is None for window in slot.values())
        periods = ("weekly",) if group_id == "argon" else ("weekly", "session")
        missing = [period for period in periods if period not in slot] if unreadable else []
        default = None if unreadable else full
        groups.append(
            AgyQuotaGroup(
                name=name,
                # Keep the generic names too: the ledger matches every word of a name inside
                # a session's model id, and "Claude Sonnet 5.5" or "Orchestrator (Carbon)"
                # never match "claude-sonnet-5-5" or "gemini-pro-orchestrator".
                models=list(dict.fromkeys([*group_models.get(group_id, []), *models])),
                weekly=slot.get("weekly", default),
                five_hour=None if group_id == "argon" else slot.get("session", default),
                unknown_periods=frozenset(
                    [*missing, *(period for period, window in slot.items() if window is None)]
                ),
            )
        )
    return groups


def _group_id(group: dict[str, object]) -> str | None:
    name = _coerce_str(group.get("displayName")) or _coerce_str(group.get("name"))
    if name is None:
        return None
    lower = name.lower()
    if "argon" in lower:
        return "argon"
    if "gemini" in lower:
        return "gemini"
    if "claude" in lower or "gpt" in lower:
        return "claude-gpt"
    return None


def _bucket_label(bucket: dict[str, object]) -> str:
    return " ".join(
        [
            _coerce_str(bucket.get("bucketId")) or "",
            _coerce_str(bucket.get("id")) or "",
            _coerce_str(bucket.get("displayName")) or "",
            _coerce_str(bucket.get("name")) or "",
            _coerce_str(bucket.get("window")) or "",
        ]
    ).lower()


def _bucket_period(label: str) -> str | None:
    if "week" in label or "7d" in label or "seven" in label:
        return "weekly"
    if "session" in label or "5" in label or "hour" in label:
        return "session"
    return None


def _bucket_disabled(bucket: dict[str, object]) -> bool:
    value = bucket.get("disabled")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value != 0
    text = _coerce_str(value)
    return text is not None and text.lower() in {"true", "1"}


def _bucket_to_window(bucket: dict[str, object]) -> AgyQuotaWindow | None:
    fraction = _remaining_fraction(bucket)
    if fraction is None or not math.isfinite(fraction):
        return None
    remaining = max(0.0, min(1.0, fraction)) * 100.0
    reset_time = _bucket_reset_time(bucket)
    if remaining >= 100.0 and reset_time is None:
        return AgyQuotaWindow(100.0, None, None)
    if reset_time is None:
        return AgyQuotaWindow(remaining, None, None)
    minutes = _minutes_until(reset_time)
    if minutes is None:
        return AgyQuotaWindow(remaining, None, None)
    minutes = max(0, minutes)
    return AgyQuotaWindow(remaining, _format_resets_in(minutes), minutes, resets_at=reset_time)


def _remaining_fraction(bucket: dict[str, object]) -> float | None:
    """Read remainingFraction across its three shapes (flat, nested, or case-tagged)."""
    for key in ("remainingFraction", "remaining_fraction"):
        value = _coerce_float(bucket.get(key))
        if value is not None:
            return value
    remaining = bucket.get("remaining")
    if not isinstance(remaining, dict):
        return None
    for key in ("remainingFraction", "remaining_fraction"):
        value = _coerce_float(remaining.get(key))
        if value is not None:
            return value
    if _coerce_str(remaining.get("case")) == "remainingFraction":
        return _coerce_float(remaining.get("value"))
    return None


def _bucket_reset_time(bucket: dict[str, object]) -> str | None:
    for key in ("resetTime", "reset_time", "resetAt", "reset_at"):
        value = _coerce_str(bucket.get(key))
        # agy reports an unset reset time as the Unix epoch.
        if value and not value.startswith("1970-01-01"):
            return value
    return None


def _seconds_until(expiry: str) -> float:
    parsed = _parse_timestamp(expiry)
    if parsed is None:
        return -1.0
    return (parsed - datetime.now(UTC)).total_seconds()


def _minutes_until(reset_time: str) -> int | None:
    parsed = _parse_timestamp(reset_time)
    if parsed is None:
        return None
    delta_seconds = (parsed - datetime.now(UTC)).total_seconds()
    return int(delta_seconds // 60)


def _format_resets_in(minutes: int) -> str:
    if minutes >= 60:
        return f"{minutes // 60}h {minutes % 60}m"
    return f"{minutes}m"


def _coerce_str(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _coerce_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _is_fresh(result: AgyQuotaResult, max_age_minutes: float) -> bool:
    if max_age_minutes < 0:
        return False
    fetched_at = _parse_timestamp(result.fetched_at)
    if fetched_at is None:
        return False
    age = datetime.now(UTC) - fetched_at
    # A timestamp from the future means the clock was set back since the write.
    return timedelta(minutes=-1) <= age <= timedelta(minutes=max_age_minutes)


def _parse_timestamp(value: str) -> datetime | None:
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return None
    return timestamp.astimezone(UTC)


def _read_cache() -> AgyQuotaResult | None:
    try:
        raw = CACHE_PATH.read_bytes()
        payload: object = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        quarantine(
            CACHE_PATH,
            "decode-error" if isinstance(exc, UnicodeDecodeError) else "json-error",
            expected_bytes=raw,
        )
        remove_if_unchanged(CACHE_PATH, raw)
        return None
    except OSError:
        return None
    result = _result_from_payload(payload)
    if result is None:
        return None
    fetched_at = _parse_timestamp(result.fetched_at)
    assert fetched_at is not None
    now = datetime.now(UTC)

    def weekly_expired(group: AgyQuotaGroup) -> bool:
        absolute = group.weekly_resets_at or (group.weekly.resets_at if group.weekly else None)
        if absolute is not None:
            resets_at = _parse_timestamp(absolute)
            if resets_at is not None:
                return resets_at <= now
        return (
            group.weekly is not None
            and group.weekly.resets_in_minutes is not None
            and fetched_at + timedelta(minutes=group.weekly.resets_in_minutes) <= now
        )

    groups = [
        replace(group, weekly=None, weekly_fetched_at=None, weekly_resets_at=None)
        if group.weekly_fetched_at is not None and weekly_expired(group)
        else group
        for group in result.groups
    ]
    return replace(result, groups=groups)


def _write_cache(result: AgyQuotaResult) -> None:
    temporary_path: str | None = None
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_path = tempfile.mkstemp(dir=CACHE_PATH.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as cache_file:
            json.dump(_result_to_payload(result), cache_file, ensure_ascii=False)
        os.replace(temporary_path, CACHE_PATH)
        temporary_path = None
    except OSError:
        return
    finally:
        if temporary_path is not None:
            with suppress(OSError):
                os.unlink(temporary_path)


def _result_to_payload(result: AgyQuotaResult) -> dict[str, object]:
    return {
        "fetched_at": result.fetched_at,
        **({"account": result.account} if result.account is not None else {}),
        **({"carried_groups": sorted(result.carried_groups)} if result.carried_groups else {}),
        "groups": [
            {
                "name": group.name,
                "models": group.models,
                "weekly": _window_to_payload(group.weekly),
                "five_hour": _window_to_payload(group.five_hour),
                **(
                    {"weekly_fetched_at": group.weekly_fetched_at}
                    if group.weekly_fetched_at
                    else {}
                ),
                **({"weekly_resets_at": group.weekly_resets_at} if group.weekly_resets_at else {}),
                **(
                    {"unknown_periods": sorted(group.unknown_periods)}
                    if group.unknown_periods
                    else {}
                ),
            }
            for group in result.groups
        ],
    }


def _window_to_payload(
    window: AgyQuotaWindow | None,
) -> dict[str, float | int | str | None] | None:
    if window is None:
        return None
    return {
        "remaining_percent": window.remaining_percent,
        "resets_in": window.resets_in,
        "resets_in_minutes": window.resets_in_minutes,
        **({"resets_at": window.resets_at} if window.resets_at is not None else {}),
        **({"reported_period": window.reported_period} if window.reported_period else {}),
    }


def _result_from_payload(payload: object) -> AgyQuotaResult | None:
    if not isinstance(payload, dict):
        return None
    fetched_at = payload.get("fetched_at")
    raw_groups = payload.get("groups")
    carried_groups = payload.get("carried_groups", [])
    if not isinstance(fetched_at, str) or _parse_timestamp(fetched_at) is None:
        return None
    if not isinstance(raw_groups, list) or not raw_groups:
        return None
    if not isinstance(carried_groups, list) or not all(
        isinstance(name, str) for name in carried_groups
    ):
        return None
    groups: list[AgyQuotaGroup] = []
    for raw_group in raw_groups:
        group = _group_from_payload(raw_group)
        if group is None:
            return None
        groups.append(group)
    account = payload.get("account")
    return AgyQuotaResult(
        groups=groups,
        fetched_at=fetched_at,
        carried_groups=frozenset(carried_groups),
        account=account if isinstance(account, str) else None,
    )


def _group_from_payload(payload: object) -> AgyQuotaGroup | None:
    if not isinstance(payload, dict):
        return None
    name = payload.get("name")
    models = payload.get("models")
    weekly = _window_from_payload(payload.get("weekly"))
    five_hour = _window_from_payload(payload.get("five_hour"))
    weekly_fetched_at = payload.get("weekly_fetched_at")
    weekly_resets_at = payload.get("weekly_resets_at")
    unknown_periods = payload.get("unknown_periods", [])
    if (
        not isinstance(name, str)
        or not name
        or not isinstance(models, list)
        or not all(isinstance(model, str) and model for model in models)
        or not isinstance(unknown_periods, list)
        or any(period not in ("weekly", "session") for period in unknown_periods)
        or "weekly" not in payload
        or "five_hour" not in payload
        or (payload["weekly"] is not None and weekly is None)
        or (payload["five_hour"] is not None and five_hour is None)
        or (
            weekly_fetched_at is not None
            and (
                not isinstance(weekly_fetched_at, str)
                or _parse_timestamp(weekly_fetched_at) is None
            )
        )
        or (
            weekly_resets_at is not None
            and (
                not isinstance(weekly_resets_at, str) or _parse_timestamp(weekly_resets_at) is None
            )
        )
    ):
        return None
    return AgyQuotaGroup(
        name=name,
        models=models,
        weekly=weekly,
        five_hour=five_hour,
        weekly_fetched_at=weekly_fetched_at,
        weekly_resets_at=weekly_resets_at,
        unknown_periods=frozenset(unknown_periods),
    )


def _window_from_payload(payload: object) -> AgyQuotaWindow | None:
    if not isinstance(payload, dict):
        return None
    remaining_percent = payload.get("remaining_percent")
    resets_in = payload.get("resets_in")
    resets_in_minutes = payload.get("resets_in_minutes")
    resets_at = payload.get("resets_at")
    reported_period = payload.get("reported_period")
    if (
        not isinstance(remaining_percent, (int, float))
        or isinstance(remaining_percent, bool)
        or not 0 <= float(remaining_percent) <= 100
        or (resets_in is not None and not isinstance(resets_in, str))
        or (resets_in_minutes is not None and not isinstance(resets_in_minutes, int))
        or (
            resets_at is not None
            and (not isinstance(resets_at, str) or _parse_timestamp(resets_at) is None)
        )
    ):
        return None
    if (resets_in is None) != (resets_in_minutes is None):
        return None
    return AgyQuotaWindow(
        remaining_percent=float(remaining_percent),
        resets_in=resets_in,
        resets_in_minutes=resets_in_minutes,
        resets_at=resets_at,
        reported_period=(
            reported_period
            if isinstance(reported_period, str) and reported_period in ("session", "weekly")
            else None
        ),
    )
