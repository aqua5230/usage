#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Update a real Windows bundle in a temporary folder, then make an update fail.

The unit tests move fake bundles around, so nothing else runs the packaged helper,
the restart or the health report. The download is replaced by the local bundle;
everything after it is the shipped code.

It launches usage with the current user's settings, so run it on CI, not at home.
Usage: python scripts/check_self_update.py dist/usage-windows
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from updates import self_update  # noqa: E402
from updates.checker import ReleaseInfo  # noqa: E402
from usage_common.app_version import current_version  # noqa: E402

OLD_VERSION = "0.0.1"
MARKER = "old-version.txt"


def _status() -> str:
    try:
        return str(json.loads(self_update.STATE_PATH.read_text(encoding="utf-8")).get("status"))
    except (OSError, ValueError):
        return ""  # The file is being replaced.


def _wait_for(wanted: set[str], timeout: float) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (status := _status()) in wanted:
            return status
        time.sleep(0.25)
    raise SystemExit(f"Update status is {_status()!r}, expected one of {sorted(wanted)}")


def _stop_installed(target: Path) -> int:
    script = (
        "$p = Get-Process usage -ErrorAction SilentlyContinue | "
        f"Where-Object Path -eq '{target / 'usage.exe'}'; $p | Stop-Process -Force; @($p).Count"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return int(result.stdout.strip() or 0)


def _start_update(target: Path, archive: Path, version: str) -> None:
    """Stage and hand off from a process that exits, like the running app does."""
    subprocess.run(
        [sys.executable, __file__, "--hand-off", str(target), str(archive), version], check=True
    )


def _hand_off(target: Path, archive: Path, version: str) -> None:
    def local_download(url: str, destination: Path, limit: int) -> str:
        source = archive if url.endswith(".zip") else archive.with_name(archive.name + ".sha256")
        if source.stat().st_size > limit:
            raise SystemExit(f"{source.name} is over the download limit")
        shutil.copyfile(source, destination)
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    self_update._download = local_download
    job, _ = self_update.stage_update(
        target, OLD_VERSION, ReleaseInfo(version, "", ""), manual=True, platform=sys.platform
    )
    if job is None or not self_update.handoff(job, sys.platform):
        raise SystemExit("Could not stage or hand off the update")


def main() -> int:
    if sys.platform != "win32" or os.environ.get("CI") != "true":
        raise SystemExit("Run this on the Windows CI job")
    if sys.argv[1] == "--hand-off":
        _hand_off(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
        return 0

    version = current_version()
    root = Path(tempfile.mkdtemp(prefix="usage-self-update-")).resolve()
    archive = root / "usage-windows.zip"
    shutil.make_archive(
        str(archive.with_suffix("")), "zip", Path(sys.argv[1]).parent, "usage-windows"
    )
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(f"{digest}  {archive.name}", "ascii")

    target = root / "app" / "usage-windows"
    shutil.copytree(sys.argv[1], target)
    (target / MARKER).write_text("old", encoding="ascii")

    _start_update(target, archive, version)
    _wait_for({"applying"}, 60)
    # Kill the new copy before it can report back: the old one has to return.
    deadline = time.monotonic() + 60
    while not _stop_installed(target):
        if time.monotonic() >= deadline:
            raise SystemExit("The new version never started")
    _wait_for({"failed"}, 60)
    if not (target / MARKER).is_file():
        raise SystemExit("The failed update did not restore the old version")
    print("rollback: ok")
    time.sleep(3)
    _stop_installed(target)

    _start_update(target, archive, version)
    _wait_for({"applying"}, 60)
    _wait_for({"healthy"}, 100)
    if (target / MARKER).exists() or not _stop_installed(target):
        raise SystemExit("The new version did not replace the old one and stay running")
    print("update: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
