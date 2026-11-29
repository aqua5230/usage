# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Keep background CLI runs from opening a browser sign-in page."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from usage_common.cli_lookup import cli_env

NO_BROWSER_DIR = Path(os.path.expanduser("~/.usage/no-browser"))
# The CLI launches the browser through whichever of these it finds on PATH.
_OPENERS = ("open", "xdg-open")
_SCRIPT = "#!/bin/sh\n# usage: background runs must never open a browser window.\nexit 1\n"


def _ensure_shims(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for name in _OPENERS:
            shim = directory / name
            if not shim.exists() or shim.read_text(encoding="utf-8") != _SCRIPT:
                shim.write_text(_SCRIPT, encoding="utf-8")
            shim.chmod(0o755)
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
