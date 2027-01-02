from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import zstandard

from adapters import agy, rate_limits
from adapters.types import UsageEntry
from analyzer import dispatch_ledger as ledger
from analyzer import session_titles
from loaders import agy_loader, agy_quota_probe, cache_quarantine, codex_loader

NOW = datetime(2026, 9, 26, 12, tzinfo=UTC)
A = "11111111-1111-1111-1111-111111111111"
B = "22222222-2222-2222-2222-222222222222"
TITLES = {A: "Task A", B: "Task B"}


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    claude = tmp_path / ".claude"
    codex = tmp_path / ".codex" / "sessions"
    agy = tmp_path / ".gemini" / "conversations"
    monkeypatch.setattr(ledger, "claude_config_dirs", lambda: [claude])
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", codex)
    monkeypatch.setattr(agy_loader, "AGY_SESSIONS_DIR", agy)
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", tmp_path / ".usage" / "agy-quota.json")
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / ".usage" / "quarantine")
    monkeypatch.setattr(ledger, "resolve_conversation_project", lambda cwd, *_args: "test-project")
    ledger._file_cache.clear()
    ledger._codex_cache.clear()
    return claude, codex, agy


def _claude(
    root: Path, session: str, command: str, cwd: str = "/work/a", when: datetime = NOW
) -> None:
    path = root / "projects" / "project" / f"{session}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    block = {"type": "tool_use", "name": "Bash", "input": {"command": command}}
    lines = [
        {"type": "ai-title", "aiTitle": TITLES.get(session, ""), "sessionId": session},
        {
            "type": "assistant",
            "timestamp": when.isoformat(),
            "cwd": cwd,
            "message": {"content": [block]},
        },
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n")
    os.utime(path, (NOW.timestamp(), NOW.timestamp()))


def _codex(
    root: Path, session: str, cwd: str = "/work/a", when: datetime = NOW, message: str = "task"
) -> None:
    path = root / f"{when:%Y}" / f"{when:%m}" / f"{when:%d}" / f"rollout-{session}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        {
            "type": "session_meta",
            "timestamp": when.isoformat(),
            "payload": {"originator": "codex_exec", "cwd": cwd, "id": session},
        },
        {"type": "event_msg", "payload": {"type": "user_message", "message": message}},
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n")


def _agy(root: Path, session: str, cwd: str = "/work/a") -> None:
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{session}.db"
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE steps (idx INTEGER, step_payload BLOB)")
        connection.execute("INSERT INTO steps VALUES (0, ?)", (json.dumps({"Cwd": cwd}).encode(),))
    os.utime(path, (NOW.timestamp(), NOW.timestamp()))


@pytest.mark.parametrize("compressed", [False, True])
def test_foreground_dispatch_matches_real_fake_files(
    paths: tuple[Path, Path, Path], compressed: bool
) -> None:
    claude, codex, _ = paths
    _claude(claude, A, "codex exec 'do work'")
    _codex(codex, "child")
    if compressed:
        plain = next(codex.rglob("*.jsonl"))
        plain.with_suffix(".jsonl.zst").write_bytes(zstandard.compress(plain.read_bytes()))
        plain.unlink()
    result = ledger.build_ledger({("codex", "child", "codex"): 1}, NOW)
    assert len(result["rows"]) == 1
    assert result["rows"][0]["title"] == "Task A"
    assert result["rows"][0]["dispatch_count"] == 1


def test_claude_file_cache_reuses_unchanged_file(paths: tuple[Path, Path, Path]) -> None:
    claude, _, _ = paths
    _claude(claude, A, "codex exec task")
    path = claude / "projects" / "project" / f"{A}.jsonl"
    first = ledger._read_dispatches(path)
    assert ledger._read_dispatches(path) is first
    _claude(claude, A, "codex exec task & codex exec second")
    assert len(ledger._read_dispatches(path)) == 2
    assert len(ledger._file_cache) == 1


def test_background_command_with_hidden_brief_matches_by_time(
    paths: tuple[Path, Path, Path],
) -> None:
    claude, codex, _ = paths
    _claude(claude, A, 'codex exec "$(cat brief.md)" &')
    _codex(codex, "child", message="the brief contents are absent from command")
    assert (
        ledger.build_ledger({("codex", "child", "codex"): 1}, NOW)["rows"][0]["title"] == "Task A"
    )


def test_simultaneous_different_cwd_matches_each_owner() -> None:
    dispatches = [
        ledger.Dispatch(NOW, A, "/work/a", "codex exec a", "codex"),
        ledger.Dispatch(NOW, B, "/work/b", "codex exec b", "codex"),
    ]
    assert (
        ledger.match_candidate(ledger.Candidate("codex", "one", NOW, "/work/a"), dispatches, {A, B})
        == A
    )
    assert (
        ledger.match_candidate(ledger.Candidate("codex", "two", NOW, "/work/b"), dispatches, {A, B})
        == B
    )


def test_simultaneous_same_cwd_remains_unowned() -> None:
    dispatches = [ledger.Dispatch(NOW, owner, "/work/a", "codex exec", "codex") for owner in (A, B)]
    assert (
        ledger.match_candidate(ledger.Candidate("codex", "one", NOW, "/work/a"), dispatches, {A, B})
        is None
    )


def test_one_session_three_parallel_dispatches(paths: tuple[Path, Path, Path]) -> None:
    claude, codex, _ = paths
    _claude(claude, A, "codex exec one & codex exec two & codex exec three")
    for n in range(3):
        _codex(codex, f"child-{n}")
    assert ledger.build_ledger({}, NOW)["rows"][0]["dispatch_count"] == 3


def test_undispatched_codex_counts_unowned(paths: tuple[Path, Path, Path]) -> None:
    claude, codex, _ = paths
    _claude(claude, A, "codex exec task")
    _codex(codex, "owned")
    _codex(codex, "outside", when=NOW - timedelta(hours=1))
    assert ledger.build_ledger({}, NOW)["unowned_codex"] == 1


def test_uuid_direct_evidence_overrides_time_window() -> None:
    dispatches = [ledger.Dispatch(NOW, B, "/work/b", "codex exec", "codex")]
    candidate = ledger.Candidate("codex", "child", NOW, "/work/b", f"For Claude session {A}")
    assert ledger.match_candidate(candidate, dispatches, {A, B}) == A


def test_agy_readonly_candidate_and_match(paths: tuple[Path, Path, Path]) -> None:
    claude, _, agy = paths
    _claude(claude, A, "agy -p task")
    _agy(agy, "agy-child")
    result = ledger.build_ledger({}, NOW)
    assert len(result["rows"]) == 1
    assert result["unowned_agy"] == 0


def _entry(when: datetime, session: str, tokens: int, cache_read: int = 0) -> UsageEntry:
    return UsageEntry(
        when, session, session, session, "model", tokens, 0, 0, cache_read, None, "project", "codex"
    )


def test_missing_quota_is_none() -> None:
    assert ledger.estimate_sessions([_entry(NOW, "s", 10)], {}, NOW) == ({}, set())
    assert ledger.estimate_pct(10, 100, None, NOW) is None


def test_cross_period_counts_only_current_tokens() -> None:
    window = ledger.QuotaWindow(50, NOW + timedelta(days=1), timedelta(days=7))
    entries = [
        _entry(NOW - timedelta(days=7), "s", 900),
        _entry(NOW, "s", 100, 200),
        _entry(NOW, "other", 100),
    ]
    assert ledger.estimate_sessions(entries, {"codex": window}, NOW) == (
        {("codex", "s", "codex"): 25, ("codex", "other", "codex"): 25},
        set(),
    )


def test_agy_models_share_group_denominator() -> None:
    window = ledger.QuotaWindow(60, NOW + timedelta(days=1), timedelta(days=7))
    windows = {
        "antigravity:GEMINI MODELS": window,
        "antigravity-model:gemini flash": window,
        "antigravity-model:gemini pro": window,
    }
    entries = [
        _entry(NOW, "flash", 100),
        _entry(NOW, "pro", 200),
    ]
    entries[0].agent_id = entries[1].agent_id = "antigravity"
    entries[0].model = "gemini-3-flash-preview"
    entries[1].model = "gemini-3.1-pro"
    estimates, resets = ledger.estimate_sessions(entries, windows, NOW)
    assert estimates[("antigravity", "flash", "antigravity:GEMINI MODELS")] == pytest.approx(20)
    assert estimates[("antigravity", "pro", "antigravity:GEMINI MODELS")] == pytest.approx(40)


@pytest.mark.parametrize("previous_argon_pool", [False, True])
def test_agy_shared_gemini_pool_includes_argon(
    monkeypatch: pytest.MonkeyPatch, previous_argon_pool: bool
) -> None:
    now = datetime.now(UTC)
    monkeypatch.setattr(rate_limits, "load_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "load_rate_limits", lambda: None)
    monkeypatch.setattr(agy_quota_probe, "_group_seen_at", {})
    if previous_argon_pool:
        window = agy_quota_probe.AgyQuotaWindow(0, "2h 0m", 120)
        previous = agy_quota_probe.AgyQuotaResult(
            [agy_quota_probe.AgyQuotaGroup("GEMINI 4 ARGON", ["Gemini 4 Argon"], window, None)],
            (now - timedelta(minutes=6)).isoformat(),
        )
        agy_quota_probe._carry_missing_groups(previous, None)
        agy_quota_probe._write_cache(previous)

    probed = agy_quota_probe._build_result(
        [
            {
                "name": "Gemini Models",
                "description": (
                    "Models within this group: Gemini 4 Argon, Orchestrator (Carbon), "
                    "Gemini 3.8 Flash"
                ),
                "buckets": [
                    {
                        "window": "weekly",
                        "remaining_fraction": 0.6,
                        "reset_time": (now + timedelta(days=6)).isoformat(),
                    }
                ],
            }
        ]
    )
    assert probed is not None
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: probed)
    loaded = agy_quota_probe.load_quota(allow_cli=True)
    assert loaded is not None
    assert [group.name for group in loaded.groups] == ["GEMINI MODELS"]

    entries = [
        replace(
            _entry(now, session, tokens), agent_id="antigravity", model=agy._normalize_model(model)
        )
        for session, tokens, model in (
            ("argon", 8000, "gemini-4-argon-high"),
            ("flash", 1000, "gemini-3.8-flash-high"),
            ("orchestrator", 1000, "gemini-pro-orchestrator"),
        )
    ]
    estimates, resets = ledger.estimate_sessions(entries, ledger.load_windows(), now)
    assert estimates == pytest.approx(
        {
            ("antigravity", "argon", "antigravity:GEMINI MODELS"): 32,
            ("antigravity", "flash", "antigravity:GEMINI MODELS"): 4,
            ("antigravity", "orchestrator", "antigravity:GEMINI MODELS"): 4,
        }
    )
    assert not resets


def test_agy_hyphenated_group_model_matches(
    paths: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rate_limits, "load_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "load_rate_limits", lambda: None)
    window = agy_quota_probe.AgyQuotaWindow(40, None, 120)
    group = agy_quota_probe.AgyQuotaGroup("CLAUDE AND GPT MODELS", ["GPT-OSS"], window, window)
    monkeypatch.setattr(
        agy_quota_probe,
        "_read_cache",
        lambda: agy_quota_probe.AgyQuotaResult([group], NOW.isoformat()),
    )
    entry = replace(_entry(NOW, "oss", 100), agent_id="antigravity", model="gpt-oss-120b")
    estimates, resets = ledger.estimate_sessions([entry], ledger.load_windows(), NOW)
    assert estimates == {("antigravity", "oss", "antigravity:CLAUDE AND GPT MODELS"): 60}
    assert resets == set()


def test_agy_quota_uses_cache_only(
    paths: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rate_limits, "load_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "load_rate_limits", lambda: None)
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda: pytest.fail("probe called"))
    monkeypatch.setattr(
        agy_quota_probe, "load_quota", lambda: pytest.fail("load called"), raising=False
    )
    window = agy_quota_probe.AgyQuotaWindow(40, None, 120)
    group = agy_quota_probe.AgyQuotaGroup("GEMINI MODELS", ["Gemini Flash"], window, window)
    cached = agy_quota_probe.AgyQuotaResult([group], NOW.isoformat())
    monkeypatch.setattr(agy_quota_probe, "_read_cache", lambda: cached)
    result = ledger.load_windows()
    assert result["antigravity:GEMINI MODELS"].used_pct == 60
    assert result["antigravity:GEMINI MODELS"].resets_at == NOW + timedelta(hours=2)


def test_agy_quota_skips_group_without_reported_weekly(
    paths: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rate_limits, "load_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "load_rate_limits", lambda: None)
    five_hour = agy_quota_probe.AgyQuotaWindow(99.5, None, 100)
    group = agy_quota_probe.AgyQuotaGroup("GEMINI MODELS", ["Gemini Flash"], None, five_hour)
    cached = agy_quota_probe.AgyQuotaResult([group], NOW.isoformat())
    monkeypatch.setattr(agy_quota_probe, "_read_cache", lambda: cached)
    assert "antigravity:GEMINI MODELS" not in ledger.load_windows()


@pytest.mark.parametrize(
    ("session", "total", "used", "reset_delta", "expected"),
    [
        (10, 0, 50, 1, None),
        (10, 100, 0, 1, 0),
        (10, 100, 100, 1, 10),
        (0, 100, 50, 1, 0),
        (10, 100, 50, -1, None),
    ],
)
def test_estimate_boundary_values(
    session: int, total: int, used: float, reset_delta: int, expected: float | None
) -> None:
    window = ledger.QuotaWindow(used, NOW + timedelta(days=reset_delta), timedelta(days=7))
    assert ledger.estimate_pct(session, total, window, NOW) == expected


def test_session_title_falls_back_to_first_user_text(tmp_path: Path) -> None:
    path = tmp_path / "session.jsonl"
    path.write_text(
        json.dumps({"type": "user", "message": {"content": "  幫我整理派工帳本  "}}) + "\n"
    )
    assert session_titles.session_title(path) == "幫我整理派工帳本"
    assert session_titles.session_title(tmp_path / "missing.jsonl") == ""


def test_session_title_skips_command_wrappers(tmp_path: Path) -> None:
    path = tmp_path / "session.jsonl"
    caveat = (
        "<local-command-caveat>Caveat: The messages below were generated</local-command-caveat>"
    )
    lines = [
        {"type": "user", "isMeta": True, "message": {"content": caveat}},
        {"type": "user", "message": {"content": "<command-name>/clear</command-name>"}},
        {"type": "user", "message": {"content": "<local-command-stdout></local-command-stdout>"}},
        {"type": "user", "message": {"content": [{"type": "text", "text": "<Task> 修報表"}]}},
    ]
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert session_titles.session_title(path) == "<Task> 修報表"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines[:3]))
    assert session_titles.session_title(path) == ""


def test_muse_weekly_session_estimate_reads_only_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    from loaders import muse_quota_probe

    monkeypatch.setattr(rate_limits, "load_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "load_rate_limits", lambda: None)
    monkeypatch.setattr(agy_quota_probe, "_read_cache", lambda: None)
    reset = (NOW + timedelta(days=1)).timestamp()
    muse_quota_probe.CACHE_PATH.write_text(
        json.dumps(
            {
                "checked_at": NOW.timestamp(),
                "window": {"used_percent": 80, "resets_at": NOW.timestamp() + 3600},
                "weekly": {"used_percent": 60, "resets_at": reset},
            }
        )
    )
    monkeypatch.setattr(
        muse_quota_probe, "load_quota_snapshot", lambda: pytest.fail("report must not probe Muse")
    )
    windows = ledger.load_windows()
    assert windows["muse"].used_pct == 60
    entries = [
        replace(_entry(NOW, "one", 10), agent_id="muse"),
        replace(_entry(NOW, "two", 20), agent_id="muse"),
    ]
    estimates, resets = ledger.estimate_sessions(entries, windows, NOW)
    assert estimates[("muse", "one", "muse")] == 20
    assert estimates[("muse", "two", "muse")] == 40
    assert ledger.estimate_sessions(entries, windows, NOW + timedelta(days=2)) == ({}, set())


def test_agy_groups_remain_separate_across_children(paths: tuple[Path, Path, Path]) -> None:
    claude, _, agy = paths
    _claude(claude, A, "agy -p one & agy -p two")
    for child in ("one", "two"):
        _agy(agy, child)
    gemini = ledger.QuotaWindow(60, NOW + timedelta(days=1), timedelta(days=7))
    other = ledger.QuotaWindow(40, NOW + timedelta(days=2), timedelta(days=7))
    windows = {
        "antigravity:GEMINI MODELS": gemini,
        "antigravity-model:gemini": gemini,
        "antigravity:CLAUDE AND GPT MODELS": other,
        "antigravity-model:claude": other,
    }
    entries = [
        replace(_entry(NOW, child, tokens), agent_id="antigravity", model=model)
        for child, model, tokens in (
            ("one", "gemini", 10),
            ("one", "claude", 10),
            ("two", "gemini", 20),
        )
    ]
    estimates, resets = ledger.estimate_sessions(entries, windows, NOW)
    assert estimates[("antigravity", "one", "antigravity:GEMINI MODELS")] == 20
    assert estimates[("antigravity", "one", "antigravity:CLAUDE AND GPT MODELS")] == 40
    data = ledger.build_ledger(estimates, NOW, resets)
    assert data["rows"][0]["agy_groups"] == {"GEMINI MODELS": 60, "CLAUDE AND GPT MODELS": 40}
    assert data["rows"][0]["total_pct"] == 100


@pytest.mark.parametrize("agent", ["codex", "claude-code", "antigravity"])
def test_pre_window_usage_is_marked_reset(paths: tuple[Path, Path, Path], agent: str) -> None:
    claude, codex, agy = paths
    is_agy = agent == "antigravity"
    _claude(claude, A, "agy -p task" if is_agy else "codex exec task")
    if is_agy:
        _agy(agy, "child")
    else:
        _codex(codex, "child")
    window = ledger.QuotaWindow(10, NOW + timedelta(days=6), timedelta(days=7))
    group = "antigravity:GEMINI MODELS" if is_agy else agent
    windows = {group: window}
    if is_agy:
        windows["antigravity-model:gemini"] = window
    session = A if agent == "claude-code" else "child"
    entry = replace(_entry(NOW - timedelta(days=2), session, 10), agent_id=agent, model="gemini")
    estimates, resets = ledger.estimate_sessions([entry], windows, NOW)
    assert not estimates
    assert resets == {(agent, session, group)}
    data = ledger.build_ledger(estimates, NOW, resets)
    row = data["rows"][0]
    tool = {"claude-code": "claude", "codex": "codex", "antigravity": "agy"}[agent]
    assert row.get(f"{tool}_reset") is True


def test_child_without_usage_or_window_stays_dash(paths: tuple[Path, Path, Path]) -> None:
    claude, codex, _ = paths
    _claude(claude, A, "codex exec task")
    _codex(codex, "child")
    estimates, resets = ledger.estimate_sessions([], {}, NOW)
    data = ledger.build_ledger(estimates, NOW, resets)
    assert data["rows"][0]["codex_pct"] is None
    assert data["rows"][0]["codex_reset"] is False


def test_project_uses_resolver(
    paths: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    claude, codex, _ = paths
    cwd = "/work/election-desk/戰情室"
    _claude(claude, A, "codex exec task", cwd=cwd)
    _codex(codex, "child", cwd=cwd)
    seen: list[tuple[str | Path, Path, Path | None]] = []

    def resolve(value: str | Path, jsonl_path: Path, projects_dir: Path | None) -> str:
        seen.append((value, jsonl_path, projects_dir))
        return "election-desk"

    monkeypatch.setattr(ledger, "resolve_conversation_project", resolve)
    data = ledger.build_ledger({}, NOW)
    assert seen == [(cwd, claude / "projects" / "project" / f"{A}.jsonl", claude / "projects")]
    assert data["rows"][0]["project"] == "election-desk"


def _row(index: int, codex: float | None = None, **groups: float) -> ledger.LedgerRow:
    return {
        "date": "2026-10-23",
        "project": "client<portal>",
        "title": f"<task {index}>",
        "dispatch_count": index,
        "claude_pct": 90,
        "codex_pct": codex,
        "agy_groups": groups,
        "claude_reset": False,
        "codex_reset": False,
        "agy_reset": False,
        "total_pct": 90 + (codex or 0) + sum(groups.values()),
    }


def test_titles_are_read_only_for_the_largest_conversations(
    paths: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    claude, codex, agy = paths
    estimates: dict[ledger.SessionGroup, float] = {}
    for i in range(20):
        owner = f"owner-{i}"
        when = NOW - timedelta(minutes=i * 3)
        _claude(claude, owner, "codex exec task & agy -p task", when=when)
        _codex(codex, f"child-{i}", when=when)
        estimates[("codex", f"child-{i}", "codex")] = float(20 - i)
        estimates[("claude-code", owner, "claude-code")] = float(100 - i)
    # The oldest owner comes first once its Antigravity work is counted.
    _agy(agy, "agy-child")
    monkeypatch.setattr(
        ledger,
        "_agy_candidates",
        lambda *_: [
            ledger.Candidate("antigravity", "agy-child", NOW - timedelta(minutes=57), "/work/a")
        ],
    )
    estimates[("claude-code", "owner-19", "claude-code")] = 0
    estimates[("antigravity", "agy-child", "antigravity:GEMINI MODELS")] = 500
    calls: list[str] = []

    def title(path: Path) -> str:
        calls.append(path.stem)
        return path.stem

    monkeypatch.setattr(session_titles, "session_title", title)
    data = ledger.build_ledger(estimates, NOW)
    assert len(data["rows"]) == 20
    assert calls == ["owner-19", *(f"owner-{i}" for i in range(14))]
    assert data["rows"][0]["title"] == "owner-19"


def test_build_ledger_attributes_subfolder_dispatch_to_conversation_start_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from usage_common import project_resolver

    claude = tmp_path / ".claude"
    codex = tmp_path / ".codex" / "sessions"
    agy = tmp_path / ".gemini" / "conversations"
    monkeypatch.setattr(ledger, "claude_config_dirs", lambda: [claude])
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", codex)
    monkeypatch.setattr(agy_loader, "AGY_SESSIONS_DIR", agy)
    ledger._file_cache.clear()
    ledger._codex_cache.clear()

    start_dir = tmp_path / "Developer" / "LINE"
    sub_dir = start_dir / "v16"
    sub_dir.mkdir(parents=True)
    encoded = project_resolver._encode(str(start_dir))
    log_path = claude / "projects" / encoded / f"{A}.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    block = {"type": "tool_use", "name": "Bash", "input": {"command": "codex exec work"}}
    log_path.write_text(
        json.dumps(
            {
                "type": "assistant",
                "timestamp": NOW.isoformat(),
                "cwd": str(sub_dir),
                "message": {"content": [block]},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    os.utime(log_path, (NOW.timestamp(), NOW.timestamp()))
    _codex(codex, "child", cwd=str(sub_dir))

    data = ledger.build_ledger({("codex", "child", "codex"): 1}, NOW)

    assert data["rows"][0]["project"] == "LINE"
