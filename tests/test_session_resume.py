# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from usage_hooks import usage_session_resume as mod


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("jargon", "en"),
        ("koala", "en"),
        ("zh_TW@variant", "zh-TW"),
        ("zh-HK-x-private", "zh-TW"),
        ("zh-Hantasy", "en"),
        ("zh-Hansard", "en"),
        ("zh-SG-x-private", "zh-CN"),
        ("ja", "ja"),
        ("ja_JP", "ja"),
        ("ko", "ko"),
        ("ko_KR", "ko"),
    ],
)
def test_normalize_lang_handles_boundaries_and_posix_modifiers(code: str, expected: str) -> None:
    assert mod._normalize_lang(code) == expected


def test_detect_lang_uses_windows_system_lang_when_env_is_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key in ("USAGE_LANG", "TT_LANG", "LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")

    assert mod._detect_lang() == "zh-TW"


def test_detect_lang_prefers_usage_lang_over_windows_system_lang(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "ja")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")

    assert mod._detect_lang() == "ja"


def test_detect_lang_ignores_lang_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("USAGE_LANG", "TT_LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")
    monkeypatch.setenv("LANG", "en_US.UTF-8")

    assert mod._detect_lang() == "zh-TW"
    monkeypatch.setenv("USAGE_LANG", "ja")
    assert mod._detect_lang() == "ja"


def test_windows_system_lang_is_empty_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "os", SimpleNamespace(name="posix"))

    assert mod._windows_system_lang() == ""


def test_windows_output_reconfigures_both_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stream:
        def __init__(self) -> None:
            self.encodings: list[str] = []

        def reconfigure(self, *, encoding: str) -> None:
            self.encodings.append(encoding)

    stdout = Stream()
    stderr = Stream()
    monkeypatch.setattr(mod, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)

    mod._configure_windows_utf8_output()

    assert stdout.encodings == ["utf-8"]
    assert stderr.encodings == ["utf-8"]


def _write_session(
    path: Path,
    *,
    when: datetime,
    request: str = "",
    commits: list[str] | None = None,
    todos: list[str] | None = None,
    edited_files: list[str] | None = None,
) -> None:
    lines: list[dict[str, object]] = []
    if request:
        lines.append(
            {"type": "user", "timestamp": when.isoformat(), "message": {"content": request}}
        )
    content: list[dict[str, object]] = []
    for title in commits or []:
        command = f'git commit -m "{title}"'
        content.append({"type": "tool_use", "name": "Bash", "input": {"command": command}})
    if todos:
        content.append(
            {
                "type": "tool_use",
                "name": "TodoWrite",
                "input": {"todos": [{"content": t, "status": "pending"} for t in todos]},
            }
        )
    for fp in edited_files or []:
        content.append({"type": "tool_use", "name": "Edit", "input": {"file_path": fp}})
    lines.append(
        {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": content}}
    )
    results = []
    for index, part in enumerate(content):
        part["id"] = f"toolu_{index}"
        results.append({"type": "tool_result", "tool_use_id": part["id"], "content": "Success"})
    lines.append({"type": "user", "timestamp": when.isoformat(), "message": {"content": results}})
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")


@pytest.mark.parametrize("name", ["Bash", "Edit", "Write", "NotebookEdit"])
@pytest.mark.parametrize(
    "outcome", ["failed", "success", "implicit_success", "missing", "unmatched", "early"]
)
def test_parse_session_counts_only_successful_tools(
    tmp_path: Path, name: str, outcome: str
) -> None:
    when = datetime.now().astimezone().isoformat()
    tool_input = (
        {"command": 'git commit -m "fix: parser"'}
        if name == "Bash"
        else {"file_path": "/project/parser.py"}
    )
    lines = [
        {"type": "user", "timestamp": when, "message": {"content": "fix the parser"}},
        {
            "type": "assistant",
            "timestamp": when,
            "message": {
                "content": [
                    {"type": "tool_use", "id": "toolu_1", "name": name, "input": tool_input}
                ]
            },
        },
    ]
    if outcome != "missing":
        result: dict[str, object] = {
            "type": "tool_result",
            "tool_use_id": "toolu_other" if outcome == "unmatched" else "toolu_1",
            "content": "pre-commit hook rejected the commit" if outcome == "failed" else "Success",
        }
        if outcome != "implicit_success":
            result["is_error"] = outcome == "failed"
        lines.append({"type": "user", "timestamp": when, "message": {"content": [result]}})
        if outcome == "early":
            lines.insert(1, lines.pop())
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")

    parsed = mod._parse_session(path)

    assert parsed is not None
    assert parsed[1] == "fix the parser"
    successful = outcome in {"success", "implicit_success"}
    assert parsed[2] == (["fix: parser"] if successful and name == "Bash" else [])
    assert parsed[4] == (["parser.py"] if successful and name != "Bash" else [])


def test_parse_session_keeps_tool_order_and_deduplication(tmp_path: Path) -> None:
    when = datetime.now().astimezone().isoformat()
    tools = []
    for name in ("Bash", "Edit"):
        for index, label in enumerate(("first", "second", "first")):
            tools.append(
                {
                    "type": "tool_use",
                    "id": f"toolu_{name}_{index}",
                    "name": name,
                    "input": (
                        {"command": f'git commit -m "fix: {label}"'}
                        if name == "Bash"
                        else {"file_path": f"/project/{label}.py"}
                    ),
                }
            )
    lines = [
        {"type": "assistant", "timestamp": when, "message": {"content": tools}},
        {
            "type": "user",
            "timestamp": when,
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": tool["id"], "content": "Success"}
                    for tool in reversed(tools)
                ]
            },
        },
    ]
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")

    parsed = mod._parse_session(path)

    assert parsed is not None
    assert parsed[1] == ""
    assert parsed.commits == ["fix: second", "fix: first"]
    assert parsed[4] == ["first.py", "second.py"]


def _project_dir(tmp_path: Path) -> Path:
    project = tmp_path / "projects" / "-Users-me-Developer-myproj"
    project.mkdir(parents=True)
    return project


def _sidecar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sidecar = tmp_path / "usage-resume-prompt.json"
    sidecar.write_text(
        json.dumps(
            {
                "en": {
                    "prompt": "proj={project} when={when} req={last_request} "
                    "commits={commits} todos={todos}",
                    "none": "(none)",
                    "lead": "LEAD:: ",
                    "empty": "GREETING::",
                    "uncommitted": "dirty branch={branch} count={count} files={files}",
                    "diagnosis_reminder": (
                        "Health check: about {waste_pct}% waste came from {cause}. "
                        'If you say "修", the full diagnosis is at {path}.'
                    ),
                    "diagnosis_reminder_explain": (
                        "Health check: about {waste_pct}% waste came from {cause}. "
                        'If you say "看", I will walk you through {path}.'
                    ),
                    "diagnosis_default_cause": "avoidable context waste",
                    "diagnosis_causes": {
                        "repeated_reads": "re-reading the same files",
                        "polluter_dirs": "scanning generated folders",
                        "noisy_bash": "oversized Bash output",
                        "repeated_bash": "re-running the same Bash command",
                    },
                },
                "zh-TW": {
                    "prompt": "專案={project} 請求={last_request}",
                    "none": "（無）",
                    "lead": "前情:: ",
                    "empty": "管家報到::",
                    "uncommitted": "未提交 branch={branch} count={count} files={files}",
                    "diagnosis_reminder": (
                        "健檢提醒：最近約 {waste_pct}% 浪費在{cause}。跟我說「修」，"
                        "完整診斷在 {path}。"
                    ),
                    "diagnosis_default_cause": "可避免的上下文浪費",
                    "diagnosis_causes": {
                        "repeated_reads": "重複讀同一批檔案",
                        "polluter_dirs": "掃進了產物/依賴資料夾",
                        "noisy_bash": "Bash 輸出過大",
                        "repeated_bash": "重複跑同一個 Bash 指令",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)


def _diagnosis_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    snapshot = tmp_path / "usage-diagnosis.json"
    state = tmp_path / "usage-diagnosis-state.json"
    monkeypatch.setattr(mod, "DIAGNOSIS_SNAPSHOT", snapshot)
    monkeypatch.setattr(mod, "DIAGNOSIS_STATE", state)
    return snapshot, state


def _write_diagnosis_snapshot(
    path: Path,
    *,
    generated_at: datetime,
    has_data: bool = True,
    waste_pct: float = 12.5,
    severity: str = "info",
    kind: str = "polluter_dirs",
    estimated_waste_tokens: int = 100,
    fixable_waste_tokens: int = 100,
) -> None:
    path.write_text(
        json.dumps(
            {
                "generated_at": generated_at.astimezone().isoformat().replace("+00:00", "Z"),
                "has_data": has_data,
                "waste_pct": waste_pct,
                "fixable_waste_tokens": fixable_waste_tokens,
                "findings": [
                    {
                        "severity": severity,
                        "kind": kind,
                        "estimated_waste_tokens": estimated_waste_tokens,
                        "items": [{"label": "node_modules"}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def _write_diagnosis_state(path: Path, **reminded_at: datetime) -> None:
    path.write_text(
        json.dumps({"reminded_at": {kind: when.isoformat() for kind, when in reminded_at.items()}}),
        encoding="utf-8",
    )


@pytest.mark.parametrize("value", [".", "..."])
def test_clean_request_rejects_punctuation_only(value: str) -> None:
    assert mod._clean_request(value) == ""


@pytest.mark.parametrize("value", ["ok.", "/clear"])
def test_clean_request_rejects_short_punctuation_noise(value: str) -> None:
    assert mod._clean_request(value) == ""


def test_clean_request_keeps_structured_text() -> None:
    assert mod._clean_request("fix menubar.py") == "fix menubar.py"


def test_has_structural_signal_requires_alphanumeric_neighbors() -> None:
    assert mod._has_structural_signal("menubar.py") is True
    assert mod._has_structural_signal("ok.") is False
    assert mod._has_structural_signal("/clear") is False


def test_git_dirty_includes_untracked_directory_and_keeps_other_paths(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    for command in (
        ["git", "init"],
        ["git", "config", "user.email", "test@example.com"],
        ["git", "config", "user.name", "Test User"],
    ):
        subprocess.run(command, cwd=repo, check=True)
    (repo / "tracked.py").write_text("before\n", encoding="utf-8")
    (repo / "old-name.py").write_text("old\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=repo, check=True)

    (repo / "tracked.py").write_text("after\n", encoding="utf-8")
    subprocess.run(["git", "mv", "old-name.py", "new-name.py"], cwd=repo, check=True)
    untracked_dir = repo / "new-feature"
    untracked_dir.mkdir()
    (untracked_dir / "work.py").write_text("new\n", encoding="utf-8")

    dirty = mod._git_dirty(str(repo))

    assert dirty is not None
    _branch, count, files = dirty
    assert count == 3
    assert "tracked.py" in files
    assert "new-name.py" in files
    assert "new-feature" in files


def test_git_dirty_disables_repository_fsmonitor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    (repo / "tracked.py").write_text("before\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=Test User",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-m",
            "initial",
        ],
        check=True,
        capture_output=True,
    )
    monitor = tmp_path / "fsmonitor"
    marker = tmp_path / "fsmonitor.marker"
    monitor.write_text('#!/bin/sh\n: > "$0.marker"\n', encoding="utf-8")
    monitor.chmod(0o700)
    subprocess.run(["git", "-C", str(repo), "config", "core.fsmonitor", str(monitor)], check=True)
    (repo / "tracked.py").write_text("after\n", encoding="utf-8")

    dirty = mod._git_dirty(str(repo))

    assert not marker.exists()
    assert dirty is not None
    assert dirty[1:] == (1, ["tracked.py"])


def test_build_prompt_reads_previous_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.delenv("TT_LANG", raising=False)
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    now = datetime.now().astimezone()
    _write_session(
        project / "prev.jsonl",
        when=now - timedelta(hours=2),
        request="add a dark mode toggle to the settings panel",
        commits=["fix: the thing"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt.startswith("LEAD:: ")  # injected lead so Claude visibly acknowledges
    assert "proj=myproj" in prompt
    assert "add a dark mode toggle to the settings panel" in prompt  # the last request
    assert "fix: the thing" in prompt


def test_build_prompt_includes_uncommitted_git_changes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr(
        mod,
        "_git_dirty",
        lambda cwd: ("feature/resume", 2, ["usage_session_resume.py", "i18n.json"]),
    )
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=2)
    _write_session(
        project / "prev.jsonl",
        when=when,
        request="improve the resume handoff",
        commits=["feat: resume handoff"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "dirty branch=feature/resume" in prompt
    assert "count=2" in prompt
    assert "usage_session_resume.py, i18n.json" in prompt


def test_build_prompt_omits_uncommitted_line_when_git_dirty_returns_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr(mod, "_git_dirty", lambda cwd: None)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=2)
    _write_session(
        project / "prev.jsonl",
        when=when,
        request="improve the resume handoff",
        commits=["feat: resume handoff"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt == (
        f"LEAD:: proj=myproj when={mod._format_time(when)} "
        "req=improve the resume handoff commits=feat: resume handoff todos=(none)"
    )
    assert "dirty branch=" not in prompt


def test_build_prompt_includes_pending_todos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="ship the release",
        todos=["write changelog", "tag the version"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "write changelog" in prompt and "tag the version" in prompt


@pytest.mark.parametrize("todos", [None, ["write changelog"]])
def test_build_prompt_default_template_shows_todo_line_only_when_recorded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, todos: list[str] | None
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "does-not-exist.json")
    monkeypatch.setattr(mod, "_git_dirty", lambda cwd: None)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="ship the release",
        commits=["feat: release"],
        todos=todos,
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Progress made: feat: release" in prompt
    if todos:
        assert "Open to-dos: write changelog" in prompt
    else:
        assert "Open to-dos" not in prompt


def test_build_prompt_todo_write_all_done_clears_stale_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    # First TodoWrite leaves two items pending; a later TodoWrite in the same
    # session marks both done. The done state must win, not the stale pending one.
    (project / "prev.jsonl").write_text(
        "\n".join(
            json.dumps(line)
            for line in [
                {
                    "type": "user",
                    "timestamp": when.isoformat(),
                    "message": {"content": "ship the release"},
                },
                {
                    "type": "assistant",
                    "timestamp": when.isoformat(),
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "name": "TodoWrite",
                                "input": {
                                    "todos": [
                                        {"content": "write changelog", "status": "pending"},
                                        {"content": "tag the version", "status": "pending"},
                                    ]
                                },
                            }
                        ]
                    },
                },
                {
                    "type": "assistant",
                    "timestamp": when.isoformat(),
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "name": "TodoWrite",
                                "input": {
                                    "todos": [
                                        {"content": "write changelog", "status": "completed"},
                                        {"content": "tag the version", "status": "completed"},
                                    ]
                                },
                            }
                        ]
                    },
                },
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "write changelog" not in prompt
    assert "todos=(none)" in prompt


def test_build_prompt_reads_last_prompt_entry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    # A `last-prompt` entry is the cleanest record of what the user asked.
    (project / "prev.jsonl").write_text(
        "\n".join(
            json.dumps(line)
            for line in [
                {
                    "type": "last-prompt",
                    "timestamp": when.isoformat(),
                    "lastPrompt": "refactor the parser",
                },
                {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": []}},
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "refactor the parser" in prompt


def test_build_prompt_skips_bang_shell_runs_in_last_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    # Claude Code records a `!` run twice: a `<bash-input>` user turn and a
    # `last-prompt` entry that keeps the `!` prefix.
    (project / "prev.jsonl").write_text(
        "\n".join(
            json.dumps(line)
            for line in [
                {
                    "type": "user",
                    "timestamp": when.isoformat(),
                    "message": {"content": "merge both PRs once CI is green"},
                },
                {
                    "type": "user",
                    "timestamp": when.isoformat(),
                    "message": {"content": "<bash-input> gh pr merge 288 --merge</bash-input>"},
                },
                {
                    "type": "last-prompt",
                    "timestamp": when.isoformat(),
                    "lastPrompt": "!  gh pr merge 288 --merge",
                },
                {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": []}},
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "merge both PRs once CI is green" in prompt
    assert "gh pr merge 288" not in prompt


def test_build_prompt_uses_first_substantive_task_not_trailing_reaction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    (project / "prev.jsonl").write_text(
        "\n".join(
            json.dumps(line)
            for line in [
                {
                    "type": "user",
                    "timestamp": when.isoformat(),
                    "message": {"content": "Fix the SessionStart hook reliability regression"},
                },
                {
                    "type": "user",
                    "timestamp": when.isoformat(),
                    "message": {"content": "[Image #2]"},
                },
                {
                    "type": "last-prompt",
                    "timestamp": when.isoformat(),
                    "lastPrompt": "[Image #2] huh",
                },
                {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": []}},
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Fix the SessionStart hook reliability regression" in prompt
    assert "[Image" not in prompt
    assert "huh" not in prompt


def test_build_prompt_greets_when_only_current_transcript(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    current = project / "current.jsonl"
    # Only the current transcript exists → no "previous" session, so the butler just greets.
    _write_session(current, when=datetime.now().astimezone(), request="do a thing")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt == "GREETING::"


def test_build_prompt_greets_when_previous_is_stale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(days=mod._MAX_AGE_DAYS + 1),
        request="something old",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt == "GREETING::"


def test_build_prompt_greets_when_no_signal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    # No user request, no commits, no todos → nothing to report, so the butler just greets.
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt == "GREETING::"


def test_build_prompt_falls_back_to_default_when_sidecar_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "does-not-exist.json")
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="implement feature x",
        commits=["feat: x"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Recently working on" in prompt  # embedded default wording
    assert "implement feature x" in prompt
    assert "myproj" in prompt


def test_build_prompt_falls_back_to_detected_language_when_sidecar_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "zh-TW")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "does-not-exist.json")
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="修好專案管家 SessionStart 缺檔問題",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "🐾 已接回上次進度，繼續吧！" in prompt
    assert "線索顯示還有沒做完的事，就直接給出你判斷最該接著做的下一步" in prompt
    assert "簡短問這次要做什麼，別自己編下一步。" in prompt
    assert "舊對話提過的指令或提議，不代表這次已經獲得同意。" in prompt
    assert "只能根據下面線索講，沒有的別編" in prompt
    assert "修好專案管家 SessionStart 缺檔問題" in prompt


def test_build_prompt_uses_detected_language(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "zh-TW")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="加一個深色模式",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt.startswith("前情:: ")
    assert "專案=myproj" in prompt
    assert "加一個深色模式" in prompt


def test_main_emits_additional_context(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="wire up the new endpoint",
        commits=["fix: y"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    payload = json.dumps({"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"})
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "wire up the new endpoint" in out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("source", ["startup", "clear", None])
def test_main_emits_greeting_when_no_progress(
    source: str | None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    # Brand-new project: only the current transcript, nothing previous to report.
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    payload = json.dumps(
        {"source": source, "transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["additionalContext"] == "GREETING::"


@pytest.mark.parametrize(
    ("lang", "expected"),
    [
        (
            "zh-TW",
            "這個對話放了 3h12m，快取已過期，下一句會重送約 180k token。"
            "想省額度可以先打 /compact 壓縮再聊。",
        ),
        (
            "en",
            "This conversation sat idle for 3h12m and its prompt cache has expired, "
            "so your next message re-sends about 180k tokens. Run /compact first "
            "to use less quota.",
        ),
    ],
)
def test_main_resume_cost_is_user_only(
    lang: str,
    expected: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("USAGE_LANG", lang)
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr(
        sys,
        "stdin",
        _FakeStdin(
            json.dumps(
                {
                    "source": "resume",
                    "transcript_path": "/does/not/exist.jsonl",
                    "cwd": "/does/not/exist",
                    "seconds_since_last_response": 11520,
                    "context_tokens": 180000,
                    "prompt_cache_likely_expired": True,
                }
            )
        ),
    )

    assert mod.main() == 0
    assert json.loads(capsys.readouterr().out) == {"systemMessage": expected}


@pytest.mark.parametrize(
    "changes",
    [
        {"prompt_cache_likely_expired": False},
        {"context_tokens": 20000},
        {"context_tokens": None},
        {"seconds_since_last_response": None},
        {"context_tokens": True},
        {"seconds_since_last_response": True},
        {"seconds_since_last_response": -1},
    ],
)
def test_main_resume_cost_invalid_input_is_silent(
    changes: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _sidecar(tmp_path, monkeypatch)
    payload: dict[str, object] = {
        "source": "resume",
        "seconds_since_last_response": 11520,
        "context_tokens": 180000,
        "prompt_cache_likely_expired": True,
    }
    payload.update(changes)
    monkeypatch.setattr(sys, "stdin", _FakeStdin(json.dumps(payload)))

    assert mod.main() == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "missing", ["prompt_cache_likely_expired", "context_tokens", "seconds_since_last_response"]
)
def test_main_resume_cost_missing_field_is_silent(
    missing: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _sidecar(tmp_path, monkeypatch)
    payload = {
        "source": "resume",
        "prompt_cache_likely_expired": True,
        "context_tokens": 180000,
        "seconds_since_last_response": 11520,
    }
    del payload[missing]
    monkeypatch.setattr(sys, "stdin", _FakeStdin(json.dumps(payload)))

    assert mod.main() == 0
    assert capsys.readouterr().out == ""


def test_main_resume_cost_uses_sidecar_and_float_idle(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    sidecar = tmp_path / "prompt.json"
    sidecar.write_text(json.dumps({"en": {"resume_cost": "idle={idle} tokens={tokens}"}}))
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)
    monkeypatch.setattr(
        sys,
        "stdin",
        _FakeStdin(
            json.dumps(
                {
                    "source": "resume",
                    "seconds_since_last_response": 172800.5,
                    "context_tokens": 1_200_000,
                    "prompt_cache_likely_expired": True,
                }
            )
        ),
    )

    assert mod.main() == 0
    assert json.loads(capsys.readouterr().out) == {"systemMessage": "idle=2d0h tokens=1.2M"}


def test_main_fork_is_silent(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "stdin",
        _FakeStdin(
            json.dumps(
                {
                    "source": "fork",
                    "seconds_since_last_response": 11520,
                    "context_tokens": 180000,
                    "prompt_cache_likely_expired": True,
                }
            )
        ),
    )

    assert mod.main() == 0
    assert capsys.readouterr().out == ""


def test_main_reads_utf8_bytes_when_stdin_uses_cp950(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    payload = json.dumps(
        {"transcript_path": str(current), "cwd": r"C:\\Users\\USER\\Desktop\\GitHub專案\\usage"},
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        sys, "stdin", io.TextIOWrapper(io.BytesIO(payload.encode("utf-8")), encoding="cp950")
    )

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"


def test_main_returns_zero_when_stdout_uses_cp950(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "zh-TW")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        "sys.stdin",
        _FakeStdin(json.dumps({"transcript_path": str(current), "cwd": "/tmp/demo"})),
    )
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="cp950")
    monkeypatch.setattr(sys, "stdout", stdout)

    assert mod.main() == 0
    stdout.flush()
    json.loads(stdout.buffer.getvalue().decode("ascii"))


def test_main_returns_zero_when_stdout_write_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    monkeypatch.setattr(
        "sys.stdin",
        _FakeStdin(json.dumps({"transcript_path": str(current), "cwd": "/tmp/demo"})),
    )
    monkeypatch.setattr(sys, "stdout", _RaisingStdout())

    assert mod.main() == 0


def test_extract_commit_title_handles_heredoc_forms() -> None:
    # `git commit -F - <<'EOF'` has no `cat` prefix — the most common form, previously missed.
    assert (
        mod._extract_commit_title("git commit -F - <<'EOF'\nfeat: add butler\nbody\nEOF")
        == "feat: add butler"
    )
    # `-m "$(cat <<'EOF' ...)"` still works (heredoc body wins over the inline `$(cat` noise).
    assert (
        mod._extract_commit_title("git commit -m \"$(cat <<'EOF'\nfix: a thing\nEOF\n)\"")
        == "fix: a thing"
    )
    # Plain inline `-m` still works.
    assert mod._extract_commit_title('git commit -m "chore: bump version"') == "chore: bump version"
    # Message typed in the editor (no -m, no heredoc) is genuinely unrecoverable from the command.
    assert mod._extract_commit_title("git commit --amend") == ""
    # A python script that merely MENTIONS git commit must not have its own `<<PYEOF`
    # heredoc body (e.g. `import ...`) mistaken for a commit title. Regression guard.
    assert (
        mod._extract_commit_title(
            "python3 <<'PYEOF'\nimport json, tempfile, os\n# exercise git commit parsing\nPYEOF"
        )
        == ""
    )


def test_main_with_empty_stdin_is_silent(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", _FakeStdin(""))
    assert mod.main() == 0
    assert capsys.readouterr().out == ""


def test_main_returns_zero_when_stdin_read_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", _RaisingStdin())
    assert mod.main() == 0


def test_build_prompt_skips_corrupt_latest_and_uses_previous(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The freshest log is empty; the butler must fall back to the older valid session
    # instead of going silent.
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    now = datetime.now().astimezone()
    valid = project / "older_valid.jsonl"
    _write_session(
        valid,
        when=now - timedelta(hours=3),
        request="resume the real task",
        commits=["feat: real work"],
    )
    empty = project / "newer_empty.jsonl"
    empty.write_text("", encoding="utf-8")
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    os.utime(valid, (now.timestamp() - 3600, now.timestamp() - 3600))  # older mtime

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "resume the real task" in prompt
    assert "feat: real work" in prompt


def test_build_prompt_skips_non_utf8_latest_and_uses_previous(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The freshest log has invalid UTF-8 bytes; the butler must fall back to the older
    # valid session instead of letting the decode error go silent.
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    now = datetime.now().astimezone()
    valid = project / "older_valid.jsonl"
    _write_session(
        valid,
        when=now - timedelta(hours=3),
        request="resume the real task",
        commits=["feat: real work"],
    )
    broken = project / "newer_broken.jsonl"
    broken.write_bytes(b'{"type": "user", "message": {"content": "\xff\xfebad"}}\n')
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    os.utime(valid, (now.timestamp() - 3600, now.timestamp() - 3600))  # older mtime

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "resume the real task" in prompt
    assert "feat: real work" in prompt


def test_build_prompt_handles_naive_timestamp(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A transcript whose timestamps carry no UTC offset must not crash the cutoff check.
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    naive = (datetime.now() - timedelta(hours=1)).replace(microsecond=0)
    assert naive.tzinfo is None
    lines = [
        {"type": "user", "timestamp": naive.isoformat(), "message": {"content": "fix the clock"}},
        {"type": "assistant", "timestamp": naive.isoformat(), "message": {"content": []}},
    ]
    prev = project / "prev.jsonl"
    prev.write_text("\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8")
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "fix the clock" in prompt


class _FakeStdin:
    def __init__(self, data: str) -> None:
        self._data = data

    def read(self) -> str:
        return self._data


class _RaisingStdin:
    def read(self) -> str:
        raise OSError("stdin closed")


class _RaisingStdout:
    def write(self, text: str) -> int:
        raise OSError("stdout closed")


def test_done_falls_back_to_edited_files_when_no_commits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When a session has Edit/Write but no git commit, the done field shows basenames."""
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="refactor the parser",
        edited_files=[
            "/Users/me/Developer/myproj/src/parser.py",
            "/Users/me/Developer/myproj/tests/test_parser.py",
            "/Users/me/Developer/myproj/src/parser.py",  # duplicate — should be deduped
        ],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "parser.py" in prompt
    assert "test_parser.py" in prompt
    # basename dedup: "parser.py" should appear only once
    commits_field = prompt.split("commits=")[1].split(" todos=")[0]
    done_items = [s.strip() for s in commits_field.split(" · ")]
    assert done_items.count("parser.py") == 1


def test_done_prefers_commits_over_edited_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When a session has both git commits and Edit/Write, only commits appear in done."""
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="add dark mode",
        commits=["feat: add dark mode toggle"],
        edited_files=["/Users/me/Developer/myproj/src/theme.py"],
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "feat: add dark mode toggle" in prompt
    assert "theme.py" not in prompt


def test_build_prompt_surfaces_recent_requests_newest_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A session that drifts topics: the most recent request leads, the opening one trails."""
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    lines = [
        {
            "type": "user",
            "timestamp": when.isoformat(),
            "message": {"content": "fix the codex parser bug"},
        },
        {
            "type": "user",
            "timestamp": when.isoformat(),
            "message": {"content": "now redesign the project butler handoff"},
        },
        {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": []}},
    ]
    (project / "prev.jsonl").write_text(
        "\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8"
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    # Both surface, but the latest thread leads so Claude resumes where work actually ended.
    assert "now redesign the project butler handoff" in prompt
    assert "fix the codex parser bug" in prompt
    assert prompt.index("redesign the project butler handoff") < prompt.index(
        "fix the codex parser bug"
    )


def test_build_prompt_skips_meta_entries_and_dedupes_non_adjacent_repeats(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """isMeta entries (skill/command expansions) are noise, not requests; repeats separated
    by such noise are still the same request and shouldn't eat a second handoff slot."""
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    project = _project_dir(tmp_path)
    when = datetime.now().astimezone() - timedelta(hours=1)
    lines = [
        {
            "type": "user",
            "timestamp": when.isoformat(),
            "message": {"content": "evaluate repo X"},
        },
        {
            "type": "user",
            "isMeta": True,
            "timestamp": when.isoformat(),
            "message": {"content": "Base directory for this skill: /skills/foo ..."},
        },
        {
            "type": "user",
            "timestamp": when.isoformat(),
            "message": {"content": "evaluate repo X"},
        },
        {"type": "assistant", "timestamp": when.isoformat(), "message": {"content": []}},
    ]
    (project / "prev.jsonl").write_text(
        "\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8"
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Base directory for this skill" not in prompt
    assert prompt.count("evaluate repo X") == 1


def test_build_prompt_skips_diagnosis_reminder_when_waste_below_threshold(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, _state = _diagnosis_paths(tmp_path, monkeypatch)
    _write_diagnosis_snapshot(
        snapshot,
        generated_at=datetime.now().astimezone(),
        waste_pct=4.9,
        severity="info",
    )
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Health check:" not in prompt


def test_build_prompt_skips_diagnosis_reminder_during_cooldown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)
    now = datetime.now().astimezone()
    _write_diagnosis_snapshot(snapshot, generated_at=now)
    _write_diagnosis_state(state, polluter_dirs=now - timedelta(days=6))
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=now - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Health check:" not in prompt


def test_build_prompt_injects_diagnosis_reminder_for_another_kind(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)
    now = datetime.now().astimezone()
    _write_diagnosis_snapshot(
        snapshot,
        generated_at=now,
        waste_pct=2.0,
        severity="critical",
    )
    _write_diagnosis_state(state, noisy_bash=now - timedelta(days=1))
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=now - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Health check: about 2% waste came from scanning generated folders." in prompt
    assert "修" in prompt


def _diagnosis_line(kind: str, snapshot: Path) -> str:
    _write_diagnosis_snapshot(snapshot, generated_at=datetime.now().astimezone(), kind=kind)
    return mod._build_diagnosis_instruction(
        diagnosis_reminder="{cause}",
        diagnosis_reminder_explain="{cause}",
        diagnosis_default_cause="default",
        diagnosis_causes={},
    )


def test_diagnosis_reminds_once_per_kind_within_the_cooldown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)

    assert _diagnosis_line("repeated_reads", snapshot)
    assert _diagnosis_line("noisy_bash", snapshot)
    # Coming back to the first kind must not count as news.
    assert _diagnosis_line("repeated_reads", snapshot) == ""

    now = datetime.now().astimezone()
    _write_diagnosis_state(state, repeated_reads=now - timedelta(days=8), noisy_bash=now)
    assert _diagnosis_line("repeated_reads", snapshot)


@pytest.mark.parametrize(
    "state_text",
    ['{"last_fingerprint": "fp", "last_reminded_at": "2026-12-22T07:05:47Z"}', "[]", "{broken"],
)
def test_diagnosis_reminds_when_the_state_file_is_old_or_broken(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, state_text: str
) -> None:
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)
    state.write_text(state_text, encoding="utf-8")

    assert _diagnosis_line("noisy_bash", snapshot)


def test_diagnosis_ignores_retired_long_session_finding(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)

    assert _diagnosis_line("anomaly_session", snapshot) == ""
    assert not state.exists()


def test_build_prompt_keeps_report_when_diagnosis_state_write_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, _state = _diagnosis_paths(tmp_path, monkeypatch)
    now = datetime.now().astimezone()
    _write_diagnosis_snapshot(
        snapshot,
        generated_at=now,
        waste_pct=2.0,
        severity="critical",
    )

    def fail_write_state(_data: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(mod, "_write_diagnosis_state", fail_write_state)
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=now - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert prompt.startswith("LEAD:: ")
    assert "req=finish the parser cleanup" in prompt
    assert "Health check: about 2% waste came from scanning generated folders." in prompt


def test_build_prompt_uses_explain_reminder_when_nothing_fixable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, state = _diagnosis_paths(tmp_path, monkeypatch)
    now = datetime.now().astimezone()
    _write_diagnosis_snapshot(
        snapshot,
        generated_at=now,
        waste_pct=2.0,
        severity="critical",
        fixable_waste_tokens=0,
    )
    _write_diagnosis_state(state, noisy_bash=now - timedelta(days=1))
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=now - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Health check: about 2% waste came from scanning generated folders." in prompt
    assert "看" in prompt
    assert "修" not in prompt
    # The reminder line is JSON-encoded into the prompt, which escapes the
    # backslashes of a Windows snapshot path.
    assert json.dumps(str(snapshot), ensure_ascii=False)[1:-1] in prompt
    state_data = json.loads(state.read_text(encoding="utf-8"))
    assert set(state_data["reminded_at"]) == {"noisy_bash", "polluter_dirs"}


def test_build_prompt_skips_diagnosis_reminder_when_snapshot_is_stale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    snapshot, _state = _diagnosis_paths(tmp_path, monkeypatch)
    _write_diagnosis_snapshot(
        snapshot,
        generated_at=datetime.now().astimezone() - timedelta(hours=49),
    )
    project = _project_dir(tmp_path)
    _write_session(
        project / "prev.jsonl",
        when=datetime.now().astimezone() - timedelta(hours=1),
        request="finish the parser cleanup",
    )
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")

    prompt = mod._build_prompt(
        {"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"}
    )

    assert "Health check:" not in prompt


def _register_session(tmp_path: Path, session_id: str, pid: int) -> None:
    sessions = tmp_path / "sessions"
    sessions.mkdir(exist_ok=True)
    (sessions / f"{pid}.json").write_text(
        json.dumps({"pid": pid, "sessionId": session_id, "kind": "interactive"}),
        encoding="utf-8",
    )


def _two_sessions(tmp_path: Path, *, neighbour_age: timedelta) -> tuple[Path, Path]:
    """An older finished session plus a neighbour whose log was written ``neighbour_age`` ago."""
    project = _project_dir(tmp_path)
    now = datetime.now().astimezone()
    finished = project / "finished.jsonl"
    _write_session(finished, when=now - timedelta(hours=1), request="finish the release notes")
    stamp = now.timestamp() - 3600
    os.utime(finished, (stamp, stamp))
    neighbour = project / "neighbour.jsonl"
    _write_session(neighbour, when=now - neighbour_age, request="plan the kyoto trip app")
    stamp = now.timestamp() - neighbour_age.total_seconds()
    os.utime(neighbour, (stamp, stamp))
    current = project / "current.jsonl"
    current.write_text("", encoding="utf-8")
    return neighbour, current


def _resume_prompt(current: Path) -> str:
    return mod._build_prompt({"transcript_path": str(current), "cwd": "/Users/me/Developer/myproj"})


def test_build_prompt_skips_session_another_window_is_still_writing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=1))
    _register_session(tmp_path, neighbour.stem, os.getpid())

    prompt = _resume_prompt(current)

    assert "finish the release notes" in prompt
    assert "kyoto" not in prompt


def test_build_prompt_keeps_session_closed_a_moment_ago(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Closing a window and opening a new one is the main resume case: the closed session
    # is no longer registered, so its fresh log must still be handed over.
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    _neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=1))
    _register_session(tmp_path, "some-other-session", os.getpid())

    assert "plan the kyoto trip app" in _resume_prompt(current)


@pytest.mark.parametrize("via", ["env", "parent"])
def test_build_prompt_keeps_session_this_window_just_cleared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, via: str
) -> None:
    # After /clear the registry may still list this window's pre-clear session.
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    cleared, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=1))
    _register_session(tmp_path, cleared.stem, 4242)
    monkeypatch.setattr(mod, "_pid_running", lambda pid: True)
    if via == "env":
        monkeypatch.setenv("CLAUDE_PID", "4242")
    else:
        monkeypatch.delenv("CLAUDE_PID", raising=False)
        monkeypatch.setattr(os, "getppid", lambda: 4242)

    assert "plan the kyoto trip app" in _resume_prompt(current)


@pytest.mark.parametrize("registry", ["own", "corrupt-own", "current", "missing"])
def test_clear_prefers_this_windows_previous_session_over_newer_candidate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, registry: str
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr(mod, "_own_window_pids", lambda: {4242})
    neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=30))
    cleared = current.with_name("finished.jsonl")
    session_id = {
        "own": cleared.stem,
        "corrupt-own": cleared.stem,
        "current": current.stem,
        "missing": "elsewhere",
    }[registry]
    _register_session(tmp_path, session_id, 4242)
    if registry == "corrupt-own":
        stamp = cleared.stat().st_mtime
        cleared.write_text("not JSON", encoding="utf-8")
        os.utime(cleared, (stamp, stamp))
    assert neighbour.stat().st_mtime > cleared.stat().st_mtime

    prompt = mod._build_prompt({"source": "clear", "transcript_path": str(current)})

    assert ("finish the release notes" in prompt) == (registry == "own")
    assert ("plan the kyoto trip app" in prompt) == (registry != "own")


def test_build_prompt_keeps_open_window_that_went_quiet(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=30))
    _register_session(tmp_path, neighbour.stem, os.getpid())

    assert "plan the kyoto trip app" in _resume_prompt(current)


def test_build_prompt_keeps_session_whose_window_crashed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=1))
    _register_session(tmp_path, neighbour.stem, 4242)
    monkeypatch.setattr(mod, "_pid_running", lambda pid: False)

    assert "plan the kyoto trip app" in _resume_prompt(current)


def test_build_prompt_ignores_unreadable_session_registry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    _neighbour, current = _two_sessions(tmp_path, neighbour_age=timedelta(minutes=1))
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    (sessions / "1.json").write_text("{not json", encoding="utf-8")
    (sessions / "2.json").write_text("[]", encoding="utf-8")
    (sessions / "3.json").write_text(json.dumps({"pid": "x", "sessionId": 7}), encoding="utf-8")

    assert "plan the kyoto trip app" in _resume_prompt(current)


def test_pid_running_detects_exited_process() -> None:
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()

    assert mod._pid_running(os.getpid()) is True
    if os.name != "nt":
        assert mod._pid_running(child.pid) is False


@pytest.mark.parametrize("pid", [None, "123", True, 0, -1])
def test_pid_running_rejects_invalid_pid(pid: object) -> None:
    assert mod._pid_running(pid) is False


def test_pid_running_trusts_registry_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_kill(pid: int, sig: int) -> None:
        raise AssertionError("os.kill must not run on Windows")

    monkeypatch.setattr(mod, "os", SimpleNamespace(name="nt", kill=fail_kill))

    assert mod._pid_running(4242) is True


@pytest.mark.parametrize(
    "value",
    [
        "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>"
        "\n<summary>Background agent finished the research</summary>\n</task-notification>",
        "<bash-input>rm -rf /tmp/frames</bash-input>",
        "<bash-stdout>(Bash completed with no output)</bash-stdout><bash-stderr></bash-stderr>",
        "<local-command-stdout>Set effort level to high for new sessions</local-command-stdout>",
        "<command-name>/clear</command-name>\n            <command-message>clear</command-message>"
        "\n            <command-args></command-args>",
        "<command-message>effort</command-message>\n<command-name>/effort</command-name>",
    ],
)
def test_clean_request_drops_turns_claude_code_writes(value: str) -> None:
    assert mod._clean_request(value) == ""


def test_clean_request_keeps_slash_command_arguments() -> None:
    value = (
        "<command-name>/loop</command-name>\n            <command-message>loop</command-message>"
        "\n            <command-args>5m check the deploy</command-args>"
    )

    assert mod._clean_request(value) == "/loop 5m check the deploy"


def test_clean_request_keeps_user_tagged_prompt() -> None:
    value = "<Task>split the settings panel</Task> <Constraints>keep the old API</Constraints>"

    assert mod._clean_request(value) == value


@pytest.mark.parametrize(
    ("platform", "override", "lang", "sidecar", "expected"),
    [
        ("darwin", "ko", "en_US.UTF-8", {"lang": "ja", "system_lang": "zh-TW"}, "ko"),
        ("darwin", "", "en_US.UTF-8", {"lang": "ja", "system_lang": "zh-TW"}, "ja"),
        ("darwin", "", "ja_JP.UTF-8", {"system_lang": "zh-TW"}, "ja"),
        ("darwin", "", "C.UTF-8", {"system_lang": "zh-TW"}, "zh-TW"),
        ("win32", "", "ja_JP.UTF-8", {"system_lang": "ko"}, "ko"),
        ("darwin", "", "ja_JP.UTF-8", {"en": {"prompt": "previous format"}}, "ja"),
    ],
)
def test_resume_sidecar_language_priority(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    platform: str,
    override: str,
    lang: str,
    sidecar: dict[str, object],
    expected: str,
) -> None:
    path = tmp_path / "usage-resume-prompt.json"
    path.write_text(json.dumps(sidecar), encoding="utf-8")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", path)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.setenv("TT_LANG", override)
    monkeypatch.setenv("LANG", lang)

    assert mod._detect_lang() == expected
