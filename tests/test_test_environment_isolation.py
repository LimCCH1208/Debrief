from __future__ import annotations

import os
from pathlib import Path


def test_suite_uses_isolated_home_data_and_credentials() -> None:
    home = Path.home()
    data_dir = Path(os.environ["DEBRIEF_DATA_DIR"])

    assert home.name == "home"
    assert data_dir.name == "debrief-data"
    assert home.parent == data_dir.parent
    for key in (
        "API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "DEEPSEEK_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
    ):
        assert key not in os.environ
