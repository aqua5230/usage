# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Discovery and streaming reads for Codex session logs."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from functools import cache
from io import BufferedReader
from pathlib import Path
from types import ModuleType
from typing import BinaryIO, cast

logger = logging.getLogger(__name__)


@cache
def _zstandard() -> ModuleType | None:
    try:
        import zstandard
    except ImportError:
        logger.warning("zstandard is unavailable; skipping compressed Codex session logs")
        return None
    return zstandard


def is_compressed_session_log(path: Path) -> bool:
    return path.name.endswith(".jsonl.zst")


def session_log_paths(root: Path, *, recursive: bool = True) -> Iterator[Path]:
    """Discover both formats in one walk, including pairs for file watchers."""
    glob = root.rglob if recursive else root.glob
    for path in glob("*.jsonl*"):
        if path.suffix == ".jsonl" or is_compressed_session_log(path):
            yield path


def preferred_session_logs(paths: Iterable[Path]) -> list[Path]:
    candidates = dict.fromkeys(paths)
    plain_names = {path.name for path in candidates if path.suffix == ".jsonl"}
    # The rollout name includes the thread ID, even when moved to the archive.
    return [
        path
        for path in candidates
        if not is_compressed_session_log(path)
        or (path.name.removesuffix(".zst") not in plain_names and _zstandard() is not None)
    ]


@contextmanager
def open_session_log(path: Path) -> Iterator[BinaryIO]:
    """Open a session as binary JSONL and present decoder errors as I/O errors."""
    with path.open("rb") as source:
        if not is_compressed_session_log(path):
            yield source
            return
        zstd = _zstandard()
        if zstd is None:
            raise OSError("zstandard is unavailable")
        try:
            decoder = zstd.ZstdDecompressor()
            with BufferedReader(decoder.stream_reader(source, read_across_frames=True)) as stream:
                yield cast(BinaryIO, stream)
        except zstd.ZstdError as exc:
            raise OSError(f"invalid Zstandard session: {exc}") from exc
