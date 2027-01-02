from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import ResumeHookPaths, SetupHookPaths, TerseHookPaths
from tests.helpers import patch_resume_hook_paths as _patch_resume_hook_paths
from tests.helpers import patch_setup_hook_paths as _patch_setup_hook_paths
from tests.helpers import patch_terse_hook_paths as _patch_terse_hook_paths
from tests.home_guard import HomeGuard

_HOME_GUARD = HomeGuard(Path.home())
sys.addaudithook(_HOME_GUARD.audit)


def pytest_collection_finish() -> None:
    # Importing ui.tables picks the display language from the real preferences.
    _HOME_GUARD.take()


@pytest.fixture(autouse=True)
def _keep_out_of_real_home() -> Iterator[None]:
    yield
    if seen := _HOME_GUARD.take():
        pytest.fail(
            "This test, or a thread an earlier test left running, touched the real home folder. "
            "Point the path at tmp_path instead.\n" + "\n".join(seen),
            pytrace=False,
        )


# These modules import PyObjC-backed code (menubar, login_item, panels.web_panel)
# at module level, so they can only be collected on macOS.
collect_ignore = (
    []
    if sys.platform == "darwin"
    else [
        "test_analyzer_pipeline.py",
        "test_compact_cards.py",
        "test_login_item.py",
        "test_menubar.py",
        "test_menubar_notify.py",
        "test_muse_review_regressions.py",
        "test_panels.py",
        "test_web_panel_payload.py",
    ]
)


@pytest.fixture(autouse=True)
def _isolate_desktop_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    from loaders import claude_desktop

    monkeypatch.setattr(claude_desktop, "desktop_history_paths", lambda: ())


@pytest.fixture(autouse=True)
def _isolate_google_reachability(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the agy offline check from opening a real TCP connection to Google."""
    from loaders import agy_quota_probe
    from quota import agy_window_keeper

    monkeypatch.setattr(agy_quota_probe, "google_auth_reachable", lambda: True)
    monkeypatch.setattr(agy_window_keeper, "google_auth_reachable", lambda: True)


@pytest.fixture(autouse=True)
def _isolate_no_browser_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep agy env tests from writing shims into the real ~/.usage/no-browser."""
    import usage_common.no_browser as no_browser

    monkeypatch.setattr(no_browser, "NO_BROWSER_DIR", tmp_path / "no-browser")


@pytest.fixture(autouse=True)
def _isolate_log_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep every test out of the real ~/Library/Logs/usage directory.

    ``main.main()`` calls ``_setup_logging()``, so any test that exercises it
    attaches a RotatingFileHandler to the root logger. Without this the handler
    points at the user's real log file and every later test writes into it.
    """
    import usage_common.usage_logging as usage_logging

    monkeypatch.setattr(usage_logging, "LOG_DIR", tmp_path / "logs")


@pytest.fixture(autouse=True)
def _isolate_claude_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Keep dynamic Claude Code paths out of the user's real config directory."""
    from loaders import claude_paths

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    claude_paths.cache_clear()
    yield
    claude_paths.cache_clear()


@pytest.fixture(autouse=True)
def _isolate_muse_sessions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep detectors and history scans out of real Muse journals."""
    from loaders import muse_loader

    monkeypatch.setattr(muse_loader, "MUSE_SESSIONS_DIR", tmp_path / "muse-sessions")


@pytest.fixture(autouse=True)
def _isolate_user_state_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Keep shared startup workers out of the user's real config directories."""
    from analyzer import (
        diagnosis_snapshot,
        history_persist,
        report_habits_cache,
        reporter,
        subscription,
        usage_snapshot,
    )
    from installer import claude_pane, session_hooks, setup_hook
    from loaders import (
        cache_quarantine,
        claude_scratchpads,
        codex_reset_credits,
        grok_loader,
        history_loader,
    )
    from menubar import reset_notifications
    from quota import early_reset, model_registry, quota_snapshot
    from updates import self_update
    from usage_app import maintenance
    from usage_common import prefs, pricing, project_resolver, service_status
    from usage_hooks import (
        usage_quota_aware,
        usage_session_resume,
        usage_statusline,
        usage_statusline_codex,
    )

    state_dir = tmp_path / "user-state"
    monkeypatch.setattr(self_update, "STATE_PATH", state_dir / "update_state.json")
    monkeypatch.setattr(subscription, "CODEX_AUTH", state_dir / "codex" / "auth.json")
    monkeypatch.setattr(
        history_loader, "HISTORY_CACHE_PATH", state_dir / "history_jsonl_cache.json"
    )
    monkeypatch.setattr(
        claude_scratchpads, "SCRATCHPAD_CACHE_PATH", state_dir / "scratchpad_projects.json"
    )
    claude_scratchpads._reset_cache()
    project_resolver.resolve_project_name.cache_clear()
    project_resolver._resolve_project_name.cache_clear()
    project_resolver.resolve_conversation_project.cache_clear()
    monkeypatch.setattr(setup_hook, "HOOK_TARGET", state_dir / "claude" / "usage-statusline.py")
    monkeypatch.setattr(
        setup_hook, "FORWARDER_TARGET", state_dir / "claude" / "usage-statusline-forwarder.py"
    )
    monkeypatch.setattr(history_persist, "STATE_PATH", state_dir / "history_persist_state.json")
    monkeypatch.setattr(history_persist, "_schedule_next_locked", lambda _delay: None)
    monkeypatch.setattr(history_persist, "detect_agents", lambda: [])
    # A child process would not see these patches and would work on the real home directory.
    for module in (diagnosis_snapshot, history_persist):
        monkeypatch.setattr(module, "run_in_child", maintenance.run_task)
    monkeypatch.setattr(
        report_habits_cache, "HABITS_CACHE_PATH", state_dir / "report_habits_cache.json"
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", state_dir / "year_ledger.json")
    monkeypatch.setattr(reporter, "YEAR_CACHE_PATH", state_dir / "year_cache.json")
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", state_dir / "quarantine")
    monkeypatch.setattr(codex_reset_credits, "CACHE_PATH", state_dir / "codex_reset_credits.json")
    monkeypatch.setattr(codex_reset_credits, "resolve_cli", lambda _name, _fallbacks: None)
    monkeypatch.setattr(codex_reset_credits, "_last_attempt", None)
    monkeypatch.setattr(codex_reset_credits, "_active_probe", None)
    monkeypatch.setattr(early_reset, "STATE_PATH", state_dir / "early_reset_state.json")
    monkeypatch.setattr(
        reset_notifications, "STATE_PATH", state_dir / "reset_notification_state.json"
    )
    monkeypatch.setattr(quota_snapshot, "SNAPSHOT_PATH", state_dir / "quota_snapshot.json")
    monkeypatch.setattr(usage_quota_aware, "QUOTA_SNAPSHOT", state_dir / "quota_snapshot.json")
    monkeypatch.setattr(
        usage_quota_aware, "CLAUDE_STATUS", state_dir / "claude" / "usage-status.json"
    )
    monkeypatch.setattr(usage_quota_aware, "STATE_PATH", state_dir / "quota_aware_state.json")
    monkeypatch.setattr(model_registry, "REGISTRY_PATH", state_dir / "model_registry.json")
    monkeypatch.setattr(
        model_registry, "CODEX_MODELS_CACHE_PATH", state_dir / "codex" / "models_cache.json"
    )
    monkeypatch.setattr(service_status, "SNAPSHOT_PATH", state_dir / "service_status_snapshot.json")
    monkeypatch.setattr(
        usage_quota_aware, "SERVICE_SNAPSHOT", state_dir / "service_status_snapshot.json"
    )
    monkeypatch.setattr(usage_quota_aware, "MODEL_REGISTRY", state_dir / "model_registry.json")
    monkeypatch.setattr(
        session_hooks, "QUOTA_AWARE_HOOK_TARGET", state_dir / "usage-quota-aware.py"
    )
    monkeypatch.setattr(
        session_hooks, "RESUME_HOOK_TARGET", state_dir / "claude" / "usage-session-resume.py"
    )
    monkeypatch.setattr(
        session_hooks, "TERSE_PROMPT_SIDECAR", state_dir / "claude" / "usage-terse-prompt.json"
    )
    monkeypatch.setattr(
        session_hooks, "RESUME_PROMPT_SIDECAR", state_dir / "claude" / "usage-resume-prompt.json"
    )
    monkeypatch.setattr(
        usage_session_resume, "PROMPT_SIDECAR", state_dir / "claude" / "usage-resume-prompt.json"
    )
    monkeypatch.setattr(claude_pane, "INSTALL_DIR", state_dir / "claude-pane" / "usage-dash")
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", state_dir / "usage-preferences.json")
    for hook in (usage_statusline, usage_statusline_codex):
        monkeypatch.setattr(hook, "PREFERENCES_FILE", str(state_dir / "usage-preferences.json"))
    monkeypatch.setattr(grok_loader, "GROK_LOG_PATH", state_dir / "grok" / "grok_log_path")
    monkeypatch.setattr(grok_loader, "GROK_CONFIG_PATH", state_dir / "grok" / "grok_config_path")
    monkeypatch.setattr(grok_loader, "GROK_SESSIONS_DIR", state_dir / "grok" / "grok_sessions_dir")
    monkeypatch.setattr(pricing, "CACHE_PATH", state_dir / "pricing_cache.json")
    monkeypatch.setattr(pricing, "LEGACY_CACHE_PATH", state_dir / "legacy_pricing_cache.json")
    monkeypatch.setattr(
        usage_session_resume, "DIAGNOSIS_SNAPSHOT", state_dir / "usage-diagnosis.json"
    )
    monkeypatch.setattr(
        usage_session_resume, "DIAGNOSIS_STATE", state_dir / "usage-diagnosis-state.json"
    )
    monkeypatch.setattr(
        diagnosis_snapshot,
        "SNAPSHOT_PATH",
        state_dir / "usage-diagnosis.json",
    )
    monkeypatch.setattr(
        usage_snapshot,
        "SNAPSHOT_PATH",
        state_dir / "usage_snapshot.json",
    )
    monkeypatch.setattr(
        service_status,
        "ALERT_STATE_PATH",
        state_dir / "service-alert-state.json",
    )
    monkeypatch.setattr(
        service_status,
        "CLAUDE_STATUS",
        replace(
            service_status.CLAUDE_STATUS,
            cache_path=state_dir / "anthropic-status-cache.json",
        ),
    )
    monkeypatch.setattr(
        service_status,
        "CODEX_STATUS",
        replace(
            service_status.CODEX_STATUS,
            cache_path=state_dir / "openai-status-cache.json",
        ),
    )
    yield
    claude_scratchpads._reset_cache()
    project_resolver.resolve_project_name.cache_clear()
    project_resolver._resolve_project_name.cache_clear()
    project_resolver.resolve_conversation_project.cache_clear()
    # Wait for any credit probe before restoring the paths and CLI lookup.
    if (pending := codex_reset_credits._active_probe) is not None:
        pending.result(timeout=3)


@pytest.fixture(autouse=True)
def _isolate_dispatch_ledger_sources(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep report builds from reading real Codex/Antigravity sessions and quota caches."""
    from adapters import rate_limits
    from loaders import (
        agy_desktop_quota,
        agy_loader,
        agy_quota_probe,
        codex_loader,
        grok_quota_probe,
    )
    from usage_common import ai_activity

    monkeypatch.setattr(ai_activity, "CLAUDE_SESSIONS_DIR", tmp_path / "claude-sessions")
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "codex-home" / "sessions")
    monkeypatch.setattr(codex_loader, "LOGS_DB", tmp_path / "codex-home" / "logs_2.sqlite")
    monkeypatch.setattr(codex_loader, "STATE_DB", tmp_path / "codex-home" / "state_5.sqlite")
    monkeypatch.setattr(
        codex_loader, "ARCHIVED_SESSIONS_DIR", tmp_path / "codex-home" / "archived_sessions"
    )
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", tmp_path / "codex_jsonl_cache.json")
    for name in ("STATUS_FILE", "LEGACY_STATUS_FILE", "TT_STATUS_FILE"):
        monkeypatch.setattr(rate_limits, name, str(tmp_path / name))
    monkeypatch.setattr(grok_quota_probe, "GROK_LOG_PATH", tmp_path / "grok-unified.jsonl")
    monkeypatch.setattr(agy_loader, "AGY_SESSIONS_DIR", tmp_path / "agy-conversations")
    monkeypatch.setattr(agy_loader, "AGY_APP_SESSIONS_DIR", tmp_path / "agy-app-conversations")
    monkeypatch.setattr(agy_loader, "AGY_CACHE_PATH", tmp_path / "agy_db_cache.json")
    monkeypatch.setattr(agy_desktop_quota, "DAEMON_DIR", tmp_path / "agy-daemon")
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", tmp_path / "agy_quota_cache.json")
    monkeypatch.setattr(agy_quota_probe, "AUTH_EXPIRED_PATH", tmp_path / "agy_auth_expired")
    monkeypatch.setattr(agy_quota_probe, "NOT_SIGNED_IN_PATH", tmp_path / "agy_not_signed_in")
    monkeypatch.setattr(agy_quota_probe, "CLI_SIGNED_OUT_PATH", tmp_path / "agy_cli_signed_out")
    monkeypatch.setattr(agy_quota_probe, "_TOKEN_PATH", tmp_path / "antigravity-oauth-token")
    monkeypatch.setattr(agy_quota_probe, "_read_macos_credential", lambda: None)
    monkeypatch.setattr(agy_quota_probe, "_read_windows_credential", lambda: None)
    monkeypatch.setattr(agy_quota_probe, "_probe_via_cli", lambda timeout: None)
    monkeypatch.setattr(agy_quota_probe, "_cli_login_status", lambda agy, timeout: None)


@pytest.fixture(autouse=True)
def _isolate_codex_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Prevent self_heal from writing a user's real Codex, Antigravity or Grok config."""
    from installer import setup_hook

    codex_dir = tmp_path / "codex"
    monkeypatch.setattr(setup_hook, "CODEX_CONFIG", codex_dir / "config.toml")
    monkeypatch.setattr(setup_hook, "CODEX_BACKUP", codex_dir / "usage-backup.json")
    monkeypatch.setattr(setup_hook, "LEGACY_CODEX_BACKUP", codex_dir / "tt-backup.json")
    from installer import codex_statusline

    monkeypatch.setattr(
        codex_statusline, "PROVIDER_TARGET", codex_dir / "usage-statusline-codex.py"
    )
    monkeypatch.setattr(
        codex_statusline, "PROVIDER_STATE", codex_dir / "usage-statusline-provider.json"
    )
    # Never run the real `codex --version`; tests that need a version patch it.
    monkeypatch.setattr(codex_statusline, "codex_version", lambda: None)
    agy_dir = tmp_path / "antigravity-cli"
    monkeypatch.setattr(setup_hook, "AGY_SETTINGS", agy_dir / "settings.json")
    monkeypatch.setattr(setup_hook, "AGY_HOOK_TARGET", agy_dir / "usage-statusline-agy.py")
    monkeypatch.setattr(
        setup_hook,
        "AGY_PREVIOUS_STATUSLINE",
        agy_dir / "usage-previous-statusline.json",
    )
    grok_dir = tmp_path / "grok"
    monkeypatch.setattr(setup_hook, "GROK_SETTINGS", grok_dir / "config.toml")
    monkeypatch.setattr(setup_hook, "GROK_HOOK_TARGET", grok_dir / "usage-statusline-grok.py")
    monkeypatch.setattr(
        setup_hook,
        "GROK_PREVIOUS_STATUSLINE",
        grok_dir / "usage-previous-statusline-grok.json",
    )


@pytest.fixture
def patch_setup_hook_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[..., SetupHookPaths]:
    def factory(**kwargs: Any) -> SetupHookPaths:
        return _patch_setup_hook_paths(monkeypatch, tmp_path, **kwargs)

    return factory


@pytest.fixture
def patch_resume_hook_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[..., ResumeHookPaths]:
    def factory(**kwargs: Any) -> ResumeHookPaths:
        return _patch_resume_hook_paths(monkeypatch, tmp_path, **kwargs)

    return factory


@pytest.fixture
def patch_terse_hook_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Callable[..., TerseHookPaths]:
    def factory(**kwargs: Any) -> TerseHookPaths:
        return _patch_terse_hook_paths(monkeypatch, tmp_path, **kwargs)

    return factory


@pytest.fixture(autouse=True)
def _isolate_keeper_and_trust_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from installer import codex_hook_trust, session_hooks
    from quota import agy_window_keeper, codex_window_keeper, window_keeper

    monkeypatch.setattr(window_keeper, "WINDOW_KEEPER_STATE_PATH", tmp_path / "keeper.json")
    monkeypatch.setattr(
        window_keeper, "KEEPER_CLAUDE_SETTINGS_PATH", tmp_path / "keeper-settings.json"
    )
    monkeypatch.setattr(
        codex_window_keeper, "CODEX_WINDOW_KEEPER_STATE_PATH", tmp_path / "codex-keeper.json"
    )
    monkeypatch.setattr(
        agy_window_keeper, "AGY_WINDOW_KEEPER_STATE_PATH", tmp_path / "agy-keeper.json"
    )
    monkeypatch.setattr(session_hooks, "CODEX_HOOKS_JSON", tmp_path / "codex" / "hooks.json")
    monkeypatch.setattr(codex_hook_trust, "codex_home", lambda: tmp_path / "codex")


@pytest.fixture(autouse=True)
def _isolate_muse_quota(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No test may launch real Muse or access its shared quota snapshot."""
    from loaders import muse_quota_probe

    monkeypatch.setattr(muse_quota_probe, "CACHE_PATH", tmp_path / "muse_quota.json")
    monkeypatch.setattr(muse_quota_probe, "PROBE_DIR", tmp_path / "muse-probe")
    monkeypatch.setattr(muse_quota_probe, "find_muse", lambda: None)
    monkeypatch.setattr(muse_quota_probe, "read_usage", lambda _executable: None)
    monkeypatch.setattr(muse_quota_probe, "_probe_running", False)
    monkeypatch.setattr(muse_quota_probe, "_retry_after", 0.0)
    monkeypatch.setattr(muse_quota_probe, "_last_attempt_session", None)
    monkeypatch.setattr(muse_quota_probe, "_last_check_at", None)
    monkeypatch.setattr(muse_quota_probe, "_plan_ended", False)
    monkeypatch.setattr(muse_quota_probe, "_probe_process", None)
    monkeypatch.setattr(muse_quota_probe, "_probe_shutdown", False)


@pytest.fixture(autouse=True)
def _offline_pricing_fetch(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No test may download the price table. A warm-up thread that outlives its
    test would write the real ~/.usage/pricing_cache.json once the path patch is
    undone, so the fetch is stubbed and a running warm-up is waited for first.
    Tests of the fetch itself restore ``_REAL_FETCH_PRICING`` in test_pricing.py."""
    import time

    from usage_common import pricing

    # Bound to the real clock now: tests may patch time.monotonic with a finite fake.
    monotonic, sleep = time.monotonic, time.sleep
    monkeypatch.setattr(pricing, "_fetch_pricing", lambda: None)
    yield
    deadline = monotonic() + 2.0
    while pricing._pricing_warm_up_in_progress and monotonic() < deadline:
        sleep(0.001)
