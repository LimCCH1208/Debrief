"""Spatial repair context ribbon for the code review workbench."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPushButton

from . import theme
from .icon_loader import load_icon


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _shorten(value: str, limit: int) -> str:
    value = value.strip()
    if len(value) <= limit:
        return value
    keep = max(5, (limit - 1) // 2)
    return f"{value[:keep]}…{value[-keep:]}"


class RepairContextRibbon(QFrame):
    """A durable repair path for code evidence, replay cues, and practice."""

    return_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_path: Path | None = None
        self._concept_count = 0
        self._file_rel = ""
        self._line = 0
        self._line_text = ""
        self._debt_summary = ""
        self._status = "项目记忆待接入"
        self._return_button = QPushButton("返回当前关卡", self)
        self._return_button.setIcon(load_icon("arrow-left", 16, theme.FG))
        self._return_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._return_button.setAccessibleName("返回当前课程关卡")
        self._return_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background: {theme.BG_PANEL}; "
            f"border: none; border-left: 1px solid {theme.BORDER}; "
            "padding: 0 12px; font-size: 12px; font-weight: 650; }"
            f"QPushButton:hover {{ color: {theme.ACCENT}; background: {theme.BG_SURFACE}; }}"
        )
        self._return_button.clicked.connect(self.return_requested.emit)
        self._return_button.hide()
        self.setFixedHeight(46)
        self.setAccessibleName("代码复盘上下文源线")
        self.setToolTip("项目记忆、代码证据、复盘线索和练习固化的当前复盘路线")
        self.setStyleSheet("background: transparent;")
        self._update_accessibility()

    def sizeHint(self) -> QSize:
        return QSize(1180, 46)

    def set_project(self, path: Path | str | None, concept_count: int = 0) -> None:
        self.clear_course_return()
        self._project_path = Path(path) if path else None
        self._concept_count = max(0, int(concept_count or 0))
        if self._project_path:
            self._status = f"{self._concept_count} 个概念已接入复盘路线"
            self.show()
        else:
            self._status = "项目记忆待接入"
            self.hide()
        self._update_accessibility()
        self.update()

    def set_course_return(
        self,
        lesson_title: str,
        *,
        button_text: str = "返回当前关卡",
    ) -> None:
        self.set_return_destination(
            lesson_title,
            button_text=button_text,
            destination_kind="课程关卡",
        )

    def set_return_destination(
        self,
        destination: str,
        *,
        button_text: str,
        destination_kind: str = "页面",
    ) -> None:
        title = (destination or "上一页").strip()
        label = (button_text or "返回当前关卡").strip()
        kind = (destination_kind or "页面").strip()
        self._return_button.setText(label)
        self._return_button.setAccessibleName(label)
        self._return_button.setToolTip(f"返回{kind}：{title}")
        self._return_button.setAccessibleDescription(f"返回{kind}：{title}")
        self._return_button.show()
        self._return_button.raise_()
        self.update()

    def clear_course_return(self) -> None:
        self._return_button.hide()
        self._return_button.setToolTip("")
        self._return_button.setAccessibleDescription("")
        self.update()

    def has_course_return(self) -> bool:
        return not self._return_button.isHidden()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        width = min(178, max(148, self.width() // 7))
        self._return_button.setGeometry(self.width() - width - 18, 6, width, 34)

    def set_code_context(self, file_rel: str, line: int, line_text: str) -> None:
        self._file_rel = file_rel or ""
        self._line = max(0, int(line or 0))
        self._line_text = (line_text or "").strip()
        self._update_accessibility()
        self.update()

    def set_debt_status(self, text: str) -> None:
        self._status = text.strip() or self._status
        self._update_accessibility()
        self.update()

    def set_debt_summary(self, summary: str) -> None:
        self._debt_summary = summary.strip()
        first = self._debt_summary.splitlines()[0] if self._debt_summary else ""
        first = first.replace("**", "").replace("*", "").replace("`", "")
        self._status = first or self._status
        self.setToolTip(self._debt_summary or self.toolTip())
        self._update_accessibility()
        self.update()

    def uses_source_ports(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_replay_cue_route_copy(self) -> bool:
        return False

    def _update_accessibility(self) -> None:
        project = self._project_path.name if self._project_path else "项目记忆待接入"
        code = self._code_label()
        self.setAccessibleDescription(f"{project} · {code} · {self._status}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.BG))
        rect = QRectF(self.rect()).adjusted(18.0, 0.0, -18.0, -1.0)

        edge = QLinearGradient(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.18, QColor(255, 255, 255, 20))
        edge.setColorAt(0.82, _alpha(theme.DEBT_PRIMARY, 18))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(edge), 0.6))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))

        project = self._project_path.name if self._project_path else "项目记忆待接入"
        context = self._code_label() if self._file_rel else self._status
        title_font = QFont(theme.FONT_UI)
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left(), 0, min(280.0, rect.width() * 0.34), 45),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(project, 30),
        )

        context_right = rect.right() - (190 if self._return_button.isVisible() else 0)
        context_font = QFont(theme.FONT_UI)
        context_font.setPointSize(9)
        painter.setFont(context_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + min(300.0, rect.width() * 0.36), 0,
                   max(80.0, context_right - rect.left() - min(300.0, rect.width() * 0.36)), 45),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            _shorten(context, 58),
        )
        painter.end()

    def _code_label(self) -> str:
        if not self._file_rel:
            return "代码证据待绑定"
        return f"{_shorten(self._file_rel, 13)}:{self._line or 1}"
