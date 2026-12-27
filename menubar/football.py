# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import webbrowser
from typing import Any

import objc
from AppKit import NSWindowWillCloseNotification
from Foundation import NSNotificationCenter, NSObject
from PyObjCTools.AppHelper import callAfter

from panels.football import FootballRequests
from usage_common.football_scores import (
    SPORTSCORE_URL,
    save_football_league,
    save_football_projects_folded,
)

_requests = FootballRequests()


def _current_view(app: Any) -> Any:
    if (
        getattr(getattr(app, "active_panel", None), "id", None) == "world_cup"
        and not getattr(app, "_football_terminating", False)
        and getattr(app, "popover", None) is not None
        and app._panel_window_is_visible()
    ):
        return app.popover_controller.currentContentView()
    return None


def handle_action(app: Any, view: Any, payload: dict[str, Any]) -> bool:
    action = payload.get("action")
    if action not in ("football_scores", "set_world_cup_folded", "open_sportscore"):
        return False
    if _current_view(app) is not view:
        return True
    if action == "football_scores":
        _request(app, view)
    elif action == "set_world_cup_folded":
        save_football_projects_folded(payload.get("folded"))
    else:
        webbrowser.open(SPORTSCORE_URL)
    return True


def _request(app: Any, view: Any) -> None:
    if getattr(app, "_football_observed_window", None) is not app.popover:
        center = NSNotificationCenter.defaultCenter()
        if (observer := getattr(app, "_football_close_observer", None)) is not None:
            center.removeObserver_(observer)
        app._football_close_observer = center.addObserverForName_object_queue_usingBlock_(
            NSWindowWillCloseNotification, app.popover, None, lambda _: _requests.cancel()
        )
        app._football_observed_window = app.popover
    generation = getattr(app, "_football_panel_generation", None)
    _requests.request(
        callAfter,
        lambda: (
            _current_view(app) is view
            and generation is getattr(app, "_football_panel_generation", None)
        ),
        lambda script: view.evaluateJavaScript_completionHandler_(script, None),
    )


class FootballMenuTarget(NSObject):  # type: ignore[misc]
    app = objc.ivar()

    def selectFootballLeague_(self, sender: Any) -> None:
        view = _current_view(self.app)
        if view is not None and save_football_league(sender.representedObject()):
            _request(self.app, view)
