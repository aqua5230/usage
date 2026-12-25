"""Periodic history work runs in a child process, so the app gets its memory back."""

from __future__ import annotations

import io
import subprocess
import sys
from typing import Any

import pytest

from analyzer import diagnosis_snapshot, history_persist
from usage_app import maintenance


@pytest.mark.parametrize("frozen", [False, True])
def test_run_in_child_launches_the_maintenance_command(
    monkeypatch: pytest.MonkeyPatch, frozen: bool
) -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="a warning\n")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 134217728, raising=False)
    monkeypatch.setattr(subprocess, "run", run)
    maintenance.run_in_child("history")
    [(argv, kwargs)] = calls
    if frozen:
        assert argv == [sys.executable, "maintenance", "history"]
    else:
        assert argv[-1].endswith(
            "from usage_app import maintenance;sys.argv=['usage','maintenance','history'];"
            "sys.exit(maintenance.main(sys.argv[2:]))"
        )
    assert kwargs.get("creationflags") == (134217728 if frozen else None)


@pytest.mark.parametrize(
    "stderr,message",
    [("first\nOSError: 磁碟滿了\n", "OSError: 磁碟滿了"), ("", "diagnosis exited with 1")],
)
def test_run_in_child_raises_the_childs_error(
    monkeypatch: pytest.MonkeyPatch, stderr: str, message: str
) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda argv, **_kwargs: subprocess.CompletedProcess(argv, 1, stdout="", stderr=stderr),
    )
    with pytest.raises(RuntimeError, match=message):
        maintenance.run_in_child("diagnosis")


def test_workers_only_ask_for_a_child(monkeypatch: pytest.MonkeyPatch) -> None:
    tasks: list[str] = []
    for module, refresh in (
        (diagnosis_snapshot, "refresh_snapshot"),
        (history_persist, "refresh_history"),
    ):
        monkeypatch.setattr(module, "run_in_child", tasks.append)
        monkeypatch.setattr(module, refresh, lambda: pytest.fail("history loaded in the app"))
        module._refresh_in_background()
    assert tasks == ["diagnosis", "history"]


def test_main_runs_the_named_task(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []

    def fail() -> bool:
        raise OSError("disk full")

    monkeypatch.setattr(diagnosis_snapshot, "refresh_snapshot", lambda: calls.append("diagnosis"))
    monkeypatch.setattr(history_persist, "refresh_history", fail)
    assert maintenance.main(["diagnosis"]) == 0
    assert calls == ["diagnosis"]
    assert maintenance.main(["history"]) == 1
    assert maintenance.main(["other"]) == 1
    assert capsys.readouterr().err.splitlines() == [
        "OSError: disk full",
        "ValueError: unknown maintenance task: other",
    ]


def test_run_task_saves_what_the_loaders_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    from loaders import agy_loader, codex_loader, history_loader

    calls: list[str] = []
    monkeypatch.setattr(history_persist, "refresh_history", lambda: calls.append("history"))
    for loader in (history_loader, codex_loader, agy_loader):
        monkeypatch.setattr(
            loader, "flush_caches_on_terminate", lambda name=loader.__name__: calls.append(name)
        )
    maintenance.run_task("history")
    assert calls == [
        "history",
        "loaders.history_loader",
        "loaders.codex_loader",
        "loaders.agy_loader",
    ]


def test_main_writes_utf8_errors_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    stderr = io.TextIOWrapper(io.BytesIO(), encoding="cp950")

    def fail() -> bool:
        raise OSError("磁碟空間不足")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", stderr)
    monkeypatch.setattr(history_persist, "refresh_history", fail)
    assert maintenance.main(["history"]) == 1
    stderr.flush()
    assert stderr.buffer.getvalue().decode("utf-8").strip() == "OSError: 磁碟空間不足"


def test_failed_diagnosis_is_logged_and_can_run_again(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(_task: str) -> None:
        raise RuntimeError("OSError: disk full")

    monkeypatch.setattr(diagnosis_snapshot, "run_in_child", fail)
    monkeypatch.setattr(diagnosis_snapshot, "_refresh_in_flight", True)
    diagnosis_snapshot._refresh_in_background()
    assert "Failed to refresh the usage diagnosis" in caplog.text
    assert not diagnosis_snapshot._refresh_in_flight


def test_app_entry_point_dispatches_before_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    calls: list[list[str]] = []

    def run(argv: list[str]) -> int:
        calls.append(argv)
        return 1

    monkeypatch.setattr(sys, "argv", ["usage", "maintenance", "history"])
    monkeypatch.setattr(main, "_setup_logging", lambda: pytest.fail("logging must not start"))
    monkeypatch.setattr(maintenance, "main", run)
    with pytest.raises(SystemExit) as exc:
        main.main()
    assert exc.value.code == 1
    assert calls == [["history"]]
