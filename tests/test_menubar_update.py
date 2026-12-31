from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from menubar import update
from updates import checker as update_checker
from updates import gate as update_gate


def test_due_background_update_checks_and_saves_once(monkeypatch: pytest.MonkeyPatch) -> None:
    # Exercise the real update helper without a real GitHub request.
    monkeypatch.setattr(update, "_current_version", lambda: "0.0.0")
    monkeypatch.setattr(update, "_load_preferences", lambda: {})
    saved: list[object] = []
    monkeypatch.setattr(update, "_save_preferences", saved.append)
    monkeypatch.setattr(update_gate, "auto_check_is_due", lambda _: True)
    monkeypatch.setattr(update_gate, "dismissed_recently", lambda _: False)
    calls: list[str] = []

    def check(version: str) -> SimpleNamespace:
        calls.append(version)
        return SimpleNamespace(failed=False, release=None)

    monkeypatch.setattr(update_checker, "check_latest_release_result", check)
    app = SimpleNamespace(language="en")
    update.check_update_in_background(cast(Any, app))
    assert calls == ["0.0.0"]
    assert len(saved) == 1


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
def test_packaged_check_routes_release(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, enabled: bool, manual: bool
) -> None:
    from updates import self_update
    from usage_common import prefs

    prefs._save_preferences({"auto_update": enabled})
    release = update_checker.ReleaseInfo("2.0.0", "https://example.test", "")
    monkeypatch.setattr(update, "_current_version", lambda: "1.0.0")
    monkeypatch.setattr(self_update, "installed_bundle", lambda: tmp_path)
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda _: update_checker.ReleaseCheckResult(release),
    )
    app = cast(Any, SimpleNamespace(language="en"))
    calls: list[object] = []
    monkeypatch.setattr(update, "_schedule", lambda delay, callback: callback())
    monkeypatch.setattr(update, "show_update_alert", lambda *args: calls.append(args))
    monkeypatch.setattr(update, "_prepare", lambda *args, manual: calls.append((*args, manual)))

    assert not update.check_update_in_background(app, manual=manual)
    assert calls == (
        [(app, tmp_path, "1.0.0", release, manual)]
        if enabled
        else [(app, release, tmp_path, "1.0.0")]
    )


def test_queued_update_alert_respects_new_opt_in(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from usage_common import prefs

    prefs._save_preferences({"auto_update": True})
    release = update_checker.ReleaseInfo("99.0.0", "https://example.test/release", "")
    update.show_update_alert(cast(Any, object()), release, tmp_path, "1.0.0")


@pytest.mark.skipif(sys.platform != "darwin", reason="AppKit only")
def test_menu_bar_icon_window_does_not_block_a_background_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import AppKit

    class IconWindow:
        def isVisible(self) -> bool:
            return True

    class Panel(IconWindow):
        pass

    icon = IconWindow()
    windows: list[IconWindow] = [icon]
    monkeypatch.setattr(AppKit, "NSApp", SimpleNamespace(windows=lambda: windows))
    app = SimpleNamespace(
        _refresh_in_flight=False,
        status_item=SimpleNamespace(button=lambda: SimpleNamespace(window=lambda: icon)),
    )
    # A second display gets an icon window of its own.
    windows.append(IconWindow())
    assert update._busy(app) is False

    windows.append(Panel())
    assert update._busy(app) is True
