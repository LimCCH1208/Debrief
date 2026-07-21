"""Qt callbacks whose lifetime must not outlive their owning widget."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer


def schedule_owned_callback(
    owner: QObject,
    delay_ms: int,
    callback: Callable[[], None],
) -> QTimer:
    """Schedule a one-shot callback that is cancelled when ``owner`` dies."""
    timer = QTimer(owner)
    timer.setSingleShot(True)
    timer.timeout.connect(callback)
    timer.timeout.connect(timer.deleteLater)
    timer.start(max(0, int(delay_ms)))
    return timer
