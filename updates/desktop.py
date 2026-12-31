# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Coordinate background updates with the two desktop event loops."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from menubar.prefs import _auto_update_enabled
from updates import self_update, whats_new
from updates.checker import ReleaseInfo
from usage_app import maintenance
from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

type Schedule = Callable[[float, Callable[[], None]], None]

logger = logging.getLogger(__name__)


def enable_auto_update() -> None:
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        prefs["auto_update"] = True
        _save_preferences(prefs)
        if not _auto_update_enabled():
            raise OSError("Could not persist automatic updates preference")


def prepare(
    target: Path,
    current: str,
    release: ReleaseInfo,
    *,
    manual: bool,
    schedule: Schedule,
    busy: Callable[[], bool],
    quit_app: Callable[[], None],
    show_failure: Callable[[], None] | None = None,
) -> bool:
    if not manual and not _auto_update_enabled():
        return False
    job, retry = self_update.stage_update(
        target, current, release, manual=manual, platform=sys.platform
    )
    if job is None:
        if manual and show_failure is not None:
            schedule(0, show_failure)
        return retry

    def attempt() -> None:
        if not manual and not _auto_update_enabled():
            self_update.discard(job)
            return
        if (not manual and busy()) or not maintenance.pause_for_update():
            schedule(1 if manual else 60, attempt)
            return
        try:
            if manual:
                with PREFERENCES_LOCK:
                    prefs = _load_preferences()
                    prefs["interactive_update_token"] = job.token
                    _save_preferences(prefs)
                    if _load_preferences().get("interactive_update_token") != job.token:
                        raise OSError("Could not persist interactive update request")
            handed_off = self_update.handoff(job, sys.platform)
        except OSError:
            logger.warning("Could not save the update request", exc_info=True)
            self_update.discard(job)
            handed_off = False
        if handed_off:
            quit_app()
        else:
            maintenance.resume_after_update()
            if manual and show_failure is not None:
                show_failure()
            if manual:
                _forget_interactive_update(job.token)

    schedule(0, attempt)
    return False


def restart_job(version: str) -> self_update.Update | None:
    if sys.argv[1:2] == ["--update-restart"] and len(sys.argv) == 3:
        return self_update.startup_job(version, sys.argv[2])
    return None


@dataclass
class Startup:
    job: self_update.Update | None = None
    pending_notice: Callable[[], None] | None = None
    failure_url: str | None = None


def _forget_interactive_update(token: str) -> None:
    try:
        with PREFERENCES_LOCK:
            prefs = _load_preferences()
            if prefs.get("interactive_update_token") == token:
                del prefs["interactive_update_token"]
                _save_preferences(prefs)
    except OSError:
        logger.warning("Could not clear the update request", exc_info=True)


def _rollback_notice(target: Path, version: str) -> str | None:
    try:
        state = self_update._read_state()
        job_data = state.get("job")
        if state.get("status") != "failed" or not isinstance(job_data, dict):
            return None
        job = self_update.Update(**job_data)
        if (
            job.install == target
            and state.get("version") == job.version
            and version == job.old_version
            and _load_preferences().get("interactive_update_token") == job.token
        ):
            _forget_interactive_update(job.token)
            return self_update.release_page(job.version)
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Could not read the installed update outcome", exc_info=True)
    return None


def start(version: str, notice: Callable[[], None]) -> Startup:
    result = Startup()
    token: str | None
    if sys.argv[1:2] == ["--update-restart"]:
        result.job = restart_job(version)
        if result.job is None:
            return result
        target = result.job.install
        token = result.job.token
    else:
        recovered = self_update.recover_startup(version)
        installed = self_update.installed_bundle()
        if installed is None:
            notice()
            return result
        target = installed
        token = recovered.token if recovered is not None else None
        result.failure_url = _rollback_notice(target, version)
        threading.Thread(target=self_update.cleanup, args=(target,), daemon=True).start()

    marker = [str(target), version]
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        if token is not None and prefs.get("interactive_update_token") == token:
            if prefs.get("last_launched_version") != version:
                whats_new.record_version(version)
            if result.job is None:
                _forget_interactive_update(token)
            return result
        if prefs.get("last_launched_version") != version and (
            token is not None or prefs.get("pending_update_notes") == marker
        ):
            result.pending_notice = notice
            if prefs.get("pending_update_notes") != marker:
                prefs["pending_update_notes"] = marker
                try:
                    _save_preferences(prefs)
                except OSError:
                    logger.warning("Could not defer update notes across launches", exc_info=True)
            return result
    if result.job is None:
        notice()
    return result


def panel_opened(app: Any) -> None:
    startup: Startup | None = getattr(app, "_update_startup", None)
    if startup is not None and startup.pending_notice is not None:
        notice = startup.pending_notice
        startup.pending_notice = None
        notice()


def interface_ready(
    job: self_update.Update,
    schedule: Schedule,
    ready: Callable[[], bool],
) -> None:
    deadline = time.monotonic() + self_update.HEALTH_TIMEOUT

    def confirm() -> None:
        if not ready():
            if time.monotonic() < deadline:
                schedule(1, confirm)
        elif self_update.report_healthy(job):
            _forget_interactive_update(job.token)

    schedule(10, confirm)
