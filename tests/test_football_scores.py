from __future__ import annotations

import gzip
import io
import json
import threading
from collections import Counter
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import formatdate
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

import pytest

from usage_common import football_scores as scores

LEAGUE = scores.DEFAULT_LEAGUE
NOW = datetime.fromisoformat("2026-12-27T17:54:00+00:00").timestamp()
TODAY = "2026-12-27"
FIXTURES = Path(__file__).parent / "fixtures" / "football"


def sample(name: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8")))


def match_id(match: dict[str, Any]) -> str:
    return str(match["url"].strip("/").split("/")[-1])


def server_error(code: int, retry: str | None = None) -> HTTPError:
    headers = Message()
    if retry is not None:
        headers["Retry-After"] = retry
    return HTTPError(scores.API_ROOT, code, "test", headers, None)


class Server:
    def __init__(self) -> None:
        self.now = NOW
        self.wall_shift = 0
        self.days: dict[str, list[Any]] = {}
        self.matches: dict[str, dict[str, Any] | BaseException] = {}
        self.standings = sample("standings-ucl")
        self.team = sample("team-real-madrid")
        self.calls: Counter[tuple[str, str]] = Counter()
        self.failure: BaseException | None = None
        self.feed = scores.ScoreFeed(
            self.fetch, lambda: self.now + self.wall_shift, lambda: self.now - NOW
        )

    def add(self, data: dict[str, Any], day: str = TODAY) -> None:
        self.days.setdefault(day, []).append(data["match"])
        self.matches[match_id(data["match"])] = data

    def fetch(self, path: str) -> object:
        url = urlsplit(path)
        params = parse_qs(url.query)
        endpoint = url.path.strip("/")
        assert params.pop("sport") == ["football"]
        if endpoint == "fixtures":
            key = params["date"][0]
            result: object = {"matches": self.days.get(key, [])}
        elif endpoint == "match":
            key = params["id"][0]
            result = self.matches[key]
        elif endpoint == "standings":
            key = params["slug"][0]
            result = self.standings
        else:
            assert endpoint == "team"
            assert params["limit"] == ["10"]
            key = params["slug"][0]
            result = self.team
        self.calls[endpoint, key] += 1
        if self.failure is not None:
            raise self.failure
        if isinstance(result, BaseException):
            raise result
        return result


def test_off_and_preferences(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from usage_common import prefs

    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "prefs.json")
    assert scores.football_league() == LEAGUE
    assert scores.football_projects_folded() is False
    assert not scores.save_football_league(["off"])
    scores.save_football_projects_folded("true")
    assert not prefs.PREFERENCES_FILE.exists()
    assert not scores.save_football_league("off")
    prefs.PREFERENCES_FILE.write_text('{"usage.footballLeague":"off"}')
    scores.save_football_projects_folded(True)
    assert scores.football_league() == LEAGUE
    assert scores.football_projects_folded() is True
    prefs.PREFERENCES_FILE.write_text(
        '{"usage.footballLeague":{},"usage.worldCupProjectsFolded":1}'
    )
    assert scores.football_league() == LEAGUE
    assert scores.football_projects_folded() is False


def test_shape_sort_time_window_and_endpoint_caches() -> None:
    server = Server()
    finished, live, upcoming = map(sample, ("match-finished", "match-live", "match-upcoming"))
    outside = {**finished["match"], "url": "/outside/", "time": "2026-12-27T03:53:59Z"}
    for item in (finished, upcoming, live):
        server.add(item)
    server.days[TODAY].append(outside)
    server.standings["tables"][0]["rows"].append(
        {"team_slug": live["match"]["home_slug"], "pos": 2, "pts": 19}
    )
    season = {"w": 12, "d": 2, "l": 4, "gf": 39, "ga": 22}
    for side, extra in (
        ("home", {**season, "form": "DWLLDW"}),
        ("away", {**season, "form": "W?"}),
    ):
        server.standings["tables"][0]["rows"].append(
            {"team_slug": upcoming["match"][f"{side}_slug"], "pos": 3, "pts": 38, **extra}
        )
    result = server.feed.poll(LEAGUE)
    assert result["nextPollMs"] == 60_000
    current, future, done = result["matches"]
    assert future["home"]["rank"] == {"pos": 3, "pts": 38, **season, "form": "WLLDW"}
    assert future["away"]["rank"] == {"pos": 3, "pts": 38}
    assert [m["state"] for m in (current, future, done)] == ["live", "next", "done"]
    assert set(current) == {
        "id",
        "rev",
        "extra",
        "home",
        "away",
        "weather",
        "state",
        "minute",
        "kickoff",
        "venue",
        "round",
        "events",
        "stats",
    }
    assert current["rev"] > 0
    assert current["weather"] == "rain"
    assert current["stats"]["ball"] == [61, 39]
    assert current["home"]["rank"] == {"pos": 2, "pts": 19}
    assert current["home"]["count"]["yellow"] > 0
    assert current["events"][0]["kind"] == "goal"
    assert future["home"]["score"] is None
    assert done["events"][0]["player"] == "João Pedro"
    assert server.calls["fixtures", "2026-12-26"] == server.calls["fixtures", "2026-12-28"] == 1
    server.now += 60
    server.feed.poll(LEAGUE)
    assert server.calls["fixtures", TODAY] == 2
    assert server.calls["fixtures", "2026-12-26"] == server.calls["fixtures", "2026-12-28"] == 1
    assert server.calls["match", match_id(live["match"])] == 2
    assert server.calls["match", match_id(upcoming["match"])] == 1
    server.now = NOW + 600
    server.feed.poll(LEAGUE)
    assert server.calls["fixtures", "2026-12-26"] == server.calls["fixtures", "2026-12-28"] == 2
    assert server.calls["match", match_id(upcoming["match"])] == 2
    server.now = NOW + 3600
    server.feed.poll(LEAGUE)
    assert server.calls["standings", LEAGUE] == 2
    assert server.calls["match", match_id(finished["match"])] == 3


def test_idle_reopen_and_kickoff_boundary() -> None:
    server = Server()
    upcoming = sample("match-upcoming")
    upcoming["match"]["time"] = datetime.fromtimestamp(NOW + 650).astimezone().isoformat()
    server.add(upcoming)
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 55_000
    calls = server.calls.copy()
    server.now += 30
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 25_000
    assert server.calls == calls
    server.now += 25
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 60_000
    assert server.calls["fixtures", TODAY] == 2


def test_poll_wakes_at_local_midnight() -> None:
    server = Server()
    midnight = datetime.combine(
        datetime.fromtimestamp(NOW).date() + timedelta(days=1), datetime.min.time()
    )
    server.now = midnight.timestamp() - 20
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 55_000


def test_revision_never_rewinds_or_refreshes_an_unchanged_match() -> None:
    server = Server()
    live = sample("match-live")
    live.pop("updated")
    server.add(live)
    identifier = match_id(live["match"])
    first = server.feed.poll(LEAGUE)["matches"][0]
    server.matches[identifier] = {"match": {**live["match"], "home_score": 9}, "updated": NOW - 1}
    server.now += 60
    second = server.feed.poll(LEAGUE)["matches"][0]
    assert second["home"]["score"] == 9 and second["rev"] > first["rev"]
    server.matches[identifier] = live
    server.now = NOW + 180
    assert server.feed.poll(LEAGUE)["matches"][0] == second
    server.matches[identifier] = {"match": {**live["match"], "home_score": 5}, "updated": NOW - 2}
    server.now += 60
    assert server.feed.poll(LEAGUE)["matches"][0] == second
    server.matches[identifier] = {"match": {**live["match"], "home_score": 6}, "updated": NOW - 1}
    server.now += 60
    third = server.feed.poll(LEAGUE)["matches"][0]
    assert third["home"]["score"] == 6 and third["rev"] > second["rev"]


@pytest.mark.parametrize(
    ("code", "retry", "delay"),
    [
        (429, "120", 120),
        (503, "1", 60),
        (502, "120", 120),
        (429, "9000", 9000),
        (429, "999999", 86400),
        (503, formatdate(NOW + 150, usegmt=True), 90),
    ],
)
def test_rate_limit_stops_every_request(code: int, retry: str, delay: int) -> None:
    server = Server()
    server.add(sample("match-live"))
    original = server.feed.poll(LEAGUE)["matches"]
    server.now += 60
    server.failure = server_error(code, retry)
    before = server.calls.total()
    result = server.feed.poll(LEAGUE)
    assert result["matches"] == original
    # A long back-off asks the panel to come back once the live score is stale.
    assert result["nextPollMs"] == min(delay * 1000, 120_001)
    assert server.calls.total() == before + 1
    server.now += delay - 1
    assert server.feed.poll(scores.LEAGUES[1])["nextPollMs"] == 1000
    if delay > 120:
        assert server.feed.poll(LEAGUE)["matches"] == []
    assert server.calls.total() == before + 1
    server.failure = None
    server.now += 1
    server.feed.poll(LEAGUE)
    assert server.calls.total() > before + 1


@pytest.mark.parametrize(("limited", "ceiling"), [(True, 1800), (False, 600)])
def test_backoff_doubles_and_logs_once(
    limited: bool, ceiling: int, caplog: pytest.LogCaptureFixture
) -> None:
    server = Server()
    server.failure = server_error(503) if limited else OSError("offline")
    for attempt in range(8):
        delay = min(60 * 2**attempt, ceiling)
        assert server.feed.poll(LEAGUE)["nextPollMs"] == delay * 1000
        before = server.calls.total()
        server.now += delay - 1
        assert server.feed.poll(LEAGUE)["nextPollMs"] == 1000
        assert server.calls.total() == before
        server.now += 1
    assert len([record for record in caplog.records if record.name == scores.__name__]) == 1


def test_detail_failure_preserves_good_result_but_live_expires() -> None:
    server = Server()
    live = sample("match-live")
    server.add(live)
    original = server.feed.poll(LEAGUE)["matches"]
    server.matches[match_id(live["match"])] = {"match": {"url": "wrong"}}
    server.now += 60
    assert server.feed.poll(LEAGUE) == {
        "league": LEAGUE,
        "matches": original,
        "favorites": [],
        "nextPollMs": 60_000,
    }
    server.now = NOW + 181
    assert server.feed.poll(LEAGUE)["matches"] == original
    server.failure = OSError("offline")
    server.now = NOW + 362
    assert server.feed.poll(LEAGUE)["matches"] == []


def test_next_fixture_search_and_empty_days() -> None:
    server = Server()
    match = sample("match-upcoming")
    match["match"]["time"] = "2026-12-30T12:00:00Z"
    server.add(match, "2026-12-30")
    assert server.feed.poll(LEAGUE)["matches"][0]["kickoff"] == "2026-12-30T12:00:00+00:00"
    assert server.calls["fixtures", "2026-12-29"] == 1
    assert server.calls["fixtures", "2026-12-31"] == 0
    server.now += 600
    server.feed.poll(LEAGUE)
    assert server.calls["fixtures", "2026-12-29"] == 1
    assert server.calls["fixtures", "2026-12-30"] == 1


def test_team_fallback_filters_league_and_uses_earliest_fixture_of_day() -> None:
    server = Server()
    league = scores.LEAGUES[-1]
    team_game = next(m for m in server.team["matches"] if m["competition_slug"] == league)
    earlier = {**team_game, "url": "/earlier/", "time": "2027-01-19T18:00:00Z"}
    for match in (team_game, earlier):
        server.add({"match": match}, "2027-01-19")
    result = server.feed.poll(league)
    assert result["matches"][0]["id"] == earlier["url"]
    assert server.calls["fixtures", "2027-01-03"] == 1  # day seven
    assert server.calls["fixtures", "2027-01-04"] == 0
    assert server.calls["team", "real-madrid"] == 1
    assert server.calls["fixtures", "2027-01-19"] == 1
    server.now += 21599
    server.feed.poll(league)
    assert server.calls["team", "real-madrid"] == 1
    server.now += 60
    server.feed.poll(league)
    assert server.calls["team", "real-madrid"] == 2


def test_finished_cache_keeps_at_most_forty_details() -> None:
    server = Server()
    match = {**sample("match-finished")["match"], "time": "2026-12-27T12:00:00Z"}
    for index in range(41):
        server.add({"match": {**match, "url": f"/match-{index}/"}})
    assert len(server.feed.poll(LEAGUE)["matches"]) == 41
    assert server.calls["match", "match-0"] == 1
    server.now += 60
    server.feed.poll(LEAGUE)
    assert len(server.feed._leagues[LEAGUE].details) == 40
    assert server.calls["match", "match-40"] == 1


def test_malformed_rows_and_responses_are_safe() -> None:
    server = Server()
    data = sample("match-upcoming")
    data["match"].update(
        home_score={},
        stats=[None, {"label": [], "home": "nan"}],
        incidents=[False, {"side": "home", "type": {}}],
        weather={"code": []},
        round={},
    )
    server.add(data)
    server.days[TODAY].extend([None, [], {}, {"url": 42}, {**data["match"], "time": {}}])
    server.standings["tables"] = [None, {"rows": [{"team_slug": [], "pos": 1}]}]
    result = server.feed.poll("invalid league")
    assert result["league"] == LEAGUE
    assert len(result["matches"]) == 1
    assert result["matches"][0]["home"]["score"] is None
    assert result["matches"][0]["events"] == []
    assert scores.ScoreFeed(lambda _: [None]).poll(LEAGUE, NOW)["matches"] == []


def test_concurrent_live_polls_share_requests() -> None:
    server = Server()
    server.add(sample("match-live"))
    entered, overlap = threading.Event(), threading.Event()

    def fetch(path: str) -> object:
        entered.set()
        assert overlap.wait(5)
        return server.fetch(path)

    feed = scores.ScoreFeed(fetch, lambda: NOW, lambda: 0)
    results = []

    def concurrent() -> None:
        assert entered.wait(5)
        overlap.set()
        results.append(feed.poll(LEAGUE))

    worker = threading.Thread(target=concurrent)
    worker.start()
    result = feed.poll(LEAGUE)
    worker.join(5)
    assert results == [result]
    assert server.calls["fixtures", TODAY] == 1


class FakeHTTPS(HTTPSHandler):
    def __init__(self, body: bytes, *, redirect: bool = False) -> None:
        super().__init__()
        self.body, self.redirect = body, redirect
        self.urls: list[str] = []

    def https_open(self, request: Request) -> Any:
        from urllib.response import addinfourl

        self.urls.append(request.full_url)
        assert request.get_header("User-agent") == scores.USER_AGENT
        assert request.get_header("Accept-encoding") == "gzip"
        assert getattr(request, "timeout") == 12  # noqa: B009
        headers = Message()
        headers["Content-Encoding"] = "gzip"
        if self.redirect:
            headers["Location"] = "https://example.invalid/api/v1/fixtures/"
        response = addinfourl(
            io.BytesIO(self.body), headers, request.full_url, code=302 if self.redirect else 200
        )
        setattr(response, "msg", "test")  # noqa: B010
        return response


def test_redirect_to_other_host_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeHTTPS(b"", redirect=True)
    monkeypatch.setattr(scores, "build_opener", lambda handler: build_opener(handler, fake))
    with pytest.raises(HTTPError, match="302"):
        scores._fetch("fixtures/?sport=football")
    assert fake.urls == [scores.API_ROOT + "fixtures/?sport=football"]


@pytest.mark.parametrize("compressed", [True, False])
def test_response_size_limits(monkeypatch: pytest.MonkeyPatch, compressed: bool) -> None:
    body = b"x" * (scores.MAX_BYTES + 1)
    fake = FakeHTTPS(gzip.compress(body) if compressed else body)
    monkeypatch.setattr(scores, "build_opener", lambda handler: build_opener(handler, fake))
    with pytest.raises(ValueError, match="size limit"):
        scores._fetch("fixtures/?sport=football")


def test_valid_gzip(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeHTTPS(gzip.compress(b'{"matches":[]}'))
    monkeypatch.setattr(scores, "build_opener", lambda handler: build_opener(handler, fake))
    assert scores._fetch("fixtures/?sport=football") == {"matches": []}


def test_panel_worker_coalesces_replies_and_escapes_script(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Callable
    from queue import Queue

    from panels import football

    pending: Queue[Callable[[], None]] = Queue()
    entered, release = threading.Event(), threading.Event()
    calls: list[str] = []
    scripts: list[str] = []
    assert_stale = ["stale"]
    requests = football.FootballRequests()

    def poll(league: str, **kwargs: object) -> dict[str, object]:
        calls.append(league)
        entered.set()
        assert release.wait(5)
        return {"league": league, "matches": ["</script>\u2028&"], "nextPollMs": 60_000}

    monkeypatch.setattr(football, "football_league", lambda: LEAGUE)
    monkeypatch.setattr(requests.feed, "poll", poll)
    active = True
    requests.request(pending.put, lambda: True, scripts.append)
    assert entered.wait(5)
    requests.request(pending.put, lambda: True, scripts.append)
    requests.request(pending.put, lambda: active, assert_stale.append)
    active = False
    release.set()
    assert not scripts
    pending.get(timeout=5)()
    assert calls == [LEAGUE]
    assert len(scripts) == 2 and scripts[0] == scripts[1]
    assert assert_stale == ["stale"]
    script = scripts[0]
    assert "<" not in script and "&" not in script and "\u2028" not in script
    assert json.loads(script.removeprefix("window.usageFootballScores?.(")[:-1])["matches"] == [
        "</script>\u2028&"
    ]


@pytest.mark.parametrize(
    "value", [True, False, -1, 100, 0.5, "1e100", "99.00000000000000001", "nan", {}]
)
def test_invalid_scores_are_unknown(value: object) -> None:
    match = sample("match-live")["match"]
    match.update(home_score=value, away_shootout_score=value)
    card = scores._convert(match, {}, 1)
    assert card["home"]["score"] is None
    assert card["away"]["pens"] is None


def test_numeric_bounds_phases_and_goal_types() -> None:
    match = sample("match-live")["match"]
    match.update(
        home_score="99",
        away_shootout_score=0,
        live_minute=None,
        status_text="Penalty shootout",
        stats=[
            {"label": "Ball Possession", "home": 100, "away": 101},
            {"label": "Shots on Target", "home": 999, "away": -1},
            {"label": "Corners", "home": 1000, "away": 1.5},
        ],
        incidents=[
            {"type": kind, "side": "home", "time": "45+2"}
            for kind in ("Goal", "Own goal", "Penalty goal")
        ],
    )
    card = scores._convert(match, {}, 1)
    assert (card["state"], card["home"]["score"], card["away"]["pens"]) == ("pens", 99, 0)
    assert card["stats"] is None
    assert card["away"]["count"]["on"] is None and card["home"]["count"]["on"] == 999
    match["stats"][0]["away"] = 0
    match["stats"][1]["away"] = 0
    assert scores._convert(match, {}, 1)["stats"] == {"ball": [100, 0], "shots": [999, 0]}
    assert card["home"]["count"]["corners"] is card["away"]["count"]["corners"] is None
    assert [event["kind"] for event in card["events"]] == ["goal", "own", "pen"]
    match["status_text"] = "Penalty goal"
    assert scores._convert(match, {}, 1)["state"] == "live"


def test_missing_shots_row_means_neither_side_has_one() -> None:
    match = sample("match-live")["match"]
    match["stats"] = [{"label": "Ball Possession", "home": 24, "away": 76}]
    assert scores._convert(match, {}, 1)["stats"] == {"ball": [24, 76], "shots": [0, 0]}
    match["stats"] = [{"label": "Shots on Target", "home": 1, "away": 0}]
    assert scores._convert(match, {}, 1)["stats"] is None


def test_live_league_cache_survives_switching_and_reopening() -> None:
    server = Server()
    server.add(sample("match-live"))
    first = server.feed.poll(LEAGUE)
    server.feed.poll(scores.LEAGUES[1])
    calls = server.calls.copy()
    server.now += 54
    assert server.feed.poll(LEAGUE)["matches"] == first["matches"]
    assert server.calls == calls
    server.now += 1
    assert server.feed.poll(LEAGUE)["matches"] == first["matches"]
    assert server.calls["fixtures", TODAY] > calls["fixtures", TODAY]


@pytest.mark.parametrize(("window", "limit"), [(60, 40), (86400, 6000)])
def test_rolling_request_budget_is_shared(window: int, limit: int) -> None:
    server = Server()
    if window == 86400:
        # Fill the day from earlier leagues while leaving the last minute open.
        server.feed._requests.extend([-120] * (limit - 1))
    else:
        for league in scores.LEAGUES[:-2]:
            server.feed.poll(league)
    league = scores.LEAGUES[-2]
    result = server.feed.poll(league)
    assert len(server.feed._requests) == limit
    assert result["nextPollMs"] == (window if window == 60 else window - 120) * 1000
    calls = server.calls.copy()
    server.now += (window if window == 60 else window - 120) - 1
    assert server.feed.poll(scores.LEAGUES[-1])["nextPollMs"] == 1000
    assert server.calls == calls
    server.now += 1
    server.feed.poll(scores.LEAGUES[-1])
    assert server.calls.total() > calls.total()


@pytest.mark.parametrize(("blocked", "cached"), [(True, False), (True, True), (False, False)])
def test_waiting_requires_quota_and_no_matches(blocked: bool, cached: bool) -> None:
    server = Server()
    if cached:
        live = sample("match-live")
        live["updated"] = NOW
        server.add(live)
        assert server.feed.poll(LEAGUE)["matches"]
    if blocked:
        server.feed._requests.extendleft([-1] * 40)
    reply = server.feed.poll(LEAGUE)
    assert bool(reply["matches"]) is cached
    if blocked and not cached:
        assert reply["waiting"] is True
    else:
        assert "waiting" not in reply


def test_waiting_after_an_error_pause() -> None:
    server = Server()
    server.feed._retry_until = server.feed._monotonic() + 60
    reply = server.feed.poll(LEAGUE)
    assert reply["matches"] == []
    assert reply["waiting"] is True


def test_live_freshness_uses_success_and_source_age() -> None:
    server = Server()
    live = sample("match-live")
    live["updated"] = NOW
    server.add(live)
    first = server.feed.poll(LEAGUE)["matches"]
    server.now += 180
    assert server.feed.poll(LEAGUE)["matches"] == first
    server.now += 721
    assert server.feed.poll(LEAGUE)["matches"] == []
    live["updated"] = server.now
    server.now += 55
    assert server.feed.poll(LEAGUE)["matches"] == first
    server.failure = OSError("offline")
    server.now += 181
    assert server.feed.poll(LEAGUE)["matches"] == []


def test_finished_details_correct_until_five_hours_from_kickoff() -> None:
    server = Server()
    game = sample("match-finished")
    server.add(game)
    initial = server.feed.poll(LEAGUE)["matches"][0]
    identifier = match_id(game["match"])
    game["match"]["home_score"] = "9"
    server.now += 599
    assert server.feed.poll(LEAGUE)["matches"] == [initial]
    server.now += 55
    game["updated"] = server.now
    corrected = server.feed.poll(LEAGUE)["matches"][0]
    assert corrected["home"]["score"] == 9 and corrected["rev"] > initial["rev"]
    assert server.calls["match", identifier] == 2
    server.now = datetime.fromisoformat("2026-12-27T19:00:00+00:00").timestamp()
    game["match"]["home_score"] = "8"
    game["updated"] = server.now
    assert server.feed.poll(LEAGUE)["matches"] == [corrected]
    assert server.calls["match", identifier] == 2


def test_only_fresh_fixture_can_replace_score_and_status_on_failed_detail() -> None:
    server = Server()
    live = sample("match-live")
    server.add(live)
    initial = server.feed.poll(LEAGUE)["matches"][0]
    live["match"].update(home_score="9", status="finished")
    server.failure = OSError("offline")
    server.now += 60
    assert server.feed.poll(LEAGUE)["matches"] == [initial]
    server.failure = None
    server.matches[match_id(live["match"])] = OSError("detail offline")
    server.now += 60
    corrected = server.feed.poll(LEAGUE)["matches"][0]
    assert (corrected["home"]["score"], corrected["state"]) == (9, "done")
    assert corrected["rev"] > initial["rev"]


def test_wall_clock_jump_does_not_extend_cooldown_or_cache_lifetime() -> None:
    server = Server()
    live = sample("match-live")
    server.add(live)
    server.feed.poll(LEAGUE)
    server.now += 55
    server.failure = OSError("offline")
    server.feed.poll(LEAGUE)
    calls = server.calls.copy()
    server.wall_shift = -3600
    server.now += 59
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 1000
    server.wall_shift = 86400
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 1000
    assert server.calls == calls
    server.wall_shift = -3600
    server.now += 1
    assert server.feed.poll(LEAGUE)["matches"]
    server.now += 66
    assert server.feed.poll(LEAGUE)["matches"] == []


def test_unconfirmed_past_kickoff_expires_and_no_longer_requests_fast_poll() -> None:
    server = Server()
    upcoming = sample("match-upcoming")
    upcoming["match"]["time"] = datetime.fromtimestamp(NOW + 30, UTC).isoformat()
    server.add(upcoming)
    assert server.feed.poll(LEAGUE)["nextPollMs"] == 60_000
    server.failure = OSError("offline")
    server.now += 929
    result = server.feed.poll(LEAGUE)
    assert result["matches"][0]["state"] == "next" and result["nextPollMs"] == 1000
    server.now += 1
    result = server.feed.poll(LEAGUE)
    assert result["matches"] == [] and result["nextPollMs"] == 59_000
    server.now += 59
    server.failure = None
    result = server.feed.poll(LEAGUE)
    assert result["matches"][0]["state"] == "next" and result["nextPollMs"] == 600_000


@pytest.mark.parametrize("wrong_fixture", [True, False])
def test_rejects_matches_from_other_leagues(wrong_fixture: bool) -> None:
    server = Server()
    live = sample("match-live")
    server.add(live)
    wrong = {**live["match"], "competition_slug": scores.LEAGUES[1], "home_score": 99}
    if wrong_fixture:
        server.days[TODAY] = [wrong]
    else:
        server.matches[match_id(wrong)] = {**live, "match": wrong}
    cards = server.feed.poll(LEAGUE)["matches"]
    if wrong_fixture:
        assert not cards and not server.calls["match", match_id(wrong)]
    else:
        assert cards[0]["home"]["score"] == int(live["match"]["home_score"])


@pytest.mark.parametrize("kickoff", ["2026-12-27T19:00:00", "2026-12-28T03:00:00+08:00"])
def test_kickoff_is_always_sent_in_utc(kickoff: str) -> None:
    server = Server()
    game = sample("match-upcoming")
    game["match"]["time"] = kickoff
    server.add(game)
    assert server.feed.poll(LEAGUE)["matches"][0]["kickoff"] == "2026-12-27T19:00:00+00:00"


def test_deadline_discards_batch_and_stops_requests() -> None:
    server = Server()
    server.add(sample("match-live"))

    def slow(path: str) -> object:
        data = server.fetch(path)
        if path.startswith("match/"):
            server.now += 30
        return data

    server.feed = scores.ScoreFeed(slow, lambda: server.now, lambda: server.now - NOW)
    result = server.feed.poll(LEAGUE)
    assert result["matches"] == []
    assert server.calls.total() == 5
    assert not server.feed._leagues[LEAGUE].days
    assert server.feed._retry_until == 0
    server.now += 25
    server.feed._send = lambda path, _: server.fetch(path)
    assert server.feed.poll(LEAGUE)["matches"]


@pytest.mark.parametrize("switch", [True, False])
def test_panel_cancels_old_batch_on_league_switch_or_hide(
    monkeypatch: pytest.MonkeyPatch,
    switch: bool,
) -> None:
    from collections.abc import Callable
    from queue import Queue

    from panels import football

    league, visible = LEAGUE, True
    monkeypatch.setattr(football, "football_league", lambda: league)
    ui: Queue[Callable[[], None]] = Queue()
    entered, release, exited = threading.Event(), threading.Event(), threading.Event()
    server = Server()
    requests = football.FootballRequests()
    sent: list[str] = []
    scripts: list[str] = []

    def fetch(path: str) -> object:
        sent.append(path)
        if len(sent) == 1:
            entered.set()
            assert release.wait(5)
            exited.set()
            raise OSError("superseded request")
        return server.fetch(path)

    requests.feed = scores.ScoreFeed(fetch, lambda: NOW, lambda: 0)
    requests.request(ui.put, lambda: visible, scripts.append)
    ui.get(timeout=5)()
    assert entered.wait(5)
    try:
        if switch:
            league = scores.LEAGUES[1]
            requests.request(ui.put, lambda: visible, scripts.append)
            # The current league can finish while the superseded transport is blocked.
            while not scripts:
                ui.get(timeout=5)()
            assert f'"league": "{league}"' in scripts[0]
            assert not any(LEAGUE in url for url in sent[1:])
        else:
            visible = False
            requests.cancel()
            assert not scripts and len(sent) == 1
        assert not exited.is_set()
        if not ui.empty():
            ui.get(timeout=5)()
        assert all(f'"league": "{LEAGUE}"' not in script for script in scripts)
        assert not requests.feed._leagues[LEAGUE].days
        assert requests.feed._retry_until == 0
    finally:
        release.set()
    assert exited.wait(5)


def test_deadline_replies_while_transport_still_blocks() -> None:
    from queue import Queue

    clock = 0.0
    entered, release = threading.Event(), threading.Event()
    replies: Queue[scores.Row] = Queue()
    calls: list[str] = []

    def fetch(path: str) -> object:
        calls.append(path)
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
        return {"tables": [{"rows": []}]} if path.startswith("standings/") else {"matches": []}

    feed = scores.ScoreFeed(fetch, lambda: NOW, lambda: clock)
    worker = threading.Thread(target=lambda: replies.put(feed.poll(LEAGUE)), daemon=True)
    worker.start()
    try:
        assert entered.wait(5)
        clock += 30
        assert replies.get(timeout=5)["matches"] == []
        assert len(calls) == 1
        assert not release.is_set()
        assert feed.poll(scores.LEAGUES[1])["league"] == scores.LEAGUES[1]
    finally:
        release.set()


@pytest.mark.parametrize(("source", "expected"), [(None, 2), (NOW - 1, 2), (NOW, 2), (NOW + 60, 1)])
def test_failed_detail_only_allows_score_decrease_from_newer_fixture(
    source: float | None, expected: int
) -> None:
    server = Server()
    game = sample("match-live")
    row = game["match"]
    game["updated"] = NOW
    server.add(game)
    initial = server.feed.poll(LEAGUE)["matches"][0]
    assert (initial["home"]["score"], initial["away"]["score"]) == (2, 0)

    server.now += 60
    row.update(updated=source, home_score=1, away_score=1)
    server.matches[match_id(row)] = TimeoutError("detail offline")
    card = server.feed.poll(LEAGUE)["matches"][0]
    assert (card["home"]["score"], card["away"]["score"]) == (expected, 1)


@pytest.mark.parametrize("detail_available", [True, False])
def test_finished_match_keeps_observed_extra_time(detail_available: bool) -> None:
    server = Server()
    game = sample("match-live")
    row = game["match"]
    row.update(status_text="Extra time", live_minute=110)
    server.add(game)
    assert server.feed.poll(LEAGUE)["matches"][0]["extra"] is True

    server.now += 60
    row.update(status="finished", status_text="Finished")
    game["updated"] = server.now
    if not detail_available:
        server.matches[match_id(row)] = OSError("detail offline")
    card = server.feed.poll(LEAGUE)["matches"][0]
    assert card["state"] == "done" and card["extra"] is True


def test_every_club_in_the_panel_has_a_menu_name_in_each_language() -> None:
    from panels.football import _club_names

    html = (Path(__file__).parents[1] / "assets/panels/world_cup.html").read_text(encoding="utf-8")
    table = html[html.index("const CLUBS = {") :]
    table = table[: table.index("};")]
    clubs = _club_names()
    assert list(clubs) == [line.split('"')[1] for line in table.splitlines() if '": [' in line]
    assert len(clubs) > 100
    assert clubs["arsenal"] == {
        "zh-TW": "兵工廠",
        "zh-CN": "阿森纳",
        "en": "Arsenal",
        "ja": "アーセナル",
        "ko": "아스널",
    }


def test_football_favorites_reorder_cached_matches_stably_by_tier() -> None:
    server = Server()
    rows = (
        ("other-live", -1800, "live"),
        ("favorite-live", -1200, "live"),
        ("favorite-next", 7200, "upcoming"),
        ("favorite-final", -6000, "finished"),
        ("other-next", 3600, "upcoming"),
        ("favorite-old-final", -40000, "finished"),
    )
    for name, offset, status in rows:
        time = datetime.fromtimestamp(NOW + offset, UTC).isoformat()
        row = dict(
            sample("match-live")["match"],
            url=f"/{name}/",
            time=time,
            home_slug=name,
            away_slug="visitor",
            status=status,
        )
        server.add({"match": row}, day=time[:10])
    original = server.feed.poll(LEAGUE)
    assert [m["id"] for m in original["matches"]] == [
        "/other-live/",
        "/favorite-live/",
        "/other-next/",
        "/favorite-next/",
        "/favorite-old-final/",
        "/favorite-final/",
    ]
    before = server.calls.copy()
    favorites = [name for name, _, _ in rows if name.startswith("favorite-")]
    for name in favorites:
        assert scores.save_football_favorite(name, True)
    result = server.feed.poll(LEAGUE)
    expected = [1, 3, 5, 0, 2, 4]
    assert result["matches"] == [original["matches"][i] for i in expected]
    assert result["favorites"] == favorites
    assert result["nextPollMs"] == original["nextPollMs"]
    assert server.calls == before
