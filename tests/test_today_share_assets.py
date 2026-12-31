import importlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from panels import today_share_assets

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("pal", ["../x", "unknown", 1, True, [], {}, None])
def test_asset_reply_rejects_unlisted_pals(monkeypatch: pytest.MonkeyPatch, pal: object) -> None:
    def unexpected_read(_name: str) -> str:
        pytest.fail("An invalid pal attempted to resolve a path")

    monkeypatch.setattr(today_share_assets, "resolve_resource", unexpected_read)
    assert _reply(pal) == {"requestId": 42, "assets": None}


def _reply(pal: object) -> dict[str, object]:
    scripts: list[str] = []
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, callback: scripts.append(script)
    )
    today_share_assets.reply_today_share_assets(view, {"pal": pal, "requestId": 42})
    assert len(scripts) == 1
    prefix = "window.usageTodayShareAssetsResult?.("
    assert scripts[0].startswith(prefix)
    result: dict[str, object] = json.loads(scripts[0][len(prefix) : -1])
    return result


def test_asset_reply_returns_all_assets_or_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(today_share_assets, "resolve_resource", lambda name: str(tmp_path / name))
    monkeypatch.setattr(today_share_assets, "packaged_resource_path", lambda name, path: path)
    paths = (
        "panels/felt/scenes/bear_sign.webp",
        "fonts/share/huninn-share.woff2",
        "fonts/share/fredoka-share.woff2",
    )
    for name in paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"123")

    assert _reply("bear") == {
        "requestId": 42,
        "assets": {
            "scene": "data:image/webp;base64,MTIz",
            "huninn": "data:font/woff2;base64,MTIz",
            "fredoka": "data:font/woff2;base64,MTIz",
        },
    }
    (tmp_path / paths[-1]).unlink()
    assert _reply("bear") == {"requestId": 42, "assets": None}


def test_huninn_subset_covers_the_card_languages() -> None:
    card_characters = importlib.import_module("scripts.subset_share_fonts").card_characters
    ttlib = pytest.importorskip("fontTools.ttLib")
    pytest.importorskip("brotli")
    core = (ROOT / "assets/panels/panel_core.js").read_text(encoding="utf-8")
    match = re.search(r"const huninnLanguages = (\[.*?\]);", core)
    assert match
    enabled = set(json.loads(match[1]))
    with ttlib.TTFont(ROOT / "assets/fonts/share/huninn-share.woff2") as font:
        cmap = font.getBestCmap()
        supported = set()
        for lang in ("zh-TW", "zh-CN", "en", "ja", "ko"):
            missing = {char for char in card_characters(lang) if ord(char) not in cmap}
            if lang in enabled:
                assert not missing, (lang, missing)
            if not missing:
                supported.add(lang)
        assert enabled == supported


def test_today_share_picks_its_font_by_the_language_the_panel_uses() -> None:
    # The page's own lang attribute says zh-Hant, which no font list knows.
    core = (ROOT / "assets/panels/panel_core.js").read_text(encoding="utf-8")
    body = core[core.index("function todayData(") : core.index("function buildDayCard(")]
    assert "language = currentLanguage;" in body


def test_hand_subset_covers_the_report_picture() -> None:
    script = importlib.import_module("scripts.subset_share_fonts")
    ttlib = pytest.importorskip("fontTools.ttLib")
    pytest.importorskip("brotli")
    with ttlib.TTFont(ROOT / "assets/fonts/share/iansui-share.woff2") as font:
        cmap = font.getBestCmap()
        for lang in script.HAND_LANGUAGES:
            assert not {char for char in script.hand_characters(lang) if ord(char) not in cmap}
