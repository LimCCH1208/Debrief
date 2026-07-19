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


def test_evidence_sections_expose_only_the_selected_ax_chapter(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.accessibility_bridge import install_accessible_document_factory
    from debrief.ui.main_window import _EvidenceScrollContent

    app = QApplication.instance() or QApplication([])
    install_accessible_document_factory()
    content = _EvidenceScrollContent()
    primary = QWidget(content)
    practice = QWidget(content)
    concepts = QWidget(content)
    content.bind_accessible_sections(primary, practice, concepts)
    interface = QAccessible.queryAccessibleInterface(content)

    try:
        assert interface is not None
        assert interface.role() == QAccessible.Role.Section
        assert interface.childCount() == 1
        assert interface.child(0).object() is primary

        content.set_accessible_active_tool("practice")
        assert interface.childCount() == 2
        assert interface.child(1).object() is practice
        assert interface.indexOfChild(interface.child(1)) == 1

        content.set_accessible_active_tool("concepts")
        assert interface.childCount() == 2
        assert interface.child(1).object() is concepts

        content.set_accessible_active_tool(None)
        assert interface.childCount() == 1
    finally:
        content.close()
