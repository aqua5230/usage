import shutil
import subprocess
from pathlib import Path

import pytest


def test_win95_minesweeper() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")

    script = Path(__file__).with_name("win95_minesweeper.cjs")
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30
    )
    assert result.returncode == 0, result.stderr
