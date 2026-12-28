# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import webbrowser
from typing import Any

import objc
from AppKit import NSWindowWillCloseNotification
from Foundation import NSNotificationCenter, NSObject
from PyObjCTools.AppHelper import callAfter

from panels.football import BasketballRequests, FootballRequests
from usage_common.basketball_scores import save_basketball_favorite, save_basketball_league
from usage_common.football_scores import (
    SPORTSCORE_URL,
    save_football_favorite,
    save_football_league,
    save_football_projects_folded,
)

_requests = FootballRequests()
_basketball_requests = BasketballRequests()


def cancel_score_requests() -> None:
    _requests.cancel()
    _basketball_requests.cancel()


def _current_view(app: Any, panel_id: str = "world_cup") -> Any:
    if (
        getattr(getattr(app, "active_panel", None), "id", None) == panel_id
        and not getattr(app, "_football_terminating", False)
        and getattr(app, "popover", None) is not None
        and app._panel_window_is_visible()
    ):
        return app.popover_controller.currentContentView()
    return None


def handle_action(app: Any, view: Any, payload: dict[str, Any]) -> bool:
    action = payload.get("action")
    if action == "basketball_scores":
        game = payload.get("game")
        if "game" not in payload or isinstance(game, str):
            refresh_basketball_scores(app, source=view, game=game)
        return True
    if action == "set_score_favorite":
        team, on = payload.get("team"), payload.get("on")
        if view is not None and _current_view(app, "basketball") is view:
            if save_basketball_favorite(team, on):
                _request(app, view, "basketball", refresh=True)
        elif view is not None and _current_view(app) is view and save_football_favorite(team, on):
            _request(app, view, refresh=True)
        return True
    if action == "open_sportscore":
        if _current_view(app) is view or _current_view(app, "basketball") is view:
            webbrowser.open(SPORTSCORE_URL)
        return True
    if action not in ("football_scores", "set_world_cup_folded"):
        return False
    if _current_view(app) is not view:
        return True
    if action == "football_scores":
        _request(app, view)
    else:
        save_football_projects_folded(payload.get("folded"))
    return True


def refresh_basketball_scores(app: Any, *, source: Any = None, game: str | None = None) -> None:
    view = _current_view(app, "basketball")
    if view is not None and (source is None or source is view):
        _request(app, view, "basketball", game=game, refresh=source is None)


def _request(
    app: Any,
    view: Any,
    panel_id: str = "world_cup",
    *,
    game: str | None = None,
    refresh: bool = False,
) -> None:
    if getattr(app, "_football_observed_window", None) is not app.popover:
        center = NSNotificationCenter.defaultCenter()
        if (observer := getattr(app, "_football_close_observer", None)) is not None:
            center.removeObserver_(observer)
        app._football_close_observer = center.addObserverForName_object_queue_usingBlock_(
            NSWindowWillCloseNotification, app.popover, None, lambda _: cancel_score_requests()
        )
        app._football_observed_window = app.popover
    generation = getattr(app, "_football_panel_generation", None)
    basketball = panel_id == "basketball"
    requests = _basketball_requests if basketball else _requests
    args = (
        callAfter,
        lambda: (
            _current_view(app, panel_id) is view
            and generation is getattr(app, "_football_panel_generation", None)
        ),
        lambda script: view.evaluateJavaScript_completionHandler_(script, None),
    )
    if refresh:
        requests.refresh(*args, language=app.language if basketball else "en")
    elif basketball:
        requests.request(*args, language=app.language, game=game)
    else:
        requests.request(*args)


def followable_teams(panel_id: str, language: str) -> list[tuple[str, str]]:
    requests = _basketball_requests if panel_id == "basketball" else _requests
    return requests.teams(language)


def _toggle_favorite(app: Any, panel_id: str, sender: Any) -> None:
    handle_action(
        app,
        _current_view(app, panel_id),
        {
            "action": "set_score_favorite",
            "team": sender.representedObject(),
            "on": sender.state() == 0,
        },
    )


class FootballMenuTarget(NSObject):  # type: ignore[misc]
    app = objc.ivar()

    def toggleFavoriteTeam_(self, sender: Any) -> None:
        _toggle_favorite(self.app, "world_cup", sender)

    def selectFootballLeague_(self, sender: Any) -> None:
        view = _current_view(self.app)
        if view is not None and save_football_league(sender.representedObject()):
            _request(self.app, view)


class BasketballMenuTarget(NSObject):  # type: ignore[misc]
    app = objc.ivar()

    def toggleFavoriteTeam_(self, sender: Any) -> None:
        _toggle_favorite(self.app, "basketball", sender)

    def selectBasketballLeague_(self, sender: Any) -> None:
        view = _current_view(self.app, "basketball")
        if view is not None and save_basketball_league(sender.representedObject()):
            _request(self.app, view, "basketball")
