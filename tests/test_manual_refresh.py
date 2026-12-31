from types import SimpleNamespace
from typing import cast

import pytest

from menubar import manual_refresh
from menubar.state import _empty_state
from panels.payload import _state_payload
from usage_common.i18n import _t


@pytest.mark.parametrize("normal", ["status_synced", "data_stale_hint", "status_no_data"])
def test_manual_refresh_restores_new_status(normal: str) -> None:
    previous = _empty_state()
    manual_refresh.begin(previous)
    assert previous.status_text == "Status: ↻ Refreshing…"
    assert previous.status_long is False
    state = _empty_state()
    state.status_text = _t("en", "status_text", value=_t("en", normal))
    state.status_long = True
    assert manual_refresh.finish(previous, state) is state
    assert state.status_text == _t("en", "status_text", value=_t("en", normal))
    assert state.status_long is True
    assert state.refresh_status is None


def test_auto_refresh_never_changes_status() -> None:
    previous, state = _empty_state(), _empty_state()
    expected = state.status_text
    manual_refresh.finish(previous, state, queued=True)
    assert state.status_text == expected
    assert state.refresh_status is None


def test_manual_refresh_queued_behind_auto_waits_for_its_result() -> None:
    previous = _empty_state()
    manual_refresh.begin(previous, queued=True)
    state = manual_refresh.finish(previous, _empty_state(), queued=True)
    assert state.status_text == "Status: ↻ Refreshing…"
    result = manual_refresh.finish(state, _empty_state())
    assert result.status_text == _empty_state().status_text
    assert result.refresh_status is None


def test_mac_manual_refresh_pushes_status_and_failure_restores_it() -> None:
    state = _empty_state()
    expected = state.status_text
    pushed: list[str] = []
    calls: list[bool] = []
    app = SimpleNamespace(
        latest_state=state,
        _refresh_in_flight=False,
        _refresh_queued=False,
        _refresh=lambda *, queue_if_busy: calls.append(queue_if_busy),
        _panel_window_is_visible=lambda: True,
        popover_controller=SimpleNamespace(
            setState_=lambda state: pushed.append(state.status_text)
        ),
    )
    manual_refresh.start_mac(app)
    assert calls == [True]
    assert pushed == ["Status: ↻ Refreshing…"]
    manual_refresh.fail_mac(app)
    assert pushed == ["Status: ↻ Refreshing…", expected]
    assert app._refresh_in_flight is False


def test_mac_manual_refresh_runs_after_queued_automatic_refresh_fails() -> None:
    state = _empty_state()
    started: list[bool] = []
    app = SimpleNamespace(
        latest_state=state,
        _refresh_in_flight=True,
        _refresh_queued=True,
        _refresh=lambda: started.append(manual_refresh.codex_probe_due(state)),
        _panel_window_is_visible=lambda: False,
    )
    manual_refresh.begin(state, queued=True)
    manual_refresh.fail_mac(app)
    assert started == [True]
    assert not app._refresh_queued


def test_mac_basketball_publishes_background_refresh_and_clears_it_on_failure() -> None:
    state = _empty_state()
    state.status_text = "Status: ✓ Synced"
    pushed: list[dict[str, object]] = []
    app = SimpleNamespace(
        active_panel=SimpleNamespace(id="basketball"),
        latest_state=state,
        _refresh_in_flight=True,
        _refresh_queued=False,
        _panel_window_is_visible=lambda: True,
        popover_controller=SimpleNamespace(
            setState_=lambda current: pushed.append(
                cast(dict[str, object], _state_payload(current)["footer"])
            )
        ),
    )

    manual_refresh.publish_mac_start(app)
    manual_refresh.fail_mac(app)

    assert [footer["refreshing"] for footer in pushed] == [True, False]
    assert pushed[-1]["statusSynced"] is False
    assert state.status_text == "Status: ✓ Synced"


def test_mac_failure_runs_queued_background_refresh_once() -> None:
    started: list[bool] = []
    app = SimpleNamespace(
        latest_state=_empty_state(),
        _refresh_in_flight=True,
        _refresh_queued=True,
        _refresh=lambda: started.append(True),
        _panel_window_is_visible=lambda: False,
    )

    manual_refresh.fail_mac(app)
    manual_refresh.fail_mac(app)

    assert started == [True]
    assert app._refresh_queued is False
    assert app.latest_state.refresh_phase == "failed"
