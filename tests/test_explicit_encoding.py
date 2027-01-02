# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Static checks for explicit UTF-8 encoding beyond Ruff PLW1514."""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_WORKFLOW_TEXT_IO_RE = re.compile(r"\b(read_text|write_text)\s*\(")
_EXPLICIT_ENCODING_RE = re.compile(r"\bencoding\s*=\s*(?!None\b)\S")


def _git_tracked_files(pattern: str) -> list[Path]:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", pattern],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    paths: list[Path] = []
    for rel in result.stdout.split("\0"):
        if not rel:
            continue
        candidate = REPO_ROOT / rel
        if candidate.is_file():
            paths.append(candidate)
    return sorted(paths)


def _tracked_python_files() -> list[Path]:
    files = set(_git_tracked_files("*.py"))
    self_path = Path(__file__).resolve()
    if self_path.is_file():
        files.add(self_path)
    return sorted(files)


def _is_truthy_constant(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value)


def _is_none_constant(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _extract_call_args(text: str, start: int, *, respect_quotes: bool = True) -> str:
    depth = 1
    in_quote: str | None = None
    escape = False
    idx = start
    length = len(text)
    while idx < length:
        ch = text[idx]
        if respect_quotes and in_quote is not None:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_quote:
                in_quote = None
        else:
            if respect_quotes and ch in ("'", '"'):
                in_quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return text[start:idx]
        idx += 1
    if respect_quotes:
        return _extract_call_args(text, start, respect_quotes=False)
    return text[start:]


def test_text_mode_calls_specify_encoding() -> None:
    violations: list[str] = []
    for path in _tracked_python_files():
        rel = path.relative_to(REPO_ROOT)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            text_kw = next(
                (
                    kw
                    for kw in node.keywords
                    if kw.arg in {"text", "universal_newlines"} and _is_truthy_constant(kw.value)
                ),
                None,
            )
            if text_kw is None:
                continue
            has_encoding = any(
                kw.arg == "encoding" and not _is_none_constant(kw.value) for kw in node.keywords
            )
            if not has_encoding:
                violations.append(
                    f"{rel}:{node.lineno}: call sets {text_kw.arg}={ast.unparse(text_kw.value)} "
                    "without encoding= (add encoding='utf-8')"
                )
    assert not violations, "Text-mode calls must specify explicit encoding:\n" + "\n".join(
        violations
    )


def test_usage_hooks_do_not_read_text_stdin() -> None:
    """Hooks may touch ``sys.stdin`` only as ``.buffer`` or inside ``_read_stdin_utf8``."""
    violations: list[str] = []
    for path in _git_tracked_files("usage_hooks/*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        allowed: set[ast.AST] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_read_stdin_utf8":
                allowed.update(ast.walk(node))
            elif isinstance(node, ast.Attribute) and node.attr == "buffer":
                allowed.add(node.value)
        violations += [
            f"{path.relative_to(REPO_ROOT)}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute)
            and ast.unparse(node) == "sys.stdin"
            and node not in allowed
        ]
    assert not violations, (
        "sys.stdin decodes with the locale encoding, which breaks non-ASCII paths on Windows; "
        "use _read_stdin_utf8() instead:\n" + "\n".join(violations)
    )


def test_workflow_files_specify_encoding() -> None:
    violations: list[str] = []
    for path in _git_tracked_files(".github/workflows/*.yml"):
        rel = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for match in _WORKFLOW_TEXT_IO_RE.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            if text[line_start : match.start()].lstrip().startswith("#"):
                continue
            lineno = text.count("\n", 0, match.start()) + 1
            args = _extract_call_args(text, match.end())
            if not _EXPLICIT_ENCODING_RE.search(args):
                violations.append(
                    f"{rel}:{lineno}: {match.group(1)}() in workflow without explicit encoding= "
                    "(add encoding='utf-8')"
                )
    assert not violations, (
        "Workflow Python snippets using read_text()/write_text() must specify encoding:\n"
        + "\n".join(violations)
    )
