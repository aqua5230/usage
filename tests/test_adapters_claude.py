# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from adapters import claude
from loaders import jsonl_utils
from usage_common import pricing


@pytest.fixture(autouse=True)
def _clear_file_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    claude._file_cache.clear()
    monkeypatch.setattr(claude, "_file_cache_maxsize", 0)


def _write_assistant_log(
    path: Path,
    *,
    timestamp: str,
    usage: dict[str, Any],
    cost_usd: Any = None,
    cwd: str = "/tmp/demo",
) -> None:
    line = {
        "type": "assistant",
        "timestamp": timestamp,
        "sessionId": "session-1",
        "requestId": "request-1",
        "cwd": cwd,
        "costUSD": cost_usd,
        "message": {
            "id": "message-1",
            "model": "claude-3-5-sonnet-20241022",
            "usage": usage,
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(line), encoding="utf-8")


def test_load_entries_skips_bad_utf8_jsonl_without_crashing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    bad_path = projects_dir / "demo" / "bad.jsonl"
    bad_path.parent.mkdir(parents=True, exist_ok=True)
    bad_path.write_bytes(b"\xff\xfe not utf-8\n")
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    assert claude.load_entries() == []


def test_load_entries_converts_numeric_string_tokens_for_pricing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    _write_assistant_log(
        projects_dir / "demo" / "entry.jsonl",
        timestamp=datetime.now(UTC).isoformat(),
        usage={
            "input_tokens": "10",
            "output_tokens": "3",
            "cache_creation_input_tokens": "2",
            "cache_read_input_tokens": "1",
        },
    )
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])
    monkeypatch.setattr(
        pricing,
        "get_pricing",
        lambda: {
            "claude-3-5-sonnet-20241022": {
                "input_cost_per_token": 1.0,
                "output_cost_per_token": 2.0,
                "cache_creation_input_token_cost": 3.0,
                "cache_read_input_token_cost": 4.0,
            }
        },
    )

    entries = claude.load_entries()

    assert len(entries) == 1
    entry = entries[0]
    assert isinstance(entry.input_tokens, int)
    assert isinstance(entry.output_tokens, int)
    assert isinstance(entry.cache_creation_tokens, int)
    assert isinstance(entry.cache_read_tokens, int)
    assert entry.input_tokens == 10
    assert entry.output_tokens == 3
    assert entry.cache_creation_tokens == 2
    assert entry.cache_read_tokens == 1
    assert pricing.calculate_cost(entry) == 26.0


def test_load_entries_converts_numeric_string_cost_usd_to_float(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    _write_assistant_log(
        projects_dir / "demo" / "entry.jsonl",
        timestamp=datetime.now(UTC).isoformat(),
        usage={"input_tokens": 1},
        cost_usd="0.05",
    )
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    entries = claude.load_entries()

    assert len(entries) == 1
    assert entries[0].cost_usd == 0.05
    assert isinstance(entries[0].cost_usd, float)


def test_load_entries_tracks_1h_cache_and_only_bills_advisor_iterations(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    _write_assistant_log(
        projects_dir / "demo" / "entry.jsonl",
        timestamp=datetime.now(UTC).isoformat(),
        usage={
            "input_tokens": 4,
            "output_tokens": 625,
            "cache_creation_input_tokens": 3_526,
            "cache_read_input_tokens": 205_601,
            "cache_creation": {"ephemeral_1h_input_tokens": 3_526},
            "iterations": [
                {"type": "message", "input_tokens": 2, "output_tokens": 157},
                {
                    "type": "advisor_message",
                    "model": "claude-opus-5",
                    "input_tokens": 104_982,
                    "output_tokens": 7_883,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
                {"type": "message", "input_tokens": 2, "output_tokens": 468},
            ],
        },
        cost_usd=0.01,
    )
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    entries = claude.load_entries()

    assert [(entry.request_id, entry.input_tokens, entry.output_tokens) for entry in entries] == [
        ("request-1", 4, 625),
        ("request-1#advisor1", 104_982, 7_883),
    ]
    assert entries[0].cache_creation_1h_tokens == 3_526
    assert entries[1].model == "claude-opus-5"
    assert entries[1].cost_usd is None


def test_load_entries_without_iterations_keeps_single_entry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    _write_assistant_log(
        projects_dir / "demo" / "entry.jsonl",
        timestamp=datetime.now(UTC).isoformat(),
        usage={"input_tokens": 1},
    )
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    assert len(claude.load_entries()) == 1


def test_project_from_cwd_groups_repo_subfolders_under_repo_name(tmp_path: Path) -> None:
    import shutil
    import subprocess

    from usage_common import project_resolver

    if shutil.which("git") is None:
        pytest.skip("git not installed")
    project_resolver.resolve_project_name.cache_clear()
    project_resolver._resolve_project_name.cache_clear()
    repo = tmp_path / "my-repo"
    (repo / "tests" / "fixtures").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    plain = tmp_path / "notes"
    plain.mkdir()

    assert claude.project_from_cwd(str(repo / "tests" / "fixtures")) == "my-repo"
    assert claude.project_from_cwd(str(repo)) == "my-repo"
    assert claude.project_from_cwd(str(plain)) == "notes"


def test_parse_jsonl_keeps_largest_output_of_streamed_duplicate(tmp_path: Path) -> None:
    # Subagent transcripts repeat one request while it streams; the last line is final.
    path = tmp_path / "agent-1.jsonl"
    lines = []
    for output_tokens in (6, 118, 40):
        lines.append(
            json.dumps(
                {
                    "type": "assistant",
                    "timestamp": "2026-01-01T00:00:00Z",
                    "sessionId": "session-1",
                    "requestId": "request-1",
                    "message": {
                        "id": "message-1",
                        "model": "claude-sonnet",
                        "usage": {"input_tokens": 1, "output_tokens": output_tokens},
                    },
                }
            )
        )
    path.write_text("\n".join(lines), encoding="utf-8")
    entries: list[Any] = []

    claude.parse_jsonl(path, "demo", entries, set(), None)

    assert [entry.output_tokens for entry in entries] == [118]


def test_parse_jsonl_never_merges_output_across_entries_without_ids(tmp_path: Path) -> None:
    path = tmp_path / "anon.jsonl"
    lines = [
        json.dumps(
            {
                "type": "assistant",
                "timestamp": "2026-01-01T00:00:00Z",
                "sessionId": session_id,
                "message": {
                    "model": "claude-sonnet",
                    "usage": {"input_tokens": 1, "output_tokens": output_tokens},
                },
            }
        )
        for session_id, output_tokens in (("s1", 6), ("s2", 118))
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    entries: list[Any] = []

    claude.parse_jsonl(path, "demo", entries, set(), None)

    assert [(entry.session_id, entry.output_tokens) for entry in entries] == [("s1", 6)]


def test_load_entries_normalizes_naive_timestamps(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    paths = [tmp_path / "naive.jsonl", tmp_path / "utc.jsonl"]
    for index, (path, timestamp) in enumerate(
        zip(paths, ["2026-11-04T00:01:00", "2026-11-04T00:00:00Z"], strict=True)
    ):
        _write_assistant_log(path, timestamp=timestamp, usage={"input_tokens": 10})
        data = json.loads(path.read_text())
        data["message"]["id"] = f"message-{index}"
        path.write_text(json.dumps(data))
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(tmp_path)])

    entries = claude.load_entries()

    assert len(entries) == 2
    assert [entry.timestamp for entry in entries] == [
        datetime(2026, 11, 4, 0, 0, tzinfo=UTC),
        datetime(2026, 11, 4, 0, 1, tzinfo=UTC),
    ]


def test_load_entries_does_not_thrash_when_file_count_exceeds_floor(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    now = datetime.now(UTC).isoformat()
    for index in range(120):
        path = projects_dir / "demo" / f"session-{index:03d}.jsonl"
        _write_assistant_log(path, timestamp=now, usage={"input_tokens": 10})
        data = json.loads(path.read_text(encoding="utf-8"))
        data["requestId"] = f"request-{index}"
        data["message"]["id"] = f"message-{index}"
        path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(claude, "_FILE_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])
    iter_dicts = Mock(wraps=jsonl_utils.iter_jsonl_dicts)
    monkeypatch.setattr(claude, "iter_jsonl_dicts", iter_dicts)

    first = claude.load_entries()
    assert len(first) == 120
    assert iter_dicts.call_count == 120
    assert len(claude._file_cache) == 120

    iter_dicts.reset_mock()
    second = claude.load_entries()
    assert len(second) == 120
    assert iter_dicts.call_count == 0


def test_load_entries_drops_deleted_files_but_keeps_cutoff_filtered_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"
    now = datetime.now(UTC)
    recent_path = projects_dir / "demo" / "recent.jsonl"
    old_path = projects_dir / "demo" / "old.jsonl"
    deleted_path = projects_dir / "demo" / "deleted.jsonl"
    for key, path, ts in (
        ("recent", recent_path, now),
        ("old", old_path, now - timedelta(days=3)),
        ("deleted", deleted_path, now),
    ):
        _write_assistant_log(path, timestamp=ts.isoformat(), usage={"input_tokens": 10})
        data = json.loads(path.read_text(encoding="utf-8"))
        data["requestId"] = f"req-{key}"
        data["message"]["id"] = f"msg-{key}"
        path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(claude, "_FILE_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    assert len(claude.load_entries()) == 3
    assert set(claude._file_cache) == {recent_path, old_path, deleted_path}

    deleted_path.unlink()
    filtered = claude.load_entries(hours_back=24)

    assert [entry.message_id for entry in filtered] == ["msg-recent"]
    assert deleted_path not in claude._file_cache
    assert old_path in claude._file_cache
    assert recent_path in claude._file_cache


def test_load_entries_keeps_starting_project_across_subfolders_and_subagents(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from usage_common import project_resolver

    projects_dir = tmp_path / "projects"
    start_dir = tmp_path / "Developer" / "LINE"
    sub_dir = start_dir / "v16"
    sub_dir.mkdir(parents=True)
    encoded = project_resolver._encode(str(start_dir))
    now = datetime.now(UTC).isoformat()
    main_log = projects_dir / encoded / "sess-1.jsonl"
    sub_log = projects_dir / encoded / "sess-1" / "subagents" / "agent-1.jsonl"
    _write_assistant_log(main_log, timestamp=now, usage={"input_tokens": 5}, cwd=str(sub_dir))
    _write_assistant_log(sub_log, timestamp=now, usage={"input_tokens": 7}, cwd=str(sub_dir))
    sub_data = json.loads(sub_log.read_text(encoding="utf-8"))
    sub_data["requestId"] = "request-2"
    sub_data["message"]["id"] = "message-2"
    sub_log.write_text(json.dumps(sub_data), encoding="utf-8")
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [str(projects_dir)])

    entries = claude.load_entries()

    assert {entry.message_id: entry.project for entry in entries} == {
        "message-1": "LINE",
        "message-2": "LINE",
    }
