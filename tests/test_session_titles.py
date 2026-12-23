from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from analyzer import persona_loader, report_habits_cache, session_titles


def _user(text: str | list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "type": "user",
        "sessionId": "s",
        "timestamp": datetime.now(UTC).isoformat(),
        "message": {"content": text},
        **extra,
    }


def _title(text: str) -> dict[str, Any]:
    return {"type": "ai-title", "sessionId": "s", "aiTitle": text}


def _write(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Fix the login page", "Fix the login page"),
        ("Docker image size", "Docker image size"),
        ("Image #22 截圖", ""),
        ("[Image #1]", ""),
        ("截圖 Image #1", ""),
        ("Image #3 Screenshot", ""),
        ("Image #15 疑似重複問題", "疑似重複問題"),
    ],
)
def test_image_marks_are_dropped(title: str, expected: str) -> None:
    assert session_titles.without_images(title) == expected


def test_picture_title_falls_back_to_the_first_telling_request(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "s.jsonl",
        [
            _user("<command-name>/clear</command-name>"),
            _user("injected context that is long enough", isMeta=True),
            _title("Image #1 截圖"),
            _user([{"type": "image"}, {"type": "text", "text": "[Image #1]"}]),
            _user("好"),
            _user("[Image #2] Add a spaceship to the black hole panel, please and thank you"),
        ],
    )

    assert session_titles.session_title(path) == "Add a spaceship to the black hole panel,"


def test_short_requests_are_used_when_nothing_better_follows(tmp_path: Path) -> None:
    path = _write(tmp_path / "s.jsonl", [_title("Image #1"), _user("[Image #1]"), _user("修好它")])

    assert session_titles.session_title(path) == "修好它"
    assert session_titles.first_request(tmp_path / "missing.jsonl") == ""


def test_report_and_full_profile_agree_on_picture_titles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    projects = tmp_path / "projects"
    monkeypatch.setattr(persona_loader, "_claude_projects_dirs", lambda: [projects])
    monkeypatch.setattr(report_habits_cache, "HABITS_CACHE_PATH", tmp_path / "habits.json")
    _write(
        projects / "p" / "s.jsonl",
        [_user("[Image #6]"), _title("Image #6 截圖"), _user("Make the cottages look 3D")],
    )

    expected = {"s": "Make the cottages look 3D"}
    assert persona_loader.load_report_profile(7).titles_by_session == expected
    assert persona_loader.load_report_profile(7).titles_by_session == expected
    assert persona_loader._load_profile_uncached(7).titles_by_session == expected
