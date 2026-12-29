# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ast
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
    for node in ast.walk(_parse_hook(script_name)):
        if isinstance(node, ast.ImportFrom) and node.module == "datetime":
            assert all(alias.name != "UTC" for alias in node.names), "use timezone.utc"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            assert (node.value.id, node.attr) != ("datetime", "UTC"), "use timezone.utc"
