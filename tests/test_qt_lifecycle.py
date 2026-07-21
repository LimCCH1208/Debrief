from __future__ import annotations


def test_owned_callback_is_cancelled_with_its_widget(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.qt_lifecycle import schedule_owned_callback

    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    called: list[bool] = []
    timer = schedule_owned_callback(owner, 0, lambda: called.append(True))

    assert timer.parent() is owner
    owner.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()

    assert called == []


def test_owned_callback_runs_while_widget_is_alive(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.qt_lifecycle import schedule_owned_callback

    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    called: list[bool] = []
    schedule_owned_callback(owner, 0, lambda: called.append(True))

    app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents)

    assert called == [True]
    owner.close()
