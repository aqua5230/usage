# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Coordinate panel-driven score requests on the native UI thread."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event, Thread

from usage_common import basketball_scores
from usage_common.football_scores import OFF, ScoreFeed, football_league
from usage_common.sportscore import Cancelled

type Dispatch = Callable[[Callable[[], None]], None]
type Reply = Callable[[str], None]
type IsCurrent = Callable[[], bool]
type PollGuard = Callable[[float], bool]
type Payload[Feed] = Callable[[Feed | None, str, str, Event | None, PollGuard], dict[str, object]]


@dataclass
class _Request:
    league: str
    language: str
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
    ) -> None:
        self.feed = feed
        self._league = league
        self._callback = callback
        self._payload = payload
        self._job: _Request | None = None

    def cancel(self) -> None:
        if (job := self._job) is not None:
            job.cancel.set()

    def request(
        self, dispatch: Dispatch, current: IsCurrent, reply: Reply, *, language: str = "en"
    ) -> None:
        if not current():
            return
        league = self._league()
        job = self._job
        if league != OFF and job is not None and job.language == language and job.current(league):
            job.callbacks.append((current, reply))
            return
        self.cancel()
        self._job = None
        if league == OFF:
            reply(
                _script(
                    self._callback, self._payload(self.feed, OFF, language, None, lambda _: True)
                )
            )
            return
        job = self._job = _Request(league, language, callbacks=[(current, reply)])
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
            payload = self._payload(self.feed, job.league, job.language, job.cancel, current)
            script = _script(self._callback, payload)
        except Cancelled:
            pass
        except Exception:
            logging.getLogger(__name__).exception("Score poll failed for %s", job.league)
            payload = self._payload(None, job.league, job.language, None, current)
            script = _script(self._callback, payload)
        finally:
            dispatch(lambda: self._finish(job, script))

    def _finish(self, job: _Request, script: str | None) -> None:
        if self._job is not job:
            return
        self._job = None
        if script is not None:
            for current, reply in job.callbacks:
                if not job.cancel.is_set() and job.league == self._league() and current():
                    reply(script)


def _football_payload(
    feed: ScoreFeed | None, league: str, _language: str, cancel: Event | None, current: PollGuard
) -> dict[str, object]:
    if feed is None:
        return {"league": league, "matches": [], "nextPollMs": 60_000}
    if league == OFF:
        return feed.poll(OFF)
    return feed.poll(league, cancel=cancel, current=current)


def _basketball_payload(
    feed: basketball_scores.ScoreFeed | None,
    league: str,
    language: str,
    cancel: Event | None,
    current: PollGuard,
) -> dict[str, object]:
    if league == OFF:
        return {"league": OFF, "card": None, "nextPollMs": None}
    if feed is None:
        return {"league": league, "card": None, "nextPollMs": 60_000}
    card, next_poll_ms = feed.poll_with_schedule(
        league, cancel=cancel, current=current, language=language
    )
    return {"league": league, "card": card, "nextPollMs": next_poll_ms}


class FootballRequests(ScoreRequests[ScoreFeed]):
    def __init__(self) -> None:
        super().__init__(
            ScoreFeed(), lambda: football_league(), "usageFootballScores", _football_payload
        )


class BasketballRequests(ScoreRequests[basketball_scores.ScoreFeed]):
    def __init__(self) -> None:
        super().__init__(
            basketball_scores.ScoreFeed(),
            basketball_scores.basketball_league,
            "usageBasketballScores",
            _basketball_payload,
        )
