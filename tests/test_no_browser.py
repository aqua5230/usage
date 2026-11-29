# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import os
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


def test_unwritable_directory_falls_back_to_plain_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(no_browser, "NO_BROWSER_DIR", blocker / "sub")
    env = no_browser.no_browser_cli_env("/opt/agy/bin/agy", {"PATH": "/usr/bin"})
    assert env["PATH"] == "/opt/agy/bin" + os.pathsep + "/usr/bin"
