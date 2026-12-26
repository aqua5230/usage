# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Generate and open a report in a short-lived process."""

from __future__ import annotations

import argparse
import sys
from contextlib import suppress
from typing import Any, cast

from adapters.registry import detect_agents
from analyzer.reporter import build_report_data
from loaders import agy_loader, codex_loader, codex_reset_credits, history_loader
from ui.html_report import save_and_open

# A probe normally takes about a second; offline, open the report with the last reading.
_CODEX_QUOTA_TIMEOUT_SECONDS = 5


def main(argv: list[str]) -> int:
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                cast(Any, stream).reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--period", required=True)
    parser.add_argument("--default-range")
    parser.add_argument("--language")
    parser.add_argument("--panel")
    args = parser.parse_args(argv)
    # The app may have asked up to 30 minutes ago, and a saved report never updates itself.
    with suppress(Exception):
        codex_reset_credits.load(force=True, timeout=_CODEX_QUOTA_TIMEOUT_SECONDS)
    try:
        data = build_report_data(detect_agents(), args.period)
        options = {"language": args.language}
        if args.default_range is not None:
            options["default_range"] = args.default_range
        if args.panel is not None:
            options["panel"] = args.panel
        saved = save_and_open(data, **options)
        print(saved)
        # The loaders save at most every few minutes, so this process would exit with most
        # of what it just parsed unsaved, and the next report would parse it all again.
        for loader in (history_loader, codex_loader, agy_loader):
            loader.flush_caches_on_terminate()
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0
