# SPDX-License-Identifier: AGPL-3.0-only

"""Read Claude Desktop's local plan history without credentials or network access."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import sys
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from loaders.chromium_cache import load_cached_json

logger = logging.getLogger(__name__)

HISTORY_NAME = "plan-usage-history.json"
STALE_SECONDS = 30 * 60
# Desktop only appends history while someone uses it (#539: idle for hours on
# Windows). Older readings stay visible, marked stale, instead of vanishing.
MAX_AGE_SECONDS = 24 * 3600
SESSION_WINDOW_SECONDS = 5 * 3600
MAX_FILE_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class DesktopQuota:
    current_percent: int | None
    weekly_percent: int | None
    polled_at: float
    current_reset_at: float | None = None
    weekly_reset_at: float | None = None
    # The Desktop organization the observation belongs to. Not part of equality:
    # it only lets callers refuse to compare quota across organizations.
    org: str | None = field(default=None, compare=False)


def desktop_history_paths() -> tuple[Path, ...]:
    home = Path.home()
    if sys.platform == "win32":
        roaming = Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming")))
        local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        paths = [roaming / "Claude" / HISTORY_NAME]
        try:
            packages = sorted((local / "Packages").glob("Claude_*"))
        except OSError:
            packages = []
        paths.extend(
            package / "LocalCache" / "Roaming" / "Claude" / HISTORY_NAME for package in packages
        )
        try:
            data_dirs = sorted(
                d for d in (local / "Claude-Data").iterdir() if d.name.lower().startswith("claude_")
            )
        except OSError:
            data_dirs = []
        paths.extend(data_dir / HISTORY_NAME for data_dir in data_dirs)
        return tuple(paths)
    if sys.platform == "darwin":
        return (home / "Library" / "Application Support" / "Claude" / HISTORY_NAME,)
    config = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    return (config / "Claude" / HISTORY_NAME,)


def desktop_installed() -> bool:
    try:
        paths = desktop_history_paths()
    except OSError:
        return False
    for path in paths:
        try:
            if path.parent.is_dir():
                return True
        except OSError:
            continue
    return False


_unreadable_logged = False


def log_unreadable_once() -> None:
    """Record the searched paths once, so a moved Desktop data folder is easy to diagnose."""
    global _unreadable_logged
    if _unreadable_logged:
        return
    _unreadable_logged = True
    logger.warning(
        "Claude Desktop is installed but no readable %s was found in: %s",
        HISTORY_NAME,
        ", ".join(str(path) for path in desktop_history_paths()),
    )


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _percent(value: object) -> int | None:
    number = _number(value)
    return round(number) if number is not None and 0 <= number <= 100 else None


def _read_history(path: Path, now: float, expected_org: str | None = None) -> DesktopQuota | None:
    try:
        with path.open("rb") as file:
            raw = file.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            return None
        data = json.loads(raw)
    except FileNotFoundError:
        if expected_org is None:
            return None
        return _with_cached_usage(path, now, expected_org)
    except (OSError, ValueError, UnicodeError, RecursionError):
        return None
    if (
        not isinstance(data, dict)
        or type(data.get("version")) is not int
        or data["version"] not in {1, 2}
    ):
        return None
    samples = data.get("samples")
    if not isinstance(samples, list):
        return None
    # Choose the latest observation first, including its organization. Never
    # fill a missing window using an older sample from another account/org.
    latest: dict[str, object] | None = None
    latest_time = 0.0
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        timestamp = _number(sample.get("t"))
        if timestamp is not None and timestamp >= latest_time:
            latest, latest_time = sample, timestamp
    polled_at = latest_time / 1000
    if (
        latest is None
        or not isinstance(latest.get("org"), str)
        or not latest["org"]
        or now - polled_at < -60
    ):
        return None
    org = str(latest["org"])
    if expected_org is not None and org != expected_org:
        return None
    utilization = latest.get("u")
    if not isinstance(utilization, dict):
        return None
    current = _percent(utilization.get("fh"))
    weekly = _percent(utilization.get("sd"))
    if current is None and weekly is None:
        return None
    # An old history sample still identifies the latest organization. Desktop
    # may refresh its HTTP cache without appending to the throttled history.
    # Only return history percentages while they are fresh; independently
    # bounded HTTP observations can replace them even after history expires.
    quota = (
        DesktopQuota(current, weekly, polled_at, org=org)
        if now - polled_at <= MAX_AGE_SECONDS
        else None
    )
    return _with_cached_usage(path, now, org, quota)


def _window_percent(window: object) -> int | None:
    return _percent(window.get("utilization")) if isinstance(window, dict) else None


def _has_cached_quota(data: dict[str, object]) -> bool:
    return any(_window_percent(data.get(key)) is not None for key in ("five_hour", "seven_day"))


def _with_cached_usage(
    path: Path,
    now: float,
    org: str,
    quota: DesktopQuota | None = None,
) -> DesktopQuota | None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", org):
        return None
    url = f"https://claude.ai/api/organizations/{org}/usage".encode()
    # A response older than the history sample still supplies reset times, but only
    # for windows whose percentages match it (_reset_time); a previous window's reset
    # has already passed.
    earliest = now - MAX_AGE_SECONDS
    response = load_cached_json(
        path.parent / "Cache" / "Cache_Data", url, earliest, now, accept=_has_cached_quota
    )
    if response is None:
        return quota
    # Desktop history is throttled to one sample every few minutes. The HTTP
    # cache can already contain a newer complete observation from the same org.
    five, seven = response.data.get("five_hour"), response.data.get("seven_day")
    if quota is None or response.fetched_at >= quota.polled_at:
        current, weekly, polled_at = (
            _window_percent(five),
            _window_percent(seven),
            response.fetched_at,
        )
    else:
        current, weekly, polled_at = quota.current_percent, quota.weekly_percent, quota.polled_at
    current_reset = _reset_time(five, polled_at, now + 5 * 3600 + 60, current)
    weekly_reset = _reset_time(seven, polled_at, now + 7 * 86400 + 60, weekly)
    # Expiry is part of the loaded quota, not a presentation-only adjustment.
    # Keep the timestamp for countdowns while every consumer sees zero usage.
    if current is not None and current_reset is not None and current_reset <= now:
        current = 0
    if weekly is not None and weekly_reset is not None and weekly_reset <= now:
        weekly = 0
    return DesktopQuota(current, weekly, polled_at, current_reset, weekly_reset, org=org)


def _reset_time(
    window: object, observed_at: float, latest: float, percent: int | None = None
) -> float | None:
    if not isinstance(window, dict) or not isinstance(value := window.get("resets_at"), str):
        return None
    cached_percent = _percent(window.get("utilization"))
    if cached_percent is None or cached_percent != percent:
        return None
    try:
        date = datetime.fromisoformat(value)
        if date.tzinfo is None:
            return None
        timestamp = date.timestamp()
    except (ValueError, OverflowError, OSError):
        return None
    return timestamp if observed_at < timestamp <= latest else None


def _drop_expired_session(quota: DesktopQuota | None, now: float) -> DesktopQuota | None:
    # A 5-hour reading older than the window, with no reset time to expire it,
    # describes a window that has certainly ended: never show it as current.
    if (
        quota is None
        or quota.current_percent is None
        or quota.current_reset_at is not None
        or now - quota.polled_at < SESSION_WINDOW_SECONDS
    ):
        return quota
    if quota.weekly_percent is None:
        return None
    return replace(quota, current_percent=None)


def load_desktop_quota(now: float, expected_org: str | None = None) -> DesktopQuota | None:
    observations = (
        quota
        for path in desktop_history_paths()
        if (quota := _drop_expired_session(_read_history(path, now, expected_org), now)) is not None
    )
    return max(observations, key=lambda quota: quota.polled_at, default=None)
