# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Coordinate panel-driven score requests on the native UI thread."""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from threading import Event, Thread

from panels.payload import _load_panel_html
from usage_common import basketball_scores
from usage_common.basketball_teams import CBA_TEAMS, NBA_TEAMS
from usage_common.football_scores import (
    ScoreFeed,
    football_favorites,
    football_league,
    football_projects_folded,
)
from usage_common.sportscore import Cancelled

type Dispatch = Callable[[Callable[[], None]], None]
type Reply = Callable[[str], None]
type IsCurrent = Callable[[], bool]
type PollGuard = Callable[[float], bool]
type Payload[Feed] = Callable[[Feed | None, _Request, PollGuard], dict[str, object]]


def inject_score_preferences(html: str) -> str:
    if "{{BASKETBALL_LEAGUE}}" in html:
        html = html.replace("{{BASKETBALL_LEAGUE}}", basketball_scores.basketball_league())
    if "{{FOOTBALL_LEAGUE}}" in html:
        html = html.replace("{{FOOTBALL_LEAGUE}}", football_league())
    if "{{WORLD_CUP_FOLDED}}" in html:
        html = html.replace("{{WORLD_CUP_FOLDED}}", str(int(football_projects_folded())))
    return html


@dataclass
class _Request:
    league: str
    language: str
    game: str | None
    favorites: tuple[str, ...]
    cancel: Event = field(default_factory=Event)
    callbacks: list[tuple[IsCurrent, Reply]] = field(default_factory=list)

    def current(self, league: str) -> bool:
        return (
            not self.cancel.is_set()
            and self.league == league
            and any(current() for current, _ in self.callbacks)
        )


def _script(callback: str, payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False)
    encoded = encoded.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return f"window.{callback}?.({encoded})"


class ScoreRequests[Feed]:
    def __init__(
        self,
        feed: Feed,
        league: Callable[[], str],
        callback: str,
        payload: Payload[Feed],
        favorites: Callable[[], list[str]],
    ) -> None:
        self.feed = feed
        self._league = league
        self._callback = callback
        self._payload = payload
        self._favorites = favorites
        self._game: str | None = None
        self._job: _Request | None = None

    def cancel(self) -> None:
        self._game = None
        if (job := self._job) is not None:
            job.cancel.set()

    def refresh(
        self, dispatch: Dispatch, current: IsCurrent, reply: Reply, *, language: str = "en"
    ) -> None:
        self.request(dispatch, current, reply, language=language, game=self._game)

    def request(
        self,
        dispatch: Dispatch,
        current: IsCurrent,
        reply: Reply,
        *,
        language: str = "en",
        game: str | None = None,
    ) -> None:
        if not current():
            return
        league = self._league()
        favorites = tuple(self._favorites())
        job = self._job
        if (
            job is not None
            and (job.language, job.game, job.favorites) == (language, game, favorites)
            and job.current(league)
        ):
            job.callbacks.append((current, reply))
            return
        self.cancel()
        self._game = game
        job = _Request(league, language, self._game, favorites, callbacks=[(current, reply)])
        self._job = job
        Thread(target=self._poll, args=(dispatch, job), daemon=True).start()

    def _poll(self, dispatch: Dispatch, job: _Request) -> None:
        def current(timeout: float) -> bool:
            ready = Event()

            def verify() -> None:
                if not job.current(self._league()):
                    job.cancel.set()
                ready.set()

            dispatch(verify)
            end = time.monotonic() + timeout
            while not job.cancel.is_set() and time.monotonic() < end:
                if ready.wait(min(0.05, max(0.0, end - time.monotonic()))):
                    return not job.cancel.is_set()
            if not job.cancel.is_set():
                raise TimeoutError
            return False

        script = None
        try:
            payload = self._payload(self.feed, job, current)
            script = _script(self._callback, payload)
        except Cancelled:
            pass
        except Exception:
            logging.getLogger(__name__).exception("Score poll failed for %s", job.league)
            payload = self._payload(None, job, current)
            script = _script(self._callback, payload)
        finally:
            dispatch(lambda: self._finish(job, script))

    def _finish(self, job: _Request, script: str | None) -> None:
        if self._job is not job:
            return
        self._job = None
        if script is not None and job.favorites == tuple(self._favorites()):
            for current, reply in job.callbacks:
                if not job.cancel.is_set() and job.league == self._league() and current():
                    reply(script)


def _football_payload(
    feed: ScoreFeed | None, job: _Request, current: PollGuard
) -> dict[str, object]:
    if feed is None:
        return {
            "league": job.league,
            "matches": [],
            "favorites": list(job.favorites),
            "nextPollMs": 60_000,
        }
    return feed.poll(job.league, cancel=job.cancel, current=current, favorites=job.favorites)


def _basketball_payload(
    feed: basketball_scores.ScoreFeed | None,
    job: _Request,
    current: PollGuard,
) -> dict[str, object]:
    if feed is None:
        return {
            "league": job.league,
            "cards": [],
            "selected": None,
            "favorites": list(job.favorites),
            "nextPollMs": 60_000,
        }
    return feed.poll_payload(
        job.league,
        cancel=job.cancel,
        current=current,
        language=job.language,
        favorites=job.favorites,
        game=job.game,
    )


_CLUB_LANGUAGES = ("zh-TW", "zh-CN", "en", "ja", "ko")
_CLUB_ROW = re.compile(
    r'^ +"([a-z0-9-]+)": (\[(?:"(?:[^"\\]|\\.)*", ){4}"(?:[^"\\]|\\.)*")', re.MULTILINE
)


@cache
def _club_names() -> dict[str, dict[str, str]]:
    # The panel's kit table is the only list of localized club names.
    return {
        slug: dict(zip(_CLUB_LANGUAGES, json.loads(names + "]"), strict=True))
        for slug, names in _CLUB_ROW.findall(_load_panel_html("world_cup.html"))
    }


class FootballRequests(ScoreRequests[ScoreFeed]):
    def __init__(self) -> None:
        super().__init__(
            ScoreFeed(),
            lambda: football_league(),
            "usageFootballScores",
            _football_payload,
            football_favorites,
        )

    def teams(self, language: str) -> list[tuple[str, str]]:
        clubs = _club_names()
        return [
            (slug, clubs[slug][language] if slug in clubs else slug.replace("-", " ").title())
            for slug in self.feed.ranked_teams(football_league())
        ]


class BasketballRequests(ScoreRequests[basketball_scores.ScoreFeed]):
    def __init__(self) -> None:
        super().__init__(
            basketball_scores.ScoreFeed(),
            basketball_scores.basketball_league,
            "usageBasketballScores",
            _basketball_payload,
            basketball_scores.basketball_favorites,
        )

    def teams(self, language: str) -> list[tuple[str, str]]:
        league = basketball_scores.basketball_league()
        teams = NBA_TEAMS if league == basketball_scores.DEFAULT_LEAGUE else CBA_TEAMS
        return sorted(
            ((slug, f"{team['abbr']}  {team['names'][language]}") for slug, team in teams.items()),
            key=lambda row: row[1],
        )
