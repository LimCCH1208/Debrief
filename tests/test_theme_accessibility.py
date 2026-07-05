from __future__ import annotations

from debrief.ui import theme


def _hex_to_rgb(value: str) -> tuple[float, float, float]:
    value = value.strip().lstrip("#")
    assert len(value) == 6
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _linear(channel: float) -> float:
    if channel <= 0.03928:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    r, g, b = (_linear(channel) for channel in _hex_to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    l1, l2 = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_core_dark_theme_contrast() -> None:
    assert _contrast(theme.FG, theme.BG) >= 12
    assert _contrast(theme.FG_DIM, theme.BG_SURFACE) >= 4.5
    assert _contrast("#FFFFFF", theme.ACCENT_ACTION) >= 4.5
    assert _contrast(theme.ACCENT, theme.BG) >= 4.5


def test_reduce_motion_env(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    assert not theme.reduce_motion_enabled()

    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    assert theme.reduce_motion_enabled()

    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "false")
    monkeypatch.setenv("QT_ACCESSIBILITY_REDUCE_MOTION", "yes")
    assert theme.reduce_motion_enabled()
