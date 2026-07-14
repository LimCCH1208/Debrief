"""Native accessibility roles for Debrief's custom-painted document pages."""
from __future__ import annotations

from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QAccessibleWidget, QWidget


_DOCUMENT_CLASSES = frozenset({"KnowledgeTreeView", "CalendarPanel"})
_factory_installed = False


class _AccessibleDocument(QAccessibleWidget):
    def __init__(self, widget: QWidget):
        super().__init__(widget, QAccessible.Role.Document)

    def text(self, text_type: QAccessible.Text) -> str:
        widget = self.widget()
        if text_type == QAccessible.Text.Name:
            return widget.accessibleName()
        if text_type == QAccessible.Text.Description:
            return widget.accessibleDescription()
        return super().text(text_type)


def _document_factory(class_name: str, obj):
    if class_name in _DOCUMENT_CLASSES and isinstance(obj, QWidget):
        return _AccessibleDocument(obj)
    return None


def install_accessible_document_factory() -> None:
    global _factory_installed
    if _factory_installed:
        return
    QAccessible.installFactory(_document_factory)
    _factory_installed = True
