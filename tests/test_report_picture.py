from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from panels.catalog import PANEL_SPECS
from ui import html_report, report_picture
from ui.report_picture import PictureOption
from ui.report_share import render_share_dialog
from usage_common.i18n import _load_i18n_bundle

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "share"


def test_all_picture_assets_and_names() -> None:
    manifest = json.loads((ASSETS / "skins.json").read_text(encoding="utf-8"))
    keys = {panel.id: panel.i18n_key for panel in PANEL_SPECS}
    languages = _load_i18n_bundle()
    assert len(languages) == 5
    assert len(manifest) == 28
    assert {skin["panel"] for skin in manifest.values()} == keys.keys() - {"classic"}
    for id, skin in manifest.items():
        assert (ASSETS / f"{id}.webp").is_file()
        assert (ASSETS / "thumbs" / f"{id}.webp").is_file()
        for table in languages.values():
            assert table[keys[skin["panel"]]]
            assert table["report_share_pick_picture"]
            if skin["panel"] == "felt":
                assert table[f"report_share_{id}"]


@pytest.mark.parametrize(
    ("panel", "expected"),
    [
        (None, "snow"),
        ("classic", "snow"),
        ("unknown", "snow"),
        ("felt", "felt_quilt"),
        ("matrix", "matrix"),
    ],
)
def test_default_picture(panel: str | None, expected: str) -> None:
    options = (
        PictureOption("snow", "snow_village", ""),
        PictureOption("felt_campfire", "felt", ""),
        PictureOption("felt_quilt", "felt", ""),
        PictureOption("matrix", "matrix", ""),
    )
    assert report_picture.default_picture(options, panel) == expected


def test_picture_cache_reuses_and_repairs_scripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "assets"
    shutil.copytree(ASSETS, source)
    shutil.copytree(ASSETS.parent / "fonts", tmp_path / "fonts")
    monkeypatch.setattr(report_picture, "resolve_resource", lambda _: str(source))
    reports = tmp_path / "reports"
    uri, options = report_picture.prepare_pictures(reports)
    assert uri is not None
    digest = urlsplit(uri).path.rsplit("/", 1)[-1]
    directory = reports / "share-pictures" / digest
    assert len(digest) == 64
    assert list(directory.glob("*.js")) and len(list(directory.iterdir())) == 29
    assert [option.id for option in options] == list(
        json.loads((source / "skins.json").read_bytes())
    )
    if os.name != "nt":
        assert all(
            path.stat().st_mode & 0o777 == 0o700 for path in (reports, directory.parent, directory)
        )
    script = directory / f"{options[0].id}.js"
    content = script.read_bytes()
    assert b"data:image/webp;base64," in content
    os.utime(script, (1, 1))
    assert report_picture.prepare_pictures(reports) == (uri, options)
    assert script.stat().st_mtime == 1

    script.write_bytes(b"partial")
    assert report_picture.prepare_pictures(reports) == (uri, options)
    assert script.read_bytes() == content
    assert len(list(directory.iterdir())) == 29

    background = source / f"{options[0].id}.webp"
    background.write_bytes(background.read_bytes() + b"changed")
    next_uri, _ = report_picture.prepare_pictures(reports)
    assert next_uri and next_uri != uri
    assert script.read_bytes() == content


@pytest.mark.parametrize("missing", [False, True])
def test_picture_failure_still_writes_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing: bool
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    if missing:
        monkeypatch.setattr(report_picture, "resolve_resource", lambda _: str(tmp_path / "missing"))
    else:

        def blocked(self: Path, target: Path) -> Path:
            raise PermissionError(target)

        monkeypatch.setattr(Path, "replace", blocked)
    monkeypatch.setattr(
        html_report,
        "generate_html",
        lambda *_, **kwargs: (
            report_picture.render_picture_picker(
                "en", kwargs["picture_uri"], kwargs["picture_options"], None
            )
            + render_share_dialog("en")
        ),
    )
    out = tmp_path / "report.html"
    html_report.save_and_open({}, out_path=str(out))
    content = out.read_text(encoding="utf-8")
    assert "data-picture-uri" not in content
    assert 'data-share-file="png"' in content
