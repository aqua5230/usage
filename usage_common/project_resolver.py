# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import urlsplit

from usage_common.subprocess_utils import hidden_console_kwargs

__all__ = [
    "project_from_encoded_path",
    "resolve_conversation_project",
    "resolve_project_name",
]

_ENCODED_LIMIT = 200


class _UnresolvedProject(Exception):
    """Leave unresolved paths out of the cache so newly created directories work."""


class _UnresolvedScratchpad(Exception):
    """Leave unresolved scratchpad paths out of lru_cache until logs appear."""

    def __init__(self, fallback: str) -> None:
        super().__init__(fallback)
        self.fallback = fallback


def _home_dir() -> Path:
    # Avoid Path.resolve() so tests mocking Path.resolve on cwd aren't affected.
    return Path(os.path.realpath(Path.home()))


def _is_home_or_ancestor(path: Path) -> bool:
    home = _home_dir()
    real_path = Path(os.path.realpath(path))
    return home.is_relative_to(real_path)


@lru_cache(maxsize=2048)
def _git_main_worktree(directory: str) -> Path | None:
    try:
        result = subprocess.run(
            ["git", "-C", directory, "worktree", "list", "--porcelain"],
            capture_output=True,
            check=False,
            text=True,
            # Force UTF-8 instead of the locale default: a .app launched via
            # LaunchServices has no LANG set, so text=True would decode git's
            # output as ASCII and crash on non-ASCII (e.g. Chinese) repo paths.
            encoding="utf-8",
            errors="replace",
            timeout=3,
            stdin=subprocess.DEVNULL,
            **hidden_console_kwargs(),
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return None

    if result.returncode != 0 or result.stderr or not result.stdout:
        return None

    lines = result.stdout.splitlines()
    first_line = lines[0] if lines else ""
    prefix = "worktree "
    if not first_line.startswith(prefix):
        return None

    main_path = first_line.removeprefix(prefix).strip()
    if not main_path:
        return None
    return Path(main_path)


def _worktree_project_name(main_path: Path | None) -> str:
    if main_path is None:
        return ""
    # Bare repository paths end in .git.
    name = main_path.name
    if name.endswith(".git"):
        name = name[: -len(".git")]
    return name


def _scratchpad_root(path: Path) -> Path | None:
    parts = path.parts
    if "scratchpad" not in parts:
        return None
    index = parts.index("scratchpad")
    return Path(*parts[: index + 1])


def _resolve_scratchpad_a2(path: Path, scratchpad_root: Path) -> str | None:
    # 2a: external git worktree placed inside scratchpad (e.g. usage worktree).
    git_target: Path | None = None
    if path.is_dir():
        git_target = path
    else:
        for parent in path.parents:
            if not parent.is_relative_to(scratchpad_root) or parent == scratchpad_root:
                break
            if parent.is_dir():
                git_target = parent
                break
    if git_target is not None:
        main_wt = _git_main_worktree(str(git_target))
        if main_wt is not None:
            real_main = Path(os.path.realpath(main_wt))
            if not real_main.is_relative_to(scratchpad_root):
                name = _worktree_project_name(main_wt)
                if name:
                    return name

    # 2b: attribute to the Claude Code conversation that owns this scratchpad.
    from loaders.claude_scratchpads import resolve_scratchpad_project

    project = resolve_scratchpad_project(scratchpad_root)
    return project or None


def _resolve_missing_ancestors_git(path: Path) -> str:
    for parent in path.parents:
        if not parent.is_dir():
            continue
        main_wt = _git_main_worktree(str(parent))
        if main_wt is None or _is_home_or_ancestor(main_wt):
            return ""
        return _worktree_project_name(main_wt)
    return ""


def _repo_name_from_url(repository_url: str) -> str:
    cleaned = repository_url.strip().rstrip("/\\")
    if not cleaned:
        return ""
    if "://" in cleaned:
        try:
            path_part = urlsplit(cleaned).path.rstrip("/")
        except ValueError:  # Git accepts URLs that urlsplit rejects, such as a stray "[".
            return ""
    elif ":" in cleaned:
        path_part = cleaned.split(":", 1)[1].rstrip("/")
    else:
        path_part = cleaned
    name = path_part.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[: -len(".git")]
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        return ""
    return name


def _resolve_repo_url_match(path: Path, repository_url: str) -> str:
    repo_name = _repo_name_from_url(repository_url)
    if not repo_name:
        return ""
    home = _home_dir()
    for parent in path.parents:
        if not parent.is_relative_to(home):
            break
        if (parent / repo_name).is_dir():
            return repo_name
    return ""


@lru_cache(maxsize=2048)
def _resolve_project_name(normalized_cwd: str, repository_url: str = "") -> str:
    path = Path(normalized_cwd)
    fallback = path.name or "unknown"

    scratchpad_root = _scratchpad_root(path)
    unresolved_scratchpad = False
    if scratchpad_root is not None:
        scratchpad_project = _resolve_scratchpad_a2(path, scratchpad_root)
        if scratchpad_project:
            return scratchpad_project
        unresolved_scratchpad = True

    if path.is_dir():
        name = _worktree_project_name(_git_main_worktree(normalized_cwd))
        result = name or fallback
    else:
        name = _resolve_missing_ancestors_git(path)
        if not name and repository_url:
            name = _resolve_repo_url_match(path, repository_url)
        result = name or fallback

    if unresolved_scratchpad:
        raise _UnresolvedScratchpad(result)
    return result


@lru_cache(maxsize=2048)
def _resolve_project_name_entry(cwd: str | Path, repository_url: str = "") -> str:
    if not str(cwd):
        return "unknown"
    path = Path(os.path.expanduser(str(cwd))).resolve(strict=False)
    return _resolve_project_name(str(path), repository_url)


class _ProjectNameResolver:
    def __call__(self, cwd: str | Path, repository_url: str = "") -> str:
        """Resolve a cwd to its canonical project name, including git worktrees."""
        try:
            return _resolve_project_name_entry(cwd, repository_url)
        except _UnresolvedScratchpad as exc:
            return exc.fallback

    def cache_clear(self) -> None:
        _resolve_project_name_entry.cache_clear()
        _resolve_project_name.cache_clear()
        _resolve_conversation_project.cache_clear()
        _git_main_worktree.cache_clear()

    def cache_info(self) -> Any:
        return _resolve_project_name_entry.cache_info()


resolve_project_name = _ProjectNameResolver()


def _is_foreign_absolute_path(cwd: str) -> bool:
    if os.name == "nt":
        return not PureWindowsPath(cwd).is_absolute() and PurePosixPath(cwd).is_absolute()
    return PureWindowsPath(cwd).is_absolute()


def _as_pure_path(cwd: str) -> PurePath | None:
    expanded = os.path.expanduser(cwd)
    if PureWindowsPath(expanded).is_absolute():
        return PureWindowsPath(expanded)
    if PurePosixPath(expanded).is_absolute():
        return PurePosixPath(expanded)
    return None


def _is_native_pure_path(path: PurePath) -> bool:
    if os.name == "nt":
        return isinstance(path, PureWindowsPath)
    return isinstance(path, PurePosixPath)


def _match_encoded_ancestor(cwd: str, project_dir: str) -> PurePath | None:
    pure = _as_pure_path(cwd)
    if pure is None:
        return None
    for candidate in (pure, *pure.parents):
        if _encode(str(candidate)) == project_dir:
            return candidate
    if _is_native_pure_path(pure):
        resolved = Path(os.path.expanduser(cwd)).resolve(strict=False)
        if str(resolved) != str(pure):
            for candidate in (resolved, *resolved.parents):
                if _encode(str(candidate)) == project_dir:
                    return candidate
    return None


def _encoded_project_dir(jsonl_path: Path, projects_dir: Path | None) -> str | None:
    if projects_dir is None:
        return None
    try:
        return jsonl_path.relative_to(projects_dir).parts[0]
    except (IndexError, ValueError):
        return None


def resolve_conversation_start_project(
    cwd: str | Path,
    jsonl_path: Path,
    projects_dir: Path | None,
) -> str:
    """Resolve steps 2-4 of conversation project attribution (start folder)."""
    project_dir = _encoded_project_dir(jsonl_path, projects_dir)
    if project_dir is None or projects_dir is None:
        return ""
    cwd_str = str(cwd) if cwd else ""
    return _resolve_conversation_start_project(cwd_str, projects_dir, project_dir)


def _resolve_conversation_start_project(
    cwd_str: str,
    projects_dir: Path,
    project_dir: str,
) -> str:
    start_dir: PurePath | None = None
    if cwd_str:
        start_dir = _match_encoded_ancestor(cwd_str, project_dir)

    if start_dir is None:
        try:
            start_dir = _project_from_encoded_directory(project_dir, projects_dir)
        except _UnresolvedProject:
            return ""

    if _is_native_pure_path(start_dir):
        native_start = Path(os.path.realpath(str(start_dir)))
        if _is_home_or_ancestor(native_start):
            if cwd_str:
                cwd_pure = _as_pure_path(cwd_str)
                return (cwd_pure.name if cwd_pure is not None else Path(cwd_str).name) or "unknown"
            return start_dir.name or "unknown"

        if native_start.is_dir():
            name = _worktree_project_name(_git_main_worktree(str(native_start)))
            if name:
                return name
        else:
            name = _resolve_missing_ancestors_git(native_start)
            if name:
                return name

    return start_dir.name or "unknown"


@lru_cache(maxsize=2048)
def _resolve_conversation_project(
    cwd_str: str,
    projects_dir_str: str,
    project_dir: str | None,
) -> str:
    unresolved_scratchpad = False
    if cwd_str and not _is_foreign_absolute_path(cwd_str):
        normalized = Path(os.path.expanduser(cwd_str)).resolve(strict=False)
        scratchpad_root = _scratchpad_root(normalized)
        if scratchpad_root is not None:
            scratchpad_project = _resolve_scratchpad_a2(normalized, scratchpad_root)
            if scratchpad_project:
                return scratchpad_project
            unresolved_scratchpad = True
        if normalized.is_dir():
            name = _worktree_project_name(_git_main_worktree(str(normalized)))
            if name:
                if unresolved_scratchpad:
                    raise _UnresolvedScratchpad(name)
                return name

    if projects_dir_str and project_dir is not None:
        start_project = _resolve_conversation_start_project(
            cwd_str, Path(projects_dir_str), project_dir
        )
        if start_project:
            return start_project

    if cwd_str:
        if _is_foreign_absolute_path(cwd_str):
            pure = _as_pure_path(cwd_str)
            result = (pure.name if pure is not None else "") or "unknown"
        else:
            normalized = Path(os.path.expanduser(cwd_str)).resolve(strict=False)
            result = _resolve_project_name(str(normalized), "")
    elif project_dir is not None:
        result = project_dir.removeprefix("-") or "unknown"
    else:
        result = "unknown"

    if unresolved_scratchpad:
        raise _UnresolvedScratchpad(result)
    return result


class _ConversationProjectResolver:
    def __call__(
        self,
        cwd: str | Path,
        jsonl_path: Path,
        projects_dir: Path | None,
    ) -> str:
        """Resolve the project for a Claude Code conversation log line."""
        cwd_str = str(cwd) if cwd else ""
        project_dir = _encoded_project_dir(jsonl_path, projects_dir)
        projects_dir_str = str(projects_dir) if projects_dir is not None else ""
        try:
            return _resolve_conversation_project(cwd_str, projects_dir_str, project_dir)
        except _UnresolvedScratchpad as exc:
            return exc.fallback

    def cache_clear(self) -> None:
        _resolve_conversation_project.cache_clear()

    def cache_info(self) -> Any:
        return _resolve_conversation_project.cache_info()


resolve_conversation_project = _ConversationProjectResolver()


def project_from_encoded_path(jsonl_path: Path, projects_dir: Path) -> str:
    """Decode a Claude Code project name from a sessions JSONL path under projects_dir."""
    try:
        project_dir = jsonl_path.relative_to(projects_dir).parts[0]
    except (IndexError, ValueError):
        return "unknown"
    try:
        return _project_from_encoded_directory(project_dir, projects_dir).name or "unknown"
    except _UnresolvedProject:
        return project_dir.removeprefix("-") or "unknown"


@lru_cache(maxsize=4096)
def _project_from_encoded_directory(project_dir: str, projects_dir: Path) -> Path:
    # Claude Code cuts encoded paths longer than 200 characters and appends
    # "-<hash>", so only a prefix of the last directory name survives.
    truncated = len(project_dir) > _ENCODED_LIMIT
    root, encoded = _encoded_path_root(_encode(project_dir[:_ENCODED_LIMIT]))
    if not encoded:
        raise _UnresolvedProject

    slash_candidate = root.joinpath(*encoded.split("-"))
    if not truncated and "--" not in encoded and slash_candidate.is_dir():
        return slash_candidate

    existing_project = _existing_encoded_project_path(root, encoded, truncated)
    if existing_project is not None:
        return existing_project

    raise _UnresolvedProject


def _encode(name: str) -> str:
    # Claude Code encodes every non-alphanumeric character, including ".", "_",
    # "-" and non-ASCII letters, as "-". Its JavaScript regex works on UTF-16
    # code units, so a character outside the BMP (e.g. an emoji) becomes "--".
    return re.sub(r"[^A-Za-z0-9]", lambda match: "--" if ord(match[0]) > 0xFFFF else "-", name)


def _existing_encoded_project_path(current: Path, encoded: str, truncated: bool) -> Path | None:
    """Walk real directories whose encoded names spell out the encoded path."""
    try:
        entries = sorted(os.scandir(current), key=lambda entry: entry.name)
    except OSError:
        return None
    for entry in entries:
        name = _encode(entry.name)
        last = encoded == name or (truncated and name.startswith(encoded))
        if not last and not encoded.startswith(name + "-"):
            continue
        try:
            if not entry.is_dir():
                continue
        except OSError:
            continue
        if last:
            return Path(entry.path)
        rest = encoded[len(name) + 1 :]
        result = _existing_encoded_project_path(Path(entry.path), rest, truncated) if rest else None
        if result is not None:
            return result
    return None


def _encoded_path_root(encoded: str) -> tuple[Path, str]:
    """Return the filesystem root and the encoded path below it."""
    if os.sep == "\\":
        # Claude Code encodes "C:\Users\me" as "C--Users-me", so the drive
        # survives only as a bare letter followed by "--".
        match = re.match(r"([A-Za-z])--", encoded)
        if match:
            return Path(f"{match.group(1)}:{os.sep}"), encoded[match.end() :]
    return Path(os.sep), encoded.removeprefix("-")
