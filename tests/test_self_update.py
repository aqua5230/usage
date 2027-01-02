from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import main
from updates import desktop, self_update, whats_new
from updates.checker import ReleaseCheckResult, ReleaseInfo, _release_from_payload
from usage_app import maintenance
from usage_common import app_version, file_lock, prefs


def _bundle(path: Path, platform: str = "win32", contents: bytes = b"old program") -> Path:
    binary = self_update.executable(path, platform)
    binary.parent.mkdir(parents=True)
    binary.write_bytes(contents)
    if platform == "darwin":
        (path / "Contents/Info.plist").touch()
    else:
        (path / "_internal").mkdir()
        (path / "_internal/data").write_bytes(contents * 2)
    return path


def _contents(path: Path) -> dict[Path, bytes]:
    return {item.relative_to(path): item.read_bytes() for item in path.rglob("*") if item.is_file()}


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_requires_a_frozen_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    target = _bundle(tmp_path / ("usage.app" if platform == "darwin" else "usage"), platform)
    binary = self_update.executable(target, platform)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "executable", str(binary))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert self_update.installed_bundle() is None
    monkeypatch.setattr(sys, "frozen", True)
    assert self_update.installed_bundle() == target.resolve()
    binary.unlink()
    assert self_update.installed_bundle() is None


@pytest.mark.parametrize(
    ("platform", "prefix", "missing", "denied"),
    [
        ("darwin", "dist", "", ""),
        ("win32", "dist", "", ""),
        ("darwin", "AppTranslocation/ABC/d", "", ""),
        ("darwin", "", "Contents/Info.plist", ""),
        ("win32", "", "_internal", ""),
        ("darwin", "", "", "target"),
        ("win32", "", "", "target"),
        ("darwin", "", "", "parent"),
        ("win32", "", "", "parent"),
    ],
)
def test_bundle_exclusion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    prefix: str,
    missing: str,
    denied: str,
) -> None:
    target = _bundle(
        tmp_path / prefix / ("renamed.app" if platform == "darwin" else "renamed"), platform
    )
    if missing == "_internal":
        shutil.rmtree(target / missing)
    elif missing:
        (target / missing).unlink()
    if denied:
        monkeypatch.setattr(
            os, "access", lambda path, _: path != (target if denied == "target" else target.parent)
        )
    assert not self_update.eligible(target, platform)


def test_publish_age_boundary_and_payload() -> None:
    now = datetime(2026, 12, 31, 12, tzinfo=UTC)
    published = now - timedelta(hours=24)
    release = _release_from_payload(
        {
            "tag_name": "v1.1.0",
            "html_url": "https://example.test",
            "published_at": published.isoformat(),
        }
    )
    assert release is not None
    assert self_update.old_enough(release.published_at, now)
    assert not self_update.old_enough((published + timedelta(microseconds=1)).isoformat(), now)
    for invalid in (None, "", "invalid", "2026-12-30T12:00:00", 0):
        assert not self_update.old_enough(invalid, now)
    assert ReleaseInfo("1.1.0", "", "").published_at is None


def test_assets_use_the_fixed_release_directory() -> None:
    base = "https://github.com/aqua5230/usage/releases/download/v1.1.0/"
    assert self_update.asset_url("1.1.0", "darwin") == base + "usage.app.zip"
    assert self_update.asset_url("1.1.0", "win32") == base + "usage-windows.zip"
    for version in ("1.1.0/../v0.1.0", "1.1.0?x=", "1.1.0%2f", "1.1.0\n"):
        with pytest.raises(self_update.InvalidUpdate):
            self_update.asset_url(version, "win32")


class _Response(io.BytesIO):
    headers: dict[str, str]


@pytest.fixture
def assets(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], list[str]]:
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("usage-windows/usage.exe", b"new program")
        archive.writestr("usage-windows/_internal/data", b"new data")
    data = payload.getvalue()
    responses: dict[str, Any] = {
        "usage-windows.zip": (data, {}),
        "usage-windows.zip.sha256": (
            f"{hashlib.sha256(data).hexdigest()}  usage-windows.zip".encode(),
            {},
        ),
    }
    requested: list[str] = []

    def open_asset(url: str, *, timeout: int) -> _Response:
        assert 0 < timeout <= 30
        requested.append(url)
        item = responses[url.rsplit("/", 1)[-1]]
        if isinstance(item, Exception):
            raise item
        body, headers = item
        response = _Response(body)
        response.headers = headers
        return response

    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=open_asset))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: None)
    return responses, requested


def _stage(
    target: Path, version: str = "1.1.0", *, manual: bool = False
) -> tuple[self_update.Update | None, bool]:
    release = ReleaseInfo(version, "https://example.test/ignore-this", "", "2020-01-01T00:00:00Z")
    return self_update.stage_update(target, "1.0.0", release, manual=manual, platform="win32")


def test_bad_checksum_removes_download_and_blocks_only_that_version(
    tmp_path: Path, assets: tuple[dict[str, Any], list[str]]
) -> None:
    responses, requested = assets
    checksum = responses["usage-windows.zip.sha256"]
    responses["usage-windows.zip.sha256"] = (b"0" * 64 + b"  usage-windows.zip", {})
    target = _bundle(tmp_path / "usage")
    assert _stage(target) == (None, False)
    assert not (tmp_path / ".usage-update-1.1.0/bundle.zip").exists()
    assert self_update._read_state()["failed_versions"] == ["1.1.0"]
    assert requested == [
        "https://github.com/aqua5230/usage/releases/download/v1.1.0/usage-windows.zip.sha256",
        "https://github.com/aqua5230/usage/releases/download/v1.1.0/usage-windows.zip",
    ]
    responses["usage-windows.zip.sha256"] = checksum
    assert _stage(target) == (None, False)
    assert len(requested) == 2
    job, retry = _stage(target, "1.2.0")
    assert job and not retry


def test_manual_update_bypasses_age_and_failure(
    tmp_path: Path, assets: tuple[dict[str, Any], list[str]]
) -> None:
    target = _bundle(tmp_path / "usage")
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._mark_failed({}, "1.1.0")
    young = ReleaseInfo("1.1.0", "", "")
    assert self_update.stage_update(target, "1.0.0", young, manual=False, platform="win32") == (
        None,
        False,
    )
    assert not assets[1]
    job, retry = self_update.stage_update(target, "1.0.0", young, manual=True, platform="win32")
    assert job and not retry


@pytest.mark.parametrize("length", [None, "999"])
def test_download_enforces_length_header_and_stream_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    assets: tuple[dict[str, Any], list[str]],
    length: str | None,
) -> None:
    responses, _ = assets
    responses["usage-windows.zip"] = (b"x" * 16, {"Content-Length": length} if length else {})
    monkeypatch.setattr(self_update, "MAX_DOWNLOAD", 15)
    assert _stage(_bundle(tmp_path / "usage")) == (None, False)
    assert self_update._read_state()["failed_versions"] == ["1.1.0"]
    assert not (tmp_path / ".usage-update-1.1.0/bundle.zip").exists()


@pytest.mark.parametrize(
    "failure", [urllib.error.URLError("offline"), (b"truncated", {"Content-Length": "200"})]
)
def test_interrupted_download_retries(
    tmp_path: Path, assets: tuple[dict[str, Any], list[str]], failure: object
) -> None:
    responses, _ = assets
    target = _bundle(tmp_path / "usage")
    complete = responses["usage-windows.zip"]
    responses["usage-windows.zip"] = failure
    assert _stage(target) == (None, True)
    assert not self_update._read_state().get("failed_versions")
    responses["usage-windows.zip"] = complete
    job, retry = _stage(target)
    assert job and not retry


@pytest.mark.parametrize(
    "member",
    [
        "../escaped",
        "/usage-windows/absolute",
        "C:/usage-windows/disk",
        "usage-windows/../escaped",
        "usage-windows/..\\escaped",
        "usage-windows/drive:stream",
        "usage-windows/CON.txt",
    ],
)
def test_zip_rejects_unsafe_windows_paths_before_writing(tmp_path: Path, member: str) -> None:
    archive_path = tmp_path / "archive.zip"
    stage = tmp_path / "stage"
    with zipfile.ZipFile(archive_path, "w") as zipped:
        zipped.writestr("usage-windows/usage.exe", b"valid member")
        zipped.writestr(member, b"unsafe")
    stage.mkdir()
    with pytest.raises(self_update.InvalidUpdate):
        self_update._unpack(archive_path, stage, "win32")
    assert list(stage.iterdir()) == []


@pytest.fixture
def staged_job(tmp_path: Path) -> self_update.Update:
    target = _bundle(tmp_path / "Installed usage").resolve()
    job = self_update.Update(str(target), "1.0.0", "1.1.0", "update-token", 123)
    _bundle(job.source("win32"), contents=b"new version")
    return job


@pytest.mark.parametrize(
    "scenario",
    ["success", "copy_failed", "half_copy", "swap_failed", "unhealthy", "old_still_running"],
)
def test_apply_replaces_or_restores_real_directories(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    job = staged_job
    old = _contents(job.install)
    new = _contents(job.source("win32"))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        sys, "executable", str(self_update.executable(job.source("win32"), "win32"))
    )
    monkeypatch.setattr(self_update, "process_running", lambda _: scenario == "old_still_running")
    monkeypatch.setattr(self_update, "EXIT_TIMEOUT", 0)
    if scenario != "success":
        monkeypatch.setattr(self_update, "HEALTH_TIMEOUT", 0)

    state: dict[str, Any] = {"version": job.version, "status": "handoff", "job": asdict(job)}
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state(state)
    launches: list[tuple[str | None, dict[Path, bytes]]] = []
    killed: list[str] = []

    def launch(target: Path, platform: str, token: str | None = None) -> SimpleNamespace:
        launches.append((token, _contents(target)))
        if token and scenario == "success":
            assert self_update.report_healthy(job)
        return SimpleNamespace(
            poll=lambda: None, kill=lambda: killed.append("new"), wait=lambda **_: 0
        )

    monkeypatch.setattr(self_update, "_launch", launch)
    if scenario in ("copy_failed", "half_copy"):

        def fail_during_copy(source: Path, target: Path, platform: str) -> None:
            # The working installation stays put until the replacement is complete.
            assert _contents(job.install) == old
            assert not job.backup.exists()
            if scenario == "half_copy":
                target.mkdir()
                shutil.copy2(source / "usage.exe", target / "usage.exe")
            raise OSError("Injected copy failure")

        monkeypatch.setattr(self_update, "_copy_bundle", fail_during_copy)
    if scenario == "swap_failed":

        def fail_swap(ready: Path, target: Path) -> None:
            assert _contents(ready) == new
            assert _contents(job.backup) == old
            assert not target.exists()
            raise PermissionError("Injected swap failure")

        monkeypatch.setattr(self_update, "_move_into_place", fail_swap)

    assert self_update.apply_update(job.token, job.version) is (scenario == "success")
    if scenario == "success":
        assert _contents(job.install) == new
        assert _contents(job.backup) == old
        assert self_update._read_state()["status"] == "healthy"
        assert launches == [(job.token, new)]
    else:
        assert _contents(job.install) == old
        assert not job.backup.exists()
        assert self_update._read_state()["failed_versions"] == [job.version]
        assert not (job.stage / "rejected").exists()
        if scenario == "old_still_running":
            assert not launches
        else:
            assert launches[-1] == (None, old)
        assert killed == (["new"] if scenario == "unhealthy" else [])


def test_apply_rejects_an_executable_outside_the_reserved_stage(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = staged_job
    old = _contents(job.install)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(self_update.executable(job.install, "win32")))
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state({"status": "handoff", "job": asdict(job)})
    assert not self_update.apply_update(job.token, job.version)
    assert _contents(job.install) == old
    assert not job.backup.exists()


def test_cleanup_only_removes_recorded_sibling_update_directories(
    staged_job: self_update.Update,
) -> None:
    job = staged_job
    sibling = job.install.parent
    unrelated = sibling / "keep"
    unrelated.mkdir()
    untracked = sibling / ".usage-update-1.0.2"
    untracked.mkdir()
    symlink = sibling / ".usage-update-1.0.5"
    try:
        symlink.symlink_to(unrelated, target_is_directory=True)
    except OSError:
        pytest.skip("This system does not allow creating symlinks")
    job.backup.mkdir()
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state(
        {
            "status": "healthy",
            "cleanup": {
                job.target: [job.stage.name, job.backup.name, "keep", symlink.name, "../keep"]
            },
        }
    )
    self_update.cleanup(job.install)
    assert unrelated.is_dir() and untracked.is_dir() and symlink.is_symlink()
    assert not job.stage.exists() and not job.backup.exists()


def test_stage_requires_exclusive_native_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, assets: tuple[dict[str, Any], list[str]]
) -> None:
    monkeypatch.setattr(file_lock, "fcntl", None)
    monkeypatch.setattr(file_lock, "msvcrt", None)
    assert _stage(_bundle(tmp_path / "usage")) == (None, True)
    assert not assets[1]


def test_pending_update_waits_for_hidden_panel_and_maintenance(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch
) -> None:
    scheduled: list[tuple[float, Callable[[], None]]] = []
    calls: list[str] = []
    panel_open = True
    monkeypatch.setattr(desktop, "_auto_update_enabled", lambda: True)
    monkeypatch.setattr(self_update, "stage_update", lambda *_, **__: (staged_job, False))

    def handoff(*_: Any) -> bool:
        calls.append("handoff")
        return True

    monkeypatch.setattr(self_update, "handoff", handoff)
    monkeypatch.setattr(maintenance, "_paused_for_update", False)
    desktop.prepare(
        staged_job.install,
        staged_job.old_version,
        ReleaseInfo(staged_job.version, "", ""),
        manual=False,
        schedule=lambda delay, callback: scheduled.append((delay, callback)),
        busy=lambda: panel_open,
        quit_app=lambda: calls.append("quit"),
    )
    delay, check = scheduled.pop()
    assert delay == 0
    check()
    assert not calls and scheduled[0][0] == 60
    panel_open = False
    with maintenance.background_write() as allowed:
        assert allowed
        scheduled.pop()[1]()
    assert not calls and scheduled[0][0] == 60
    scheduled.pop()[1]()
    assert calls == ["handoff", "quit"]
    with maintenance.background_write() as allowed:
        assert not allowed


@pytest.mark.parametrize("interactive", [False, True])
def test_update_notes_on_first_panel_open(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch, interactive: bool
) -> None:
    job = staged_job
    monkeypatch.setattr(sys, "argv", ["usage", "--update-restart", job.token])
    monkeypatch.setattr(self_update, "installed_bundle", lambda: job.install)
    monkeypatch.setattr(self_update, "cleanup", lambda _: None)
    monkeypatch.setattr(
        "updates.desktop.threading.Thread",
        lambda *, target, args, daemon: SimpleNamespace(start=lambda: target(*args)),
    )
    prefs._save_preferences(
        {
            "last_launched_version": "0.9.0",
            "interactive_update_token": job.token if interactive else "previous-update",
            "pending_update_notes": [str(job.install), job.old_version],
        }
    )
    self_update._write_state(
        {
            "status": "applying",
            "version": job.version,
            "job": asdict(job),
            "health_deadline": time.monotonic() + 90,
        }
    )
    shown: list[str] = []
    fetched: list[str] = []

    def fetch(version: str) -> ReleaseCheckResult:
        fetched.append(version)
        return ReleaseCheckResult(ReleaseInfo(version, "", "Current notes"))

    def show(release: ReleaseInfo) -> bool:
        shown.append(release.version)
        return False

    def notice() -> None:
        whats_new.start_notice(job.version, prefs._load_preferences(), show, lambda call: call())

    startup = desktop.start(job.version, notice)
    assert startup.job == job
    assert not fetched and not shown
    scheduled: list[tuple[float, Callable[[], None]]] = []
    desktop.interface_ready(
        job, lambda delay, callback: scheduled.append((delay, callback)), lambda: True
    )
    assert self_update._read_state()["status"] == "applying"
    ((delay, callback),) = scheduled
    assert delay == 10
    callback()
    assert self_update._read_state()["status"] == "healthy"
    assert not shown

    # Even an ordinary relaunch before the panel is opened keeps the notes deferred.
    monkeypatch.setattr(sys, "argv", ["usage"])
    monkeypatch.setattr(whats_new, "fetch_release", fetch)
    app = SimpleNamespace(_update_startup=desktop.start(job.version, notice))
    assert not shown
    desktop.panel_opened(app)
    desktop.panel_opened(app)
    assert shown == fetched == ([] if interactive else [job.version])
    assert prefs._load_preferences()["last_launched_version"] == job.version
    app._update_startup = desktop.start(job.version, notice)
    desktop.panel_opened(app)
    assert shown == ([] if interactive else [job.version])


@pytest.mark.parametrize("interactive", [False, True])
def test_replacement_failure_is_reported_once_after_rollback(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch, interactive: bool
) -> None:
    job = staged_job
    monkeypatch.setattr(sys, "argv", ["usage"])
    monkeypatch.setattr(self_update, "installed_bundle", lambda: job.install)
    monkeypatch.setattr(self_update, "cleanup", lambda _: None)
    prefs._save_preferences({"interactive_update_token": job.token if interactive else "earlier"})
    self_update._write_state({"status": "failed", "version": job.version, "job": asdict(job)})
    assert desktop.start(job.old_version, lambda: None).failure_url == (
        self_update.release_page(job.version) if interactive else None
    )
    assert desktop.start(job.old_version, lambda: None).failure_url is None


@pytest.mark.parametrize("failure", ["download", "verify", "handoff", None])
@pytest.mark.parametrize("manual", [False, True])
def test_requested_update_bypasses_open_panel_and_reports_failures(
    staged_job: self_update.Update,
    monkeypatch: pytest.MonkeyPatch,
    failure: str | None,
    manual: bool,
) -> None:
    job = staged_job
    calls: list[str] = []
    scheduled: list[float] = []
    prefs._save_preferences({"auto_update": True})
    monkeypatch.setattr(maintenance, "_paused_for_update", False)

    def stage(*args: Any, manual: bool, **kwargs: Any) -> tuple[self_update.Update | None, bool]:
        calls.append("immediate" if manual else "background")
        if failure in {"download", "verify"}:
            return None, failure == "download"
        return job, False

    def handoff(*_: Any) -> bool:
        if manual:
            assert prefs._load_preferences()["interactive_update_token"] == job.token
        calls.append("handoff")
        return failure != "handoff"

    def schedule(delay: float, callback: Callable[[], None]) -> None:
        scheduled.append(delay)
        if delay == 0:
            callback()

    monkeypatch.setattr(self_update, "stage_update", stage)
    monkeypatch.setattr(self_update, "handoff", handoff)
    desktop.prepare(
        job.install,
        job.old_version,
        ReleaseInfo(job.version, "", ""),
        manual=manual,
        schedule=schedule,
        busy=lambda: True,
        quit_app=lambda: calls.append("quit"),
        show_failure=lambda: calls.append("failure"),
    )
    assert calls[0] == ("immediate" if manual else "background")
    if failure in {"download", "verify"}:
        assert calls[1:] == (["failure"] if manual else [])
    elif not manual:
        assert scheduled == [0, 60]
        assert calls == ["background"]
    else:
        assert scheduled == [0]
        assert calls[1:] == ["handoff", "failure" if failure else "quit"]


def test_moving_into_place_retries_while_a_scanner_holds_the_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready = tmp_path / "ready"
    ready.mkdir()
    rename = Path.rename
    attempts: list[Path] = []

    def flaky(self: Path, target: Path) -> Path:
        attempts.append(self)
        if len(attempts) == 1:
            raise PermissionError("in use")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", flaky)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    self_update._move_into_place(ready, tmp_path / "usage")
    assert len(attempts) == 2 and (tmp_path / "usage").is_dir()


def test_windows_update_is_healthy_only_after_the_panel_loads(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wintray import update as wintray_update

    job = staged_job
    scheduled: list[Callable[[], None]] = []
    reported: list[self_update.Update] = []

    def report(update: self_update.Update) -> bool:
        reported.append(update)
        return False

    monkeypatch.setattr(desktop, "start", lambda *_: desktop.Startup(job=job))
    monkeypatch.setattr(wintray_update, "_later", lambda _, callback: scheduled.append(callback))
    monkeypatch.setattr(self_update, "report_healthy", report)
    controller = SimpleNamespace(
        language="en", _native_ready=False, stopping=SimpleNamespace(is_set=lambda: False)
    )
    setup = wintray_update.startup(controller, job.version, {})
    assert setup is not None
    setup(SimpleNamespace(visible=False))
    scheduled.pop()()
    assert not reported
    controller._native_ready = True
    scheduled.pop()()
    assert reported == [job] and not scheduled

    # A panel that never loads stops being checked, so the helper rolls back.
    controller._native_ready = False
    monkeypatch.setattr(self_update, "HEALTH_TIMEOUT", 0)
    setup(SimpleNamespace(visible=False))
    scheduled.pop()()
    assert reported == [job] and not scheduled


@pytest.mark.parametrize("status", ["applying", "rolling_back", "rollback_failed"])
@pytest.mark.parametrize("new_version", [True, False])
def test_ordinary_startup_recovers_interrupted_swap(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch, status: str, new_version: bool
) -> None:
    job = staged_job
    state_version = job.version if new_version else job.old_version
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(self_update.executable(job.install, "win32")))
    _bundle(job.backup)
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state({"job": asdict(job), "status": status, "version": job.version})

    self_update.recover_startup(state_version)

    state = self_update._read_state()
    assert state["status"] == ("healthy" if new_version else "failed")
    assert state.get("failed_versions", []) == ([] if new_version else [job.version])
    assert state["cleanup"][str(job.install)] == [job.stage.name, job.backup.name]
    assert job.install.exists() and job.backup.exists() and job.stage.exists()
    self_update.cleanup(job.install)
    assert job.install.exists() and not job.backup.exists() and not job.stage.exists()


def test_installing_another_version_by_hand_ends_a_failed_rollback(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = staged_job
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(self_update.executable(job.install, "win32")))
    _bundle(job.backup)
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state(
        {"job": asdict(job), "status": "rollback_failed", "version": job.version}
    )

    assert self_update.recover_startup("9.0.0") is None

    assert not self_update._live_reservation(self_update._read_state())
    self_update.cleanup(job.install)
    assert job.install.exists() and not job.backup.exists() and not job.stage.exists()


@pytest.mark.parametrize("reason", ["locked", "other_install"])
def test_startup_recovery_respects_live_helper_and_install_identity(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    job = staged_job
    target = job.install.with_name("other") if reason == "other_install" else job.install
    version = job.version
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(self_update.executable(target, "win32")))
    self_update.STATE_PATH.parent.mkdir(parents=True)
    original = {"job": asdict(job), "status": "applying", "version": job.version}
    self_update._write_state(original)
    if reason == "locked":
        with self_update._lock():
            self_update.recover_startup(version)
    else:
        self_update.recover_startup(version)
    assert self_update._read_state() == original


@pytest.mark.parametrize("value", [None, False, 1, "true", True])
def test_auto_update_requires_explicit_true(value: object) -> None:
    data = {} if value is None else {"auto_update": value}
    from menubar.prefs import _auto_update_enabled

    assert _auto_update_enabled(data) is (value is True)


def test_manual_start_keeps_whats_new(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(sys, "argv", ["usage"])
    monkeypatch.setattr(self_update, "installed_bundle", lambda: None)
    state = desktop.start("1.0.0", lambda: calls.append("What's New"))
    assert state.job is None and state.pending_notice is None
    assert calls == ["What's New"]


@pytest.mark.parametrize(("argument", "code"), [([], 0), (["1.1.0"], 0), (["1.0.0"], 1)])
def test_version_command_never_enters_desktop(
    monkeypatch: pytest.MonkeyPatch, argument: list[str], code: int
) -> None:
    monkeypatch.setattr(sys, "argv", ["usage", "--version", *argument])
    monkeypatch.setattr(app_version, "current_version", lambda: "1.1.0")
    monkeypatch.setattr(main, "_self_heal", lambda: pytest.fail("started desktop"))
    with pytest.raises(SystemExit) as result:
        main.main()
    assert result.value.code == code


def test_verify_new_version_runs_executable_with_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _bundle(tmp_path / "usage")

    def reject(argv: list[str], **kwargs: Any) -> None:
        assert argv == [str(target / "usage.exe"), "--version", "1.1.0"]
        assert kwargs["check"] and kwargs["timeout"] == 30
        raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(subprocess, "run", reject)
    with pytest.raises(subprocess.CalledProcessError):
        self_update._verify_bundle(target, "1.1.0", "win32")


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS ditto")
def test_macos_archive_preserves_framework_style_links_and_modes(tmp_path: Path) -> None:
    original = _bundle(tmp_path / "source" / "usage.app", "darwin")
    binary = self_update.executable(original, "darwin")
    binary.chmod(0o751)
    (binary.parent / "link").symlink_to("usage")
    archive = tmp_path / "bundle.zip"
    stage = tmp_path / "stage"
    stage.mkdir()
    subprocess.run(
        ["/usr/bin/ditto", "-c", "-k", "--keepParent", str(original), str(archive)],
        check=True,
        timeout=10,
    )
    bundle = self_update._unpack(archive, stage, "darwin")
    extracted = self_update.executable(bundle, "darwin")
    assert extracted.stat().st_mode & 0o777 == 0o751
    assert (extracted.parent / "link").readlink() == Path("usage")


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_handoff_uses_the_staged_executable_and_detaches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    target = _bundle(tmp_path / ("usage.app" if platform == "darwin" else "usage"), platform)
    job = self_update.Update(str(target), "1.0.0", "1.1.0", "token", os.getpid())
    source = _bundle(job.source(platform), platform)
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state({"status": "staged", "job": asdict(job)})
    started: list[tuple[list[str], dict[str, Any]]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda argv, **kwargs: started.append((argv, kwargs)))
    assert self_update.handoff(job, platform)
    ((argv, kwargs),) = started
    assert argv == [str(self_update.executable(source, platform)), "apply-update", job.token]
    assert kwargs["cwd"] == job.stage and kwargs["stdin"] == subprocess.DEVNULL
    if platform == "win32":
        assert kwargs["creationflags"] == 0x00000008 | 0x00000200
    else:
        assert kwargs["start_new_session"] is True
    assert self_update._read_state()["status"] == "handoff"


def test_cleanup_retries_artifacts_it_could_not_remove(
    staged_job: self_update.Update, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = staged_job
    job.backup.mkdir()
    self_update.STATE_PATH.parent.mkdir(parents=True)
    self_update._write_state(
        {
            "status": "healthy",
            "cleanup": {job.target: [job.stage.name, job.backup.name]},
        }
    )
    real_remove = shutil.rmtree

    def remove(path: Path) -> None:
        if path == job.backup:
            raise PermissionError("Bundle is busy")
        real_remove(path)

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", remove)
        self_update.cleanup(job.install)
    assert self_update._read_state()["cleanup"][job.target] == [job.backup.name]
    assert job.backup.exists() and not job.stage.exists()
    self_update.cleanup(job.install)
    assert not job.backup.exists()


def test_releasing_old_check_does_not_allow_a_second_download(
    tmp_path: Path, assets: tuple[dict[str, Any], list[str]]
) -> None:
    target = _bundle(tmp_path / "usage")
    job, _ = _stage(target)
    assert job is not None
    assert _stage(target, "1.2.0", manual=True) == (None, False)
    assert len(assets[1]) == 2
