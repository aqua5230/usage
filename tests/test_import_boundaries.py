# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_menubar_state_imports_without_pyobjc() -> None:
    code = (
        "import sys, menubar.state\n"
        "loaded = sorted(m for m in sys.modules if m.partition('.')[0] in "
        "{'objc', 'AppKit', 'Foundation', 'WebKit', 'panels'} or m == 'menubar.agy')\n"
        "print(','.join(loaded))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == ""


def test_setup_hook_never_imports_session_hooks() -> None:
    tree = ast.parse((PROJECT_ROOT / "installer" / "setup_hook.py").read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imported.add(module)
            imported.update(f"{module}.{alias.name}" for alias in node.names)

    assert not any(name.endswith("session_hooks") for name in imported)
