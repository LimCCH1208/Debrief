from __future__ import annotations

from debrief.ui.calendar_panel import _bucket, _calendar_metrics


def test_calendar_metrics_summarize_activity() -> None:
    rows = [
        {"d": "2026-07-01", "mc": 0, "sc": 0, "has_summary": False},
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
    ]

    assert _calendar_metrics(rows) == {
        "active_days": 2,
        "messages": 38,
        "sessions": 5,
        "summary_days": 1,
        "peak_day": "2026-07-03",
        "peak_messages": 30,
    }


def test_calendar_bucket_boundaries() -> None:
    assert _bucket(0) == 0
    assert _bucket(5) == 1
    assert _bucket(20) == 2
    assert _bucket(50) == 3
    assert _bucket(51) == 4


def test_heatmap_grid_fits_compact_width(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import HeatmapView

    app = QApplication.instance() or QApplication([])
    heatmap = HeatmapView()
    heatmap.resize(720, 180)
    heatmap.show()
    app.processEvents()

    try:
        cell, gap, left = heatmap._grid_metrics()
        weeks = heatmap._days_back // 7 + 1
        grid_width = weeks * cell + (weeks - 1) * gap
        assert left >= 0
        assert grid_width <= heatmap.width()
    finally:
        heatmap.close()
