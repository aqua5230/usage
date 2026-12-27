# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""In-memory SportScore feed shared by the desktop panels."""

from __future__ import annotations

import gzip
import io
import json
import logging
import math
import re
import time
import zlib
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, wait
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from datetime import time as midnight
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from threading import BoundedSemaphore, Event, Lock, Thread
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

LEAGUES = (
    "english-premier-league",
    "spanish-la-liga",
    "italian-serie-a",
    "bundesliga",
    "french-ligue-1",
    "uefa-champions-league",
)
OFF = "off"
DEFAULT_LEAGUE = LEAGUES[0]
LEAGUE_KEY = "usage.footballLeague"
FOLDED_KEY = "usage.worldCupProjectsFolded"
SPORTSCORE_URL = "https://sportscore.com/"
API_ROOT = SPORTSCORE_URL + "api/v1/"
# SportScore asks programs to give their name; unnamed ones share a much smaller limit.
USER_AGENT = "usage/0.9 (+https://getusage.app)"
MAX_BYTES = 2 * 1024 * 1024
LIVE = {"live", "half", "pens"}
STATES = {
    "finished": "done",
    "upcoming": "next",
    "postponed": "off",
    "abandoned": "void",
    "cancelled": "void",
    "suspended": "void",
}
KINDS = {"Goal": "goal", "Own goal": "own", "Penalty goal": "pen", "Red card": "red"}
SCORE_FIELDS = (
    "status",
    "status_text",
    "live_minute",
    "home_score",
    "away_score",
    "home_shootout_score",
    "away_shootout_score",
)
logger = logging.getLogger(__name__)

type Row = dict[str, Any]


def football_league() -> str:
    value = _load_preferences().get(LEAGUE_KEY)
    return value if isinstance(value, str) and value in (*LEAGUES, OFF) else DEFAULT_LEAGUE


def save_football_league(value: object) -> bool:
    if not isinstance(value, str) or value not in (*LEAGUES, OFF):
        return False
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        prefs[LEAGUE_KEY] = value
        _save_preferences(prefs)
    return True


def football_projects_folded() -> bool:
    return _load_preferences().get(FOLDED_KEY) is True


def save_football_projects_folded(value: object) -> None:
    if isinstance(value, bool):
        with PREFERENCES_LOCK:
            prefs = _load_preferences()
            prefs[FOLDED_KEY] = value
            _save_preferences(prefs)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def _fetch(path: str, check: Callable[[], None] = lambda: None) -> object:
    if re.fullmatch(r"(fixtures|standings|match|team)/\?[^\s#]+", path) is None:
        raise ValueError("Invalid SportScore endpoint")
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    request = Request(API_ROOT + path, headers=headers)
    check()
    with build_opener(_NoRedirect()).open(request, timeout=12) as response:
        raw = bytearray()
        while len(raw) <= MAX_BYTES:
            check()
            part = response.read1(min(65536, MAX_BYTES + 1 - len(raw)))
            if not part:
                break
            raw.extend(part)
        if len(raw) > MAX_BYTES:
            raise ValueError("SportScore response exceeds size limit")
        if response.headers.get("Content-Encoding", "").strip().lower() != "gzip":
            return json.loads(raw)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        body = stream.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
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


def _minute(value: object) -> int | str | None:
    if isinstance(value, str) and re.fullmatch(r"(?:HT|PEN|[0-9]{1,3}\+[0-9]{1,3})", value):
        return value
    return _integer(value, 999)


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


def _scalar(value: object) -> str | int | None:
    return value if isinstance(value, str) else _integer(value, 999)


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


def _convert(match: Row, ranks: dict[str, Row], rev: int) -> Row:
    minute = _minute(match.get("live_minute"))
    status_text = str(match.get("status_text") or "").lower()
    if match.get("live_minute") is None and "penalt" in status_text and "goal" not in status_text:
        minute = "PEN"
    status = match["status"].lower()
    state = STATES.get(status, "off")
    if status == "live":
        state = {"HT": "half", "PEN": "pens"}.get(str(minute), "live")
    stats: dict[str, tuple[int | None, int | None]] = {}
    for row in _rows(match.get("stats")):
        label = row.get("label")
        if isinstance(label, str):
            limit = 100 if label == "Ball Possession" else 999
            stats.setdefault(
                label, (_integer(row.get("home"), limit), _integer(row.get("away"), limit))
            )
    incidents = [
        row
        for row in _rows(match.get("incidents"))
        if row.get("side") in ("home", "away") and isinstance(row.get("type"), str)
    ]

    def side(name: str, index: int) -> Row:
        slug = match[f"{name}_slug"]
        types = [row["type"].lower() for row in incidents if row["side"] == name]
        counts = {
            key: stats.get(label, (0, 0))[index]
            for key, label in (
                ("attacks", "Attacks"),
                ("danger", "Dangerous Attacks"),
                ("on", "Shots on Target"),
                ("off", "Shots off Target"),
                ("corners", "Corners"),
            )
        }
        counts.update(
            yellow=_integer(sum(t.startswith("yellow") for t in types), 999),
            red=_integer(sum("red" in t for t in types), 999),
            subs=_integer(sum(t.startswith("sub") for t in types), 999),
        )
        return {
            "name": match[name],
            "slug": slug,
            "score": _integer(match.get(f"{name}_score"), 99),
            "pens": _integer(match.get(f"{name}_shootout_score"), 99),
            "rank": ranks.get(slug),
            "count": counts,
        }

    weather = match.get("weather")
    code = (_integer(weather.get("code"), 999) if isinstance(weather, dict) else None) or 0
    # The feed leaves a row out while both sides are still at zero.
    ball, shots = stats.get("Ball Possession"), stats.get("Shots on Target", (0, 0))
    summary = (
        {"ball": list(ball), "shots": list(shots)}
        if (ball and None not in (*ball, *shots))
        else None
    )
    round_text = re.search(r"[0-9]+", str(_scalar(match.get("round")) or ""))
    round_number = _integer(round_text[0], 999) if round_text else None
    return {
        "id": match["url"],
        "rev": rev,
        "extra": bool(re.search("extra|overtime", status_text)),
        "home": side("home", 0),
        "away": side("away", 1),
        "weather": "snow" if 71 <= code <= 77 else "rain" if 51 <= code <= 99 else "",
        "state": state,
        "minute": minute,
        "kickoff": match["time"],
        "venue": _scalar(match.get("venue")),
        "round": str(round_number) if round_number is not None else None,
        "events": [
            {
                "side": row["side"],
                "minute": _minute(row.get("time")),
                "player": _scalar(row.get("player")),
                "kind": KINDS.get(row["type"], "goal" if row.get("is_goal") is True else "red"),
            }
            for row in incidents
            if row.get("is_goal") is True
            or ("is_goal" not in row and row["type"] in KINDS)
            or "red" in row["type"].lower()
        ],
        "stats": summary,
    }


def _kickoff(match: Row) -> float:
    return _timestamp(match["time"]) or 0.0


def _next_match(matches: list[Row], now: float) -> Row | None:
    return min(
        (m for m in matches if m["status"].lower() == "upcoming" and _kickoff(m) > now),
        key=_kickoff,
        default=None,
    )


def _retry_after(value: str, now: float) -> float | None:
    try:
        if value.strip().lstrip("-").isdigit():
            return min(86400, max(60, float(value)))
        parsed = parsedate_to_datetime(value)
        stamp = (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).timestamp()
        return min(86400, max(60, stamp - now))
    except (ValueError, OverflowError, OSError):
        return None


@dataclass(frozen=True)
class _Detail:
    raw: Row
    card: Row
    version: int | None
    source: int | None
    source_until: float
    seen: float
    after_kickoff: bool
    checked: float
    finished: bool


@dataclass
class _League:
    days: dict[str, tuple[float, list[Row]]] = field(default_factory=dict)
    ranks: dict[str, Row] = field(default_factory=dict)
    ranks_until: float = 0
    future: Row | None = None
    future_until: float = 0
    details: dict[str, _Detail] = field(default_factory=dict)
    matches: list[_Detail] = field(default_factory=list)
    last_poll: float = -math.inf
    resume_at: float = 0


class Cancelled(Exception):
    """The panel no longer owns this poll."""


class _Batch:
    def __init__(
        self, feed: ScoreFeed, cancel: Event, current: Callable[[float], bool], wall: float
    ) -> None:
        self.feed, self.cancel, self.current = feed, cancel, current
        self.wall, self.started = wall, feed._monotonic()
        self.deadline = self.started + 30
        self.error: str | None = None
        self.limited = False
        self.blocked = 0.0
        self.sent = False
        self.attempted = 0

    def check(self) -> None:
        if self.cancel.is_set():
            raise Cancelled
        if self.feed._monotonic() >= self.deadline:
            raise TimeoutError

    def guard(self) -> None:
        self.check()
        if not self.current(self.deadline - self.feed._monotonic()):
            raise Cancelled
        self.check()

    def get(self, endpoint: str, **params: str) -> Row | None:
        self.check()
        feed = self.feed
        if self.blocked or self.limited:
            return None
        self.guard()
        if not feed._slots.acquire(blocking=False):
            self.blocked = feed._monotonic() + 5
            return None
        result: Future[object] = Future()

        def send() -> None:
            data, failure = None, None
            try:
                self.check()
                with feed._budget_lock:
                    now = feed._monotonic()
                    blocked = feed._available(now)
                    self.blocked = blocked if blocked > now else 0
                    if not self.blocked:
                        feed._requests.append(now)
                        self.sent = True
                if not self.blocked:
                    self.check()
                    self.attempted += 1
                    path = f"{endpoint}/?" + urlencode({"sport": "football", **params})
                    data = feed._send(path, self.check)
            except Exception as exc:
                failure = exc
                if isinstance(exc, HTTPError):
                    header = exc.headers.get("Retry-After", "") if exc.headers else ""
                    with feed._budget_lock:
                        received = feed._monotonic()
                        delay = _retry_after(header, self.wall + received - self.started)
                        if delay is not None:
                            feed._rate_until = max(feed._rate_until, received + delay)
                    exc.close()
            finally:
                feed._slots.release()
                if failure is not None:
                    result.set_exception(failure)
                else:
                    result.set_result(data)

        Thread(target=send, daemon=True).start()
        while not result.done():
            self.check()
            wait((result,), timeout=max(0.0, min(0.05, self.deadline - feed._monotonic())))
        self.check()
        try:
            data = result.result()
        except HTTPError as exc:
            self.error = f"HTTP {exc.code}"
            self.limited = exc.code in (429, 503) or feed._rate_until > feed._monotonic()
            return None
        except (OSError, HTTPException, ValueError, EOFError, RecursionError, zlib.error) as exc:
            self.error = type(exc).__name__
            return None
        if not self.blocked and not isinstance(data, dict):
            self.error = "Expected SportScore object"
        return data if isinstance(data, dict) else None


class ScoreFeed:
    def __init__(
        self,
        fetch: Callable[[str], object] = _fetch,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._send = _fetch if fetch is _fetch else lambda path, _: fetch(path)
        self._clock, self._monotonic = clock, monotonic
        self._lock, self._budget_lock = Lock(), Lock()
        # Keep a slot for a new selection if the old socket is still blocked.
        self._slots = BoundedSemaphore(2)
        self._leagues: dict[str, _League] = {}
        self._requests: deque[float] = deque()
        self._rate_until = self._retry_until = 0.0
        self._rate_delay = self._retry_delay = 30
        self._logged_error: str | None = None
        self._revision = 0

    def _quota_until(self, now: float) -> float:
        while self._requests and self._requests[0] <= now - 86400:
            self._requests.popleft()
        minute = self._requests[-40] + 60 if len(self._requests) >= 40 else 0
        daily = self._requests[0] + 86400 if len(self._requests) >= 6000 else 0
        return max(minute, daily)

    def _available(self, now: float) -> float:
        return max(self._quota_until(now), self._rate_until)

    def _fixtures(
        self,
        batch: _Batch,
        state: _League,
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

    def _standings(self, batch: _Batch, state: _League, league: str) -> None:
        if batch.started < state.ranks_until:
            return
        data = batch.get("standings", slug=league)
        if data is None:
            return
        tables = _rows(data.get("tables"))
        if not tables or not isinstance(tables[0].get("rows"), list):
            batch.error = "Invalid standings"
            return
        ranks = {}
        for row in _rows(tables[0]["rows"]):
            slug, pos, pts = (
                row.get("team_slug"),
                _integer(row.get("pos"), 999),
                _integer(row.get("pts"), 999),
            )
            if isinstance(slug, str) and pos is not None and pts is not None:
                ranks[slug] = {"pos": pos, "pts": pts}
        state.ranks, state.ranks_until = ranks, self._monotonic() + 3600

    def _detail(
        self,
        batch: _Batch,
        state: _League,
        league: str,
        fixture: Row,
        fresh: bool,
    ) -> _Detail:
        batch.check()
        url, kickoff = fixture["url"], _kickoff(fixture)
        old = state.details.get(url)
        raw = old.raw if old else fixture
        version = old.version if old else None
        source = old.source if old else _revision(fixture.get("updated"))
        checked = old.checked if old else -math.inf
        finished = old.finished if old else False
        status = fixture["status"].lower()
        final = old is not None and old.finished and batch.wall >= kickoff + 18000
        can_wait = raw["status"].lower() == status and (
            status == "finished" or status == "upcoming" and kickoff > batch.wall
        )
        cached = final or (can_wait and batch.started - checked < 600)
        attempts = batch.attempted
        data = None if cached else batch.get("match", id=url.rstrip("/").rsplit("/", 1)[-1])
        match = _match(data.get("match"), league) if data is not None else None
        if match is not None and match["url"] != url:
            match = None
        now = self._monotonic()
        if attempts != batch.attempted:
            checked = now
        if match is not None:
            incoming = _revision(match.get("updated", data and data.get("updated")))
            if version is None or incoming is not None and incoming >= version:
                raw, source, version = match, incoming, incoming
                finished = raw["status"].lower() == "finished"
        elif not cached and fresh:
            core = {key: fixture[key] for key in SCORE_FIELDS if key in fixture}
            changed = any(raw.get(key) != value for key, value in core.items())
            fixture_version = _revision(fixture.get("updated"))
            if changed:
                raw, finished = {**raw, **core}, False
            if fixture_version is not None and (
                changed or source is None or fixture_version > source
            ):
                source = fixture_version
                version = max(version or 0, fixture_version)
        if match is None and data is not None:
            batch.error = "Invalid match detail"
        observed = fresh or match is not None
        seen = now if observed else old.seen if old else -math.inf
        after_kickoff = (
            batch.wall + now - batch.started >= kickoff
            if observed
            else bool(old and old.after_kickoff)
        )
        source_until = (
            batch.started + (source / 1000 - batch.wall + 900) if source is not None else math.inf
        )
        if old and source == old.source:
            source_until = old.source_until
        card = _convert(raw, state.ranks, old.card["rev"] if old else 0)
        if old is None or card != old.card:
            self._revision += 1
            card["rev"] = self._revision
        entry = _Detail(
            raw, card, version, source, source_until, seen, after_kickoff, checked, finished
        )
        state.details[url] = entry
        return entry

    def _search(
        self,
        batch: _Batch,
        state: _League,
        league: str,
        today: datetime,
        seen: list[Row],
    ) -> tuple[Row | None, bool]:
        if batch.started < state.future_until and (
            state.future is None or _kickoff(state.future) > batch.wall
        ):
            return state.future, False
        future, fresh = _next_match(seen, batch.wall), False
        for offset in range(2, 8):
            if future is not None or batch.blocked or batch.limited:
                break
            day = (today + timedelta(days=offset)).date().isoformat()
            rows, fresh = self._fixtures(batch, state, league, day, 21600)
            future = _next_match(rows, batch.wall)
        leader = next((slug for slug, rank in state.ranks.items() if rank["pos"] == 1), None)
        if future is None and leader is not None:
            data = batch.get("team", slug=leader, limit="10")
            if data is not None:
                if not isinstance(data.get("matches"), list):
                    batch.error = "Invalid team fixtures"
                candidates = [
                    match
                    for row in _rows(data.get("matches"))
                    if row.get("competition_slug") == league
                    and (match := _match(row, league)) is not None
                ]
                hint = _next_match(candidates, batch.wall)
                if hint is not None:
                    day = datetime.fromtimestamp(_kickoff(hint), UTC).date().isoformat()
                    rows, fresh = self._fixtures(batch, state, league, day, 21600)
                    future = _next_match(rows, batch.wall)
        if future is not None or not (batch.error or batch.blocked):
            state.future, state.future_until = future, batch.started + 21600
        return future, fresh

    def _collect(self, batch: _Batch, state: _League, league: str) -> None:
        today = datetime.fromtimestamp(batch.wall, UTC)
        self._standings(batch, state, league)
        seen: dict[str, tuple[Row, bool]] = {}
        for offset in (-1, 0, 1):
            day = (today + timedelta(days=offset)).date().isoformat()
            rows, fresh = self._fixtures(batch, state, league, day, 600 if offset else 0)
            for row in rows:
                if fresh or row["url"] not in seen:
                    seen[row["url"]] = row, fresh
        state.days = {
            day: cache for day, cache in state.days.items() if batch.started - cache[0] < 86400
        }
        state.details = {
            url: entry
            for url, entry in state.details.items()
            if url in seen
            or entry.finished
            or batch.started - max(entry.seen, entry.checked) < 21600
        }
        matches = [
            self._detail(batch, state, league, row, fresh)
            for row, fresh in seen.values()
            if row["status"].lower() == "live" or -50400 < _kickoff(row) - batch.wall < 86400
        ]
        if not any(m.card["state"] == "next" and _kickoff(m.raw) > batch.wall for m in matches):
            future, fresh = self._search(batch, state, league, today, [r for r, _ in seen.values()])
            if future is not None and all(m.raw["url"] != future["url"] for m in matches):
                matches.append(self._detail(batch, state, league, future, fresh))
        finished = [url for url, entry in state.details.items() if entry.finished]
        for url in finished[:-40]:
            state.details.pop(url)
        order = {"live": 0, "half": 0, "pens": 0, "next": 1, "done": 2}
        state.matches = sorted(
            matches, key=lambda m: (order.get(m.card["state"], 3), _kickoff(m.raw))
        )

    def _reply(
        self, league: str, state: _League, wall: float, now: float, blocked: float, quota: float
    ) -> Row:
        matches = []
        expiry = kickoff = detail_due = math.inf
        fast = False
        for entry in state.matches:
            status = entry.card["state"]
            start = _kickoff(entry.raw)
            if status in LIVE:
                until = min(entry.seen + 180, entry.source_until)
                if entry.source is not None:
                    until = min(until, now + (entry.source / 1000 + 900 - wall))
                if now > until:
                    continue
                expiry, fast = min(expiry, until + 0.001), True
            elif status == "next":
                if wall >= start + 900 and (not entry.after_kickoff or now >= entry.seen + 900):
                    continue
                if wall < start + 900:
                    expiry = min(expiry, now + (start + 900 - wall))
                else:
                    expiry = min(expiry, entry.seen + 900)
                if start - wall >= -900:
                    kickoff = min(kickoff, start - wall)
            elif status == "done" and start + 18000 > wall:
                detail_due = min(detail_due, entry.checked + 600)
            matches.append(entry.card)
        fast = fast or kickoff <= 600
        local_date = datetime.fromtimestamp(wall).date() + timedelta(days=1)
        midnight_in = datetime.combine(local_date, midnight()).timestamp() - wall
        regular = min(state.last_poll + (60 if fast else 600), now + midnight_in, detail_due)
        if not fast:
            regular = min(regular, now + kickoff - 600)
        earliest = max(blocked, state.last_poll + 55)
        target = max(earliest, regular) if blocked <= now else earliest
        if quota <= now:
            target = min(target, expiry)
        return {
            "league": league,
            "matches": deepcopy(matches),
            "nextPollMs": math.ceil(max(0, target - now) * 1000),
        }

    def poll(
        self,
        league: str,
        now: float | None = None,
        *,
        cancel: Event | None = None,
        current: Callable[[float], bool] = lambda _: True,
    ) -> Row:
        if league == OFF:
            return {"league": OFF, "matches": [], "nextPollMs": None}
        league = league if league in LEAGUES else DEFAULT_LEAGUE
        batch = _Batch(self, cancel or Event(), current, self._clock() if now is None else now)
        with self._lock:
            if batch.cancel.is_set():
                raise Cancelled
            started = self._monotonic()
            state = self._leagues.setdefault(league, _League())
            with self._budget_lock:
                blocked = max(self._available(started), self._retry_until, state.resume_at)
            if started >= max(blocked, state.last_poll + 55):
                # Publish only after the batch and its panel ownership have been verified.
                draft = replace(state, days=state.days.copy(), details=state.details.copy())
                try:
                    self._collect(batch, draft, league)
                    batch.guard()
                except TimeoutError:
                    if batch.cancel.is_set():
                        raise Cancelled from None
                    return self._reply(
                        league, state, batch.wall, self._monotonic(), started + 55, 0
                    )
                else:
                    state = self._leagues[league] = draft
                finally:
                    if batch.sent:
                        state.last_poll = started
                state.resume_at = batch.blocked
                if batch.limited:
                    self._rate_delay = min(1800, self._rate_delay * 2)
                    with self._budget_lock:
                        if self._rate_until <= started:
                            self._rate_until = self._monotonic() + self._rate_delay
                elif batch.error:
                    self._retry_delay = min(600, self._retry_delay * 2)
                    self._retry_until = self._monotonic() + self._retry_delay
                elif not batch.blocked:
                    self._rate_delay = self._retry_delay = 30
                    self._retry_until = 0
                if batch.error != self._logged_error:
                    if batch.error:
                        logger.warning("SportScore request failed: %s", batch.error)
                    self._logged_error = batch.error
            if batch.cancel.is_set():
                raise Cancelled
            ended = self._monotonic()
            with self._budget_lock:
                quota = self._quota_until(ended)
                blocked = max(quota, self._rate_until, self._retry_until, state.resume_at)
            wall = self._clock() if now is None else now
            return self._reply(league, state, wall, ended, blocked, quota)
