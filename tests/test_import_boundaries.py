# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_isolated(code: str, home: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_menubar_state_imports_without_pyobjc(tmp_path: Path) -> None:
    code = (
        "import sys\n"
        "before = set(sys.modules)\n"
        "import menubar.state\n"
        "loaded = sorted(m for m in set(sys.modules) - before if m.partition('.')[0] in "
        "{'objc', 'AppKit', 'Foundation', 'WebKit', 'panels'} or m == 'menubar.agy')\n"
        "assert not loaded, loaded\n"
    )
    result = _run_isolated(code, tmp_path)

    assert result.returncode == 0, result.stderr


def test_setup_hook_never_imports_session_hooks(tmp_path: Path) -> None:
    tree = ast.parse((PROJECT_ROOT / "installer" / "setup_hook.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name != "installer.session_hooks" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            assert module not in {"installer.session_hooks", ".session_hooks"}
            if module in {"installer", "."}:
                assert all(alias.name != "session_hooks" for alias in node.names)

    code = (
        "import sys\n"
        "import installer.setup_hook\n"
        "assert 'installer.session_hooks' not in sys.modules\n"
    )
    result = _run_isolated(code, tmp_path)

    assert result.returncode == 0, result.stderr
