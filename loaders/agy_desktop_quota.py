# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Read quota from the running Antigravity desktop app's local service."""

from __future__ import annotations

import http.client
import json
import os
import stat
import sys
from collections.abc import Iterator
from contextlib import closing, suppress
from pathlib import Path

DAEMON_DIR = Path(os.path.expanduser("~/.gemini/antigravity/daemon"))
_QUOTA_PATH = "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
_MAX_DISCOVERY_BYTES = 16 * 1024
_MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def _hub_files() -> Iterator[tuple[int, Path]]:
    try:
        for path in DAEMON_DIR.glob("hub_*.json"):
            try:
                metadata = path.lstat()
            except OSError:
                continue
            if stat.S_ISREG(metadata.st_mode):
                yield metadata.st_mtime_ns, path
    except OSError:
        return


def _read_hub(path: Path) -> tuple[int, str] | None:
    try:
        # Check the opened file as the desktop app can replace discovery files.
        flags = os.O_RDONLY
        if sys.platform != "win32":
            flags |= os.O_NOFOLLOW | os.O_NONBLOCK
        with open(path, "rb", opener=lambda name, _: os.open(name, flags)) as handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _MAX_DISCOVERY_BYTES:
                return None
            if sys.platform != "win32" and (
                metadata.st_uid != os.getuid() or metadata.st_mode & 0o077
            ):
                return None
            data = json.loads(handle.read(_MAX_DISCOVERY_BYTES))
        if not isinstance(data, dict) or data.get("subclientType") != "hub":
            return None
        port = data.get("httpPort")
        token = data.get("csrfToken")
        if (
            type(port) is not int
            or not 1 <= port <= 65535
            or not isinstance(token, str)
            or not token
        ):
            return None
        if sys.platform != "win32":
            pid = data.get("pid")
            if type(pid) is not int or pid <= 0:
                return None
            # EPERM means the process exists but this process cannot signal it.
            with suppress(PermissionError):
                os.kill(pid, 0)
        return port, token
    except (OSError, ValueError, OverflowError, RecursionError):
        return None


def available() -> bool:
    """Whether the desktop app has run here; its cached quota stays visible while it is closed."""
    return DAEMON_DIR.is_dir()


def _fetch_hub_quota(port: int, token: str, timeout: float) -> object | None:
    try:
        with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)) as conn:
            conn.request(
                "POST",
                _QUOTA_PATH,
                body=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "Connect-Protocol-Version": "1",
                    "x-codeium-csrf-token": token,
                },
            )
            with conn.getresponse() as response:
                if response.status != 200:
                    return None
                body = response.read(_MAX_RESPONSE_BYTES)
                if len(body) == _MAX_RESPONSE_BYTES and not response.isclosed():
                    return None
                payload: object = json.loads(body)
                return payload
    except (OSError, http.client.HTTPException, ValueError, OverflowError, RecursionError):
        # Header validation errors can include the token.
        return None


def fetch_quota(timeout: float) -> object | None:
    return next(iter_quota_responses(timeout), None)


def iter_quota_responses(timeout: float) -> Iterator[object]:
    """Try the most recently updated desktop hubs first."""
    if timeout <= 0:
        return
    for _, path in sorted(_hub_files(), reverse=True):
        hub = _read_hub(path)
        if hub is not None and (quota := _fetch_hub_quota(*hub, min(timeout, 3))) is not None:
            yield quota
