# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
import os
import socket
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from loaders import agy_desktop_quota as desktop
from loaders import agy_quota_probe as probe
from menubar import agy as menubar_agy
from menubar import state
from quota import status_payload

_RESET = "2027-01-01T00:00:00Z"
_PAYLOAD = {
    "response": {
        "groups": [
            {
                "displayName": name,
                "buckets": [
                    {"window": "weekly", "remainingFraction": weekly, "resetTime": _RESET},
                    {"window": "5h", "remainingFraction": session, "resetTime": _RESET},
                ],
            }
            for name, weekly, session in [
                ("Gemini Models", 0.75, 0.5),
                ("Claude and GPT Models", 0.25, 0.125),
            ]
        ]
    }
}
_BODY = json.dumps(_PAYLOAD).encode()


@contextmanager
def _serve(body: bytes = _BODY) -> Iterator[int]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.headers.get("x-codeium-csrf-token") != "fake-csrf":
                self.send_error(401)
                return
            if (
                self.path
                != "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
                or self.headers.get("Content-Type") != "application/json"
                or self.headers.get("Connect-Protocol-Version") != "1"
                or self.rfile.read(int(self.headers["Content-Length"])) != b"{}"
            ):
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def _write_hub(port: int, overrides: dict[str, object] | None = None, *, mode: int = 0o600) -> Path:
    desktop.DAEMON_DIR.mkdir(exist_ok=True)
    path = desktop.DAEMON_DIR / f"hub_{port}.json"
    details = {
        "pid": os.getpid(),
        "httpPort": port,
        "subclientType": "hub",
        "csrfToken": "fake-csrf",
        **(overrides or {}),
    }
    path.write_text(json.dumps(details), encoding="utf-8")
    path.chmod(mode)
    return path


def test_desktop_only_quota_reaches_status_and_card(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe, "find_agy", lambda: None)
    monkeypatch.setattr(probe, "_rate_limit_until_monotonic", 0)
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: None)
    monkeypatch.setattr(menubar_agy, "_last_quota", None)
    monkeypatch.setattr(menubar_agy, "_agy_quota_group", lambda: "gemini")
    monkeypatch.setattr(
        probe, "_resolve_access_token", lambda _: pytest.fail("Desktop succeeds before OAuth")
    )
    for path in (probe.AUTH_EXPIRED_PATH, probe.NOT_SIGNED_IN_PATH, probe.CLI_SIGNED_OUT_PATH):
        path.touch()
    with _serve() as port:
        _write_hub(port)
        assert desktop.available()
        assert desktop.fetch_quota(1) == _PAYLOAD
        with monkeypatch.context() as marked:
            marked.setattr(
                probe, "_read_cache", lambda: pytest.fail("Auth markers block old cache")
            )
            assert status_payload._status_antigravity(0)["reason"] == "no_data"
        assert not state._empty_state().hide_agy
        refresh = menubar_agy.load_refresh_result("en")

    assert not refresh.hide_agy
    assert refresh.projection is not None
    assert refresh.projection.group_name == "GEMINI MODELS"
    quota = refresh.quota
    assert quota is not None
    assert quota.account is None
    assert [group.name for group in quota.groups] == ["GEMINI MODELS", "CLAUDE AND GPT MODELS"]
    windows = [window for group in quota.groups for window in (group.weekly, group.five_hour)]
    assert [(window.remaining_percent, window.resets_at) for window in windows if window] == [
        (75, _RESET),
        (50, _RESET),
        (25, _RESET),
        (12.5, _RESET),
    ]
    assert status_payload._status_antigravity(0)["available"]
    assert probe.CLI_SIGNED_OUT_PATH.exists()
    assert not probe.AUTH_EXPIRED_PATH.exists()
    assert not probe.NOT_SIGNED_IN_PATH.exists()


def test_bad_csrf_returns_none() -> None:
    with _serve() as port:
        _write_hub(port, {"csrfToken": "wrong"})
        assert desktop.fetch_quota(1) is None


@pytest.mark.parametrize(
    "body",
    [b"non-JSON", _BODY + b" " * desktop._MAX_RESPONSE_BYTES],
    ids=["invalid-json", "oversize"],
)
def test_invalid_response_returns_none(body: bytes) -> None:
    with _serve(body) as port:
        _write_hub(port)
        assert desktop.fetch_quota(1) is None


def test_unreachable_hub_returns_none() -> None:
    with socket.socket() as non_listening_socket:
        non_listening_socket.bind(("127.0.0.1", 0))
        _write_hub(non_listening_socket.getsockname()[1])
        assert desktop.fetch_quota(1) is None


@pytest.mark.parametrize(
    "details",
    [
        {"subclientType": "agent"},
        {"httpPort": "12345"},
        {"httpPort": True},
        {"httpPort": 0},
        {"httpPort": 65536},
        {"csrfToken": ""},
        {"csrfToken": 123},
    ],
)
def test_invalid_hub_is_skipped(details: dict[str, object]) -> None:
    _write_hub(12345, details)
    assert desktop.fetch_quota(1) is None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file mode and PID checks")
def test_wide_mode_and_dead_pid_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    def dead_pid(pid: int, signal: int) -> None:
        assert (pid, signal) == (12345, 0)
        raise ProcessLookupError

    monkeypatch.setattr(os, "kill", dead_pid)
    _write_hub(12345, mode=0o644)
    _write_hub(12346, {"pid": 12345})
    assert desktop.fetch_quota(1) is None


def test_available_tracks_daemon_dir_not_a_live_hub() -> None:
    assert not desktop.available()
    desktop.DAEMON_DIR.mkdir(parents=True)
    # A closed app leaves no live hub; its cached quota must stay visible.
    assert desktop.available()
    assert desktop.fetch_quota(1) is None


@pytest.mark.parametrize("new_reachable", [False, True])
def test_newest_hub_first_and_older_fallback(new_reachable: bool) -> None:
    with _serve(b'{"hub": "older"}') as older, _serve(b'{"hub": "newer"}') as newer:
        old_path = _write_hub(older)
        new_path = _write_hub(newer, {"csrfToken": "fake-csrf" if new_reachable else "wrong"})
        os.utime(old_path, (1000, 1000))
        os.utime(new_path, (2000, 2000))
        assert desktop.fetch_quota(1) == {"hub": "newer" if new_reachable else "older"}


def test_cli_success_skips_desktop_and_oauth(monkeypatch: pytest.MonkeyPatch) -> None:
    result = probe.AgyQuotaResult([], datetime.now(UTC).isoformat())
    monkeypatch.setattr(probe, "_probe_via_cli", lambda _: result)
    monkeypatch.setattr(
        desktop, "iter_quota_responses", lambda _: pytest.fail("CLI succeeds first")
    )
    monkeypatch.setattr(probe, "_resolve_access_token", lambda _: pytest.fail("CLI succeeds first"))
    assert probe.probe_quota() is result


@pytest.mark.parametrize("desktop_response", [None, {"response": {"groups": []}}])
def test_oauth_follows_unsuccessful_desktop(
    monkeypatch: pytest.MonkeyPatch, desktop_response: object
) -> None:
    calls = []

    def cli(timeout: float) -> None:
        calls.append("cli")

    def desktop_fetch(timeout: float) -> Iterator[object]:
        calls.append("desktop")
        if desktop_response is not None:
            yield desktop_response

    def oauth(timeout: float) -> tuple[str, str]:
        calls.append("oauth")
        return "fake-access-token", "fake-account"

    monkeypatch.setattr(probe, "_probe_via_cli", cli)
    monkeypatch.setattr(desktop, "iter_quota_responses", desktop_fetch)
    monkeypatch.setattr(probe, "_resolve_access_token", oauth)
    monkeypatch.setattr(probe, "_post_json", lambda *_: _PAYLOAD)
    result = probe.probe_quota()
    assert result is not None
    assert result.account == "fake-account"
    assert calls == ["cli", "desktop", "oauth"]


@pytest.mark.parametrize("empty_groups", [[], [{"displayName": "Gemini Models", "buckets": []}]])
def test_probe_tries_older_hub_after_empty_quota(
    monkeypatch: pytest.MonkeyPatch, empty_groups: list[dict[str, object]]
) -> None:
    older = _write_hub(9871)
    newer = _write_hub(9872)
    os.utime(older, (1000, 1000))
    os.utime(newer, (2000, 2000))
    ports: list[int] = []

    def fetch(port: int, token: str, timeout: float) -> object:
        ports.append(port)
        return _PAYLOAD if port == 9871 else {"response": {"groups": empty_groups}}

    monkeypatch.setattr(desktop, "_fetch_hub_quota", fetch)
    monkeypatch.setattr(
        probe, "_resolve_access_token", lambda _: pytest.fail("Older hub has quota")
    )

    result = probe.probe_quota()
    assert ports == [9872, 9871]
    assert result is not None and result.groups[0].weekly is not None
    assert result.groups[0].weekly.remaining_percent == 75
