"""Context-window fill for the Claude card.

The status-line hook already nudges toward /clear or /compact once the context
gets heavy, but only inside Claude Code. This module turns the context_window
snapshot the hook stores in usage-status.json into one line for the tray and
menu-bar panel, so the same nudge is visible outside the terminal.
"""

from __future__ import annotations

from typing import TypedDict

from usage_common.i18n import _t

# Mirrors usage_hooks/usage_statusline.HEAVY_CONTEXT_PERCENT; the hook is
# stdlib-only and runs outside the venv, so it cannot import this module.
# tests/test_context_fill.py keeps the two in step.
HEAVY_CONTEXT_PERCENT = 70.0
# Mirrors CONTEXT_BURN_STALE_SECONDS: after this long without a status-line
# refresh the session is treated as idle and the line is hidden.
CONTEXT_STALE_SECONDS = 4 * 60 * 60


class ClaudeContextState(TypedDict):
    percent: float
    text: str
    warning: bool


def _fmt_tokens(tokens: float) -> str:
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M".replace(".0M", "M")
    if tokens >= 1_000:
        return f"{tokens / 1_000:.0f}k"
    return f"{tokens:.0f}"


def context_state(
    percent: float | None,
    window_size: int | None,
    observed_at: float | None,
    now: float,
    language: str,
) -> ClaudeContextState | None:
    """The Claude card's context line, or None when there is nothing current to show."""
    if percent is None or observed_at is None:
        return None
    if now - observed_at > CONTEXT_STALE_SECONDS:
        return None
    if window_size:
        used = _fmt_tokens(percent / 100 * window_size)
        text = _t(
            language,
            "claude_context_tokens",
            percent=f"{percent:.0f}",
            used=used,
            size=_fmt_tokens(window_size),
        )
    else:
        text = _t(language, "claude_context", percent=f"{percent:.0f}")
    warning = percent >= HEAVY_CONTEXT_PERCENT
    if warning:
        text = f"{text} · {_t(language, 'claude_context_warn')}"
    return {"percent": percent, "text": text, "warning": warning}
