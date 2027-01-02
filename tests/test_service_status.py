# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from usage_common import service_status


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amount: int | None = None) -> bytes:
        return self._body[:amount]


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setattr(service_status, "_last_failure_at", {})
    cache_dir = tmp_path / ".usage"
    monkeypatch.setattr(service_status, "ALERT_STATE_PATH", cache_dir / "service_alert_state.json")
    yield cache_dir


def _config(
    config: service_status.ServiceStatusConfig, cache_dir: Path
) -> service_status.ServiceStatusConfig:
    return service_status.ServiceStatusConfig(
        config.service_name,
        config.status_url,
        config.incidents_url,
        config.component_names,
        cache_dir / config.cache_path.name,
    )


def _claude_payload(
    code_status: str = "operational",
    api_status: str = "operational",
    *,
    indicator: str = "none",
    incidents: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    return {
        "status": {"indicator": indicator, "description": "All Systems Operational"},
        "components": [
            {"name": "Claude Code", "status": code_status},
            {"name": "Claude API (api.anthropic.com)", "status": api_status},
        ],
        "incidents": incidents or [],
    }


def _codex_payload(
    status: str = "degraded_performance",
    *,
    incidents: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    return {
        "components": [{"name": "Codex API", "status": status}],
        "incidents": incidents or [],
    }


def _incident(status: str, *, hours_ago: int) -> dict[str, str]:
    updated_at = datetime.now(UTC) - timedelta(hours=hours_ago)
    return {"name": "Elevated error rates", "status": status, "updated_at": updated_at.isoformat()}


def _write_alert_state(cache_dir: Path, state: dict[str, object]) -> Path:
    path = cache_dir / "service_alert_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")
    return path


def _mock_response(
    monkeypatch: pytest.MonkeyPatch,
    config: service_status.ServiceStatusConfig,
    payload: dict[str, object],
) -> None:
    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        if request.full_url == config.status_url:
            response_payload = payload
        else:
            assert request.full_url == config.incidents_url
            response_payload = {"incidents": payload.get("incidents", [])}
        assert request.get_header("User-agent") == service_status.USER_AGENT
        assert timeout == 10
        return FakeResponse(response_payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)


def test_operational_components_report_normal(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CLAUDE_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _claude_payload())

    result = service_status.get_service_status(config)

    assert result == service_status.ServiceStatus(
        "Claude", False, "operational", "Relevant components are operational.", "fetched"
    )


def test_degraded_claude_code_reports_abnormal(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CLAUDE_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _claude_payload(code_status="degraded_performance"))

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "degraded_performance"
    assert result.source == "fetched"


def test_unrelated_incident_does_not_report_abnormal(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CLAUDE_STATUS, isolated_cache)
    _mock_response(
        monkeypatch,
        config,
        _claude_payload(),
    )

    result = service_status.get_service_status(config)

    assert result.is_abnormal is False
    assert result.status == "operational"


def test_download_failure_uses_stale_cache(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CLAUDE_STATUS, isolated_cache)
    config.cache_path.parent.mkdir()
    config.cache_path.write_text(
        json.dumps(_claude_payload(code_status="partial_outage")), encoding="utf-8"
    )
    expired = time.time() - service_status.CACHE_TTL_SECONDS - 1
    os.utime(config.cache_path, (expired, expired))

    def offline(*args: object, **kwargs: object) -> FakeResponse:
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", offline)

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "partial_outage"
    assert result.source == "stale"


def test_expired_cache_is_refetched(isolated_cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _config(service_status.CLAUDE_STATUS, isolated_cache)
    config.cache_path.parent.mkdir()
    config.cache_path.write_text(
        json.dumps(_claude_payload(code_status="major_outage")), encoding="utf-8"
    )
    expired = time.time() - service_status.CACHE_TTL_SECONDS - 1
    os.utime(config.cache_path, (expired, expired))
    _mock_response(monkeypatch, config, _claude_payload())

    result = service_status.get_service_status(config)

    assert result.source == "fetched"
    assert result.status == "operational"
    assert json.loads(config.cache_path.read_text(encoding="utf-8")) == _claude_payload()


def test_codex_only_checks_codex_api_component(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    payload: dict[str, object] = {
        "status": {"indicator": "major"},
        "components": [
            {"name": "Codex API", "status": "operational"},
            {"name": "Responses API", "status": "major_outage"},
        ],
    }
    _mock_response(monkeypatch, config, payload)

    result = service_status.get_service_status(config)

    assert config.component_names == ("Codex API",)
    assert result.service_name == "Codex"
    assert result.is_abnormal is False


def test_codex_api_outage_reports_abnormal(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    payload: dict[str, object] = {"components": [{"name": "Codex API", "status": "partial_outage"}]}
    _mock_response(monkeypatch, config, payload)

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "partial_outage"


def test_settled_monitoring_incident_suppresses_degraded_status(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(
        monkeypatch,
        config,
        _codex_payload(incidents=[_incident("monitoring", hours_ago=5)]),
    )

    result = service_status.get_service_status(config)

    assert result.is_abnormal is False
    assert result.status == "degraded_performance"
    assert "monitoring" in result.description


def test_components_payload_fetches_incidents_for_settled_monitoring_suppression(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    components_payload: dict[str, object] = {
        "components": [{"name": "Codex API", "status": "degraded_performance"}]
    }
    incidents = [_incident("monitoring", hours_ago=5)]
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        requested_urls.append(request.full_url)
        assert request.get_header("User-agent") == service_status.USER_AGENT
        assert timeout == 10
        if request.full_url == config.status_url:
            return FakeResponse(components_payload)
        assert request.full_url == config.incidents_url
        return FakeResponse({"incidents": incidents})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = service_status.get_service_status(config)

    assert requested_urls == [config.status_url, config.incidents_url]
    assert result.is_abnormal is False
    assert "monitoring" in result.description
    assert json.loads(config.cache_path.read_text(encoding="utf-8"))["incidents"] == incidents


def test_resolved_incidents_are_filtered_out_of_the_feed(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    settled = _incident("monitoring", hours_ago=5)
    closed = [_incident("resolved", hours_ago=1), _incident("postmortem", hours_ago=2)]

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        if request.full_url == config.status_url:
            return FakeResponse(
                {"components": [{"name": "Codex API", "status": "degraded_performance"}]}
            )
        assert request.full_url == config.incidents_url
        return FakeResponse({"incidents": [*closed, settled]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = service_status.get_service_status(config)

    # Without the filter the closed entries would break the "all monitoring"
    # test and the settled alert would never be suppressed.
    assert result.is_abnormal is False
    assert "monitoring" in result.description
    assert json.loads(config.cache_path.read_text(encoding="utf-8"))["incidents"] == [settled]


def test_operational_components_do_not_fetch_incidents(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    requested_urls: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        requested_urls.append(request.full_url)
        assert request.full_url == config.status_url
        assert timeout == 10
        return FakeResponse({"components": [{"name": "Codex API", "status": "operational"}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = service_status.get_service_status(config)

    assert result.is_abnormal is False
    assert requested_urls == [config.status_url]


def test_incidents_fetch_failure_keeps_component_status(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)

    def fake_urlopen(request: urllib.request.Request, timeout: int) -> FakeResponse:
        assert timeout == 10
        if request.full_url == config.status_url:
            return FakeResponse(
                {"components": [{"name": "Codex API", "status": "degraded_performance"}]}
            )
        assert request.full_url == config.incidents_url
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = service_status.get_service_status(config)

    assert result == service_status.ServiceStatus(
        "Codex", True, "degraded_performance", "Codex API: degraded_performance.", "fetched"
    )
    assert "incidents" not in json.loads(config.cache_path.read_text(encoding="utf-8"))
    assert service_status._last_failure_at == {}


def test_recent_monitoring_incident_keeps_degraded_status_abnormal(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(
        monkeypatch,
        config,
        _codex_payload(incidents=[_incident("monitoring", hours_ago=1)]),
    )

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "degraded_performance"


def test_investigating_incident_prevents_degraded_status_suppression(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(
        monkeypatch,
        config,
        _codex_payload(
            incidents=[
                _incident("monitoring", hours_ago=5),
                _incident("investigating", hours_ago=1),
            ]
        ),
    )

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "degraded_performance"


def test_settled_monitoring_incident_does_not_suppress_major_outage(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(
        monkeypatch,
        config,
        _codex_payload(
            "major_outage",
            incidents=[_incident("monitoring", hours_ago=5)],
        ),
    )

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert result.status == "major_outage"


def test_long_observed_degraded_status_is_suppressed_without_incidents(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 2_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    _write_alert_state(
        isolated_cache,
        {
            "Codex": {
                "status": "degraded_performance",
                "first_seen_at": now - 25 * 3600,
            }
        },
    )
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _codex_payload())

    result = service_status.get_service_status(config)

    assert result.is_abnormal is False
    assert result.status == "degraded_performance"
    assert "observed unchanged" in result.description


def test_changed_status_resets_observation_time_without_suppression(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 2_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    state_path = _write_alert_state(
        isolated_cache,
        {"Codex": {"status": "operational", "first_seen_at": now - 25 * 3600}},
    )
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _codex_payload())

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert json.loads(state_path.read_text(encoding="utf-8"))["Codex"] == {
        "first_seen_at": now,
        "status": "degraded_performance",
    }


def test_missing_alert_state_is_treated_as_first_observation(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _codex_payload())

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert (isolated_cache / "service_alert_state.json").is_file()


def test_corrupt_alert_state_is_treated_as_first_observation(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_path = isolated_cache / "service_alert_state.json"
    state_path.parent.mkdir(parents=True)
    state_path.write_text("{not json", encoding="utf-8")
    config = _config(service_status.CODEX_STATUS, isolated_cache)
    _mock_response(monkeypatch, config, _codex_payload())

    result = service_status.get_service_status(config)

    assert result.is_abnormal is True
    assert json.loads(state_path.read_text(encoding="utf-8"))["Codex"]["status"] == (
        "degraded_performance"
    )


@pytest.mark.parametrize("config", [service_status.CLAUDE_STATUS, service_status.CODEX_STATUS])
def test_configured_feeds_use_components_not_the_truncated_summary(
    config: service_status.ServiceStatusConfig,
) -> None:
    """Statuspage's summary payload is capped at the first 25 components.

    OpenAI publishes 34, so "Codex API" (position 27) never appears there and
    _build_status() could only ever return "unknown" — silently, because an
    absent component is indistinguishable from a healthy one to the caller.
    Mocked payload tests cannot catch picking the wrong endpoint, so pin it.
    """
    assert config.status_url.endswith("/api/v2/components.json")
    assert "summary.json" not in config.status_url
    assert config.incidents_url.endswith("/api/v2/incidents.json")
    assert "unresolved" not in config.incidents_url


@pytest.mark.parametrize("config", [service_status.CLAUDE_STATUS, service_status.CODEX_STATUS])
def test_live_feed_actually_publishes_every_watched_component(
    config: service_status.ServiceStatusConfig,
) -> None:
    """Hit the real endpoint so a renamed or dropped component fails loudly.

    Every other test here feeds a hand-written payload, so the allowlist can
    drift away from what the vendor actually publishes without any test noticing
    — which is exactly how the Codex banner went dark.
    """
    try:
        with urllib.request.urlopen(config.status_url, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        pytest.skip(f"status feed unreachable: {error}")

    published = {
        component["name"]
        for component in payload.get("components", [])
        if isinstance(component, dict) and isinstance(component.get("name"), str)
    }
    missing = [name for name in config.component_names if name not in published]

    assert not missing, (
        f"{config.service_name} no longer publishes {missing}; "
        f"the banner will silently report 'unknown'. Published: {sorted(published)}"
    )


@pytest.mark.parametrize("config", [service_status.CLAUDE_STATUS, service_status.CODEX_STATUS])
def test_live_incident_feed_answers_with_an_incidents_key(
    config: service_status.ServiceStatusConfig,
) -> None:
    """Hit the real incident feed so a dead endpoint fails loudly.

    `incidents/unresolved.json` looks like the obvious choice and Anthropic
    serves it, but OpenAI answers 404 — and `_fetch_incidents()` swallows that
    into `None`, which silently turns the 4-hour monitoring suppression back
    off. Only a live request can catch this.
    """
    try:
        with urllib.request.urlopen(config.incidents_url, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        pytest.skip(f"incident feed unreachable: {error}")

    assert isinstance(payload.get("incidents"), list), (
        f"{config.service_name} no longer publishes incidents at {config.incidents_url}; "
        "alert suppression will silently stop working"
    )


def test_snapshot_writer_round_trip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "nested" / "service_status_snapshot.json"
    monkeypatch.setattr(service_status, "SNAPSHOT_PATH", path)
    statuses = [
        service_status.ServiceStatus("Claude", False, "operational", "All good", "cache"),
        service_status.ServiceStatus("Codex", True, "partial_outage", "Errors", "fetched"),
    ]
    before = datetime.now(UTC)
    service_status.write_snapshot(statuses)
    payload = json.loads(path.read_text(encoding="utf-8"))
    generated = datetime.fromisoformat(payload["generated_at"])
    assert generated.utcoffset() == timedelta(0)
    assert before <= generated <= datetime.now(UTC)
    assert payload["services"] == [
        {
            "service_name": status.service_name,
            "is_abnormal": status.is_abnormal,
            "status": status.status,
            "description": status.description,
            "source": status.source,
        }
        for status in statuses
    ]
    service_status.write_snapshot(())
    assert json.loads(path.read_text())["services"] == []
    assert not list(path.parent.glob("*.tmp"))


@pytest.mark.parametrize("error", [OSError, ValueError])
def test_snapshot_write_failure_preserves_previous_and_cleans_temp(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    error: type[Exception],
) -> None:
    path = tmp_path / "service_status_snapshot.json"
    path.write_text("previous")
    monkeypatch.setattr(service_status, "SNAPSHOT_PATH", path)

    def fail_replace(source: str, destination: Path) -> None:
        assert Path(source).parent == destination.parent
        assert json.loads(Path(source).read_text(encoding="utf-8"))["services"] == []
        assert destination.read_text(encoding="utf-8") == "previous"
        raise error("snapshot write failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    service_status.write_snapshot([])
    assert path.read_text() == "previous"
    assert "Service status snapshot write failed" in caplog.text
    assert not list(tmp_path.glob("*.tmp"))
