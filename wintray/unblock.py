# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Clear the downloaded-file mark from the bundle's DLLs before .NET loads them.

Explorer's Extract All copies a downloaded zip's Mark of the Web (the
Zone.Identifier stream) onto every file it unpacks. .NET Framework then refuses
to load pythonnet's Python.Runtime.dll and WebView2's managed DLLs from those
files, so the tray icon appears but the panel never opens. Only the frozen
build ships these DLLs, under the bundle's _internal folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ZONE_STREAM = ":Zone.Identifier"


def unblock_bundled_dlls() -> int:
    """Remove Zone.Identifier from every DLL in the bundle; return how many."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return 0
    root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    # Every file of an Extract All'd bundle carries the mark, so one DLL that
    # always ships tells whether the walk over the rest is needed.
    probe = root / "pythonnet" / "runtime" / "Python.Runtime.dll"
    if not os.path.exists(f"{probe}{ZONE_STREAM}"):
        return 0
    cleared = 0
    for dll in root.rglob("*.dll"):
        try:
            os.remove(f"{dll}{ZONE_STREAM}")
        except OSError:
            continue
        cleared += 1
    return cleared
