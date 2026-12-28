# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""NBA and CBA score cards for the desktop panel."""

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

from usage_common.basketball_teams import team_display
from usage_common.sportscore import (
    IDLE_POLL,
    LIVE_POLL,
    MIN_POLL,
    RECENT_FINAL,
    Row,
    _Batch,
    _Cache,
    _choice,
    _favorites,
    _Feed,
    _fetch,
    _integer,
    _kickoff,
    _match,
    _revision,
    _rows,
    _save_choice,
    _save_favorite,
    _tier,
    _timestamp,
)
from usage_common.sportscore import Cancelled as Cancelled

LEAGUES = ("national-basketball-association", "chinese-basketball-association")
OFF = "off"
DEFAULT_LEAGUE = LEAGUES[0]
LEAGUE_KEY = "usage.basketballLeague"
FAVORITES_KEY = "usage.basketballFavorites"
_LABELS = dict(zip(LEAGUES, ("NBA", "CBA"), strict=True))
_EXPECTED_DURATION = {LEAGUES[0]: 9000, LEAGUES[1]: 7200}
_STATES = {
    "live": "live",
    "upcoming": "next",
    "finished": "done",
    "cancelled": "void",
    "abandoned": "void",
    "suspended": "void",
    "postponed": "void",
}
_PERIODS = {
    "1st quarter": "q1",
    "2nd quarter": "q2",
    "3rd quarter": "q3",
    "4th quarter": "q4",
    "halftime": "half",
    "half time": "half",
    "half-time": "half",
    "finished": "final",
    "overtime": "ot1",
    "extra time": "ot1",
}
_PERIOD_ORDER = {
    period: index
    for index, period in enumerate(
        ("q1", "q2", "half", "q3", "q4", *(f"ot{i}" for i in range(1, 10))), 1
    )
}
_SIDES = ("home", "away")
_LOOK_AHEAD = 48 * 3600
_FINAL_GRACE = 3 * 3600
_MAX_CARDS = 12

type _Key = tuple[str, str]


def basketball_league() -> str:
    return _choice(LEAGUE_KEY, LEAGUES, DEFAULT_LEAGUE)


def save_basketball_league(value: object) -> bool:
    return _save_choice(LEAGUE_KEY, value, LEAGUES)


def basketball_favorites() -> list[str]:
    return _favorites(FAVORITES_KEY)


def save_basketball_favorite(team: object, on: object) -> bool:
    return _save_favorite(FAVORITES_KEY, team, on)


def _key(raw: Row) -> _Key:
    return raw["url"], raw["time"]


def _period(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if text in _PERIOD_ORDER or text == "final":
        return text
    overtime = re.fullmatch(r"([1-9])(?:st|nd|rd|th) (?:overtime|extra time)", text)
    return f"ot{overtime[1]}" if overtime else _PERIODS.get(text)


def _score(raw: Row, side: str) -> int | None:
    return _integer(raw.get(f"{side}_score"), 999)


def _period_scores(raw: Row) -> list[dict[str, int | None]]:
    periods = []
    for row in _rows(raw.get("periods")):
        home, away = (_integer(row.get(side), 999) for side in _SIDES)
        periods.append({"home": home, "away": away})
    while periods and all(value is None for value in periods[-1].values()):
        periods.pop()
    return periods


def _card(league: str, state: str = OFF) -> Row:
    return {
        "league": _LABELS[league],
        "state": state,
        "status": None,
        "kickoff": None,
        "rev": 0,
        "home": None,
        "away": None,
        "periods": [],
    }


def _convert(raw: Row, league: str, wall: float) -> Row:
    kickoff = _kickoff(raw)
    state = _STATES.get(raw["status"].lower(), OFF)
    periods = _period_scores(raw)
    if state == "live" and (
        wall < kickoff
        or wall < kickoff + 180
        and all(_score(raw, side) in (0, None) for side in _SIDES)
        and not periods
    ):
        state = "next"
    card = _card(league, state)
    card.update(
        id="|".join(_key(raw)),
        status=None if state == "next" else _period(raw.get("status_text")),
        kickoff=int(kickoff),
        periods=periods,
    )
    for side in _SIDES:
        slug = raw[f"{side}_slug"]
        name, abbr, color = team_display(slug, raw[side], "en")
        card[side] = dict(
            slug=slug, name=name, abbr=abbr, color=color, score=_score(raw, side), record=None
        )
    return card


@dataclass(frozen=True)
class _Game:
    raw: Row
    card: Row
    version: int | None
    seen: float
    checked: float
    ended: float | None
    changed: float
    correction: int | None = None

    def live_until(self, wall: float, now: float) -> float:
        source_until = math.inf if self.version is None else now + self.version / 1000 + 900 - wall
        return min(self.seen + 180, max(source_until, self.changed + 900))


@dataclass
class _League(_Cache):
    games: dict[_Key, _Game] = field(default_factory=dict)
    pinned: _Key | None = None
    records: dict[str, Row] = field(default_factory=dict)
    records_until: float = -math.inf

    def draft(self) -> Self:
        return replace(super().draft(), games=self.games.copy())


def _final_deadlines(end: float) -> tuple[float, float]:
    tomorrow = datetime.fromtimestamp(end).date() + timedelta(days=1)
    midnight_at = datetime.combine(tomorrow, midnight()).timestamp()
    return midnight_at, end + _FINAL_GRACE


def _eligible(game: _Game, wall: float, now: float) -> bool:
    state, start = game.card["state"], _kickoff(game.raw)
    if state == "live":
        return now <= game.live_until(wall, now)
    if state == "done":
        end = game.ended
        if end is None or not 0 <= wall - end <= RECENT_FINAL:
            return False
        midnight_at, grace_end = _final_deadlines(end)
        return wall < midnight_at or wall <= grace_end
    if state == "next":
        return -900 < start - wall <= _LOOK_AHEAD
    return state == "void" and -RECENT_FINAL <= start - wall <= _LOOK_AHEAD


def _order(game: _Game) -> tuple[int, float, float, _Key]:
    card = game.card
    state = card["state"]
    if state == "live":
        home, away = (card[side]["score"] for side in _SIDES)
        gap = abs(home - away) if home is not None and away is not None else math.inf
        return 0, gap, -_PERIOD_ORDER.get(card["status"], 0), _key(game.raw)
    if state == "done":
        return 1, -(game.ended or 0), -_kickoff(game.raw), _key(game.raw)
    return (2 if state == "next" else 3), _kickoff(game.raw), 0, _key(game.raw)


def _manual(state: _League, game: str | None, wall: float, now: float) -> _Game | None:
    if game is None:
        return None
    url, _, kickoff = game.rpartition("|")
    entry = state.games.get((url, kickoff))
    return entry if entry is not None and _eligible(entry, wall, now) else None


def _game_tier(game: _Game, favorites: tuple[str, ...], wall: float) -> int:
    return _tier(game.raw, favorites, game.card["state"], wall, game.ended)


def _select(state: _League, wall: float, now: float, favorites: tuple[str, ...]) -> _Game | None:
    pinned = state.games.get(state.pinned) if state.pinned is not None else None

    def order(game: _Game) -> tuple[int, tuple[int, float, float, _Key]]:
        return _game_tier(game, favorites, wall), _order(game)

    best = min(
        (game for game in state.games.values() if _eligible(game, wall, now)),
        key=order,
        default=None,
    )
    if (
        pinned is not None
        and pinned.card["state"] == "live"
        and _eligible(pinned, wall, now)
        and (
            best is None
            or _game_tier(best, favorites, wall) != 0
            or _game_tier(pinned, favorites, wall) == 0
        )
    ):
        return pinned
    return best


def _score_increased(incoming: Row, previous: Row) -> bool:
    return any(
        (before := _score(previous, side)) is not None
        and (after := _score(incoming, side)) is not None
        and after > before
        for side in _SIDES
    )


def _finished_at(raw: Row, wall: float) -> float | None:
    end = _timestamp(raw.get("finished_at"))
    return end if end is not None and _kickoff(raw) <= end <= wall else None


class ScoreFeed(_Feed[_League]):
    _sport = "basketball"

    def __init__(
        self,
        fetch: Callable[[str], object] = _fetch,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(fetch, _fetch, clock, monotonic, _League, logging.getLogger(__name__))

    def _update(
        self,
        batch: _Batch,
        league: str,
        raw: Row,
        old: _Game | None,
        checked: float,
        *,
        corrected: bool = False,
    ) -> _Game:
        version = _revision(raw.get("updated"))
        now = self._monotonic()
        changed = old.changed if old else -math.inf
        if old is not None:
            status = raw["status"].lower()
            older = version is not None and old.version is not None and version < old.version
            terminal = old.card["state"] == "done" and status != "finished"
            backwards = (
                old.card["state"] != "void" and not corrected and _score_increased(old.raw, raw)
            )
            live_became_upcoming = old.card["state"] == "live" and status == "upcoming"
            if older or terminal or backwards or live_became_upcoming:
                return replace(old, checked=checked)
            if _score_increased(raw, old.raw) or (
                version is not None and old.version is not None and version > old.version
            ):
                changed = now
            for side in _SIDES:
                key = f"{side}_score"
                if _score(raw, side) is None and key in old.raw:
                    raw = {**raw, key: old.raw[key]}
            if version is None:
                # Fixtures often omit detail fields. Retain enrichment while updating the scores.
                raw = {**old.raw, **raw}
                version = old.version
        card = _convert(raw, league, batch.wall)
        ended = old.ended if old else None
        if card["state"] == "done":
            kickoff = _kickoff(raw)
            end = _finished_at(raw, batch.wall)
            if end is not None:
                ended = end
            elif ended is None:
                if (
                    old is not None
                    and old.card["state"] == "live"
                    and batch.started <= old.live_until(batch.wall, batch.started)
                ):
                    ended = batch.wall
                else:
                    # The sample payloads timestamp the response rather than the final buzzer.
                    ended = max(kickoff, min(batch.wall, kickoff + _EXPECTED_DURATION[league]))
        if old:
            card["rev"] = old.card["rev"]
        if old is None or card != old.card:
            self._revision += 1
            card["rev"] = self._revision
        return _Game(raw, card, version, now, checked, ended, changed)

    def _collect(
        self,
        batch: _Batch,
        state: _League,
        league: str,
        favorites: tuple[str, ...],
        game: str | None,
    ) -> None:
        today = datetime.fromtimestamp(batch.wall, UTC).date()
        previous = state.games.copy()
        fresh_days = set()
        fresh_keys = set()
        for offset in (-1, 0, 1, 2):
            day = (today + timedelta(days=offset)).isoformat()
            rows, fresh = self._fixtures(batch, state, league, day, 0 if offset in (-1, 0) else 600)
            if not fresh:
                continue
            fresh_days.add(day)
            for row in rows:
                key = _key(row)
                fresh_keys.add(key)
                old = state.games.get(key)
                state.games[key] = self._update(
                    batch, league, row, old, old.checked if old else -math.inf
                )
        state.prune_days(batch.started)
        fresh_urls = {url for url, _ in fresh_keys}
        state.games = {
            key: replace(game, correction=None) if game.correction is not None else game
            for key, game in state.games.items()
            if (
                _kickoff(game.raw) >= batch.wall - 86400
                or key == state.pinned
                and _eligible(game, batch.wall, batch.started)
            )
            and not (
                game.card["state"] in ("next", "void")
                and key[0] in fresh_urls
                and key[1][:10] in fresh_days
                and key not in fresh_keys
            )
        }
        if state.pinned not in state.games:
            state.pinned = None
        self._collect_selected(batch, state, league, previous, favorites, game)
        self._standings(batch, state, league)

    def _collect_selected(
        self,
        batch: _Batch,
        state: _League,
        league: str,
        previous: dict[_Key, _Game],
        favorites: tuple[str, ...],
        selected: str | None,
    ) -> None:
        manual = _manual(state, selected, batch.wall, batch.started)
        pinned = state.pinned
        game = manual or _select(state, batch.wall, batch.started, favorites)
        if manual is None and pinned is not None:
            fixed = state.games[pinned]
            if game is None or _game_tier(game, favorites, batch.wall) != 0:
                game = fixed
        if game is None:
            return
        key = _key(game.raw)
        old = previous.get(key)
        if (
            game.card["state"] == "live"
            or old is not None
            and (
                old.correction is not None
                or old.card["state"] == "live"
                and game.card["state"] == "done"
            )
            or batch.started >= game.checked + IDLE_POLL
        ):
            game = self._detail(batch, league, key, game, old)
            state.games[key] = game
        if manual is not None:
            return
        state.pinned = key if game.card["state"] == "live" else None
        now = self._monotonic()
        wall = batch.wall + now - batch.started
        if pinned == key and (state.pinned is None or not _eligible(game, wall, now)):
            alternative = _select(state, wall, now, favorites)
            if alternative is not None and alternative.card["state"] == "live":
                other = _key(alternative.raw)
                detail = self._detail(batch, league, other, alternative, previous.get(other))
                state.games[other] = detail
                state.pinned = other if detail.card["state"] == "live" else None

    def _collect_missing_detail(
        self, batch: _Batch, state: _League, league: str, game: str
    ) -> _League:
        entry = _manual(state, game, batch.wall, batch.started)
        if (
            entry is None
            or entry.card["state"] not in ("live", "done")
            or entry.checked != -math.inf
        ):
            return state
        draft = state.draft()
        key = _key(entry.raw)
        draft.games[key] = self._detail(batch, league, key, entry, None)
        return draft

    def _standings(self, batch: _Batch, state: _League, league: str) -> None:
        now = self._monotonic()
        if batch.started < state.records_until or batch.deadline - now <= 1:
            return
        # Keep time for the ownership check even when optional standings time out.
        deadline = min(now + 5, batch.deadline - 1)
        error, answered, attempts = batch.error, batch.answered, batch.attempted
        try:
            data = batch.get("standings", deadline=deadline, slug=league)
        except TimeoutError:
            data = None
            batch.error = "TimeoutError"
        if attempts != batch.attempted:
            state.records_until = now + 3600
        if not batch.limited:
            if batch.error != error and batch.error:
                self._logger.debug("SportScore standings failed: %s", batch.error)
            batch.error, batch.answered = error, answered
        tables = _rows(data.get("tables")) if data is not None else []
        if not tables or not all(isinstance(table.get("rows"), list) for table in tables):
            return
        records = {}
        for table in tables:
            for row in _rows(table["rows"]):
                slug = row.get("team_slug")
                wins, losses = (_integer(row.get(key), 999) for key in ("w", "l"))
                if isinstance(slug, str) and wins is not None and losses is not None:
                    records[slug] = {"w": wins, "l": losses}
        state.records = records

    def _detail(
        self, batch: _Batch, league: str, key: _Key, fixture: _Game, old: _Game | None
    ) -> _Game:
        attempts = batch.attempted
        data = batch.get("match", slug=key[0].rstrip("/").rsplit("/", 1)[-1])
        checked = batch.started if batch.attempted != attempts else fixture.checked
        fallback = replace(fixture, checked=checked)
        if data is None:
            return fallback
        raw = _match(data.get("match"), league)
        if raw is None or _key(raw) != key:
            batch.error = "Invalid match detail"
            return fallback
        raw = {**raw, "updated": raw.get("updated", data.get("updated"))}
        version = _revision(raw["updated"])
        status = raw["status"].lower()
        if version is not None and fixture.version is not None and version < fixture.version:
            if fixture.card["state"] == "done" and status == "finished":
                end = _finished_at(raw, batch.wall)
                if end is not None and _finished_at(fixture.raw, batch.wall) is None:
                    return replace(
                        fallback, raw={**fixture.raw, "finished_at": raw["finished_at"]}, ended=end
                    )
            return fallback

        lower = old is not None and old.card["state"] != "void" and _score_increased(old.raw, raw)
        corrected = False
        if lower and old is not None:
            if (
                version is not None
                and (old.version is None or version > old.version)
                and (old.correction is None or version >= old.correction)
                and status in ("live", "finished")
                and (fixture.card["state"] != "done" or status == "finished")
            ):
                corrected = old.correction is not None
                fallback = replace(fallback, correction=version)
            if (
                not corrected
                and fixture.card["state"] != "done"
                and not _score_increased(fixture.raw, old.raw)
            ):
                return fallback

        # Retain the initial detail baseline when the fixture has no source version.
        initial_detail = old is None and fixture.version is None and version is not None
        if (
            not (corrected or initial_detail)
            and fixture.card["state"] != "void"
            and _score_increased(fixture.raw, raw)
        ):
            raw = {**raw, **{f"{side}_score": fixture.raw.get(f"{side}_score") for side in _SIDES}}
            if lower:
                raw["updated"] = fixture.raw.get("updated")
        detail = self._update(
            batch, league, raw, fixture, checked, corrected=corrected or initial_detail
        )
        if fixture.card["state"] == "live" and detail.card["state"] == "next":
            return fallback
        if detail.raw is fixture.raw:
            return fallback
        if not corrected and fallback.correction is not None:
            return replace(detail, correction=fallback.correction)
        return detail

    def _reply(
        self,
        league: str,
        state: _League,
        wall: float,
        now: float,
        blocked: float,
        quota: float,
        favorites: tuple[str, ...],
        game: str | None,
    ) -> Row:
        automatic = _select(state, wall, now, favorites)
        selected = _manual(state, game, wall, now) or automatic
        eligible = [entry for entry in state.games.values() if _eligible(entry, wall, now)]

        # Open on 1/n. Scores stay out of the order, so pages do not move during a game.
        def order(entry: _Game) -> tuple[bool, int, int, float, str]:
            status = entry.card["state"]
            done = status == "done"
            return (
                entry is not automatic,
                _game_tier(entry, favorites, wall),
                0 if status == "live" else 1 if done else 2,
                -(entry.ended or 0) if done else _kickoff(entry.raw),
                entry.card["id"],
            )

        visible = sorted(eligible, key=order)[:_MAX_CARDS]
        if selected is not None and selected not in visible:
            visible[-1] = selected
            visible.sort(key=order)
        kickoff = min(
            (_kickoff(entry.raw) - wall for entry in eligible if entry.card["state"] == "next"),
            default=math.inf,
        )
        fast = (
            state.pinned is not None
            or any(entry.card["state"] == "live" for entry in eligible)
            or kickoff <= IDLE_POLL
        )
        regular = state.last_poll + (LIVE_POLL if fast else IDLE_POLL)
        if not fast:
            regular = min(regular, now + kickoff - IDLE_POLL)
        earliest = max(blocked, state.last_poll + MIN_POLL)
        target = max(earliest, regular) if blocked <= now else earliest
        if (
            selected
            and selected.card["state"] == "done"
            and quota <= now
            and selected.ended is not None
        ):
            midnight_at, grace_end = _final_deadlines(selected.ended)
            expires = min(
                selected.ended + RECENT_FINAL + 0.001, max(midnight_at, grace_end + 0.001)
            )
            target = min(target, now + expires - wall)
        if selected and selected.card["state"] == "live" and quota <= now:
            target = min(target, selected.live_until(wall, now) + 0.001)
        cards = [deepcopy(entry.card) for entry in visible]
        for card in cards:
            for side in _SIDES:
                team = card[side]
                team["record"] = deepcopy(state.records.get(team["slug"]))
        return {
            "league": league,
            "cards": cards,
            "selected": selected.card["id"] if selected is not None else None,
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
        language: str = "en",
    ) -> Row:
        card, _ = self.poll_with_schedule(
            league, now, cancel=cancel, current=current, language=language
        )
        return card

    def poll_with_schedule(
        self,
        league: str,
        now: float | None = None,
        *,
        cancel: Event | None = None,
        current: Callable[[float], bool] = lambda _: True,
        language: str = "en",
    ) -> tuple[Row, int | None]:
        result = self.poll_payload(league, now, cancel=cancel, current=current, language=language)
        card = next(
            (card for card in result["cards"] if card["id"] == result["selected"]),
            None,
        )
        return card or _card(league if league in LEAGUES else DEFAULT_LEAGUE), result["nextPollMs"]

    def poll_payload(
        self,
        league: str,
        now: float | None = None,
        *,
        cancel: Event | None = None,
        current: Callable[[float], bool] = lambda _: True,
        language: str = "en",
        favorites: tuple[str, ...] | None = None,
        game: str | None = None,
    ) -> Row:
        if favorites is None:
            favorites = tuple(basketball_favorites())
        if league == OFF:
            return {
                "league": OFF,
                "cards": [],
                "selected": None,
                "favorites": list(favorites),
                "nextPollMs": None,
            }
        league = league if league in LEAGUES else DEFAULT_LEAGUE
        result = self._poll(
            league, now, cancel=cancel, current=current, favorites=favorites, game=game
        )
        for card in result["cards"]:
            for side in _SIDES:
                team = card[side]
                team["name"], _, _ = team_display(team["slug"], team["name"], language)
        return result
