# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Read Antigravity quota from the status line and the official CLI."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import threading
import time
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from loaders.cache_quarantine import quarantine, remove_if_unchanged
from usage_common.cli_lookup import resolve_cli
from usage_common.network import google_auth_reachable
from usage_common.no_browser import no_browser_cli_env
from usage_common.subprocess_utils import hidden_console_kwargs

CACHE_PATH = Path(os.path.expanduser("~/.usage/agy_quota_cache.json"))
STATUSLINE_PATH = CACHE_PATH.parent / "agy_statusline_quota.json"
NOT_SIGNED_IN_PATH = CACHE_PATH.parent / "agy_not_signed_in"
CLI_SIGNED_OUT_PATH = CACHE_PATH.parent / "agy_cli_signed_out"
CLI_SIGNED_OUT_RECHECK_SECONDS = 6 * 3600
BACKGROUND_AGY_LOCK = threading.Lock()
_cache_lock = threading.Lock()

_CLI_FAILURE_COOLDOWN_SECONDS = 1800.0
_cli_retry_after_monotonic = 0.0
# agy 1.5.22 added ``agy usage``. Older builds would take ``usage`` as a prompt and
# call the model, so the subcommand is used only after ``agy --version`` confirms it.
_USAGE_SUBCOMMAND_MIN_VERSION = (1, 5, 22)
_usage_subcommand_support: dict[tuple[str, int], bool] = {}
# When each group last appeared in a real API response; in memory only, reset on restart.
_group_seen_at: dict[str, datetime] = {}
_MISSING_GROUP_GRACE_MINUTES = 30
# Reset estimates for the same window can differ slightly between observations.
_WEEKLY_RESET_MATCH_TOLERANCE_SECONDS = 10 * 60
_PERIOD_DURATION_LABELS = {
    "weekly": r"\b(?:week(?:ly)?|7d|(?:7|seven)[ -]day)\b",
    "session": r"\b(?:5h|(?:5|five)[ -]hour)\b",
}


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


def account_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()


def not_signed_in() -> bool:
    return CLI_SIGNED_OUT_PATH.exists() or NOT_SIGNED_IN_PATH.exists()


def _clear_signout() -> None:
    for path in (CLI_SIGNED_OUT_PATH, NOT_SIGNED_IN_PATH):
        with suppress(OSError):
            path.unlink(missing_ok=True)


def mark_cli_signed_out() -> None:
    _write_json(CLI_SIGNED_OUT_PATH, {"marked_at": time.time()})


def _cli_login_status(agy: str, timeout: float) -> tuple[bool | None, str | None]:
    """Check sign-in without retaining the CLI's raw output."""
    try:
        completed = subprocess.run(
            [agy, "login", "--status"],
            check=False,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=min(5.0, timeout),
            stdin=subprocess.DEVNULL,
            env=no_browser_cli_env(agy),
            **hidden_console_kwargs(),
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    output = f"{completed.stdout or ''}\n{completed.stderr or ''}"
    if completed.returncode == 0:
        match = re.search(r"Signed in as ([^\s@]+@[^\s@]+) \(Google OAuth\)\.", output)
        return True, account_hash(match[1]) if match else None
    if completed.returncode == 1:
        lower = output.lower()
        if "not signed in" in lower or not any(
            error in lower
            for error in (
                "unknown",
                "unrecognized",
                "unexpected argument",
                "not defined",
                "unsupported",
                "usage:",
            )
        ):
            return False, None
    return None, None


def _signout_recheck_due() -> bool:
    path = CLI_SIGNED_OUT_PATH if CLI_SIGNED_OUT_PATH.exists() else NOT_SIGNED_IN_PATH
    try:
        modified = path.stat().st_mtime
        marker = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return True
    except OSError:
        return False
    except (ValueError, UnicodeError):
        marker = None
    marked_at = marker.get("marked_at") if isinstance(marker, dict) else None
    if (
        not isinstance(marked_at, (int, float))
        or isinstance(marked_at, bool)
        or not math.isfinite(marked_at)
    ):
        marked_at = modified
    return time.time() - marked_at >= CLI_SIGNED_OUT_RECHECK_SECONDS


def agy_cli_signed_in(agy: str, timeout: float) -> bool:
    """Recheck a known sign-out before any command that could start login."""
    if not not_signed_in():
        return True
    status, _ = _cli_login_status(agy, timeout)
    return _allow_after_login_status(status)


def _allow_after_login_status(status: bool | None) -> bool:
    if status is True:
        _clear_signout()
        return True
    if status is False:
        mark_cli_signed_out()
        return False
    return not not_signed_in() or _signout_recheck_due()


def probe_quota(
    timeout_seconds: float = 15, *, manual_refresh: bool = False
) -> AgyQuotaResult | None:
    """Read quota for an explicit refresh request."""
    if timeout_seconds <= 0:
        return None
    return _probe_via_cli(timeout_seconds, manual_refresh=manual_refresh)


def _probe_via_cli(timeout: float, *, manual_refresh: bool = False) -> AgyQuotaResult | None:
    global _cli_retry_after_monotonic
    agy = find_agy()
    if agy is None or not BACKGROUND_AGY_LOCK.acquire(blocking=False):
        return None
    try:
        if (
            not manual_refresh
            and not not_signed_in()
            and time.monotonic() < _cli_retry_after_monotonic
        ):
            return None
        if not google_auth_reachable():
            return None
        status, account = _cli_login_status(agy, timeout)
        if not _allow_after_login_status(status):
            return None
        if not manual_refresh and time.monotonic() < _cli_retry_after_monotonic:
            return None
        result = _run_usage_command(agy, timeout, _supports_usage_subcommand(agy))
        _cli_retry_after_monotonic = (
            0.0 if result is not None else time.monotonic() + _CLI_FAILURE_COOLDOWN_SECONDS
        )
        if result is not None:
            _clear_signout()
            return replace(result, account=account)
        return None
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


def has_signout_output(stdout: str | bytes | None, stderr: str | bytes | None) -> bool:
    output = f"{stdout!r} {stderr!r}".lower()
    return any(
        message in output
        for message in (
            "authentication required",
            "authentication failed",
            "triggering interactive oauth",
        )
    )


def _run_usage_command(agy: str, timeout: float, subcommand: bool = False) -> AgyQuotaResult | None:
    # --log-file is a global flag: it must come before the subcommand.
    command = (
        [agy, "--log-file", os.devnull, "usage", "--json"]
        if subcommand
        else [agy, "-p", "/usage", "--output-format", "json", "--log-file", os.devnull]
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
        if has_signout_output(exc.stdout, exc.stderr):
            mark_cli_signed_out()
        return None
    except (OSError, subprocess.SubprocessError):
        return None
    if has_signout_output(completed.stdout, getattr(completed, "stderr", "")):
        mark_cli_signed_out()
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


def statusline_available() -> bool:
    return STATUSLINE_PATH.is_file()


def load_quota(
    max_age_minutes: float = 5, *, allow_cli: bool = False, manual_refresh: bool = False
) -> AgyQuotaResult | None:
    """Merge local readings before considering a user-requested CLI refresh."""
    from loaders.agy_statusline_quota import merge_snapshot

    with _cache_lock:
        cached = _read_cache()
        merged = merge_snapshot(cached, datetime.now(UTC))
        if merged is not None and merged is not cached:
            _write_cache(merged)
            # Only a signed-in CLI reports quota, so an earlier sign-out is over.
            _clear_signout()
    max_age = min(max_age_minutes, 1) if manual_refresh else max_age_minutes
    if not (allow_cli or manual_refresh) or (merged is not None and _is_fresh(merged, max_age)):
        return merged

    probed = probe_quota(manual_refresh=manual_refresh)
    if probed is None:
        return merged
    with _cache_lock:
        previous = _read_cache()
        if previous is not None:
            previous_at = _parse_timestamp(previous.fetched_at)
            probed_at = _parse_timestamp(probed.fetched_at)
            if previous_at is not None and probed_at is not None and previous_at > probed_at:
                return previous
        if previous is not None:
            if previous.account is None or probed.account is None:
                previous = replace(
                    previous,
                    groups=[
                        replace(group, weekly=None, weekly_fetched_at=None, weekly_resets_at=None)
                        for group in previous.groups
                    ],
                )
            elif previous.account != probed.account:
                previous = None
        probed = _carry_missing_weekly(probed, previous)
        probed = _carry_missing_groups(probed, previous)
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


def _build_result(
    groups_raw: list[dict[str, object]],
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
    if not result_groups:
        return None
    return AgyQuotaResult(groups=result_groups, fetched_at=datetime.now(UTC).isoformat())


_GROUP_LAYOUT = (
    ("gemini", "GEMINI MODELS", ["Gemini Flash", "Gemini Pro"]),
    ("claude-gpt", "CLAUDE AND GPT MODELS", ["Claude Opus", "Claude Sonnet"]),
    ("argon", "GEMINI 4 ARGON", ["Gemini 4 Argon"]),
)


def _assemble_groups(
    windows: dict[str, dict[str, AgyQuotaWindow | None]],
    group_models: dict[str, list[str]] | None = None,
) -> list[AgyQuotaGroup]:
    """Lay out UI groups in fixed order; Argon has no five-hour window."""
    group_models = group_models or {}
    full = AgyQuotaWindow(100.0, None, None)
    groups: list[AgyQuotaGroup] = []
    for group_id, name, models in _GROUP_LAYOUT:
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


def _bucket_to_window(
    bucket: dict[str, object], *, observed_at: datetime | None = None
) -> AgyQuotaWindow | None:
    fraction = _remaining_fraction(bucket)
    if fraction is None or not math.isfinite(fraction):
        return None
    remaining = max(0.0, min(1.0, fraction)) * 100.0
    reset_time = _bucket_reset_time(bucket)
    if remaining >= 100.0 and reset_time is None:
        return AgyQuotaWindow(100.0, None, None)
    if reset_time is None:
        return AgyQuotaWindow(remaining, None, None)
    minutes = _minutes_until(reset_time, observed_at)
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


def _minutes_until(reset_time: str, observed_at: datetime | None = None) -> int | None:
    parsed = _parse_timestamp(reset_time)
    if parsed is None:
        return None
    delta_seconds = (parsed - (observed_at or datetime.now(UTC))).total_seconds()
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
    if max_age_minutes < 0 or not result.groups:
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
    _write_json(CACHE_PATH, _result_to_payload(result))


def _write_json(path: Path, payload: dict[str, object]) -> None:
    temporary_path: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as cache_file:
            json.dump(payload, cache_file, ensure_ascii=False)
        os.replace(temporary_path, path)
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
    account = payload.get("account")
    carried_groups = payload.get("carried_groups", [])
    if not isinstance(fetched_at, str) or _parse_timestamp(fetched_at) is None:
        return None
    if not isinstance(raw_groups, list):
        return None
    if not raw_groups and (
        not isinstance(account, str) or not re.fullmatch(r"[0-9a-f]{64}", account)
    ):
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
