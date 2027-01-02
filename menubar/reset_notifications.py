# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Collect reset notices on the refresh worker and deliver them on the UI thread."""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from loaders.cache_quarantine import quarantine
from loaders.codex_reset_credits import ResetCredits
from menubar.prefs import _quota_notifications_enabled
from menubar.state import _format_percent
from quota.early_reset import WeeklyWindow
from quota.notifications import channel_hide_pref_key
from usage_common.atomic_json import write_atomic_json
from usage_common.i18n import _t
from usage_common.prefs import _load_preferences

STATE_PATH = Path.home() / ".usage" / "reset_notification_state.json"
EXPIRY_WARNING_SECONDS = 3 * 24 * 3600
_SCHEMA_VERSION = 1
_state_lock = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EarlyResetNotice:
    window_key: str
    detected_at: float
    percent: float | None

    @property
    def channel(self) -> str:
        return self.window_key.partition(":")[0] + "_weekly"


@dataclass(frozen=True, slots=True)
class CreditExpiryNotice:
    credit_id: str
    expires_at: int
    count: int


type ResetNotice = EarlyResetNotice | CreditExpiryNotice
type _NoticeKey = str | tuple[str, float]
type DeliveryResult = Callable[[bool], None]
_in_flight: set[_NoticeKey] = set()
_unsaved_results: dict[_NoticeKey, tuple[ResetNotice, bool]] = {}


@dataclass(slots=True)
class ResetNoticeBatch:
    items: list[ResetNotice] = field(default_factory=list)
    windows_saved: bool = True

    def ready(self) -> list[ResetNotice]:
        if self.windows_saved:
            return self.items
        return [notice for notice in self.items if isinstance(notice, CreditExpiryNotice)]


@contextmanager
def ignore_errors(operation: str) -> Iterator[None]:
    try:
        yield
    except Exception:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("Reset notification %s failed", operation, exc_info=True)


def collect_early_reset(
    notices: ResetNoticeBatch,
    window_key: str,
    current: WeeklyWindow | None,
    percent: float | None,
    now: float,
    *,
    account: str | None,
    resets_at: float | None = None,
    live: bool = False,
) -> None:
    if (
        notices.windows_saved
        and current is not None
        and (event := current.active_event(now, account=account, resets_at=resets_at, live=live))
        is not None
        and event.kind == "early_reset"
    ):
        windows, _ = _load_sent()
        if event.detected_at not in windows.get(window_key, ()):
            notices.items.append(EarlyResetNotice(window_key, event.detected_at, percent))


def collect_credit_expiry(
    notices: ResetNoticeBatch, credits: ResetCredits | None, now: float
) -> None:
    if credits is None:
        return
    available = [credit for credit in credits.credits or () if credit.expires_at > now]
    expiring = [
        credit
        for credit in available
        if credit.id is not None and credit.expires_at - now <= EXPIRY_WARNING_SECONDS
    ]
    if not expiring:
        return
    _, sent = _load_sent()
    for credit in sorted(expiring, key=lambda credit: credit.expires_at):
        if credit.id is not None and credit.id not in sent:
            notices.items.append(CreditExpiryNotice(credit.id, credit.expires_at, len(available)))
            break


def _message(language: str, notice: ResetNotice) -> tuple[str, str]:
    if isinstance(notice, CreditExpiryNotice):
        expiry = datetime.fromtimestamp(notice.expires_at)
        date = _t(language, "weekly_note_month_day", month=expiry.month, day=expiry.day)
        return (
            _t(language, "notif_credit_expiring_title"),
            _t(language, "notif_credit_expiring_body", n=notice.count, date=date),
        )
    provider, _, group = notice.window_key.partition(":")
    if provider != "agy":
        group = ""
    tool = {"claude": "Claude", "codex": "Codex", "agy": "Antigravity"}[provider]
    scope = _t(language, "weekly_label")
    pct = (
        "--"
        if notice.percent is None
        else _t(language, "percent_used", value=_format_percent(notice.percent))
    )
    return (
        _t(language, "notif_early_reset_title"),
        _t(
            language,
            "notif_early_reset_body",
            tool=f"{tool} {group}".rstrip(),
            scope=scope,
            pct=pct,
        ),
    )


def _read_sent() -> tuple[dict[str, list[float]], list[str]] | str:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, []
    except (ValueError, RecursionError):
        return "invalid-json"
    if isinstance(data, dict):
        version = data.get("schema_version")
        if type(version) is not int or version != _SCHEMA_VERSION:
            return {}, []
        windows, credit_ids = data.get("windows"), data.get("credit_ids")
        if (
            isinstance(windows, dict)
            and all(
                isinstance(times, list)
                and all(type(at) in (int, float) and 0 < at <= 253402214399 for at in times)
                for times in windows.values()
            )
            and isinstance(credit_ids, list)
            and all(isinstance(credit_id, str) and credit_id for credit_id in credit_ids)
        ):
            return windows, credit_ids
    return "invalid-payload"


def _read_valid_sent() -> tuple[dict[str, list[float]], list[str]]:
    saved = _read_sent()
    if isinstance(saved, str):
        saved = _read_sent()
        if isinstance(saved, str):
            quarantine(STATE_PATH, saved)
            return {}, []
    return saved


def _save_sent(windows: dict[str, list[float]], credit_ids: list[str]) -> bool:
    return write_atomic_json(
        STATE_PATH,
        {"schema_version": _SCHEMA_VERSION, "windows": windows, "credit_ids": credit_ids},
    )


def _load_sent_locked() -> tuple[dict[str, list[float]], list[str]]:
    windows, credit_ids = _read_valid_sent()
    if _unsaved_results:
        for notice, accepted in _unsaved_results.values():
            if isinstance(notice, EarlyResetNotice):
                sent = windows.get(notice.window_key, [])
                if accepted and notice.detected_at not in sent:
                    sent.append(notice.detected_at)
                    windows[notice.window_key] = sent
                elif not accepted and notice.detected_at in sent:
                    sent.remove(notice.detected_at)
                    if not sent:
                        del windows[notice.window_key]
            elif accepted and notice.credit_id not in credit_ids:
                credit_ids.append(notice.credit_id)
            elif not accepted and notice.credit_id in credit_ids:
                credit_ids.remove(notice.credit_id)
        if _save_sent(windows, credit_ids):
            _unsaved_results.clear()
    return windows, credit_ids


def _load_sent() -> tuple[dict[str, list[float]], list[str]]:
    with _state_lock:
        return _load_sent_locked()


def _reserve(notice: ResetNotice) -> DeliveryResult | None:
    with _state_lock:
        windows, credit_ids = _load_sent_locked()
        if isinstance(notice, EarlyResetNotice):
            key: _NoticeKey = (notice.window_key, notice.detected_at)
            already_sent = notice.detected_at in windows.get(notice.window_key, ())
        else:
            key = notice.credit_id
            already_sent = notice.credit_id in credit_ids
        if already_sent or key in _in_flight:
            return None
        # Check that the ledger can be saved before submitting to the OS.
        if not _save_sent(windows, credit_ids):
            raise OSError(f"Cannot save reset notification state at {STATE_PATH}")
        _unsaved_results.clear()
        _in_flight.add(key)

    accepted = rejected = False

    def completed(success: bool) -> None:
        nonlocal accepted, rejected
        with ignore_errors("delivery result"), _state_lock:
            if rejected or (success and accepted):
                return
            rejected = not success
            _in_flight.discard(key)
            record_result = success or accepted
            accepted = success
            if record_result:
                # Windows may report a toast failure after accepting the submission.
                _unsaved_results[key] = (notice, success)
                _load_sent_locked()

    return completed


def deliver(
    notices: Sequence[ResetNotice], language: str, send: Callable[[str, str], bool | None]
) -> None:
    def submit(title: str, body: str, completed: DeliveryResult) -> None:
        completed(send(title, body) is not False)

    deliver_with_result(notices, language, submit)


def deliver_with_result(
    notices: Sequence[ResetNotice],
    language: str,
    submit: Callable[[str, str, DeliveryResult], None],
) -> None:
    if not notices:
        return
    with ignore_errors("delivery"):
        prefs = _load_preferences()
        if not _quota_notifications_enabled(prefs):
            return
        for notice in notices:
            with ignore_errors("delivery"):
                channel = notice.channel if isinstance(notice, EarlyResetNotice) else "codex_weekly"
                hide_key = channel_hide_pref_key(channel)
                if hide_key is not None and prefs.get(hide_key) is True:
                    continue

                title, body = _message(language, notice)
                if (completed := _reserve(notice)) is not None:
                    try:
                        submit(title, body, completed)
                    except Exception:
                        completed(False)
                        raise
