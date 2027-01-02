# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import importlib
import tomllib
from pathlib import Path
from typing import Any

from setuptools import setup  # type: ignore[import-untyped]
from setuptools.dist import Distribution  # type: ignore[import-untyped]

APP = ["main.py"]


def _version() -> str:
    pyproject = Path(__file__).with_name("pyproject.toml")
    with pyproject.open("rb") as file:
        data = tomllib.load(file)
    return str(data["project"]["version"])


class Py2AppDistribution(Distribution):  # type: ignore[misc]
    def __init__(self, attrs: dict[str, object] | None = None) -> None:
        super().__init__(attrs)
        self.install_requires: list[str] = []

    def finalize_options(self) -> None:
        super().finalize_options()
        self.install_requires = []


def _py2app_command() -> type[Any]:
    py2app_module: Any = importlib.import_module("py2app.build_app")
    py2app_base = py2app_module.py2app

    class Py2AppCommand(py2app_base):  # type: ignore[misc, valid-type]
        def finalize_options(self) -> None:
            self.distribution.install_requires = []
            super().finalize_options()

    return Py2AppCommand


if __name__ == "__main__":
    version = _version()
    OPTIONS = {
        "argv_emulation": False,
        "iconfile": "assets/usage.icns",
        "resources": [
            "assets/claude.webp",
            "assets/claude_color_menubar.png",
            "assets/codex.webp",
            "assets/codex_color_menubar.png",
            "assets/agy_color_menubar.png",
            "assets/claude_mono_menubar.png",
            "assets/codex_mono_menubar.png",
            "assets/agy_mono_menubar.png",
            "assets/grok_mono_menubar.png",
            "assets/muse_mono_menubar.png",
            "assets/usage_uhoh.wav",
            "assets/critters",
            "assets/panels",
            "assets/fonts",
            "assets/share",
            "assets/report-art",
            "i18n.json",
            "claude_pane",
            "pyproject.toml",
            "usage_hooks/usage_statusline.py",
            "usage_hooks/usage_statusline_agy.py",
            "usage_hooks/usage_statusline_grok.py",
            "usage_hooks/usage_statusline_codex.py",
            "usage_hooks/usage_statusline_forwarder.py",
            "usage_hooks/usage_session_resume.py",
            "usage_hooks/usage_terse_mode.py",
            "usage_hooks/usage_terse_reminder.py",
            "usage_hooks/usage_quota_aware.py",
        ],
        "includes": [
            "AppKit",
            "Foundation",
            "Quartz",
            "WebKit",
            "UserNotifications",
            "objc",
            "PyObjCTools.AppHelper",
        ],
        "packages": [
            "WebKit",
            "UserNotifications",
            # Unzipped to Resources/lib/python3.13/ instead of python313.zip so the
            # report pipeline never loads through zipimport — that is where a
            # corrupted local file header surfaces as "bad local file header".
            "adapters",
            "analyzer",
            "installer",
            "loaders",
            "menubar",
            "quota",
            # rich loads its per-version Unicode width tables through
            # import_module() at render time, which py2app's static graph can't
            # see — as "includes" the app shipped rich/_unicode_data/ with the
            # tables missing and --tui crashed on the first table it drew.
            "rich",
            "tui",
            "ui",
            "updates",
            "usage_app",
            "usage_common",
            "wintray",
        ],
        "excludes": [
            # Test suites and build tooling that py2app's module graph drags in
            # but the shipped app never runs. Keeping them out shrinks
            # python313.zip (was ~1665 entries: 426 CPython test, 69 _pytest)
            # and cuts the surface for a corrupt zip entry.
            "test",
            "tests",
            "pytest",
            "_pytest",
            "py2app",
            "modulegraph",
            "altgraph",
            "macholib",
            "pip",
            "wheel",
            "mypy",
            "ruff",
        ],
        "plist": {
            "CFBundleIdentifier": "com.lollapalooza.usage",
            "CFBundleName": "usage",
            "CFBundleDisplayName": "usage",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "LSUIElement": True,
            # Declares the UI languages so macOS lists usage under System Settings >
            # Language & Region > Applications and NSLocale honours the per-app choice.
            "CFBundleLocalizations": ["en", "zh-Hant", "zh-Hans", "ja", "ko"],
            "LSMinimumSystemVersion": "12.0",
            "NSHumanReadableCopyright": (
                "Copyright © 2025-2026 lollapalooza. Licensed under AGPL-3.0-only."
            ),
        },
    }

    setup(
        app=APP,
        cmdclass={"py2app": _py2app_command()},
        distclass=Py2AppDistribution,
        options={"py2app": OPTIONS},
        setup_requires=["py2app"],
        install_requires=[],
    )
