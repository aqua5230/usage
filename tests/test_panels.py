# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

import panels
from panels.base import (
    ACTIVE_PANEL_DEFAULTS_KEY,
    load_active_panel_id,
    next_panel_eviction_id,
    save_active_panel_id,
)
from panels.catalog import PANEL_SPECS, PanelSpec
from panels.dynamic_height import CONTENT_HEIGHT_SCRIPT
from panels.web_panel import HTMLPanel
from panels.window_drag import WINDOW_DRAG_SCRIPT

CARD_PANEL_FILENAMES = (
    "aquarium.html",
    "black_hole.html",
    "catppuccin.html",
    "classic.html",
    "cloud_observation.html",
    "lepidoptera.html",
    "maple.html",
    "felt.html",
    "matrix.html",
    "migration.html",
    "sketchbook.html",
    "heart_monitor.html",
    "newspaper.html",
    "origami.html",
    "prism_arcade.html",
    "stained_glass.html",
    "skyline.html",
    "snow_village.html",
    "firefly_forest.html",
    "phoenix.html",
    "christmas_eve.html",
    "sun_moon_lake.html",
    "sky_lanterns.html",
    "shoji.html",
    "win95.html",
)


class FakeDefaults:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.synchronized = False

    def stringForKey_(self, key: str) -> str | None:
        return self.values.get(key)

    def setObject_forKey_(self, value: str, key: str) -> None:
        self.values[key] = value

    def synchronize(self) -> None:
        self.synchronized = True


def test_registered_panel_ids_are_unique() -> None:
    ids = panels.panel_ids()

    assert ids == (
        "classic",
        "matrix",
        "win95",
        "newspaper",
        "cloud_observation",
        "aquarium",
        "prism_arcade",
        "stained_glass",
        "migration",
        "sketchbook",
        "heart_monitor",
        "origami",
        "black_hole",
        "lepidoptera",
        "world_cup",
        "basketball",
        "catppuccin",
        "maple",
        "felt",
        "skyline",
        "snow_village",
        "firefly_forest",
        "phoenix",
        "christmas_eve",
        "sun_moon_lake",
        "sky_lanterns",
        "shoji",
    )
    assert len(ids) == len(set(ids))


def test_registered_panel_i18n_keys() -> None:
    keys = [panel.i18n_key for panel in panels.all_panels()]

    assert keys == [
        "panel_default_name",
        "panel_matrix",
        "panel_win95",
        "panel_newspaper",
        "panel_cloud_observation",
        "panel_aquarium",
        "panel_prism_arcade",
        "panel_stained_glass",
        "panel_migration",
        "panel_sketchbook",
        "panel_heart_monitor",
        "panel_origami",
        "panel_black_hole",
        "panel_lepidoptera",
        "panel_world_cup",
        "panel_basketball",
        "panel_catppuccin",
        "panel_maple",
        "panel_felt",
        "panel_skyline",
        "panel_snow_village",
        "panel_firefly_forest",
        "panel_phoenix",
        "panel_christmas_eve",
        "panel_sun_moon_lake",
        "panel_sky_lanterns",
        "panel_shoji",
    ]


def test_classic_panel_preferred_size() -> None:
    panel = panels.get_panel("classic")

    assert panel.preferred_size() == (364.0, 1324.0)


def test_catppuccin_panel_preferred_size() -> None:
    panel = panels.get_panel("catppuccin")

    assert panel.preferred_size() == (364.0, 1358.0)


def test_catppuccin_flavor_is_resolved_after_cached_html_load(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from usage_common import prefs
    from wintray import app as wintray

    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")

    html = wintray.panel_html("catppuccin.html")

    assert "{{PANEL_FLAVOR}}" not in html
    assert 'data-flavor="mocha"' in html


def test_win95_panel_preferred_size() -> None:
    panel = panels.get_panel("win95")

    assert panel.preferred_size() == (364.0, 1392.0)


def test_html_panels_place_analyze_in_project_header() -> None:
    panel_dir = Path(__file__).resolve().parent.parent / "assets" / "panels"

    for spec in PANEL_SPECS:
        panel_path = panel_dir / spec.html_filename
        html = panel_path.read_text(encoding="utf-8")
        footer_index = html.index('<section class="footer"')
        analyze_buttons = list(re.finditer(r'<button\b[^>]*data-action="analyze"', html))
        if panel_path.name == "basketball.html":
            assert "toggle-project-range" not in html
            assert not analyze_buttons
            assert footer_index < html.index('data-action="quit"')
        else:
            assert len(analyze_buttons) == 1, panel_path.name
            analyze_index = analyze_buttons[0].start()
            project_index = html.index('data-action="toggle-project-range"')
            assert project_index < analyze_index < footer_index, panel_path.name
        # The status line switch lives in the settings menu, not on the panel.
        assert 'data-action="toggle-statusline"' not in html, panel_path.name
        assert "data-cli-panel" not in html
        storage_scope = html
        if panel_path.name == "felt.html":
            # Felt pals keep their daily speech dates locally.
            storage_scope = re.sub(r"// Felt pals\.[\s\S]*?(?=</script>)", "", html, count=1)
        assert "localStorage" not in storage_scope, panel_path.name
        assert "renderCliStatus" not in html
        assert "cli-status" not in html
        assert 'class="action" data-action="analyze"' not in html


def test_html_panel_rows_are_initialized_once() -> None:
    from panels.payload import _load_panel_html

    for filename in CARD_PANEL_FILENAMES:
        html = _load_panel_html(filename)
        assert 'el.dataset.rowReady !== "true"' in html, filename
        assert 'el.dataset.rowReady = "true"' in html, filename


def test_quota_panels_hide_absent_codex_rows_with_dom_api() -> None:
    from panels.payload import _load_panel_html

    for filename in CARD_PANEL_FILENAMES:
        html = _load_panel_html(filename)
        assert 'el.hidden = card === "codex" && !row;' in html, filename


def test_classic_panel_renders_codex_credits_with_dom_api() -> None:
    core_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / "panel_core.js"
    core_script = core_path.read_text(encoding="utf-8")

    assert "function renderCodexCredits(credits)" in core_script
    assert 'document.createElement("div")' in core_script
    assert "if (!credits)" in core_script
    assert "existing.remove()" in core_script
    assert 't("codex_credits_unlimited")' in core_script
    assert 't("codex_credits", { balance: credits.balance || "--" })' in core_script


def test_shared_core_exposes_optional_system_accent_as_css_variable() -> None:
    core_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / "panel_core.js"
    core_script = core_path.read_text(encoding="utf-8")

    assert (
        'root.style.setProperty("--usage-system-accent", state.system_accent_color)' in core_script
    )
    assert 'root.style.removeProperty("--usage-system-accent")' in core_script


def test_gradient_accent_panels_set_their_own_percent_color() -> None:
    # A gradient is not a valid text color, so the browser would keep the red from 80%.
    panels_dir = Path(__file__).resolve().parent.parent / "assets" / "panels"
    gradient_accent = re.compile(r"--(?:claude|codex|agy|grok|muse|accent):\s*[\w-]*gradient\(")
    missing = []
    for path in sorted(panels_dir.glob("*.html")):
        html = path.read_text(encoding="utf-8")
        if gradient_accent.search(html) and "percentColor(" not in html:
            missing.append(path.name)

    assert missing == []


def test_shared_core_cycles_through_yesterday_and_updates_footer() -> None:
    core_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / "panel_core.js"
    core_script = core_path.read_text(encoding="utf-8")

    assert 'range === "yesterday"' in core_script
    assert "state.projectsYesterday" in core_script
    assert "state.footer.yesterday" in core_script
    assert "window.usageRequestContentHeight()" in core_script


@pytest.mark.parametrize("spec", PANEL_SPECS, ids=lambda spec: spec.id)
def test_every_panel_shows_the_attribution_line(spec: PanelSpec) -> None:
    html = (Path("assets/panels") / spec.html_filename).read_text(encoding="utf-8")
    lines = re.findall(r'<p class="attribution">(.*?)</p>', html)
    attribution = "based on usage by lollapalooza · ☕ Buy me a coffee"
    assert [re.sub(r"<[^>]+>", "", line) for line in lines] == [attribution]


@pytest.mark.parametrize("filename", CARD_PANEL_FILENAMES)
def test_card_panels_use_shared_core_script(filename: str) -> None:
    panel_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / filename
    html = panel_path.read_text(encoding="utf-8")

    assert html.count("{{CORE_SCRIPT}}") == 1
    assert "function renderRow(" not in html
    assert "function usageApplyState(" not in html
    assert "function renderCodexStale(" not in html


@pytest.mark.parametrize("filename", CARD_PANEL_FILENAMES)
@pytest.mark.parametrize("provider", ["grok", "muse"])
def test_card_panels_expose_quota_dom_contract(filename: str, provider: str) -> None:
    panel_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / filename
    html = panel_path.read_text(encoding="utf-8")

    body = html.split("<body>", 1)[1]
    marker = f'<section class="card" data-card="{provider}"'
    assert body.count(marker) == 1
    card = body.split(marker, 1)[1].split("</section>", 1)[0]
    assert f"data-{provider}-stale" in card
    assert f"data-{provider}-stale-age" in card
    assert f"data-{provider}-stale-tooltip" in card
    assert f'.hide-{provider} [data-card="{provider}"]' in html
    assert 'data-row="weekly"' in card
    if provider == "muse":
        assert 'data-row="session"' in card
        assert 'data-i18n="muse_name">Muse</h1>' in card
        assert 'style="--accent: var(--muse)"' in card
        assert '<svg viewBox="0 0 100 100" fill="currentColor"' in card
        assert body.index('data-card="grok"') < body.index('data-card="muse"')
        assert body.index('data-card="muse"') < body.index('data-card="projects"')


def test_state_payload_omits_codex_rows_with_empty_titles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import panels.web_panel as web_panel
    from menubar import agy as menubar_agy
    from menubar import app as menubar

    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: None)
    state = menubar._empty_state()
    state.codex_session.title = ""

    payload = web_panel._state_payload(state)

    codex_payload = cast(dict[str, object], payload["codex"])
    assert "session" not in codex_payload
    assert "weekly" in codex_payload


def test_classic_project_header_expands_for_action_row() -> None:
    panel_path = Path(__file__).resolve().parent.parent / "assets" / "panels" / "classic.html"
    html = panel_path.read_text(encoding="utf-8")
    project_brand_css = html[
        html.index('.card[data-card="projects"] .brand {') : html.index(
            '.card[data-card="projects"] .brand-icon {'
        )
    ]

    assert '<div class="project-actions">' in html
    assert "display: grid;" in project_brand_css
    assert "height: auto;" in project_brand_css
    assert "margin-bottom: 10px;" in project_brand_css


def test_missing_panel_id_falls_back_to_classic() -> None:
    panel = panels.get_panel("missing")

    assert panel.id == "classic"


def test_defaults_load_falls_back_to_classic() -> None:
    defaults = FakeDefaults()

    assert load_active_panel_id(defaults) == "classic"


def test_defaults_round_trip() -> None:
    defaults = FakeDefaults()

    save_active_panel_id("classic", defaults)

    assert defaults.values[ACTIVE_PANEL_DEFAULTS_KEY] == "classic"
    assert load_active_panel_id(defaults) == "classic"
    assert defaults.synchronized is False


def test_next_panel_eviction_id_skips_active_and_pending_panels() -> None:
    panel_ids = ["classic", "matrix", "win95"]

    assert next_panel_eviction_id(panel_ids, "matrix", {"classic"}) == "win95"
    assert next_panel_eviction_id(panel_ids, "matrix", {"classic", "win95"}) is None


def test_felt_panel_assets_are_embedded() -> None:
    from panels.payload import _load_panel_html, resolve_resource

    source = Path(resolve_resource("panels/felt.html")).read_text(encoding="utf-8")
    paths = set(re.findall(r"\{\{ASSET:([^{}]+)\}\}", source)) - {"..."}
    assert paths
    for path in paths:
        assert Path(resolve_resource(path)).is_file(), path
    assert "{{ASSET:" not in _load_panel_html("felt.html")


def test_load_panel_html_raises_for_missing_asset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from panels import payload

    (tmp_path / "panels").mkdir()
    (tmp_path / "panels" / "missing_asset.html").write_text(
        "{{ASSET:missing.webp}}", encoding="utf-8"
    )
    monkeypatch.setattr(payload, "resolve_resource", lambda name: str(tmp_path / name))

    with pytest.raises(FileNotFoundError, match=r"missing\.webp"):
        payload._load_panel_html("missing_asset.html")


def test_load_panel_html_caches_assembled_markup(monkeypatch: pytest.MonkeyPatch) -> None:
    import panels.payload as payload

    reads: list[str] = []
    panel_html = "{{CLAUDE_ICON}} {{CODEX_ICON}} {{CORE_SCRIPT}}"
    idle_script = "/* idle */"
    core_script = "{{I18N_BUNDLE}}"

    def read_text(self: Path, *, encoding: str) -> str:
        reads.append(str(self))
        if self.name == "panel_idle.js":
            return idle_script
        if self.name == "panel_core.js":
            return core_script
        return panel_html

    monkeypatch.setattr(payload, "resolve_resource", lambda name: f"/tmp/{name}")
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(payload, "_data_uri", lambda name: f"data:{name}")
    monkeypatch.setattr(payload, "_load_i18n_bundle", lambda: {"en": {"title": "Usage"}})
    payload._load_panel_html.cache_clear()
    payload._load_idle_script.cache_clear()
    payload._load_core_script.cache_clear()

    try:
        assert payload._load_panel_html("classic.html") == payload._load_panel_html("classic.html")
        assert reads == [
            "/tmp/panels/classic.html",
            "/tmp/panels/panel_idle.js",
            "/tmp/panels/panel_core.js",
        ]
    finally:
        payload._load_panel_html.cache_clear()
        payload._load_idle_script.cache_clear()
        payload._load_core_script.cache_clear()


def test_load_panel_html_injects_idle_and_core_scripts_without_leftover_placeholders() -> None:
    from panels.payload import _load_panel_html

    world_cup = _load_panel_html("world_cup.html")
    classic = _load_panel_html("classic.html")

    assert "pauseMotionWhileUnattended" in world_cup
    assert "{{IDLE_SCRIPT}}" not in world_cup
    assert "{{CORE_SCRIPT}}" not in world_cup

    assert "pauseMotionWhileUnattended" in classic
    assert "function renderRow(" in classic
    assert "{{IDLE_SCRIPT}}" not in classic
    assert "{{CORE_SCRIPT}}" not in classic


def test_html_panel_requires_explicit_card_heights() -> None:
    constructor: Any = HTMLPanel

    with pytest.raises(TypeError):
        constructor("test", "panel_test", "test.html")
    with pytest.raises(TypeError):
        constructor("test", "panel_test", "test.html", codex_card_height=100.0)
    with pytest.raises(TypeError):
        constructor("test", "panel_test", "test.html", claude_card_height=100.0)


def test_html_panel_dynamic_height_defaults() -> None:
    panel = HTMLPanel(
        "test",
        "panel_test",
        "test.html",
        claude_card_height=100.0,
        codex_card_height=100.0,
    )

    assert panel.dynamic_height is True


@pytest.mark.parametrize("dynamic_height", [True, False])
def test_build_view_injects_content_height_script_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
    dynamic_height: bool,
) -> None:
    import panels.web_panel as web_panel

    class FakeConfiguration:
        @classmethod
        def alloc(cls) -> FakeConfiguration:
            return cls()

        def init(self) -> FakeConfiguration:
            return self

        def setUserContentController_(self, controller: object) -> None:
            pass

    class FakeController:
        @classmethod
        def alloc(cls) -> FakeController:
            return cls()

        def init(self) -> FakeController:
            return self

        def addScriptMessageHandler_name_(self, bridge: object, name: str) -> None:
            pass

    class FakeWebView:
        @classmethod
        def alloc(cls) -> FakeWebView:
            return cls()

        def initWithFrame_configuration_delegate_(
            self,
            frame: object,
            configuration: object,
            delegate: object,
        ) -> FakeWebView:
            return self

        def setBridge_(self, bridge: object) -> None:
            pass

        def loadHTMLString_baseURL_(self, html: str, base_url: object | None) -> None:
            self.loaded_html = html
            self.base_url = base_url

        def performSelector_withObject_afterDelay_(
            self,
            selector: str,
            value: object | None,
            delay: float,
        ) -> None:
            pass

    class FakeBridge:
        @classmethod
        def alloc(cls) -> FakeBridge:
            return cls()

        def initWithDelegate_webView_(
            self,
            delegate: object,
            web_view: object,
        ) -> FakeBridge:
            return self

    monkeypatch.setattr(web_panel, "WKWebViewConfiguration", FakeConfiguration)
    monkeypatch.setattr(web_panel, "WKUserContentController", FakeController)
    monkeypatch.setattr(web_panel, "WebPanelView", FakeWebView)
    monkeypatch.setattr(web_panel, "UsageScriptBridge", FakeBridge)
    monkeypatch.setattr(web_panel, "_panel_flavor", lambda: "mocha")
    monkeypatch.setattr("panels.football.football_projects_folded", lambda: True)
    monkeypatch.setattr("panels.football.football_league", lambda: "bundesliga")
    monkeypatch.setattr(
        web_panel,
        "_load_panel_html",
        lambda filename: (
            '<html data-flavor="{{PANEL_FLAVOR}}" data-folded="{{WORLD_CUP_FOLDED}}" '
            'data-league="{{FOOTBALL_LEAGUE}}"><body>'
            "<script>"
            "window.usageApplyState = function() {};"
            "</script></body></html>"
        ),
    )
    panel = HTMLPanel(
        "test",
        "panel_test",
        "test.html",
        claude_card_height=100.0,
        codex_card_height=100.0,
        dynamic_height=dynamic_height,
    )

    view = panel.build_view(object())

    assert view.base_url == web_panel._PANEL_BASE_URL
    assert view.base_url.absoluteString() == "https://usage-panel.invalid/"
    assert (CONTENT_HEIGHT_SCRIPT in view.loaded_html) is dynamic_height
    assert WINDOW_DRAG_SCRIPT in view.loaded_html
    assert "{{PANEL_FLAVOR}}" not in view.loaded_html
    assert 'data-flavor="mocha"' in view.loaded_html
    assert 'data-league="bundesliga"' in view.loaded_html
    assert 'data-folded="1"' in view.loaded_html


def test_world_cup_bridge_dispatches_json_from_its_own_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from panels import web_panel

    view, delegate = object(), object()
    calls: list[tuple[object, object, object]] = []

    def handle(app: object, source: object, payload: object) -> bool:
        calls.append((app, source, payload))
        return True

    monkeypatch.setattr(web_panel, "handle_score_action", handle)
    bridge = web_panel.UsageScriptBridge.alloc().initWithDelegate_webView_(delegate, view)
    message = SimpleNamespace(
        frameInfo=lambda: SimpleNamespace(isMainFrame=lambda: True),
        body=lambda: '{"action":"football_scores"}',
    )
    bridge.userContentController_didReceiveScriptMessage_(None, message)
    assert calls == [(delegate, view, {"action": "football_scores"})]


def test_evaluate_javascript_completion_handler_block_signature() -> None:
    # Regression: when WebKit is pulled in via objc.loadBundle (no framework
    # wrapper, e.g. a background/non-app launch), evaluateJavaScript:
    # completionHandler: used to raise "Argument 3 is a block, but no signature
    # available" the moment a Python completion handler was passed, crashing the
    # panel popover. web_panel registers the block metadata to prevent this.
    import panels.web_panel as web_panel

    WKWebView = getattr(web_panel, "WKWebView", None)
    WKWebViewConfiguration = getattr(web_panel, "WKWebViewConfiguration", None)
    if WKWebView is None or WKWebViewConfiguration is None:
        pytest.skip("WebKit unavailable in this environment")

    # Instantiating WKWebView needs a window-server connection; without one (headless
    # CI, SSH, a non-GUI agent) the process aborts rather than raising. CGMainDisplayID
    # returns 0 when no display is attached — a safe read that lets us skip first.
    from Quartz import CGMainDisplayID

    if CGMainDisplayID() == 0:
        pytest.skip("no window server (headless) — cannot instantiate WKWebView")

    from AppKit import NSMakeRect

    config = WKWebViewConfiguration.alloc().init()
    view = WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, 10, 10), config)
    # Must not raise TypeError about the missing block signature.
    view.evaluateJavaScript_completionHandler_("1+1", lambda value, error: None)


def test_web_panel_context_menu_removes_navigation_items() -> None:
    # WebKit hands willOpenMenu plain NSMenuItems tagged through identifier().
    # A fake item that defines its own lookup method passes even when the real
    # NSMenuItem has no such method (#42 shipped that way), so use real items.
    from AppKit import NSMenu, NSMenuItem

    import panels.web_panel as web_panel

    menu = NSMenu.alloc().initWithTitle_("")
    for identifier in (
        "WKMenuItemIdentifierReload",
        "WKMenuItemIdentifierCopy",
        "WKMenuItemIdentifierOpenLinkInNewWindow",
        None,
    ):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", None, "")
        if identifier is not None:
            item.setIdentifier_(identifier)
        menu.addItem_(item)

    web_panel._remove_navigation_menu_items(menu)

    remaining = [item.identifier() for item in menu.itemArray()]
    assert remaining == ["WKMenuItemIdentifierCopy", None]


def test_build_view_falls_back_to_error_panel_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # When the WKWebView panel can't be built/loaded, build_view must return a
    # native ErrorPanelView instead of degrading to a silent grey popover, and
    # that view must satisfy the injectState_/teardown surface the controller
    # drives it with. Failing inside _load_panel_html (before the WKWebView is
    # instantiated) keeps this independent of a window server.
    from Quartz import CGMainDisplayID

    import panels.web_panel as web_panel
    from panels.web_panel import ErrorPanelView

    if CGMainDisplayID() == 0:
        pytest.skip("no window server (headless) — cannot instantiate ErrorPanelView")

    def boom(_filename: str) -> str:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(web_panel, "_load_panel_html", boom)

    panel = HTMLPanel(
        "test",
        "panel_default_name",
        "test.html",
        claude_card_height=100.0,
        codex_card_height=100.0,
    )

    class Delegate:
        language = "en"

    view = panel.build_view(Delegate())
    assert isinstance(view, ErrorPanelView)
    view.injectState_({})  # no-op, must not raise
    view.teardown()  # no-op, must not raise


def test_web_panel_reloads_and_reinjects_after_content_termination() -> None:
    import panels.web_panel as web_panel

    class FakeWebView:
        def __init__(self) -> None:
            self._ready = True
            self._pending = None
            self._last_payload = {"codex": {"session": {"percent": 67}}}
            self._last_injected_payload = "previous"
            self._first_paint_done = True
            self._html = "<html>usage</html>"
            self.reloads = 0
            self.loaded_html: list[tuple[str, object | None]] = []

        def reload(self) -> None:
            self.reloads += 1

        def loadHTMLString_baseURL_(self, html: str, base_url: object | None) -> None:
            self.loaded_html.append((html, base_url))

    view = FakeWebView()

    web_panel._reload_web_panel(view)

    assert view._ready is False
    assert view._first_paint_done is False
    assert view._last_injected_payload is None
    assert view._pending == {"codex": {"session": {"percent": 67}}}
    assert view.loaded_html == [("<html>usage</html>", web_panel._PANEL_BASE_URL)]
    assert view.reloads == 0


def test_web_panel_reloads_when_state_injection_fails() -> None:
    import panels.web_panel as web_panel

    class FakeWebView:
        def __init__(self) -> None:
            self._ready = True
            self._pending = None
            self._last_payload = None
            self._html = "<html>usage</html>"
            self.reloads = 0
            self.loaded_html: list[tuple[str, object | None]] = []

        def reload(self) -> None:
            self.reloads += 1

        def loadHTMLString_baseURL_(self, html: str, base_url: object | None) -> None:
            self.loaded_html.append((html, base_url))

    view = FakeWebView()
    payload: dict[str, object] = {"projects": [{"name": "Eric-Tools"}]}

    web_panel._handle_injection_error(view, payload, "boom")

    assert view._ready is False
    assert view._pending == payload
    assert view.loaded_html == [("<html>usage</html>", web_panel._PANEL_BASE_URL)]
    assert view.reloads == 0


def test_web_panel_skips_duplicate_state_serialization_and_injection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import panels.web_panel as web_panel

    class FakeWebView:
        def __init__(self) -> None:
            self._last_injected_payload = None
            self._last_injected_state = None

    view = FakeWebView()
    payload: dict[str, object] = {"projects": [{"name": "Eric-Tools"}]}
    calls = 0
    original_dumps: Any = json.dumps

    def dumps(*args: object, **kwargs: object) -> str:
        nonlocal calls
        calls += 1
        return cast(str, original_dumps(*args, **kwargs))

    monkeypatch.setattr("panels.payload.json.dumps", dumps)

    first = web_panel._new_state_payload(view, payload)
    duplicate = web_panel._new_state_payload(view, payload.copy())

    assert first == '{"projects":[{"name":"Eric-Tools"}]}'
    assert duplicate is None
    assert calls == 1


def test_web_panel_caps_reloads_when_state_injection_keeps_failing() -> None:
    import panels.web_panel as web_panel

    class FakeWebView:
        def __init__(self) -> None:
            self._ready = True
            self._pending = None
            self._last_payload = None
            self._injection_retry_payload = None
            self._injection_reload_count = 0
            self._html = "<html>usage</html>"
            self.reloads = 0
            self.loaded_html: list[tuple[str, object | None]] = []

        def reload(self) -> None:
            self.reloads += 1

        def loadHTMLString_baseURL_(self, html: str, base_url: object | None) -> None:
            self.loaded_html.append((html, base_url))

    view = FakeWebView()
    payload: dict[str, object] = {"projects": [{"name": "Eric-Tools"}]}

    for _ in range(web_panel.MAX_INJECTION_RELOADS + 3):
        web_panel._handle_injection_error(view, payload, "boom")

    assert view.loaded_html == [
        ("<html>usage</html>", web_panel._PANEL_BASE_URL),
        ("<html>usage</html>", web_panel._PANEL_BASE_URL),
    ]
    assert view.reloads == 0
    assert view._pending is None

    web_panel._reload_web_panel(view)

    assert view.loaded_html == [
        ("<html>usage</html>", web_panel._PANEL_BASE_URL),
        ("<html>usage</html>", web_panel._PANEL_BASE_URL),
        ("<html>usage</html>", web_panel._PANEL_BASE_URL),
    ]
    assert view.reloads == 0


def test_web_panel_reload_falls_back_to_reload_without_html() -> None:
    import panels.web_panel as web_panel

    class FakeWebView:
        def __init__(self) -> None:
            self._ready = True
            self._pending = None
            self._last_payload = None
            self._html = None
            self.reloads = 0

        def reload(self) -> None:
            self.reloads += 1

    view = FakeWebView()

    web_panel._reload_web_panel(view)

    assert view._ready is False
    assert view._pending is None
    assert view.reloads == 1


def test_world_cup_canvas_works_on_old_webkit_and_when_zoomed() -> None:
    from panels.payload import _load_panel_html

    html = _load_panel_html("world_cup.html")
    # macOS 12 ships a WebKit without roundRect; calling it would leave the pitch blank.
    assert "roundRect(" not in html
    # window.innerWidth ignores the CSS zoom used on small screens, which shifts the pitch
    # away from the cards, so the scene is sized from the canvas box instead.
    assert "width = pitchCanvas.clientWidth;" in html
    assert "window.innerWidth" not in html


def test_world_cup_cards_warn_about_quota_and_goals_do_not() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    from panels.payload import _load_panel_html

    html = _load_panel_html("world_cup.html")
    start = html.index("    function bookingFor(")
    booking = html[start : html.index("    function updateScoreboard(", start)]
    script = """
const assert = require("node:assert/strict");
assert.deepEqual([0, 84.9, 85, 99.9].map(bookingFor), ["", "", "yellow", "yellow"]);
assert.deepEqual([100, 120].map(bookingFor), ["red", "red"]);
"""
    result = subprocess.run(
        [node, "-e", booking + script], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr
    # A resting panel pauses animations; a card shown then must still fade in.
    assert "html.usage-idle .booking" in html
    # "GOAL!" used to cover the numbers whenever a quota ran low. Only the match may call it now.
    assert "goal-overlay" not in html
    assert html.count('"GOAL!"') == 1
    assert 'const call = isReal ? scoreCallText() : "GOAL!";' in html


def test_world_cup_sky_follows_the_local_hour() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    from panels.payload import _load_panel_html

    html = _load_panel_html("world_cup.html")
    start = html.index("    function lerpNum(")
    themes = html[start : html.index("    let currentTheme = THEME_NIGHT;", start)]
    script = """
const assert = require("node:assert/strict");
const document = { documentElement: { getAttribute: () => null } };
for (const hour of [0, 4.5, 19.5, 23.9]) assert.equal(getTimeTheme(hour), THEME_NIGHT);
const [dawn, noon, dusk] = [6.5, 12, 18].map(getTimeTheme);
assert.equal(noon.towerLit, 0);
assert.ok(noon.skyTop[2] > dusk.skyTop[2] && noon.skyTop[2] > dawn.skyTop[2]);
// The sun rises on the left and sets on the right.
assert.ok(dawn.sunXRatio < 0.5 && dusk.sunXRatio > 0.5);
// Every period fills in the same fields, or blending them would yield NaN colors.
for (let hour = 0; hour < 24; hour += 0.25) {
  for (const [key, value] of Object.entries(getTimeTheme(hour))) {
    if (key !== "isNight") assert.ok([value].flat().every(Number.isFinite), `${hour} ${key}`);
  }
}
"""
    result = subprocess.run(
        [node, "-e", themes + script], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


def test_world_cup_fills_a_hidden_teams_place_with_the_next_tool() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    html = (Path(__file__).resolve().parents[1] / "assets/panels/world_cup.html").read_text(
        encoding="utf-8"
    )
    start = html.index("    const TOOLS = {")
    code = html[start : html.index("    window.usageApplyState = ", start)]
    script = (
        """
const assert = require("node:assert/strict");
const hidden = new Set();
const names = { ".team-name.claude": { dataset: {} }, ".team-name.codex": { dataset: {} } };
const root = { style: { setProperty() {} } };
const document = {
  documentElement: { classList: { toggle: (n, on) => (on ? hidden.add(n) : hidden.delete(n)) } },
  querySelector: (key) => names[key],
};
const t = (key) => key;
const hexRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const tileInk = () => "#000";
"""
        + code
        + """
const row = (percent) => ({ available: true, percent });
const none = { available: false, percent: null };
const state = {
  cardOrder: ["claude", "codex", "agy", "grok", "muse"],
  claude: { session: row(1), weekly: row(2) }, codex: { session: row(3), weekly: row(4) },
  agy: { session: row(5), weekly: row(6) }, grok: { weekly: row(7) },
  muse: { session: none, weekly: none },
};
const pick = (extra) => {
  pickLineup({ ...state, ...extra });
  return [lineup.claude, lineup.codex];
};
assert.deepEqual(pick({}), ["claude", "codex"]);
assert.deepEqual(pick({ hideCodex: true }), ["claude", "agy"]);
assert.equal(names[".team-name.codex"].dataset.i18n, "agy_name");
assert.equal(hidden.size, 0);
assert.deepEqual(pick({ hideClaude: true }), ["agy", "codex"]);
assert.deepEqual(pick({ hideClaude: true, hideCodex: true }), ["agy", "grok"]);
assert.deepEqual(pick({ hideCodex: true, cardOrder: ["grok", "agy"] }), ["claude", "grok"]);
// Grok only reports a weekly limit: the 5-hour side says so instead of borrowing the number.
assert.deepEqual(teamRows(state, "codex"), {
  session: { resetText: "weekly_limit_only" }, weekly: row(7), push: 7,
});
// Hidden tools and tools without a quota stay on the bench, and the place stays empty.
assert.deepEqual(pick({ hideCodex: true, hideAgy: true, hideGrok: true }), ["claude", ""]);
assert.ok(hidden.has("hide-codex"));
assert.deepEqual(teamRows(state, "claude"), { ...state.claude, push: 1 });
"""
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr


def test_world_cup_puts_each_teams_notes_on_its_reset_line() -> None:
    # The duel label is shared by both teams, so a note about one team's quota must not
    # replace it; each note leads that team's own reset line instead.
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    html = (Path(__file__).resolve().parents[1] / "assets/panels/world_cup.html").read_text(
        encoding="utf-8"
    )
    assert "innerHTML" not in html
    body = html.split("    function renderResetLine(", 1)[1].split("    function updateDuel(", 1)[0]
    code = "    function renderResetLine(" + body
    script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
function makeNode() {
  return {
    style: {}, dataset: {}, children: [], _text: "",
    get textContent() { return this._text; },
    set textContent(v) { this._text = String(v); this.children = [this._text]; },
    replaceChildren(...items) {
      this.children = items;
      this._text = items.map((x) => (typeof x === "string" ? x : x.textContent)).join("");
    },
  };
}
const context = vm.createContext({
  document: { createElement: () => makeNode() },
  cssVar: (name) => ({ "--warn": "#ff5d5d" }[name] || ""),
  t: (k) => ({ reset_placeholder: "Resets in --" }[k] || k),
});
vm.runInContext(process.argv[1], context);
const line = makeNode();

context.renderResetLine(line, {
  resetText: "Resets in 6d 20h", resetNote: "Reset early", resetNoteCompact: "Early",
  titleNote: "Usage reset ×1", warning: false,
}, "#4fc3f7");
assert.equal(line.textContent, "Early Resets in 6d 20h");
assert.equal(line.children[0].style.color, "#4fc3f7");

context.renderResetLine(line, {
  resetText: "Resets in 4d", resetTextCompact: "4d", resetNote: "Reset early",
  warning: true,
}, "#4fc3f7");
assert.equal(line.textContent, "Reset early 4d");
assert.equal(line.dataset.warning, "true");

context.renderResetLine(line, {
  resetText: "Resets in 4d", resetTextCompact: "4d", titleNote: "Usage reset expires 12/26",
  titleNoteCompact: "Expires 12/26", titleNoteWarning: true, warning: false,
}, "#4fc3f7");
assert.equal(line.textContent, "Expires 12/26 4d");
assert.equal(line.children[0].style.color, "#ff5d5d");

context.renderResetLine(line, { resetText: "Resets in 2h" }, "#4fc3f7");
assert.equal(line.textContent, "Resets in 2h");
assert.equal(line.dataset.warning, "false");
"""
    subprocess.run([node, "-e", script, code], check=True)


def test_phoenix_idle_fades_foreground_keeps_painted_phoenix_and_restarts_cycle() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    html = (Path(__file__).resolve().parents[1] / "assets/panels/phoenix.html").read_text(
        encoding="utf-8"
    )
    assert "var(--ph-cycle-delay, -15s)" in html
    assert "html.usage-idle .scene-front" in html
    assert "html.usage-idle .scene-stage .ph-float" in html
    assert "transition: opacity" in html

    js_block = html.split("var phoenixRoot = document.documentElement;", 1)[1].split(
        "  </script>", 1
    )[0]
    code = "var phoenixRoot = document.documentElement;" + js_block
    script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const classes = new Set();
const props = {};
const events = [];
let observerCb = null;
const root = {
  classList: {
    contains: (c) => classes.has(c),
    add: (c) => { classes.add(c); events.push("add:" + c); },
    remove: (c) => { classes.delete(c); events.push("remove:" + c); },
  },
  style: { setProperty: (k, v) => { props[k] = v; events.push("set:" + k + "=" + v); } },
  get offsetWidth() { events.push("reflow"); return 100; },
};
const context = vm.createContext({
  document: { documentElement: root },
  phoenixMotionQuery: { matches: false },
  MutationObserver: class {
    constructor(cb) { observerCb = cb; }
    observe() {}
  },
});
vm.runInContext(process.argv[1], context);
classes.add("usage-idle");
observerCb();
assert.equal(events.length, 0);
assert.equal(props["--ph-cycle-delay"], undefined);

classes.delete("usage-idle");
observerCb();
assert.deepEqual(events, [
  "add:ph-cycle-reset",
  "set:--ph-cycle-delay=0s",
  "reflow",
  "remove:ph-cycle-reset",
]);
assert.equal(props["--ph-cycle-delay"], "0s");
"""
    subprocess.run([node, "-e", script, code], check=True)


def test_christmas_eve_rests_when_idle_and_updates_do_not_advance_the_show() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    panels = Path(__file__).resolve().parents[1] / "assets/panels"
    html = (panels / "christmas_eve.html").read_text(encoding="utf-8")
    idle_js = (panels / "panel_idle.js").read_text(encoding="utf-8")
    script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");

let now = 0;
let id = 0;
const timers = new Map();
const schedule = (cb, delay) => {
  timers.set(++id, { at: now + delay, cb });
  return id;
};
const advance = (end) => {
  for (;;) {
    const due = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
    if (!due) break;
    timers.delete(due[0]);
    now = due[1].at;
    due[1].cb();
  }
  now = end;
};

const classes = new Set();
const root = {
  addEventListener() {},
  getAttribute: () => null,
  classList: {
    contains: (name) => classes.has(name),
    toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
  },
};
const context = vm.createContext({
  window: {
    addEventListener() {},
    matchMedia: () => ({ matches: false }),
    requestAnimationFrame: (cb) => schedule(() => cb(now), 16),
    cancelAnimationFrame: (key) => timers.delete(key),
  },
  document: {
    documentElement: root,
    hidden: false,
    querySelector: () => null,
    hasFocus: () => false,
    addEventListener() {},
    createElement: () => ({}),
    head: { appendChild() {} },
    body: {},
  },
  MutationObserver: class { observe() {} },
  performance: { now: () => now },
  setTimeout: schedule,
  clearTimeout: (key) => timers.delete(key),
});

const html = process.argv[1];
const idleJs = process.argv[2];
const animation = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
  .map(([, s]) => s)
  .find((s) => s.includes("function xmasFrame("));
assert(animation);
vm.runInContext(animation.replace(/xmasInit\(\);\s*$/, ""), context);

const idleCalls = [];
context.xmasRenderNow = (duration) => {
  const state = context.xmasUpdateShowState(duration, null, false, 0, 0);
  if (classes.has("usage-idle")) {
    idleCalls.push({ dt: duration, time: context.xmasTime, sleighAlpha: state.sleighAlpha });
  }
};
context.xmasSyncMotionMode();
vm.runInContext(idleJs, context);

advance(301000);
assert(classes.has("usage-idle"));
const drawnBefore = idleCalls.length;
const timeBefore = context.xmasTime;
advance(371000);
assert.equal(idleCalls.length, drawnBefore);
assert.equal(context.xmasTime, timeBefore);
context.window.requestAnimationFrame(() => {});
advance(441000);
const updates = idleCalls.length - drawnBefore;
assert(updates > 0 && updates <= 6);
assert(idleCalls.every((entry) => entry.dt === 0 && entry.sleighAlpha === 0));
"""
    subprocess.run([node, "-e", script, html, idle_js], check=True)


def test_basketball_bridge_handles_requests_from_current_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from menubar import football
    from panels import web_panel

    view = object()
    app = SimpleNamespace(
        active_panel=SimpleNamespace(id="basketball"),
        popover=object(),
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        _panel_window_is_visible=lambda: True,
    )
    calls: list[object] = []
    monkeypatch.setattr(
        football, "_request", lambda app, view, panel_id, **kwargs: calls.append(panel_id)
    )
    monkeypatch.setattr("menubar.football.webbrowser.open", calls.append)

    for source in (object(), view):
        bridge = web_panel.UsageScriptBridge.alloc().initWithDelegate_webView_(app, source)
        for action in ("basketball_scores", "football_scores", "open_sportscore"):
            message = SimpleNamespace(
                frameInfo=lambda: SimpleNamespace(isMainFrame=lambda: True),
                body=lambda action=action: json.dumps({"action": action}),
            )
            bridge.userContentController_didReceiveScriptMessage_(None, message)
    assert calls == ["basketball", "https://sportscore.com/"]

    spec = next(spec for spec in PANEL_SPECS if spec.id == "basketball")
    assert spec.html_filename == "basketball.html"
    assert spec.recent


@pytest.mark.parametrize("failed", [False, True])
def test_basketball_request_forwards_localized_card_and_poll_schedule(
    monkeypatch: pytest.MonkeyPatch, failed: bool
) -> None:
    from collections.abc import Callable
    from queue import Queue

    from panels.football import BasketballRequests
    from usage_common import basketball_scores

    league = basketball_scores.DEFAULT_LEAGUE
    pending: Queue[Callable[[], None]] = Queue()
    scripts: list[str] = []
    requests = BasketballRequests()
    card: dict[str, object] = {"id": "game-id", "home": {"name": "湖人"}}
    calls: list[tuple[str, object]] = []

    def poll(selected: str, **kwargs: object) -> dict[str, object]:
        calls.append((selected, kwargs["language"]))
        if failed:
            raise OSError("feed unavailable")
        return {
            "league": selected,
            "cards": [card],
            "selected": card["id"],
            "favorites": [],
            "nextPollMs": 1234,
        }

    monkeypatch.setattr(requests, "_league", lambda: league)
    monkeypatch.setattr(requests.feed, "poll_payload", poll)
    requests.request(pending.put, lambda: True, scripts.append, language="zh-TW")
    pending.get(timeout=5)()
    assert calls == [(league, "zh-TW")]
    assert scripts[0].startswith("window.usageBasketballScores?.(")
    assert json.loads(scripts[0].removeprefix("window.usageBasketballScores?.(")[:-1]) == {
        "league": league,
        "cards": [] if failed else [card],
        "selected": None if failed else card["id"],
        "favorites": [],
        "nextPollMs": 60_000 if failed else 1234,
    }


@pytest.mark.parametrize("changed", ["game", "favorites"])
def test_score_requests_replace_pending_job_when_selection_or_favorites_change(
    monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    from collections.abc import Callable
    from queue import Queue
    from threading import Event

    from panels.football import BasketballRequests
    from usage_common import basketball_scores

    pending: Queue[Callable[[], None]] = Queue()
    scripts: list[str] = []
    entered, release = Event(), Event()
    requests = BasketballRequests()
    calls: list[tuple[object, object]] = []
    cancellations: list[Event] = []

    def poll(
        league: str, *, game: str, favorites: tuple[str, ...], cancel: Event, **kwargs: object
    ) -> dict[str, object]:
        calls.append((game, favorites))
        cancellations.append(cancel)
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
        return {"league": league, "selected": game, "favorites": list(favorites)}

    monkeypatch.setattr(requests.feed, "poll_payload", poll)
    requests.request(pending.put, lambda: True, scripts.append, game="first")
    try:
        assert entered.wait(5)
        requests.request(pending.put, lambda: True, scripts.append, game="first")
        if changed == "favorites":
            assert basketball_scores.save_basketball_favorite("team", True)
            requests.refresh(pending.put, lambda: True, scripts.append)
            expected: tuple[str, tuple[str, ...]] = ("first", ("team",))
        else:
            requests.request(pending.put, lambda: True, scripts.append, game="second")
            expected = ("second", ())
        pending.get(timeout=5)()
        assert calls == [("first", ()), expected]
        assert cancellations[0].is_set() and not cancellations[1].is_set()
        assert len(scripts) == 1
        payload = json.loads(scripts[0].removeprefix("window.usageBasketballScores?.(")[:-1])
        assert (payload["selected"], payload["favorites"]) == (expected[0], list(expected[1]))
    finally:
        release.set()
    pending.get(timeout=5)()
    assert len(scripts) == 1
