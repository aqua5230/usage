from __future__ import annotations

import threading

import pytest

from wintray.page_calls import PageCalls


def test_close_waits_for_a_running_call_and_refuses_new_ones() -> None:
    entered, release = threading.Event(), threading.Event()
    results: list[object] = []

    def evaluate(script: str) -> str:
        entered.set()
        assert release.wait(5)
        return script

    calls = PageCalls(evaluate)
    worker = threading.Thread(target=lambda: results.append(calls("first")))
    worker.start()
    assert entered.wait(5)
    assert calls.close(0.01) is False
    assert calls("late") is None
    release.set()
    assert calls.close(5) is True
    worker.join(5)
    assert results == ["first"]


def test_a_failed_call_does_not_hold_up_closing() -> None:
    def evaluate() -> None:
        raise RuntimeError("page is gone")

    calls = PageCalls(evaluate)
    with pytest.raises(RuntimeError):
        calls()
    assert calls.close(0) is True
