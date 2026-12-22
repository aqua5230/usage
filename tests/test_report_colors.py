from __future__ import annotations

import json
import re
from typing import Any

from tests.test_html_report_snapshot import _full_report_data
from ui import html_report
from ui.report_colors import OTHER_COLOR, project_color, project_slots


def _cube(tokens: dict[str, int]) -> dict[str, Any]:
    return {
        "dates": ["2026-08-01"],
        "projects": list(tokens),
        "rows": [[0, 0, 0, i, value, 0, 0, 0, 0, 1] for i, value in enumerate(tokens.values())],
    }


def test_a_project_keeps_its_color_when_the_dates_change() -> None:
    cube = _cube({"small": 1, "big": 9, "unknown": 99})
    expected = {"big": 1, "small": 2}
    assert project_slots({"cube": cube}) == expected
    assert project_slots({"cube": cube, "date_from": "2026-01-01", "by_project": []}) == expected


def test_only_the_last_30_recorded_days_rank_projects() -> None:
    cube = _cube({"old": 1000, "new": 1})
    cube["dates"] = [f"2026-08-{day:02}" for day in range(1, 32)]
    cube["rows"][1][0] = 30
    assert project_slots({"cube": cube}) == {"new": 1}


def test_quota_projects_fill_the_slots_left_after_the_top_five() -> None:
    cube = _cube({f"p{i}": 10 - i for i in range(7)})
    shown = [{"project": name, "pct": pct} for name, pct in (("p0", 9), ("bot", 5), ("unknown", 4))]
    slots = project_slots({"cube": cube, "quota_projects": [{"projects": shown}]})
    assert slots == {"p0": 1, "p1": 2, "p2": 3, "p3": 4, "p4": 5, "bot": 6}
    assert project_color("bot", slots) == "var(--project-6)"
    assert project_color("p6", slots) == OTHER_COLOR


def test_page_data_links_colors_to_projects_without_repeating_names() -> None:
    data: Any = _full_report_data()
    page = html_report.generate_html(data, language="en")
    match = re.search(r'id="usage-cube-data">(.*?)</script>', page, re.S)
    assert match is not None
    cube = json.loads(match[1])
    slots = project_slots(data)
    assert cube["project_slots"] == [slots.get(name, 0) for name in cube["projects"]]
    assert "project_slots" not in data["cube"]
