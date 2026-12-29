from __future__ import annotations

import json
import re
from contextlib import suppress
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path
from threading import Event
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from usage_common import basketball_scores as scores
from usage_common import football_scores, prefs, sportscore
from usage_common.basketball_teams import CBA_TEAMS, NBA_TEAMS, Team
from usage_common.sportscore import Row

NBA, CBA = scores.LEAGUES
SAMPLES = Path(__file__).parent / "fixtures" / "basketball"


def sample(name: str) -> Row:
    data = json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def stamp(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


def iso(value: float) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat()


class Server:
    def __init__(self, now: str = "2026-12-28T04:08:30+00:00") -> None:
        self.start = self.now = stamp(now)
        self.fixtures: list[Row] = []
        self.details: dict[str, Row] = {}
        self.standings: Row | OSError = {"tables": [{"rows": []}]}
        self.failure: int | None = None
        self.calls: list[str] = []
        self.feed = scores.ScoreFeed(self.fetch, lambda: self.now, lambda: self.now - self.start)

    def detail(self, data: Row) -> None:
        self.details[data["match"]["url"].rstrip("/").rsplit("/", 1)[-1]] = data

    def fetch(self, path: str) -> Row:
        self.calls.append(path)
        if self.failure == 0:
            raise OSError("offline")
        if self.failure:
            headers = Message()
            headers["Retry-After"] = "120"
            raise HTTPError(path, self.failure, "fixture", headers, None)
        url = urlsplit(path)
        params = parse_qs(url.query)
        assert params["sport"] == ["basketball"]
        if url.path == "standings/":
            if isinstance(self.standings, OSError):
                raise self.standings
            return self.standings
        if url.path == "fixtures/":
            return {
                "matches": [
                    row
                    for row in self.fixtures
                    if row["time"][:10] == params["date"][0]
                    and row["competition_slug"] == params["competition"][0]
                ]
            }
        assert url.path == "match/"
        match_id = params["slug"][0]
        if match_id not in self.details:
            raise OSError(f"Missing sample detail for {match_id}")
        return self.details[match_id]


def test_live_sample_shape() -> None:
    server = Server()
    server.fixtures = sample("fixtures-nba")["matches"]
    server.detail(sample("match-live"))
    card, delay = server.feed.poll_with_schedule(NBA, language="zh-TW")
    assert set(card) == {
        "id",
        "league",
        "state",
        "status",
        "kickoff",
        "rev",
        "home",
        "away",
        "periods",
    }
    assert card["league"] == "NBA" and card["state"] == "live" and card["status"] == "q4"
    assert card["id"] == sample("match-live")["match"]["url"] + "|2026-12-28T02:00:00+00:00"
    assert card["kickoff"] == stamp("2026-12-28T02:00:00+00:00") and card["rev"] > 0
    assert card["home"] == {
        "slug": "los-angeles-clippers",
        "name": "快艇",
        "abbr": "LAC",
        "color": "#c8102e",
        "score": 104,
        "record": None,
    }
    assert card["periods"] == [
        {"home": 30, "away": 34},
        {"home": 28, "away": 27},
        {"home": 27, "away": 28},
        {"home": 19, "away": 21},
    ]
    assert json.loads(json.dumps(card)) == card
    assert delay == 60_000


@pytest.mark.parametrize(
    ("name", "league", "now", "expected"),
    [
        ("match-finished", NBA, "2026-12-28T02:30:00+00:00", "done"),
        ("match-cba-finished", CBA, "2026-12-27T13:35:00+00:00", "done"),
        ("match-cba-upcoming", CBA, "2026-12-28T04:08:30+00:00", "next"),
        ("match-upcoming", NBA, "2026-12-28T04:08:30+00:00", "off"),
        ("match-finished", NBA, "2026-12-28T08:30:01+00:00", "off"),
    ],
)
def test_sample_states(name: str, league: str, now: str, expected: str) -> None:
    server = Server(now)
    data = sample(name)
    server.fixtures = [data["match"]]
    server.detail(data)
    card, delay = server.feed.poll_with_schedule(league)
    assert card["state"] == expected and card["league"] == ("NBA" if league == NBA else "CBA")
    assert card["status"] == ("final" if expected == "done" else None)
    assert delay == 600_000 or expected == "done"


def test_void_and_preferences(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "prefs.json")
    server = Server()
    data = sample("match-cba-upcoming")
    data["match"].update(status="cancelled", status_text="Cancelled")
    server.fixtures = [data["match"]]
    server.detail(data)
    assert server.feed.poll(CBA)["state"] == "void"
    assert scores.basketball_league() == NBA
    assert not scores.save_basketball_league("other")
    assert scores.save_basketball_league(CBA)
    assert scores.basketball_league() == CBA
    assert json.loads((tmp_path / "prefs.json").read_text()) == {
        "usage.basketballLeague": CBA,
    }
    assert not scores.save_basketball_league("off")
    (tmp_path / "prefs.json").write_text('{"usage.basketballLeague":"off"}')
    assert scores.basketball_league() == NBA


@pytest.mark.parametrize(
    ("elapsed", "points", "periods", "expected"),
    [
        (-1, 12, [{"home": 12, "away": 1}], "next"),
        (179, 0, [], "next"),
        (180, 0, [], "live"),
        (179, 0, [{"home": 0, "away": 0}], "live"),
        (179, 2, [], "live"),
    ],
)
def test_early_live(elapsed: int, points: int, periods: list[Row], expected: str) -> None:
    data = sample("match-live")
    row = data["match"]
    now = stamp(row["time"]) + elapsed
    row.update(home_score=points, away_score=0, periods=periods, status_text="1st quarter")
    data["updated"] = iso(now)
    server = Server(iso(now))
    server.fixtures = [row]
    server.detail(data)
    card = server.feed.poll(NBA)
    assert card["state"] == expected
    assert card["status"] == ("q1" if expected == "live" else None)


def test_selection_is_pinned_until_final() -> None:
    server = Server()
    rows = sample("fixtures-nba")["matches"]
    first, second = rows[-2:]
    # The fixtures are tied on gap. The later period wins.
    second.update(home_score=87, status_text="3rd quarter")
    server.fixtures = rows
    data = sample("match-live")
    server.detail(data)
    assert server.feed.poll(NBA)["home"]["slug"] == first["home_slug"]
    second.update(away_score=87, status_text="1st overtime")
    server.detail({"match": second})
    server.fixtures = [row for row in rows if row is not first]
    server.now += 60
    assert server.feed.poll(NBA)["home"]["slug"] == first["home_slug"]
    server.fixtures = rows
    first.update(status="finished", status_text="Finished")
    server.now += 60
    card = server.feed.poll(NBA)
    assert card["home"]["slug"] == second["home_slug"] and card["status"] == "ot1"


def test_recent_final_precedes_next_and_future_window_is_inclusive() -> None:
    server = Server()
    finished = sample("match-finished")
    finished["match"]["finished_at"] = iso(server.now)
    upcoming = sample("match-live")
    upcoming["match"].update(
        status="upcoming", status_text="Not started", time=iso(server.now + 48 * 3600)
    )
    server.fixtures = [finished["match"], upcoming["match"]]
    server.detail(finished)
    server.detail(upcoming)
    assert server.feed.poll(NBA)["state"] == "done"
    server.fixtures = [upcoming["match"]]
    server.now += 60
    fresh = Server(iso(server.now))
    fresh.fixtures = server.fixtures
    fresh.detail(upcoming)
    assert fresh.feed.poll(NBA)["state"] == "next"
    upcoming["match"]["time"] = iso(server.now + 48 * 3600 + 1)
    outside = Server(iso(server.now))
    outside.fixtures = server.fixtures
    assert outside.feed.poll(NBA)["state"] == "off"


def test_score_and_source_never_rewind() -> None:
    server = Server()
    data = sample("match-live")
    server.fixtures = [dict(data["match"])]
    server.detail(data)
    original = server.feed.poll(NBA)
    original_version = data["updated"]

    server.now += 60
    data["updated"] = iso(server.now)
    server.fixtures[0]["home_score"] = data["match"]["home_score"] = 99
    assert server.feed.poll(NBA) == original

    server.now += 60
    data["updated"] = iso(stamp(original_version) - 1)
    data["match"]["home_score"] = 115
    assert server.feed.poll(NBA) == original

    server.now += 60
    data["updated"] = iso(server.now)
    data["match"]["home_score"] = 116
    advanced = server.feed.poll(NBA)
    assert advanced["home"]["score"] == 116 and advanced["rev"] > original["rev"]


def test_unknown_team_and_status() -> None:
    server = Server()
    data = sample("match-live")
    data["match"].update(
        home="Bay City Falcons",
        home_slug="bay-city-falcons",
        status_text="Feed-only phase",
    )
    server.fixtures = [data["match"]]
    server.detail(data)
    card = server.feed.poll(NBA, language="ja")
    assert card["state"] == "live" and card["status"] is None
    assert "Feed-only phase" not in json.dumps(card)
    assert card["home"]["name"] == "Bay City Falcons" and card["home"]["abbr"] == "BCF"
    assert re.fullmatch("#[0-9a-f]{6}", card["home"]["color"])
    assert server.feed.poll(NBA, language="ko")["home"] == card["home"]


def test_disconnected_live_expires_and_recovers() -> None:
    server = Server()
    data = sample("match-live")
    server.fixtures = [data["match"]]
    server.detail(data)
    live = server.feed.poll(NBA)
    server.now += 60
    server.failure = 0
    assert server.feed.poll(NBA) == live
    server.now += 1
    calls = server.calls.copy()
    assert server.feed.poll(NBA) == live
    assert server.calls == calls
    server.now += 121
    assert server.feed.poll(NBA)["state"] == "off"
    server.failure = None
    server.now += 120
    data["updated"] = iso(server.now)
    assert server.feed.poll(NBA)["state"] == "live"


def test_retry_after_and_cancel() -> None:
    server = Server()
    server.failure = 429
    assert server.feed.poll_with_schedule(NBA)[1] == 120_000
    assert len(server.calls) == 1
    server.now += 119
    assert server.feed.poll_with_schedule(CBA)[1] == 1000
    assert len(server.calls) == 1
    cancel = Event()
    cancel.set()
    with pytest.raises(scores.Cancelled):
        server.feed.poll(CBA, cancel=cancel)
    assert len(server.calls) == 1


@pytest.mark.parametrize(("blocked", "cached"), [(True, False), (True, True), (False, False)])
def test_waiting_requires_quota_and_no_cards(blocked: bool, cached: bool) -> None:
    server = Server()
    if cached:
        server.fixtures = sample("fixtures-nba")["matches"]
        server.detail(sample("match-live"))
        assert server.feed.poll_payload(NBA)["cards"]
    if blocked:
        server.feed._budget.requests.extendleft([-1] * 40)
    reply = server.feed.poll_payload(NBA)
    assert bool(reply["cards"]) is cached
    if blocked and not cached:
        assert reply["waiting"] is True
    else:
        assert "waiting" not in reply


def test_waiting_after_an_error_while_switching_leagues() -> None:
    # An error on one league pauses every request; the other league must not look gameless.
    server = Server()
    server.feed._retry_until = server.feed._monotonic() + 60
    reply = server.feed.poll_payload(CBA)
    assert reply["cards"] == []
    assert reply["waiting"] is True


@pytest.mark.parametrize(("window", "limit"), [(60, 40), (86400, 6000)])
def test_shared_default_budget(monkeypatch: pytest.MonkeyPatch, window: int, limit: int) -> None:
    budget = sportscore._Budget()
    monkeypatch.setattr(sportscore, "_SHARED_BUDGET", budget)
    football = football_scores.ScoreFeed()
    basketball = scores.ScoreFeed()
    clock = football._monotonic()
    age = 1 if window == 60 else 120
    budget.requests.extend([clock - age] * (limit - 1))

    def football_response(path: str, _: object) -> Row:
        assert "sport=football" in path
        return {"matches": [], "tables": []}

    def blocked_request(path: str, _: object) -> Row:
        pytest.fail(f"Unexpected basketball request: {path}")

    monkeypatch.setattr(football, "_send", football_response)
    monkeypatch.setattr(basketball, "_send", blocked_request)
    football.poll(football_scores.DEFAULT_LEAGUE)
    assert len(budget.requests) == limit
    _, delay = basketball.poll_with_schedule(NBA)
    assert delay is not None
    assert (window - age - 2) * 1000 <= delay <= (window - age) * 1000


@pytest.mark.parametrize(
    ("name", "teams", "count"), [("national", NBA_TEAMS, 30), ("chinese", CBA_TEAMS, 20)]
)
def test_team_table_matches_standings(name: str, teams: dict[str, Team], count: int) -> None:
    slugs = {
        row["team_slug"] for table in sample(f"standings-{name}")["tables"] for row in table["rows"]
    }
    assert len(teams) == len({team["abbr"] for team in teams.values()}) == count
    assert set(teams) == slugs
    for team in teams.values():
        assert set(team["names"]) == {"en", "zh-TW", "zh-CN", "ja", "ko"}
        assert all(name.strip() for name in team["names"].values())
        color = team["color"]
        assert re.fullmatch("#[0-9a-f]{6}", color)
        assert max(int(color[i : i + 2], 16) for i in (1, 3, 5)) >= 64


def test_expired_pin_switches_to_live_game_and_fetches_detail() -> None:
    server = Server()
    first = sample("match-live")
    second = sample("fixtures-nba")["matches"][-1]
    second.update(home_score=90, away_score=80)
    server.fixtures = [first["match"], second]
    server.detail(first)
    assert server.feed.poll(NBA)["home"]["abbr"] == "LAC"

    server.now += 181
    server.fixtures = [second]
    server.details.clear()
    server.detail({"match": dict(second, home_score=91)})
    card = server.feed.poll(NBA)
    assert (card["state"], card["home"]["abbr"], card["home"]["score"]) == ("live", "LAL", 91)
    assert sum(path.startswith("match/") for path in server.calls) == 3


@pytest.mark.parametrize("change", ["score", "version"])
def test_live_source_deadline_extends_only_when_change_is_confirmed(change: str) -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    data["updated"] = iso(server.now - 800)
    server.fixtures = [row]
    server.detail(data)
    assert server.feed.poll(NBA)["state"] == "live"

    server.now += 120
    server.details.clear()
    if change == "score":
        row["home_score"] = 105
    else:
        row["updated"] = iso(server.now - 910)
    assert server.feed.poll(NBA)["state"] == "live"

    server.now += 901
    assert server.feed.poll(NBA)["state"] == "off"


def test_duplicate_fixtures_keep_highest_accepted_score() -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    server.fixtures = [row]
    server.detail(data)
    assert server.feed.poll(NBA)["home"]["score"] == 104

    server.now += 60
    server.fixtures = [dict(row, home_score=112), dict(row, home_score=106)]
    server.details.clear()
    assert server.feed.poll(NBA)["home"]["score"] == 112


def test_detail_behind_fixture_keeps_fixture_totals_and_uses_detail_fields() -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    server.fixtures = [row]
    server.detail(data)
    assert server.feed.poll(NBA)["home"]["score"] == 104

    server.now += 60
    server.fixtures = [dict(row, home_score=112)]
    periods = [{"home": 31, "away": 34}]
    server.detail({"match": dict(row, home_score=106, away_score=114, periods=periods)})
    card = server.feed.poll(NBA)
    assert (card["home"]["score"], card["away"]["score"]) == (112, 110)
    assert card["periods"] == periods


def test_partial_periods_preserve_positions_and_trim_empty_tail() -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    row["periods"] = [
        {"home": 30, "away": None},
        {"label": "Q2"},
        {"home": None, "away": "28"},
        {"home": 19, "away": 21},
        {"home": None, "away": None},
    ]
    server.fixtures = [row]
    server.detail(data)
    assert server.feed.poll(NBA)["periods"] == [
        {"home": 30, "away": None},
        {"home": None, "away": None},
        {"home": None, "away": 28},
        {"home": 19, "away": 21},
    ]


@pytest.mark.parametrize("status", ["upcoming", "postponed"])
@pytest.mark.parametrize("shift", [3 * 3600, 24 * 3600])
def test_reschedule_replaces_absent_kickoff(status: str, shift: int) -> None:
    server = Server()
    row = sample("match-cba-upcoming")["match"]
    row["status"] = status
    server.fixtures = [row]
    server.detail({"match": row})
    assert server.feed.poll(CBA)["kickoff"] == stamp(row["time"])

    server.now += 600
    replacement = dict(row, time=iso(stamp(row["time"]) + shift))
    server.fixtures = [replacement]
    server.detail({"match": replacement})
    card = server.feed.poll(CBA)
    assert card["kickoff"] == stamp(replacement["time"])
    assert len(server.feed._leagues[CBA].games) == 1


def test_same_url_at_two_fresh_kickoffs_keeps_both_games() -> None:
    server = Server()
    early = sample("match-cba-upcoming")["match"]
    late = dict(early, time=iso(stamp(early["time"]) + 86400))
    server.fixtures = [early]
    server.detail({"match": early})
    assert server.feed.poll(CBA)["kickoff"] == stamp(early["time"])

    server.now += 600
    server.fixtures = [early, late]
    assert server.feed.poll(CBA)["kickoff"] == stamp(early["time"])
    assert len(server.feed._leagues[CBA].games) == 2


@pytest.mark.parametrize(
    ("status", "expected"), [("upcoming", "next"), ("live", "live"), ("finished", "done")]
)
def test_newer_fixture_can_reinstate_void_game(status: str, expected: str) -> None:
    server = Server()
    row = sample("match-cba-upcoming")["match"]
    row.update(status="postponed", time=iso(server.now - 240), updated=iso(server.now))
    server.fixtures = [row]
    server.detail({"match": row})
    assert server.feed.poll(CBA)["state"] == "void"

    server.now += 600
    row.update(status=status, updated=iso(server.now))
    server.detail({"match": row})
    assert server.feed.poll(CBA)["state"] == expected


def test_final_visible_past_midnight_and_reply_expires_at_three_hours() -> None:
    end = datetime(2026, 12, 28, 23, 55).timestamp()
    server = Server(iso(end + 3 * 3600 - 60))
    row = sample("match-finished")["match"]
    row.update(time=iso(end - 7200), finished_at=iso(end), updated=iso(server.now))
    server.fixtures = [row]
    server.detail({"match": row})
    card, delay = server.feed.poll_with_schedule(NBA)
    assert card["state"] == "done"
    assert delay is not None and 60_000 <= delay <= 60_002

    server.now += 61
    assert server.feed.poll(NBA)["state"] == "off"


@pytest.mark.parametrize(("home", "away"), [(None, None), (0, None), (None, 0)])
def test_early_live_without_points_or_valid_periods_stays_next(
    home: int | None, away: int | None
) -> None:
    server = Server()
    row = sample("match-live")["match"]
    row.update(
        time=iso(server.now - 30),
        home_score=home,
        away_score=away,
        periods=[{"home": None, "away": None}],
    )
    server.fixtures = [row]
    server.detail({"match": row})
    assert server.feed.poll(NBA)["state"] == "next"


def test_live_to_done_refreshes_detail_immediately_and_uses_finished_at() -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    server.fixtures = [row]
    server.detail(data)
    assert server.feed.poll(NBA)["state"] == "live"

    server.now += 60
    end = server.now - 15
    final = dict(row, status="finished", status_text="Finished", home_score=112)
    server.fixtures = [final]
    periods = [*row["periods"][:3], {"home": 26, "away": 21}]
    server.detail({"match": dict(final, home_score=111, periods=periods, finished_at=iso(end))})
    card = server.feed.poll(NBA)
    assert card["state"] == "done" and card["home"]["score"] == 112
    assert card["periods"] == [{"home": row["home"], "away": row["away"]} for row in periods]
    assert sum(path.startswith("match/") for path in server.calls) == 2
    game = next(iter(server.feed._leagues[NBA].games.values()))
    assert game.ended == end


@pytest.mark.parametrize("gap", [None, "missing", "older", "unchanged"])
def test_lower_score_needs_two_consecutive_newer_details(gap: str | None) -> None:
    server = Server()
    data = sample("match-live")
    row = data["match"]
    server.fixtures = [row]
    server.detail(data)
    original = server.feed.poll(NBA)

    server.now += 60
    server.detail({"match": dict(row, away_score=109), "updated": iso(server.now)})
    assert server.feed.poll(NBA) == original

    if gap is not None:
        server.now += 120
        if gap == "missing":
            server.details.clear()
        elif gap == "older":
            server.detail({"match": dict(row, away_score=108), "updated": data["updated"]})
        else:
            server.detail(data)
        assert server.feed.poll(NBA) == original

    server.now += 120
    correction = {"match": dict(row, away_score=108), "updated": iso(server.now)}
    server.detail(correction)
    if gap is not None:
        assert server.feed.poll(NBA) == original
        server.now += 60
    card = server.feed.poll(NBA)
    assert (card["home"]["score"], card["away"]["score"]) == (104, 108)
    assert card["rev"] > original["rev"]


def test_cba_japanese_and_korean_names() -> None:
    assert {
        team["abbr"]: (team["names"]["ja"], team["names"]["ko"]) for team in CBA_TEAMS.values()
    } == {
        "BJD": ("北京ダックス", "베이징 덕스"),
        "ZGB": ("浙江ブルズ", "저장 불스"),
        "SHS": ("上海", "상하이"),
        "ZGL": ("浙江ライオンズ", "저장 라이언스"),
        "SXL": ("山西", "산시"),
        "BRF": ("北京ロイヤル", "베이징 로열"),
        "LFL": ("遼寧", "랴오닝"),
        "SDK": ("山東", "산둥"),
        "SZL": ("深圳", "선전"),
        "QDE": ("青島", "칭다오"),
        "GZL": ("広州", "광저우"),
        "GDT": ("広東", "광둥"),
        "FJS": ("福建", "푸젠"),
        "XFT": ("新疆", "신장"),
        "JLT": ("吉林", "지린"),
        "JSD": ("江蘇", "장쑤"),
        "TJP": ("天津", "톈진"),
        "NMK": ("南京", "난징"),
        "NBR": ("寧波", "닝보"),
        "SCW": ("四川", "쓰촨"),
    }


@pytest.mark.parametrize("cancel_before_response", [True, False])
def test_headerless_429_sets_shared_cooldown_once(
    monkeypatch: pytest.MonkeyPatch, cancel_before_response: bool
) -> None:
    from threading import Thread

    server = Server()
    budget = sportscore._Budget()
    monkeypatch.setattr(sportscore, "_SHARED_BUDGET", budget)
    basketball, football = scores.ScoreFeed(), football_scores.ScoreFeed()
    for feed in (basketball, football):
        monkeypatch.setattr(feed, "_monotonic", lambda: server.now - server.start)
    entered, release, cancel = Event(), Event(), Event()
    football_calls: list[str] = []

    class RateLimit(HTTPError):
        def close(self) -> None:
            super().close()
            server.now += 5

    def limited(path: str, _: object) -> Row:
        entered.set()
        assert release.wait(3)
        raise RateLimit(path, 429, "fixture", Message(), None)

    def football_response(path: str, _: object) -> Row:
        football_calls.append(path)
        return {"matches": [], "tables": [{"rows": []}]}

    def poll() -> None:
        with suppress(scores.Cancelled):
            basketball.poll(NBA, cancel=cancel)

    monkeypatch.setattr(basketball, "_send", limited)
    monkeypatch.setattr(football, "_send", football_response)
    worker = Thread(target=poll)
    worker.start()
    try:
        assert entered.wait(3)
        if cancel_before_response:
            cancel.set()
            worker.join(3)
            assert not worker.is_alive()
    finally:
        release.set()
        worker.join(3)
    assert not worker.is_alive()
    assert budget.slots.acquire(timeout=3)
    assert budget.slots.acquire(timeout=3)
    budget.slots.release()
    budget.slots.release()
    assert budget.rate_until == 60
    assert football.poll(football_scores.DEFAULT_LEAGUE)["nextPollMs"] == 55_000
    assert football_calls == []


def test_partial_failures_do_not_outlast_the_live_card() -> None:
    server = Server()
    data = sample("match-live")
    server.fixtures = [data["match"]]
    delays = []
    for _ in range(6):
        # The detail endpoint is missing while the fixtures keep answering.
        card, delay = server.feed.poll_with_schedule(NBA)
        assert card["state"] == "live" and delay is not None
        delays.append(delay)
        server.now += delay / 1000
    assert max(delays) <= 120_001


@pytest.mark.parametrize(
    "bad", ["celtics", {"team": "celtics"}, ["valid", False], ["Boston"], ["a" * 81], ["a"] * 31]
)
def test_favorite_preferences_reject_corrupt_lists(bad: object) -> None:
    prefs._save_preferences({scores.FAVORITES_KEY: bad})
    assert scores.basketball_favorites() == []


def test_favorites_validate_limit_deduplicate_and_stay_separate() -> None:
    for team in ("", "Upper", "a/b", "a\n", "é", "a" * 81, 12):
        assert not scores.save_basketball_favorite(team, True)
    assert not scores.save_basketball_favorite("team", 1)
    longest = "x" * 80
    favorites = [longest, *[f"team-{i}" for i in range(29)]]
    for team in favorites:
        assert scores.save_basketball_favorite(team, True)
    assert scores.save_basketball_favorite(longest, True)
    assert not scores.save_basketball_favorite("extra", True)
    assert scores.basketball_favorites() == favorites
    assert football_scores.save_football_favorite(longest, True)
    assert scores.save_basketball_favorite(longest, False)
    assert scores.save_basketball_favorite(longest, False)
    assert scores.save_basketball_favorite("extra", True)
    assert prefs._load_preferences() == {
        "usage.basketballFavorites": [*favorites[1:], "extra"],
        "usage.footballFavorites": [longest],
    }


def _test_game(server: Server, name: str, offset: int, status: str, **fields: object) -> Row:
    row: Row = sample("match-live")["match"]
    row.update(
        url=f"/{name}/",
        time=iso(server.now + offset),
        status=status,
        home_slug=name,
        away_slug="visitor",
        updated=iso(server.now),
    )
    row.update(fields)
    server.fixtures.append(row)
    server.detail({"match": row})
    return row


def _card_id(row: Row) -> str:
    return f"{row['url']}|{row['time']}"


def test_basketball_cards_sort_by_tier_and_auto_selection_keeps_existing_tiebreak() -> None:
    server = Server()
    closer = _test_game(server, "close", -1200, "live", home_score=90, away_score=90)
    earlier = _test_game(server, "earlier", -1800, "live", home_score=90, away_score=80)
    near = _test_game(server, "near", 12 * 3600, "upcoming")
    far = _test_game(server, "far", 12 * 3600 + 1, "upcoming")
    done = _test_game(server, "done", -3600, "finished", finished_at=iso(server.now - 60))
    favorite_live = _test_game(server, "favorite-live", -600, "live")
    favorites = ("near", "far", "done", "favorite-live")
    result = server.feed.poll_payload(NBA, favorites=favorites)
    assert result["favorites"] == list(favorites)
    assert [card["id"] for card in result["cards"]] == [
        _card_id(row) for row in (favorite_live, done, near, earlier, closer, far)
    ]
    assert result["selected"] == _card_id(favorite_live)
    assert [path for path in server.calls if path.startswith("match/")] == [
        "match/?sport=basketball&slug=favorite-live"
    ]
    assert Server().feed.poll_payload(NBA)["cards"] == []
    assert Server().feed.poll_payload(NBA)["selected"] is None

    fresh = Server()
    fresh.fixtures = [earlier, closer]
    fresh.detail({"match": earlier})
    fresh.detail({"match": closer})
    result = fresh.feed.poll_payload(NBA)
    assert [card["id"] for card in result["cards"]] == [_card_id(closer), _card_id(earlier)]
    assert result["selected"] == _card_id(closer)


def test_basketball_cap_keeps_the_selected_card_and_sorts_tied_kickoffs_by_id() -> None:
    server = Server()
    rows = [
        _test_game(
            server,
            f"team-{index:02}",
            -3600,
            "live",
            home_score=90,
            away_score=90 if index == 13 else 80,
        )
        for index in reversed(range(14))
    ]
    result = server.feed.poll_payload(NBA)
    ids = sorted(map(_card_id, rows))
    assert [card["id"] for card in result["cards"]] == [ids[-1], *ids[:11]]
    assert result["selected"] == ids[-1]
    result = server.feed.poll_payload(NBA, game=ids[12])
    assert [card["id"] for card in result["cards"]] == [ids[-1], *ids[:10], ids[12]]
    assert result["selected"] == ids[12]


def test_basketball_pages_open_on_the_latest_final_and_stay_put_while_browsing() -> None:
    server = Server()
    older = _test_game(server, "older", -9000, "finished", finished_at=iso(server.now - 3000))
    latest = _test_game(server, "latest", -8000, "finished", finished_at=iso(server.now - 60))
    later = _test_game(server, "later", 9000, "upcoming")
    sooner = _test_game(server, "sooner", 6000, "upcoming")
    pages = [_card_id(row) for row in (latest, older, sooner, later)]
    for game in (None, *pages):
        result = server.feed.poll_payload(NBA, game=game)
        assert [card["id"] for card in result["cards"]] == pages
        assert result["selected"] == (game or pages[0])


def test_manual_selection_leaves_pin_until_favorite_live_takes_over() -> None:
    server = Server()
    first = _test_game(server, "first", -1800, "live", home_score=90, away_score=90)
    other = _test_game(server, "other", -1200, "live", home_score=100, away_score=90)
    near = _test_game(server, "near", 3600, "upcoming")
    assert server.feed.poll_payload(NBA)["selected"] == _card_id(first)
    server.now += 60
    result = server.feed.poll_payload(NBA, game=_card_id(other), favorites=("near", "other"))
    assert result["selected"] == _card_id(other)
    assert server.feed._leagues[NBA].pinned == (first["url"], first["time"])
    assert server.feed.poll_payload(NBA, game="missing", favorites=("near",))["selected"] == (
        _card_id(first)
    )
    assert server.feed.poll_payload(NBA, game=_card_id(near))["selected"] == _card_id(near)
    server.now += 60
    before = len(server.calls)
    result = server.feed.poll_payload(NBA, favorites=("other",))
    assert result["selected"] == _card_id(other)
    assert [path for path in server.calls[before:] if path.startswith("match/")] == [
        "match/?sport=basketball&slug=other"
    ]
    assert server.feed._leagues[NBA].pinned == (other["url"], other["time"])


@pytest.mark.parametrize("status", ["live", "finished"])
def test_switch_fetches_only_uncached_detail_and_keeps_live_schedule(status: str) -> None:
    server = Server()
    first = _test_game(server, "first", -1800, "live", home_score=90, away_score=90)
    other = _test_game(server, "other", -1200, status, home_score=100, away_score=90)
    server.detail({"match": dict(other, home_score=101)})
    assert server.feed.poll_payload(NBA)["selected"] == _card_id(first)
    server.now += 10
    before = len(server.calls)
    result = server.feed.poll_payload(NBA, game=_card_id(other))
    assert result["selected"] == _card_id(other)
    assert next(c for c in result["cards"] if c["id"] == result["selected"])["home"]["score"] == 101
    assert server.calls[before:] == ["match/?sport=basketball&slug=other"]
    assert result["nextPollMs"] == 50_000
    assert server.feed.poll_payload(NBA, game=_card_id(other)) == result
    assert len(server.calls) == before + 1


def test_unselected_live_card_keeps_fast_poll_without_a_pin() -> None:
    server = Server()
    _test_game(server, "other", -1200, "live")
    upcoming = _test_game(server, "favorite", 3600, "upcoming")
    result = server.feed.poll_payload(NBA, favorites=("favorite",))
    assert result["selected"] == _card_id(upcoming)
    assert server.feed._leagues[NBA].pinned is None
    assert result["nextPollMs"] == 60_000


@pytest.mark.parametrize("gate", ["retry", "rate", "quota"])
def test_switch_detail_obeys_retry_and_shared_budget(gate: str) -> None:
    server = Server()
    _test_game(server, "first", -1800, "live", home_score=90, away_score=90)
    other = _test_game(server, "other", -1200, "live", home_score=100, away_score=90)
    server.feed.poll_payload(NBA)
    if gate == "retry":
        server.feed._retry_until = 20
    elif gate == "rate":
        server.feed._budget.rate_until = 20
    else:
        server.feed._budget.requests.extendleft([-40.0] * 40)
    server.now += 10
    before = len(server.calls)
    result = server.feed.poll_payload(NBA, game=_card_id(other))
    assert result["selected"] == _card_id(other)
    assert len(server.calls) == before
    server.now += 10
    assert server.feed.poll_payload(NBA, game=_card_id(other))["selected"] == _card_id(other)
    assert server.calls[before:] == ["match/?sport=basketball&slug=other"]


@pytest.mark.parametrize(
    ("league", "fixture", "home", "away"),
    [
        (NBA, "standings-national", ("boston-celtics", 23, 8), ("san-antonio-spurs", 28, 6)),
        (
            CBA,
            "standings-chinese",
            ("beijing-shougang-ducks", 17, 1),
            ("zhejiang-golden-bulls", 16, 3),
        ),
    ],
)
def test_standings_join_by_slug_and_refresh_hourly_without_blocking_scores(
    league: str, fixture: str, home: tuple[str, int, int], away: tuple[str, int, int]
) -> None:
    server = Server()
    row = _test_game(
        server,
        "upcoming",
        4 * 3600,
        "upcoming",
        competition_slug=league,
        home_slug=home[0],
        away_slug=away[0],
    )
    server.standings = sample(fixture)
    result = server.feed.poll_payload(league)
    assert result["selected"] == _card_id(row)
    [card] = result["cards"]
    assert card["home"]["record"] == {"w": home[1], "l": home[2]}
    assert card["away"]["record"] == {"w": away[1], "l": away[2]}
    request = f"standings/?sport=basketball&slug={league}"
    assert server.calls.count(request) == 1
    server.standings = OSError("standings unavailable")
    server.now += 3540
    assert server.feed.poll_payload(league)["cards"] == [card]
    assert server.calls.count(request) == 1
    server.now += 60
    result = server.feed.poll_payload(league)
    assert result["cards"] == [card] and result["nextPollMs"] == 600_000
    assert server.calls.count(request) == 2
    server.now += 60
    assert server.feed.poll_payload(league)["cards"] == [card]
    assert server.calls.count(request) == 2


def test_standings_deadline_keeps_fixture_and_detail_results() -> None:
    server = Server()
    row = _test_game(server, "live", -1200, "live", home_score=104)
    server.detail({"match": dict(row, home_score=105)})

    def fetch(path: str) -> Row:
        if path.startswith("standings/"):
            server.now += 6
        return server.fetch(path)

    feed = scores.ScoreFeed(fetch, lambda: server.now, lambda: server.now - server.start)
    result = feed.poll_payload(NBA)
    assert result["cards"][0]["home"]["score"] == 105
    assert result["selected"] == _card_id(row)
    assert result["nextPollMs"] == 54_000
