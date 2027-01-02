#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Fail CI when a modified usage_hooks script forgets to bump or sync its version."""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

VERSION_RE = re.compile(r"^\d+(?:\.\d+)*$")

# Every versioned hook in usage_hooks/ paired with the installer constant that
# triggers updates on the user's machine when bumped.
HOOK_VERSION_CONSTANTS: dict[str, tuple[str, str]] = {
    "usage_quota_aware.py": ("installer/session_hooks.py", "QUOTA_AWARE_HOOK_VERSION"),
    "usage_session_resume.py": ("installer/session_hooks.py", "RESUME_HOOK_VERSION"),
    "usage_statusline.py": ("installer/setup_hook.py", "HOOK_VERSION"),
    "usage_statusline_agy.py": ("installer/setup_hook.py", "AGY_HOOK_VERSION"),
    "usage_statusline_forwarder.py": ("installer/setup_hook.py", "FORWARDER_VERSION"),
    "usage_terse_mode.py": ("installer/session_hooks.py", "TERSE_HOOK_VERSION"),
    "usage_terse_reminder.py": ("installer/session_hooks.py", "TERSE_REMINDER_HOOK_VERSION"),
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Verify that AST-modified hook scripts under usage_hooks/ bump __version__ "
            "and stay synchronized with their installer/ version constants."
        )
    )
    parser.add_argument(
        "--base",
        required=True,
        help="Base git ref to compare workspace hook scripts against.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Repository root to inspect (default: current working directory).",
    )
    return parser.parse_args(argv)


def parse_version(version: str, label: str) -> tuple[int, ...]:
    if not VERSION_RE.fullmatch(version):
        raise ValueError(
            f"{label}: invalid version {version!r}; use dot-separated integers like '1.2'"
        )
    return tuple(int(part) for part in version.split("."))


def extract_string_constant(source: str, name: str, label: str) -> str | None:
    try:
        tree = ast.parse(source, filename=label)
    except SyntaxError as exc:
        raise ValueError(f"{label}: failed to parse Python source: {exc}") from exc

    found: str | None = None
    for node in tree.body:
        value_node: ast.expr | None = None
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                value_node = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
        ):
            value_node = node.value
        if value_node is None:
            continue
        if not isinstance(value_node, ast.Constant) or not isinstance(value_node.value, str):
            raise ValueError(f"{label}: {name} must be a string literal")
        found = value_node.value
    return found


def ast_signature(source: str, label: str) -> str:
    try:
        tree = ast.parse(source, filename=label)
    except SyntaxError as exc:
        raise ValueError(f"{label}: failed to parse Python source: {exc}") from exc
    return ast.dump(tree)


def resolve_base_commit(root: Path, base: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise ValueError(
            f"unable to resolve base git ref {base!r}; "
            f"fetch the target branch or pass a valid --base ref"
        )
    return result.stdout.strip()


def list_base_hook_files(root: Path, base_commit: str) -> set[str]:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-tree",
            "-r",
            "-z",
            "--name-only",
            base_commit,
            "--",
            "usage_hooks",
        ],
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"unable to list usage_hooks/ at base {base_commit[:12]}: {detail}")
    raw = result.stdout.decode("utf-8", errors="replace")
    return {entry for entry in raw.split("\0") if entry}


def read_base_file(root: Path, base_commit: str, rel_path: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"{base_commit}:{rel_path}"],
        capture_output=True,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"unable to read {rel_path} at base {base_commit[:12]}: {detail}")
    return result.stdout.decode("utf-8")


def _check_installer_constant(
    root: Path,
    rel_path: str,
    hook_name: str,
    current_version: str,
) -> str | None:
    mapping = HOOK_VERSION_CONSTANTS.get(hook_name)
    if mapping is None:
        return (
            f"{rel_path}: defines __version__ = {current_version!r} but is missing from "
            f"HOOK_VERSION_CONSTANTS in scripts/check_hook_versions.py"
        )
    installer_relpath, const_name = mapping
    installer_path = root / installer_relpath
    if not installer_path.is_file():
        return (
            f"{rel_path}: expected {const_name} in {installer_relpath}, "
            f"but {installer_relpath} does not exist"
        )
    installer_source = installer_path.read_text(encoding="utf-8")
    installer_version = extract_string_constant(installer_source, const_name, installer_relpath)
    if installer_version is None:
        return (
            f"{rel_path}: expected {const_name} in {installer_relpath}, but it was not defined; "
            f"define {const_name} = {current_version!r}"
        )
    if current_version != installer_version:
        return (
            f"{rel_path}: __version__ ({current_version}) does not match "
            f"{installer_relpath}:{const_name} ({installer_version}); update both to match"
        )
    return None


def check_hook_versions(root: Path, base: str) -> list[str]:
    hooks_dir = root / "usage_hooks"
    if not hooks_dir.is_dir():
        return [f"{hooks_dir}: usage_hooks directory not found"]

    try:
        base_commit = resolve_base_commit(root, base)
        base_files = list_base_hook_files(root, base_commit)
    except ValueError as exc:
        return [str(exc)]

    errors: list[str] = []
    for hook_path in sorted(hooks_dir.glob("*.py")):
        rel_path = f"usage_hooks/{hook_path.name}"
        try:
            current_source = hook_path.read_text(encoding="utf-8")
            current_version = extract_string_constant(current_source, "__version__", rel_path)
            if current_version is not None:
                current_tuple = parse_version(current_version, rel_path)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(str(exc))
            continue

        if rel_path in base_files:
            try:
                base_source = read_base_file(root, base_commit, rel_path)
                base_label = f"{base}:{rel_path}"
                base_version = extract_string_constant(base_source, "__version__", base_label)
            except (UnicodeDecodeError, ValueError) as exc:
                errors.append(str(exc))
                continue

            if current_version is None:
                if base_version is not None:
                    errors.append(
                        f"{rel_path}: __version__ was removed (was {base_version} in {base}); "
                        f"restore __version__ so installed copies stay updateable"
                    )
                continue

            if base_version is not None:
                try:
                    base_tuple = parse_version(base_version, base_label)
                    current_ast = ast_signature(current_source, rel_path)
                    base_ast = ast_signature(base_source, base_label)
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if current_ast != base_ast and current_tuple <= base_tuple:
                    errors.append(
                        f"{rel_path}: code changed relative to {base} without bumping "
                        f"__version__ ({base_version} -> {current_version}); bump __version__ "
                        f"and its installer/ constant"
                    )
        elif current_version is None:
            continue

        try:
            constant_error = _check_installer_constant(
                root, rel_path, hook_path.name, current_version
            )
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            errors.append(str(exc))
            continue
        if constant_error is not None:
            errors.append(constant_error)

    return errors


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    errors = check_hook_versions(args.root.resolve(), args.base)
    if errors:
        print("FAIL: hook version check failed", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(f"PASS: hook version check passed against {args.base}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
