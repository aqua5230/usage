# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Auto-open the next Antigravity 5-hour window."""

from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from loaders import agy_quota_probe
from menubar.agy import AgyRefreshResult
from menubar.prefs import _agy_window_keeper_enabled
from quota import keeper_outcome
from usage_common.cli_lookup import resolve_cli
from usage_common.network import google_auth_reachable
from usage_common.no_browser import no_browser_cli_env
from usage_common.subprocess_utils import hidden_console_kwargs
from usage_common.time_utils import parse_optional_iso8601_utc

logger = logging.getLogger(__name__)

AGY_WINDOW_KEEPER_STATE_PATH = Path(os.path.expanduser("~/.usage/agy_window_keeper.json"))
# One full window plus five minutes, so a re-arm can never land inside the
# window the previous ping opened.
PING_COOLDOWN_SECONDS = 5 * 3600 + 300
PING_TIMEOUT_SECONDS = 180
AGY_MODEL = "gemini-4-hydrogen-low"
_AGY_BIN_FALLBACKS = (
    "~/.local/bin/agy",
    "/opt/homebrew/bin/agy",
    "/usr/local/bin/agy",
    "~/AppData/Local/agy/bin/agy.exe",
)

_lock = threading.Lock()
_ping_in_flight = False


class _PingSkipped(Exception):
    """The background safety gate refused this launch."""


def should_ping(
    now: float,
    enabled: bool,
    last_ping_at: float | None,
    remaining_percent: float | None,
    reset_at: float | None,
    mock: bool,
) -> bool:
    """Open a full or expired window once the previous ping has cooled down."""
    if not enabled or mock or remaining_percent is None:
        return False
    if remaining_percent < 100.0 and (reset_at is None or reset_at > now):
        return False
    return last_ping_at is None or now - last_ping_at >= PING_COOLDOWN_SECONDS


def _load_last_ping(path: Path | None = None) -> float | None:
    state_path = AGY_WINDOW_KEEPER_STATE_PATH if path is None else path
    return keeper_outcome.numeric_value(keeper_outcome.read_state(state_path), "last_ping_at")


def _resolve_agy_bin() -> str | None:
    return resolve_cli("agy", _AGY_BIN_FALLBACKS)


def _try_acquire() -> bool:
    global _ping_in_flight
    with _lock:
        if _ping_in_flight:
            return False
        _ping_in_flight = True
        return True


def _release() -> None:
    global _ping_in_flight
    with _lock:
        _ping_in_flight = False


def _run_agy_ping(agy_bin: str) -> subprocess.CompletedProcess[str]:
    if not agy_quota_probe.BACKGROUND_AGY_LOCK.acquire(blocking=False):
        raise _PingSkipped("background agy is busy")
    try:
        if not agy_quota_probe.agy_cli_signed_in(agy_bin, PING_TIMEOUT_SECONDS):
            raise _PingSkipped("CLI is signed out")
        try:
            result = subprocess.run(  # noqa: S603 - resolved local Antigravity CLI
                [agy_bin, "-p", "ok", "--model", AGY_MODEL, "--log-file", os.devnull],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=PING_TIMEOUT_SECONDS,
                cwd=os.path.expanduser("~"),
                check=False,
                env=no_browser_cli_env(agy_bin),
                **hidden_console_kwargs(),
            )
        except subprocess.TimeoutExpired as exc:
            if agy_quota_probe.has_signout_output(exc.stdout, exc.stderr):
                agy_quota_probe.mark_cli_signed_out()
            raise
        if result.returncode != 0 and agy_quota_probe.has_signout_output(
            result.stdout, result.stderr
        ):
            agy_quota_probe.mark_cli_signed_out()
        return result
    finally:
        agy_quota_probe.BACKGROUND_AGY_LOCK.release()


def _ping_worker(started_at: float) -> None:
    try:
        binary = _resolve_agy_bin()
        result = _run_agy_ping(binary) if binary is not None else FileNotFoundError()
        fields = keeper_outcome.classify(result)
    except _PingSkipped as exc:
        _debug_log(f"Antigravity ping skipped: {exc}")
        # A probe may win the shared lock after dispatch. Allow the next refresh
        # to retry, and preserve any previous outcome rather than recording failure.
        try:
            keeper_outcome.update_state(
                AGY_WINDOW_KEEPER_STATE_PATH,
                lambda state: (
                    {"last_ping_at": None} if state.get("last_ping_at") == started_at else {}
                ),
            )
        finally:
            _release()
        return
    except Exception as exc:
        fields = keeper_outcome.classify(exc)
    try:
        fields["last_error_detail"] = re.sub(
            r"[^\s<>@]+@[^\s<>@]+", "[email]", fields["last_error_detail"]
        )
        keeper_outcome.record_result(AGY_WINDOW_KEEPER_STATE_PATH, fields)
    finally:
        _release()


def _reset_at(
    window: agy_quota_probe.AgyQuotaWindow | None,
    result: AgyRefreshResult,
    *,
    weekly_window: bool = False,
) -> float | None:
    if window is None:
        return None
    quota = result.quota
    absolute = window.resets_at
    if weekly_window and quota is not None:
        absolute = (
            next(
                (group.weekly_resets_at for group in quota.groups if group.weekly is window),
                None,
            )
            or absolute
        )
    if reset := parse_optional_iso8601_utc(absolute):
        return reset.timestamp()
    if (
        quota is not None
        and window.resets_in_minutes is not None
        and (observed := parse_optional_iso8601_utc(quota.fetched_at))
    ):
        return observed.timestamp() + window.resets_in_minutes * 60
    return None


def maybe_ping(result: AgyRefreshResult, mock: bool) -> None:
    """Read preferences and state, then dispatch a background ping if eligible."""
    if mock or agy_quota_probe.not_signed_in():
        return
    enabled = _agy_window_keeper_enabled()
    if not enabled:
        return
    projection = result.projection
    five_hour = projection.gemini_five_hour if projection is not None else None
    weekly = projection.gemini_weekly if projection is not None else None
    now = time.time()
    weekly_reset = _reset_at(weekly, result, weekly_window=True)
    if (
        weekly is not None
        and weekly.remaining_percent <= 0
        and (weekly_reset is None or weekly_reset > now)
    ):
        return
    try:
        state = keeper_outcome.read_state(AGY_WINDOW_KEEPER_STATE_PATH, strict=True)
    except OSError:
        return

    def gate(previous: float | None) -> bool:
        return should_ping(
            now,
            enabled,
            previous,
            five_hour.remaining_percent if five_hour is not None else None,
            _reset_at(five_hour, result),
            mock,
        )

    fresh = gate(keeper_outcome.numeric_value(state, "last_ping_at"))
    retry = not fresh and keeper_outcome.should_retry(state, now, None, gate(None))
    if not (fresh or retry):
        return
    # Offline (e.g. just after a sleep wake) the CLI would open a browser sign-in page;
    # leave the state untouched so the next refresh tries again.
    if not google_auth_reachable():
        return
    if agy_quota_probe.BACKGROUND_AGY_LOCK.locked():
        _debug_log("Antigravity ping skipped: background agy is busy")
        return
    if not _try_acquire():
        return
    if not keeper_outcome.update_state(
        AGY_WINDOW_KEEPER_STATE_PATH,
        {
            "last_pinged_reset_at": None,
            "last_ping_at": now,
            "retry_used": retry,
        },
    ):
        _release()
        return
    threading.Thread(target=_ping_worker, args=(now,), daemon=True).start()


def _debug_log(message: str, *, exc_info: bool = False) -> None:
    if os.environ.get("USAGE_DEBUG") == "1":
        logger.warning(message, exc_info=exc_info)
