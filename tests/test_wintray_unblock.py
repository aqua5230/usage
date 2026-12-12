from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from wintray import unblock

# On Windows "<file>:Zone.Identifier" is the file's NTFS alternate data stream;
# elsewhere it is a sibling file with a colon in its name. Either way
# os.path.exists and os.remove treat it the same, so one test covers both.


def _bundle(root: Path, *, marked: bool) -> list[Path]:
    dlls = [
        root / "pythonnet" / "runtime" / "Python.Runtime.dll",
        root / "webview" / "lib" / "Microsoft.Web.WebView2.Core.dll",
        root / "webview" / "lib" / "runtimes" / "win-x64" / "native" / "WebView2Loader.dll",
    ]
    for dll in dlls:
        dll.parent.mkdir(parents=True, exist_ok=True)
        dll.write_bytes(b"MZ")
        if marked:
            Path(f"{dll}{unblock.ZONE_STREAM}").write_text("[ZoneTransfer]\r\nZoneId=3\r\n")
    return dlls


def _frozen(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(root), raising=False)


def test_clears_the_mark_from_every_bundled_dll(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dlls = _bundle(tmp_path, marked=True)
    _frozen(monkeypatch, tmp_path)

    assert unblock.unblock_bundled_dlls() == len(dlls)
    for dll in dlls:
        assert dll.exists()
        assert not os.path.exists(f"{dll}{unblock.ZONE_STREAM}")


def test_skips_the_walk_when_the_probe_dll_is_unmarked(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _bundle(tmp_path, marked=False)
    _frozen(monkeypatch, tmp_path)
    monkeypatch.setattr(Path, "rglob", lambda *_: pytest.fail("walked an unmarked bundle"))

    assert unblock.unblock_bundled_dlls() == 0


def test_does_nothing_outside_the_frozen_windows_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    dlls = _bundle(tmp_path, marked=True)
    _frozen(monkeypatch, tmp_path)
    monkeypatch.setattr(sys, "frozen", False)

    assert unblock.unblock_bundled_dlls() == 0
    assert os.path.exists(f"{dlls[0]}{unblock.ZONE_STREAM}")
