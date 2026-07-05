from __future__ import annotations

from debrief.ui.code_panel import _code_metrics


def test_code_metrics_count_python_symbols() -> None:
    text = """
class Runner:
    def start(self):
        return 1

async def main():
    return Runner().start()
""".strip()

    assert _code_metrics(text) == {
        "lines": 6,
        "non_empty": 5,
        "symbols": 3,
        "classes": 1,
    }


def test_code_metrics_tolerate_syntax_error() -> None:
    assert _code_metrics("def broken(:\n") == {
        "lines": 1,
        "non_empty": 1,
        "symbols": 0,
        "classes": 0,
    }
