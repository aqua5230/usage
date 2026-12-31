# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Apply a language picked from the menu without restarting the app."""

from __future__ import annotations

from typing import Any

from usage_common.usage_lang import detect_lang, language_override, save_lang


def apply_choice(app: Any, choice: str) -> None:
    """Save ``choice`` ("auto" follows the system) and re-render in that language."""
    if language_override() is not None:
        return
    save_lang(None if choice == "auto" else choice)
    app.language = detect_lang()
    from installer.session_hooks import refresh_resume_sidecar, refresh_terse_sidecar

    refresh_terse_sidecar()
    refresh_resume_sidecar()
    app.latest_state.language = app.language
    app._inject_web_language(app.language)
    from menubar.football import refresh_basketball_scores

    refresh_basketball_scores(app)
    # Rows carry pre-rendered text, so rebuild the state in the new language.
    app._refresh(queue_if_busy=True)
