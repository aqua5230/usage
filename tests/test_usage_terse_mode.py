# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from usage_hooks import usage_terse_mode as mod


@pytest.fixture(autouse=True)
def _unset_claude_entrypoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT", raising=False)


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
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG", "LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "missing.json")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")

    assert mod._detect_lang() == "zh-TW"


def test_detect_lang_uses_sidecar_lang_when_env_is_empty(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG", "LANG"):
        monkeypatch.delenv(key, raising=False)
    sidecar = tmp_path / "usage-terse-prompt.json"
    sidecar.write_text(json.dumps({"lang": "zh-TW"}), encoding="utf-8")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "ja")

    assert mod._detect_lang() == "zh-TW"


def test_detect_lang_returns_en_when_sidecar_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG", "LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "missing.json")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "")

    assert mod._detect_lang() == "en"


def test_detect_lang_prefers_usage_lang_over_windows_system_lang(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "ja")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")

    assert mod._detect_lang() == "ja"


def test_detect_lang_ignores_lang_on_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "missing.json")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "zh_TW")
    monkeypatch.setenv("LANG", "en_US.UTF-8")

    assert mod._detect_lang() == "zh-TW"
    monkeypatch.setenv("USAGE_LANG", "ja")
    assert mod._detect_lang() == "ja"


@pytest.mark.parametrize("terminal_lang", ["en_US.UTF-8", "C.UTF-8"])
def test_detect_lang_prefers_menu_choice_over_terminal_lang(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, terminal_lang: str
) -> None:
    for key in ("USAGE_LANG", "TT_LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    sidecar = tmp_path / "usage-terse-prompt.json"
    sidecar.write_text(json.dumps({"lang": "zh-TW"}), encoding="utf-8")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)
    monkeypatch.setenv("LANG", terminal_lang)

    assert mod._detect_lang() == "zh-TW"


def test_detect_lang_falls_back_to_terminal_lang_but_not_c_locale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "missing.json")
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "")

    monkeypatch.setenv("LANG", "ja_JP.UTF-8")
    assert mod._detect_lang() == "ja"
    monkeypatch.setenv("LANG", "C.UTF-8")
    assert mod._detect_lang() == "en"


def test_detect_lang_prefers_terminal_lang_over_sidecar_system_lang(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for key in ("USAGE_LANG", "TT_LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    sidecar = tmp_path / "usage-terse-prompt.json"
    sidecar.write_text(json.dumps({"system_lang": "zh-TW"}), encoding="utf-8")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)
    monkeypatch.setattr(mod, "_windows_system_lang", lambda: "ko")

    monkeypatch.setenv("LANG", "ja_JP.UTF-8")
    assert mod._detect_lang() == "ja"
    monkeypatch.setenv("LANG", "C.UTF-8")
    assert mod._detect_lang() == "zh-TW"

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    assert mod._detect_lang() == "zh-TW"


def test_windows_system_lang_is_empty_off_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "os", SimpleNamespace(name="posix"))

    assert mod._windows_system_lang() == ""


def _sidecar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sidecar = tmp_path / "usage-terse-prompt.json"
    sidecar.write_text(
        json.dumps(
            {
                "en": {"instruction": "TERSE::EN"},
                "zh-TW": {"instruction": "精簡::繁中"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", sidecar)


class _FakeStdin:
    def __init__(self, data: str) -> None:
        self._data = data

    def read(self) -> str:
        return self._data


class _RaisingStdout:
    def write(self, text: str) -> int:
        raise OSError("stdout closed")


def test_main_reads_sidecar_instruction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"cwd": "/tmp/demo"})))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert out["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


def test_main_falls_back_to_default_when_sidecar_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    monkeypatch.setattr(mod, "PROMPT_SIDECAR", tmp_path / "missing.json")
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"cwd": "/tmp/demo"})))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "Clear Replies is on for this conversation" in context


def test_main_uses_detected_language(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "zh-TW")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"cwd": "/tmp/demo"})))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["additionalContext"] == "精簡::繁中"


def test_main_reads_utf8_bytes_when_stdin_uses_cp950(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    payload = json.dumps(
        {"cwd": r"C:\\Users\\USER\\Desktop\\GitHub專案\\usage"}, ensure_ascii=False
    )
    monkeypatch.setattr(
        "sys.stdin", io.TextIOWrapper(io.BytesIO(payload.encode("utf-8")), encoding="cp950")
    )

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


def test_main_returns_zero_when_stdout_uses_cp950(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("USAGE_LANG", "zh-TW")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"cwd": "/tmp/demo"})))
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="cp950")
    monkeypatch.setattr(sys, "stdout", stdout)

    assert mod.main() == 0
    stdout.flush()
    out = json.loads(stdout.buffer.getvalue().decode("ascii"))
    assert out["hookSpecificOutput"]["additionalContext"] == "精簡::繁中"


def test_main_returns_zero_when_stdout_write_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"cwd": "/tmp/demo"})))
    monkeypatch.setattr(sys, "stdout", _RaisingStdout())

    assert mod.main() == 0


def test_main_is_silent_on_invalid_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", _FakeStdin("{"))
    assert mod.main() == 0
    assert capsys.readouterr().out == ""


def test_main_emits_instruction_for_empty_payload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin("{}"))

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


def test_main_handles_codex_style_payload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing Codex transcript leaves injection enabled."""
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "sys.stdin",
        _FakeStdin(
            json.dumps(
                {
                    "hook_event_name": "SessionStart",
                    "source": "startup",
                    "cwd": "/tmp/demo",
                    "model": "gpt-5",
                    "session_id": "abc-123",
                    "transcript_path": str(tmp_path / "missing.jsonl"),
                    "permission_mode": "default",
                }
            )
        ),
    )

    assert mod.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert out["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


@pytest.mark.parametrize(
    ("first_line", "skip"),
    [
        (b'{"type":"session_meta","payload":{"source":"exec"}}', True),
        (b'{"type":"session_meta","payload":{"originator":"codex_exec"}}', True),
        (b'{"type":"session_meta","payload":{"originator":"codex-tui","source":"vscode"}}', False),
        (b'{"type":"session_meta","payload":{"source":{"subagent":"review"}}}', False),
        (b'{"type":"other","payload":{"source":"exec"}}', False),
        (b"garbage", False),
        (None, False),
    ],
)
def test_main_checks_first_transcript_line(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    first_line: bytes | None,
    skip: bool,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    transcript = tmp_path / "transcript.jsonl"
    transcript_path = None
    if first_line is not None:
        transcript.write_bytes(
            first_line + b'\n{"type":"session_meta","payload":{"source":"exec"}}\n'
        )
        transcript_path = str(transcript)
    monkeypatch.setattr("sys.stdin", _FakeStdin(json.dumps({"transcript_path": transcript_path})))

    assert mod.main() == 0
    output = capsys.readouterr()
    assert output.err == ""
    if skip:
        assert output.out == ""
    else:
        assert json.loads(output.out)["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


@pytest.mark.parametrize(
    "entrypoint", ["sdk-cli", "cli", "claude-desktop", "sdk-ts", "sdk-py", None]
)
def test_main_checks_claude_entrypoint(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    entrypoint: str | None,
) -> None:
    if entrypoint is not None:
        monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", entrypoint)
    monkeypatch.setenv("USAGE_LANG", "en")
    _sidecar(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", _FakeStdin("{}"))

    assert mod.main() == 0
    output = capsys.readouterr()
    assert output.err == ""
    if entrypoint == "sdk-cli":
        assert output.out == ""
    else:
        assert json.loads(output.out)["hookSpecificOutput"]["additionalContext"] == "TERSE::EN"


def test_default_instruction_matches_i18n() -> None:
    i18n = json.loads((Path(__file__).parents[1] / "i18n.json").read_text(encoding="utf-8"))
    for lang, instruction in mod._DEFAULT_INSTRUCTION.items():
        assert instruction == i18n[lang]["terse_mode_instruction"], lang
