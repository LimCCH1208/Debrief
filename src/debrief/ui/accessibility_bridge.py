"""Native accessibility roles for Debrief's custom-painted document pages."""
from __future__ import annotations

from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QAccessibleWidget, QWidget


_DOCUMENT_CLASSES = frozenset({"KnowledgeTreeView", "CalendarPanel"})
_EVIDENCE_SECTION_CLASSES = frozenset({"_EvidenceScrollContent"})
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


class _AccessibleEvidenceSections(QAccessibleWidget):
    """Expose only the code workspace and the explicitly selected tool."""

    def __init__(self, widget: QWidget):
        super().__init__(widget, QAccessible.Role.Section)

    def _sections(self) -> tuple[QWidget, ...]:
        widget = self.widget()
        sections = getattr(widget, "accessible_sections", None)
        return tuple(sections()) if callable(sections) else ()

    def childCount(self) -> int:  # noqa: N802 - Qt virtual
        return len(self._sections())

    def child(self, index: int):
        sections = self._sections()
        if not 0 <= index < len(sections):
            return None
        return QAccessible.queryAccessibleInterface(sections[index])

    def indexOfChild(self, child) -> int:  # noqa: N802 - Qt virtual
        child_object = child.object() if child is not None else None
        try:
            return self._sections().index(child_object)
        except ValueError:
            return -1


def _document_factory(class_name: str, obj):
    if class_name in _DOCUMENT_CLASSES and isinstance(obj, QWidget):
        return _AccessibleDocument(obj)
    if class_name in _EVIDENCE_SECTION_CLASSES and isinstance(obj, QWidget):
        return _AccessibleEvidenceSections(obj)
    return None


def install_accessible_document_factory() -> None:
    global _factory_installed
    if _factory_installed:
        return
    QAccessible.installFactory(_document_factory)
    _factory_installed = True
