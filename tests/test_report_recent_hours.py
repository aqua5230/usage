from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

from adapters.types import UsageEntry
from analyzer import usage_snapshot
from analyzer.report_recent_hours import build_recent_hours


def _entry(timestamp: str, tokens: int = 10, agent: str = "codex") -> UsageEntry:
    return UsageEntry(
        timestamp=datetime.fromisoformat(timestamp),
        session_id=timestamp,
        message_id=timestamp,
        request_id="request",
        model="test",
        input_tokens=tokens,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=None,
        project="test",
        agent_id=agent,
    )


def test_recent_hours_uses_local_calendar_across_midnight() -> None:
    now = datetime(2027, 1, 1, 16, 22, tzinfo=UTC)
    zone = timezone(timedelta(hours=8))
    start = _entry("2026-12-20T00:00:00+08:00")
    before_midnight = _entry("2027-01-01T15:59:00+00:00", 50)
    after_midnight = _entry("2027-01-01T16:00:00+00:00", 30, "claude-code")
    data = build_recent_hours(
        [
            start,
            before_midnight,
            after_midnight,
            replace(after_midnight),
            _entry("2027-01-02T00:20:00"),
            _entry("2027-01-01T16:23:00+00:00", 500, "future"),
            _entry("2026-12-19T23:59:00+08:00", 500, "old"),
        ],
        {"codex": "Codex", "claude-code": "Claude Code"},
        now,
        zone=zone,
    )
    assert (data["now"], data["start"], data["covers_from"]) == (
        "2027-01-02 00:22",
        "2026-12-20",
        "2026-12-20",
    )
    codex, claude = data["agents"]
    assert (codex["id"], codex["name"], claude["id"], claude["name"]) == (
        "codex",
        "Codex",
        "claude-code",
        "Claude Code",
    )
    assert len(codex["hours"]) == len(claude["hours"]) == 14
    assert all(len(day) == 24 for agent in data["agents"] for day in agent["hours"])
    assert codex["hours"][0][0] == 10
    assert codex["hours"][12][23] == 50
    assert codex["hours"][13][0] == 10
    assert claude["hours"][13][0] == 30
    assert sum(map(sum, codex["hours"])) == 70
    assert sum(map(sum, claude["hours"])) == 30


def test_recent_hours_uses_actual_coverage_and_excludes_timestamp_fallbacks() -> None:
    now = datetime(2027, 1, 2, 13, tzinfo=UTC)
    real = _entry("2026-12-29T14:00:00+00:00")
    ledger = replace(
        _entry("2026-12-20T00:00:00+00:00"),
        session_id="usage-ledger:old",
    )
    replay_id = f"{usage_snapshot._REPLAY_ID_PREFIX}old"
    replay = replace(
        _entry("2026-12-22T00:00:00+00:00"),
        message_id=replay_id,
        request_id=replay_id,
    )
    data = build_recent_hours([real, ledger, replay], {}, now, zone=UTC)
    assert data["covers_from"] == "2026-12-29"
    assert sum(map(sum, data["agents"][0]["hours"])) == 10


def test_recent_hours_empty_data_do_not_imply_coverage() -> None:
    now = datetime(2027, 1, 2, 13, tzinfo=UTC)
    assert build_recent_hours([], {}, now, zone=UTC) == {
        "now": "2027-01-02 13:00",
        "start": "2026-12-20",
        "covers_from": None,
        "agents": [],
    }
