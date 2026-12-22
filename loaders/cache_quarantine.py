# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Best-effort quarantine for corrupt disk cache files."""

from __future__ import annotations

import errno
import logging
import os
import shutil
import time
from pathlib import Path

logger = logging.getLogger(__name__)

QUARANTINE_DIR = Path.home() / ".usage" / "quarantine"
_MAX_FILE_SIZE = 5 * 1024 * 1024
_MAX_BACKUPS = 10


def _matches_bytes(path: Path, expected_bytes: bytes) -> bool:
    with path.open("rb") as file:
        return file.read(len(expected_bytes) + 1) == expected_bytes


def remove_if_unchanged(path: Path, expected_bytes: bytes) -> None:
    """Drop a corrupt cache that quarantine left behind, but never a newer one."""
    try:
        if _matches_bytes(path, expected_bytes):
            path.unlink()
    except OSError:
        pass


def quarantine(path: Path, reason: str, *, expected_bytes: bytes | None = None) -> None:
    """Best-effort move of a corrupt cache file into the quarantine directory."""
    try:
        if path.stat().st_size > _MAX_FILE_SIZE:
            return

        quarantine_dir = QUARANTINE_DIR
        quarantine_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        timestamp_ms = time.time_ns() // 1_000_000
        backup_path = quarantine_dir / f"{path.name}.{timestamp_ms}.bak"
        if expected_bytes is not None and not _matches_bytes(path, expected_bytes):
            return
        try:
            os.replace(path, backup_path)
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
            if expected_bytes is not None and not _matches_bytes(path, expected_bytes):
                return
            shutil.copy2(path, backup_path)
            if expected_bytes is not None and not _matches_bytes(backup_path, expected_bytes):
                backup_path.unlink()
                return
            if expected_bytes is None or _matches_bytes(path, expected_bytes):
                path.unlink()

        backups = sorted(
            quarantine_dir.glob("*.bak"), key=lambda candidate: candidate.stat().st_mtime
        )
        for backup in backups[:-_MAX_BACKUPS]:
            backup.unlink()
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("failed to quarantine cache file %s (%s): %s", path, reason, exc)
