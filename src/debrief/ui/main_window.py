"""debrief 主窗口 — UI 构造 + Qt event handlers, 业务逻辑全部走 controller."""
from __future__ import annotations

import re
import math
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEventLoop, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QAccessibleEvent, QBrush, QColor,
    QDragEnterEvent, QDropEvent, QFont, QLinearGradient, QPainter, QPen,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QGraphicsOpacityEffect,
    QHBoxLayout, QLabel, QMainWindow, QScrollArea, QSplitter, QSizePolicy,
    QStackedLayout, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)
from loguru import logger

from ..app.chat_controller import ChatController
from ..app.curriculum_controller import CurriculumController
from ..app.import_controller import ImportController
from ..app.model_readiness import has_model_credentials
from ..app.workers import (
    AgentScanWorker, CurriculumSkeletonWorker, DailySummaryWorker, DebtWorker,
    ImportWorker, KeychainRecoveryWorker, ProjectIndexWorker, TaglineWorker,
)
from ..core.llm_router import LLMConfig, LLMRouter
from ..core.model_catalog import model_display_name, runtime_api_base
from ..core.outbound_privacy import consent_is_current
from ..data.config_store import ConfigManager
from ..data.db import DB
from ..engine import agent_icons, project_namer
from ..engine.project_language import language_for_file, profile_for_language
from ..engine.project_scanner import is_safe_project_file
from ..util.async_worker import worker_is_active
from ..util.line_context import LineContext
from . import theme
from .qt_lifecycle import schedule_owned_callback
from .accessibility_bridge import install_accessible_document_factory
from .agent_discovery_view import AgentDiscoveryView
from .app_navigation_rail import AppNavigationRail
from .calendar_panel import CalendarPanel, DaySummaryDialog
from .chat_panel import ChatPanel
from .code_panel import CodePanel
from .concept_panel import ConceptPanel
from .debt_insight_banner import DebtInsightBanner
from .exercise_panel import ExercisePanel
from .icon_loader import load_icon
from .project_transition import ProjectTransitionOverlay
from .repair_context_ribbon import RepairContextRibbon
from .shell_command_rail import ShellCommandRail
from .settings_dialog import SettingsDialog
from .model_picker_dialog import ModelPickerDialog
from .shell_status_rail import ShellStatusFloor, ShellStatusRail, StatusTextMirror
from .quest_celebration import QuestCelebrationOverlay
from .visual_helpers import (
    paint_black_field_lumen,
    paint_twinkling_star_specks,
)


_TAGLINE_REFRESH_BATCH_SIZE = 3
_EXERCISE_CONTEXT_UNSET = object()


def _notify_accessibility_page_change(
    stack: QStackedWidget,
    widget: QWidget,
    *,
    announce: bool = False,
    settled: bool = False,
) -> None:
    """Publish one bounded accessibility update for a stack-page transition."""
    if not QAccessible.isActive():
        return
    target = widget if settled else stack
    event_type = (
        QAccessible.Event.VisibleDataChanged
        if settled
        else QAccessible.Event.PageChanged
    )
    QAccessible.updateAccessibility(QAccessibleEvent(target, event_type))
    if announce:
        message = "。".join(
            value.strip()
            for value in (widget.accessibleName(), widget.accessibleDescription())
            if value.strip()
        )
        if message:
            event = QAccessibleAnnouncementEvent(widget, message)
            event.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
            QAccessible.updateAccessibility(event)


def _initial_window_geometry(available: QRect) -> QRect:
    """Fit the 1400x900 design canvas inside the current Mac work area."""
    if not available.isValid():
        return QRect(0, 0, 1400, 900)
    width = min(1400, max(1, available.width() - 64))
    height = min(900, max(1, available.height() - 72))
    x = available.x() + (available.width() - width) // 2
    y = available.y() + (available.height() - height) // 2
    return QRect(x, y, width, height)


class _AppShellRoot(QWidget):
    """Shared black-field root so every scene inherits the same digital air."""

    _CODE_LINES = (
        ("00", "review.trace(source='agent', project=memory.path)"),
        ("01", "queue.next = model_router.plan(memory.gaps)"),
        ("02", "route = knowledge.debt -> lesson -> exercise"),
        ("03", "cursor.emit(line_context, concept_id)"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._scene_key = "agent"
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(self._advance)
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._sync_motion)
        self.setObjectName("AppShellRoot")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet("QWidget#AppShellRoot { background: transparent; }")

    def uses_reference_site_digital_backdrop(self) -> bool:
        return True

    def uses_nothing_pixel_code_texture(self) -> bool:
        return True

    def uses_vercel_particle_network(self) -> bool:
        return True

    def uses_endel_breathing_lumen(self) -> bool:
        return True

    def uses_neuralink_laboratory_restraint(self) -> bool:
        return True

    def uses_preserved_agent_homepage_canvas(self) -> bool:
        return True

    def uses_application_activity_motion_gate(self) -> bool:
        return True

    def ambient_refresh_interval_ms(self) -> int:
        return self._timer.interval()

    def set_scene_key(self, key: str) -> None:
        self._scene_key = key or "agent"
        self._sync_motion()
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        self._sync_motion()

    def _sync_motion(self, *_args) -> None:
        app = QApplication.instance()
        app_active = app is None or app.applicationState() == Qt.ApplicationState.ApplicationActive
        should_animate = (
            self.isVisible()
            and self._scene_key != "agent"
            and not theme.reduce_motion_enabled()
            and app_active
        )
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        app = QApplication.instance()
        if (
            theme.reduce_motion_enabled()
            or (app is not None and app.applicationState() != Qt.ApplicationState.ApplicationActive)
        ):
            self._sync_motion()
            return
        self._phase = (self._phase + 0.01425) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG))
        if rect.width() < 120 or rect.height() < 90:
            painter.end()
            return

        if self._scene_key == "agent":
            painter.end()
            super().paintEvent(event)
            return

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        self._paint_laboratory_lumen(painter, rect, phase)
        self._paint_particle_network(painter, rect, phase)
        self._paint_code_residue(painter, rect, phase)
        painter.end()
        super().paintEvent(event)

    def _paint_laboratory_lumen(self, painter: QPainter, rect: QRectF, phase: float) -> None:
        paint_black_field_lumen(
            painter,
            rect.adjusted(22.0, 16.0, -22.0, -18.0),
            phase + 0.09,
            tone="#D6E8EE",
            intensity=0.12,
            upper_bias=0.16,
        )

        drift = math.sin(phase * math.tau * 0.32) * rect.width() * 0.018
        band = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.12 + drift, rect.top() + rect.height() * 0.18),
            QPointF(rect.right() - rect.width() * 0.10 + drift, rect.top() + rect.height() * 0.42),
        )
        band.setColorAt(0.0, QColor(255, 255, 255, 0))
        band.setColorAt(0.36, QColor(214, 232, 238, 4))
        band.setColorAt(0.55, QColor(137, 180, 165, 3))
        band.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(band), 0.38))
        painter.drawLine(
            QPointF(rect.left() + rect.width() * 0.10 + drift, rect.top() + rect.height() * 0.24),
            QPointF(rect.right() - rect.width() * 0.08 + drift, rect.top() + rect.height() * 0.34),
        )

    def _paint_particle_network(self, painter: QPainter, rect: QRectF, phase: float) -> None:
        field = rect.adjusted(36.0, 36.0, -36.0, -34.0)
        paint_twinkling_star_specks(
            painter,
            field,
            phase + 0.31,
            density=8,
            tone="#8CB7D2",
            signal_alpha=3,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index in range(4):
            x1 = field.left() + field.width() * (((index * 23 + 11) % 97) / 96)
            y1 = field.top() + field.height() * (((index * 37 + 19) % 101) / 100)
            x2 = field.left() + field.width() * (((index * 41 + 43) % 103) / 102)
            y2 = field.top() + field.height() * (((index * 17 + 61) % 89) / 88)
            wave = (1.0 + math.sin(phase * math.tau * 0.42 + index * 0.73)) / 2.0
            line = QLinearGradient(QPointF(x1, y1), QPointF(x2, y2))
            line.setColorAt(0.0, QColor(255, 255, 255, 0))
            line.setColorAt(0.50, QColor(214, 232, 238, int(1 + wave * 2)))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.22))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def _paint_code_residue(self, painter: QPainter, rect: QRectF, phase: float) -> None:
        font = QFont()
        font.setFamilies(list(theme.FONT_MONO_FAMILIES))
        font.setPointSize(9)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        top = rect.top() + 54.0 + math.sin(phase * math.tau * 0.18) * 1.2
        left = rect.right() - min(610.0, rect.width() * 0.42)
        for index, (line_no, code) in enumerate(self._CODE_LINES):
            y = top + index * 18.0
            if y > rect.bottom() - 90:
                break
            painter.setPen(QPen(QColor(246, 248, 250, 12), 0.2))
            painter.drawText(QPointF(left, y), line_no)
            painter.setPen(QPen(QColor(214, 232, 238, 10 if index % 2 == 0 else 7), 0.2))
            painter.drawText(QPointF(left + 28.0, y), code)
            tick_x = left + 28.0 + min(metrics.horizontalAdvance(code), 420)
            painter.setPen(QPen(QColor(137, 180, 165, 4), 0.22))
            painter.drawLine(QPointF(tick_x + 10.0, y - 4.0), QPointF(rect.right() - 42.0, y - 4.0))


class _DatabaseRecoveryNotice(QFrame):
    """Non-blocking feedback after recovery or safe corruption isolation."""

    dismissed = Signal()

    def __init__(
        self,
        preserved_path: Path,
        *,
        restored: bool,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("DatabaseRecoveryNotice")
        if restored:
            title_text = "学习记录已恢复"
            detail_text = "已回到最近可用进度，原损坏数据库已安全保留。"
            accessible_name = "学习记录恢复通知"
            accessible_description = (
                "学习记录已从最近可用恢复点恢复，原损坏数据库已安全保留在本地数据目录"
            )
        else:
            title_text = "旧学习记录暂未恢复"
            detail_text = "没有找到可用恢复点；原数据库已安全隔离，debrief 可以继续使用。"
            accessible_name = "学习记录隔离通知"
            accessible_description = (
                "损坏数据库没有可用恢复点，原文件已安全保留，应用已使用干净数据库启动"
            )
        self.setAccessibleName(accessible_name)
        self.setAccessibleDescription(accessible_description)
        self.setMinimumHeight(52)
        self.setMaximumHeight(58)
        self.setStyleSheet(
            "QFrame#DatabaseRecoveryNotice {"
            "background: #101211;"
            "border: none;"
            "}"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(26, 8, 18, 8)
        layout.setSpacing(18)

        title = QLabel(title_text, self)
        title.setObjectName("DatabaseRecoveryTitle")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 650; background: transparent;"
        )
        layout.addWidget(title, 0)

        detail = QLabel(detail_text, self)
        detail.setObjectName("DatabaseRecoveryDetail")
        detail.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;"
        )
        detail.setToolTip(f"保留文件：{preserved_path.name}")
        layout.addWidget(detail, 1)

        close_button = QToolButton(self)
        close_button.setObjectName("DatabaseRecoveryDismiss")
        close_button.setIcon(load_icon("x", 16, theme.FG_DIM))
        close_button.setIconSize(QSize(16, 16))
        close_button.setToolTip("关闭恢复通知")
        close_button.setAccessibleName("关闭学习记录恢复通知")
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.setFixedSize(32, 32)
        close_button.setStyleSheet(
            "QToolButton { background: transparent; border: none; padding: 6px; }"
            f"QToolButton:hover {{ color: {theme.FG}; background: {theme.BG_HOVER}; }}"
            f"QToolButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        close_button.clicked.connect(self._dismiss)
        layout.addWidget(close_button, 0)
        self._title = title
        self._detail = detail
        self._dismiss_button = close_button

    def _dismiss(self) -> None:
        self.hide()
        self.dismissed.emit()

    def uses_nonblocking_recovery_feedback(self) -> bool:
        return True


class _EvidenceToolsRail(QFrame):
    """Quiet mode switcher for the three code-evidence workspaces."""

    tool_requested = Signal(str)

    _TOOLS = (
        ("review", "代码复盘", "code-xml", "查看项目代码与逐行复盘"),
        ("practice", "练习验证", "code-xml", "跳到练习验证台"),
        ("concepts", "相关概念", "network", "跳到当前项目的概念索引"),
    )

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("EvidenceToolsRail")
        self.setAccessibleName("代码证据辅助工具")
        self.setFixedHeight(46)
        self.setStyleSheet(
            "QFrame#EvidenceToolsRail { background: transparent; border: none; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(8)

        layout.addStretch(1)

        self._syncing_active_tool = False
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._buttons: dict[str, QToolButton] = {}
        for key, label, glyph, tooltip in self._TOOLS:
            button = QToolButton(self)
            button.setText(label)
            button.setIcon(load_icon(glyph, 16, theme.FG_DIM))
            button.setIconSize(QSize(16, 16))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tooltip)
            button.setAccessibleName(label)
            button.setAccessibleDescription(tooltip)
            button.setMinimumHeight(34)
            button.setStyleSheet(
                "QToolButton { background: transparent; border: none; "
                f"color: {theme.FG_DIM}; padding: 5px 8px; font-size: 13px; }}"
                f"QToolButton:hover {{ color: {theme.FG}; }}"
                "QToolButton:checked { background: transparent; "
                f"color: {theme.ACCENT}; border-bottom: 1px solid {theme.ACCENT}; }}"
                f"QToolButton:focus {{ color: {theme.FG}; border-bottom: 1px solid {theme.FG_FAINT}; }}"
            )
            button.toggled.connect(
                lambda checked, tool=key: self._on_tool_toggled(tool, checked)
            )
            self._button_group.addButton(button)
            layout.addWidget(button)
            self._buttons[key] = button
        self.set_active_tool("review")

    def _on_tool_toggled(self, key: str, checked: bool) -> None:
        if checked and not self._syncing_active_tool:
            self.tool_requested.emit(key)

    def set_active_tool(self, key: str) -> None:
        active_key = key if key in self._buttons else "review"
        self._syncing_active_tool = True
        try:
            for tool, button in self._buttons.items():
                button.setChecked(tool == active_key)
        finally:
            self._syncing_active_tool = False
        self.setAccessibleDescription(f"代码证据模式: {active_key}")

    def uses_exclusive_workspaces(self) -> bool:
        return True


class _EvidenceScrollContent(QWidget):
    """Keep all editors mounted while presenting one focused workspace."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._primary_workspace: QWidget | None = None
        self._practice_panel: QWidget | None = None
        self._concept_panel: QWidget | None = None
        self._accessible_active_tool = "review"
        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.setStackingMode(QStackedLayout.StackingMode.StackOne)

    def bind_accessible_sections(
        self,
        primary_workspace: QWidget,
        practice_panel: QWidget,
        concept_panel: QWidget,
    ) -> None:
        self._primary_workspace = primary_workspace
        self._practice_panel = practice_panel
        self._concept_panel = concept_panel
        self._stack.addWidget(primary_workspace)
        self._stack.addWidget(practice_panel)
        self._stack.addWidget(concept_panel)
        self._stack.setCurrentWidget(primary_workspace)

    def set_accessible_active_tool(self, key: str) -> None:
        next_key = key if key in {"review", "practice", "concepts"} else "review"
        if next_key == self._accessible_active_tool:
            return
        self._accessible_active_tool = next_key
        widgets = {
            "review": self._primary_workspace,
            "practice": self._practice_panel,
            "concepts": self._concept_panel,
        }
        widget = widgets[next_key]
        if widget is not None:
            self._stack.setCurrentWidget(widget)
        labels = {
            "review": "当前显示代码证据与逐行复盘",
            "practice": "当前显示练习验证",
            "concepts": "当前显示相关概念",
        }
        self.setAccessibleDescription(labels[next_key])
        if QAccessible.isActive():
            QAccessible.updateAccessibility(
                QAccessibleEvent(self, QAccessible.Event.PageChanged)
            )

    def accessible_sections(self) -> tuple[QWidget, ...]:
        widgets = {
            "review": self._primary_workspace,
            "practice": self._practice_panel,
            "concepts": self._concept_panel,
        }
        section = widgets[self._accessible_active_tool]
        return (section,) if section is not None else ()

    def current_workspace(self) -> QWidget | None:
        return self._stack.currentWidget()


class MainWindow(QMainWindow):
    _keychain_recovery_done = Signal(bool)

    def __init__(
        self,
        config: ConfigManager,
        db: DB,
        *,
        restore_workspace: bool = True,
    ):
        super().__init__()
        install_accessible_document_factory()
        self.setWindowTitle("debrief — AI 时代的代码复盘平台")
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1400, 900)
        else:
            self.setGeometry(_initial_window_geometry(screen.availableGeometry()))
        self.setAcceptDrops(True)

        self._cfg = config
        self._db = db
        self._router = LLMRouter(self._build_llm_config())
        self._settings_dialog: SettingsDialog | None = None
        self._cfg.subscribe(self._on_config_changed)

        self._project_id: int | None = None
        self._project_root: Path | None = None
        self._project_epoch = 0
        self._model_epoch = 0
        self._retired_project_workers: list[object] = []
        self._closing = False
        self._concepts: list[dict] = []
        self._current_session_id: int | None = None
        self._freeform_exercise_owner: (
            tuple[int, int | None, int | None, str | None, int | None] | None
        ) = None
        self._practice_draft_binding: tuple[int, str] | None = None
        self._current_ctx: LineContext | None = None
        self._current_lesson_id: str | None = None  # Task A: 跟踪用户当前看的 lesson, lesson worker 完成时判断是否抢焦点

        # Controllers — 业务逻辑层, 拆 MainWindow 到 3 个内聚模块
        self._import_ctrl = ImportController(self)
        self._chat_ctrl = ChatController(self)
        self._curriculum_ctrl = CurriculumController(self)

        # --- central shell: custom top commands, pages, route dock, footer ---
        self._shell_root = _AppShellRoot()
        shell_layout = QVBoxLayout(self._shell_root)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self.setCentralWidget(self._shell_root)

        self._shell_commands = ShellCommandRail()
        self._shell_commands.settings_requested.connect(self._open_settings)
        self._shell_commands.model_requested.connect(self._open_model_picker)
        self._shell_commands.reimport_requested.connect(self._import_ctrl.reimport_current)
        self._sync_model_command()
        shell_layout.addWidget(self._shell_commands)

        preserved_database = getattr(db, "preserved_corrupt_database", None)
        restored_database = isinstance(
            getattr(db, "recovered_from_backup", None),
            Path,
        )
        self._database_started_fresh = bool(
            getattr(db, "started_fresh_after_corruption", False)
        )
        self._database_recovery_notice: _DatabaseRecoveryNotice | None = None
        if isinstance(preserved_database, Path):
            self._database_recovery_notice = _DatabaseRecoveryNotice(
                preserved_database,
                restored=restored_database,
                parent=self._shell_root,
            )
            shell_layout.addWidget(self._database_recovery_notice)

        self._stack = QStackedWidget()
        self._stack.setMinimumSize(0, 0)
        self._stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        shell_layout.addWidget(self._stack, 1)

        self._app_nav = AppNavigationRail()
        self._app_nav.view_selected.connect(
            self._on_navigation_selected,
            Qt.ConnectionType.QueuedConnection,
        )
        shell_layout.addWidget(self._app_nav)

        self._agent_view = AgentDiscoveryView()
        self._agent_view.agent_opened.connect(self._on_agent_opened)
        self._agent_view.project_selected.connect(
            self._import_ctrl.on_agent_project_selected,
            Qt.ConnectionType.QueuedConnection,
        )
        self._agent_view.resume_requested.connect(
            self._import_ctrl.on_agent_course_resume_requested,
            Qt.ConnectionType.QueuedConnection,
        )
        self._agent_view.project_browse_requested.connect(self._choose_project_folder)
        self._agent_view.session_unavailable.connect(self._import_ctrl.on_session_unavailable)
        self._agent_page = QScrollArea()
        self._agent_page.setObjectName("AgentMemoryPage")
        self._agent_page.setAccessibleName("项目记忆页面")
        self._agent_page.setAccessibleDescription(
            "浏览本机 Agent 发现的项目记录和可复盘入口，内容可上下滚动"
        )
        self._agent_page.setWidgetResizable(True)
        self._agent_page.setFrameShape(QFrame.Shape.NoFrame)
        self._agent_page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._agent_page.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._agent_page.setStyleSheet(
            "QScrollArea#AgentMemoryPage { background: transparent; border: none; }"
            "QScrollArea#AgentMemoryPage > QWidget > QWidget { background: transparent; }"
        )
        self._agent_page.viewport().setStyleSheet("background: transparent;")
        self._agent_page.setWidget(self._agent_view)
        self._stack.addWidget(self._agent_page)

        self._split_view = self._build_split_view()
        self._stack.addWidget(self._split_view)

        # Workflow E: XP memory, mounted after the status bar exists.
        self._total_xp = 0
        self._home_widget = None

        # Step 2f: 课程大纲 view (第 2 页)
        from .curriculum_view import CurriculumView
        self._curriculum_view = CurriculumView(config=self._cfg)
        self._curriculum_view.set_model_ready(
            has_model_credentials(self._cfg, self._router)
        )
        self._curriculum_view.set_model_readiness_provider(
            lambda: has_model_credentials(self._cfg, self._router)
        )
        self._shell_chrome_repaint_timer = QTimer(self)
        self._shell_chrome_repaint_timer.setSingleShot(True)
        self._shell_chrome_repaint_timer.timeout.connect(self._repaint_shell_chrome)
        self._curriculum_view.code_ref_clicked.connect(self._curriculum_ctrl.on_curriculum_code_ref)
        self._curriculum_view.exercise_submitted.connect(self._curriculum_ctrl.on_exercise_submitted)
        self._curriculum_view.exercise_draft_changed.connect(
            self._curriculum_ctrl.on_exercise_draft_changed
        )
        self._curriculum_view.exercise_runtime_started.connect(
            self._curriculum_ctrl.on_exercise_runtime_started
        )
        self._curriculum_view.exercise_runtime_recorded.connect(
            self._curriculum_ctrl.on_exercise_runtime_recorded
        )
        self._curriculum_view.exercise_runtime_invalidated.connect(
            self._curriculum_ctrl.on_exercise_runtime_invalidated
        )
        self._curriculum_view.repair_retry_requested.connect(
            self._curriculum_ctrl.retry_repair_exercise
        )
        self._curriculum_view.lesson_completed.connect(self._curriculum_ctrl.on_lesson_completed)
        self._curriculum_view.teaching_completed.connect(
            self._curriculum_ctrl.on_lesson_teaching_completed
        )
        self._curriculum_view.part_completed.connect(self._show_part_celebration)
        self._curriculum_view.course_results_requested.connect(
            self._show_course_results
        )
        self._curriculum_view.ask_chat.connect(self._curriculum_ctrl.on_lesson_ask_chat)
        self._curriculum_view.regenerate_requested.connect(self._curriculum_ctrl.regenerate_curriculum)
        self._curriculum_view.model_setup_requested.connect(
            self._recover_or_open_model_picker
        )
        self._curriculum_view.lesson_model_setup_requested.connect(
            self._open_model_picker_for_lesson
        )
        self._curriculum_view.lesson_open_requested.connect(self._curriculum_ctrl.on_lesson_open_requested)
        self._curriculum_view.lesson_story_entered.connect(
            self._curriculum_ctrl.on_lesson_story_entered
        )
        self._curriculum_view.inline_review_submitted.connect(self._curriculum_ctrl.on_inline_review_submitted)
        self._curriculum_view._beat_overlay.blocking_changed.connect(
            self._queue_shell_chrome_repaint
        )
        self._stack.addWidget(self._curriculum_view)
        self._calendar_panel: CalendarPanel | None = None
        self._project_transition = ProjectTransitionOverlay(self._stack)
        self._project_transition.setGeometry(self._stack.rect())
        self._quest_celebration = QuestCelebrationOverlay(self._shell_root)
        self._quest_celebration.setGeometry(self._shell_root.rect())
        self._curriculum: object = None  # Curriculum
        self._curriculum_worker = None
        self._debt_worker = None
        self._lesson_workers: dict[str, QThread] = {}
        self._grade_workers: dict[str, QThread] = {}
        self._daily_workers: set[QThread] = set()
        self._daily_workers_by_key: dict[
            tuple[int | None, str],
            QThread,
        ] = {}
        self._last_daily_worker = None

        self._agent_scan_worker: AgentScanWorker | None = None
        self._project_index_worker: ProjectIndexWorker | None = None
        self._pending_project_index_paths: set[str] = set()
        self._locally_indexed_project_paths: set[str] = set()
        self._agent_scan_refresh_pending = False
        self._agent_scan_completed = False

        # 启动显示项目记忆入口，历史项目仍由 agent 来源分组呈现.
        # 历史项目通过 agent_view 的 5 张卡片 + 列表能直接找到, 不丢失.
        self._stack.setCurrentWidget(self._agent_page)
        self._sync_navigation_for_widget(self._agent_page)

        # --- shell footer ---
        self._shell_floor = ShellStatusFloor()
        shell_layout.addWidget(self._shell_floor)
        self._shell_status = ShellStatusRail()
        self._shell_floor.mount_status(self._shell_status)
        if self._database_started_fresh:
            initial_status = "旧学习记录暂未恢复 · 原损坏数据库已安全隔离"
        elif self._database_recovery_notice is not None:
            initial_status = "学习记录已从最近恢复点恢复 · 原损坏数据库已安全保留"
        else:
            initial_status = "准备就绪。选你的 agent，或直接拖项目文件夹。"
        self._status_label = StatusTextMirror(initial_status, self)
        self._status_label.hide()
        self._status_label.text_changed.connect(self._shell_status.set_status)
        self._shell_status.set_status(self._status_label.text())
        self._debt_label = StatusTextMirror("", self)
        self._debt_label.hide()
        self._debt_label.setStyleSheet(f"color: {theme.FG_DIM};")
        self._debt_label.text_changed.connect(self._shell_status.set_debt)
        try:
            from .home_widget import HomeWidget
            self._home_widget = HomeWidget(self)
            self._shell_floor.mount_memory(self._home_widget)
            self.sync_home_learning_state()
        except Exception:
            logger.exception("HomeWidget 初始化失败")
            self._home_widget = None

        # The launcher has already selected an available platform font. Keep
        # that verified application font instead of replacing it with a family
        # that may not exist on this Windows or Linux machine.
        self.setStyleSheet(theme.GLOBAL_QSS)

        self._import_worker: ImportWorker | None = None
        self._debt_worker: DebtWorker | None = None
        self._tagline_worker: TaglineWorker | None = None
        self._page_anims: list[QPropertyAnimation] = []
        self._page_anim: QPropertyAnimation | None = None
        self._page_animation_page: QWidget | None = None
        self._page_animation_effect: QGraphicsOpacityEffect | None = None
        self._pending_accessibility_page: QWidget | None = None
        self._page_accessibility_timer = QTimer(self)
        self._page_accessibility_timer.setSingleShot(True)
        self._page_accessibility_timer.timeout.connect(self._refresh_current_page_accessibility)
        self._knowledge_entrance_timer = QTimer(self)
        self._knowledge_entrance_timer.setSingleShot(True)
        self._knowledge_entrance_timer.setInterval(80)
        self._knowledge_entrance_timer.timeout.connect(self._play_current_knowledge_entrance)
        self._knowledge_return_page: QWidget | None = None
        self._knowledge_return_project_id: int | None = None
        self._code_evidence_return_page: QWidget | None = None
        self._code_evidence_return_project_id: int | None = None
        self._shell_motion_sync_timer = QTimer(self)
        self._shell_motion_sync_timer.setSingleShot(True)
        self._shell_motion_sync_timer.timeout.connect(self._sync_visible_shell_motion)
        self._keychain_recovery_timer = QTimer(self)
        self._keychain_recovery_timer.setSingleShot(True)
        self._keychain_recovery_timer.setInterval(250)
        self._keychain_recovery_timer.timeout.connect(
            self._retry_keychain_after_activation
        )
        self._keychain_recovery_worker: KeychainRecoveryWorker | None = None
        self._keychain_recovery_mode = ""
        self._keychain_recovery_previous_route: tuple[str, str, str] | None = None
        self._keychain_recovery_previous_execution: tuple | None = None
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(
                self._on_application_state_changed
            )

        # Start only after every shell widget and shutdown guard exists.  This
        # does not depend on the first window paint or event-loop timer, which
        # can be delayed while macOS is restoring or locking the desktop.
        self._refresh_agents()
        if (
            app is not None
            and app.applicationState() == Qt.ApplicationState.ApplicationActive
        ):
            self._schedule_keychain_recovery()
        if restore_workspace:
            schedule_owned_callback(self, 0, self._restore_workspace_context)

    def sync_home_learning_state(self, *, reward: dict | None = None) -> None:
        """Refresh the shell summary from the course's persisted learning state."""
        if self._home_widget is None:
            return
        try:
            progress = self._db.get_learning_progress()
            self._total_xp = int(progress.get("total_xp", 0))
            mastered_count = len(self._db.list_user_mastered_concepts())
            due_count = self._db.count_due_reviews(
                datetime.now().isoformat(timespec="seconds")
            )
            self._home_widget.update_state(
                self._total_xp,
                mastered_count,
                due_count,
                0,
            )
            if reward:
                self._home_widget.show_reward(reward)
        except Exception:
            logger.exception("同步底部学习进度失败, 保留当前显示")

    # ------------------ UI 构造 ------------------

    def import_project(self, path: Path) -> None:
        """Import through the same controller used by drag and agent entry points."""
        self._import_ctrl.import_project(path)

    def _choose_project_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "选择要复盘的项目文件夹",
            str(Path.home()),
            QFileDialog.Option.ShowDirsOnly,
        )
        if selected:
            self.import_project(Path(selected))

    def _build_split_view(self) -> QWidget:
        wrap = QWidget()
        wrap.setAccessibleName("代码证据页面")
        wrap.setAccessibleDescription(
            "在代码复盘、练习验证和相关概念三个模式间切换"
        )
        wrap.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self._repair_ribbon = RepairContextRibbon()
        self._repair_ribbon.hide()
        self._repair_ribbon.return_requested.connect(
            self._return_from_code_evidence
        )
        self._repair_ribbon.mousePressEvent = self._import_ctrl.toggle_debt_banner  # type: ignore
        v.addWidget(self._repair_ribbon)

        # 顶部 debt banner: 只在配置缺失、生成中、错误或用户展开摘要时出现.
        self._debt_banner = DebtInsightBanner()
        self._debt_banner.clicked.connect(self._import_ctrl.toggle_debt_banner)
        self._debt_banner.action_requested.connect(self._open_settings)
        self._debt_banner.hide()
        self._debt_full_text = ""
        self._debt_expanded = False
        v.addWidget(self._debt_banner)

        top = QSplitter(Qt.Orientation.Horizontal)
        top.setObjectName("EvidencePrimaryWorkspace")
        top.setAccessibleName("代码证据与行级复盘工作区")
        top.setAccessibleDescription(
            "左侧选择并阅读代码证据, 右侧复盘当前代码行并提交复盘线索"
        )
        self._evidence_primary_workspace = top

        self._code_panel = CodePanel()
        self._chat_panel = ChatPanel()
        self._exercise = ExercisePanel()
        self._exercise.attempt_started.connect(self._on_freeform_exercise_started)
        self._exercise.attempt_finished.connect(self._on_freeform_exercise_finished)
        self._exercise.draft_changed.connect(self._on_practice_draft_changed)
        self._concept_panel = ConceptPanel()

        # Step 2e+: 防止 splitter 因内容尺寸变化而抖动 (长代码行挤窄 chat 区)
        # 每个 panel minimumWidth=0, sizeHint 不传播, 完全靠 splitter stretch / 用户拖动决定
        for w in (self._code_panel, self._chat_panel, self._exercise, self._concept_panel):
            w.setMinimumWidth(0)

        top.addWidget(self._code_panel)
        top.addWidget(self._chat_panel)
        top.setStretchFactor(0, 3)
        top.setStretchFactor(1, 2)
        top.setChildrenCollapsible(False)
        # 显式指定初始 sizes (像素), splitter 后续不再根据 sizeHint 自动调整
        top.setSizes([900, 600])

        self._evidence_tools = _EvidenceToolsRail()
        self._evidence_tools.tool_requested.connect(self._toggle_evidence_tool)
        v.addWidget(self._evidence_tools)

        # Keep all complex editors mounted, but show one workspace at a time.
        # This avoids the long page where exercise output and concepts compete.
        evidence_content = _EvidenceScrollContent()
        evidence_content.setObjectName("EvidenceScrollContent")
        evidence_content.setAccessibleName("代码证据工作模式")
        evidence_content.setAccessibleDescription("当前显示代码证据与逐行复盘")
        evidence_content.bind_accessible_sections(
            top,
            self._exercise,
            self._concept_panel,
        )
        self._evidence_content = evidence_content
        self._active_evidence_tool = "review"
        v.addWidget(evidence_content, 1)

        # 信号连接 — 全部走 controller
        self._code_panel.line_focused.connect(self._chat_ctrl.on_line_focused)
        self._chat_panel.user_sent.connect(self._chat_ctrl.on_user_question)
        self._chat_panel.assistant_finished.connect(self._chat_ctrl.on_assistant_done)
        self._chat_panel.assistant_finished.connect(self._queue_shell_chrome_repaint)
        self._chat_panel.explain_line_requested.connect(self._chat_ctrl.on_replay_line_requested)
        self._chat_panel.retry_line_requested.connect(self._chat_ctrl.on_replay_retry_requested)
        self._chat_panel.expansion_requested.connect(self._chat_ctrl.on_expansion_requested)
        self._concept_panel.concept_clicked.connect(self._chat_ctrl.on_concept_clicked)
        self._concept_panel.concept_ask_ai.connect(self._chat_ctrl.on_concept_ask_ai)

        from .visual_helpers import bump_explicit_font_sizes

        bump_explicit_font_sizes(wrap, 2)

        return wrap

    def _toggle_evidence_tool(self, key: str) -> None:
        if key not in {"review", "practice", "concepts"}:
            return
        if key == "practice":
            self._bind_practice_draft(self._practice_language())
        self._active_evidence_tool = key
        self._evidence_tools.set_active_tool(key)
        self._evidence_content.set_accessible_active_tool(key)
        self._repaint_shell_chrome()

    def _bind_practice_draft(self, language: str) -> None:
        normalized = profile_for_language(language).name
        project_id = self._project_id
        desired = (
            (int(project_id), normalized)
            if project_id is not None
            else None
        )
        if self._practice_draft_binding == desired:
            self._exercise.set_language(normalized)
            return
        self._flush_practice_draft()
        self._exercise.set_language(normalized)
        self._practice_draft_binding = desired
        row = (
            self._db.get_practice_draft(*desired)
            if desired is not None
            else None
        )
        self._exercise.set_code(str((row or {}).get("code") or ""))

    def _on_practice_draft_changed(self, code: str) -> None:
        binding = self._practice_draft_binding
        if binding is None:
            return
        try:
            self._db.upsert_practice_draft(*binding, code)
        except Exception:
            logger.exception(
                "练习代码草稿写入失败: project_id={} language={}",
                *binding,
            )
            self._exercise.mark_draft_save_failed()
            self._status_label.setText(
                "练习代码草稿未保存 · 当前输入仍在页面中，请检查磁盘空间"
            )
            return
        if self._exercise.mark_draft_saved(code):
            self._status_label.setText("练习代码草稿已恢复保存。")

    def _flush_practice_draft(self) -> None:
        exercise = getattr(self, "_exercise", None)
        if exercise is not None:
            exercise.flush_draft()

    def _practice_language(self) -> str:
        file_path, _line = self._exercise_context_snapshot()
        file_language = language_for_file(file_path) if file_path else None
        if file_language:
            return file_language
        curriculum = getattr(self, "_curriculum", None)
        if (
            curriculum is not None
            and getattr(curriculum, "project_id", None) == self._project_id
        ):
            language = str(getattr(curriculum, "language", "") or "").strip()
            if language:
                return language
        return "Python"

    def _repaint_shell_chrome(self) -> None:
        """Keep custom-painted global navigation visible after workspace swaps."""
        for name in (
            "_shell_commands",
            "_repair_ribbon",
            "_debt_banner",
            "_evidence_tools",
            "_app_nav",
            "_shell_floor",
        ):
            chrome = getattr(self, name, None)
            if chrome is None:
                continue
            if not chrome.isVisible():
                continue
            chrome.raise_()
            chrome.update()
            for child in chrome.findChildren(QWidget):
                if child.isVisible():
                    child.update()

    def _queue_shell_chrome_repaint(self, _active: bool = False) -> None:
        if self._closing:
            return
        if theme.reduce_motion_enabled():
            self._repaint_shell_chrome()
            return
        # Let the overlay visibility change settle before repainting native
        # child controls; frozen Qt builds can otherwise capture the old frame.
        self._shell_chrome_repaint_timer.start(16)

    # ------------------ Drag & Drop ------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                if u.isLocalFile() and Path(u.toLocalFile()).is_dir():
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if self._import_ctrl.handle_drop_urls(event.mimeData().urls()):
            event.acceptProposedAction()

    # ------------------ Win32 WM_DROPFILES fallback ------------------
    # 兼容老式 Win32 drag-drop 协议 (Explorer/legacy apps 仍在用)。
    # Qt 默认只走 OLE IDropTarget; 我们额外注册 DragAcceptFiles 让 WM_DROPFILES 也能进。
    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "_project_transition"):
            self._project_transition.setGeometry(self._stack.rect())
        # Child show events may run before the complete shell is visible. Sync
        # once more on the next event-loop turn so restrained ambient motion
        # does not remain dormant after a cold launch.
        self._shell_motion_sync_timer.start(0)
        if not getattr(self, "_dropfiles_ready", False):
            try:
                import ctypes
                ctypes.windll.shell32.DragAcceptFiles(int(self.winId()), True)
                self._dropfiles_ready = True
            except Exception:
                pass

    def _sync_visible_shell_motion(self) -> None:
        self._agent_view._sync_motion()
        if self._home_widget is not None:
            self._home_widget._sync_signal_timer()

    def _on_application_state_changed(
        self,
        state: Qt.ApplicationState,
    ) -> None:
        if state == Qt.ApplicationState.ApplicationActive:
            self._schedule_keychain_recovery()

    def _schedule_keychain_recovery(self) -> None:
        if self._closing or str(self._cfg.get("api_key") or "").strip():
            return
        recovery_reader = getattr(self._cfg, "api_key_recovery_message", None)
        if not callable(recovery_reader) or not str(recovery_reader() or "").strip():
            return
        self._keychain_recovery_timer.start()

    def _retry_keychain_after_activation(self) -> None:
        """Silently recover a credential that was unreadable while macOS was locked."""
        if self._closing or str(self._cfg.get("api_key") or "").strip():
            return
        self._start_keychain_recovery(mode="activation")

    def _start_keychain_recovery(self, *, mode: str) -> bool:
        recovery_reader = getattr(
            self._cfg,
            "read_api_key_recovery_candidate",
            None,
        )
        if not callable(recovery_reader):
            return False
        worker = self._keychain_recovery_worker
        if worker_is_active(worker):
            if mode == "interactive":
                self._keychain_recovery_mode = mode
            return True
        self._keychain_recovery_mode = mode
        self._keychain_recovery_previous_route = self._model_route_tuple()
        self._keychain_recovery_previous_execution = self._model_execution_tuple()
        worker = KeychainRecoveryWorker(self._cfg, self)
        self._keychain_recovery_worker = worker
        worker.finished_ok.connect(self._complete_keychain_recovery)
        worker.finished.connect(self._release_keychain_recovery_worker)
        worker.start()
        return True

    def _complete_keychain_recovery(self, recovered: str) -> None:
        apply_recovery = getattr(self._cfg, "apply_api_key_recovery", None)
        accepted = bool(
            callable(apply_recovery) and apply_recovery(recovered)
        )
        if self._keychain_recovery_mode == "activation":
            self._finish_activation_keychain_recovery(accepted)
        self._keychain_recovery_done.emit(accepted)

    def _finish_activation_keychain_recovery(self, accepted: bool) -> None:
        if self._closing:
            return
        if not accepted:
            self._sync_model_command()
            return
        previous_route = (
            self._keychain_recovery_previous_route
            or self._model_route_tuple()
        )
        previous_execution = self._keychain_recovery_previous_execution
        resume_course = (
            self._curriculum_view.needs_model_setup()
            or self._curriculum_ctrl._find_persisted_model_submission() is not None
        )
        self._apply_saved_model_configuration(
            previous_route,
            resume_course=resume_course,
            previous_execution=previous_execution,
        )
        self._sync_resume_course_entry()
        if resume_course:
            self._status_label.setText(
                "API Key 已从 macOS 钥匙串自动恢复 · 正在恢复当前关卡"
            )
        else:
            self._status_label.setText("API Key 已从 macOS 钥匙串自动恢复")
        self._import_ctrl.kick_debt_generation()

    def _release_keychain_recovery_worker(self) -> None:
        worker = self.sender()
        if worker is self._keychain_recovery_worker:
            self._keychain_recovery_worker = None
            self._keychain_recovery_mode = ""
            self._keychain_recovery_previous_route = None
            self._keychain_recovery_previous_execution = None
        if isinstance(worker, QThread):
            worker.deleteLater()

    def nativeEvent(self, eventType, message):
        try:
            et = eventType.data().decode() if hasattr(eventType, "data") else str(eventType)
        except Exception:
            et = str(eventType)
        if "windows_generic_MSG" in et or "windows_dispatcher_MSG" in et:
            import ctypes
            from ctypes import wintypes
            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                    ("wParam", wintypes.WPARAM), ("lParam", wintypes.LPARAM),
                    ("time", wintypes.DWORD), ("pt_x", wintypes.LONG), ("pt_y", wintypes.LONG),
                ]
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(MSG)).contents
            except Exception:
                return super().nativeEvent(eventType, message)
            WM_DROPFILES = 0x0233
            if msg.message == WM_DROPFILES:
                try:
                    self._import_ctrl.handle_wm_dropfiles(msg.wParam)
                except Exception:
                    logger.exception("WM_DROPFILES 处理失败")
                return True, 0
        return super().nativeEvent(eventType, message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_project_transition"):
            self._project_transition.setGeometry(self._stack.rect())
        if hasattr(self, "_quest_celebration"):
            self._quest_celebration.setGeometry(self._shell_root.rect())

    def _show_part_celebration(self, part: int) -> None:
        course_complete = bool(
            self._curriculum
            and getattr(self._curriculum, "skeleton", None)
            and all(spec.status == "completed" for spec in self._curriculum.skeleton)
        )
        self._quest_celebration.show_celebration(part, course_complete=course_complete)

    # ------------------ 配置 ------------------

    def _open_settings(self) -> None:
        resume_course = (
            self._curriculum_view.needs_model_setup()
            or self._curriculum_ctrl._find_persisted_model_submission() is not None
        )
        previous_route = self._model_route_tuple()
        previous_execution = self._model_execution_tuple()
        if self._settings_dialog is None:
            self._settings_dialog = SettingsDialog(self._cfg, self)
        dlg = self._settings_dialog
        try:
            if dlg.exec() == SettingsDialog.DialogCode.Accepted:
                self._router.update_config(self._build_llm_config())
                self._discard_settings_dialog()
                self._apply_saved_model_configuration(
                    previous_route,
                    resume_course=resume_course,
                    previous_execution=previous_execution,
                )
                self._import_ctrl.kick_debt_generation()
        except Exception:
            self._discard_settings_dialog()
            raise

    def _discard_settings_dialog(self) -> None:
        dlg = self._settings_dialog
        self._settings_dialog = None
        if dlg is not None:
            dlg.deleteLater()

    def _open_model_picker(self, *, return_context: str | None = None) -> None:
        resume_course = (
            self._curriculum_view.needs_model_setup()
            or self._curriculum_ctrl._find_persisted_model_submission() is not None
        )
        if return_context is None:
            if resume_course:
                return_context = "course"
            elif self._stack.currentWidget() is self._split_view:
                return_context = "code_replay"
            else:
                return_context = "workspace"
        previous_route = self._model_route_tuple()
        previous_execution = self._model_execution_tuple()
        picker = ModelPickerDialog(
            {
                "provider": self._cfg.get("provider", "auto"),
                "model": self._cfg.get("model", ""),
                "api_key": self._cfg.get("api_key", ""),
                "api_base": self._cfg.get("api_base", ""),
                "remote_data_consent_version": self._cfg.get(
                    "remote_data_consent_version", 0
                ),
                "remote_data_consent_scope": self._cfg.get(
                    "remote_data_consent_scope", ""
                ),
                "model_max_output_tokens": self._cfg.get(
                    "model_max_output_tokens", 0
                ),
                "api_key_recovery_message": self._cfg.api_key_recovery_message(),
                "return_context": return_context,
            },
            self,
        )
        try:
            if picker.exec() != ModelPickerDialog.DialogCode.Accepted:
                return
            self._discard_settings_dialog()
            selected = picker.selected_values()
            selected_key = str(selected.get("api_key") or "").strip()
            current_key = str(self._cfg.get("api_key") or "").strip()
            if selected_key == current_key or (not selected_key and current_key):
                selected.pop("api_key", None)
            self._cfg.update(selected)
            self._apply_saved_model_configuration(
                previous_route,
                resume_course=resume_course,
                previous_execution=previous_execution,
            )
            self._import_ctrl.kick_debt_generation()
        finally:
            picker.deleteLater()

    def _open_model_picker_for_lesson(self, lesson_id: str) -> None:
        self._curriculum_ctrl.prepare_lesson_model_recovery(lesson_id)
        self._recover_or_open_model_picker()

    def _recover_or_open_model_picker(
        self,
        *,
        resume_course: bool = True,
        return_context: str = "course",
    ) -> None:
        """Retry a transient Keychain read before making the learner re-enter it."""
        previous_route = self._model_route_tuple()
        previous_execution = self._model_execution_tuple()
        recovered: list[bool] = []
        loop = QEventLoop(self)

        def finish_recovery(accepted: bool) -> None:
            recovered.append(bool(accepted))
            loop.quit()

        self._keychain_recovery_done.connect(finish_recovery)
        try:
            started = self._start_keychain_recovery(mode="interactive")
            if started and not recovered:
                self._status_label.setText(
                    "正在从 macOS 钥匙串恢复 API Key · 界面仍可继续操作"
                )
                loop.exec()
        finally:
            self._keychain_recovery_done.disconnect(finish_recovery)

        if recovered and recovered[-1]:
            self._discard_settings_dialog()
            self._apply_saved_model_configuration(
                previous_route,
                resume_course=resume_course,
                previous_execution=previous_execution,
            )
            self._status_label.setText(
                "API Key 已从 macOS 钥匙串恢复 · 正在恢复当前关卡"
                if resume_course
                else "API Key 已从 macOS 钥匙串恢复 · 可以继续当前代码复盘"
            )
            self._import_ctrl.kick_debt_generation()
            return
        self._open_model_picker(return_context=return_context)

    def _model_route_tuple(self) -> tuple[str, str, str]:
        return (
            str(self._cfg.get("provider", "auto") or "auto"),
            str(self._cfg.get("model", "") or ""),
            str(self._cfg.get("api_base", "") or "").rstrip("/"),
        )

    @staticmethod
    def _llm_execution_tuple(config: LLMConfig) -> tuple:
        return (
            str(config.provider or "auto"),
            str(config.model or ""),
            str(config.data_endpoint or "").rstrip("/"),
            str(config.api_key or ""),
            int(config.remote_data_consent_version or 0),
            str(config.remote_data_consent_scope or ""),
            int(config.max_tokens or 0),
            int(config.model_max_output_tokens or 0),
            float(config.temperature or 0.0),
        )

    def _model_execution_tuple(self) -> tuple:
        return self._llm_execution_tuple(self._build_llm_config())

    def _sync_model_command(self) -> None:
        model = str(self._cfg.get("model", "") or "").strip()
        configured_key = str(self._cfg.get("api_key") or "").strip()
        router_key = str(
            getattr(getattr(self._router, "config", None), "api_key", "") or ""
        ).strip()
        recovery_message = str(self._cfg.api_key_recovery_message() or "").strip()
        self._shell_commands.set_model_state(
            model_name=model_display_name(model) if model else "",
            configured=bool(model),
            ready=has_model_credentials(self._cfg, self._router),
            credential_ready=bool(configured_key or router_key),
            consent_ready=consent_is_current(self._cfg),
            credential_recovery=bool(recovery_message),
        )

    def _apply_saved_model_configuration(
        self,
        previous_route: tuple[str, str, str],
        *,
        resume_course: bool,
        previous_execution: tuple | None = None,
    ) -> None:
        current_route = self._model_route_tuple()
        route_changed = current_route != previous_route
        execution_changed = (
            route_changed
            if previous_execution is None
            else self._model_execution_tuple() != previous_execution
        )
        resuming_model_task = (
            self._retire_course_tasks_for_model_change()
            if execution_changed
            else False
        )
        session_only_key = (
            bool(str(self._cfg.get("api_key") or "").strip())
            and self._cfg.api_key_storage_label() == "仅当前会话"
        )
        if (
            route_changed
            and self._curriculum is not None
            and not resume_course
            and not resuming_model_task
        ):
            display_model = model_display_name(current_route[1])
            self._curriculum_view.show_model_route_changed(display_model)
            status = f"{display_model} 已接入"
            if session_only_key:
                status += " · API Key 仅本次使用"
            self._status_label.setText(f"{status} · 课程待应用")
        elif resume_course or resuming_model_task:
            status = "模型已接入"
            if session_only_key:
                status += " · API Key 仅本次使用"
            self._status_label.setText(f"{status} · 正在恢复当前关卡")
            self._curriculum_ctrl.resume_after_model_setup()
        else:
            status = "复盘大模型已更新"
            if session_only_key:
                status += " · API Key 仅本次使用"
            self._status_label.setText(status)

    def _build_llm_config(self) -> LLMConfig:
        return LLMConfig(
            model=str(self._cfg.get("model", "")),
            api_key=str(self._cfg.get("api_key") or "") or None,
            provider=str(self._cfg.get("provider", "auto") or "auto"),
            api_base=runtime_api_base(
                str(self._cfg.get("provider", "auto") or "auto"),
                str(self._cfg.get("api_base") or ""),
            ),
            data_endpoint=str(self._cfg.get("api_base") or ""),
            remote_data_consent_version=int(
                self._cfg.get("remote_data_consent_version", 0) or 0
            ),
            remote_data_consent_scope=str(
                self._cfg.get("remote_data_consent_scope", "") or ""
            ),
            max_tokens=max(
                256,
                min(131072, int(self._cfg.get("max_tokens", 16000))),
            ),
            model_max_output_tokens=(
                max(
                    1,
                    int(self._cfg.get("model_max_output_tokens", 0)),
                )
                if int(self._cfg.get("model_max_output_tokens", 0) or 0) > 0
                else None
            ),
            temperature=float(self._cfg.get("temperature", 0.3)),
        )

    def _on_config_changed(self, changed: dict) -> None:
        if any(k in changed for k in (
            "provider",
            "model",
            "api_key",
            "api_base",
            "remote_data_consent_version",
            "remote_data_consent_scope",
            "max_tokens",
            "model_max_output_tokens",
            "temperature",
        )):
            new_config = self._build_llm_config()
            old_execution = self._llm_execution_tuple(self._router.config)
            new_execution = self._llm_execution_tuple(new_config)
            if new_execution != old_execution:
                self._model_epoch = int(getattr(self, "_model_epoch", 0)) + 1
            self._router.update_config(new_config)
            self._curriculum_view.set_model_ready(
                has_model_credentials(self._cfg, self._router)
            )
            if hasattr(self, "_shell_commands"):
                self._sync_model_command()

    # ------------------ App-shell navigation ------------------

    def _show_page(self, widget: QWidget, *, duration_ms: int = 220) -> None:
        """Switch central stack pages with a calm macOS-style source-field fade."""
        self._sync_navigation_for_widget(widget)
        self._cancel_page_animations()
        if widget is not getattr(self, "_knowledge_tree_view", None):
            self._knowledge_entrance_timer.stop()
        if self._stack.currentWidget() is widget:
            _notify_accessibility_page_change(
                self._stack, widget, announce=True, settled=True,
            )
            return
        self._stack.setCurrentWidget(widget)
        _notify_accessibility_page_change(self._stack, widget)
        self._pending_accessibility_page = widget
        self._page_accessibility_timer.start(0)
        if self._shell_commands.isVisible():
            self._shell_commands.raise_()
        self._repaint_shell_chrome()
        if theme.reduce_motion_enabled() or duration_ms <= 0:
            return
        transition = getattr(self, "_project_transition", None)
        if transition is not None and transition.isVisible():
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.68)
        widget.setGraphicsEffect(effect)
        if self._page_anim is None:
            self._page_anim = QPropertyAnimation(effect, b"opacity", self)
            self._page_anim.finished.connect(self._finish_page_animation)
        else:
            self._page_anim.setTargetObject(effect)
            self._page_anim.setPropertyName(b"opacity")
        anim = self._page_anim
        anim.setDuration(duration_ms)
        anim.setStartValue(0.68)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        self._page_animation_page = widget
        self._page_animation_effect = effect
        self._page_anims[:] = [anim]
        anim.start()

    def _cancel_page_animations(self) -> None:
        if self._page_anim is not None:
            self._page_anim.stop()
            self._page_anim.setTargetObject(None)
        page = self._page_animation_page
        effect = self._page_animation_effect
        if page is not None and effect is not None and page.graphicsEffect() is effect:
            page.setGraphicsEffect(None)
        self._page_animation_page = None
        self._page_animation_effect = None
        self._page_anims.clear()

    def _finish_page_animation(self) -> None:
        page = self._page_animation_page
        effect = self._page_animation_effect
        if self._page_anim is not None:
            self._page_anim.setTargetObject(None)
        if page is not None and effect is not None and page.graphicsEffect() is effect:
            page.setGraphicsEffect(None)
        self._page_animation_page = None
        self._page_animation_effect = None
        self._page_anims.clear()
        self._repaint_shell_chrome()
        if page is not None and self._stack.currentWidget() is page:
            _notify_accessibility_page_change(self._stack, page, settled=True)

    def _refresh_current_page_accessibility(self) -> None:
        page = self._pending_accessibility_page
        self._pending_accessibility_page = None
        if page is not None and self._stack.currentWidget() is page:
            _notify_accessibility_page_change(
                self._stack, page, announce=True, settled=True,
            )

    def _play_current_knowledge_entrance(self) -> None:
        page = getattr(self, "_knowledge_tree_view", None)
        if page is not None and self._stack.currentWidget() is page and page.isVisible():
            page.play_entrance()

    def _sync_navigation_for_widget(self, widget: QWidget) -> None:
        if not hasattr(self, "_app_nav"):
            return
        project_root = getattr(self, "_project_root", None)
        self._app_nav.set_project_context(project_root.name if project_root is not None else None)
        if hasattr(self, "_shell_commands"):
            self._shell_commands.set_project_available(project_root is not None)
        if widget in (
            getattr(self, "_agent_page", None),
            getattr(self, "_agent_view", None),
        ):
            self._app_nav.set_current("agent")
            self._shell_root.set_scene_key("agent")
        elif widget is getattr(self, "_curriculum_view", None):
            self._app_nav.set_current("curriculum")
            self._shell_root.set_scene_key("curriculum")
        elif widget is getattr(self, "_split_view", None):
            self._app_nav.set_current("split")
            self._shell_root.set_scene_key("split")
        elif widget is getattr(self, "_knowledge_tree_view", None):
            self._app_nav.set_current("knowledge")
            self._shell_root.set_scene_key("knowledge")
        elif widget is getattr(self, "_calendar_panel", None):
            self._app_nav.set_current("calendar")
            self._shell_root.set_scene_key("calendar")

    def _on_navigation_selected(self, key: str) -> None:
        labels = {
            "agent": "项目记忆",
            "curriculum": "课程闯关",
            "split": "代码证据",
            "knowledge": "概念账本",
            "calendar": "复盘轨迹",
        }
        if key != "agent" and self._project_root is None:
            self._show_agent_view()
            self._status_label.setText("先在项目记忆中选择 Agent 项目，再进入项目页面。")
            return
        if key in labels:
            self._status_label.setText(f"正在打开{labels[key]}…")
            self._remember_workspace_view(key)
        if key == "agent":
            self._show_agent_view()
        elif key == "curriculum":
            self._curriculum_ctrl.show_curriculum()
        elif key == "split":
            from_curriculum = (
                self._stack.currentWidget() is self._curriculum_view
            )
            preserve_replay = (
                from_curriculum and self._chat_panel.has_replay_context()
            )
            if preserve_replay:
                self._curriculum_ctrl.preserve_active_lesson_return()
            self._show_split_view(
                prefer_curriculum_evidence=(
                    from_curriculum and not preserve_replay
                )
            )
        elif key == "knowledge":
            self._show_knowledge_tree()
        elif key == "calendar":
            self._open_calendar()

    def _show_course_results(self) -> None:
        self._on_navigation_selected("calendar")

    def _remember_workspace_view(self, key: str) -> None:
        if key not in {"agent", "curriculum", "split", "knowledge", "calendar"}:
            return
        update = {}
        if str(self._cfg.get("last_view", "agent") or "agent") != key:
            update["last_view"] = key
        if self._project_root is not None:
            path_text = str(self._project_root)
            if str(self._cfg.get("last_project_path", "") or "") != path_text:
                update["last_project_path"] = path_text
        if update:
            self._cfg.update(update)

    def _restore_workspace_context(self) -> None:
        self._sync_resume_course_entry()
        key = str(self._cfg.get("last_view", "agent") or "agent")
        if key != "agent":
            self._cfg.set("last_view", "agent")

    # ------------------ v0.3: 我的 agent 入口 ------------------

    def _refresh_agents(self) -> None:
        """Start local Agent discovery without blocking the Qt UI thread."""
        if self._closing:
            return
        if self._agent_scan_worker and self._agent_scan_worker.isRunning():
            self._agent_scan_refresh_pending = True
            return
        self._agent_scan_refresh_pending = False
        # Pillow icon decoding stays on the GUI thread: it is short (cached in
        # normal runs) and avoids first-install image work racing Qt painting.
        icons = agent_icons.ensure_all_icons(force=False)
        worker = AgentScanWorker(icons=icons)
        self._agent_scan_worker = worker
        worker.finished_ok.connect(
            lambda agents, owner=worker: self._on_agents_discovered(agents, owner)
        )
        worker.finished_err.connect(
            lambda error, owner=worker: self._on_agent_scan_failed(error, owner)
        )
        worker.finished.connect(
            lambda owner=worker: self._on_agent_scan_finished(owner)
        )
        worker.start()

    def _on_agents_discovered(
        self,
        agents: list,
        worker: AgentScanWorker | None = None,
    ) -> None:
        current_worker = getattr(self, "_agent_scan_worker", None)
        if worker is not None and worker is not current_worker:
            logger.info("丢弃已过期的 Agent 扫描结果")
            return
        worker = worker or current_worker
        active_id = getattr(self._agent_view, "_active_id", None)
        overview_reader = getattr(self._agent_view, "is_showing_overview", None)
        restore_detail = callable(overview_reader) and not overview_reader()
        project_indexes = getattr(worker, "project_indexes", None)
        project_learning_states = self._collect_project_learning_states(agents)
        if project_indexes is None:
            self._agent_view.set_agents(
                agents,
                project_learning_states=project_learning_states,
            )
        else:
            self._agent_view.set_agents(
                agents,
                project_indexes=project_indexes,
                project_learning_states=project_learning_states,
            )
        restore_agent_detail = getattr(self._agent_view, "restore_agent_detail", None)
        if restore_detail and active_id and callable(restore_agent_detail):
            restore_agent_detail(active_id)
        self._agent_scan_completed = True
        self._sync_resume_course_entry()
        schedule_owned_callback(self, 0, self._reset_agent_overview_scroll)
        total = sum(a.project_count for a in agents)
        logger.info("agent 扫描: {} 家 / {} 个项目", len(agents), total)
        # Agent discovery is local-only. Do not upload README or manifest
        # content merely because the app started; the local index is enough
        # until the user explicitly begins a model-backed replay.

    def _on_agent_scan_finished(self, worker: AgentScanWorker) -> None:
        if worker is not self._agent_scan_worker:
            return
        self._agent_scan_worker = None
        if self._closing:
            self._agent_scan_refresh_pending = False
            return
        if self._agent_scan_refresh_pending:
            self._agent_scan_refresh_pending = False
            self._refresh_agents()

    def _collect_project_learning_states(self, agents: list) -> dict[str, dict]:
        """Build local-only course status shown before a project is opened."""
        summaries: dict[str, dict] = {}
        for project in (item for agent in agents for item in agent.projects):
            if project.path not in summaries:
                summaries[project.path] = MainWindow._project_learning_state(
                    self,
                    project.path,
                )
        return summaries

    def _project_learning_state(self, project_path: str) -> dict:
        """Summarize one persisted route without selecting or uploading it."""
        from ..engine.curriculum_planner import (
            inspect_cached_lesson_checkpoint,
            inspect_curriculum_route_status,
        )
        from ..engine.gameful_learning import project_course_status

        row = self._db.get_project_by_path(project_path)
        path = Path(project_path)
        if row is None and path.is_dir():
            row = self._db.get_project_by_path(str(path.resolve()))
        if row is None:
            return vars(project_course_status([]))
        project_id = int(row["id"])
        lessons, source_changes, refresh_reason, cached_lesson_count = (
            inspect_curriculum_route_status(
                project_id,
                expected_project_path=project_path,
            )
        )
        if refresh_reason == "prompt_upgrade" and cached_lesson_count:
            return {
                "phase": "prompt_upgrade",
                "action_label": "更新课程",
                "status_label": "课程待更新",
                "detail": (
                    f"{cached_lesson_count} 关课程和学习进度已保留"
                    " · 打开后按新版教学标准更新"
                ),
                "position": 0,
                "total": cached_lesson_count,
                "source_change_count": 0,
            }
        if source_changes:
            count = len(source_changes)
            return {
                "phase": "source_changed",
                "action_label": "更新课程",
                "status_label": "代码已更新",
                "detail": f"{count} 个课程证据文件已变化 · 学习进度会保留",
                "position": 0,
                "total": 0,
                "source_change_count": count,
            }
        states = {
            str(state.get("lesson_id") or ""): state
            for state in self._db.list_learning_node_states(project_id)
        }
        runs = {
            str(run.get("lesson_id") or ""): run
            for run in self._db.list_learning_quest_runs(project_id)
        }
        presented = vars(project_course_status(lessons, states, runs))
        if presented.get("phase") == "waiting_model":
            lesson_id = str(presented.get("lesson_id") or "")
            run = runs.get(lesson_id) or {}
            lesson_cached, answer_saved = inspect_cached_lesson_checkpoint(
                project_id,
                lesson_id,
                checkpoint_index=int(run.get("checkpoint_index") or 1),
                expected_project_path=project_path,
            )
            presented.update({
                "lesson_cached": lesson_cached,
                "answer_saved": answer_saved,
            })
            position = max(1, int(presented.get("position") or 1))
            total = max(position, int(presented.get("total") or position))
            if not lesson_cached:
                presented.update({
                    "status_label": "关卡待生成",
                    "detail": f"第 {position}/{total} 关 · 路线已保留，当前关卡待生成",
                })
            elif not answer_saved:
                presented.update({
                    "status_label": "检查点待恢复",
                    "detail": f"第 {position}/{total} 关 · 回到当前检查点后重新作答",
                })
        return MainWindow._course_status_with_model_recovery(self, presented)

    def _course_status_with_model_recovery(self, status: dict) -> dict:
        """避免把凭据恢复状态误报成模型仍在判分。"""
        presented = dict(status)
        if presented.get("phase") != "waiting_model":
            return presented
        recovery_reader = getattr(
            getattr(self, "_cfg", None),
            "api_key_recovery_message",
            None,
        )
        if not callable(recovery_reader) or not str(recovery_reader() or "").strip():
            return presented
        position = max(1, int(presented.get("position") or 1))
        total = max(position, int(presented.get("total") or position))
        if presented.get("answer_saved"):
            detail = f"第 {position}/{total} 关 · 答案已保存，不会丢失"
        elif presented.get("lesson_cached"):
            detail = f"第 {position}/{total} 关 · 回到当前检查点后重新作答"
        else:
            detail = f"第 {position}/{total} 关 · 路线已保留，当前关卡待生成"
        presented.update({
            "status_label": "API Key 待验证",
            "detail": detail,
            "model_recovery_required": True,
        })
        return presented

    def _sync_resume_course_entry(self) -> None:
        """Expose the last real course on the Agent homepage without auto-opening it."""
        path_text = str(self._cfg.get("last_project_path", "") or "").strip()
        path = Path(path_text) if path_text else None
        row = (
            self._db.get_project_by_path(path_text)
            if path is not None and path.is_dir()
            else None
        )
        if row is None and path is not None and path.is_dir():
            row = self._db.get_project_by_path(str(path.resolve()))
        if row is None:
            self._agent_view.set_resume_course(None)
            return
        state = self._project_learning_state(path_text)
        if state.get("phase") == "new":
            self._agent_view.set_resume_course(None)
            return
        self._agent_view.set_resume_course({
            "path": path_text,
            "title": str(row.get("name") or path.name),
            "action_label": state.get("action_label"),
            "status_label": state.get("status_label"),
            "detail": state.get("detail"),
            "lesson_id": state.get("lesson_id"),
        })

    def _reset_agent_overview_scroll(self) -> None:
        if (
            self._stack.currentWidget() is self._agent_page
            and self._agent_view.is_showing_overview()
        ):
            self._agent_view.reset_overview_scroll()
            self._agent_page.verticalScrollBar().setValue(0)

    def _on_agent_scan_failed(
        self,
        error: str,
        worker: AgentScanWorker | None = None,
    ) -> None:
        if worker is not None and worker is not self._agent_scan_worker:
            return
        logger.error("agent_discovery 失败: {}", error)
        had_completed_scan = getattr(self, "_agent_scan_completed", False)
        self._agent_scan_completed = True
        if had_completed_scan:
            self._status_label.setText(
                "本机 Agent 记录刷新失败 · 已保留上一次扫描结果，稍后返回项目记忆会自动重试。"
            )
        else:
            self._agent_view.show_scan_failure()
            self._status_label.setText(
                "本机 Agent 记录扫描失败 · 可直接选择项目文件夹；返回项目记忆会自动重试。"
            )

    def _kick_off_tagline_worker(self) -> None:
        """收集所有项目路径, 跳掉已缓存的, 剩下喂给 TaglineWorker."""
        if self._project_id is not None or self._import_ctrl._pending_import_root is not None:
            logger.info("项目复盘已进入关键路径，跳过后台 tagline 生成")
            return
        if self._tagline_worker and self._tagline_worker.isRunning():
            return
        cached = project_namer.load_cache()
        all_paths = self._agent_view.all_project_paths()
        need = [
            p for p in all_paths
            if not project_namer.cache_entry_is_complete(cached.get(p))
        ]
        if not need:
            return
        if not has_model_credentials(self._cfg, self._router):
            logger.info("模型链路未完整配置, 跳过 tagline 生成")
            return
        total = len(need)
        need = need[:_TAGLINE_REFRESH_BATCH_SIZE]
        logger.info("tagline 待生成: {} 个（本次处理 {} 个）", total, len(need))
        self._tagline_worker = TaglineWorker(self._router, need)
        self._tagline_worker.one_done.connect(self._on_tagline_done)
        self._tagline_worker.start()

    def _on_tagline_done(self, path: str, tagline: str) -> None:
        self._agent_view.apply_taglines({path: tagline})

    def shutdown_startup_workers(self, wait_ms: int = 5000) -> bool:
        """Cancel active workers within one bounded shutdown window."""
        chat_controller = getattr(self, "_chat_ctrl", None)
        stop_inline_threads = getattr(
            chat_controller,
            "_stop_inline_threads",
            None,
        )
        inline_threads = (
            stop_inline_threads()
            if callable(stop_inline_threads)
            else ()
        )
        workers = [
            self._agent_scan_worker,
            getattr(self, "_keychain_recovery_worker", None),
            getattr(self, "_project_index_worker", None),
            self._tagline_worker,
            self._import_worker,
            self._debt_worker,
            self._curriculum_worker,
            getattr(self, "_last_daily_worker", None),
            *getattr(self, "_daily_workers", set()),
            *self._lesson_workers.values(),
            *self._grade_workers.values(),
            *self._curriculum_ctrl._retry_workers.values(),
            *getattr(self._curriculum_ctrl, "_progress_workers", {}).values(),
            getattr(self, "_chat_panel", None),
            getattr(self, "_exercise", None),
            getattr(self, "_curriculum_view", None),
            *getattr(self, "_retired_project_workers", []),
            *inline_threads,
        ]
        workers = list(dict.fromkeys(worker for worker in workers if worker is not None))
        for worker in workers:
            if not worker_is_active(worker):
                continue
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
            else:
                worker.requestInterruption()

        deadline = time.monotonic() + wait_ms / 1000
        all_stopped = True
        for worker in workers:
            remaining_ms = max(0, int((deadline - time.monotonic()) * 1000))
            if worker_is_active(worker) and (
                remaining_ms == 0 or not worker.wait(remaining_ms)
            ):
                logger.warning("{} 未在退出时限内停止", type(worker).__name__)
                all_stopped = False
        return all_stopped

    def _retire_project_tasks(self) -> None:
        """Invalidate and stop work owned by the project being left."""
        flush_practice_draft = getattr(self, "_flush_practice_draft", None)
        if callable(flush_practice_draft):
            flush_practice_draft()
        self._practice_draft_binding = None
        self._project_epoch += 1
        workers = [
            self._curriculum_worker,
            self._debt_worker,
            self._last_daily_worker,
            *getattr(self, "_daily_workers", set()),
            *self._lesson_workers.values(),
            *self._grade_workers.values(),
            *self._curriculum_ctrl._retry_workers.values(),
            *getattr(self._curriculum_ctrl, "_progress_workers", {}).values(),
        ]
        for worker in dict.fromkeys(item for item in workers if item is not None):
            if not worker_is_active(worker):
                continue
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
            else:
                worker.requestInterruption()
            if worker not in self._retired_project_workers:
                self._retired_project_workers.append(worker)
                finished = getattr(worker, "finished", None)
                if finished is not None:
                    finished.connect(self._prune_retired_project_workers)
        chat_panel = getattr(self, "_chat_panel", None)
        if chat_panel is not None and chat_panel.isRunning():
            retire_chat = getattr(chat_panel, "retire_for_project_change", None)
            if callable(retire_chat):
                retire_chat()
            else:
                chat_panel.request_stop()
        exercise = getattr(self, "_exercise", None)
        reset_exercise = getattr(exercise, "reset_project_context", None)
        if callable(reset_exercise):
            reset_exercise()
        if exercise is not None:
            exercise.request_stop()
        curriculum_view = getattr(self, "_curriculum_view", None)
        if curriculum_view is not None:
            curriculum_view.request_stop()
        self._curriculum_worker = None
        self._debt_worker = None
        self._last_daily_worker = None
        getattr(self, "_daily_workers", set()).clear()
        getattr(self, "_daily_workers_by_key", {}).clear()
        self._lesson_workers.clear()
        self._grade_workers.clear()
        self._curriculum_ctrl._retry_workers.clear()
        getattr(self._curriculum_ctrl, "_progress_workers", {}).clear()
        self._curriculum_ctrl.reset_project_context()
        self._chat_ctrl.reset_project_context()
        reset_curriculum_view = getattr(self._curriculum_view, "reset_project_context", None)
        if callable(reset_curriculum_view):
            reset_curriculum_view()
        self._current_lesson_id = None

    def _retire_course_tasks_for_model_change(self) -> bool:
        """Cancel work owned by the old model and remember the visible checkpoint."""
        controller = self._curriculum_ctrl
        chat_controller = getattr(self, "_chat_ctrl", None)
        if chat_controller is not None:
            retire_chat = getattr(chat_controller, "retire_model_context", None)
            if callable(retire_chat):
                retire_chat()
        chat_panel = getattr(self, "_chat_panel", None)
        if chat_panel is not None and chat_panel.isRunning():
            retire_stream = getattr(chat_panel, "retire_for_model_change", None)
            if callable(retire_stream):
                retire_stream()
            else:
                chat_panel.request_stop()
        skeleton = self._curriculum_worker
        active_skeleton = worker_is_active(skeleton)
        active_lessons = {
            lesson_id: worker
            for lesson_id, worker in self._lesson_workers.items()
            if worker_is_active(worker)
        }
        active_grades = {
            lesson_key: worker
            for lesson_key, worker in self._grade_workers.items()
            if worker_is_active(worker)
        }
        active_retries = {
            lesson_key: worker
            for lesson_key, worker in controller._retry_workers.items()
            if worker_is_active(worker)
        }
        debt = self._debt_worker if worker_is_active(self._debt_worker) else None
        daily_workers = {
            worker
            for worker in getattr(self, "_daily_workers", set())
            if worker_is_active(worker)
        }
        if worker_is_active(self._last_daily_worker):
            daily_workers.add(self._last_daily_worker)

        resume_needed = active_skeleton
        if active_skeleton:
            controller._pending_model_skeleton = True

        if active_grades:
            controller._pending_model_submissions.clear()
            controller._pending_model_submission = None
            controller._pending_model_lesson_id = None
            for lesson_key, worker in active_grades.items():
                answer = str(getattr(worker, "_answer", "") or "")
                if not answer:
                    continue
                controller._remember_pending_model_submission(lesson_key, answer)
                lesson_id = lesson_key.split("#", 1)[0]
                controller._persist_waiting_model_submission(
                    lesson_id,
                    (
                        int(lesson_key.split("#", 1)[1])
                        if "#" in lesson_key
                        and lesson_key.split("#", 1)[1].isdigit()
                        else 0
                    ),
                )
                if controller._pending_model_lesson_id is None:
                    controller._pending_model_lesson_id = lesson_id
                resume_needed = True
        elif active_retries:
            lesson_key = next(iter(active_retries))
            controller._pending_model_retry_key = lesson_key
            controller._pending_model_lesson_id = lesson_key.split("#", 1)[0]
            resume_needed = True
        else:
            visible_lesson = next(
                (
                    lesson_id
                    for lesson_id, worker in active_lessons.items()
                    if bool(getattr(worker, "_user_facing", True))
                ),
                None,
            )
            if visible_lesson:
                controller._pending_model_lesson_id = visible_lesson
                resume_needed = True

        workers = [
            skeleton if active_skeleton else None,
            *active_lessons.values(),
            *active_grades.values(),
            *active_retries.values(),
            debt,
            *daily_workers,
        ]
        for worker in dict.fromkeys(item for item in workers if item is not None):
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
            else:
                worker.requestInterruption()
            if worker not in self._retired_project_workers:
                self._retired_project_workers.append(worker)
                finished = getattr(worker, "finished", None)
                if finished is not None:
                    finished.connect(self._prune_retired_project_workers)

        self._curriculum_worker = None
        self._debt_worker = None
        self._last_daily_worker = None
        getattr(self, "_daily_workers", set()).clear()
        getattr(self, "_daily_workers_by_key", {}).clear()
        self._lesson_workers.clear()
        self._grade_workers.clear()
        controller._retry_workers.clear()
        return resume_needed

    def _prune_retired_project_workers(self) -> None:
        self._retired_project_workers[:] = [
            worker for worker in self._retired_project_workers if worker_is_active(worker)
        ]

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._closing = True
        flush_practice_draft = getattr(self, "_flush_practice_draft", None)
        if callable(flush_practice_draft):
            flush_practice_draft()
        if not self.shutdown_startup_workers():
            self._closing = False
            self._status_label.setText("后台任务正在取消，完成后才能安全退出。请稍候再关闭。")
            event.ignore()
            return
        self._shell_motion_sync_timer.stop()
        self._shell_chrome_repaint_timer.stop()
        self._discard_settings_dialog()
        super().closeEvent(event)

    def _show_agent_view(self) -> None:
        agents = list(self._agent_view._agents.values())
        if agents:
            self._agent_view.set_project_learning_states(
                self._collect_project_learning_states(agents)
            )
        self._sync_resume_course_entry()
        self._agent_view.show_overview()
        self._agent_page.verticalScrollBar().setValue(0)
        self._status_label.setText("项目记忆已打开。选择一个 Agent 查看本机项目记录。")
        self._show_page(self._agent_page)
        if getattr(self, "_agent_scan_completed", False):
            self._refresh_agents()

    def _on_agent_opened(self, _agent_id: str, agent_name: str) -> None:
        schedule_owned_callback(
            self,
            0,
            lambda: self._agent_page.verticalScrollBar().setValue(0),
        )
        agent = self._agent_view._agents.get(_agent_id)
        count = agent.project_count if agent is not None else 0
        if count:
            paths = [
                path
                for path in self._agent_view.paths_needing_local_index(_agent_id)
                if path not in self._locally_indexed_project_paths
            ]
            self._queue_local_project_indexes(paths)
            self._status_label.setText(
                f"{agent_name} 项目记忆已打开 · 发现 {count} 个项目。选择一条路线进入复盘。"
            )
        elif agent is not None and agent.has_local_records:
            self._status_label.setText(
                f"{agent_name} 已发现本地开发记录 · 暂未关联到有效项目。可重新选择项目文件夹。"
            )
        else:
            self._status_label.setText(
                f"{agent_name} 本机扫描完成 · 未发现本地开发记录。"
            )

    def _queue_local_project_indexes(self, paths: list[str]) -> None:
        self._pending_project_index_paths.update(str(path) for path in paths if path)
        if (
            self._project_index_worker is not None
            and self._project_index_worker.isRunning()
        ):
            return
        self._start_local_project_index_worker()

    def _start_local_project_index_worker(self) -> None:
        if self._closing or not self._pending_project_index_paths:
            return
        paths = sorted(self._pending_project_index_paths)
        self._pending_project_index_paths.clear()
        self._locally_indexed_project_paths.update(paths)
        worker = ProjectIndexWorker(paths)
        self._project_index_worker = worker
        worker.finished_ok.connect(self._on_local_project_indexes_ready)
        worker.finished.connect(
            lambda owner=worker: self._on_local_project_index_worker_finished(owner)
        )
        worker.start()

    def _on_local_project_indexes_ready(self, indexes: dict) -> None:
        self._agent_view.apply_project_indexes(indexes)

    def _on_local_project_index_worker_finished(
        self,
        worker: ProjectIndexWorker,
    ) -> None:
        if worker is not self._project_index_worker:
            return
        self._project_index_worker = None
        self._start_local_project_index_worker()

    def _show_split_view(self, *, prefer_curriculum_evidence: bool = False) -> None:
        if self._project_id is None:
            self._status_label.setText("尚未选择项目。代码证据页已打开，可回到「项目记忆」选择项目。")
        else:
            self._ensure_code_project()
            if prefer_curriculum_evidence:
                self._curriculum_ctrl.focus_current_lesson_evidence()
        self._show_page(self._split_view)

    def _ensure_code_project(self) -> None:
        root = self._project_root
        if root is None or self._code_panel.project_root() == root:
            return
        self._code_panel.set_project(root)

    def _show_knowledge_tree(self) -> None:
        """Workflow D: 切到黄金树知识树视图.

        - lazy import + lazy create (首次切才建)
        - 每次切都重新 load_data + play_entrance (用户随时看最新状态)
        """
        tree = getattr(self, "_knowledge_tree_view", None)
        current_page = self._stack.currentWidget()
        if current_page is not tree and current_page in {
            self._agent_page,
            self._curriculum_view,
            self._split_view,
            self._calendar_panel,
        }:
            self._knowledge_return_page = current_page
            self._knowledge_return_project_id = self._project_id
        if tree is None:
            from .knowledge_tree_view import KnowledgeTreeView
            from .visual_helpers import bump_explicit_font_sizes

            self._knowledge_tree_view = KnowledgeTreeView()
            self._knowledge_tree_view.back_to_main.connect(self._return_from_knowledge)
            self._knowledge_tree_view.concept_evidence_requested.connect(
                self._open_knowledge_concept_evidence
            )
            self._stack.addWidget(self._knowledge_tree_view)
            bump_explicit_font_sizes(self._knowledge_tree_view, 2)
        self._sync_knowledge_return_command()
        try:
            self._knowledge_tree_view.load_data(self)
        except Exception:
            logger.exception("知识树 load_data 失败")
        self._status_label.setText("概念账本已更新。选择一个概念查看项目证据和掌握状态。")
        self._show_page(self._knowledge_tree_view)
        # 等 stack 切换 + paint 一帧后再放动画, 避免初帧黑屏闪
        if theme.reduce_motion_enabled():
            self._play_current_knowledge_entrance()
        else:
            self._knowledge_entrance_timer.start()

    def _sync_knowledge_return_command(self) -> None:
        tree = getattr(self, "_knowledge_tree_view", None)
        if tree is None:
            return
        labels = {
            self._agent_page: "项目记忆",
            self._curriculum_view: "课程闯关",
            self._split_view: "代码证据",
        }
        if self._calendar_panel is not None:
            labels[self._calendar_panel] = "复盘轨迹"
        tree.set_return_destination(
            labels.get(self._knowledge_return_page, "课程闯关")
        )

    def _return_from_knowledge(self) -> None:
        source = self._knowledge_return_page
        same_project = self._knowledge_return_project_id == self._project_id
        valid_sources = {
            self._agent_page: ("项目记忆", "浏览位置"),
            self._curriculum_view: ("课程闯关", "学习位置"),
            self._split_view: ("代码证据", "复盘位置"),
        }
        if self._calendar_panel is not None:
            valid_sources[self._calendar_panel] = ("复盘轨迹", "浏览位置")
        if same_project and source in valid_sources:
            label, position = valid_sources[source]
            self._show_page(source)
            self._status_label.setText(
                f"已返回{label}，保留刚才的{position}。"
            )
            return
        self._knowledge_return_page = None
        self._knowledge_return_project_id = None
        if self._project_id is not None:
            self._curriculum_ctrl.show_curriculum()
            self._status_label.setText("项目已切换，已返回当前项目的课程闯关。")
        else:
            self._show_agent_view()

    def _open_knowledge_concept_evidence(self, row: object) -> None:
        """Return to the current project's exact evidence for a ledger concept."""
        if not isinstance(row, dict) or self._project_root is None:
            self._status_label.setText("概念证据暂时无法定位。请先选择一个项目概念。")
            return
        concept_name = str(row.get("concept_name") or "当前概念")
        evidence_row = self._resolve_knowledge_concept_evidence(row)
        file_value = str(evidence_row.get("file_path") or "").strip()
        if not file_value:
            self._status_label.setText(f"{concept_name} 暂无可定位的项目代码证据。")
            return
        evidence_path = Path(file_value)
        if not evidence_path.is_absolute():
            evidence_path = self._project_root / evidence_path
        if not is_safe_project_file(self._project_root, evidence_path):
            self._status_label.setText(f"{concept_name} 的原始代码文件已移动或删除。")
            return
        return_page = (
            self._knowledge_return_page
            if self._knowledge_return_project_id == self._project_id
            else None
        )
        nested_course_return = (
            return_page is self._split_view
            and self._repair_ribbon.has_course_return()
        )
        self._repair_ribbon.clear_course_return()
        self._code_evidence_return_page = None
        self._code_evidence_return_project_id = None
        self._show_split_view()
        self._toggle_evidence_tool("review")
        line = self._code_panel.open_file(
            evidence_path,
            line=evidence_row.get("line") or 1,
        )
        if line is None:
            self._status_label.setText(f"{concept_name} 的原始代码文件暂时无法读取。")
            return
        if nested_course_return:
            return_page = self._curriculum_view
        if return_page is self._curriculum_view:
            active_lesson_id = (
                self._current_lesson_id
                or getattr(self._curriculum_view, "_active_lesson_id", None)
            )
            active_spec = (
                next(
                    (
                        spec
                        for spec in getattr(self._curriculum, "skeleton", ())
                        if spec.id == active_lesson_id
                    ),
                    None,
                )
                if active_lesson_id
                else None
            )
            self._repair_ribbon.set_course_return(
                active_spec.title if active_spec is not None else "课程闯关",
                button_text=(
                    "返回当前关卡"
                    if active_spec is not None
                    else "返回课程闯关"
                ),
            )
            self._code_evidence_return_page = return_page
            self._code_evidence_return_project_id = self._project_id
        elif (
            return_page is self._agent_page
            or (
                self._calendar_panel is not None
                and return_page is self._calendar_panel
            )
        ):
            label = (
                "项目记忆"
                if return_page is self._agent_page
                else "复盘轨迹"
            )
            self._repair_ribbon.set_return_destination(
                label,
                button_text=f"返回{label}",
            )
            self._code_evidence_return_page = return_page
            self._code_evidence_return_project_id = self._project_id
        self._status_label.setText(
            f"已定位 {concept_name} · {evidence_path.name} 第 {line} 行"
        )

    def _return_from_code_evidence(self) -> None:
        source = self._code_evidence_return_page
        same_project = self._code_evidence_return_project_id == self._project_id
        self._code_evidence_return_page = None
        self._code_evidence_return_project_id = None
        if same_project and source is self._curriculum_view:
            self._curriculum_ctrl.return_to_active_lesson()
            return
        labels = {
            self._agent_page: ("项目记忆", "浏览位置"),
        }
        if self._calendar_panel is not None:
            labels[self._calendar_panel] = ("复盘轨迹", "浏览位置")
        if same_project and source in labels:
            label, position = labels[source]
            self._repair_ribbon.clear_course_return()
            self._show_page(source)
            self._status_label.setText(
                f"已返回{label}，保留刚才的{position}。"
            )
            return
        self._curriculum_ctrl.return_to_active_lesson()

    def _resolve_knowledge_concept_evidence(self, row: dict) -> dict:
        """Prefer an exact concept occurrence inside its course evidence files."""
        resolved = dict(row)
        if self._project_id is None:
            return resolved
        concept_name = str(row.get("concept_name") or "").strip()
        if not concept_name or not hasattr(self._db, "list_concept_evidence"):
            return resolved
        try:
            candidates = [
                dict(candidate)
                for candidate in self._db.list_concept_evidence(
                    self._project_id,
                    concept_name,
                )
                if str(candidate.get("file_path") or "").strip()
            ]
        except Exception:
            return resolved
        if not candidates:
            return resolved

        lesson_id = str(row.get("curriculum_lesson_id") or "").split("#", 1)[0]
        lesson = next(
            (
                spec
                for spec in getattr(self._curriculum, "skeleton", ())
                if str(getattr(spec, "id", "")) == lesson_id
            ),
            None,
        )
        preferred_files = [
            str(getattr(ref, "file", "") or "").strip()
            for ref in (getattr(lesson, "user_code_refs", None) or [])
            if str(getattr(ref, "file", "") or "").strip()
        ]

        def file_key(value: object) -> str:
            return str(value or "").strip().replace("\\", "/").removeprefix("./").casefold()

        by_file: dict[str, list[dict]] = {}
        for candidate in candidates:
            by_file.setdefault(file_key(candidate.get("file_path")), []).append(candidate)
        selected = next(
            (
                by_file[file_key(preferred_file)][0]
                for preferred_file in preferred_files
                if by_file.get(file_key(preferred_file))
            ),
            candidates[0],
        )
        resolved["file_path"] = selected.get("file_path")
        resolved["line"] = selected.get("line") or 1
        return resolved

    # ------------------ v0.2: 练习区落库 ------------------
    def _exercise_context_snapshot(self) -> tuple[str | None, int | None]:
        context = self._current_ctx
        if context is None:
            return None, None
        file_path = str(getattr(context, "file_rel", "") or "") or None
        line = int(getattr(context, "line", 0) or 0) or None
        return file_path, line

    def _on_freeform_exercise_started(self, _code: str) -> None:
        file_path, line = MainWindow._exercise_context_snapshot(self)
        self._freeform_exercise_owner = (
            self._project_epoch,
            self._project_id,
            self._current_session_id,
            file_path,
            line,
        )

    def _on_freeform_exercise_finished(
        self,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
    ) -> None:
        owner = self._freeform_exercise_owner
        self._freeform_exercise_owner = None
        if owner is None:
            logger.warning("忽略缺少项目所有权的自由练习结果")
            return
        project_epoch, project_id, session_id, file_path, line = owner
        if project_epoch != self._project_epoch or project_id != self._project_id:
            logger.info("丢弃已切换项目的自由练习结果")
            return
        self._persist_exercise_attempt(
            session_id,
            code,
            stdout,
            stderr,
            exit_code,
            elapsed_ms,
            project_id,
            file_path=file_path,
            line=line,
        )

    def _on_exercise_finished(
        self,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
        lesson_id: str | None = None,
        *,
        file_path: str | None | object = _EXERCISE_CONTEXT_UNSET,
        line: int | None | object = _EXERCISE_CONTEXT_UNSET,
    ) -> bool:
        return self._persist_exercise_attempt(
            self._current_session_id,
            code,
            stdout,
            stderr,
            exit_code,
            elapsed_ms,
            self._project_id,
            lesson_id,
            file_path=file_path,
            line=line,
        )

    def _persist_exercise_attempt(
        self,
        session_id: int | None,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
        project_id: int | None = None,
        lesson_id: str | None = None,
        *,
        file_path: str | None | object = _EXERCISE_CONTEXT_UNSET,
        line: int | None | object = _EXERCISE_CONTEXT_UNSET,
    ) -> bool:
        try:
            if project_id is None:
                project_id = self._project_id
            current_file_path, current_line = self._exercise_context_snapshot()
            if file_path is _EXERCISE_CONTEXT_UNSET:
                file_path = current_file_path
            if line is _EXERCISE_CONTEXT_UNSET:
                line = current_line
            if project_id is not None:
                session_id, _attempt_id = self._db.record_exercise_attempt(
                    session_id,
                    code,
                    stdout,
                    stderr,
                    exit_code,
                    elapsed_ms,
                    project_id=project_id,
                    lesson_id=lesson_id,
                    file_path=file_path,
                    line=line,
                )
            else:
                self._db.add_exercise_attempt(
                    session_id,
                    code,
                    stdout,
                    stderr,
                    exit_code,
                    elapsed_ms,
                    project_id,
                    lesson_id,
                )
            if session_id is not None and project_id == self._project_id:
                self._current_session_id = session_id
            return True
        except Exception:
            logger.exception("练习记录写库失败")
            return False

    # ------------------ v0.2: 日历复盘 ------------------
    def _open_calendar(self) -> None:
        if self._calendar_panel is None:
            self._calendar_panel = CalendarPanel()
            from .visual_helpers import bump_explicit_font_sizes
            bump_explicit_font_sizes(self._calendar_panel, 2)
            self._calendar_panel.day_clicked.connect(lambda d: self._show_day_summary(d, self))
            self._calendar_panel.start_replay_requested.connect(
                self._start_first_replay_from_calendar
            )
            self._stack.addWidget(self._calendar_panel)
        rows = self._db.list_active_days(self._project_id)
        concepts = self._db.list_concepts(self._project_id) if self._project_id is not None else []
        evidence_by_day = {
            str(row.get("d") or ""): self._db.get_replay_evidence_for_day(
                self._project_id, str(row.get("d") or ""), limit=80,
            )
            for row in rows
            if row.get("d")
        }
        project_name = self._project_root.name if self._project_root is not None else ""
        self._calendar_panel.set_activity(
            rows,
            concepts=concepts,
            evidence_by_day=evidence_by_day,
            project_name=project_name,
        )
        if rows:
            self._status_label.setText("复盘轨迹已更新。点一个日期查看当天总结。")
        else:
            self._status_label.setText(
                "还没有复盘轨迹。可以从这里开始第一次代码复盘。"
            )
        self._show_page(self._calendar_panel)

    def _start_first_replay_from_calendar(self) -> None:
        if self._project_id is None or self._project_root is None:
            self._show_agent_view()
            self._status_label.setText(
                "先在项目记忆中选择一个项目，再开始第一次代码复盘。"
            )
            return
        self._toggle_evidence_tool("review")
        self._show_split_view()
        self._status_label.setText(
            "已打开当前项目代码证据。选择一行，再点击右侧的复盘命令。"
        )

    def _show_day_summary(self, date_str: str, parent_dialog) -> None:
        dlg = DaySummaryDialog(date_str, parent_dialog)
        existing = self._db.get_daily_summary(self._project_id, date_str)
        msgs = self._db.get_replay_evidence_for_day(
            self._project_id,
            date_str,
            limit=80,
        )
        day_row = next(
            (
                row
                for row in self._db.list_active_days(
                    self._project_id,
                    since_date=date_str,
                )
                if str(row.get("d") or "") == date_str
            ),
            {},
        )
        sessions = int(day_row.get("sc") or 0)
        dlg.set_meta(sessions, len(msgs))

        if existing and existing.get("summary"):
            dlg.set_summary(existing["summary"])
            model_ready = has_model_credentials(self._cfg, self._router)
            dlg._regen.setEnabled(model_ready)
            if model_ready:
                dlg._regen.clicked.connect(
                    lambda: self._generate_summary_for(date_str, msgs, dlg)
                )
        else:
            if not msgs:
                dlg.set_empty()
                dlg._regen.setEnabled(False)
            else:
                model_ready = has_model_credentials(self._cfg, self._router)
                dlg.set_evidence_preview(msgs, can_generate=model_ready)
                if model_ready:
                    dlg._regen.clicked.connect(
                        lambda: self._generate_summary_for(
                            date_str,
                            msgs,
                            dlg,
                        )
                    )
                    self._generate_summary_for(date_str, msgs, dlg)
        dlg.exec()

    def _generate_summary_for(self, date_str: str, day_messages: list[dict], dlg) -> None:
        dlg.set_generating()
        project_id = self._project_id
        worker_key = (project_id, date_str)
        active_worker = self._daily_workers_by_key.get(worker_key)
        if worker_is_active(active_worker):
            self._attach_daily_dialog(active_worker, dlg)
            return
        if active_worker is not None:
            self._daily_workers_by_key.pop(worker_key, None)

        worker = DailySummaryWorker(self._router, date_str, day_messages)
        self._import_ctrl._stamp_project_worker(worker)
        worker.progress.connect(
            lambda event, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker, dlg.apply_generation_progress, event
            )
        )
        worker.finished_ok.connect(
            lambda summary, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker,
                self._on_daily_ok,
                project_id,
                date_str,
                summary,
                day_messages,
                dlg,
            )
        )
        worker.finished_err.connect(
            lambda error, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker, dlg.set_error, error
            )
        )
        self._daily_workers.add(worker)
        self._daily_workers_by_key[worker_key] = worker
        worker.finished.connect(
            lambda worker=worker, worker_key=worker_key: self._release_daily_worker(
                worker,
                worker_key,
            )
        )
        worker.start()
        self._last_daily_worker = worker

    def _attach_daily_dialog(self, worker, dlg) -> None:
        worker.progress.connect(
            lambda event, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker,
                dlg.apply_generation_progress,
                event,
            )
        )
        worker.finished_ok.connect(
            lambda summary, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker,
                dlg.set_summary,
                summary,
            )
        )
        worker.finished_err.connect(
            lambda error, worker=worker: self._import_ctrl._dispatch_project_worker(
                worker,
                dlg.set_error,
                error,
            )
        )

    def _release_daily_worker(
        self,
        worker,
        worker_key: tuple[int | None, str] | None = None,
    ) -> None:
        self._daily_workers.discard(worker)
        if (
            worker_key is not None
            and self._daily_workers_by_key.get(worker_key) is worker
        ):
            self._daily_workers_by_key.pop(worker_key, None)
        if self._last_daily_worker is worker:
            self._last_daily_worker = None

    def _on_daily_ok(
        self,
        project_id: int | None,
        date_str: str,
        summary: str,
        day_messages: list[dict],
        dlg,
    ) -> None:
        dlg.set_summary(summary)
        day_row = next(
            (
                row
                for row in self._db.list_active_days(
                    project_id,
                    since_date=date_str,
                )
                if str(row.get("d") or "") == date_str
            ),
            {},
        )
        sessions = int(day_row.get("sc") or 0)
        try:
            self._db.upsert_daily_summary(
                project_id, date_str, summary,
                sessions, len(day_messages),
                self._db.count_concepts_learned_on(project_id, date_str),
            )
        except Exception:
            logger.exception("写 daily_summary 失败")


def _word_match(needle: str, haystack: str) -> bool:
    """精准匹配 — 用 \\b 词边界, 避免 "for" 匹配 "before"、"class" 匹配 "classmethod".

    - 长度 < 3 的 token 跳过 (避免 "re"/"id"/"os" 这种短 import 名误命中)
    - 含空格 / 点的 token (如 "async def X" / "typing.X") 走 re.escape + \\b 边界
    - 普通标识符走 \\b{needle}\\b 标准词边界

    用 Python re 的 \\b 而不是手写 _is_word_char + 双向滑动, 代码更短更清晰.
    """
    if not needle:
        return False
    if len(needle) < 3 and " " not in needle and "." not in needle:
        return False
    # \b 在 Python 视字母 / 数字 / 下划线为 word char
    # 对于 "typing.X", re.escape 把 . 转义为 \\.; \b 在 X 后面仍按词边界判
    pattern = rf"\b{re.escape(needle)}\b"
    return re.search(pattern, haystack) is not None


def _mini_md_to_html(md: str) -> str:
    """极简 markdown → html：仅 **bold** + `code` + 列表 + 换行。"""
    out = md
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    lines = []
    for raw in out.split("\n"):
        s = raw.rstrip()
        if s.lstrip().startswith("- "):
            lines.append(f"• {s.lstrip()[2:]}")
        else:
            lines.append(s)
    return "<br/>".join(lines)
