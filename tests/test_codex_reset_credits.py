from __future__ import annotations

import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path
from types import SimpleNamespace, TracebackType

import pytest

from loaders import cache_quarantine
from loaders import codex_reset_credits as credits

NOW = 1_800_000_000


class StubProcess:
    pid = 1000

    def __init__(self, result: object, returncode: int = 0) -> None:
        class RecordedInput(StringIO):
            def close(self) -> None:
                self.messages = [json.loads(line) for line in self.getvalue().splitlines()]
                super().close()

        self.stdin = RecordedInput()
        self.stdout = StringIO(
            "\n".join(
                json.dumps(message)
                for message in (
                    {"id": 1, "result": {"userAgent": "test"}},
                    {"method": "account/updated"},
                    {"id": 2, "result": result},
                )
            )
            + "\n"
        )
        self.returncode = returncode
        self.killed = threading.Event()
        self.closed = threading.Event()

    def __enter__(self) -> StubProcess:
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.stdin.close()
        self.stdout.close()
        self.closed.set()

    def kill(self) -> None:
        self.killed.set()


def set_process(
    monkeypatch: pytest.MonkeyPatch, process: StubProcess, platform: str = sys.platform
) -> list[str]:
    calls: list[str] = []

    def popen(command: list[str], **kwargs: object) -> StubProcess:
        assert command == ["/test/codex", "app-server"]
        assert kwargs["encoding"] == "utf-8"
        assert kwargs["start_new_session"] is (platform != "win32")
        if platform == "win32":
            assert kwargs["creationflags"] == 0x08000200
        return process

    def kill_group(pid: int, sig: int) -> None:
        assert pid == process.pid and sig == 9
        calls.append("killpg")
        process.kill()

    def taskkill(command: list[str], **kwargs: object) -> None:
        assert command == ["taskkill", "/T", "/F", "/PID", str(process.pid)]
        assert kwargs["creationflags"] == 0x08000000
        calls.append("taskkill")
        process.kill()

    monkeypatch.setattr(credits, "resolve_cli", lambda name, _paths: f"/test/{name}")
    monkeypatch.setattr(credits, "current_version", lambda: "1.2.3")
    monkeypatch.setattr(credits, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(credits, "os", SimpleNamespace(killpg=kill_group))
    monkeypatch.setattr(credits, "signal", SimpleNamespace(SIGKILL=9))
    monkeypatch.setattr(
        credits,
        "hidden_console_kwargs",
        lambda: {"creationflags": 0x08000000} if platform == "win32" else {},
    )
    monkeypatch.setattr(
        credits,
        "subprocess",
        SimpleNamespace(
            Popen=popen,
            PIPE=subprocess.PIPE,
            DEVNULL=subprocess.DEVNULL,
            SubprocessError=subprocess.SubprocessError,
            CREATE_NEW_PROCESS_GROUP=0x200,
            run=taskkill,
        ),
    )
    monkeypatch.setattr(credits, "time", SimpleNamespace(time=lambda: NOW))
    return calls


def make_response(*entries: tuple[str, int]) -> dict[str, object]:
    return {
        "rateLimitResetCredits": {
            "availableCount": 99,
            "credits": [
                {"id": str(index), "status": status, "expiresAt": expiry}
                for index, (status, expiry) in enumerate(entries)
            ],
        }
    }


def test_probe_handshake_and_available_expiries(monkeypatch: pytest.MonkeyPatch) -> None:
    process = StubProcess(
        dict(
            make_response(
                ("available", NOW + 20),
                ("available", NOW - 1),
                ("available", NOW),
                ("expired", NOW + 10),
                ("used", NOW + 10),
                ("available", NOW + 10),
            ),
            accountId="account-a",
        )
    )
    set_process(monkeypatch, process)

    reading = credits.probe()
    assert reading == credits.ResetCredits(
        NOW, (credits.ResetCredit(NOW + 20, "0"), credits.ResetCredit(NOW + 10, "5")), "account-a"
    )
    assert reading.available(NOW + 10) == (NOW + 20,)
    assert process.closed.wait(2)
    assert process.stdin.messages == [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"clientInfo": {"name": "usage", "version": "1.2.3"}},
        },
        {"jsonrpc": "2.0", "method": "initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": {}},
    ]


def test_probe_can_read_account_without_credit_data(monkeypatch: pytest.MonkeyPatch) -> None:
    set_process(monkeypatch, StubProcess({"accountId": "account-a"}))
    result = credits.probe()
    assert result == credits.ResetCredits(NOW, None, "account-a")
    assert result.available(NOW) == ()


@pytest.mark.parametrize(
    ("result", "code"),
    [
        ({}, 0),
        ({"rateLimitResetCredits": {"credits": [{"status": "available"}]}}, 0),
        ({"rateLimitResetCredits": {"credits": "invalid"}}, 0),
    ],
)
def test_probe_failures_are_silent(
    monkeypatch: pytest.MonkeyPatch, result: object, code: int
) -> None:
    set_process(monkeypatch, StubProcess(result, code))
    assert credits.probe() is None


def test_missing_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(credits, "resolve_cli", lambda *_args: None)
    monkeypatch.setattr(credits, "subprocess", SimpleNamespace())
    assert credits.probe() is None


@pytest.mark.parametrize(("platform", "cleanup"), [("darwin", "killpg"), ("win32", "taskkill")])
@pytest.mark.parametrize("timed_out", [False, True])
def test_probe_terminates_group_on_reply_or_timeout(
    monkeypatch: pytest.MonkeyPatch, platform: str, cleanup: str, timed_out: bool
) -> None:
    process = StubProcess(make_response(), returncode=1)
    calls = set_process(monkeypatch, process, platform)

    def wait_for_termination(size: int) -> str:
        process.killed.wait(2)
        return ""

    def fail_on_read(size: int) -> str:
        pytest.fail("read past the id 2 reply")

    if timed_out:
        monkeypatch.setattr(process.stdout, "readline", wait_for_termination)
        monkeypatch.setattr(credits, "_TIMEOUT_SECONDS", 0.01)
    else:
        monkeypatch.setattr(process.stdout, "read", fail_on_read)
    assert credits.probe() == (None if timed_out else credits.ResetCredits(NOW, ()))
    assert calls == [cleanup]
    assert process.closed.wait(2)
    assert process.stdin.closed


def test_routine_load_reads_cache_while_only_one_background_probe_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started, release = threading.Event(), threading.Event()
    main = threading.current_thread()
    workers: list[threading.Thread] = []

    def probe() -> credits.ResetCredits:
        worker = threading.current_thread()
        if worker is not main:
            workers.append(worker)
            started.set()
            assert release.wait(2)
        return credits.ResetCredits(NOW, ())

    monkeypatch.setattr(credits, "probe", probe)
    monkeypatch.setattr(credits, "time", SimpleNamespace(time=lambda: NOW, monotonic=lambda: NOW))
    try:
        assert credits.load().current is None
        assert started.wait(2)
        monkeypatch.setattr(credits, "_last_attempt", None)
        assert credits.load().current is None
        assert len(workers) == 1
    finally:
        release.set()
        for worker in workers:
            worker.join(2)
    assert not workers[0].is_alive()
    assert workers[0].daemon
    assert credits.load().current == credits.ResetCredits(NOW, ())


@pytest.mark.parametrize("finishes_in_time", [True, False])
def test_forced_load_joins_routine_probe_with_one_timeout(
    monkeypatch: pytest.MonkeyPatch, finishes_in_time: bool
) -> None:
    started, release, requesting = (threading.Event() for _ in range(3))
    current = credits.ResetCredits(NOW, ())
    calls = 0

    def probe() -> credits.ResetCredits:
        nonlocal calls
        calls += 1
        started.set()
        assert release.wait(3)
        return current

    def force() -> credits.CreditReading:
        requesting.set()
        return credits.load(force=True)

    monkeypatch.setattr(credits, "probe", probe)
    monkeypatch.setattr(credits, "_TIMEOUT_SECONDS", 2 if finishes_in_time else 0.05)
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            assert credits.load().current is None
            assert started.wait(2)
            future = pool.submit(force)
            assert requesting.wait(2)
            if finishes_in_time:
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.05)
                release.set()
            expected = (
                credits.CreditReading(current, fresh=True)
                if finishes_in_time
                else credits.CreditReading(None)
            )
            assert future.result(timeout=1) == expected
            assert calls == 1
        finally:
            release.set()


def test_cache_retained_and_expires_on_failed_read(monkeypatch: pytest.MonkeyPatch) -> None:
    now = NOW
    attempts = 0
    expiry = NOW + 3600 * 48
    reading = credits.ResetCredits(NOW, (credits.ResetCredit(expiry, "credit-a"),), "account-a")

    def probe() -> credits.ResetCredits | None:
        nonlocal attempts
        attempts += 1
        return reading if attempts == 1 else None

    monkeypatch.setattr(credits, "probe", probe)
    monkeypatch.setattr(credits, "time", SimpleNamespace(time=lambda: now, monotonic=lambda: now))
    assert credits.load(force=True) == credits.CreditReading(reading, fresh=True)
    assert json.loads(credits.CACHE_PATH.read_text()) == {
        "schema_version": 2,
        "fetched_at": NOW,
        "credits": [{"id": "credit-a", "expires_at": expiry}],
        "accountId": "account-a",
        "used": [],
        "last_credits": None,
    }

    now = NOW + 1799
    assert credits.load().current == reading
    assert attempts == 1
    now = NOW + 1800
    assert credits.load().current == reading
    assert credits.load().current == reading
    assert credits._active_probe is not None
    assert credits._active_probe.result(timeout=2) == credits.CreditReading(reading)
    assert attempts == 2
    assert credits.load(force=True).current == reading
    assert attempts == 3
    now = NOW + 86400 - 1
    assert credits.load().current == reading
    now += 1
    assert credits.load().current is None


def test_corrupt_cache_quarantined_and_old_schema_ignored() -> None:
    credits.CACHE_PATH.parent.mkdir()
    credits.CACHE_PATH.write_text("{")
    assert credits.load().current is None
    backups = list(cache_quarantine.QUARANTINE_DIR.glob("*.bak"))
    assert len(backups) == 1
    assert not credits.CACHE_PATH.exists()

    credits.CACHE_PATH.write_text('{"schema_version": 1}')
    assert credits.load().current is None
    assert credits.CACHE_PATH.exists()
    assert list(cache_quarantine.QUARANTINE_DIR.glob("*.bak")) == backups


def test_incomplete_lookup_keeps_the_last_successful_credit_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = credits.ResetCredits(NOW, (credits.ResetCredit(NOW + 300, "credit"),), "a")
    readings = iter(
        [first, credits.ResetCredits(NOW + 10, None, "a"), credits.ResetCredits(NOW + 20, (), "a")]
    )
    monkeypatch.setattr(credits, "probe", lambda: next(readings))
    assert credits.load(force=True).used == ()
    assert credits.load(force=True).used == ()
    assert credits.load(force=True).used == (credits.CreditUse("credit", NOW + 20, "a"),)


def test_source_has_no_credit_spending_method() -> None:
    assert "consume" not in Path(credits.__file__).read_text(encoding="utf-8")


def test_unreadable_credit_cache_keeps_disk_and_returns_fresh_credits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache = credits.CACHE_PATH
    cache.parent.mkdir(parents=True, exist_ok=True)
    original = b'{"schema_version": 2, "fetched_at": 1800000000, "credits": []}'
    cache.write_bytes(original)
    current = credits.ResetCredits(fetched_at=NOW + 60, credits=(), account_id="account")
    monkeypatch.setattr(credits, "probe", lambda: current)
    read_bytes = Path.read_bytes

    def denied(path: Path) -> bytes:
        if path == cache:
            raise PermissionError("busy")
        return read_bytes(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", denied)
        reading = credits._refresh_cache()
    assert reading.current == current
    assert reading.fresh
    assert cache.read_bytes() == original
