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

from usage_common.football_scores import OFF, Cancelled, ScoreFeed, football_league

type Dispatch = Callable[[Callable[[], None]], None]
type Reply = Callable[[str], None]
type IsCurrent = Callable[[], bool]


@dataclass
class _Request:
    league: str
    cancel: Event = field(default_factory=Event)
    callbacks: list[tuple[IsCurrent, Reply]] = field(default_factory=list)

    def current(self) -> bool:
        return (
            not self.cancel.is_set()
            and self.league == football_league()
            and any(current() for current, _ in self.callbacks)
        )


def _script(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False)
    encoded = encoded.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    return f"window.usageFootballScores?.({encoded})"


class FootballRequests:
    def __init__(self) -> None:
        self.feed = ScoreFeed()
        self._job: _Request | None = None

    def cancel(self) -> None:
        if (job := self._job) is not None:
            job.cancel.set()

    def request(self, dispatch: Dispatch, current: IsCurrent, reply: Reply) -> None:
        if not current():
            return
        league = football_league()
        job = self._job
        if league != OFF and job is not None and job.league == league and job.current():
            job.callbacks.append((current, reply))
            return
        self.cancel()
        self._job = None
        if league == OFF:
            reply(_script(self.feed.poll(OFF)))
            return
        job = self._job = _Request(league, callbacks=[(current, reply)])
        Thread(target=self._poll, args=(dispatch, job), daemon=True).start()

    def _poll(self, dispatch: Dispatch, job: _Request) -> None:
        def current(timeout: float) -> bool:
            ready = Event()

            def verify() -> None:
                if not job.current():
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
            script = _script(self.feed.poll(job.league, cancel=job.cancel, current=current))
        except Cancelled:
            pass
        except Exception:
            logging.getLogger(__name__).exception("Football poll failed")
            script = _script({"league": job.league, "matches": [], "nextPollMs": 60_000})
        finally:
            dispatch(lambda: self._finish(job, script))

    def _finish(self, job: _Request, script: str | None) -> None:
        if self._job is not job:
            return
        self._job = None
        if script is not None:
            for current, reply in job.callbacks:
                if not job.cancel.is_set() and job.league == football_league() and current():
                    reply(script)
