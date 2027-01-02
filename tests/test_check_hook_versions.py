# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for scripts/check_hook_versions.py."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "check_hook_versions.py"
_spec = importlib.util.spec_from_file_location("check_hook_versions", SCRIPT_PATH)
assert _spec is not None and _spec.loader is not None
check_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_mod)


def _git(repo: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def _commit_all(repo: Path, message: str) -> None:
    _git(repo, "add", ".")
    _git(
        repo,
        "-c",
        "user.name=Test User",
        "-c",
        "user.email=test@example.com",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-m",
        message,
    )


def _write_hook_and_installer(
    repo: Path,
    *,
    hook_version: str | None = "1.0",
    installer_version: str = "1.0",
    body: str = "def render() -> int:\n    return 1\n",
    comment: str = "# initial comment\n",
) -> None:
    hooks_dir = repo / "usage_hooks"
    installer_dir = repo / "installer"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    installer_dir.mkdir(parents=True, exist_ok=True)

    version_line = f'__version__ = "{hook_version}"\n' if hook_version is not None else ""
    (hooks_dir / "usage_statusline.py").write_text(
        f"{comment}{version_line}{body}",
        encoding="utf-8",
    )
    (installer_dir / "setup_hook.py").write_text(
        f'HOOK_VERSION = "{installer_version}"\n',
        encoding="utf-8",
    )


def _init_repo(
    tmp_path: Path,
    *,
    hook_version: str | None = "1.0",
    installer_version: str = "1.0",
) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _write_hook_and_installer(
        repo,
        hook_version=hook_version,
        installer_version=installer_version,
    )
    _commit_all(repo, "initial")
    return repo


def test_code_change_without_version_bump_fails(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write_hook_and_installer(repo, body="def render() -> int:\n    return 2\n")

    errors = check_mod.check_hook_versions(repo, "HEAD")
    assert len(errors) == 1
    assert "usage_hooks/usage_statusline.py" in errors[0]
    assert "without bumping __version__" in errors[0]


def test_comment_and_formatting_only_change_passes(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write_hook_and_installer(
        repo,
        comment="# updated comment\n\n",
        body="def render() -> int:\n    # inline note\n\n    return 1\n",
    )

    assert check_mod.check_hook_versions(repo, "HEAD") == []


def test_code_change_with_version_bump_passes(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write_hook_and_installer(
        repo,
        hook_version="1.1",
        installer_version="1.1",
        body="def render() -> int:\n    return 2\n",
    )

    assert check_mod.check_hook_versions(repo, "HEAD") == []


def test_numeric_version_comparison_1_9_to_1_10(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path, hook_version="1.9", installer_version="1.9")
    _write_hook_and_installer(
        repo,
        hook_version="1.10",
        installer_version="1.10",
        body="def render() -> int:\n    return 2\n",
    )
    assert check_mod.check_hook_versions(repo, "HEAD") == []

    # Downgrading from 1.10 back to 1.9 must fail even though "1.9" > "1.10" lexicographically.
    _commit_all(repo, "bump to 1.10")
    _write_hook_and_installer(
        repo,
        hook_version="1.9",
        installer_version="1.9",
        body="def render() -> int:\n    return 3\n",
    )
    errors = check_mod.check_hook_versions(repo, "HEAD")
    assert len(errors) == 1
    assert "1.10 -> 1.9" in errors[0]


def test_new_hook_file_checks_installer_constant_only(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    (repo / "README.md").write_text("seed\n", encoding="utf-8")
    _commit_all(repo, "initial without hooks")

    _write_hook_and_installer(repo, hook_version="1.0", installer_version="1.0")
    assert check_mod.check_hook_versions(repo, "HEAD") == []

    _write_hook_and_installer(repo, hook_version="1.0", installer_version="0.9")
    errors = check_mod.check_hook_versions(repo, "HEAD")
    assert len(errors) == 1
    assert "HOOK_VERSION" in errors[0]


def test_installer_constant_mismatch_fails(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    _write_hook_and_installer(
        repo,
        hook_version="1.1",
        installer_version="1.0",
        body="def render() -> int:\n    return 2\n",
    )

    errors = check_mod.check_hook_versions(repo, "HEAD")
    assert len(errors) == 1
    assert "does not match installer/setup_hook.py:HOOK_VERSION" in errors[0]


def test_missing_base_ref_fails(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)

    errors = check_mod.check_hook_versions(repo, "refs/heads/does-not-exist")
    assert len(errors) == 1
    assert "unable to resolve base git ref" in errors[0]


def test_unmapped_versioned_hook_fails(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "usage_hooks" / "usage_unregistered.py").write_text(
        '__version__ = "1.0"\n',
        encoding="utf-8",
    )

    errors = check_mod.check_hook_versions(repo, "HEAD")
    assert len(errors) == 1
    assert "missing from HOOK_VERSION_CONSTANTS" in errors[0]


def test_unversioned_hook_change_is_ignored(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    agy = repo / "usage_hooks" / "usage_statusline_agy.py"
    agy.write_text("def render() -> int:\n    return 1\n", encoding="utf-8")
    _commit_all(repo, "add unversioned hook")
    agy.write_text("def render() -> int:\n    return 2\n", encoding="utf-8")

    assert check_mod.check_hook_versions(repo, "HEAD") == []


@pytest.mark.parametrize("bad_ref", ["HEAD", "missing-ref"])
def test_cli_exit_codes(tmp_path: Path, bad_ref: str) -> None:
    repo = _init_repo(tmp_path)
    if bad_ref == "HEAD":
        _write_hook_and_installer(repo, body="def render() -> int:\n    return 2\n")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--base", bad_ref],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 1
    assert "FAIL: hook version check failed" in proc.stderr
