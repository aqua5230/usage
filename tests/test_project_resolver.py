# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path, PureWindowsPath
from unittest.mock import Mock

import pytest

from loaders import claude_scratchpads
from usage_common import project_resolver
from usage_common.project_resolver import project_from_encoded_path, resolve_conversation_project


@pytest.fixture(autouse=True)
def _clear_project_resolver_cache() -> None:
    project_resolver.resolve_project_name.cache_clear()
    project_resolver._resolve_project_name.cache_clear()
    project_resolver._project_from_encoded_directory.cache_clear()


@pytest.fixture
def feature_dir(tmp_path: Path) -> Path:
    path = tmp_path / "feature"
    path.mkdir()
    return path


def _completed(
    returncode: int,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["git", "-C", "/work/feature", "worktree", "list", "--porcelain"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def test_resolve_project_name_uses_first_worktree_basename(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(
        return_value=_completed(
            0,
            stdout=(
                "worktree /Users/me/src/main-project\nworktree /Users/me/src/main-project-feature\n"
            ),
        )
    )
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "main-project"
    run.assert_called_once()
    assert run.call_args.args[0] == [
        "git",
        "-C",
        str(feature_dir.resolve()),
        "worktree",
        "list",
        "--porcelain",
    ]


@pytest.mark.parametrize("is_file", [False, True])
def test_resolve_project_name_skips_git_without_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, is_file: bool
) -> None:
    path = tmp_path / "missing-project"
    if is_file:
        path.write_text("not a directory", encoding="utf-8")
    run = Mock(return_value=_completed(128, stderr="fatal: not a git repository\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(path) == "missing-project"
    run.assert_called_once()
    assert run.call_args.args[0] == [
        "git",
        "-C",
        str(tmp_path.resolve()),
        "worktree",
        "list",
        "--porcelain",
    ]


def test_resolve_project_name_removes_bare_repo_suffix(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(return_value=_completed(0, stdout="worktree /Users/me/git/my-project.git\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "my-project"


def test_resolve_project_name_falls_back_for_bare_repo_named_git(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(return_value=_completed(0, stdout="worktree /Users/me/src/.git\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "feature"


def test_resolve_project_name_falls_back_for_non_git_repo(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(return_value=_completed(128, stderr="fatal: not a git repository\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "feature"


def test_resolve_project_name_falls_back_when_git_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "feature"


def test_resolve_project_name_falls_back_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    run = Mock(side_effect=subprocess.TimeoutExpired(cmd=["git"], timeout=3))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "feature"


@pytest.mark.parametrize("stdout", ["", "bare /work/feature\n"])
def test_resolve_project_name_falls_back_for_unexpected_output(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
    stdout: str,
) -> None:
    run = Mock(return_value=_completed(0, stdout=stdout))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "feature"


def test_resolve_project_name_falls_back_for_empty_cwd(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = Mock(return_value=_completed(0, stdout="worktree /work/main\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name("") == "unknown"
    run.assert_not_called()


def test_resolve_project_name_reuses_cached_subprocess_result(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    path = feature_dir
    run = Mock(return_value=_completed(0, stdout="worktree /work/main-project\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(path) == "main-project"
    assert project_resolver.resolve_project_name(str(path)) == "main-project"
    assert run.call_count == 1


def test_resolve_project_name_caches_path_resolution(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    resolve = Mock(return_value=feature_dir)
    run = Mock(return_value=_completed(0, stdout="worktree /work/main-project\n"))
    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert project_resolver.resolve_project_name(feature_dir) == "main-project"
    assert project_resolver.resolve_project_name(feature_dir) == "main-project"

    assert resolve.call_count == 1
    assert run.call_count == 1


def test_project_from_encoded_path_decodes_real_project(tmp_path: Path) -> None:
    projects_dir = tmp_path / "projects"
    real_project = tmp_path / "Users" / "me" / "alpha"
    real_project.mkdir(parents=True)
    encoded = str(real_project).replace(os.sep, "-").replace(":", "-")

    result = project_from_encoded_path(projects_dir / encoded / "a.jsonl", projects_dir)

    assert result == "alpha"


def test_project_from_encoded_path_resolves_existing_dash_dir(tmp_path: Path) -> None:
    projects_dir = tmp_path / "projects"
    real_project = tmp_path / "Users" / "me" / "Desktop" / "claude-tutorial-video"
    real_project.mkdir(parents=True)
    encoded = str(real_project).replace(os.sep, "-").replace(":", "-")

    result = project_from_encoded_path(projects_dir / encoded / "a.jsonl", projects_dir)

    assert result == "claude-tutorial-video"


@pytest.mark.parametrize("drive", ["C-", "C:"])
def test_encoded_path_root_uses_windows_drive_root(
    monkeypatch: pytest.MonkeyPatch,
    drive: str,
) -> None:
    # Claude Code encodes "C:\Users\..." as "C--Users-..." (every non-alphanumeric
    # becomes "-"), so the drive normally survives only as a bare letter.
    monkeypatch.setattr(os, "sep", "\\")

    root, encoded = project_resolver._encoded_path_root(
        project_resolver._encode(f"{drive}-Users-runneradmin-AppData-Local-Temp-alpha")
    )

    assert str(root) == "C:\\"
    assert encoded == "Users-runneradmin-AppData-Local-Temp-alpha"


def _claude_encode(path: Path) -> str:
    # Mirrors Claude Code's JavaScript `replace(/[^a-zA-Z0-9]/g, "-")`, which
    # replaces each UTF-16 code unit.
    units = str(path).encode("utf-16-le")
    text = "".join(chr(int.from_bytes(units[i : i + 2], "little")) for i in range(0, len(units), 2))
    return re.sub(r"[^A-Za-z0-9]", "-", text)


@pytest.mark.parametrize(
    "name", [".hidden-app", "my_tool", "生日卡-birthday", "-dash-lead", "🎂cake"]
)
def test_project_from_encoded_path_matches_names_claude_flattens(tmp_path: Path, name: str) -> None:
    # Claude Code turns ".", "_", "-" and non-ASCII letters into "-", which the
    # "/"-split guess cannot recover; a sibling named like the parent must not win.
    projects_dir = tmp_path / "projects"
    real_project = tmp_path / "-Users-me" / name
    real_project.mkdir(parents=True)
    encoded = _claude_encode(real_project)

    result = project_from_encoded_path(projects_dir / encoded / "a.jsonl", projects_dir)

    assert result == name


def test_project_from_encoded_path_matches_truncated_long_path(tmp_path: Path) -> None:
    # Claude Code keeps the first 200 encoded characters and appends "-<hash>".
    projects_dir = tmp_path / "projects"
    # Size the path below Windows' MAX_PATH limit while keeping it over 200.
    prefix = "long-project-"
    padding = 220 - len(_claude_encode(tmp_path / "work")) - len(prefix) - 1
    name = prefix + "x" * padding
    real_project = tmp_path / "work" / name
    real_project.mkdir(parents=True)
    encoded = _claude_encode(real_project)
    assert len(_claude_encode(real_project.parent)) < 200 < len(encoded)

    result = project_from_encoded_path(
        projects_dir / f"{encoded[:200]}-1x2y3z" / "a.jsonl", projects_dir
    )

    assert result == name


def test_project_from_encoded_path_fallback_preserves_dash(tmp_path: Path) -> None:
    projects_dir = tmp_path / "projects"

    result = project_from_encoded_path(
        projects_dir / "-missing-plain-project" / "a.jsonl", projects_dir
    )

    assert result == "missing-plain-project"


def test_project_from_encoded_path_outside_dir_is_unknown(tmp_path: Path) -> None:
    projects_dir = tmp_path / "projects"

    result = project_from_encoded_path(tmp_path / "outside.jsonl", projects_dir)

    assert result == "unknown"


def test_resolve_project_name_forces_utf8_git_decoding(
    monkeypatch: pytest.MonkeyPatch,
    feature_dir: Path,
) -> None:
    # A .app launched via LaunchServices has no LANG, so text=True would decode
    # git output as ASCII and crash on non-ASCII repo paths. Lock in utf-8.
    run = Mock(return_value=_completed(0, stdout="worktree /work/main-project\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    project_resolver.resolve_project_name(feature_dir)

    _, kwargs = run.call_args
    assert kwargs.get("encoding") == "utf-8"
    assert kwargs.get("errors") == "replace"


def test_encoded_directory_cache_shares_sessions_and_separates_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = tmp_path / "real"
    real.mkdir()
    encoded = _claude_encode(real)
    # Count successful resolution without replacing filesystem behavior.
    original = project_resolver._encoded_path_root
    root = Mock(wraps=original)
    monkeypatch.setattr(project_resolver, "_encoded_path_root", root)
    projects = tmp_path / "projects"
    assert project_from_encoded_path(projects / encoded / "one.jsonl", projects) == "real"
    assert project_from_encoded_path(projects / encoded / "two.jsonl", projects) == "real"
    assert root.call_count == 1
    other = tmp_path / "other"
    assert project_from_encoded_path(other / encoded / "one.jsonl", other) == "real"
    assert root.call_count == 2
    assert project_resolver._project_from_encoded_directory.cache_info().maxsize == 4096


def test_encoded_fallback_retries_after_directory_created(tmp_path: Path) -> None:
    projects = tmp_path / "projects"
    real = tmp_path / "created-later"
    encoded = _claude_encode(real)
    path = projects / encoded / "one.jsonl"
    fallback = encoded.removeprefix("-")
    assert project_from_encoded_path(path, projects) == fallback
    assert project_resolver._project_from_encoded_directory.cache_info().currsize == 0
    real.mkdir()
    assert project_from_encoded_path(path, projects) == "created-later"


def test_encoded_cache_handles_missing_growing_truncated_and_deleted_journal(
    tmp_path: Path,
) -> None:
    projects = tmp_path / "projects"
    real = tmp_path / "real"
    real.mkdir()
    path = projects / _claude_encode(real) / "one.jsonl"
    assert project_from_encoded_path(path, projects) == "real"
    path.parent.mkdir(parents=True)
    for content in ("{}", "{}\n{}\n", ""):
        path.write_text(content)
        assert project_from_encoded_path(path, projects) == "real"
    path.unlink()
    assert project_from_encoded_path(path, projects) == "real"


# CI runners have no git identity, and git on Windows refuses to guess one.
_GIT_AUTHOR = ("-c", "user.name=t", "-c", "user.email=t@example.com")


def _init_git_repo(repo: Path) -> None:
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)


def test_resolve_project_name_missing_subdir_uses_ancestor_git_worktree(tmp_path: Path) -> None:
    repo = tmp_path / "usage"
    _init_git_repo(repo)
    missing = repo / ".claude" / "worktrees" / "foo"

    assert project_resolver.resolve_project_name(missing) == "usage"


def test_resolve_project_name_missing_dir_ignores_home_git_repo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    _init_git_repo(home)
    monkeypatch.setattr(Path, "home", lambda: home)
    missing = home / "Developer" / "deleted-project"

    assert project_resolver.resolve_project_name(missing) == "deleted-project"


@pytest.mark.parametrize(
    "repo_url",
    [
        "https://github.com/aqua5230/usage.git",
        "https://github.com/aqua5230/usage.git/",
        "git@github.com:aqua5230/usage.git",
        "git@github.com:aqua5230/usage/",
    ],
)
def test_resolve_project_name_uses_repo_url_only_when_matching_dir_exists_up_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, repo_url: str
) -> None:
    home = tmp_path / "home"
    dev = home / "Developer"
    (dev / "usage").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    deleted_wt = dev / "usage-wt-kamakura"

    assert project_resolver.resolve_project_name(deleted_wt, repo_url) == "usage"


def test_resolve_project_name_does_not_rename_alpha_to_tickbase(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    dev = home / "Developer"
    dev.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    deleted_alpha = dev / "alpha"

    assert (
        project_resolver.resolve_project_name(
            deleted_alpha, "https://github.com/TickBase/TickBase.git"
        )
        == "alpha"
    )


def test_resolve_project_name_repo_url_search_stops_at_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A directory named "usage" above home must not match.
    (tmp_path / "usage").mkdir()
    home = tmp_path / "home"
    dev = home / "Developer"
    dev.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)

    assert (
        project_resolver.resolve_project_name(
            dev / "usage-wt", "https://github.com/aqua5230/usage.git"
        )
        == "usage-wt"
    )


def test_resolve_project_name_scratchpad_clone_vs_external_worktree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    claude_dir = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_dir))
    from loaders import claude_paths

    claude_paths.cache_clear()
    owner = tmp_path / "owner-project"
    owner.mkdir()
    encoded_owner = _claude_encode(owner)
    scratchpad_root = tmp_path / "s" / "123" / "scratchpad"
    log_path = claude_dir / "projects" / encoded_owner / "session.jsonl"
    log_path.parent.mkdir(parents=True)
    log_path.write_text(
        json.dumps({"cwd": str(owner), "scratchpadDirectory": str(scratchpad_root)}) + "\n",
        encoding="utf-8",
    )

    # A repo cloned inside scratchpad belongs to the dispatching conversation's project.
    cloned = scratchpad_root / "third-party-repo"
    _init_git_repo(cloned)
    assert project_resolver.resolve_project_name(cloned) == "owner-project"

    # A git worktree inside scratchpad whose main worktree is outside counts toward main repo.
    main_usage = tmp_path / "usage"
    _init_git_repo(main_usage)
    subprocess.run(
        ["git", "-C", str(main_usage), *_GIT_AUTHOR, "commit", "--allow-empty", "-m", "init"],
        check=True,
        capture_output=True,
    )
    wt = scratchpad_root / "usage-wt"
    subprocess.run(
        ["git", "-C", str(main_usage), "worktree", "add", "-q", str(wt)],
        check=True,
    )
    assert project_resolver.resolve_project_name(wt) == "usage"


def test_resolve_project_name_does_not_cache_unresolved_scratchpad(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude_dir = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_dir))
    from loaders import claude_paths

    claude_paths.cache_clear()
    now = 100.0
    monkeypatch.setattr(claude_scratchpads, "_monotonic", lambda: now)
    scratchpad_root = tmp_path / "s" / "456" / "scratchpad"
    bug_dir = scratchpad_root / "bugA"
    bug_dir.mkdir(parents=True)

    assert project_resolver.resolve_project_name(bug_dir) == "bugA"

    owner = tmp_path / "my-app"
    owner.mkdir()
    log_path = claude_dir / "projects" / _claude_encode(owner) / "session.jsonl"
    log_path.parent.mkdir(parents=True)
    log_path.write_text(
        json.dumps({"cwd": str(owner), "scratchpadDirectory": str(scratchpad_root)}) + "\n",
        encoding="utf-8",
    )
    now = 106.0
    assert project_resolver.resolve_project_name(bug_dir) == "my-app"


def test_resolve_conversation_project_keeps_start_folder_across_subfolders(
    tmp_path: Path,
) -> None:
    projects = tmp_path / "projects"
    line_dir = tmp_path / "Developer" / "LINE"
    sub_dir = line_dir / "v16"
    sub_dir.mkdir(parents=True)
    jsonl_path = projects / _claude_encode(line_dir) / "session.jsonl"

    assert resolve_conversation_project(sub_dir, jsonl_path, projects) == "LINE"
    # Still works after the subfolder and start folder are deleted.
    sub_dir.rmdir()
    line_dir.rmdir()
    assert resolve_conversation_project(sub_dir, jsonl_path, projects) == "LINE"


def test_resolve_conversation_project_switches_to_another_git_repo(tmp_path: Path) -> None:
    projects = tmp_path / "projects"
    line_dir = tmp_path / "Developer" / "LINE"
    line_dir.mkdir(parents=True)
    other_repo = tmp_path / "Developer" / "usage"
    _init_git_repo(other_repo)
    sub_in_repo = other_repo / "loaders"
    sub_in_repo.mkdir()
    jsonl_path = projects / _claude_encode(line_dir) / "session.jsonl"

    assert resolve_conversation_project(sub_in_repo, jsonl_path, projects) == "usage"


def test_resolve_conversation_project_home_start_keeps_cwd_basename(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    sub = home / "Developer" / "LINE" / "v16"
    sub.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    projects = tmp_path / "projects"
    jsonl_path = projects / _claude_encode(home) / "session.jsonl"

    assert resolve_conversation_project(sub, jsonl_path, projects) == "v16"


def test_resolve_conversation_project_deleted_worktree_start_and_subagent_and_empty_cwd(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "usage"
    _init_git_repo(repo)
    projects = tmp_path / "projects"
    deleted_wt = repo / ".claude" / "worktrees" / "foo"
    jsonl_path = projects / _claude_encode(deleted_wt) / "session-1" / "subagents" / "agent-a.jsonl"

    assert resolve_conversation_project(deleted_wt / "bar", jsonl_path, projects) == "usage"
    assert resolve_conversation_project("", jsonl_path, projects) == jsonl_path.parts[
        -4
    ].removeprefix("-")


def test_resolve_conversation_project_empty_cwd_decodes_real_git_repo(tmp_path: Path) -> None:
    repo = tmp_path / "usage"
    _init_git_repo(repo)
    subprocess.run(
        ["git", "-C", str(repo), *_GIT_AUTHOR, "commit", "--allow-empty", "-m", "init"],
        check=True,
        capture_output=True,
    )
    wt = tmp_path / "usage-wt"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", str(wt)], check=True)
    projects = tmp_path / "projects"
    jsonl_path = projects / _claude_encode(wt) / "session.jsonl"

    assert resolve_conversation_project("", jsonl_path, projects) == "usage"


def test_resolve_conversation_project_windows_path_encoding(tmp_path: Path) -> None:
    projects = tmp_path / "projects"
    win_start = PureWindowsPath("C:\\Users\\me\\LINE")
    win_cwd = PureWindowsPath("C:\\Users\\me\\LINE\\v16")
    encoded = project_resolver._encode(str(win_start))
    assert encoded == "C--Users-me-LINE"
    jsonl_path = projects / encoded / "session.jsonl"

    assert resolve_conversation_project(str(win_cwd), jsonl_path, projects) == "LINE"


def test_resolve_conversation_project_caches_git_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    projects = tmp_path / "projects"
    line_dir = tmp_path / "LINE"
    sub_dir = line_dir / "v16"
    sub_dir.mkdir(parents=True)
    jsonl_a = projects / _claude_encode(line_dir) / "s1.jsonl"
    jsonl_b = projects / _claude_encode(line_dir) / "s1" / "subagents" / "agent.jsonl"
    run = Mock(return_value=_completed(128, stderr="fatal: not a git repository\n"))
    monkeypatch.setattr("usage_common.project_resolver.subprocess.run", run)

    assert resolve_conversation_project(sub_dir, jsonl_a, projects) == "LINE"
    assert resolve_conversation_project(sub_dir, jsonl_a, projects) == "LINE"
    assert resolve_conversation_project(sub_dir, jsonl_b, projects) == "LINE"

    assert run.call_count == 2


def test_repo_url_that_urlsplit_rejects_falls_back_to_the_folder_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    (home / "Developer").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)

    name = project_resolver.resolve_project_name(
        home / "Developer" / "gone", "https://user:p[ss@host/repo.git"
    )

    assert name == "gone"
