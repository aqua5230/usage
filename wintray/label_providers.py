# SPDX-License-Identifier: AGPL-3.0-only

"""Which services the taskbar quota label shows, and each one's reading.

The label shows one to four services; with three or four they sit in two
columns of two rows. The tray icon still follows the single Tray Display
Source, so this choice only affects the taskbar label.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from menubar.quota_countdown import _quota_countdown
from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

if TYPE_CHECKING:
    from menubar.state import PopoverState, QuotaRowState

type LabelProvider = Literal["claude", "codex", "agy", "grok", "muse"]

LABEL_PROVIDERS: tuple[LabelProvider, ...] = ("claude", "codex", "agy", "grok", "muse")
MAX_LABEL_PROVIDERS = 4
PREFERENCE_KEY = "quota_label_providers"


def load_label_providers(default: str) -> tuple[LabelProvider, ...]:
    """The saved selection in display order, or just ``default`` when none is saved."""
    saved = _load_preferences().get(PREFERENCE_KEY)
    chosen = saved if isinstance(saved, list) else [default]
    picked = tuple(p for p in LABEL_PROVIDERS if p in chosen)[:MAX_LABEL_PROVIDERS]
    if picked:
        return picked
    return ("codex",) if default == "codex" else ("claude",)


def toggle_label_provider(provider: object, default: str) -> bool:
    """Add or remove one service. Keeps at least one and at most four."""
    if not isinstance(provider, str) or provider not in LABEL_PROVIDERS:
        return False
    with PREFERENCES_LOCK:
        current = list(load_label_providers(default))
        if provider in current:
            if len(current) == 1:
                return False
            current.remove(provider)
        else:
            if len(current) >= MAX_LABEL_PROVIDERS:
                return False
            current.append(provider)
        preferences = _load_preferences()
        preferences[PREFERENCE_KEY] = [p for p in LABEL_PROVIDERS if p in current]
        _save_preferences(preferences)
    return True


def provider_rows(state: PopoverState, provider: str) -> tuple[QuotaRowState, QuotaRowState]:
    """(session, weekly) for one service, using weekly alone if it blocks the session."""
    if provider == "grok":
        return state.grok_weekly, state.grok_weekly
    session: QuotaRowState = getattr(state, f"{provider}_session")
    weekly: QuotaRowState = getattr(state, f"{provider}_weekly")
    if session.paused_by_weekly:
        return weekly, weekly
    return session, weekly


def provider_percent(state: PopoverState, provider: str) -> float | None:
    """Used percent the label shows for one service, or None when unknown."""
    session, weekly = provider_rows(state, provider)
    row = session
    # Codex can expose only a weekly window. A blank session title means
    # that window is absent, rather than temporarily missing its quota.
    if provider == "codex":
        if not row.title and row.percent is None:
            row = weekly
    # Weekly-only plans have no 5-hour window, as the macOS menu bar handles.
    elif row.percent is None:
        row = weekly
    return row.display_percent if row.available else None


def provider_countdown(state: PopoverState, provider: str, now: float) -> str | None:
    session, weekly = provider_rows(state, provider)
    rows = (weekly,) if session is weekly else (session, weekly)
    return _quota_countdown(rows, now)
