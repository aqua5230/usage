# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Shared SportScore transport, cache and poll lifecycle."""

from __future__ import annotations

import gzip
import io
import json
import logging
import math
import re
import time
import zlib
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, wait
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from threading import BoundedSemaphore, Event, Lock, Thread
from typing import Any, Protocol, Self
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

SPORTSCORE_URL = "https://sportscore.com/"
API_ROOT = SPORTSCORE_URL + "api/v1/"
# SportScore asks programs to give their name; unnamed ones share a much smaller limit.
USER_AGENT = "usage/0.9 (+https://getusage.app)"
MAX_BYTES = 2 * 1024 * 1024
MIN_POLL = 55
LIVE_POLL = 60
IDLE_POLL = 600
RECENT_FINAL = 6 * 3600
_TEAM_SLUG = re.compile(r"[a-z0-9-]{1,80}")
_MAX_FAVORITES = 30

type Row = dict[str, Any]


def _choice(key: str, leagues: tuple[str, ...], default: str) -> str:
    value = _load_preferences().get(key)
    return value if isinstance(value, str) and value in leagues else default


def _save_choice(key: str, value: object, leagues: tuple[str, ...]) -> bool:
    if not isinstance(value, str) or value not in leagues:
        return False
    _save_pref(key, value)
    return True


def _folded(key: str) -> bool:
    return _load_preferences().get(key) is True


def _save_folded(key: str, value: object) -> None:
    if isinstance(value, bool):
        _save_pref(key, value)


def _save_pref(key: str, value: str | bool | list[str]) -> None:
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        prefs[key] = value
        _save_preferences(prefs)


def _favorites(key: str) -> list[str]:
    value = _load_preferences().get(key)
    if not isinstance(value, list) or len(value) > _MAX_FAVORITES:
        return []
    if any(not isinstance(slug, str) or not _TEAM_SLUG.fullmatch(slug) for slug in value):
        return []
    return list(dict.fromkeys(value))


def _save_favorite(key: str, team: object, on: object) -> bool:
    if not isinstance(team, str) or not _TEAM_SLUG.fullmatch(team) or not isinstance(on, bool):
        return False
    with PREFERENCES_LOCK:
        favorites = _favorites(key)
        if on:
            if team in favorites:
                return True
            if len(favorites) >= _MAX_FAVORITES:
                return False
            favorites.append(team)
        elif team in favorites:
            favorites.remove(team)
        else:
            return True
        _save_pref(key, favorites)
    return True


def _tier(
    match: Row, favorites: tuple[str, ...], state: str, wall: float, ended: float | None
) -> int:
    favorite = match["home_slug"] in favorites or match["away_slug"] in favorites
    if state in ("live", "half", "pens"):
        return 0 if favorite else 2
    if favorite and (
        state == "done"
        and ended is not None
        and 0 <= wall - ended <= RECENT_FINAL
        or state == "next"
        and 0 <= _kickoff(match) - wall <= 12 * 3600
    ):
        return 1
    return 3


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def _fetch(
    path: str,
    check: Callable[[], None] = lambda: None,
    *,
    opener: Callable[..., Any] = build_opener,
    api_root: str = API_ROOT,
    user_agent: str = USER_AGENT,
    max_bytes: int = MAX_BYTES,
) -> object:
    if re.fullmatch(r"(fixtures|standings|match|team)/\?[^\s#]+", path) is None:
        raise ValueError("Invalid SportScore endpoint")
    headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip"}
    request = Request(api_root + path, headers=headers)
    check()
    with opener(_NoRedirect()).open(request, timeout=12) as response:
        raw = bytearray()
        while len(raw) <= max_bytes:
            check()
            part = response.read1(min(65536, max_bytes + 1 - len(raw)))
            if not part:
                break
            raw.extend(part)
        if len(raw) > max_bytes:
            raise ValueError("SportScore response exceeds size limit")
        if response.headers.get("Content-Encoding", "").strip().lower() != "gzip":
            return json.loads(raw)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        body = stream.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise ValueError("SportScore response exceeds decompressed size limit")
    return json.loads(body)


def _rows(value: object) -> list[Row]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _number(value: object) -> float | None:
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            number = float(value)
            return number if math.isfinite(number) else None
        except (ValueError, OverflowError):
            pass
    return None


def _integer(value: object, limit: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        number = Decimal(value) if isinstance(value, str) else value
        return int(number) if 0 <= number <= limit and number == int(number) else None
    except InvalidOperation:
        return None


def _timestamp(value: object) -> float | None:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return None


def _revision(value: object) -> int | None:
    number = _number(value)
    if number is not None:
        milliseconds = number * 1000 if abs(number) < 1e12 else number
        return int(milliseconds) if 0 <= milliseconds < 253402300800000 else None
    stamp = _timestamp(value)
    return int(stamp * 1000) if stamp is not None else None


def _match(value: object, league: str) -> Row | None:
    if not isinstance(value, dict) or value.get("competition_slug", league) != league:
        return None
    fields = ("url", "time", "home", "away", "home_slug", "away_slug", "status")
    if any(not isinstance(value.get(key), str) or not value[key] for key in fields):
        return None
    stamp = _timestamp(value["time"])
    if value["url"].strip("/") and stamp is not None:
        try:
            return {**value, "time": datetime.fromtimestamp(stamp, UTC).isoformat()}
        except (ValueError, OverflowError, OSError):
            pass
    return None


def _kickoff(match: Row) -> float:
    return _timestamp(match["time"]) or 0.0


def _retry_after(value: str, now: float) -> float | None:
    try:
        if value.strip().lstrip("-").isdigit():
            return min(86400, max(60, float(value)))
        parsed = parsedate_to_datetime(value)
        stamp = (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).timestamp()
        return min(86400, max(60, stamp - now))
    except (ValueError, OverflowError, OSError):
        return None


@dataclass
class _Cache:
    days: dict[str, tuple[float, list[Row]]] = field(default_factory=dict)
    last_poll: float = -math.inf
    resume_at: float = 0

    def draft(self) -> Self:
        return replace(self, days=self.days.copy())

    def prune_days(self, started: float) -> None:
        self.days = {day: cache for day, cache in self.days.items() if started - cache[0] < 86400}


class _Budget:
    def __init__(self) -> None:
        self.lock = Lock()
        self.slots = BoundedSemaphore(2)
        self.requests: deque[float] = deque()
        self.rate_until = 0.0

    def quota_until(self, now: float) -> float:
        while self.requests and self.requests[0] <= now - 86400:
            self.requests.popleft()
        minute = self.requests[-40] + 60 if len(self.requests) >= 40 else 0
        daily = self.requests[0] + 86400 if len(self.requests) >= 6000 else 0
        return max(minute, daily)

    def available(self, now: float) -> float:
        return max(self.quota_until(now), self.rate_until)


_SHARED_BUDGET = _Budget()


class Cancelled(Exception):
    """The panel no longer owns this poll."""


class _Batch:
    def __init__(
        self, feed: _Feed[Any], cancel: Event, current: Callable[[float], bool], wall: float
    ) -> None:
        self.feed, self.cancel, self.current = feed, cancel, current
        self.wall, self.started = wall, feed._monotonic()
        self.deadline = self.started + 30
        self.error: str | None = None
        self.limited = False
        self.rate_applied = False
        self.blocked = 0.0
        self.sent = False
        self.answered = False
        self.attempted = 0

    def check(self, deadline: float | None = None) -> None:
        if self.cancel.is_set():
            raise Cancelled
        if self.feed._monotonic() >= (self.deadline if deadline is None else deadline):
            raise TimeoutError

    def guard(self, deadline: float | None = None) -> None:
        deadline = self.deadline if deadline is None else deadline
        self.check(deadline)
        if not self.current(deadline - self.feed._monotonic()):
            raise Cancelled
        self.check(deadline)

    def get(self, endpoint: str, *, deadline: float | None = None, **params: str) -> Row | None:
        until = self.deadline if deadline is None else deadline

        def check() -> None:
            self.check(until)

        check()
        feed = self.feed
        budget = feed._budget
        if self.blocked or self.limited:
            return None
        self.guard(until)
        if not budget.slots.acquire(blocking=False):
            self.blocked = feed._monotonic() + 5
            return None
        result: Future[object] = Future()

        def send() -> None:
            data, failure = None, None
            try:
                check()
                with budget.lock:
                    now = feed._monotonic()
                    blocked = budget.available(now)
                    self.blocked = blocked if blocked > now else 0
                    if not self.blocked:
                        budget.requests.append(now)
                        self.sent = True
                if not self.blocked:
                    check()
                    self.attempted += 1
                    path = f"{endpoint}/?" + urlencode({"sport": feed._sport, **params})
                    data = feed._send(path, check)
            except Exception as exc:
                failure = exc
                if isinstance(exc, HTTPError):
                    header = exc.headers.get("Retry-After", "") if exc.headers else ""
                    with budget.lock:
                        received = feed._monotonic()
                        delay = _retry_after(header, self.wall + received - self.started)
                        if exc.code == 429:
                            feed._rate_delay = min(1800, feed._rate_delay * 2)
                            if delay is None:
                                delay = feed._rate_delay
                            self.rate_applied = True
                        if delay is not None:
                            budget.rate_until = max(budget.rate_until, received + delay)
                    exc.close()
            finally:
                budget.slots.release()
                if failure is not None:
                    result.set_exception(failure)
                else:
                    result.set_result(data)

        Thread(target=send, daemon=True).start()
        while not result.done():
            check()
            wait((result,), timeout=max(0.0, min(0.05, until - feed._monotonic())))
        check()
        try:
            data = result.result()
        except HTTPError as exc:
            self.error = f"HTTP {exc.code}"
            self.limited = exc.code in (429, 503) or budget.rate_until > feed._monotonic()
            return None
        except (OSError, HTTPException, ValueError, EOFError, RecursionError, zlib.error) as exc:
            self.error = type(exc).__name__
            return None
        if not self.blocked and not isinstance(data, dict):
            self.error = "Expected SportScore object"
        if not isinstance(data, dict):
            return None
        self.answered = True
        return data


class _NativeFetch(Protocol):
    def __call__(self, path: str, check: Callable[[], None] = ..., /) -> object: ...


class _Feed[CacheT: _Cache](ABC):
    _sport: str

    def __init__(
        self,
        fetch: Callable[[str], object],
        native_fetch: _NativeFetch,
        clock: Callable[[], float],
        monotonic: Callable[[], float],
        cache_type: type[CacheT],
        logger: logging.Logger,
    ) -> None:
        self._send = native_fetch if fetch is native_fetch else lambda path, _: fetch(path)
        self._clock, self._monotonic, self._cache_type = clock, monotonic, cache_type
        self._logger = logger
        self._lock = Lock()
        # Injected transports and clocks use an isolated budget.
        self._budget = (
            _SHARED_BUDGET if fetch is native_fetch and monotonic is time.monotonic else _Budget()
        )
        self._requests = self._budget.requests
        self._leagues: dict[str, CacheT] = {}
        self._retry_until = 0.0
        self._rate_delay = self._retry_delay = 30
        self._logged_error: str | None = None
        self._revision = 0

    @abstractmethod
    def _collect(
        self,
        batch: _Batch,
        state: CacheT,
        league: str,
        favorites: tuple[str, ...],
        game: str | None,
    ) -> None: ...

    def _collect_missing_detail(
        self, batch: _Batch, state: CacheT, league: str, game: str
    ) -> CacheT:
        return state

    @abstractmethod
    def _reply(
        self,
        league: str,
        state: CacheT,
        wall: float,
        now: float,
        blocked: float,
        quota: float,
        favorites: tuple[str, ...],
        game: str | None,
    ) -> Row: ...

    def _fixtures(
        self,
        batch: _Batch,
        state: _Cache,
        league: str,
        day: str,
        ttl: int,
    ) -> tuple[list[Row], bool]:
        cached_at, cached = state.days.get(day, (-math.inf, []))
        if batch.started - cached_at < ttl:
            return cached, False
        data = batch.get("fixtures", competition=league, date=day)
        if batch.started - cached_at >= 86400:
            cached = []
        if data is None:
            return cached, False
        if not isinstance(data.get("matches"), list):
            batch.error = "Invalid fixtures"
            return cached, False
        matches = [match for row in data["matches"] if (match := _match(row, league)) is not None]
        state.days[day] = (self._monotonic(), matches)
        return matches, True

    def _poll(
        self,
        league: str,
        now: float | None = None,
        *,
        cancel: Event | None = None,
        current: Callable[[float], bool] = lambda _: True,
        favorites: tuple[str, ...] = (),
        game: str | None = None,
    ) -> Row:
        batch = _Batch(self, cancel or Event(), current, self._clock() if now is None else now)
        with self._lock:
            if batch.cancel.is_set():
                raise Cancelled
            started = self._monotonic()
            state = self._leagues.setdefault(league, self._cache_type())
            with self._budget.lock:
                blocked = max(self._budget.available(started), self._retry_until, state.resume_at)
            full = started >= state.last_poll + MIN_POLL
            if started >= blocked and (full or game is not None):
                # Publish only after the batch and its panel ownership have been verified.
                try:
                    if full:
                        draft = state.draft()
                        self._collect(batch, draft, league, favorites, game)
                    else:
                        assert game is not None
                        draft = self._collect_missing_detail(batch, state, league, game)
                    if draft is not state:
                        batch.guard()
                except TimeoutError:
                    if batch.cancel.is_set():
                        raise Cancelled from None
                    return self._reply(
                        league,
                        state,
                        batch.wall,
                        self._monotonic(),
                        started + MIN_POLL,
                        0,
                        favorites,
                        game,
                    )
                else:
                    state = self._leagues[league] = draft
                finally:
                    if full and batch.sent:
                        state.last_poll = started
                state.resume_at = batch.blocked
                if batch.limited:
                    if not batch.rate_applied:
                        with self._budget.lock:
                            self._rate_delay = min(1800, self._rate_delay * 2)
                            if self._budget.rate_until <= started:
                                self._budget.rate_until = self._monotonic() + self._rate_delay
                elif batch.error:
                    # A live card expires after 180 seconds, so one failed part must not outlast it.
                    longest = 120 if batch.answered else 600
                    self._retry_delay = min(longest, self._retry_delay * 2)
                    self._retry_until = self._monotonic() + self._retry_delay
                elif not batch.blocked and batch.sent:
                    with self._budget.lock:
                        self._rate_delay = 30
                    self._retry_delay = 30
                    self._retry_until = 0
                if (batch.sent or batch.error) and batch.error != self._logged_error:
                    if batch.error:
                        self._logger.warning("SportScore request failed: %s", batch.error)
                    self._logged_error = batch.error
            if batch.cancel.is_set():
                raise Cancelled
            ended = self._monotonic()
            with self._budget.lock:
                quota = self._budget.quota_until(ended)
                blocked = max(quota, self._budget.rate_until, self._retry_until, state.resume_at)
            wall = self._clock() if now is None else now
            reply = self._reply(league, state, wall, ended, blocked, quota, favorites, game)
            # Any wait (quota, rate limit, retry after an error) with nothing to show is a queue,
            # not a day without games.
            if blocked > ended and not (reply.get("matches") or reply.get("cards")):
                reply["waiting"] = True
            return reply
