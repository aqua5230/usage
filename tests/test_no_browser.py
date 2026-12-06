# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from usage_common import no_browser

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX shims")


@pytest.fixture
def shim_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "no-browser"
    monkeypatch.setattr(no_browser, "NO_BROWSER_DIR", directory)
    return directory


def test_shims_come_first_on_path_and_cli_dir_stays_available(shim_dir: Path) -> None:
    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})
    assert env["PATH"].split(os.pathsep) == [str(shim_dir), "/opt/agy/bin", "/usr/bin"]
    assert stat.S_IMODE(shim_dir.stat().st_mode) == 0o700
    for name in ("open", "xdg-open"):
        assert os.access(shim_dir / name, os.X_OK)


def test_shim_fails_instead_of_opening_anything(shim_dir: Path) -> None:
    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin:/bin"})
    result = subprocess.run(
        ["open", "https://example.invalid/login"], env=env, check=False, capture_output=True
    )
    assert result.returncode == 1


def test_stale_shim_is_rewritten(shim_dir: Path) -> None:
    shim_dir.mkdir()
    (shim_dir / "open").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})
    assert (shim_dir / "open").read_text(encoding="utf-8") == no_browser._SCRIPT


def test_non_utf8_shim_is_rewritten(shim_dir: Path) -> None:
    shim_dir.mkdir()
    shim = shim_dir / "open"
    shim.write_bytes(b"\xff")
    shim.chmod(0o755)

    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})

    assert env["PATH"].split(os.pathsep)[0] == str(shim_dir)
    assert shim.read_bytes() == no_browser._SCRIPT.encode("utf-8")


@pytest.mark.parametrize("name", ["open", "xdg-open"])
@pytest.mark.parametrize("target_exists", [True, False])
def test_symlink_shim_is_replaced_without_touching_target(
    shim_dir: Path, tmp_path: Path, name: str, target_exists: bool
) -> None:
    shim_dir.mkdir()
    target = tmp_path / "target"
    if target_exists:
        target.write_bytes(b"original")
        target.chmod(0o600)
    shim = shim_dir / name
    shim.symlink_to(target)

    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})

    if target_exists:
        assert target.read_bytes() == b"original"
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    else:
        assert not target.exists()
    assert env["PATH"].split(os.pathsep)[0] == str(shim_dir)
    assert stat.S_ISREG(shim.lstat().st_mode)
    assert shim.read_bytes() == no_browser._SCRIPT.encode("utf-8")


def test_unwritable_directory_falls_back_to_plain_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(no_browser, "NO_BROWSER_DIR", blocker / "sub")
    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})
    assert env["PATH"] == "/opt/agy/bin" + os.pathsep + "/usr/bin"
