"""Top app-shell command rail for global Debrief actions."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton

from . import theme
from .icon_loader import load_pixmap


class _ShellCommandButton(QToolButton):
    """Static icon-and-label command for global shell actions."""

    def __init__(self, text: str, command_key: str, *, accessible_name: str, parent=None):
        super().__init__(parent)
        self._command_key = command_key
        self._phase = 0.0
        self.setObjectName("ShellCommandButton")
        self.setText(text)
        self.setAccessibleName(accessible_name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.setAutoRaise(True)
        self.setMinimumHeight(40)
        self.setMaximumHeight(44)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QToolButton#ShellCommandButton { background: transparent; border: none; "
            f"color: {theme.FG_DIM}; padding: 0 12px; font-size: 15px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; }}"
            f"QToolButton#ShellCommandButton:hover {{ color: {theme.FG}; }}"
            f"QToolButton#ShellCommandButton:pressed {{ color: {theme.FG_FAINT}; }}"
        )

    def uses_source_port(self) -> bool:
        return False

    def uses_source_glyph(self) -> bool:
        return False

    def uses_source_command_cell(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_lucide_glyph(self) -> bool:
        return True

    def uses_spacious_command_node(self) -> bool:
        return True

    def uses_command_focus_plane(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_micro_geometry(self) -> bool:
        return False

    def uses_quiet_top_command_line(self) -> bool:
        return True

    def uses_quiet_system_chrome(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def sizeHint(self) -> QSize:
        font = self.font()
        font.setFamily(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(15)
        font.setBold(True)
        text_width = QFontMetrics(font).horizontalAdvance(self.text())
        return QSize(max(112, min(260, text_width + 60)), 42)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())

        glyph_name = {
            "settings": "settings",
            "model": "cpu",
            "refresh": "refresh-cw",
        }.get(self._command_key, "circle")
        glyph_rect = QRectF(rect.left() + 8, rect.center().y() - 9, 18, 18)
        glyph = load_pixmap(glyph_name, 19, theme.FG if engaged else theme.FG_DIM)
        painter.save()
        painter.setOpacity(0.18 if not enabled else 0.94 if engaged else 0.62)
        painter.drawPixmap(glyph_rect.toRect(), glyph)
        painter.restore()

        font = painter.font()
        font.setFamily(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(15)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(110, 116, 124, 58) if not enabled else QColor(theme.FG if engaged else theme.FG_DIM))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top(),
            rect.width() - 43,
            rect.height(),
        )
        display_text = QFontMetrics(font).elidedText(
            self.text(),
            Qt.TextElideMode.ElideRight,
            max(0, int(text_rect.width())),
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            display_text,
        )

        if engaged:
            underline = QLinearGradient(
                QPointF(rect.left() + 8, rect.bottom()),
                QPointF(rect.right() - 8, rect.bottom()),
            )
            underline.setColorAt(0.0, QColor(174, 231, 255, 0))
            underline.setColorAt(0.5, QColor(174, 231, 255, 42))
            underline.setColorAt(1.0, QColor(174, 231, 255, 0))
            painter.setPen(QPen(QBrush(underline), 0.5))
            painter.drawLine(QPointF(rect.left() + 8, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))
        painter.end()


class _ShellCommandMark(QFrame):
    """Unframed pixel mark for the top shell."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(16, 16)
        self.setAccessibleName("debrief 顶部点阵标识")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_unframed_pixel_mark(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_dynamic_command_mark(self) -> bool:
        return False

    def uses_quiet_top_command_line(self) -> bool:
        return True

    def uses_quiet_system_chrome(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(245, 248, 250, 92))
        grid = ("110", "101", "101", "110")
        dot = 1.6
        gap = 3.5
        start = QPointF(3.0, 2.7)
        for y, row in enumerate(grid):
            for x, value in enumerate(row):
                if value == "1":
                    painter.drawRect(QRectF(start.x() + x * gap, start.y() + y * gap, dot, dot))
        painter.end()


class ShellCommandRail(QFrame):
    """Custom top rail replacing native menu chrome."""

    settings_requested = Signal()
    model_requested = Signal()
    reimport_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("ShellCommandRail")
        self.setAccessibleName("debrief 顶部命令源线")
        self.setMinimumHeight(48)
        self.setMaximumHeight(52)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#ShellCommandRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        root = QHBoxLayout(self)
        root.setContentsMargins(30, 4, 30, 4)
        root.setSpacing(12)

        self._mark = _ShellCommandMark()
        root.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QHBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(7)
        self._title = QLabel("DEBRIEF")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 10px; font-weight: 700; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._title, 0, Qt.AlignmentFlag.AlignVCenter)
        self._route = QLabel("PROJECT MEMORY / AI TRACE / REVIEW ROUTE")
        self._route.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 8px; font-weight: 600; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._route, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(copy, 0)
        root.addStretch(1)

        self._settings_btn = _ShellCommandButton(
            "设置",
            "settings",
            accessible_name="打开模型链路设置",
        )
        self._settings_btn.clicked.connect(self.settings_requested.emit)
        root.addWidget(self._settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._model_btn = _ShellCommandButton(
            "选择模型",
            "model",
            accessible_name="打开选择复盘大模型页面",
        )
        self._model_btn.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )
        self._model_btn.setMinimumWidth(132)
        self._model_btn.setMaximumWidth(260)
        self._model_btn.clicked.connect(self.model_requested.emit)
        root.addWidget(self._model_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._reimport_btn = _ShellCommandButton(
            "重新扫描",
            "refresh",
            accessible_name="重新扫描当前项目",
        )
        self._reimport_btn.clicked.connect(self.reimport_requested.emit)
        root.addWidget(self._reimport_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self.set_model_state()
        self.set_project_available(False)
        self._sync_layout_density()
        self._sync_accessibility()

    def uses_source_ports(self) -> bool:
        return False

    def uses_source_command_runway(self) -> bool:
        return False

    def uses_spacious_command_nodes(self) -> bool:
        return True

    def uses_command_dock_light_path(self) -> bool:
        return False

    def uses_micro_scene_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_top_command_line(self) -> bool:
        return True

    def uses_quiet_system_chrome(self) -> bool:
        return True

    def _advance(self) -> None:
        return

    def _sync_motion(self) -> None:
        return

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self._mark.set_animation_phase(self._phase)
        for button in (self._settings_btn, self._model_btn, self._reimport_btn):
            button.set_animation_phase(self._phase)
        self.update()

    def set_project_available(self, available: bool) -> None:
        self._reimport_btn.setEnabled(bool(available))
        self._reimport_btn.setCursor(
            Qt.CursorShape.PointingHandCursor
            if available
            else Qt.CursorShape.ArrowCursor
        )
        self._reimport_btn.setAccessibleDescription(
            "重新扫描当前项目"
            if available
            else "暂不可用；先在项目记忆中选择 Agent 项目"
        )
        self._sync_accessibility()

    def set_model_state(
        self,
        *,
        model_name: str = "",
        configured: bool = False,
        ready: bool = False,
        credential_ready: bool = False,
        consent_ready: bool = False,
        credential_recovery: bool = False,
    ) -> None:
        display_name = str(model_name or "").strip()
        if ready and display_name:
            label = display_name
            accessible_name = f"当前复盘模型 {display_name}，点击更换"
            description = (
                f"{display_name} 已配置；发起复盘时验证连接，点击可更换模型"
            )
        elif configured:
            subject = f"{display_name}：" if display_name else ""
            if credential_recovery:
                label = "验证 API Key"
                accessible_name = "重新验证复盘大模型 API Key"
                description = (
                    f"{subject}API Key 需要重新验证；"
                    "模型路线、数据授权和课程进度均已保留"
                )
            elif not credential_ready and consent_ready:
                label = "输入 API Key"
                accessible_name = "输入复盘大模型 API Key"
                description = (
                    f"{subject}API Key 尚未填写；模型路线和数据授权已保留"
                )
            elif credential_ready and not consent_ready:
                label = "确认数据授权"
                accessible_name = "确认复盘大模型数据发送范围"
                description = (
                    f"{subject}API Key 已保留；请确认项目数据发送范围"
                )
            else:
                label = "重新连接模型"
                accessible_name = "重新连接复盘大模型"
                description = (
                    f"{display_name} 的配置已保留，但 API Key 和数据授权需要恢复"
                    if display_name
                    else "模型配置已保留，但 API Key 和数据授权需要恢复"
                )
        else:
            label = "选择模型"
            accessible_name = "打开选择复盘大模型页面"
            description = "尚未选择复盘大模型"
        self._model_btn.setText(label)
        self._model_btn.setAccessibleName(accessible_name)
        self._model_btn.setAccessibleDescription(description)
        self._model_btn.setToolTip(description)
        self._model_btn.updateGeometry()
        self._sync_accessibility()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._sync_layout_density()

    def _sync_layout_density(self) -> None:
        compact = self.width() < 980
        margin = 16 if compact else 30
        spacing = 6 if compact else 12
        layout = self.layout()
        layout.setContentsMargins(margin, 4, margin, 4)
        layout.setSpacing(spacing)
        self._route.setVisible(not compact)
        self._model_btn.setMaximumWidth(208 if compact else 260)
        self._model_btn.updateGeometry()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(theme.BG))
        bottom = QLinearGradient(
            QPointF(rect.left() + 24, rect.bottom() - 0.8),
            QPointF(rect.right() - 24, rect.bottom() - 0.8),
        )
        bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom.setColorAt(0.24, QColor(255, 255, 255, 5))
        bottom.setColorAt(0.74, QColor(174, 231, 255, 4))
        bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom), 0.34))
        painter.drawLine(
            QPointF(rect.left() + 24, rect.bottom() - 0.8),
            QPointF(rect.right() - 24, rect.bottom() - 0.8),
        )
        painter.end()

    def _sync_accessibility(self) -> None:
        refresh_state = (
            "重新扫描当前项目"
            if self._reimport_btn.isEnabled()
            else "选择项目后可重新扫描"
        )
        self.setAccessibleDescription(
            f"全局命令: 打开设置, {self._model_btn.accessibleName()}, {refresh_state}; "
            "视图切换使用底部 debrief 导航"
        )
