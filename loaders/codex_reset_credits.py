# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Read and cache Codex reset credits from the experimental app-server."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import IO

from loaders.cache_quarantine import quarantine
from loaders.codex_live_limits import (
    LiveLimits,
    parse_live_limits,
    response_limits,
    valid_timestamp,
)
from usage_common.app_version import current_version
from usage_common.atomic_json import write_atomic_json
from usage_common.cli_lookup import cli_env, resolve_cli
from usage_common.subprocess_utils import hidden_console_kwargs

CACHE_PATH = Path.home() / ".usage" / "codex_reset_credits.json"
_SCHEMA_VERSION = 2
_TIMEOUT_SECONDS = 15
_PROBE_INTERVAL = 30 * 60
_CACHE_MAX_AGE = 24 * 3600
_MAX_LINE_LENGTH = 4 * 1024 * 1024
_CODEX_BIN_FALLBACKS = (
    "/opt/homebrew/bin/codex",
    "/usr/local/bin/codex",
    "~/.local/bin/codex",
    "~/.local/bin/codex.exe",
)
_last_attempt: float | None = None
_probe_lock = threading.Lock()
_active_probe: Future[CreditReading] | None = None


@dataclass(frozen=True, slots=True)
class ResetCredit:
    expires_at: int
    id: str | None = None


@dataclass(frozen=True, slots=True)
class ResetCredits:
    fetched_at: float
    credits: tuple[ResetCredit, ...] | None
    account_id: str | None = None
    weekly_resets: dict[str, int] | None = None
    live_limits: dict[str, LiveLimits] | None = None

    def available(self, now: float) -> tuple[int, ...]:
        return tuple(credit.expires_at for credit in self.credits or () if credit.expires_at > now)


@dataclass(frozen=True, slots=True)
class CreditUse:
    id: str
    detected_at: float
    account_id: str | None


@dataclass(frozen=True, slots=True)
class CreditReading:
    current: ResetCredits | None
    fresh: bool = False
    used: tuple[CreditUse, ...] = ()
    account_only_fresh: bool = False


@dataclass(frozen=True, slots=True)
class _CreditCache:
    reading: ResetCredits
    used: tuple[CreditUse, ...] = ()
    last_credits: tuple[ResetCredit, ...] | None = None


def parse_credits(result: object, now: float) -> ResetCredits | None:
    if not isinstance(result, dict) or not valid_timestamp(now):
        return None
    raw_account = result.get("accountId")
    account_id = raw_account if isinstance(raw_account, str) and raw_account else None
    data = result.get("rateLimitResetCredits")
    credits = _parse_credits(data, now)
    limits = response_limits(result)
    live_limits = parse_live_limits(limits)
    if credits is None and account_id is None and not live_limits:
        return None
    return ResetCredits(now, credits, account_id, _weekly_resets(limits), live_limits or None)


def _weekly_resets(limits: dict[str, object]) -> dict[str, int] | None:
    if not limits:
        return None
    resets: dict[str, int] = {}
    for limit_id, snapshot in limits.items():
        if not isinstance(limit_id, str) or not isinstance(snapshot, dict):
            continue
        for name in ("primary", "secondary"):
            window = snapshot.get(name)
            if isinstance(window, dict) and window.get("windowDurationMins") == 10080:
                reset = window.get("resetsAt")
                if valid_timestamp(reset) and type(reset) is int:
                    resets[limit_id] = reset
                    break
    return resets


def _parse_credits(data: object, now: float) -> tuple[ResetCredit, ...] | None:
    credits = data.get("credits") if isinstance(data, dict) else None
    if not isinstance(credits, list):
        return None
    available: list[ResetCredit] = []
    for credit in credits:
        if not isinstance(credit, dict) or not isinstance(credit.get("status"), str):
            return None
        if credit["status"] != "available":
            continue
        expiry = credit.get("expiresAt")
        if not valid_timestamp(expiry) or type(expiry) is not int:
            return None
        if expiry > now:
            credit_id = credit.get("id")
            available.append(ResetCredit(expiry, _credit_id(credit_id)))
    return tuple(available)


def _credit_id(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _send(stream: IO[str], message: dict[str, object]) -> None:
    stream.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
    stream.flush()


def _response(stream: IO[str], request_id: int) -> dict[str, object]:
    while line := stream.readline(_MAX_LINE_LENGTH + 1):
        if len(line) > _MAX_LINE_LENGTH:
            break
        response = json.loads(line)
        if not isinstance(response, dict):
            break
        if type(response.get("id")) is int and response["id"] == request_id:
            result = response.get("result")
            if "error" not in response and isinstance(result, dict):
                return result
            break
    raise ValueError("missing or invalid app-server response")


def _kill_group(process: subprocess.Popen[str]) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=True,
                **hidden_console_kwargs(),
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        with suppress(OSError):
            process.kill()


def _read_session(process: subprocess.Popen[str], client_info: dict[str, str]) -> dict[str, object]:
    assert process.stdin is not None and process.stdout is not None
    _send(process.stdin, {"id": 1, "method": "initialize", "params": {"clientInfo": client_info}})
    _response(process.stdout, 1)
    _send(process.stdin, {"method": "initialized"})
    _send(process.stdin, {"id": 2, "method": "account/rateLimits/read", "params": {}})
    return _response(process.stdout, 2)


def probe() -> ResetCredits | None:
    executable = resolve_cli("codex", _CODEX_BIN_FALLBACKS)
    if executable is None:
        return None
    try:
        client_info = {"name": "usage", "version": current_version()}
        console = hidden_console_kwargs()
        if sys.platform == "win32":
            console["creationflags"] = console.get("creationflags", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        process = subprocess.Popen(
            [executable, "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            env=cli_env(executable),
            start_new_session=sys.platform != "win32",
            **console,
        )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return None

    result: dict[str, object] | None = None
    finished = threading.Event()
    terminated = threading.Event()

    def exchange() -> None:
        nonlocal result
        with process:
            try:
                result = _read_session(process, client_info)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                pass
            finally:
                finished.set()
                # Reap the launcher after the caller terminates the whole group.
                terminated.wait()

    worker = threading.Thread(target=exchange, daemon=True)
    worker.start()
    try:
        completed = finished.wait(_TIMEOUT_SECONDS)
    finally:
        try:
            _kill_group(process)
        finally:
            terminated.set()
    return parse_credits(result, time.time()) if completed else None


def _cached_list(data: object) -> tuple[ResetCredit, ...] | None:
    if data is None:
        return None
    if not isinstance(data, list):
        raise ValueError("invalid credit list")
    credits = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("invalid credit")
        expiry, credit_id = item.get("expires_at"), item.get("id")
        if (
            not valid_timestamp(expiry)
            or type(expiry) is not int
            or (credit_id is not None and _credit_id(credit_id) is None)
        ):
            raise ValueError("invalid credit")
        credits.append(ResetCredit(expiry, credit_id))
    return tuple(credits)


def _cached_uses(data: object) -> tuple[CreditUse, ...]:
    if not isinstance(data, list):
        raise ValueError("invalid credit use list")
    used = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("invalid credit use")
        credit_id = _credit_id(item.get("id"))
        detected_at = item.get("detected_at")
        account_id = item.get("account_id")
        if (
            credit_id is None
            or not valid_timestamp(detected_at)
            or (account_id is not None and not isinstance(account_id, str))
        ):
            raise ValueError("invalid credit use")
        used.append(CreditUse(credit_id, detected_at, account_id))
    return tuple(used)


def _decode_cache(data: dict[str, object]) -> _CreditCache:
    fetched_at = data.get("fetched_at")
    account_id = data.get("accountId")
    if not valid_timestamp(fetched_at) or (
        account_id is not None and not isinstance(account_id, str)
    ):
        raise ValueError("invalid credit reading")
    available = _cached_list(data.get("credits"))
    live_limits = parse_live_limits(data.get("live_limits"))
    if available is None and not account_id and not live_limits:
        raise ValueError("empty credit reading")
    weekly_resets = data.get("weekly_resets")
    if weekly_resets is not None and (
        not isinstance(weekly_resets, dict)
        or any(
            not isinstance(key, str) or type(at) is not int or not valid_timestamp(at)
            for key, at in weekly_resets.items()
        )
    ):
        raise ValueError("invalid weekly reset times")
    reading = ResetCredits(fetched_at, available, account_id, weekly_resets, live_limits or None)
    return _CreditCache(
        reading, _cached_uses(data.get("used")), _cached_list(data.get("last_credits"))
    )


def _read_cache(*, quarantine_invalid: bool = True, strict: bool = False) -> _CreditCache | None:
    try:
        raw = CACHE_PATH.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        return None
    except OSError:
        if strict:
            raise
        return None
    except (ValueError, RecursionError):
        if quarantine_invalid:
            quarantine(CACHE_PATH, "invalid-json", expected_bytes=raw)
        return None

    if isinstance(data, dict):
        version = data.get("schema_version")
        if type(version) is not int or version != _SCHEMA_VERSION:
            return None
        try:
            return _decode_cache(data)
        except ValueError:
            pass
    if quarantine_invalid:
        quarantine(CACHE_PATH, "invalid-payload", expected_bytes=raw)
    return None


def read_cached_live(limit_id: str) -> tuple[float, LiveLimits] | None:
    cached = _read_cache(quarantine_invalid=False)
    if cached is None or cached.reading.fetched_at > time.time():
        return None
    limits = cached.reading.live_limits
    if limits is None or limit_id not in limits:
        return None
    return cached.reading.fetched_at, limits[limit_id]


def _cached_reading(cached: _CreditCache | None) -> CreditReading:
    if cached is None:
        return CreditReading(None)
    age = time.time() - cached.reading.fetched_at
    return CreditReading(cached.reading if 0 <= age < _CACHE_MAX_AGE else None, used=cached.used)


def _track_uses(current: ResetCredits, cached: _CreditCache | None) -> _CreditCache:
    if cached is None:
        return _CreditCache(current)
    previous = cached.reading
    if current.account_id != previous.account_id:
        return _CreditCache(current)
    last_credits = previous.credits if previous.credits is not None else cached.last_credits
    if current.credits is None:
        return _CreditCache(current, cached.used, last_credits)
    ids = {credit.id for credit in current.credits}
    used = tuple(
        CreditUse(credit.id, current.fetched_at, current.account_id)
        for credit in last_credits or ()
        if credit.id is not None and credit.id not in ids and credit.expires_at > current.fetched_at
    )
    return _CreditCache(current, (*cached.used, *used))


def _serialize_list(items: tuple[ResetCredit, ...] | None) -> list[dict[str, object]] | None:
    return [asdict(credit) for credit in items] if items is not None else None


def _refresh_cache() -> CreditReading:
    writable = True
    try:
        cached = _read_cache(strict=True)
    except OSError:
        cached = None
        writable = False
    current = probe()
    if current is None:
        return _cached_reading(cached)
    updated = _track_uses(current, cached)
    payload: dict[str, object] = {
        "schema_version": _SCHEMA_VERSION,
        "fetched_at": updated.reading.fetched_at,
        "credits": _serialize_list(updated.reading.credits),
        "accountId": updated.reading.account_id,
        "used": [asdict(use) for use in updated.used],
        "last_credits": _serialize_list(updated.last_credits),
    }
    if current.weekly_resets is not None:
        payload["weekly_resets"] = current.weekly_resets
    if current.live_limits is not None:
        payload["live_limits"] = current.live_limits
    if writable:
        write_atomic_json(CACHE_PATH, payload)
    return CreditReading(
        updated.reading,
        fresh=current.credits is not None,
        used=updated.used,
        account_only_fresh=current.credits is None,
    )


def _background_refresh(pending: Future[CreditReading]) -> None:
    try:
        reading = _refresh_cache()
    except Exception as exc:
        pending.set_exception(exc)
    else:
        pending.set_result(reading)


def load(*, force: bool = False, timeout: float | None = None) -> CreditReading:
    """Read the cache immediately unless a weekly jump calls for a fresh probe."""
    global _active_probe, _last_attempt
    cached = None if force else _read_cache()
    age = time.time() - cached.reading.fetched_at if cached is not None else float("inf")
    if 0 <= age < _PROBE_INTERVAL:
        return _cached_reading(cached)
    with _probe_lock:
        pending = _active_probe
        if pending is None or pending.done():
            now = time.monotonic()
            if not force and _last_attempt is not None and now - _last_attempt < _PROBE_INTERVAL:
                return _cached_reading(cached)
            pending = _active_probe = Future()
            try:
                threading.Thread(
                    target=_background_refresh,
                    args=(pending,),
                    name="usage-codex-credits",
                    daemon=True,
                ).start()
            except RuntimeError:
                _active_probe = None
                return _cached_reading(cached)
            _last_attempt = now
    if force:
        try:
            return pending.result(timeout=_TIMEOUT_SECONDS if timeout is None else timeout)
        except TimeoutError:
            return CreditReading(None)
    return _cached_reading(cached)
