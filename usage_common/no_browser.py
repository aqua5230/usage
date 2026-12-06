# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Keep background CLI runs from opening a browser sign-in page."""

from __future__ import annotations

import os
import stat
import sys
import tempfile
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from usage_common.cli_lookup import cli_env

NO_BROWSER_DIR = Path(os.path.expanduser("~/.usage/no-browser"))
# The CLI launches the browser through whichever of these it finds on PATH.
_OPENERS = ("open", "xdg-open")
_SCRIPT = "#!/bin/sh\n# usage: background runs must never open a browser window.\nexit 1\n"


def _ensure_shims(directory: Path) -> bool:
    script = _SCRIPT.encode("utf-8")
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in _OPENERS:
            shim = directory / name
            with suppress(FileNotFoundError):
                mode = shim.lstat().st_mode
                if (
                    stat.S_ISREG(mode)
                    and stat.S_IMODE(mode) == 0o755
                    and shim.read_bytes() == script
                ):
                    continue
            fd, temporary = tempfile.mkstemp(dir=directory, suffix=".tmp")
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(script)
                    os.chmod(handle.fileno(), 0o755)
                os.replace(temporary, shim)
            except OSError:
                with suppress(OSError):
                    os.unlink(temporary)
                raise
    except OSError:
        return False
    return True


def no_browser_cli_env(executable: str, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return ``cli_env`` with a no-op ``open`` / ``xdg-open`` first on PATH.

    A background probe runs while nobody is looking, often right after a sleep wake
    when a token refresh fails on a flaky network. The CLI then falls back to an
    interactive sign-in and opens a browser tab. With the shims it only prints the
    URL and exits non-zero, which the callers already treat as "signed out". Signing
    in stays something the user does from their own terminal, whose PATH is untouched.
    """
    env = cli_env(executable, base)
    if sys.platform != "win32" and _ensure_shims(NO_BROWSER_DIR):
        path = env.get("PATH", "")
        env["PATH"] = str(NO_BROWSER_DIR) + (os.pathsep + path if path else "")
    return env
