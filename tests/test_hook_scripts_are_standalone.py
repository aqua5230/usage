# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_IMPORT_ROOTS = {
    "analyzer",
    "installer",
    "loaders",
    "menubar",
    "panels",
    "quota",
    "ui",
    "usage_common",
}
HOOKS_DIR = Path(__file__).resolve().parents[1] / "usage_hooks"
HOOK_SCRIPTS = sorted(path.name for path in HOOKS_DIR.glob("*.py") if path.name != "__init__.py")
# Stdlib modules added after Python 3.9, which macOS /usr/bin/python3 still is.
NOT_IN_PY39 = {"tomllib"}
SYSTEM_PYTHON = Path("/usr/bin/python3")


def _parse_hook(script_name: str) -> ast.Module:
    return ast.parse((HOOKS_DIR / script_name).read_text(encoding="utf-8"), feature_version=(3, 9))


def _imported_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.partition(".")[0])
    return roots


@pytest.mark.parametrize("script_name", HOOK_SCRIPTS)
def test_copied_hook_scripts_have_no_project_imports(script_name: str) -> None:
    tree = ast.parse((HOOKS_DIR / script_name).read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported_roots.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.partition(".")[0])

    assert imported_roots.isdisjoint(PROJECT_IMPORT_ROOTS)


@pytest.mark.parametrize("script_name", HOOK_SCRIPTS)
def test_hook_scripts_import_only_python39_stdlib(script_name: str) -> None:
    roots = _imported_roots(_parse_hook(script_name)) - {"__future__"}

    assert roots <= set(sys.stdlib_module_names) - NOT_IN_PY39


@pytest.mark.parametrize("script_name", HOOK_SCRIPTS)
def test_hook_scripts_use_timezone_utc_not_datetime_utc(script_name: str) -> None:
    tree = _parse_hook(script_name)
    module_names = {"datetime"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            module_names.update(
                alias.asname for alias in node.names if alias.name == "datetime" and alias.asname
            )
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "datetime":
            assert all(alias.name not in {"UTC", "*"} for alias in node.names), "use timezone.utc"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            assert not (node.value.id in module_names and node.attr == "UTC"), "use timezone.utc"


def _system_python_is_39() -> bool:
    if not SYSTEM_PYTHON.exists():
        return False
    result = subprocess.run(
        [str(SYSTEM_PYTHON), "-c", "import sys; print(sys.version_info[:2] == (3, 9))"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip() == "True"


@pytest.mark.skipif(not _system_python_is_39(), reason="needs macOS /usr/bin/python3 3.9")
@pytest.mark.parametrize("script_name", HOOK_SCRIPTS)
def test_hook_scripts_load_alone_under_system_python39(script_name: str, tmp_path: Path) -> None:
    script = shutil.copy(HOOKS_DIR / script_name, tmp_path / script_name)
    loader = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('hook_under_test', sys.argv[1])\n"
        "spec.loader.exec_module(importlib.util.module_from_spec(spec))\n"
    )
    result = subprocess.run(
        [str(SYSTEM_PYTHON), "-I", "-c", loader, str(script)],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PATH": os.environ.get("PATH", "")},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert result.returncode == 0, result.stderr
