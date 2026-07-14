def test_custom_pages_expose_native_document_interfaces(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication

    from debrief.ui.accessibility_bridge import install_accessible_document_factory
    from debrief.ui.calendar_panel import CalendarPanel
    from debrief.ui.knowledge_tree_view import KnowledgeTreeView

    app = QApplication.instance() or QApplication([])
    install_accessible_document_factory()
    widgets = (KnowledgeTreeView(), CalendarPanel())
    try:
        for widget in widgets:
            interface = QAccessible.queryAccessibleInterface(widget)
            assert interface is not None
            assert interface.role() == QAccessible.Role.Document
            assert interface.text(QAccessible.Text.Name) == widget.accessibleName()
    finally:
        for widget in widgets:
            widget.close()
