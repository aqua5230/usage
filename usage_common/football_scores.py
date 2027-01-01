# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""In-memory SportScore football feed shared by the desktop panels."""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from datetime import time as midnight
from threading import Event
from typing import Self
from urllib.request import build_opener

from usage_common import sportscore
from usage_common.sportscore import API_ROOT as API_ROOT
from usage_common.sportscore import (
    IDLE_POLL,
    LIVE_POLL,
    MIN_POLL,
    _Batch,
    _Cache,
    _choice,
    _favorites,
    _Feed,
    _folded,
    _integer,
    _kickoff,
    _match,
    _revision,
    _rows,
    _save_choice,
    _save_favorite,
    _save_folded,
    _tier,
)
from usage_common.sportscore import MAX_BYTES as MAX_BYTES
from usage_common.sportscore import SPORTSCORE_URL as SPORTSCORE_URL
from usage_common.sportscore import USER_AGENT as USER_AGENT
from usage_common.sportscore import Cancelled as Cancelled
from usage_common.sportscore import Row as Row
from usage_common.sportscore import _NoRedirect as _NoRedirect
from usage_common.sportscore import _number as _number
from usage_common.sportscore import _retry_after as _retry_after
from usage_common.sportscore import _timestamp as _timestamp

LEAGUES = (
    "english-premier-league",
    "spanish-la-liga",
    "italian-serie-a",
    "bundesliga",
    "french-ligue-1",
    "uefa-champions-league",
)
DEFAULT_LEAGUE = LEAGUES[0]
LEAGUE_KEY = "usage.footballLeague"
FAVORITES_KEY = "usage.footballFavorites"
FOLDED_KEY = "usage.worldCupProjectsFolded"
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


def football_league() -> str:
    return _choice(LEAGUE_KEY, LEAGUES, DEFAULT_LEAGUE)


def save_football_league(value: object) -> bool:
    return _save_choice(LEAGUE_KEY, value, LEAGUES)


def football_favorites() -> list[str]:
    return _favorites(FAVORITES_KEY)


def save_football_favorite(team: object, on: object) -> bool:
    return _save_favorite(FAVORITES_KEY, team, on)


def football_projects_folded() -> bool:
    return _folded(FOLDED_KEY)


def save_football_projects_folded(value: object) -> None:
    _save_folded(FOLDED_KEY, value)


def _fetch(path: str, check: Callable[[], None] = lambda: None) -> object:
    return sportscore._fetch(
        path,
        check,
        opener=build_opener,
        api_root=API_ROOT,
        user_agent=USER_AGENT,
        max_bytes=MAX_BYTES,
    )


def _minute(value: object) -> int | str | None:
    if isinstance(value, str) and re.fullmatch(r"(?:HT|PEN|[0-9]{1,3}\+[0-9]{1,3})", value):
        return value
    return _integer(value, 999)


def _scalar(value: object) -> str | int | None:
    return value if isinstance(value, str) else _integer(value, 999)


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


def _season(row: Row) -> Row:
    """How a team has been doing, oldest result first; empty unless every figure is there."""
    season: Row = {key: _integer(row.get(key), 999) for key in ("w", "d", "l", "gf", "ga")}
    form = row.get("form")
    if None in season.values() or not isinstance(form, str) or not re.fullmatch("[WDL]+", form):
        return {}
    return {**season, "form": form[-5:]}


def _next_match(matches: list[Row], now: float) -> Row | None:
    return min(
        (m for m in matches if m["status"].lower() == "upcoming" and _kickoff(m) > now),
        key=_kickoff,
        default=None,
    )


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
class _League(_Cache):
    ranks: dict[str, Row] = field(default_factory=dict)
    ranks_until: float = 0
    future: Row | None = None
    future_until: float = 0
    details: dict[str, _Detail] = field(default_factory=dict)
    matches: list[_Detail] = field(default_factory=list)

    def draft(self) -> Self:
        return replace(super().draft(), details=self.details.copy())


class ScoreFeed(_Feed[_League]):
    _sport = "football"

    def __init__(
        self,
        fetch: Callable[[str], object] = _fetch,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(fetch, _fetch, clock, monotonic, _League, logger)

    def ranked_teams(self, league: str) -> list[str]:
        """Team slugs in table order; empty until the first standings arrive."""
        state = self._leagues.get(league)
        ranks = state.ranks if state is not None else {}
        return sorted(ranks, key=lambda slug: ranks[slug]["pos"])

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
                ranks[slug] = {"pos": pos, "pts": pts, **_season(row)}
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
            fixture_version = _revision(fixture.get("updated"))
            if fixture_version is None or version is not None and fixture_version <= version:
                for key in (
                    "home_score",
                    "away_score",
                    "home_shootout_score",
                    "away_shootout_score",
                ):
                    before, after = _integer(raw.get(key), 99), _integer(core.get(key), 99)
                    if before is not None and after is not None and after < before:
                        del core[key]
            changed = any(raw.get(key) != value for key, value in core.items())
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
        if old and old.card["extra"]:
            card["extra"] = True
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

    def _collect(
        self,
        batch: _Batch,
        state: _League,
        league: str,
        _favorites: tuple[str, ...],
        _game: str | None,
    ) -> None:
        today = datetime.fromtimestamp(batch.wall, UTC)
        self._standings(batch, state, league)
        seen: dict[str, tuple[Row, bool]] = {}
        for offset in (-1, 0, 1):
            day = (today + timedelta(days=offset)).date().isoformat()
            rows, fresh = self._fixtures(batch, state, league, day, 600 if offset else 0)
            for row in rows:
                if fresh or row["url"] not in seen:
                    seen[row["url"]] = row, fresh
        state.prune_days(batch.started)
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
        self,
        league: str,
        state: _League,
        wall: float,
        now: float,
        blocked: float,
        quota: float,
        favorites: tuple[str, ...],
        _game: str | None,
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
            ended = None
            if status == "done":
                ended = _timestamp(entry.raw.get("finished_at"))
                if ended is None or not start <= ended <= wall:
                    ended = min(wall, start + 7200)
            matches.append((_tier(entry.raw, favorites, status, wall, ended), entry.card))
        fast = fast or kickoff <= 600
        local_date = datetime.fromtimestamp(wall).date() + timedelta(days=1)
        midnight_in = datetime.combine(local_date, midnight()).timestamp() - wall
        regular = min(
            state.last_poll + (LIVE_POLL if fast else IDLE_POLL), now + midnight_in, detail_due
        )
        if not fast:
            regular = min(regular, now + kickoff - 600)
        earliest = max(blocked, state.last_poll + MIN_POLL)
        target = max(earliest, regular) if blocked <= now else earliest
        if quota <= now:
            target = min(target, expiry)
        return {
            "league": league,
            "matches": deepcopy([card for _, card in sorted(matches, key=lambda match: match[0])]),
            "favorites": list(favorites),
            "nextPollMs": math.ceil(max(0, target - now) * 1000),
        }

    def poll(
        self,
        league: str,
        now: float | None = None,
        *,
        cancel: Event | None = None,
        current: Callable[[float], bool] = lambda _: True,
        favorites: tuple[str, ...] | None = None,
    ) -> Row:
        if favorites is None:
            favorites = tuple(football_favorites())
        league = league if league in LEAGUES else DEFAULT_LEAGUE
        return self._poll(league, now, cancel=cancel, current=current, favorites=favorites)
