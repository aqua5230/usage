# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PanelSpec:
    id: str
    i18n_key: str
    html_filename: str
    claude_card_height: float
    codex_card_height: float
    height: float = 812.0
    agy_card_height: float = 0.0
    grok_card_height: float = 0.0
    muse_card_height: float = 0.0
    status_wrap_extra_height: float = 0.0
    service_alert_height: float = 0.0
    recent: bool = False


PANEL_SPECS: tuple[PanelSpec, ...] = (
    # claude_card_height mirrors codex_card_height: the two cards share the same
    # structure (header + two quota rows) and measure equal in headless renders.
    PanelSpec(
        "classic",
        "panel_default_name",
        "classic.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "matrix",
        "panel_matrix",
        "matrix.html",
        height=1374.0,
        claude_card_height=200.0,
        codex_card_height=200.0,
        agy_card_height=200.0,
        muse_card_height=200.0,
        grok_card_height=128.0,
        status_wrap_extra_height=32.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "win95",
        "panel_win95",
        "win95.html",
        height=1392.0,
        claude_card_height=210.0,
        codex_card_height=209.0,
        agy_card_height=209.0,
        muse_card_height=209.0,
        grok_card_height=128.0,
        status_wrap_extra_height=32.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "newspaper",
        "panel_newspaper",
        "newspaper.html",
        height=1382.0,
        claude_card_height=205.0,
        codex_card_height=203.0,
        agy_card_height=203.0,
        muse_card_height=203.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "cloud_observation",
        "panel_cloud_observation",
        "cloud_observation.html",
        height=1345.0,
        claude_card_height=211.0,
        codex_card_height=211.0,
        agy_card_height=211.0,
        muse_card_height=211.0,
        grok_card_height=128.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "aquarium",
        "panel_aquarium",
        "aquarium.html",
        height=1345.0,
        claude_card_height=211.0,
        codex_card_height=211.0,
        agy_card_height=211.0,
        muse_card_height=211.0,
        grok_card_height=128.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "prism_arcade",
        "panel_prism_arcade",
        "prism_arcade.html",
        height=1345.0,
        claude_card_height=211.0,
        codex_card_height=211.0,
        agy_card_height=211.0,
        muse_card_height=211.0,
        grok_card_height=128.0,
        service_alert_height=32.0,
    ),
    # Reuse classic's measured values because the DOM structure is identical;
    # remeasure if a future render shows clipping.
    PanelSpec(
        "stained_glass",
        "panel_stained_glass",
        "stained_glass.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Reuse classic's measured values because migration keeps its DOM structure;
    # remeasure if a future render shows clipping.
    PanelSpec(
        "migration",
        "panel_migration",
        "migration.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Use classic's measured values as initial estimates for the same DOM;
    # dynamic_height.py measures sketchbook's actual rendered height.
    PanelSpec(
        "sketchbook",
        "panel_sketchbook",
        "sketchbook.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Use classic's measured values as initial estimates for the same DOM;
    # dynamic_height.py measures heart_monitor's actual rendered height.
    PanelSpec(
        "heart_monitor",
        "panel_heart_monitor",
        "heart_monitor.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Reuse classic's measured values because the DOM structure is identical;
    # remeasure if a future render shows clipping.
    PanelSpec(
        "origami",
        "panel_origami",
        "origami.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "black_hole",
        "panel_black_hole",
        "black_hole.html",
        height=1345.0,
        claude_card_height=211.0,
        codex_card_height=211.0,
        agy_card_height=211.0,
        muse_card_height=211.0,
        grok_card_height=128.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "lepidoptera",
        "panel_lepidoptera",
        "lepidoptera.html",
        height=1382.0,
        claude_card_height=208.0,
        codex_card_height=208.0,
        agy_card_height=208.0,
        muse_card_height=208.0,
        grok_card_height=128.0,
        status_wrap_extra_height=32.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "world_cup",
        "panel_world_cup",
        "world_cup.html",
        claude_card_height=0.0,
        codex_card_height=0.0,
        service_alert_height=32.0,
    ),
    # 1358 = the previous 1038px estimate + 128px Grok + 192px Muse.
    # This is estimated, not measured; verify clipping visually after packaging.
    PanelSpec(
        "catppuccin",
        "panel_catppuccin",
        "catppuccin.html",
        height=1358.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Reuse classic's measured values because the DOM structure is identical;
    # remeasure if a future render shows clipping.
    PanelSpec(
        "maple",
        "panel_maple",
        "maple.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's layout with cards 6px shorter, 6px gaps instead of 10px, and a 58px pals row.
    PanelSpec(
        "felt",
        "panel_felt",
        "felt.html",
        height=1328.0,
        claude_card_height=186.0,
        codex_card_height=186.0,
        agy_card_height=186.0,
        muse_card_height=186.0,
        grok_card_height=122.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout re-skinned; the scenery sits inside each card header, so classic's
    # measurements carry over. The panel measures itself, so this is only the opening size.
    PanelSpec(
        "skyline",
        "panel_skyline",
        "skyline.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout re-skinned; the paper-cut scene sits behind the cards and the
    # snow toppers are absolutely positioned, so classic's measurements carry over.
    PanelSpec(
        "snow_village",
        "panel_snow_village",
        "snow_village.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout re-skinned; the paper-cut scene sits behind the cards and the
    # vine toppers are absolutely positioned, so classic's measurements carry over.
    PanelSpec(
        "firefly_forest",
        "panel_firefly_forest",
        "firefly_forest.html",
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout re-skinned; one watercolor painting sits behind the cards and the
    # cherry-branch toppers are absolutely positioned, so classic's measurements carry over.
    PanelSpec(
        "phoenix",
        "panel_phoenix",
        "phoenix.html",
        recent=True,
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout over a full-panel WebGL Christmas scene with SVG card string lights;
    # reuse classic card measurements and dynamic height.
    PanelSpec(
        "christmas_eve",
        "panel_christmas_eve",
        "christmas_eve.html",
        recent=True,
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout over a full-panel WebGL lake canvas with 88px top scenery margin;
    # reuse phoenix/classic card measurements and dynamic height.
    PanelSpec(
        "sun_moon_lake",
        "panel_sun_moon_lake",
        "sun_moon_lake.html",
        recent=True,
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout over a full-panel WebGL Pingxi sky lantern canvas;
    # reuse sun_moon_lake/classic card measurements and dynamic height.
    PanelSpec(
        "sky_lanterns",
        "panel_sky_lanterns",
        "sky_lanterns.html",
        recent=True,
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    # Classic's card layout over a full-panel WebGL paper door; reuse
    # sun_moon_lake/classic card measurements and dynamic height.
    PanelSpec(
        "shoji",
        "panel_shoji",
        "shoji.html",
        recent=True,
        height=1324.0,
        claude_card_height=192.0,
        codex_card_height=192.0,
        agy_card_height=192.0,
        muse_card_height=192.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
    PanelSpec(
        "frosted_glass",
        "panel_frosted_glass",
        "frosted_glass.html",
        recent=True,
        height=1324.0,
        claude_card_height=196.0,
        codex_card_height=196.0,
        agy_card_height=196.0,
        muse_card_height=196.0,
        grok_card_height=128.0,
        status_wrap_extra_height=30.0,
        service_alert_height=32.0,
    ),
)
