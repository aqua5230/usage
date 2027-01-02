# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Stage and hand off an update without loading either desktop UI."""

from __future__ import annotations

import hashlib
import http.client
import json
import logging
import ntpath
import os
import plistlib
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, cast

from usage_common.file_lock import LockTimeout, exclusive_file_lock
from usage_common.subprocess_utils import hidden_console_kwargs

if TYPE_CHECKING:
    from collections.abc import Iterator

    from updates.checker import ReleaseInfo

logger = logging.getLogger(__name__)
STATE_PATH = Path.home() / ".usage" / "update_state.json"
RELEASE_ROOT = "https://github.com/aqua5230/usage/releases"
STAGE_PREFIX = ".usage-update-"
BACKUP_PREFIX = ".usage-backup-"
MAX_DOWNLOAD = 200_000_000
DOWNLOAD_TIMEOUT = 300
EXIT_TIMEOUT = 30
HEALTH_TIMEOUT = 90
BUNDLE_ID = "com.lollapalooza.usage"
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+.][a-zA-Z0-9]+(?:[-+.][a-zA-Z0-9]+)*)?")


class InvalidUpdate(ValueError):
    """An update cannot be safely installed."""


class DownloadInterrupted(OSError):
    """The download can be retried on the next check."""


def _version_ok(version: str) -> bool:
    return len(version) <= 80 and _VERSION.fullmatch(version) is not None


def asset_url(version: str, platform: str) -> str:
    if not _version_ok(version):
        raise InvalidUpdate("Invalid release version")
    name = "usage.app.zip" if platform == "darwin" else "usage-windows.zip"
    return f"{RELEASE_ROOT}/download/v{version}/{name}"


def release_page(version: str) -> str:
    return f"{RELEASE_ROOT}/tag/v{version}"


def old_enough(published_at: object, now: datetime | None = None) -> bool:
    if not isinstance(published_at, str):
        return False
    try:
        published = datetime.fromisoformat(published_at)
        return published.tzinfo is not None and (now or datetime.now(UTC)) - published >= timedelta(
            hours=24
        )
    except (ValueError, OverflowError):
        return False


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _directory(path: Path) -> bool:
    return not _is_link(path) and path.is_dir()


def executable(bundle: Path, platform: str) -> Path:
    return bundle / ("Contents/MacOS/usage" if platform == "darwin" else "usage.exe")


def _bundle_ok(bundle: Path, platform: str) -> bool:
    binary = executable(bundle, platform)
    if not _directory(bundle) or not binary.is_file() or _is_link(binary):
        return False
    if platform == "darwin":
        return (
            bundle.suffix.lower() == ".app"
            and _directory(bundle / "Contents")
            and _directory(binary.parent)
            and (bundle / "Contents/Info.plist").is_file()
        )
    return platform == "win32" and _directory(bundle / "_internal")


def eligible(bundle: Path, platform: str) -> bool:
    try:
        # Check both spellings so a symlink cannot hide a dev or translocated build.
        resolved = bundle.resolve()
        for path in (bundle, resolved):
            parts = {part.casefold() for part in path.parts}
            if (
                "dist" in parts
                or (platform == "darwin" and "apptranslocation" in parts)
                or any(part.startswith((STAGE_PREFIX, BACKUP_PREFIX)) for part in parts)
            ):
                return False
        if not _bundle_ok(bundle, platform):
            return False
        return _writable(bundle, platform) and _writable(bundle.parent, platform)
    except (OSError, RuntimeError, ValueError):
        return False


def _writable(directory: Path, platform: str) -> bool:
    if not os.access(directory, os.W_OK | os.X_OK):
        return False
    if platform == sys.platform == "win32":
        # os.access checks the read-only attribute rather than the ACL on Windows.
        with tempfile.TemporaryFile(dir=directory, prefix=".usage-write-"):
            pass
    return True


def installed_bundle() -> Path | None:
    if not getattr(sys, "frozen", False) or sys.platform not in {"darwin", "win32"}:
        return None
    binary = Path(sys.executable)
    bundle = binary.parents[2] if sys.platform == "darwin" else binary.parent
    if _running_from(bundle, sys.platform) and eligible(bundle, sys.platform):
        return bundle.resolve()
    return None


def _running_from(bundle: Path, platform: str) -> bool:
    binary = Path(sys.executable)
    launcher = executable(bundle, platform)
    if platform == "darwin":
        # py2app can report the bundled Python executable instead of the launcher.
        return (
            binary.parent.resolve() == launcher.parent.resolve()
            and binary.name in {"usage", "python"}
            and binary.resolve().is_relative_to(bundle.resolve())
        )
    return binary.resolve() == launcher.resolve()


class _AssetRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        url = urllib.parse.urlsplit(newurl)
        if url.scheme != "https" or url.netloc not in {
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        }:
            raise InvalidUpdate("Unexpected release asset redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str, destination: Path, limit: int) -> str:
    opener = urllib.request.build_opener(_AssetRedirects())
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT
    digest = hashlib.sha256()
    size = 0
    try:
        response = opener.open(url, timeout=15)
    except (OSError, http.client.HTTPException) as exc:
        raise DownloadInterrupted(str(exc)) from exc
    with response, destination.open("xb") as file:
        length = response.headers.get("Content-Length")
        expected = int(length) if length and length.isdecimal() else None
        if expected is not None and expected > limit:
            raise InvalidUpdate("Download exceeds its size limit")
        while True:
            try:
                chunk = response.read1(min(1024 * 1024, limit - size + 1))
            except (OSError, http.client.HTTPException) as exc:
                raise DownloadInterrupted(str(exc)) from exc
            if not chunk:
                break
            size += len(chunk)
            if size > limit:
                raise InvalidUpdate("Download exceeds its size limit")
            if time.monotonic() >= deadline:
                raise DownloadInterrupted("Download timed out")
            digest.update(chunk)
            file.write(chunk)
        if expected is not None and size != expected:
            raise DownloadInterrupted("Incomplete download")
    return digest.hexdigest()


def _unpack(archive: Path, stage: Path, platform: str) -> Path:
    name = "usage.app" if platform == "darwin" else "usage-windows"
    with zipfile.ZipFile(archive) as zipped:
        paths: set[PurePosixPath] = set()
        links: set[PurePosixPath] = set()
        for member in zipped.infolist():
            raw = member.orig_filename
            path = PurePosixPath(raw)
            if (
                not path.parts
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in raw
                or ":" in raw
                or "\0" in raw
                or path.parts[0] not in ({name, "__MACOSX"} if platform == "darwin" else {name})
            ):
                raise InvalidUpdate("Unsafe ZIP entry")
            paths.add(path)
            is_link = stat.S_ISLNK(member.external_attr >> 16)
            if platform == "win32":
                if is_link or any(
                    part.endswith((" ", ".")) or ntpath.isreserved(part) for part in path.parts
                ):
                    raise InvalidUpdate("Unsafe Windows ZIP entry")
            elif is_link:
                # Framework links must stay within the expanded app, including while ditto
                # is extracting it. Reject a link that leaves the bundle even temporarily.
                if member.file_size > 4096:
                    raise InvalidUpdate("Invalid bundle link")
                link = PurePosixPath(zipped.read(member).decode("utf-8"))
                depth = len(path.parts) - 1
                if link.is_absolute():
                    raise InvalidUpdate("Absolute bundle link")
                for part in link.parts:
                    depth += -1 if part == ".." else 1
                    if depth < 1:
                        raise InvalidUpdate("Bundle link escapes the app")
                links.add(path)
        if links and any(not links.isdisjoint(path.parents) for path in paths):
            raise InvalidUpdate("Archive writes through a bundle link")
        if platform == "win32":
            zipped.extractall(stage)
        else:
            subprocess.run(
                ["/usr/bin/ditto", "-x", "-k", str(archive), str(stage)], check=True, timeout=120
            )
    return stage / name


def _child_env(platform: str) -> dict[str, str]:
    env = os.environ.copy()
    if platform == "win32":
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    else:
        for key in (
            "PYTHONHOME",
            "PYTHONPATH",
            "PYTHONEXECUTABLE",
            "__PYVENV_LAUNCHER__",
            "RESOURCEPATH",
            "ARGVZERO",
            "EXECUTABLEPATH",
        ):
            env.pop(key, None)
    return env


def _verify_bundle(bundle: Path, version: str, platform: str) -> None:
    if not _bundle_ok(bundle, platform):
        raise InvalidUpdate("Incomplete application bundle")
    if platform == "darwin":
        subprocess.run(
            ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(bundle)],
            check=True,
            timeout=60,
        )
        with (bundle / "Contents/Info.plist").open("rb") as file:
            info = plistlib.load(file)
        if (
            not isinstance(info, dict)
            or info.get("CFBundleIdentifier") != BUNDLE_ID
            or info.get("CFBundleShortVersionString") != version
            or info.get("CFBundleExecutable") != "usage"
        ):
            raise InvalidUpdate("Unexpected bundle identity or version")
    # Windows is a windowed executable and may not have stdout. The expected
    # version is passed to its --version entry point, which checks it via exit status.
    subprocess.run(
        [str(executable(bundle, platform)), "--version", version],
        check=True,
        timeout=30,
        env=_child_env(platform),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **hidden_console_kwargs(),
    )


def _read_state() -> dict[str, Any]:
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(state, dict):
        raise InvalidUpdate("Invalid update state")
    return state


def _write_state(state: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=STATE_PATH.parent, prefix="update-state-", delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            json.dump(state, file)
            file.close()
            for attempt in range(10):
                try:
                    temporary.replace(STATE_PATH)
                    break
                except PermissionError:
                    if attempt == 9:
                        raise
                    time.sleep(0.02)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def _lock(name: str = "update", timeout: float = 0) -> Iterator[None]:
    path = STATE_PATH.with_name(f"{name}.lock")
    with exclusive_file_lock(path, timeout_s=timeout, required=True):
        yield


def _trash_names(state: dict[str, Any], target: Path) -> list[str]:
    return cast(list[str], state.setdefault("cleanup", {}).setdefault(str(target), []))


def _remove_artifact(parent: Path, name: str) -> None:
    prefix = next((p for p in (STAGE_PREFIX, BACKUP_PREFIX) if name.startswith(p)), "")
    if not prefix or not _version_ok(name.removeprefix(prefix)):
        return
    path = parent / name
    if _directory(path):
        shutil.rmtree(path)


def cleanup(target: Path) -> None:
    """Retry cleanup for this installation after an ordinary startup."""
    try:
        with _lock():
            state = _read_state()
            if _live_reservation(state):
                return
            names = state.get("cleanup", {}).get(str(target), [])
            if not names:
                return
            for name in names[:]:
                try:
                    _remove_artifact(target.parent, name)
                except OSError:
                    logger.warning("Could not remove update artifact %s", name, exc_info=True)
                else:
                    names.remove(name)
            _write_state(state)
    except LockTimeout:
        return
    except (OSError, ValueError):
        logger.warning("Could not clean up update artifacts", exc_info=True)


@dataclass(frozen=True)
class Update:
    target: str
    old_version: str
    version: str
    token: str
    old_pid: int

    @property
    def install(self) -> Path:
        return Path(self.target)

    @property
    def stage(self) -> Path:
        return self.install.with_name(STAGE_PREFIX + self.version)

    @property
    def backup(self) -> Path:
        return self.install.with_name(BACKUP_PREFIX + self.old_version)

    def source(self, platform: str) -> Path:
        return self.stage / ("usage.app" if platform == "darwin" else "usage-windows")


def _mark_failed(state: dict[str, Any], version: str, *, status: str = "failed") -> None:
    failed = state.setdefault("failed_versions", [])
    if version not in failed:
        failed.append(version)
    state.update(version=version, status=status)
    _write_state(state)


def _live_reservation(state: dict[str, Any]) -> bool:
    status = state.get("status")
    if status in {"applying", "rolling_back", "rollback_failed"}:
        return True  # The backup may be the only intact installation.
    if status == "handoff":
        return time.time() - float(state["handoff_at"]) < EXIT_TIMEOUT + 30
    return status == "staged" and process_running(state["job"]["old_pid"])


def stage_update(
    target: Path, old_version: str, release: ReleaseInfo, *, manual: bool, platform: str
) -> tuple[Update | None, bool]:
    """Return a staged update and whether a transient failure should be retried."""
    version = release.version
    if (
        not eligible(target, platform)
        or not _version_ok(version)
        or not _version_ok(old_version)
        or (not manual and not old_enough(release.published_at))
    ):
        return None, False
    job = Update(str(target), old_version, version, secrets.token_hex(16), os.getpid())
    try:
        with _lock():
            state = _read_state()
            if _live_reservation(state) or (
                not manual and version in state.get("failed_versions", [])
            ):
                return None, False
            names = _trash_names(state, target)
            if job.stage.name in names:
                _remove_artifact(target.parent, job.stage.name)
            job.stage.mkdir(mode=0o700)
            if job.stage.name not in names:
                names.append(job.stage.name)
                _write_state(state)
            url = asset_url(version, platform)
            archive = job.stage / "bundle.zip"
            try:
                _hide_stage(job.stage)
                checksum = job.stage / "checksum"
                _download(url + ".sha256", checksum, 1024)
                expected = checksum.read_text(encoding="ascii").split()
                if len(expected) != 2 or expected[1] != url.rsplit("/", 1)[-1]:
                    raise InvalidUpdate("Invalid checksum file")
                actual = _download(url, archive, MAX_DOWNLOAD)
                if actual != expected[0].lower():
                    raise InvalidUpdate("SHA-256 mismatch")
                _verify_bundle(_unpack(archive, job.stage, platform), version, platform)
            except DownloadInterrupted:
                logger.warning("Update %s download interrupted", version, exc_info=True)
                return None, True
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
                zipfile.BadZipFile,
            ):
                logger.warning("Could not stage update %s", version, exc_info=True)
                _mark_failed(state, version)
                return None, False
            finally:
                archive.unlink(missing_ok=True)
            state.update(job=asdict(job), version=version, status="staged")
            _write_state(state)
            return job, False
    except LockTimeout:
        return None, False
    except (OSError, ValueError):
        logger.warning("Could not prepare update %s", version, exc_info=True)
        return None, True


def discard(job: Update) -> None:
    try:
        with _lock(timeout=1):
            state = _read_state()
            if state.get("job") == asdict(job) and state.get("status") == "staged":
                state["status"] = "cancelled"
                _write_state(state)
    except (OSError, ValueError):
        logger.warning("Could not cancel staged update", exc_info=True)


def handoff(job: Update, platform: str) -> bool:
    try:
        with _lock(timeout=1):
            state = _read_state()
            if state.get("job") != asdict(job) or state.get("status") != "staged":
                return False
            if (
                not eligible(job.install, platform)
                or not _directory(job.stage)
                or not _bundle_ok(job.source(platform), platform)
            ):
                _mark_failed(state, job.version)
                return False
            state.update(status="handoff", handoff_at=time.time())
            _write_state(state)
            flags: dict[str, Any] = {"start_new_session": True}
            if platform == "win32":
                flags = {"creationflags": 0x00000008 | 0x00000200}  # Detached, new process group.
            try:
                subprocess.Popen(
                    [str(executable(job.source(platform), platform)), "apply-update", job.token],
                    cwd=job.stage,
                    env=_child_env(platform),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **flags,
                )
            except OSError:
                _mark_failed(state, job.version)
                raise
            return True
    except (OSError, ValueError):
        discard(job)
        logger.warning("Could not start update helper", exc_info=True)
        return False


# Platform process primitives are kept out of the replacement transaction.
def _hide_stage(path: Path) -> None:
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.SetFileAttributesW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
        if not kernel.SetFileAttributesW(str(path), 0x2):  # FILE_ATTRIBUTE_HIDDEN
            raise ctypes.WinError(ctypes.get_last_error())


def process_running(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() != 87  # ERROR_INVALID_PARAMETER: PID is gone.
        try:
            return int(kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0)) != 0
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_for_exit(pid: int) -> None:
    deadline = time.monotonic() + EXIT_TIMEOUT
    while process_running(pid):
        if time.monotonic() >= deadline:
            raise TimeoutError("Old instance did not exit")
        time.sleep(0.25)


def _copy_bundle(source: Path, target: Path, platform: str) -> None:
    if platform == "darwin":
        subprocess.run(["/usr/bin/ditto", str(source), str(target)], check=True, timeout=120)
    else:
        shutil.copytree(source, target)


def _move_into_place(ready: Path, target: Path) -> None:
    # Windows refuses the rename while a virus scanner still holds a fresh copy open.
    deadline = time.monotonic() + 5
    while True:
        try:
            ready.rename(target)
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.25)


def _launch(target: Path, platform: str, token: str | None = None) -> subprocess.Popen[bytes]:
    args = [str(executable(target, platform))]
    if platform == "darwin":
        args = ["/usr/bin/open", "-g", "-n", "-a", str(target)]
    if token is not None:
        if platform == "darwin":
            # -W tracks the launched instance even if it dies before importing Python.
            args[1:1] = ["-W"]
            args.append("--args")
        args.extend(["--update-restart", token])
    return subprocess.Popen(
        args,
        env=_child_env(platform),
        cwd=target.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **hidden_console_kwargs(),
    )


def _mac_app_pids(bundle: Path) -> list[int]:
    import ctypes

    libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
    libproc.proc_listpids.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int]
    libproc.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    all_pids = 1
    size = libproc.proc_listpids(all_pids, 0, None, 0)
    if size <= 0:
        raise OSError("Could not list macOS processes")
    pids = (ctypes.c_int * (size // ctypes.sizeof(ctypes.c_int) + 64))()
    used = libproc.proc_listpids(all_pids, 0, pids, ctypes.sizeof(pids))
    if used <= 0:
        raise OSError("Could not read macOS process IDs")
    path = ctypes.create_string_buffer(4096)
    launcher = executable(bundle, "darwin")
    expected = {os.fsencode(path.resolve()) for path in (launcher, launcher.with_name("python"))}
    return [
        pid
        for pid in pids[: used // ctypes.sizeof(ctypes.c_int)]
        if pid > 0 and libproc.proc_pidpath(pid, path, len(path)) > 0 and path.value in expected
    ]


def _stop_new(process: subprocess.Popen[bytes], job: Update, platform: str) -> None:
    if process.poll() is None:
        process.kill()
        process.wait(timeout=5)
    if platform == "darwin":
        # open is a launcher. Match the installed executable's full path,
        # which excludes the staged helper and other installations.
        for pid in _mac_app_pids(job.install):
            with suppress(ProcessLookupError):
                os.kill(pid, 9)
            _wait_for_exit(pid)


def _confirmed(state: dict[str, Any], job: Update) -> bool:
    return state.get("status") == "healthy" and state.get("job") == asdict(job)


def _wait_for_health(process: subprocess.Popen[bytes], job: Update, deadline: float) -> None:
    while not _confirmed(_read_state(), job):
        if process.poll() is not None or time.monotonic() >= deadline:
            with _lock("update-state", timeout=5):
                state = _read_state()
                if _confirmed(state, job):
                    return
                state["status"] = "rolling_back"
                _write_state(state)
            raise TimeoutError("New instance did not report a healthy startup")
        time.sleep(0.25)


def _replace(job: Update, platform: str, state: dict[str, Any]) -> bool:
    moved = False
    process = None
    target, backup = job.install, job.backup
    try:
        _wait_for_exit(job.old_pid)
        if backup.exists() or _is_link(backup):
            raise InvalidUpdate("Backup location already exists")
        # Finish the slow copy first, so an interruption leaves the installation missing
        # only if it lands between the two renames.
        ready = job.stage / "ready"
        _copy_bundle(job.source(platform), ready, platform)
        state["status"] = "applying"
        _trash_names(state, target).append(backup.name)
        _write_state(state)
        target.rename(backup)
        moved = True
        _move_into_place(ready, target)
        deadline = time.monotonic() + HEALTH_TIMEOUT
        state["health_deadline"] = deadline
        _write_state(state)
        process = _launch(target, platform, job.token)
        _wait_for_health(process, job, deadline)
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("Update %s failed", job.version, exc_info=True)
        rejected = job.stage / "rejected"
        try:
            if moved:
                if process is not None:
                    _stop_new(process, job, platform)
                if target.exists():
                    target.rename(rejected)
                backup.rename(target)
        except (OSError, ValueError, subprocess.SubprocessError):
            logger.error("Update rollback could not restore %s", target, exc_info=True)
            _mark_failed(state, job.version, status="rollback_failed")
            return False
        try:
            _mark_failed(state, job.version)
        finally:
            if moved or not process_running(job.old_pid):
                try:
                    _launch(target, platform)
                except (OSError, subprocess.SubprocessError):
                    logger.error(
                        "Could not relaunch restored installation %s", target, exc_info=True
                    )
        if _directory(rejected):
            try:
                shutil.rmtree(rejected)
            except OSError:
                logger.warning("Could not remove rejected update at %s", rejected, exc_info=True)
        return False


def apply_update(token: str, version: str) -> bool:
    """Only the staged executable for the reserved transaction can make the swap."""
    try:
        with _lock(timeout=10):
            state = _read_state()
            if state.get("status") != "handoff":
                return False
            job = Update(**state["job"])
            platform = sys.platform
            source = job.source(platform)
            if (
                not getattr(sys, "frozen", False)
                or not _version_ok(job.version)
                or not _version_ok(job.old_version)
                or job.version != version
                or job.token != token
                or type(job.old_pid) is not int
                or job.old_pid <= 0
                or job.old_pid == os.getpid()
                or not job.install.is_absolute()
                or job.install.resolve() != job.install
                or not eligible(job.install, platform)
                or not _directory(job.stage)
                or not _bundle_ok(source, platform)
                or not _running_from(source, platform)
            ):
                raise InvalidUpdate("Invalid update handoff")
            return _replace(job, platform, state)
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Invalid or unsuccessful update handoff", exc_info=True)
        return False


def startup_job(version: str, token: str | None) -> Update | None:
    if not token or (target := installed_bundle()) is None:
        return None
    try:
        state = _read_state()
        if state.get("status") == "applying":
            job = Update(**state["job"])
            if job.token == token and job.version == version and job.install == target:
                return job
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Could not read update startup state", exc_info=True)
    return None


def recover_startup(version: str) -> Update | None:
    """Settle an interrupted swap when the installed copy can run again."""
    if not getattr(sys, "frozen", False) or sys.platform not in {"darwin", "win32"}:
        return None
    try:
        with _lock():
            state = _read_state()
            if state.get("status") not in {"applying", "rolling_back", "rollback_failed"}:
                return None
            job = Update(**state["job"])
            if (
                not job.install.is_absolute()
                or job.install.resolve() != job.install
                or not _running_from(job.install, sys.platform)
                or not _version_ok(job.version)
                or not _version_ok(job.old_version)
                or not _version_ok(version)
            ):
                return None
            names = _trash_names(state, job.install)
            for name in (job.stage.name, job.backup.name):
                if name not in names:
                    names.append(name)
            if version == job.version:
                failed = state.get("failed_versions", [])
                if job.version in failed:
                    failed.remove(job.version)
                state.update(version=version, status="healthy")
                _write_state(state)
                return job
            else:
                # The old version, or any other the user installed by hand since.
                _mark_failed(state, job.version)
    except LockTimeout:
        return None
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("Could not settle interrupted update", exc_info=True)
    return None


def report_healthy(job: Update) -> bool:
    try:
        with _lock("update-state", timeout=5):
            state = _read_state()
            if (
                state.get("status") == "applying"
                and state.get("job") == asdict(job)
                and time.monotonic() < state.get("health_deadline", 0)
            ):
                state["status"] = "healthy"
                _write_state(state)
                return True
    except (OSError, ValueError):
        logger.warning("Could not confirm update startup", exc_info=True)
    return False
