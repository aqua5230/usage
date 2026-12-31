# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from loaders import cache_quarantine, claude_paths, claude_scratchpads


def _encode(path: Path) -> str:
    units = str(path).encode("utf-16-le")
    text = "".join(chr(int.from_bytes(units[i : i + 2], "little")) for i in range(0, len(units), 2))
    return re.sub(r"[^A-Za-z0-9]", "-", text)


@pytest.fixture
def claude_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(directory))
    claude_paths.cache_clear()
    return directory


@pytest.mark.skipif(os.name == "nt", reason="Claude Code's POSIX temp folder layout")
def test_legacy_scratchpad_resolves_from_path_or_falls_back_to_jsonl(
    claude_dir: Path, tmp_path: Path
) -> None:
    existing = tmp_path.resolve() / "alpha"
    existing.mkdir()
    legacy_root = Path(f"/private/tmp/claude-501/{_encode(existing)}/sess-1/scratchpad")
    assert claude_scratchpads.resolve_scratchpad_project(legacy_root) == "alpha"

    # When the encoded folder was deleted, fall back to the JSONL scan.
    deleted = tmp_path.resolve() / "deleted-beta"
    deleted_legacy = Path(f"/private/tmp/claude-501/{_encode(deleted)}/sess-2/scratchpad")
    jsonl = claude_dir / "projects" / _encode(deleted) / "sess-2.jsonl"
    jsonl.parent.mkdir(parents=True)
    jsonl.write_text(
        json.dumps(
            {
                "cwd": str(deleted / "sub"),
                "scratchpadDirectory": str(deleted_legacy),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert claude_scratchpads.resolve_scratchpad_project(deleted_legacy) == "deleted-beta"


def test_scans_jsonl_up_to_line_54_and_persists_across_log_deletion(
    claude_dir: Path, tmp_path: Path
) -> None:
    start_dir = tmp_path / "Developer" / "LINE"
    scratchpad_root = tmp_path / "s" / "447155197387" / "scratchpad"
    jsonl = claude_dir / "projects" / _encode(start_dir) / "sess.jsonl"
    jsonl.parent.mkdir(parents=True)
    padding = [json.dumps({"type": "user", "message": {"content": "hi"}}) for _ in range(53)]
    padding.append(
        json.dumps(
            {
                "cwd": str(start_dir / "v16"),
                "scratchpadDirectory": str(scratchpad_root),
            }
        )
    )
    jsonl.write_text("\n".join(padding) + "\n", encoding="utf-8")

    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == "LINE"
    assert claude_scratchpads.SCRATCHPAD_CACHE_PATH.is_file()

    # Delete the conversation log and clear in-memory caches; disk map preserves the name.
    jsonl.unlink()
    claude_scratchpads._reset_cache()
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == "LINE"


def test_decodes_windows_backslashes_in_scratchpad_directory_and_cwd(
    claude_dir: Path,
) -> None:
    encoded = "C--Users-me-LINE"
    win_scratchpad = "C:\\Users\\me\\AppData\\Local\\Temp\\s\\1\\scratchpad"
    win_cwd = "C:\\Users\\me\\LINE\\v16"
    jsonl = claude_dir / "projects" / encoded / "win.jsonl"
    jsonl.parent.mkdir(parents=True)
    jsonl.write_text(
        json.dumps({"cwd": win_cwd, "scratchpadDirectory": win_scratchpad}) + "\n",
        encoding="utf-8",
    )

    assert claude_scratchpads.resolve_scratchpad_project(win_scratchpad) == "LINE"


def test_respects_100_line_and_2mb_scan_caps(claude_dir: Path, tmp_path: Path) -> None:
    owner = tmp_path / "proj"
    owner.mkdir()
    past_lines_root = tmp_path / "s" / "over-lines" / "scratchpad"
    past_bytes_root = tmp_path / "s" / "over-bytes" / "scratchpad"
    projects = claude_dir / "projects" / _encode(owner)
    projects.mkdir(parents=True)

    # Line 101 should not be reached.
    lines = [json.dumps({"i": i}) for i in range(100)]
    lines.append(json.dumps({"cwd": str(owner), "scratchpadDirectory": str(past_lines_root)}))
    (projects / "lines.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Line 2 past 2 MB should not be reached.
    big_line = json.dumps({"pad": "x" * (2 * 1024 * 1024)})
    (projects / "bytes.jsonl").write_text(
        big_line
        + "\n"
        + json.dumps({"cwd": str(owner), "scratchpadDirectory": str(past_bytes_root)})
        + "\n",
        encoding="utf-8",
    )

    assert claude_scratchpads.resolve_scratchpad_project(past_lines_root) == ""
    assert claude_scratchpads.resolve_scratchpad_project(past_bytes_root) == ""


def test_incomplete_short_file_is_rescanned_when_scratchpad_appears_later(
    monkeypatch: pytest.MonkeyPatch, claude_dir: Path, tmp_path: Path
) -> None:
    now = 100.0
    monkeypatch.setattr(claude_scratchpads, "_monotonic", lambda: now)
    owner = tmp_path / "late-proj"
    owner.mkdir()
    scratchpad_root = tmp_path / "s" / "late" / "scratchpad"
    jsonl = claude_dir / "projects" / _encode(owner) / "late.jsonl"
    jsonl.parent.mkdir(parents=True)
    jsonl.write_text(json.dumps({"type": "user"}) + "\n", encoding="utf-8")

    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == ""
    assert jsonl not in claude_scratchpads._scanned_files

    with jsonl.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps({"cwd": str(owner), "scratchpadDirectory": str(scratchpad_root)}) + "\n"
        )

    # Throttled within 5 seconds.
    now = 104.0
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == ""

    # After 5 seconds, rescans the incomplete file and finds the mapping.
    now = 105.0
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == "late-proj"


def test_directory_listing_is_throttled_to_once_per_5_seconds(
    monkeypatch: pytest.MonkeyPatch, claude_dir: Path, tmp_path: Path
) -> None:
    now = 50.0
    calls = 0
    monkeypatch.setattr(claude_scratchpads, "_monotonic", lambda: now)

    def counting_dirs() -> list[Path]:
        nonlocal calls
        calls += 1
        return [claude_dir]

    monkeypatch.setattr(claude_scratchpads, "claude_config_dirs", counting_dirs)

    scratchpad_root = tmp_path / "s" / "missing" / "scratchpad"
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == ""
    assert calls == 1

    now = 54.9
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == ""
    assert calls == 1

    now = 55.0
    assert claude_scratchpads.resolve_scratchpad_project(scratchpad_root) == ""
    assert calls == 2


@pytest.mark.parametrize("bad_content", ["not json{", "[]", json.dumps({"schema_version": 1})])
def test_corrupt_cache_file_is_quarantined(
    claude_dir: Path, tmp_path: Path, bad_content: str
) -> None:
    claude_scratchpads.SCRATCHPAD_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    claude_scratchpads.SCRATCHPAD_CACHE_PATH.write_text(bad_content, encoding="utf-8")

    assert (
        claude_scratchpads.resolve_scratchpad_project(tmp_path / "s" / "none" / "scratchpad") == ""
    )
    assert not claude_scratchpads.SCRATCHPAD_CACHE_PATH.exists()
    assert len(list(cache_quarantine.QUARANTINE_DIR.glob("scratchpad_projects.json.*.bak"))) == 1


def test_stale_schema_version_is_ignored_without_quarantine(
    claude_dir: Path, tmp_path: Path
) -> None:
    claude_scratchpads.SCRATCHPAD_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    claude_scratchpads.SCRATCHPAD_CACHE_PATH.write_text(
        json.dumps({"schema_version": 999, "projects": {"a": "b"}}),
        encoding="utf-8",
    )

    assert claude_scratchpads.resolve_scratchpad_project(tmp_path / "s" / "a" / "scratchpad") == ""
    assert list(cache_quarantine.QUARANTINE_DIR.glob("*.bak")) == []


def test_concurrent_calls_are_thread_safe(claude_dir: Path, tmp_path: Path) -> None:
    owner = tmp_path / "concurrent-proj"
    owner.mkdir()
    scratchpad_root = tmp_path / "s" / "concurrent" / "scratchpad"
    jsonl = claude_dir / "projects" / _encode(owner) / "sess.jsonl"
    jsonl.parent.mkdir(parents=True)
    jsonl.write_text(
        json.dumps({"cwd": str(owner), "scratchpadDirectory": str(scratchpad_root)}) + "\n",
        encoding="utf-8",
    )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda _: claude_scratchpads.resolve_scratchpad_project(scratchpad_root),
                range(16),
            )
        )

    assert results == ["concurrent-proj"] * 16


@pytest.mark.parametrize("fail_on", [1, 2])
def test_unreadable_scratchpad_cache_keeps_disk_and_resolves_project(
    claude_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_on: int
) -> None:
    project = tmp_path / "new-project"
    project.mkdir()
    scratchpad = tmp_path / "scratchpad"
    log = claude_dir / "projects" / _encode(project) / "session.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"cwd": str(project), "scratchpadDirectory": str(scratchpad)}))
    cache = claude_scratchpads.SCRATCHPAD_CACHE_PATH
    cache.parent.mkdir(parents=True, exist_ok=True)
    original = b'{"schema_version": 1, "projects": {"old": "old-project"}}'
    cache.write_bytes(original)
    read_bytes = Path.read_bytes
    reads = 0

    def denied(path: Path) -> bytes:
        nonlocal reads
        if path == cache:
            reads += 1
            if reads == fail_on:
                raise PermissionError("busy")
        return read_bytes(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", denied)
        assert claude_scratchpads.resolve_scratchpad_project(scratchpad) == "new-project"
    assert cache.read_bytes() == original
