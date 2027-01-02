"""Status-chip feedback for user-requested refreshes."""

from __future__ import annotations

from typing import Any

from menubar.state import PopoverState
from usage_common.i18n import _t


def begin(state: PopoverState, *, queued: bool = False, panel_open: bool = False) -> None:
    if state.refresh_status is None:
        state.refresh_status = (state.status_text, state.status_long)
    if queued and not state.refresh_queued:
        state.refresh_agy_manual = False
    state.refresh_queued = state.refresh_queued or queued
    state.refresh_agy_manual |= not panel_open
    state.status_text = _t(
        state.language, "status_text", value=_t(state.language, "status_refreshing")
    )
    state.status_long = False


def codex_probe_due(state: PopoverState) -> bool:
    return state.refresh_status is not None and not state.refresh_queued


def mac_worker_args(state: PopoverState, startup: bool) -> tuple[bool, bool, bool]:
    force_codex = codex_probe_due(state)
    return force_codex, startup or force_codex, force_codex and state.refresh_agy_manual


def finish(
    previous: PopoverState | None, state: PopoverState, *, queued: bool = False
) -> PopoverState:
    if previous is not None and previous.refresh_status is not None:
        keep = previous.refresh_queued and queued
        previous.status_text, previous.status_long = previous.refresh_status
        previous.refresh_status = None
        previous.refresh_queued = False
        was_manual = previous.refresh_agy_manual
        previous.refresh_agy_manual = False
        if keep:
            begin(state, panel_open=not was_manual)
    state.refresh_phase = "refreshing" if queued else "idle" if previous is not state else "failed"
    return state


def finish_mac(app: Any, state: PopoverState) -> PopoverState:
    return finish(app.latest_state, state, queued=bool(app._refresh_queued))


def publish_mac_start(app: Any) -> None:
    if app.latest_state.refresh_phase == "refreshing":
        return
    app.latest_state.refresh_phase = "refreshing"
    if (
        app.latest_state.refresh_status is None
        and app._panel_window_is_visible()
        and app.active_panel.id == "basketball"
    ):
        app.popover_controller.setState_(app.latest_state)


def start_mac(app: Any, *, panel_open: bool = False) -> None:
    begin(app.latest_state, queued=bool(app._refresh_in_flight), panel_open=panel_open)
    app._refresh(queue_if_busy=True)
    if app._panel_window_is_visible():
        app.popover_controller.setState_(app.latest_state)


def fail_mac(app: Any) -> None:
    state = getattr(app, "latest_state", None)
    queued = bool(app._refresh_queued)
    if state is not None:
        finish(state, state, queued=queued)
    app._refresh_in_flight = False
    if queued:
        app._refresh_queued = False
        app._refresh()
    if state is not None and app._panel_window_is_visible():
        app.popover_controller.setState_(state)
