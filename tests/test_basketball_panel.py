import shutil
import subprocess
from pathlib import Path

import pytest


def test_basketball_panel() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")

    script = Path(__file__).with_name("basketball_panel.cjs")
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30
    )
    assert result.returncode == 0, result.stderr
