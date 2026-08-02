"""Step 2f: 单个 lesson 的展示页 — 解释 + 用户代码引用 + predict output 例题."""
from __future__ import annotations

import html
import math
import re
import time
from threading import Event
from uuid import uuid4

from PySide6.QtCore import (
    Property, QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, QRectF, QSize,
    Qt, QThread, QTimer, QVariantAnimation, Signal,
)


def _qpoint(dx: int, dy: int) -> QPoint:
    return QPoint(dx, dy)
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPalette,
    QPen, QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QTextBrowser, QVBoxLayout,
    QWidget,
)
from loguru import logger
from shiboken6 import isValid

from ..engine.curriculum_planner import LessonDetail, LessonSpec
from ..engine.exercise_sandbox import (
    exercise_runtime_support,
    run_exercise_code,
    validate_exercise_code,
)
from ..engine.gameful_learning import (
    CourseQuestBrief,
    ExecutionTrace,
    RuntimeReceipt,
    build_execution_trace,
    build_runtime_receipt,
    checkpoint_runtime_required,
)
from ..engine.project_language import profile_for_language
from . import theme
from .qt_lifecycle import schedule_owned_callback
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .code_panel import CodeView
from .debt_map import score_from_lesson
from .inline_review_widget import InlineReviewWidget, _mini_md_to_html
from .pixel_title import apply_pixel_title
from .thinking_indicator import ThinkingIndicator
from .visual_helpers import (
    paint_black_field_lumen,
    paint_code_depth_field,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
    section_title_qss,
)


_ACTIVATION_KEYS = {
    Qt.Key.Key_Return,
    Qt.Key.Key_Enter,
    Qt.Key.Key_Space,
}

_LESSON_AMBIENT_INTERVAL_MS = 800


def _checkpoint_role(exercise, position: int, total: int) -> str:
    role = str(getattr(exercise, "checkpoint_role", "") or "").strip().lower()
    if role in {"understanding", "practice", "transfer", "repair", "review"}:
        return role
    if getattr(exercise, "review", False):
        return "review"
    if getattr(exercise, "repair_for", None) is not None:
        return "repair"
    if position <= 0:
        return "understanding"
    if position >= max(1, total - 1):
        return "transfer"
    return "practice"


def _exercise_action_label(exercise, spec: LessonSpec) -> str:
    exercise_type = str(getattr(exercise, "type", "") or "")
    if exercise_type != "describe_state":
        if (
            exercise_type == "predict_output"
            and str(getattr(exercise, "language", "") or "").casefold() == "toml"
        ):
            return "解释配置指向"
        return {
            "predict_output": "预测运行结果",
            "cloze": "补全缺失代码",
            "mcq": "选择正确判断",
        }.get(exercise_type, "完成当前验证")

    signal = " ".join([
        str(spec.title or ""),
        *[str(item or "") for item in (spec.concept_refs or [])],
        str(getattr(exercise, "intro", "") or ""),
    ]).casefold()
    if any(marker in signal for marker in (
        "入口", "从哪里开始", "执行顺序", "entry point", "entry_point",
    )):
        return "说明入口与执行顺序"
    if any(marker in signal for marker in (
        "变量", "赋值", "状态变化", "variable", "assignment",
    )):
        return "描述变量变化"
    return "说明判断依据"


def _restored_runtime_receipt(exercise) -> RuntimeReceipt | None:
    if not checkpoint_runtime_required(exercise):
        return None
    status = str(getattr(exercise, "runtime_status", "") or "").strip().lower()
    if status not in {"passed", "failed", "timeout", "blocked", "cancelled"}:
        return None
    elapsed = max(0, int(getattr(exercise, "runtime_elapsed_ms", 0) or 0))
    output = (
        str(getattr(exercise, "runtime_stdout", "") or "").strip()
        if status == "passed"
        else str(getattr(exercise, "runtime_error", "") or "").strip()
    )
    if not output:
        output = "（没有标准输出）" if status == "passed" else "运行没有返回错误说明"
    detail = {
        "passed": f"安全沙箱通过 · {elapsed}ms",
        "timeout": f"安全沙箱超时 · {elapsed}ms",
        "blocked": "安全沙箱未执行",
        "cancelled": "安全运行已取消",
        "failed": f"安全沙箱运行失败 · {elapsed}ms",
    }[status]
    return RuntimeReceipt(status, output, detail, elapsed)


def _split_md_into_paragraphs(md: str) -> list[str]:
    """按二、三级 markdown 标题拆段，避免长示例挤进同一个标签。

    每段返回原始 markdown 字符串, 用于 _ParagraphWidget 渲染 + inline review prompt.
    """
    if not md:
        return []
    parts: list[str] = []
    current: list[str] = []
    for line in md.split("\n"):
        if line.startswith(("## ", "### ")) and current:
            parts.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        parts.append("\n".join(current))
    return [p for p in parts if p.strip()]


def _split_lesson_body_segments(md: str) -> list[tuple[str, str, str]]:
    """Split lesson prose from fenced code without flattening code into body text."""
    if not md:
        return []
    segments: list[tuple[str, str, str]] = []
    prose: list[str] = []
    code: list[str] = []
    language = ""
    in_code = False

    def flush_prose() -> None:
        text = "\n".join(prose).strip()
        if text:
            segments.append(("prose", text, ""))
        prose.clear()

    for line in md.splitlines():
        fence = re.match(r"^\s*```([^`]*)$", line)
        if not in_code and fence:
            flush_prose()
            language = fence.group(1).strip()
            in_code = True
            continue
        if in_code and re.match(r"^\s*```\s*$", line):
            segments.append(("code", "\n".join(code).rstrip(), language))
            code.clear()
            language = ""
            in_code = False
            continue
        (code if in_code else prose).append(line)

    if in_code:
        prose.extend([f"```{language}", *code])
    flush_prose()
    return segments


_LESSON_CODE_FILENAMES = {
    "bash": "example.sh",
    "c": "example.c",
    "cpp": "example.cpp",
    "csharp": "Example.cs",
    "css": "example.css",
    "go": "example.go",
    "html": "example.html",
    "java": "Example.java",
    "javascript": "example.js",
    "js": "example.js",
    "json": "example.json",
    "kotlin": "example.kt",
    "php": "example.php",
    "python": "example.py",
    "py": "example.py",
    "ruby": "example.rb",
    "rust": "example.rs",
    "shell": "example.sh",
    "sql": "example.sql",
    "swift": "example.swift",
    "toml": "example.toml",
    "typescript": "example.ts",
    "ts": "example.ts",
}


class _LessonCodeBlock(QFrame):
    """Compact Cursor/Codex-style source viewport for lesson examples."""

    def __init__(self, source: str, language: str = "", parent=None):
        super().__init__(parent)
        self._source = source or ""
        self._language = (language or "text").strip().casefold()
        self._filename = _LESSON_CODE_FILENAMES.get(
            self._language,
            f"example.{self._language}" if self._language != "text" else "example.txt",
        )
        self._line_count = max(1, len(self._source.splitlines()))
        self.setObjectName("LessonCodeBlock")
        self.setAccessibleName(f"课程示例代码: {self._filename}")
        self.setAccessibleDescription(f"只读代码视图，共 {self._line_count} 行")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        height = min(330, max(126, 66 + self._line_count * 24))
        self.setMinimumHeight(height)
        self.setMaximumHeight(height)
        self.setStyleSheet(
            "QFrame#LessonCodeBlock { background: #111416; "
            "border: 1px solid rgba(255,255,255,13); }"
            "QFrame#LessonCodeHeader { background: #15181B; "
            "border: none; border-bottom: 1px solid rgba(255,255,255,10); }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("LessonCodeHeader")
        header.setFixedHeight(34)
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(12, 0, 12, 0)
        header_row.setSpacing(10)

        filename_label = QLabel(self._filename)
        filename_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none; "
            f"font-family: {theme.FONT_MONO}; font-size: 11px; font-weight: 620;"
        )
        header_row.addWidget(filename_label)
        header_row.addStretch(1)

        language_label = QLabel(f"{self._language.upper()}  {self._line_count} LINES")
        language_label.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; border: none; "
            f"font-family: {theme.FONT_MONO}; font-size: 9px;"
        )
        header_row.addWidget(language_label)
        layout.addWidget(header)

        self._code_view = CodeView()
        self._code_view.setAccessibleName(f"课程示例代码内容: {self._filename}")
        self._code_view.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._code_view.set_source(self._source, self._filename)
        layout.addWidget(self._code_view, 1)

    def uses_cursor_codex_lesson_viewport(self) -> bool:
        return self._code_view.uses_cursor_codex_viewport()


def _tone(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _lesson_scroll_area_qss() -> str:
    return (
        "QScrollArea { border: none; background: transparent; }"
        "QScrollArea > QWidget > QWidget { background: transparent; }"
        "QScrollArea QWidget { background: transparent; }"
        "QScrollArea QScrollBar:vertical { background: rgba(255,255,255,3); width: 5px; margin: 16px 2px 16px 1px; }"
        "QScrollArea QScrollBar::handle:vertical { background: rgba(214,232,238,14); min-height: 42px; border: none; }"
        "QScrollArea QScrollBar::handle:vertical:hover { background: rgba(214,232,238,34); border: none; }"
        "QScrollArea QScrollBar::handle:vertical:pressed { background: rgba(245,248,250,48); border: none; }"
        "QScrollArea QScrollBar::add-line:vertical, QScrollArea QScrollBar::sub-line:vertical { height: 0px; }"
        "QScrollArea QScrollBar::add-page:vertical, QScrollArea QScrollBar::sub-page:vertical { background: transparent; }"
        "QScrollArea QScrollBar:horizontal { background: transparent; height: 0px; margin: 0; }"
        "QScrollArea QScrollBar::add-page:horizontal, QScrollArea QScrollBar::sub-page:horizontal { background: transparent; }"
    )


def _lesson_source_scrollbar_qss() -> str:
    return (
        "QScrollBar:vertical { background: rgba(255,255,255,3); width: 5px; margin: 16px 2px 16px 1px; }"
        "QScrollBar::handle:vertical { background: rgba(214,232,238,14); min-height: 42px; border: none; }"
        "QScrollBar::handle:vertical:hover { background: rgba(214,232,238,34); border: none; }"
        "QScrollBar::handle:vertical:pressed { background: rgba(245,248,250,48); border: none; }"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        "QScrollBar:horizontal { background: transparent; height: 0px; margin: 0; }"
        "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }"
    )


def _exercise_feedback_scrollbar_qss() -> str:
    return (
        "QScrollBar:vertical { background: transparent; width: 5px; margin: 8px 1px 8px 1px; }"
        "QScrollBar::handle:vertical { background: rgba(255,255,255,18); min-height: 30px; border: none; }"
        "QScrollBar::handle:vertical:hover { background: rgba(214,232,238,36); border: none; }"
        "QScrollBar::handle:vertical:pressed { background: rgba(245,248,250,54); border: none; }"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    )


def _exercise_feedback_source_html(
    *,
    label: str,
    color: str,
    feedback: str,
    expected: str,
    explanation: str,
) -> str:
    safe_feedback = html.escape(feedback or "")
    safe_expected = (
        html.escape(expected or "(无输出)")
        .replace("\t", "&nbsp;" * 4)
        .replace(" ", "&nbsp;")
        .replace("\n", "<br>")
    )
    safe_explanation = html.escape(explanation or "")
    return (
        f"<font color='{color}'><b>RESULT TRACE / {html.escape(label)}</b></font>"
        "<br><br>"
        f"<font color='{theme.FG}'>{safe_feedback}</font>"
        "<br><br>"
        f"<font color='{theme.FG_DIM}'>EXPECTED OUTPUT SOURCE</font>"
        f"<table width='100%' bgcolor='{theme.BG_EDITOR}' cellspacing='0' cellpadding='8'>"
        "<tr><td>"
        f"<font face='Menlo' color='{theme.FG}'>{safe_expected}</font>"
        "</td></tr>"
        "</table>"
        "<br>"
        f"<font color='{theme.FG_DIM}'>{safe_explanation}</font>"
    )


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 20,
    corner: float = 14.0,
) -> None:
    alpha = max(1, int(alpha * 0.68))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.56))
    painter.drawLine(QPointF(rect.left(), rect.top() + corner), QPointF(rect.left(), rect.top()))
    painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), QPointF(rect.right(), rect.top()))
    painter.drawLine(QPointF(rect.right(), rect.top()), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), QPointF(rect.left(), rect.bottom()))
    painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), QPointF(rect.right(), rect.bottom()))
    painter.drawLine(QPointF(rect.right(), rect.bottom() - corner), QPointF(rect.right(), rect.bottom()))


def _paint_source_field_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 7,
    edge_alpha: int = 15,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(198 if active else 156)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    sheen = QLinearGradient(rect.topLeft(), rect.bottomRight())
    sheen.setColorAt(0.0, QColor(255, 255, 255, min(10, fill_alpha + (3 if active else 1))))
    sheen.setColorAt(0.46, QColor(255, 255, 255, max(1, fill_alpha // 5)))
    sheen.setColorAt(1.0, QColor(0, 0, 0, 24 if active else 18))
    painter.setBrush(QBrush(sheen))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, max(1, edge_alpha // 3) + (3 if active else 0)), 0.42))
    painter.drawRect(rect)


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 54))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_tone(theme.FG, min(92, color.alpha() + 12)), 0.38))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_source_port(
    painter: QPainter,
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 12 if active else 5))
    body.setColorAt(0.48, _tone(qtone, 28 if active else 12))
    body.setColorAt(1.0, QColor(0, 0, 0, 124))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 52))
    painter.drawRect(rect.translated(1.0, 1.5).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_tone(qtone, 104 if active else 44), 0.62))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.8)
    painter.setPen(QPen(_tone(theme.FG if active else qtone, 124 if active else 48), 0.54))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.18), _tone(theme.FG, 120))


def _paint_panel_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 8,
    frame_alpha: int = 18,
    signal_alpha: int = 22,
    corner: float = 14.0,
) -> None:
    _paint_source_field_surface(
        painter,
        rect,
        fill_alpha=fill_alpha,
        edge_alpha=max(4, int(frame_alpha * 0.42)),
    )
    paint_black_field_lumen(
        painter,
        rect.adjusted(1.5, 1.5, -1.5, -1.5),
        0.18 + min(0.42, signal_alpha / 100.0),
        tone="#D6E8EE",
        intensity=min(0.16, max(0.05, signal_alpha / 170.0)),
        upper_bias=0.29,
    )
    _paint_corner_frame(
        painter,
        rect.adjusted(1.0, 1.0, -1.0, -1.0),
        alpha=max(5, min(34, int(frame_alpha * 0.74) + signal_alpha // 5)),
        corner=corner,
    )

    scan = QLinearGradient(QPointF(rect.left() + 14, rect.top() + 1.0), QPointF(rect.right() - 14, rect.top() + 1.0))
    scan.setColorAt(0.0, QColor(255, 255, 255, 0))
    scan.setColorAt(0.42, QColor(255, 255, 255, max(1, signal_alpha // 5)))
    scan.setColorAt(0.74, QColor(174, 231, 255, max(1, signal_alpha // 8)))
    scan.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(scan), 0.24))
    painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.0), QPointF(rect.right() - 14, rect.top() + 1.0))
    _paint_source_scan_spine(painter, rect, signal_alpha=signal_alpha)


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 14,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 14.0, rect.bottom() - 1.0),
        QPointF(rect.right() - 14.0, rect.bottom() - 1.0),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.32, QColor(255, 255, 255, max(1, signal_alpha // 6)))
    bottom.setColorAt(0.74, QColor(174, 231, 255, max(1, signal_alpha // 9)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.38))
    painter.drawLine(
        QPointF(rect.left() + 14.0, rect.bottom() - 1.0),
        QPointF(rect.right() - 14.0, rect.bottom() - 1.0),
    )

    if rect.height() <= 38 or signal_alpha <= 0:
        return
    spine_x = rect.left() + 2.0
    segment_h = min(22.0, max(8.0, rect.height() * 0.18))
    spine = QLinearGradient(
        QPointF(spine_x, rect.top() + 14.0),
        QPointF(spine_x, rect.top() + 14.0 + segment_h),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.44, QColor(255, 255, 255, max(2, signal_alpha // 4)))
    spine.setColorAt(0.78, QColor(174, 231, 255, max(1, signal_alpha // 12)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(QRectF(spine_x, rect.top() + 14.0, 0.55, segment_h))
    painter.drawRect(QRectF(spine_x, rect.bottom() - 14.0 - segment_h, 0.55, segment_h))
    painter.setBrush(QColor(255, 255, 255, max(1, signal_alpha // 9)))
    painter.drawRect(QRectF(spine_x, rect.center().y() - 0.5, 0.55, 1.0))


def _paint_signal_specks(
    painter: QPainter,
    rect: QRectF,
    *,
    phase: float,
    alpha: int = 12,
    density: int = 10,
) -> None:
    if rect.width() <= 8 or rect.height() <= 8 or alpha <= 0 or density <= 0:
        return
    painter.setPen(Qt.PenStyle.NoPen)
    phase = phase % 1.0
    for index in range(density):
        x_ratio = ((index * 37 + 11) % 100) / 100
        y_ratio = ((index * 53 + 19) % 100) / 100
        wave = 0.42 + 0.58 * (0.5 + 0.5 * math.sin(math.tau * phase + index * 1.73))
        size = 0.9 + (index % 3) * 0.28
        x = rect.left() + rect.width() * x_ratio
        y = rect.top() + rect.height() * y_ratio
        painter.setBrush(QColor(255, 255, 255, max(1, int(alpha * wave))))
        painter.drawRect(QRectF(x, y, size, size))
        if index % 5 == 0:
            painter.setBrush(QColor(174, 231, 255, max(1, int(alpha * wave * 0.36))))
            painter.drawRect(QRectF(x + 2.0, y - 1.0, 0.9, 0.9))


def _mono_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(list(theme.FONT_MONO_FAMILIES))
    font.setPointSize(point_size)
    font.setWeight(weight)
    return font


def _ui_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    families = [name.strip().strip('"') for name in theme.FONT_UI.split(",")]
    if families and families[0]:
        font.setFamily(families[0])
    font.setPointSize(point_size)
    font.setWeight(weight)
    return font


class _SourceFieldFrame(QFrame):
    """Transparent black-field panel with quiet source-line feedback."""

    def __init__(
        self,
        parent=None,
        *,
        fill_alpha: int = 7,
        frame_alpha: int = 17,
        signal_alpha: int = 22,
        corner: float = 14.0,
    ):
        super().__init__(parent)
        self._fill_alpha = fill_alpha
        self._frame_alpha = frame_alpha
        self._signal_alpha = signal_alpha
        self._corner = corner
        self._hovered = False
        self.setMouseTracking(True)

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_panel_field(
            painter,
            rect,
            fill_alpha=self._fill_alpha + (1 if self._hovered else 0),
            frame_alpha=self._frame_alpha + (5 if self._hovered else 0),
            signal_alpha=self._signal_alpha + (3 if self._hovered else 0),
            corner=self._corner,
        )
        painter.end()


class _LessonCommandButton(QPushButton):
    """Cold black source-port command for lesson actions."""

    _MIN_WIDTH = {
        "validate": 128,
        "ask": 118,
        "archive": 154,
        "assist": 152,
        "start": 166,
    }

    def __init__(self, text: str, *, mode: str = "validate", parent=None):
        super().__init__(text, parent)
        self._mode = mode if mode in self._MIN_WIDTH else "validate"
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(self._MIN_WIDTH[self._mode], 44)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        if self._mode == "start":
            painter.setPen(QPen(QColor(214, 232, 238, 38 if engaged else 22), 0.72))
            painter.setBrush(QColor(214, 232, 238, 15 if engaged else 8))
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

        if engaged:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 92))
            painter.drawRect(rect.adjusted(0.0, 1.0, -0.0, -1.0))

        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 9))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        painter.setPen(QPen(QColor(255, 255, 255, 8 if engaged else 2 if enabled else 1), 0.32))
        painter.drawLine(
            QPointF(rect.left() + 8, rect.top() + 0.5),
            QPointF(min(rect.left() + 100, rect.right() - 44), rect.top() + 0.5),
        )
        painter.setPen(QPen(QColor(174, 231, 255, 5 if engaged else 1 if enabled else 1), 0.30))
        painter.drawLine(
            QPointF(max(rect.right() - 54, rect.left() + 88), rect.top() + 0.5),
            QPointF(rect.right() - 8, rect.top() + 0.5),
        )
        painter.setPen(QPen(QColor(255, 255, 255, 2 if engaged else 1), 0.26))
        painter.drawLine(
            QPointF(rect.left() + 18, rect.bottom() - 0.5),
            QPointF(min(rect.left() + 74, rect.right() - 18), rect.bottom() - 0.5),
        )

        glyph_center = QPointF(rect.left() + 18.0, rect.center().y())
        self._paint_mode_glyph(painter, glyph_center, enabled)

        font = painter.font()
        font.setPointSize(11 if self._mode == "start" else 10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top() + 8,
            max(34, rect.width() - 45),
            rect.height() - 14,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        painter.end()

    def _paint_mode_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_tone(theme.FG, 104 if enabled else 34), 1.0)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._mode == "archive":
            painter.drawLine(
                QPointF(center.x() - 4.4, center.y() - 1.0),
                QPointF(center.x() - 0.8, center.y() + 2.8),
            )
            painter.drawLine(
                QPointF(center.x() - 0.8, center.y() + 2.8),
                QPointF(center.x() + 4.6, center.y() - 4.2),
            )
            painter.drawLine(
                QPointF(center.x() - 3.8, center.y() + 4.0),
                QPointF(center.x() + 4.4, center.y() + 4.0),
            )
        elif self._mode == "assist":
            painter.drawLine(QPointF(center.x() - 4.5, center.y()), QPointF(center.x() - 0.5, center.y()))
            painter.drawLine(QPointF(center.x() - 0.5, center.y()), QPointF(center.x() + 4.2, center.y() - 3.8))
            painter.drawLine(QPointF(center.x() - 0.5, center.y()), QPointF(center.x() + 4.2, center.y() + 3.8))
            painter.drawPoint(QPointF(center.x() + 4.2, center.y() - 3.8))
            painter.drawPoint(QPointF(center.x() + 4.2, center.y() + 3.8))
        elif self._mode in {"ask", "start"}:
            painter.drawLine(QPointF(center.x() - 4.5, center.y()), QPointF(center.x() + 3.8, center.y()))
            painter.drawLine(QPointF(center.x() + 0.8, center.y() - 3.2), QPointF(center.x() + 4.2, center.y()))
            painter.drawLine(QPointF(center.x() + 0.8, center.y() + 3.2), QPointF(center.x() + 4.2, center.y()))
        else:
            painter.drawLine(
                QPointF(center.x() - 4.4, center.y()),
                QPointF(center.x() - 0.8, center.y() + 3.7),
            )
            painter.drawLine(
                QPointF(center.x() - 0.8, center.y() + 3.7),
                QPointF(center.x() + 4.8, center.y() - 4.0),
            )
            painter.drawRect(QRectF(center.x() + 3.1, center.y() - 5.2, 1.8, 1.8))
        painter.restore()


class _MiddleElideLabel(QLabel):
    """Label that keeps file identity readable at compact widths."""

    def __init__(
        self,
        text: str,
        parent=None,
        *,
        elide_mode: Qt.TextElideMode = Qt.TextElideMode.ElideMiddle,
    ):
        super().__init__(parent)
        self.full_text = text
        self.elide_mode = elide_mode
        self.setText(text)
        self.setToolTip(text)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        width = max(32, self.width())
        self.setText(QFontMetrics(self.font()).elidedText(self.full_text, self.elide_mode, width))


class _ParagraphReviewCommandButton(QPushButton):
    """Small cold-black review node for asking about one lesson paragraph."""

    focus_changed = Signal()

    def __init__(self, text: str = "问这一段", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(112, 34)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def focusInEvent(self, event):  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self.focus_changed.emit()

    def focusOutEvent(self, event):  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self.focus_changed.emit()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=3 if enabled else 2,
            edge_alpha=8 if enabled else 5,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 5))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        glyph_center = QPointF(rect.left() + 16, rect.center().y())
        self._paint_review_glyph(painter, glyph_center, enabled)

        font = painter.font()
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 31,
            rect.top() + 7,
            max(28, rect.width() - 42),
            rect.height() - 10,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_review_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 92 if enabled else 30), 0.92)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 4.2, center.y() - 3.2), QPointF(center.x() + 3.8, center.y() - 3.2))
        painter.drawLine(QPointF(center.x() - 4.2, center.y()), QPointF(center.x() + 2.2, center.y()))
        painter.drawLine(QPointF(center.x() - 4.2, center.y() + 3.2), QPointF(center.x() + 0.8, center.y() + 3.2))
        painter.restore()


class _LessonHintCommandButton(QPushButton):
    """Low-priority hint receipt for exercise help."""

    def __init__(self, text: str = "卡了? 看提示", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=3 if enabled else 2,
            edge_alpha=7 if enabled else 5,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 4))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        glyph_center = QPointF(rect.left() + 16, rect.center().y())
        self._paint_hint_glyph(painter, glyph_center, enabled)

        font = painter.font()
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM if enabled else theme.FG))
        text_rect = QRectF(
            rect.left() + 31,
            rect.top() + 7,
            max(28, rect.width() - 42),
            rect.height() - 9,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        painter.end()

    def _paint_hint_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 86 if enabled else 34), 0.92)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(center.x() - 7, center.y() - 8, 14, 16),
            Qt.AlignmentFlag.AlignCenter,
            "?",
        )
        painter.restore()


class _ParagraphWidget(_SourceFieldFrame):
    """Step 2m: lesson 段落 + 代码视口 + 段内答疑入口.

    点按钮 → emit review_requested(段 md 原文), LessonPage 接收后在本 widget
    内部插入 InlineReviewWidget (通过 insert_review_widget()).
    """

    review_requested = Signal(str)  # 段原文 md

    def __init__(self, paragraph_md: str, parent=None):
        super().__init__(parent, fill_alpha=0, frame_alpha=4, signal_alpha=4, corner=14.0)
        self._md = paragraph_md
        self._review_widget: InlineReviewWidget | None = None
        self._pointer_seen = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(
            "_ParagraphWidget { background: transparent; border: none; }"
            "_ParagraphWidget:hover { background: transparent; border: none; }"
        )
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(20, 18, 20, 18)
        self._v.setSpacing(12)

        lines = paragraph_md.strip().splitlines()
        heading = ""
        body_md = paragraph_md
        heading_level = 0
        heading_match = re.match(r"^(#{2,3})\s+(.+)$", lines[0]) if lines else None
        if heading_match:
            heading_level = len(heading_match.group(1))
            heading = heading_match.group(2).strip()
            heading = re.sub(r"`([^`]+)`", r"\1", heading)
            body_md = "\n".join(lines[1:]).strip()
        self.setAccessibleName(f"课程讲解片段: {heading}" if heading else "课程讲解片段")
        self.setAccessibleDescription("按 Enter 或空格打开本段答疑输入框")

        if heading:
            title = QLabel(heading)
            apply_pixel_title(title, 15 if heading_level == 2 else 13)
            self._v.addWidget(title)

        self._body_labels: list[QLabel] = []
        self._code_blocks: list[_LessonCodeBlock] = []
        body_segments = _split_lesson_body_segments(body_md or paragraph_md)
        for kind, content, language in body_segments:
            if kind == "code":
                code_block = _LessonCodeBlock(content, language)
                self._code_blocks.append(code_block)
                self._v.addWidget(code_block)
                continue
            label = QLabel(_mini_md_to_html(content))
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.RichText)
            label.setStyleSheet(
                f"color: {theme.FG_DIM}; font-size: 14px; line-height: 165%; "
                f"background: transparent;"
            )
            self._body_labels.append(label)
            self._v.addWidget(label)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.addStretch(1)
        self._review_btn = _ParagraphReviewCommandButton("针对这段提问")
        self._review_btn.setMinimumWidth(132)
        self._review_btn.setAccessibleName("针对这段课程内容提问")
        self._review_btn.setAccessibleDescription(
            "在当前段落下方展开提问框，不会离开课程或重置进度"
        )
        self._review_btn.setToolTip("在本段下方展开答疑输入框")
        self._review_btn.clicked.connect(self._on_review_clicked)
        self._review_btn.focus_changed.connect(self._schedule_review_command_sync)
        btn_row.addWidget(self._review_btn)
        self._v.addLayout(btn_row)
        self._review_btn.setVisible(False)

    def uses_hover_reveal_review_command(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_review_command()

    def _sync_review_command(self) -> None:
        if self._review_widget is not None:
            self._review_btn.hide()
            return
        self._review_btn.setVisible(
            (self._hovered and self._pointer_seen) or self._has_focus_within()
        )

    def _has_focus_within(self) -> bool:
        focused = QApplication.focusWidget()
        return focused is self or (focused is not None and self.isAncestorOf(focused))

    def _schedule_review_command_sync(self) -> None:
        schedule_owned_callback(self, 0, self._sync_review_command)

    def enterEvent(self, event):  # noqa: N802 - Qt override
        super().enterEvent(event)
        self._sync_review_command()

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        self._pointer_seen = True
        super().mouseMoveEvent(event)
        self._sync_review_command()

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._pointer_seen = False
        super().leaveEvent(event)
        self._sync_review_command()

    def focusInEvent(self, event):  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self._sync_review_command()

    def focusOutEvent(self, event):  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self._schedule_review_command_sync()

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        if event.key() in _ACTIVATION_KEYS and self._review_widget is None:
            event.accept()
            self._on_review_clicked()
            return
        super().keyPressEvent(event)

    def _on_review_clicked(self) -> None:
        self.review_requested.emit(self._md)

    def insert_review_widget(self) -> "InlineReviewWidget":
        """LessonPage 接到 review_requested 后调 — 内部建并插入 InlineReviewWidget."""
        if self._review_widget is not None:
            self._review_widget._input.setFocus()
            return self._review_widget
        # 隐藏段落复盘按钮, 避免重复触发
        self._review_btn.hide()
        w = InlineReviewWidget(self)
        self._v.addWidget(w)
        self._review_widget = w
        w.cancelled.connect(self._remove_review_widget)
        return w

    def _remove_review_widget(self) -> None:
        if self._review_widget is not None:
            self._v.removeWidget(self._review_widget)
            self._review_widget.setParent(None)
            self._review_widget.deleteLater()
            self._review_widget = None
        self._sync_review_command()

    @property
    def paragraph_md(self) -> str:
        return self._md

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self._review_widget is not None or self._has_focus_within()

        if engaged:
            base = QColor(3, 4, 6, 82 if self._review_widget is not None else 52)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(base)
            painter.drawRect(rect)

            field = QLinearGradient(rect.topLeft(), rect.bottomRight())
            field.setColorAt(0.0, QColor(255, 255, 255, 4))
            field.setColorAt(0.42, QColor(255, 255, 255, 2))
            field.setColorAt(1.0, QColor(0, 0, 0, 8))
            painter.setBrush(QBrush(field))
            painter.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 10 if self._review_widget is not None else 7), 0.42))
            painter.drawRect(rect)

        if engaged:
            top_line = QLinearGradient(QPointF(rect.left() + 10, rect.top()), QPointF(rect.right() - 10, rect.top()))
            top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            top_line.setColorAt(0.24, QColor(255, 255, 255, 3))
            top_line.setColorAt(0.78, QColor(174, 231, 255, 4))
            top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(top_line), 0.36))
            painter.drawLine(QPointF(rect.left() + 10, rect.top() + 0.5), QPointF(rect.right() - 10, rect.top() + 0.5))

            bottom_line = QLinearGradient(QPointF(rect.left() + 10, rect.bottom()), QPointF(rect.right() - 10, rect.bottom()))
            bottom_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            bottom_line.setColorAt(0.36, QColor(255, 255, 255, 3))
            bottom_line.setColorAt(0.86, QColor(255, 255, 255, 4))
            bottom_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(bottom_line), 0.34))
            painter.drawLine(QPointF(rect.left() + 10, rect.bottom() - 0.5), QPointF(rect.right() - 10, rect.bottom() - 0.5))

        _paint_source_scan_spine(painter, rect, signal_alpha=14 if engaged else 4)

        rail_y = rect.bottom() - 7.0
        rail_left = rect.left() + 18
        rail_right = rect.right() - 112
        if engaged and rail_right > rail_left + 40:
            rail = QLinearGradient(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
            rail.setColorAt(0.0, QColor(255, 255, 255, 0))
            rail.setColorAt(0.26, QColor(255, 255, 255, 3))
            rail.setColorAt(0.72, QColor(174, 231, 255, 3))
            rail.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(rail), 0.42))
            painter.drawLine(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
            for index in range(3):
                x = rail_left + (rail_right - rail_left) * index / 2
                _paint_signal_pixel(
                    painter,
                    QPointF(x, rail_y),
                    3.0 if index == 1 else 2.4,
                    QColor(246, 248, 250, 22 if index == 1 else 10),
                )

        painter.end()


class _CodeEvidenceGlyph(QFrame):
    """Static glyph for a code reference inside lesson evidence."""

    def __init__(self, line: int, parent=None):
        super().__init__(parent)
        self._line = line
        self.setFixedSize(54, 42)
        self.setAccessibleName(f"代码证据坐标 L{line}")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 2.0, -1.0, -2.0)
        mark = QRectF(rect.left() + 1, rect.top() + 4, 35.0, rect.height() - 8)

        painter.setPen(QPen(QColor(255, 255, 255, 74), 0.9))
        painter.drawLine(mark.topLeft(), QPointF(mark.left() + 9, mark.top()))
        painter.drawLine(mark.topLeft(), QPointF(mark.left(), mark.top() + 9))
        painter.drawLine(mark.topRight(), QPointF(mark.right() - 9, mark.top()))
        painter.drawLine(mark.topRight(), QPointF(mark.right(), mark.top() + 9))
        painter.drawLine(mark.bottomLeft(), QPointF(mark.left() + 9, mark.bottom()))
        painter.drawLine(mark.bottomLeft(), QPointF(mark.left(), mark.bottom() - 9))
        painter.drawLine(mark.bottomRight(), QPointF(mark.right() - 9, mark.bottom()))
        painter.drawLine(mark.bottomRight(), QPointF(mark.right(), mark.bottom() - 9))

        painter.setPen(QPen(_tone(theme.FG_FAINT, 78), 0.7))
        for y in (mark.center().y() - 6, mark.center().y() + 6):
            painter.drawLine(QPointF(mark.left() + 6, y), QPointF(mark.right() - 6, y))

        painter.setPen(_tone(theme.FG, 224))
        font = QFont("Menlo", 8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(mark, Qt.AlignmentFlag.AlignCenter, f"L{self._line}")

        rail_x = mark.right() + 7
        painter.setPen(QPen(QColor(255, 255, 255, 54), 0.7))
        painter.drawLine(QPointF(rail_x, mark.center().y()), QPointF(rect.right() - 2, mark.center().y()))
        for i in range(2):
            x = rail_x + 6 + i * 6.5
            _paint_signal_pixel(
                painter,
                QPointF(x, mark.center().y()),
                3.0,
                QColor(255, 255, 255, 34 + i * 14),
            )
        painter.end()


class _CodeRefBar(QFrame):
    """显示一条"你的代码里在 X 文件 Y 行"+ 点击跳过去."""
    clicked = Signal(str, int)  # file, line

    def __init__(self, file: str, lines: list[int], why: str, parent=None):
        super().__init__(parent)
        self._file = file
        self._line = lines[0] if lines else 1
        self._lines = lines
        self._why = why
        self._hover = False
        self._signal = 0.16
        self._hover_anim: QPropertyAnimation | None = None
        self.setObjectName("CodeRefBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"打开代码引用: {file}:{self._line}")
        line_text = ",".join(map(str, lines)) if lines else str(self._line)
        description = f"代码证据: {file}:{line_text}"
        if why:
            description = f"{description}; {why}"
        self.setAccessibleDescription(description)
        self.setStyleSheet(
            "QFrame#CodeRefBar { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        h = QHBoxLayout(self)
        h.setContentsMargins(13, 9, 12, 9)
        h.setSpacing(10)
        self._glyph = _CodeEvidenceGlyph(self._line)
        h.addWidget(self._glyph, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self._eyebrow_label = _PixelLabel("EVIDENCE", scale=1, color=theme.FG_FAINT)
        copy.addWidget(self._eyebrow_label, 0, Qt.AlignmentFlag.AlignLeft)
        code_row = QHBoxLayout()
        code_row.setContentsMargins(0, 0, 0, 0)
        code_row.setSpacing(8)
        self._line_label = _MiddleElideLabel(file)
        self._line_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 700; "
            f"font-family: {theme.FONT_MONO};"
        )
        self._line_label.setTextFormat(Qt.TextFormat.PlainText)
        self._line_label.setToolTip(f"{file}:{line_text}")
        self._line_label.setMinimumWidth(0)
        self._line_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        code_row.addWidget(self._line_label, 1)
        self._line_node = QLabel(f"L{line_text}")
        self._line_node.setAccessibleName("代码证据行号源节点")
        self._line_node.setStyleSheet(
            f"color: {theme.FG}; font-size: 10px; font-weight: 700; "
            "background: rgba(255,255,255,10); "
            "border: none; border-top: 1px solid rgba(255,255,255,32); "
            "border-bottom: 1px solid rgba(255,255,255,10); "
            "padding: 1px 5px; "
            f"font-family: {theme.FONT_MONO};"
        )
        self._line_node.setToolTip(f"{file}:{line_text}")
        code_row.addWidget(self._line_node, 0, Qt.AlignmentFlag.AlignVCenter)
        copy.addLayout(code_row)
        self._route_label = QLabel("代码证据 → 复盘路线 → 练习")
        self._route_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 10px;")
        self._route_label.setMinimumWidth(0)
        self._route_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        copy.addWidget(self._route_label)
        if why:
            self._why_label = _MiddleElideLabel(why, elide_mode=Qt.TextElideMode.ElideRight)
            self._why_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
            self._why_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self._why_label.setToolTip(why)
            copy.addWidget(self._why_label)
            self.setMinimumHeight(88)
        else:
            self._why_label = None
            self.setMinimumHeight(68)
        self._copy_layout = copy
        h.addLayout(copy, 1)

    def uses_source_ports(self) -> bool:
        return True

    def _set_signal(self, value: float) -> None:
        self._signal = max(0.0, min(1.0, float(value)))
        self.update()

    signal = Property(float, lambda self: self._signal, _set_signal)

    def _set_active_signal(self, active: bool) -> None:
        target = 0.78 if active else 0.16
        if theme.reduce_motion_enabled():
            self._set_signal(target)
            return
        if self._hover_anim is not None:
            self._hover_anim.stop()
        self._hover_anim = QPropertyAnimation(self, b"signal", self)
        self._hover_anim.setStartValue(self._signal)
        self._hover_anim.setEndValue(target)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.finished.connect(lambda: setattr(self, "_hover_anim", None))
        self._hover_anim.start()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        signal = self._signal

        border_alpha = 96 if self.hasFocus() else 72 if signal > 0.45 else 26
        _paint_source_field_surface(
            painter,
            rect,
            active=self.hasFocus() or signal > 0.45,
            fill_alpha=7 + int(5 * signal),
            edge_alpha=max(12, int(border_alpha * 0.62)),
        )

        inner = QPainterPath()
        inner.addRect(rect.adjusted(4, 4, -4, -4))
        painter.save()
        painter.setClipPath(inner)
        painter.setPen(QPen(QColor(255, 255, 255, 10 + int(12 * signal)), 0.7))
        painter.drawLine(QPointF(rect.left() + 15, rect.top() + 9), QPointF(rect.right() - 15, rect.top() + 9))
        painter.setPen(QPen(QColor(255, 255, 255, 14 + int(28 * signal)), 0.7))
        for x in (rect.left() + 76, rect.left() + rect.width() * 0.54, rect.right() - 22):
            painter.drawLine(QPointF(x, rect.top() + 14), QPointF(x, rect.bottom() - 14))
        painter.restore()

        rail_y = rect.bottom() - 8
        rail_left = rect.left() + 84
        rail_right = rect.right() - 20
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.7))
        painter.drawLine(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 20 + int(44 * signal)))
        painter.drawRect(QRectF(rail_left, rail_y - 0.7, (rail_right - rail_left) * (0.38 + signal * 0.24), 1.4))
        for i, alpha in enumerate((78, 62, 42)):
            x = rail_left + (rail_right - rail_left) * i / 2
            _paint_signal_pixel(
                painter,
                QPointF(x, rail_y),
                3.4,
                QColor(255, 255, 255, 34 if i < 2 else 18),
            )
        painter.end()

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hover = True
        self._set_active_signal(True)
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hover = False
        self._set_active_signal(self.hasFocus())
        super().leaveEvent(event)

    def focusInEvent(self, event):  # noqa: N802 - Qt override
        self._set_active_signal(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event):  # noqa: N802 - Qt override
        self._set_active_signal(self._hover)
        super().focusOutEvent(event)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._file, self._line)
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS:
            self.clicked.emit(self._file, self._line)
            ev.accept()
            return
        super().keyPressEvent(ev)


class _ExerciseValidationSignal(QFrame):
    """Compact grading signal for lesson exercises."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self.setObjectName("ExerciseValidationSignal")
        self.setAccessibleName("例题答案验证信号")
        self.setMinimumHeight(66)
        self.setMaximumHeight(76)
        self.setStyleSheet(
            "QFrame#ExerciseValidationSignal { background: transparent; border: none; } "
            "QLabel { background: transparent; }"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 9, 16, 9)
        row.setSpacing(14)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        self._title = QLabel("答案验证中")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 680;")
        self._detail = QLabel("正在把你的答案、预期结果和代码证据对齐")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        copy.addWidget(self._title)
        copy.addWidget(self._detail)
        row.addLayout(copy, 1)

        self._path = _ExerciseValidationPath()
        row.addWidget(self._path, 0, Qt.AlignmentFlag.AlignVCenter)

        self._timer = QTimer(self)
        self._timer.setInterval(48)
        self._timer.timeout.connect(self._advance)

    def start(self) -> None:
        self._mode = "running"
        self._title.setText("答案验证中")
        self._detail.setText("正在把你的答案、预期结果和代码证据对齐")
        self.setAccessibleDescription(self._detail.text())
        self._path.set_state(self._mode, self._phase)
        self.show()
        if theme.reduce_motion_enabled():
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        self.hide()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._path.set_state(self._mode, self._phase)
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.018)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_panel_field(painter, rect, fill_alpha=2, frame_alpha=8, signal_alpha=14, corner=11.0)

        pulse_x = rect.left() + 24 + (rect.width() - 48) * self._phase
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 44))
        painter.drawRect(QRectF(pulse_x - 0.9, rect.top() - 0.5, 1.8, 1.8))
        painter.end()


class _ExerciseRepairQueue(QFrame):
    """Backend-driven repair generation queue; it has no polling timer."""

    retry_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ExerciseRepairQueue")
        self.setAccessibleName("修复题实时生成队列")
        self.setMinimumHeight(76)
        self.setStyleSheet(
            "QFrame#ExerciseRepairQueue { background: rgba(0,0,0,42); border: none; "
            "border-top: 1px solid rgba(174,231,255,12); }"
            "QLabel { background: transparent; }"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(16)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        copy.addWidget(_PixelLabel("REPAIR QUEUE", scale=1, color=theme.FG_FAINT))
        self._title = QLabel("正在准备修复检查点")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 680;")
        self._detail = QLabel("读取当前错题和项目证据")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        copy.addWidget(self._title)
        copy.addWidget(self._detail)
        root.addLayout(copy, 1)

        stages = QHBoxLayout()
        stages.setContentsMargins(0, 0, 0, 0)
        stages.setSpacing(10)
        self._stage_labels: list[QLabel] = []
        for label in ("证据", "出题", "写回"):
            stage = QLabel(label)
            stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stage.setMinimumWidth(44)
            self._stage_labels.append(stage)
            stages.addWidget(stage)
        root.addLayout(stages)
        self._retry_btn = _LessonCommandButton("重新生成", mode="validate")
        self._retry_btn.setAccessibleName("重新生成当前修复题")
        self._retry_btn.setToolTip("保留当前答案和错题证据，重新生成修复题")
        self._retry_btn.clicked.connect(self._request_retry)
        self._retry_btn.hide()
        root.addWidget(self._retry_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._set_stage_states(["active", "pending", "pending"])

    def _request_retry(self) -> None:
        self._retry_btn.setEnabled(False)
        self._retry_btn.setText("重新连接中")
        self.retry_requested.emit()

    def apply_event(self, event: dict) -> None:
        self._retry_btn.hide()
        self._retry_btn.setEnabled(False)
        self._retry_btn.setText("重新生成")
        title = str(event.get("title") or "正在准备修复检查点").strip()
        message = str(event.get("message") or "").strip()
        model = str(event.get("model") or "").strip()
        if model:
            from ..core.model_catalog import model_display_name

            model_name = model_display_name(model)
            message = f"{message} · {model_name}" if message else model_name
        self._title.setText(title)
        self._detail.setText(message or "后台正在推进下一步")
        queue = event.get("queue")
        states = [
            str(item.get("state") or "pending")
            for item in queue
            if isinstance(item, dict)
        ] if isinstance(queue, list) else []
        if states:
            self._set_stage_states(states[:3])
        self.setAccessibleDescription(f"{title}。{self._detail.text()}")

    def show_failure(self, message: str) -> None:
        self._title.setText("修复题暂未生成")
        self._detail.setText(message or "当前答案和反馈已保留，可以稍后重试。")
        self._set_stage_states(["done", "error", "pending"])
        self._retry_btn.setText("重新生成")
        self._retry_btn.setEnabled(True)
        self._retry_btn.show()
        self.setAccessibleDescription(f"修复题生成失败。{self._detail.text()}")

    def _set_stage_states(self, states: list[str]) -> None:
        normalized = list(states) + ["pending"] * max(0, len(self._stage_labels) - len(states))
        for label, state in zip(self._stage_labels, normalized):
            color = theme.FG if state == "active" else theme.FG_DIM if state == "done" else theme.FG_FAINT
            border = theme.ACCENT if state == "active" else "rgba(255,255,255,22)" if state == "done" else "rgba(255,255,255,8)"
            if state == "error":
                color = theme.DEBT_RISK
                border = theme.DEBT_RISK
            label.setStyleSheet(
                f"color: {color}; font-size: 10px; font-weight: 650; "
                f"border-top: 1px solid {border}; padding: 6px 4px;"
            )

    def uses_backend_events_only(self) -> bool:
        return True


class _ExerciseValidationPath(QFrame):
    """Small answer -> expected -> feedback rail."""

    _NODES = ("答案", "预期", "反馈")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self.setMinimumSize(174, 48)
        self.setMaximumHeight(52)
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(184, 56)

    def set_state(self, mode: str, phase: float) -> None:
        self._mode = mode
        self._phase = phase % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4, 6, -4, -6)

        left = rect.left() + 15
        right = rect.right() - 15
        y = rect.center().y() - 2
        width = max(1.0, right - left)
        points = [QPointF(left + width * i / 2, y) for i in range(3)]

        painter.setPen(Qt.PenStyle.NoPen)
        field = rect.adjusted(3, 6, -3, -7)
        _paint_panel_field(painter, field, fill_alpha=1, frame_alpha=6, signal_alpha=8, corner=8.0)

        for index in range(3):
            t = (index + 1) / 5
            grid_y = rect.top() + rect.height() * t
            painter.setPen(QPen(QColor(255, 255, 255, 4), 0.42))
            painter.drawLine(QPointF(rect.left() + 8 * (1 - t), grid_y), QPointF(rect.right() - 8 * (1 - t), grid_y))

        painter.setPen(QPen(QColor(255, 255, 255, 13), 0.56))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        active_span = 0.15 + 0.7 * self._phase
        pulse_x = left + width * active_span
        painter.setPen(QPen(QColor(255, 255, 255, 48), 0.82))
        painter.drawLine(QPointF(max(left, pulse_x - width * 0.18), y), QPointF(pulse_x, y))

        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.42))
        upper = QPainterPath(QPointF(left, y - 5.0))
        lower = QPainterPath(QPointF(left, y + 5.0))
        for index in range(1, 5):
            t = index / 4
            x = left + width * t
            upper.lineTo(QPointF(x, y - 5.0 + (1.0 if index % 2 else 0.0)))
            lower.lineTo(QPointF(x, y + 5.0 - (1.0 if index % 2 else 0.0)))
        painter.drawPath(upper)
        painter.drawPath(lower)

        active_index = int(self._phase * len(self._NODES)) % len(self._NODES)
        for index, (label, point) in enumerate(zip(self._NODES, points)):
            active = index == active_index
            size = 10.0 if active else 8.0
            port = QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
            painter.setPen(Qt.PenStyle.NoPen)
            if active:
                painter.setBrush(QColor(14, 17, 19, 120))
                painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))
            painter.setPen(QPen(QColor(255, 255, 255, 78 if active else 34), 0.62))
            painter.setBrush(QColor(255, 255, 255, 20 if active else 8))
            painter.drawRect(port)
            painter.setPen(QPen(QColor(255, 255, 255, 34 if active else 14), 0.42))
            painter.drawLine(QPointF(port.left() + 2.0, port.center().y()), QPointF(port.right() - 2.0, port.center().y()))
            painter.drawLine(QPointF(port.center().x(), port.top() + 2.0), QPointF(port.center().x(), port.bottom() - 2.0))

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(QRectF(point.x() - 24, rect.bottom() - 11, 48, 12), Qt.AlignmentFlag.AlignCenter, label)
        painter.end()


class _AnswerSourceSlot(QFrame):
    """Static source slot around the exercise answer input."""

    _STATE_TONES = {
        "ready": theme.FG_DIM,
        "grading": theme.FG,
        "error": theme.DEBT_RISK,
        "correct": theme.FG,
        "partial": theme.FG_DIM,
        "wrong": theme.FG_DIM,
        "submitted": theme.FG_DIM,
    }

    def __init__(self, input_widget: QLineEdit, parent=None):
        super().__init__(parent)
        self._input = input_widget
        self._state = "ready"
        self.setAccessibleName("例题答案源槽")
        self.setMinimumHeight(46)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 3, 10, 3)
        layout.setSpacing(0)
        layout.addWidget(self._input, 1)
        self.set_state("ready")

    def set_state(self, state: str) -> None:
        self._state = state if state in self._STATE_TONES else "ready"
        descriptions = {
            "ready": "等待输入答案并提交验证",
            "grading": "答案正在和预期输出对齐验证",
            "error": "判分暂未完成，答案仍可重新提交",
            "correct": "答案已通过验证",
            "partial": "答案接近，需要查看反馈",
            "wrong": "答案需要修复并查看反馈",
            "submitted": "答案已提交",
        }
        self.setAccessibleDescription(descriptions.get(self._state, descriptions["ready"]))
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._state != "submitted"
        engaged = active and (self._input.hasFocus() or self._state == "grading")

        _paint_panel_field(
            painter,
            rect,
            fill_alpha=2 if active else 1,
            frame_alpha=7 if engaged else 3,
            signal_alpha=14 if self._state == "grading" else 6 if active else 3,
            corner=9.0,
        )
        if self._state == "grading":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 42))
            painter.drawRect(QRectF(rect.right() - 21.0, rect.center().y() - 1.0, 2.0, 2.0))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 8 if active else 4))
            for index in range(4):
                painter.drawRect(QRectF(rect.left() + 13.0 + index * 6.0, rect.top() + 7.0, 2.0, 1.0))
        _paint_source_port(
            painter,
            QPointF(rect.right() - 13.5, rect.center().y()),
            10.0,
            theme.FG,
            active=engaged or self._state in {"correct", "grading"},
        )
        painter.end()


class _ChoiceSourceOption(QPushButton):
    """Checkable source-line option for lesson multiple-choice validation."""

    def __init__(self, index: int, text: str, parent=None):
        self._index = index
        self._letter = chr(ord("A") + index)
        self._raw_text = str(text or "")
        super().__init__(self._display_text(self._raw_text), parent)
        self.setObjectName("ChoiceSourceOption")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)
        self.setAccessibleName(f"选择题源选项 {self._letter}")
        self.setToolTip(self._raw_text)
        self.setStyleSheet(
            "QPushButton#ChoiceSourceOption { background: transparent; border: none; "
            f"color: {theme.FG}; text-align: left; padding: 8px 10px 8px 40px; "
            "font-size: 12px; font-weight: 620; }"
            f"QPushButton#ChoiceSourceOption:hover {{ color: {theme.FG}; }}"
            f"QPushButton#ChoiceSourceOption:disabled {{ color: {theme.FG_FAINT}; }}"
        )
        self.toggled.connect(self._sync_accessibility)
        self._sync_accessibility()

    def _display_text(self, value: str) -> str:
        text = value.strip()
        for prefix in (f"{self._letter}. ", f"{self._letter}.", f"{self._letter}) ", f"{self._letter})"):
            if text.startswith(prefix):
                return text[len(prefix):].strip() or text
        return text

    def uses_source_port(self) -> bool:
        return True

    def _sync_accessibility(self) -> None:
        state = "已选择" if self.isChecked() else "可选择"
        self.setAccessibleDescription(f"{state} {self._letter}: {self._raw_text}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        active = self.isChecked()
        engaged = active or self.underMouse() or self.hasFocus()

        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, 3 if active else 1 if engaged else 0))
        fill.setColorAt(0.48, QColor(174, 231, 255, 2 if active else 1 if engaged else 0))
        fill.setColorAt(1.0, QColor(0, 0, 0, 18 if engaged else 10))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill))
        painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        painter.setPen(QPen(QColor(255, 255, 255, 20 if active else 10 if engaged else 4), 0.34))
        painter.drawLine(QPointF(rect.left() + 12, rect.top()), QPointF(rect.right() - 12, rect.top()))
        painter.setPen(QPen(QColor(174, 231, 255, 11 if active else 4 if engaged else 1), 0.30))
        painter.drawLine(QPointF(rect.left() + 12, rect.bottom()), QPointF(rect.right() - 12, rect.bottom()))

        port = QRectF(rect.left() + 13, rect.center().y() - 6.0, 14.0, 12.0)
        corner = 3.4
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(238, 242, 244, 64 if active else 30 if engaged else 16), 0.36))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
        painter.setPen(QPen(QColor(238, 242, 244, 38 if active else 12), 0.32))
        painter.drawLine(QPointF(port.left() + 2.4, port.center().y()), QPointF(port.right() - 2.4, port.center().y()))
        if active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, 78))
            painter.drawRect(QRectF(port.center().x() - 0.75, port.center().y() - 0.75, 1.5, 1.5))

        letter_font = QFont()
        letter_font.setPointSize(7)
        letter_font.setBold(True)
        letter_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(letter_font)
        painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
        painter.drawText(
            QRectF(rect.left() + 11, rect.top() - 1, 18, 10),
            Qt.AlignmentFlag.AlignCenter,
            self._letter,
        )
        painter.end()
        super().paintEvent(event)


class _ExerciseCodeViewport(QFrame):
    """Small source-field code viewport for lesson validation exercises."""

    def __init__(self, source: str, exercise_label: str, language: str = "Python", parent=None):
        super().__init__(parent)
        self._source = source or ""
        self._line_count = max(1, len(self._source.splitlines()))
        self._exercise_label = exercise_label or "例题"
        self.setObjectName("ExerciseCodeViewport")
        self.setAccessibleName("例题代码证据视口")
        self.setAccessibleDescription(f"{self._exercise_label}; {self._line_count} 行代码证据")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(min(260, max(148, 80 + self._line_count * 20)))
        self.setMaximumHeight(min(300, max(168, 94 + self._line_count * 22)))
        self.setStyleSheet(
            "QFrame#ExerciseCodeViewport { background: transparent; border: none; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 28, 10, 10)
        layout.setSpacing(0)

        self._browser = CodeView()
        self._browser.setAccessibleName("例题代码内容")
        self._browser.setMinimumHeight(0)
        filename = profile_for_language(language).example_filename
        self._browser.set_source(self._source, filename)
        self._browser.select_line(1)
        layout.addWidget(self._browser)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_panel_field(painter, rect, fill_alpha=1, frame_alpha=5, signal_alpha=5, corner=14.0)

        header = QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 25)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 2))
        painter.drawRect(header)
        painter.fillRect(QRectF(header.left(), header.bottom() - 1, header.width(), 1), QColor(214, 232, 238, 3))

        _draw_pixel_text(
            painter,
            QPointF(header.left() + 12, header.top() + 7),
            "EXERCISE CODE",
            scale=1,
            color=_tone(theme.FG_FAINT, 112),
        )
        meta = f"{self._exercise_label.upper()} / L{self._line_count:02d}"
        meta_size = _pixel_text_size(meta, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(header.right() - meta_size.width() - 12, header.top() + 7),
            meta,
            scale=1,
            color=_tone(theme.FG_FAINT, 86),
        )

        inner = rect.adjusted(9, 27, -9, -9)
        paint_code_depth_field(
            painter,
            inner,
            0.34,
            tone="#D6E8EE",
            alpha_scale=0.20,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_corner_frame(painter, inner, alpha=4, corner=9.0)

        _paint_source_scan_spine(painter, rect, signal_alpha=4)

        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.30))
        corner = 13
        painter.drawLine(QPointF(rect.left() + 9, rect.top() + 9), QPointF(rect.left() + 9 + corner, rect.top() + 9))
        painter.drawLine(QPointF(rect.left() + 9, rect.top() + 9), QPointF(rect.left() + 9, rect.top() + 9 + corner))
        painter.drawLine(QPointF(rect.right() - 9, rect.top() + 9), QPointF(rect.right() - 9 - corner, rect.top() + 9))
        painter.drawLine(QPointF(rect.right() - 9, rect.top() + 9), QPointF(rect.right() - 9, rect.top() + 9 + corner))
        painter.end()
        super().paintEvent(event)


class _ExecutionPlayfield(QFrame):
    """A compact code world driven by one real checkpoint receipt."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._trace: ExecutionTrace | None = None
        self._phase = 0.0
        self._hit_nodes: list[tuple[QRectF, str]] = []
        self.setMinimumHeight(168)
        self.setMaximumHeight(184)
        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent; border: none;")
        self.setAccessibleName("代码执行场")

    def set_trace_state(self, trace: ExecutionTrace, phase: float) -> None:
        self._trace = trace
        self._phase = max(0.0, min(1.0, float(phase)))
        cue = f"，结构线索：{'；'.join(trace.scene_cues)}" if trace.scene_cues else ""
        self.setAccessibleDescription(
            f"静态代码结构识别为{trace.scene_label}{cue}。"
            f"信号只按 {max(1, len(trace.code_lines))} 行源码顺序到达验证结果，"
            "不代表未记录的分支或循环次数。"
            f"当前结果：{trace.validated_result}。"
        )
        self.update()

    def uses_real_code_nodes(self) -> bool:
        return True

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        point = event.position()
        tip = next((text for rect, text in self._hit_nodes if rect.contains(point)), "")
        if tip != self.toolTip():
            self.setToolTip(tip)
        super().mouseMoveEvent(event)

    @staticmethod
    def _elide(painter: QPainter, text: str, width: int) -> str:
        return QFontMetrics(painter.font()).elidedText(
            str(text or ""), Qt.TextElideMode.ElideRight, max(18, width)
        )

    @staticmethod
    def _paint_scene_structure(
        painter: QPainter,
        rect: QRectF,
        route: QPainterPath,
        nodes: list[QPointF],
        trace: ExecutionTrace,
        cool: QColor,
    ) -> None:
        """Paint static source structure behind the verified line-order signal."""
        kind = trace.scene_kind
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        structure = _tone(cool, 42)
        painter.setPen(QPen(structure, 0.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if kind == "branch":
            fork = route.pointAtPercent(0.38)
            join = route.pointAtPercent(0.78)
            for lift in (-31.0, 31.0):
                branch = QPainterPath(fork)
                branch.cubicTo(
                    QPointF(fork.x() + 34, fork.y() + lift),
                    QPointF(join.x() - 34, join.y() + lift),
                    join,
                )
                painter.drawPath(branch)
                marker = branch.pointAtPercent(0.5)
                painter.setBrush(_tone(cool, 56))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(marker, 2.4, 2.4)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(structure, 0.9))
        elif kind == "loop":
            start = route.pointAtPercent(0.76)
            end = route.pointAtPercent(0.24)
            return_path = QPainterPath(start)
            return_path.cubicTo(
                QPointF(start.x() - 18, rect.top() + 49),
                QPointF(end.x() + 18, rect.top() + 49),
                end,
            )
            painter.drawPath(return_path)
            marker = return_path.pointAtPercent(0.96)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_tone(cool, 72))
            arrow = QPainterPath(QPointF(marker.x() - 4, marker.y() - 2))
            arrow.lineTo(QPointF(marker.x() + 3, marker.y()))
            arrow.lineTo(QPointF(marker.x() - 4, marker.y() + 2))
            arrow.closeSubpath()
            painter.drawPath(arrow)
        elif kind == "state":
            for index, point in enumerate(nodes[:3]):
                height = 17.0 + index * 3.0
                cell = QRectF(point.x() - 13, point.y() - height - 12, 26, height)
                painter.setPen(QPen(_tone(cool, 30 + index * 8), 0.8))
                painter.drawRoundedRect(cell, 3.0, 3.0)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_tone(cool, 34 + index * 8))
                painter.drawRect(QRectF(cell.left() + 5, cell.bottom() - 5, cell.width() - 10, 1.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "call":
            center = route.pointAtPercent(0.54)
            for depth in range(3):
                width = 42.0 + depth * 20.0
                height = 30.0 + depth * 10.0
                frame = QRectF(center.x() - width / 2, center.y() - height / 2, width, height)
                painter.setPen(QPen(_tone(cool, 46 - depth * 10), 0.8))
                painter.drawRoundedRect(frame, 4.0, 4.0)
        painter.restore()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        trace = self._trace
        if trace is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        compact = rect.width() < 760
        repair = trace.tone == "repair"
        route_color = QColor("#FFB668" if repair else "#6DE7BD")
        cool = QColor("#6CCBFF")
        warm = QColor("#FFD66B")

        field = QLinearGradient(rect.topLeft(), rect.topRight())
        field.setColorAt(0.0, QColor("#07141A"))
        field.setColorAt(0.45, QColor("#0B1D24"))
        field.setColorAt(0.76, QColor("#101B2A"))
        field.setColorAt(1.0, QColor("#171A22"))
        painter.setPen(QPen(QColor(255, 255, 255, 15), 0.7))
        painter.setBrush(QBrush(field))
        painter.drawRoundedRect(rect, 8.0, 8.0)

        glow_center = QPointF(rect.right() - 74, rect.top() + 58)
        glow = QRadialGradient(glow_center, 118)
        glow.setColorAt(0.0, _tone(warm, int(52 * self._phase)))
        glow.setColorAt(0.38, _tone(cool, int(18 * self._phase)))
        glow.setColorAt(1.0, _tone(cool, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(glow_center, 118, 96)

        ground = QPainterPath(QPointF(rect.left(), rect.bottom() - 35))
        ground.cubicTo(
            QPointF(rect.left() + rect.width() * 0.24, rect.bottom() - 58),
            QPointF(rect.left() + rect.width() * 0.48, rect.bottom() - 15),
            QPointF(rect.right(), rect.bottom() - 42),
        )
        ground.lineTo(rect.bottomRight())
        ground.lineTo(rect.bottomLeft())
        ground.closeSubpath()
        ground_fill = QLinearGradient(rect.bottomLeft(), rect.bottomRight())
        ground_fill.setColorAt(0.0, QColor(16, 75, 74, 96))
        ground_fill.setColorAt(0.48, QColor(24, 63, 92, 84))
        ground_fill.setColorAt(1.0, QColor(89, 68, 31, 72))
        painter.setBrush(QBrush(ground_fill))
        painter.drawPath(ground)

        left = rect.left() + (58 if compact else 72)
        right = rect.right() - (68 if compact else 92)
        route_y = rect.top() + 91
        lines = trace.code_lines or ("课程证据",)
        node_count = len(lines)
        start = QPointF(left, route_y + 8)
        end = QPointF(right, route_y - 8)
        nodes: list[QPointF] = []
        for index in range(node_count):
            ratio = (index + 1) / (node_count + 1)
            x = left + (right - left) * ratio
            y = route_y + (-13 if index % 2 == 0 else 12)
            nodes.append(QPointF(x, y))

        route = QPainterPath(start)
        all_points = nodes + [end]
        previous = start
        for index, point in enumerate(all_points):
            bend = -16 if index % 2 == 0 else 16
            route.cubicTo(
                QPointF(previous.x() + (point.x() - previous.x()) * 0.38, previous.y() + bend),
                QPointF(previous.x() + (point.x() - previous.x()) * 0.72, point.y() - bend),
                point,
            )
            previous = point

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(2, 5, 8, 178), 5.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(route)
        painter.setPen(QPen(QColor(184, 222, 228, 52), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(route)
        self._paint_scene_structure(painter, rect, route, nodes, trace, cool)

        packet = route.pointAtPercent(self._phase)
        if self._phase > 0.01:
            packet_glow = QRadialGradient(packet, 22)
            packet_glow.setColorAt(0.0, _tone(route_color, 150))
            packet_glow.setColorAt(1.0, _tone(route_color, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(packet_glow))
            painter.drawEllipse(packet, 22, 22)
            diamond = QPainterPath(QPointF(packet.x(), packet.y() - 6))
            diamond.lineTo(QPointF(packet.x() + 6, packet.y()))
            diamond.lineTo(QPointF(packet.x(), packet.y() + 6))
            diamond.lineTo(QPointF(packet.x() - 6, packet.y()))
            diamond.closeSubpath()
            painter.setBrush(route_color)
            painter.drawPath(diamond)

        self._hit_nodes = []
        for index, (point, line) in enumerate(zip(nodes, lines)):
            reached = self._phase >= (index + 1) / (node_count + 1)
            node_color = cool if reached else QColor(116, 145, 154)
            halo = QRadialGradient(point, 21)
            halo.setColorAt(0.0, _tone(node_color, 72 if reached else 18))
            halo.setColorAt(1.0, _tone(node_color, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(halo))
            painter.drawEllipse(point, 21, 21)
            painter.setPen(QPen(_tone(node_color, 190 if reached else 72), 1.0))
            painter.setBrush(_tone(node_color, 82 if reached else 22))
            node_rect = QRectF(point.x() - 8, point.y() - 8, 16, 16)
            painter.drawRect(node_rect)
            self._hit_nodes.append((node_rect.adjusted(-8, -8, 8, 8), f"L{index + 1}  {line}"))
            painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
            painter.setPen(_tone(node_color, 190 if reached else 76))
            painter.drawText(
                QRectF(point.x() - 18, point.y() + 12, 36, 12),
                Qt.AlignmentFlag.AlignCenter,
                f"L{index + 1}",
            )
            if not compact:
                painter.setFont(_mono_font(8))
                painter.setPen(QColor(216, 232, 236, 112 if reached else 54))
                source_label = trace.scene_cues[index] if index < len(trace.scene_cues) else line
                label = self._elide(painter, source_label, 132)
                painter.drawText(
                    QRectF(point.x() - 66, rect.bottom() - 26, 132, 14),
                    Qt.AlignmentFlag.AlignCenter,
                    label,
                )

        if repair and self._phase > 0.55:
            branch_origin = route.pointAtPercent(0.58)
            branch_end = QPointF(min(rect.right() - 54, branch_origin.x() + 96), rect.top() + 66)
            branch = QPainterPath(branch_origin)
            branch.cubicTo(
                QPointF(branch_origin.x() + 20, branch_origin.y() - 4),
                QPointF(branch_end.x() - 28, branch_end.y() + 4),
                branch_end,
            )
            painter.setPen(QPen(_tone(route_color, int(176 * min(1.0, (self._phase - 0.55) / 0.3))), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(branch)
            painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
            painter.setPen(_tone(route_color, 188))
            branch_label = branch.pointAtPercent(0.64)
            painter.drawText(
                QRectF(branch_label.x() - 34, branch_label.y() - 18, 68, 15),
                Qt.AlignmentFlag.AlignCenter,
                "修复支路",
            )

        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(_tone(cool, 176))
        painter.drawText(QRectF(rect.left() + 16, rect.top() + 14, 92, 14), Qt.AlignmentFlag.AlignLeft, "你的预测")
        painter.setPen(_tone(cool, 118))
        painter.drawText(
            QRectF(rect.center().x() - 74, rect.top() + 14, 148, 14),
            Qt.AlignmentFlag.AlignCenter,
            f"代码结构 · {trace.scene_label}",
        )
        painter.setFont(_ui_font(11, QFont.Weight.DemiBold))
        painter.setPen(QColor(236, 244, 246, 220))
        prediction = self._elide(painter, trace.prediction.replace("\n", " ↵ "), 170 if not compact else 112)
        painter.drawText(QRectF(rect.left() + 16, rect.top() + 31, 176 if not compact else 118, 22), Qt.AlignmentFlag.AlignLeft, prediction)

        arrival = max(0.0, min(1.0, (self._phase - 0.72) / 0.28))
        result_alpha = int(36 + 219 * arrival)
        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(_tone(warm if not repair else route_color, result_alpha))
        painter.drawText(QRectF(rect.right() - 166, rect.top() + 14, 150, 14), Qt.AlignmentFlag.AlignRight, "验证结果")
        painter.setFont(_ui_font(11, QFont.Weight.Bold))
        painter.setPen(QColor(249, 244, 224, result_alpha))
        result = self._elide(painter, trace.validated_result.replace("\n", " ↵ "), 150)
        painter.drawText(QRectF(rect.right() - 166, rect.top() + 31, 150, 22), Qt.AlignmentFlag.AlignRight, result)

        for index, (rx, ry) in enumerate(((0.17, 0.29), (0.36, 0.18), (0.58, 0.31), (0.78, 0.21), (0.90, 0.66))):
            spark_phase = max(0.0, min(1.0, self._phase * 1.3 - index * 0.08))
            if spark_phase <= 0:
                continue
            point = QPointF(rect.left() + rect.width() * rx, rect.top() + rect.height() * ry)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_tone(warm if index % 2 else cool, int(26 + spark_phase * 74)))
            size = 1.5 + spark_phase * 1.5
            painter.drawEllipse(point, size, size)
        painter.end()


class _ExecutionTheatre(QFrame):
    """Backend-bound causal feedback shown after one checkpoint result."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._trace: ExecutionTrace | None = None
        self._phase = 0.0
        self.setObjectName("ExecutionTheatre")
        self.setAccessibleName("关卡代码执行场")
        self.setMinimumHeight(294)
        self.setStyleSheet(
            "QFrame#ExecutionTheatre { background: rgba(5,10,14,174); border: none; "
            "border-top: 1px solid rgba(113,216,255,30); }"
            "QLabel { background: transparent; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(_PixelLabel("EXECUTION PLAYGROUND", scale=1, color="#71D8FF"))
        header.addStretch(1)
        self._status = QLabel("等待验证")
        self._status.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; font-weight: 650;")
        header.addWidget(self._status)
        root.addLayout(header)

        self._playfield = _ExecutionPlayfield(self)
        root.addWidget(self._playfield)

        finding = QHBoxLayout()
        finding.setContentsMargins(0, 0, 0, 0)
        finding.setSpacing(12)
        finding.addWidget(_PixelLabel("FIRST DIVERGENCE", scale=1, color=theme.FG_FAINT))
        self._divergence = QLabel("等待结果")
        self._divergence.setWordWrap(True)
        self._divergence.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 650;")
        finding.addWidget(self._divergence, 1)
        root.addLayout(finding)

        self._explanation = QLabel()
        self._explanation.setWordWrap(True)
        self._explanation.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        root.addWidget(self._explanation)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self._source = QLabel()
        self._source.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        self._runtime = QLabel()
        self._runtime.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-weight: 650;")
        self._runtime.hide()
        self._next = QLabel()
        self._next.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._next.setStyleSheet("color: #71D8FF; font-size: 12px; font-weight: 650;")
        self._next.setWordWrap(True)
        footer.addWidget(self._source)
        footer.addWidget(self._runtime)
        footer.addStretch(1)
        footer.addWidget(self._next)
        root.addLayout(footer)

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(920)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._advance)
        self.hide()

    def show_trace(self, trace: ExecutionTrace) -> None:
        self._trace = trace
        self._phase = 1.0 if theme.reduce_motion_enabled() else 0.0
        repair = trace.tone == "repair"
        runtime_repair = trace.tone == "runtime-repair"
        accent = "#FFB86B" if repair else (theme.FG if runtime_repair else "#77E7C3")
        self._status.setText(
            "判断通过 · 正在更换验证题"
            if runtime_repair
            else ("修复路线已生成" if repair else "预测与证据一致")
        )
        self._status.setStyleSheet(f"color: {accent}; font-size: 12px; font-weight: 680;")
        self._divergence.setText(trace.divergence)
        self._explanation.setText(trace.explanation)
        self._source.setText(f"验证来源 · {trace.source_label}")
        self._runtime.setText(trace.runtime_label)
        runtime_color = {
            "passed": "#77E7C3",
            "failed": "#FFB86B",
            "timeout": "#FFB86B",
            "blocked": theme.FG_DIM,
        }.get(trace.runtime_status, theme.FG_FAINT)
        self._runtime.setStyleSheet(
            f"color: {runtime_color}; font-size: 11px; font-weight: 650;"
        )
        self._runtime.setVisible(bool(trace.runtime_label))
        self._next.setText(trace.next_action)
        self._playfield.set_trace_state(trace, self._phase)
        self.setAccessibleDescription(
            f"你的预测：{trace.prediction}。课程验证结果：{trace.validated_result}。"
            f"第一处分岔：{trace.divergence}。下一步：{trace.next_action}。"
        )
        self.show()
        self._animation.stop()
        if theme.reduce_motion_enabled():
            self._playfield.set_trace_state(trace, 1.0)
        else:
            self._animation.setStartValue(0.0)
            self._animation.setEndValue(1.0)
            self._animation.start()

    def _advance(self, value) -> None:
        self._phase = max(0.0, min(1.0, float(value)))
        if self._trace is not None:
            self._playfield.set_trace_state(self._trace, self._phase)

    def set_animation_phase(self, phase: float) -> None:
        self._animation.stop()
        self._advance(phase)

    def uses_backend_bound_trace(self) -> bool:
        return True

    def uses_single_pass_animation(self) -> bool:
        return True

    def uses_continuous_animation(self) -> bool:
        return False

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._animation.stop()
        super().hideEvent(event)


class _LessonSandboxWorker(QObject):
    """Run one fixed checkpoint snippet outside the UI process."""

    finished = Signal(int, str, str, int)

    def __init__(
        self,
        code: str,
        language: str = "Python",
        timeout: float = 5.0,
    ):
        super().__init__()
        self._code = code
        self._language = language
        self._timeout = timeout
        self._stop_requested = Event()

    def request_stop(self) -> None:
        self._stop_requested.set()

    def run(self) -> None:
        try:
            result = run_exercise_code(
                self._code,
                timeout=self._timeout,
                stop_event=self._stop_requested,
                language=self._language,
            )
            self.finished.emit(
                result.exit_code,
                result.stdout,
                result.stderr,
                result.elapsed_ms,
            )
        except Exception as exc:
            self.finished.emit(-2, "", f"练习运行环境异常: {exc}", 0)


class PredictOutputWidget(_SourceFieldFrame):
    """predict output 例题: 代码块 + 输入框 + 提交 + 反馈."""
    submit_requested = Signal(str)  # 用户答案
    draft_changed = Signal(str)
    continue_requested = Signal()
    runtime_finished = Signal(str, str, str, int, int)
    runtime_settled = Signal()
    repair_retry_requested = Signal()

    PLACEHOLDERS = {
        "predict_output": "猜猜程序会输出什么？(多行用 \\n 分隔)",
        "cloze": '切到英文输入法填写，中文引号和中文标点会造成语法错误',
        "describe_state": "用自己的话写出判断依据和结果",
        "mcq": "回答你选的字母 (A/B/C/D)",
    }

    TYPE_LABELS = {
        "predict_output": "猜输出",
        "cloze": "填空",
        "describe_state": "简述判断",
        "mcq": "选择题",
    }

    def __init__(self, intro: str, code: str, hint: str = "", parent=None,
                 ex_type: str = "predict_output", title_text: str | None = None,
                 options: list[str] | None = None, eyebrow_text: str = "PRACTICE TRACE",
                 user_answer: str = "", draft_answer: str = "",
                 language: str = "Python",
                 runtime_required: bool | None = None):
        super().__init__(parent, fill_alpha=1, frame_alpha=5, signal_alpha=6, corner=16.0)
        self._ex_type = ex_type
        self._exercise_code = str(code or "")
        self._language_name = profile_for_language(language).name
        self._answered = False
        self._grade = ""
        self._grade_indicator = None  # 提交后插入的「判分中」widget
        self._mcq_buttons: list[_ChoiceSourceOption] = []
        self._mcq_group: QButtonGroup | None = None
        self._answer_input: QLineEdit | None = None
        self._answer_slot: _AnswerSourceSlot | None = None
        self._submitted_answer = str(user_answer or "").strip()
        initial_answer = self._submitted_answer or str(draft_answer or "").strip()
        self._last_draft_emitted = initial_answer
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(450)
        self._draft_timer.timeout.connect(self._flush_draft_save)
        self._last_feedback_html = ""
        self._last_grade_payload: tuple[str, str, str, str] | None = None
        self._runtime_receipt: RuntimeReceipt | None = None
        self._runtime_thread: QThread | None = None
        self._runtime_worker: _LessonSandboxWorker | None = None
        self._runtime_persistence_failure_message = ""
        auto_runtime_required = ex_type in {"predict_output", "describe_state"}
        runtime_requested = (
            auto_runtime_required
            if runtime_required is None
            else runtime_required
        )
        self._runtime_support = exercise_runtime_support(self._language_name)
        self._runtime_eligible = bool(
            runtime_requested
            and self._runtime_support.available
            and self._exercise_code.strip()
        )
        self._repair_queue: _ExerciseRepairQueue | None = None
        self.setStyleSheet(
            "PredictOutputWidget { background: transparent; border: none; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(14)

        # 根据题型显示不同标题
        if title_text is None:
            title_text = {
                "predict_output": "例题: 猜一下输出",
                "cloze": "例题: 填空",
                "describe_state": "例题: 说明状态与依据",
                "mcq": "例题: 选择题",
            }.get(ex_type, "例题")
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        self._eyebrow = _PixelLabel(
            eyebrow_text,
            scale=1,
            color=theme.FG_FAINT,
        )
        title_box.addWidget(
            self._eyebrow,
            0,
            Qt.AlignmentFlag.AlignLeft,
        )
        self._title = QLabel(title_text)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 17px; font-weight: 720; background: transparent;"
        )
        if self._runtime_eligible and ex_type == "describe_state":
            subtitle_text = (
                "先判断，再由安全沙箱确认代码可执行，课程模型核对状态含义"
            )
        elif self._runtime_eligible:
            subtitle_text = "先预测，再由安全沙箱和课程证据双重验证"
        elif (
            runtime_requested
            and self._exercise_code.strip()
            and not self._runtime_support.available
        ):
            detail = (
                self._runtime_support.detail
                or f"{self._language_name} 本地运行验证暂不可用"
            )
            subtitle_text = (
                f"本机暂不运行 {self._language_name}：{detail}；"
                "仍由课程模型对照代码证据反馈"
            )
        else:
            subtitle_text = "先预测，再让课程模型对照代码证据给出复盘反馈"
        self._subtitle = QLabel(subtitle_text)
        self._subtitle.setWordWrap(True)
        self._subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
        title_box.addWidget(self._title)
        title_box.addWidget(self._subtitle)
        header.addLayout(title_box, 1)
        self.setAccessibleName(title_text)
        self.setAccessibleDescription(f"{eyebrow_text}: {intro or title_text}")

        type_label = (
            "读证据"
            if ex_type == "predict_output" and not self._runtime_eligible
            else self.TYPE_LABELS.get(ex_type, "例题")
        )
        self._type_node = QLabel(type_label)
        self._type_node.setAccessibleName("例题类型源节点")
        self._type_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._type_node.setStyleSheet(self._status_node_qss(theme.FG_DIM))
        header.addWidget(self._type_node)
        self._grade_node = QLabel("待作答")
        self._grade_node.setAccessibleName("例题判分源节点")
        self._grade_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._grade_node.setMinimumWidth(66)
        self._grade_node.setStyleSheet(self._status_node_qss(theme.FG_FAINT))
        header.addWidget(self._grade_node)
        v.addLayout(header)

        if intro:
            intro_label = QLabel(intro)
            intro_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
            intro_label.setWordWrap(True)
            v.addWidget(intro_label)

        # 没有代码证据的理解题不渲染空编辑器，避免把空白误认为加载失败。
        if not (code or "").strip():
            self._code_view = None
        else:
            self._code_view = _ExerciseCodeViewport(
                code,
                self.TYPE_LABELS.get(ex_type, "例题"),
                language,
            )
            v.addWidget(self._code_view)

        # 答题区: mcq -> source option 垂直堆; 其它 -> 单行输入
        ans_row = QHBoxLayout()
        ans_row.setSpacing(8)
        if ex_type == "mcq" and options:
            mcq_box = QVBoxLayout()
            mcq_box.setSpacing(4)
            self._mcq_group = QButtonGroup(self)
            self._mcq_group.setExclusive(True)
            for i, opt in enumerate(options):
                option = _ChoiceSourceOption(i, opt)
                self._mcq_group.addButton(option, i)
                self._mcq_buttons.append(option)
                mcq_box.addWidget(option)
            selected = initial_answer.upper()
            if len(selected) == 1 and "A" <= selected <= "Z":
                selected_index = ord(selected) - ord("A")
                if selected_index < len(self._mcq_buttons):
                    self._mcq_buttons[selected_index].setChecked(True)
            for option in self._mcq_buttons:
                option.toggled.connect(self._schedule_draft_save)
            v.addLayout(mcq_box)
        else:
            self._answer_input = QLineEdit()
            placeholder = self.PLACEHOLDERS.get(ex_type, "在这里写答案")
            if ex_type == "predict_output" and not self._runtime_eligible:
                placeholder = "写下这段证据说明的行为"
            self._answer_input.setPlaceholderText(placeholder)
            self._answer_input.setMinimumHeight(34)
            self._answer_input.setStyleSheet(
                f"QLineEdit {{ background: transparent; color: {theme.FG}; border: none; padding: 6px 8px; }}"
                f"QLineEdit:focus {{ border: none; }}"
                f"QLineEdit:disabled {{ color: {theme.FG_FAINT}; }}"
            )
            self._answer_input.returnPressed.connect(self._on_submit)
            self._answer_input.setText(initial_answer)
            self._answer_input.textEdited.connect(self._schedule_draft_save)
            self._answer_input.editingFinished.connect(self._flush_draft_save)
            self._answer_slot = _AnswerSourceSlot(self._answer_input)
            ans_row.addWidget(self._answer_slot, 1)

        self._submit_btn = _LessonCommandButton("提交验证", mode="validate")
        self._submit_btn.setAccessibleName("提交例题答案")
        self._submit_btn.clicked.connect(self._on_submit)
        ans_row.addWidget(self._submit_btn)
        v.addLayout(ans_row)

        if hint:
            self._hint_btn = _LessonHintCommandButton("卡了? 看提示")
            self._hint_btn.setAccessibleName("查看例题提示")
            self._hint_text = hint
            self._hint_btn.clicked.connect(self._reveal_hint)
            v.addWidget(self._hint_btn)
        else:
            self._hint_btn = None
            self._hint_text = ""

        self._feedback_view = QTextBrowser()
        self._feedback_view.setAccessibleName("例题反馈复盘")
        self._feedback_view.setOpenExternalLinks(True)
        self._feedback_view.setVisible(False)
        self._feedback_view.setMaximumHeight(240)
        self._feedback_view.document().setDocumentMargin(10)
        self._feedback_view.setFrameShape(QFrame.Shape.NoFrame)
        self._feedback_view.setAutoFillBackground(False)
        self._feedback_view.viewport().setAutoFillBackground(False)
        feedback_palette = self._feedback_view.palette()
        feedback_palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        feedback_palette.setColor(QPalette.ColorRole.Text, QColor(theme.FG))
        self._feedback_view.setPalette(feedback_palette)
        self._feedback_view.verticalScrollBar().setStyleSheet(_exercise_feedback_scrollbar_qss())
        self._execution_theatre = _ExecutionTheatre(self)
        v.addWidget(self._execution_theatre)
        v.addWidget(self._feedback_view)

    def focus_answer(self) -> None:
        if self._answer_input is not None and self._answer_input.isEnabled():
            self._answer_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
            return
        for option in self._mcq_buttons:
            if option.isEnabled():
                option.setFocus(Qt.FocusReason.ShortcutFocusReason)
                return
        self.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def answer_has_focus(self) -> bool:
        return bool(
            self.hasFocus()
            or (self._answer_input is not None and self._answer_input.hasFocus())
            or any(option.hasFocus() for option in self._mcq_buttons)
        )

    def apply_backend_progress(self, event: dict) -> None:
        if str(event.get("task") or "") != "retry":
            return
        queue = self._ensure_repair_queue()
        queue.apply_event(event)
        queue.show()

    def show_repair_failure(self, message: str) -> None:
        queue = self._ensure_repair_queue()
        queue.show_failure(message)
        queue.show()

    def _ensure_repair_queue(self) -> _ExerciseRepairQueue:
        if self._repair_queue is None:
            self._repair_queue = _ExerciseRepairQueue(self)
            self._repair_queue.retry_requested.connect(self.repair_retry_requested)
            self.layout().addWidget(self._repair_queue)
        return self._repair_queue

    def uses_source_feedback_receipt(self) -> bool:
        qss = self._feedback_view.verticalScrollBar().styleSheet()
        return (
            "QScrollBar::handle:vertical:hover" in qss
            and "EXPECTED OUTPUT SOURCE" in self._last_feedback_html
            and f"bgcolor='{theme.BG_EDITOR}'" in self._last_feedback_html
            and self._execution_theatre.uses_backend_bound_trace()
        )

    def _status_node_qss(self, color: str, background: str | None = None) -> str:
        _ = background
        return (
            f"color: {color}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,10); "
            "border-bottom: 1px solid rgba(174,231,255,4); "
            "padding: 5px 9px; font-size: 11px; font-weight: 600;"
        )

    def _reveal_hint(self) -> None:
        if self._hint_btn and self._hint_text:
            self._hint_btn.setText(f"提示: {self._hint_text}")
            self._hint_btn.setToolTip(self._hint_text)
            self._hint_btn.setAccessibleDescription(f"例题提示: {self._hint_text}")
            self._hint_btn.setEnabled(False)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self._answered or self._grade_indicator is not None or self.hasFocus()

        if engaged:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 72))
            painter.drawRect(rect.adjusted(0.0, 0.5, -0.0, -0.5))

        painter.setPen(QPen(QColor(255, 255, 255, 8 if engaged else 2), 0.32))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 0.4), QPointF(rect.left() + 132, rect.top() + 0.4))
        painter.setPen(QPen(QColor(174, 231, 255, 6 if self._grade_indicator is not None else 1), 0.30))
        painter.drawLine(QPointF(rect.right() - 144, rect.top() + 0.4), QPointF(rect.right() - 10, rect.top() + 0.4))

        painter.setPen(QPen(QColor(255, 255, 255, 2 if engaged else 1), 0.28))
        painter.drawLine(QPointF(rect.left() + 28, rect.bottom() - 0.5), QPointF(rect.left() + 146, rect.bottom() - 0.5))

        _paint_source_scan_spine(
            painter,
            rect,
            signal_alpha=10 if self._grade_indicator is not None else 5 if engaged else 2,
        )

        for index, x_ratio in enumerate((0.36, 0.62, 0.84)):
            dot = QPointF(rect.left() + rect.width() * x_ratio, rect.top() + 0.4)
            painter.setBrush(QColor(255, 255, 255, 14 if engaged or index == 0 else 5))
            painter.drawRect(QRectF(dot.x() - 0.55, dot.y() - 0.55, 1.1, 1.1))
        painter.end()

    def uses_quiet_practice_trace(self) -> bool:
        return True

    def _show_grading_state(self) -> None:
        self._submit_btn.setEnabled(False)
        self._submit_btn.setText("判分中…")
        self._grade_node.setText("判分中")
        self._grade_node.setStyleSheet(self._status_node_qss(theme.FG, "rgba(255,255,255,10)"))
        if self._answer_slot is not None:
            self._answer_slot.set_state("grading")
        self._grade_indicator = _ExerciseValidationSignal()
        self.layout().addWidget(self._grade_indicator)
        self._grade_indicator.start()

    def _start_runtime_validation(self) -> None:
        if (
            not self._runtime_eligible
            or self._runtime_receipt is not None
            or self._runtime_persistence_failure_message
        ):
            return
        if self._runtime_thread is not None:
            return
        blocked = validate_exercise_code(
            self._exercise_code,
            self._language_name,
        )
        if blocked:
            schedule_owned_callback(
                self,
                0,
                lambda: self._on_runtime_done(
                    126,
                    "",
                    f"练习沙箱拦截: {blocked}",
                    0,
                ),
            )
            return
        self._runtime_thread = QThread(self)
        self._runtime_worker = _LessonSandboxWorker(
            self._exercise_code,
            self._language_name,
            timeout=5.0,
        )
        self._runtime_worker.moveToThread(self._runtime_thread)
        self._runtime_thread.started.connect(self._runtime_worker.run)
        self._runtime_worker.finished.connect(self._on_runtime_done)
        self._runtime_worker.finished.connect(
            self._runtime_thread.quit,
            Qt.ConnectionType.DirectConnection,
        )
        self._runtime_thread.finished.connect(self._runtime_worker.deleteLater)
        self._runtime_thread.start()

    def _on_runtime_done(
        self,
        exit_code: int,
        stdout: str,
        stderr: str,
        elapsed_ms: int,
    ) -> None:
        try:
            self._runtime_receipt = build_runtime_receipt(
                exit_code=exit_code,
                stdout=stdout,
                stderr=stderr,
                elapsed_ms=elapsed_ms,
            )
            self.runtime_finished.emit(
                self._exercise_code,
                stdout,
                stderr,
                exit_code,
                elapsed_ms,
            )
            if (
                self._last_grade_payload is not None
                and not self._runtime_persistence_failure_message
            ):
                self._render_execution_trace(*self._last_grade_payload)
        finally:
            thread = self._runtime_thread
            if thread is not None:
                thread.quit()
                thread.wait(2000)
                thread.deleteLater()
            self._runtime_thread = None
            self._runtime_worker = None
            self.runtime_settled.emit()

    def _render_execution_trace(
        self,
        grade: str,
        feedback: str,
        expected: str,
        explanation: str,
    ) -> None:
        trace = build_execution_trace(
            exercise_type=self._ex_type,
            user_answer=self._submitted_answer,
            expected_output=expected,
            grade=grade,
            feedback=feedback,
            explanation=explanation,
            runtime_receipt=self._runtime_receipt,
            code=self._exercise_code,
        )
        self._execution_theatre.show_trace(trace)

    def isRunning(self) -> bool:  # noqa: N802 - shutdown protocol
        return bool(self._runtime_thread is not None and self._runtime_thread.isRunning())

    def has_pending_runtime(self) -> bool:
        return self._runtime_thread is not None

    def request_stop(self) -> None:
        if self._runtime_worker is not None:
            self._runtime_worker.request_stop()
        if self._runtime_thread is not None:
            self._runtime_thread.requestInterruption()

    def wait(self, wait_ms: int) -> bool:
        return self._runtime_thread is None or self._runtime_thread.wait(max(0, int(wait_ms)))

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._flush_draft_save()
        self.request_stop()
        if not self.wait(1500):
            event.ignore()
            return
        super().closeEvent(event)

    def _on_submit(self) -> None:
        self._draft_timer.stop()
        if self._answered:
            if self._grade == "correct":
                self.continue_requested.emit()
            return
        self.prepare_runtime_attempt()
        # MCQ: 找选中的 source option, 索引 -> 字母 (A/B/C/D)
        if self._ex_type == "mcq" and self._mcq_buttons:
            ans = ""
            for i, option in enumerate(self._mcq_buttons):
                if option.isChecked():
                    ans = chr(ord("A") + i)
                    break
            if not ans:
                return  # 没选不发
            for option in self._mcq_buttons:
                option.setEnabled(False)
            self._show_grading_state()
            self._submitted_answer = ans
            self.submit_requested.emit(ans)
            self._start_runtime_validation()
            return
        # 非 mcq 走老路径
        if self._answer_input is None:
            return
        ans = self._answer_input.text().strip()
        if not ans:
            return
        self._show_grading_state()
        self._submitted_answer = ans
        self.submit_requested.emit(ans)
        self._start_runtime_validation()

    def _current_draft(self) -> str:
        if self._ex_type == "mcq":
            for i, option in enumerate(self._mcq_buttons):
                if option.isChecked():
                    return chr(ord("A") + i)
            return ""
        if self._answer_input is None:
            return ""
        return self._answer_input.text().strip()

    def _schedule_draft_save(self, *_args) -> None:
        if not self._answered:
            self._draft_timer.start()

    def _flush_draft_save(self) -> None:
        if self._answered:
            self._draft_timer.stop()
            return
        self._draft_timer.stop()
        draft = self._current_draft()
        if draft == self._last_draft_emitted:
            return
        self._last_draft_emitted = draft
        self.draft_changed.emit(draft)

    def show_feedback(self, grade: str, feedback: str, expected: str, explanation: str) -> None:
        """收到判分结果时调用."""
        self._draft_timer.stop()
        self._answered = True
        self._grade = (grade or "").strip().lower()
        if self._answer_input is not None:
            self._answer_input.setEnabled(False)
        for option in self._mcq_buttons:
            option.setEnabled(False)
        self._submit_btn.setEnabled(self._grade == "correct")
        self._submit_btn.setText("继续" if self._grade == "correct" else "等待修复题")
        # 移除判分中 indicator (如果存在)
        gi = getattr(self, "_grade_indicator", None)
        if gi is not None:
            gi.stop()
            gi.setParent(None)
            gi.deleteLater()
            self._grade_indicator = None
        label = {"correct": "通过", "partial": "接近", "wrong": "需修复"}.get(grade, "待确认")
        color = {
            "correct": theme.FG,
            "partial": theme.FG_DIM,
            "wrong":   theme.FG_DIM,
        }.get(grade, theme.FG_DIM)
        self._grade_node.setText(label)
        self._grade_node.setStyleSheet(self._status_node_qss(color, "rgba(255,255,255,10)"))
        if self._answer_slot is not None:
            self._answer_slot.set_state(grade if grade in {"correct", "partial", "wrong"} else "submitted")
        self._last_feedback_html = _exercise_feedback_source_html(
            label=label,
            color=color,
            feedback=feedback,
            expected=expected,
            explanation=explanation,
        )
        self._feedback_view.setHtml(self._last_feedback_html)
        self._feedback_view.setVisible(False)
        self._last_grade_payload = (grade, feedback, expected, explanation)
        self._render_execution_trace(grade, feedback, expected, explanation)

    def show_grading_failure(self, message: str) -> None:
        """Restore the answer controls when the model failed to grade."""
        self._answered = False
        self._grade = ""
        answer_available = bool(
            (self._answer_input is not None and self._answer_input.text().strip())
            or any(option.isChecked() for option in self._mcq_buttons)
        )
        if self._answer_input is not None:
            self._answer_input.setEnabled(True)
            self._answer_input.setFocus(Qt.FocusReason.OtherFocusReason)
        for option in self._mcq_buttons:
            option.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("重新判分" if answer_available else "提交验证")
        self._submit_btn.setAccessibleName(
            "重新提交当前答案判分" if answer_available else "提交例题答案"
        )
        gi = self._grade_indicator
        if gi is not None:
            gi.stop()
            gi.setParent(None)
            gi.deleteLater()
            self._grade_indicator = None
        self._grade_node.setText("待重试" if answer_available else "待作答")
        self._grade_node.setStyleSheet(self._status_node_qss(theme.DEBT_RISK))
        if self._answer_slot is not None:
            self._answer_slot.set_state("error" if answer_available else "idle")
        safe_message = html.escape((message or "判分模型暂时不可用，当前答案已经保留。").strip())
        self._last_feedback_html = (
            f"<div style='color:{theme.FG_DIM}; font-size:13px; line-height:1.55;'>"
            f"<b style='color:{theme.DEBT_RISK}; font-size:14px;'>判分暂未完成</b><br><br>"
            f"{safe_message}</div>"
        )
        self._execution_theatre.hide()
        self._feedback_view.setHtml(self._last_feedback_html)
        self._feedback_view.setVisible(True)

    def show_runtime_save_failure(self, message: str) -> None:
        """Keep the answer while requiring a fresh, durably recorded run."""
        self._runtime_persistence_failure_message = (
            message or "运行回执没有保存，请重新运行验证。"
        ).strip()
        self._runtime_token = ""
        self._runtime_receipt = None
        self._answered = False
        self._grade = ""
        if self._answer_input is not None:
            self._answer_input.setEnabled(True)
            self._answer_input.setFocus(Qt.FocusReason.OtherFocusReason)
        for option in self._mcq_buttons:
            option.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("重新运行验证")
        self._submit_btn.setAccessibleName("重新运行并保存当前答案验证")
        gi = self._grade_indicator
        if gi is not None:
            gi.stop()
            gi.setParent(None)
            gi.deleteLater()
            self._grade_indicator = None
        self._grade_node.setText("待重跑")
        self._grade_node.setStyleSheet(self._status_node_qss(theme.DEBT_RISK))
        if self._answer_slot is not None:
            self._answer_slot.set_state("error")
        safe_message = html.escape(
            self._runtime_persistence_failure_message
        )
        failure_title = (
            "运行准备未保存"
            if "尚未开始" in self._runtime_persistence_failure_message
            else "运行记录未保存"
        )
        self._last_feedback_html = (
            f"<div style='color:{theme.FG_DIM}; font-size:13px; line-height:1.55;'>"
            f"<b style='color:{theme.DEBT_RISK}; font-size:14px;'>"
            f"{failure_title}</b><br><br>"
            f"{safe_message}</div>"
        )
        self._execution_theatre.hide()
        self._feedback_view.setHtml(self._last_feedback_html)
        self._feedback_view.setVisible(True)

    def prepare_runtime_attempt(self) -> None:
        self._runtime_persistence_failure_message = ""
        self._runtime_receipt = None

    def runtime_persistence_failed(self) -> bool:
        return bool(self._runtime_persistence_failure_message)

    def set_continue_label(self, text: str) -> None:
        if self._grade != "correct":
            return
        label = (text or "继续").strip()
        self._submit_btn.setText(label)
        self._submit_btn.setAccessibleName(label)


class _CheckpointSourcePort(QFrame):
    """Small source-port for a lesson checkpoint."""

    def __init__(self, number: int, parent=None):
        super().__init__(parent)
        self._number = number
        self._state = "future"
        self.setFixedSize(28, 34)
        self.setAccessibleName(f"复盘检查点端口 {number:02d}")
        self.setAccessibleDescription("复盘节点的检查点端口")
        self.setStyleSheet("background: transparent;")

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def _tone(self) -> str:
        return {
            "done": theme.FG,
            "active": theme.ACCENT,
            "future": theme.ACCENT_LILAC,
        }.get(self._state, theme.FG_FAINT)

    def uses_source_port(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        tone = self._tone()
        active = self._state == "active"
        done = self._state == "done"
        point_tone = QColor(theme.ACCENT if active else theme.FG if done else theme.FG_FAINT)
        point_tone.setAlpha(196 if active else 158 if done else 66)
        size = 5.0 if active else 3.8
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(point_tone)
        painter.drawRect(QRectF(rect.center().x() - size / 2, rect.top() + 5, size, size))

        node_text = f"{self._number:02d}"
        node_size = _pixel_text_size(node_text, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.center().x() - node_size.width() / 2, rect.bottom() - node_size.height() - 3),
            node_text,
            scale=1,
            color=QColor(tone if active or done else theme.FG_DIM),
        )
        painter.end()


class _CheckpointNode(QPushButton):
    """One keyboard-accessible checkpoint in the lesson mission rail."""

    def __init__(self, number: int, title: str, detail: str, parent=None):
        super().__init__(parent)
        self._state = "future"
        self._tone_color = theme.FG_FAINT
        self.setObjectName("CheckpointNode")
        self.setMinimumSize(164, 58)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAccessibleName(f"复盘检查点 {number:02d}: {title}")
        self.setAccessibleDescription(detail)
        self.setStyleSheet("QPushButton#CheckpointNode { background: transparent; border: none; }")

        self._port = _CheckpointSourcePort(number)

        self._title = QLabel(title)
        apply_pixel_title(self._title, 12)
        self._detail = QLabel(detail)
        self._detail.setStyleSheet("background: transparent;")

        root = QHBoxLayout(self)
        root.setContentsMargins(9, 8, 11, 8)
        root.setSpacing(9)
        root.addWidget(self._port, 0, Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        copy.addWidget(self._title)
        copy.addWidget(self._detail)
        root.addLayout(copy)

    def set_state(self, state: str) -> None:
        self._state = state
        self._tone_color = {
            "done": theme.FG,
            "active": theme.FG,
            "future": theme.FG_FAINT,
        }.get(state, theme.FG_FAINT)
        title_color = theme.FG if state in {"active", "done"} else theme.FG_DIM
        detail_color = theme.FG_DIM if state == "active" else theme.FG_FAINT
        self._port.set_state(state)
        self._title.setStyleSheet(
            f"color: {title_color}; background: transparent;"
        )
        self._detail.setStyleSheet(
            f"color: {detail_color}; background: transparent; font-size: 10px;"
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._state == "active"
        engaged = self.underMouse() or self.hasFocus()

        if active or engaged:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(140, 183, 210, 14 if engaged else 10))
            wash.setColorAt(1.0, QColor(140, 183, 210, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(rect)

        if engaged:
            painter.setPen(QPen(QColor(174, 231, 255, 42), 0.7))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(
                QPointF(rect.left() + 9, rect.bottom() - 0.5),
                QPointF(rect.right() - 9, rect.bottom() - 0.5),
            )

        painter.end()


class _StepperProgressAperture(QFrame):
    """Breathing source aperture for the current lesson checkpoint progress."""

    def __init__(self, total: int, parent=None):
        super().__init__(parent)
        self._total = max(1, int(total or 1))
        self._current = 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(_LESSON_AMBIENT_INTERVAL_MS)
        self._timer.timeout.connect(self._advance)
        self.setFixedSize(118, 48)
        self.setAccessibleName("复盘进度")
        self._sync_accessibility()
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_breathing_progress_aperture(self) -> bool:
        return True

    def uses_micro_field_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_step(self, index: int) -> None:
        self._current = max(0, min(int(index or 0), self._total - 1))
        self._sync_accessibility()
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.107)

    def _sync_accessibility(self) -> None:
        self.setAccessibleDescription(f"复盘进度 {self._current + 1}/{self._total}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        progress = (self._current + 1) / self._total
        breath = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        base = QColor(theme.BG_PANEL)
        base.setAlpha(214)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawRect(rect)

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 3 + int(breath * 2)))
        field.setColorAt(0.44, QColor(174, 231, 255, 2 + int(breath * 2)))
        field.setColorAt(1.0, QColor(0, 0, 0, 54))
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            self._phase + progress * 0.13,
            tone="#D6E8EE",
            intensity=0.20 + breath * 0.10,
            upper_bias=0.34,
        )

        _paint_signal_specks(
            painter,
            rect.adjusted(10.0, 8.0, -10.0, -8.0),
            phase=(self._phase * 0.52 + progress * 0.17) % 1.0,
            alpha=4 + int(breath * 4),
            density=5,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(12.0, 8.0, -12.0, -9.0),
            self._phase + progress * 0.19,
            density=7,
            tone="#D6E8EE",
            signal_alpha=7 + int(breath * 6),
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                rect.right() - 27.0,
                rect.center().y() - 5.0,
                18.0,
                13.0,
            ),
            self._phase + progress * 0.31,
            tone="#F6F8FA",
            alpha=5 + int(breath * 5),
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 34.0, rect.top() + 11.0, 17.0, 14.0),
            self._phase + progress * 0.23,
            tone="#D6E8EE",
            alpha=5 + int(breath * 5),
        )

        _paint_corner_frame(
            painter,
            rect,
            alpha=18 + int(breath * 18),
            corner=8.0,
        )

        top_span = rect.adjusted(7.0, 6.0, -7.0, -7.0)
        active_w = max(4.0, top_span.width() * progress)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(246, 248, 250, 10))
        painter.drawRect(QRectF(top_span.left(), top_span.top(), top_span.width(), 1.0))
        painter.setBrush(QColor(246, 248, 250, 48 + int(breath * 20)))
        painter.drawRect(QRectF(top_span.left(), top_span.top(), active_w, 1.2))

        side_h = max(2.0, (top_span.height() - 8.0) * max(0.0, progress - 0.34) / 0.66)
        painter.setBrush(QColor(174, 231, 255, 18 + int(breath * 14)))
        painter.drawRect(QRectF(top_span.right() - 1.0, top_span.top(), 1.0, side_h))
        painter.setBrush(QColor(246, 248, 250, 10 + int(breath * 10)))
        painter.drawRect(QRectF(top_span.left(), top_span.bottom() - 1.0, top_span.width() * min(1.0, progress * 1.12), 1.0))

        packet_x = top_span.left() + active_w * (0.18 + 0.64 * breath)
        _paint_signal_pixel(
            painter,
            QPointF(packet_x, top_span.top() + 0.6),
            1.8,
            QColor(246, 248, 250, 82),
        )

        label = f"{self._current + 1:02d}/{self._total:02d}"
        label_size = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.center().x() - label_size.width() / 2, rect.center().y() - label_size.height() / 2 + 1),
            label,
            scale=1,
            color=QColor(246, 248, 250, 142),
        )
        painter.end()


class _StepperBar(QFrame):
    """Actionable lesson rail with one clear next-stage command."""

    stage_requested = Signal(int)

    STEPS = [
        ("理解", "读复盘和证据"),
        ("验证", "理解 + 迁移"),
        ("归档", "写回项目记忆"),
    ]

    CAPTIONS = [
        "当前：阅读本节讲解 · 完成后选择“验证”",
        "当前检查点: 先确认理解，再完成迁移",
        "当前检查点: 归档当前复盘节点",
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current = 0
        self.setAccessibleName("复盘节点检查点")
        self.setStyleSheet("_StepperBar { background: transparent; border: none; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 7)
        root.setSpacing(7)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self._nodes: list[_CheckpointNode] = []
        self._connectors: list[QFrame] = []
        for i, (title, detail) in enumerate(self.STEPS):
            if i > 0:
                connector = QFrame()
                connector.setFixedHeight(1)
                connector.setMinimumWidth(18)
                row.addWidget(connector, 1)
                self._connectors.append(connector)
            node = _CheckpointNode(i + 1, title, detail)
            node.clicked.connect(lambda _checked=False, index=i: self.stage_requested.emit(index))
            row.addWidget(node, 0)
            self._nodes.append(node)
        row.addStretch(1)
        self._progress = _StepperProgressAperture(len(self.STEPS))
        self._progress.hide()
        root.addLayout(row)

        self._caption = QLabel("")
        self._caption.setMinimumHeight(16)
        self._caption.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "font-size: 12px; padding-left: 2px; padding-top: 1px;"
        )
        root.addWidget(self._caption)
        self._apply_active(0)

    def _apply_active(self, idx: int) -> None:
        self._current = max(0, min(idx, len(self._nodes) - 1))
        for i, node in enumerate(self._nodes):
            if i < self._current:
                node.set_state("done")
            elif i == self._current:
                node.set_state("active")
            else:
                node.set_state("future")
            node.setEnabled(i < 2 or self._current >= 2)
            node.setToolTip(
                self.STEPS[i][1]
                if node.isEnabled()
                else "完成理解与迁移检查后解锁归档"
            )
        for i, connector in enumerate(self._connectors):
            done = i < self._current
            fill = (
                "qlineargradient("
                f"x1:0,y1:0,x2:1,y2:0,stop:0 {theme.STATUS_MASTERED}, stop:1 {theme.ACCENT})"
                if done
                else "rgba(255,255,255,24)"
            )
            connector.setStyleSheet(
                f"background: {fill}; border: none;"
            )
        self._progress.set_step(self._current)
        self._caption.setText(self.CAPTIONS[self._current])
        self.setAccessibleDescription(self.CAPTIONS[self._current])

    def set_step(self, idx: int) -> None:
        self._apply_active(idx)


class _LessonSignalMap(QFrame):
    """Static lesson relationship map for loading and cockpit states."""

    _LABELS = {
        "path": "路径",
        "concept": "概念",
        "test": "验证",
        "arch": "归档",
        "dep": "依赖",
    }

    def __init__(self, scores: dict[str, int], *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._scores = dict(scores or {})
        self._compact = compact
        self._phase = 0.0
        self.setMinimumSize(340 if not compact else 214, 172 if not compact else 116)
        self.setAccessibleName("复盘节点关系图")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_grazing(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_dimensional_source_motion(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def sizeHint(self) -> QSize:
        return QSize(386 if not self._compact else 224, 196 if not self._compact else 116)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        self._paint_black_field_grazing(painter, rect, phase=0.0)

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 14, rect.top() + 10),
            "PROGRESS",
            scale=1,
            color=QColor(255, 255, 255, 52),
        )

        vector = f"{sum(max(1, min(5, int(self._scores.get(key, 2) or 2))) for key in self._LABELS):02d}/25"
        vector_size = _pixel_text_size(vector, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - vector_size.width() - 14, rect.top() + 10),
            vector,
            scale=1,
            color=QColor(255, 255, 255, 42),
        )

        inner = rect.adjusted(24, 34, -24, -18)
        center = QPointF(inner.center().x(), inner.center().y() + 1)
        radius = min(inner.width() * (0.17 if not self._compact else 0.13), inner.height() * 0.38)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for y_ratio, strength in ((0.26, 0.46), (0.50, 0.74), (0.74, 0.38)):
            y = inner.top() + inner.height() * y_ratio
            lane = QLinearGradient(QPointF(inner.left(), y), QPointF(inner.right(), y))
            lane.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane.setColorAt(0.22, QColor(255, 255, 255, int(3 + strength * 7)))
            lane.setColorAt(0.52, QColor(255, 255, 255, int(5 + strength * 10)))
            lane.setColorAt(0.84, QColor(174, 231, 255, int(2 + strength * 5)))
            lane.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lane), 0.42))
            painter.drawLine(QPointF(inner.left(), y), QPointF(inner.right(), y))

        source_field = QRectF(center.x() - radius * 1.56, center.y() - radius * 0.94, radius * 3.12, radius * 1.88)
        field_brush = QLinearGradient(source_field.topLeft(), source_field.bottomRight())
        field_brush.setColorAt(0.0, QColor(255, 255, 255, 4))
        field_brush.setColorAt(0.52, QColor(174, 231, 255, 2))
        field_brush.setColorAt(1.0, QColor(0, 0, 0, 14))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_brush))
        painter.drawRect(source_field.adjusted(-4, -3, 4, 3))

        core = QRectF(center.x() - radius, center.y() - radius * 0.76, radius * 2, radius * 1.52)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.52))
        painter.drawRect(core)
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.42))
        painter.drawRect(core.adjusted(radius * 0.28, radius * 0.22, -radius * 0.28, -radius * 0.22))
        painter.drawLine(QPointF(center.x() - radius * 1.28, center.y()), QPointF(center.x() + radius * 1.28, center.y()))

        code = "AGENT" if not self._compact else "PATH"
        code_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(center.x() - code_size.width() / 2, center.y() - code_size.height() / 2 - 1),
            code,
            scale=1,
            color=QColor(255, 255, 255, 150),
        )

        node_slots = (
            ("path", QPointF(center.x(), inner.top() + inner.height() * 0.16), "PATH"),
            ("concept", QPointF(inner.right() - inner.width() * 0.16, inner.top() + inner.height() * 0.36), "CON"),
            ("test", QPointF(inner.right() - inner.width() * 0.18, inner.top() + inner.height() * 0.70), "TST"),
            ("arch", QPointF(inner.left() + inner.width() * 0.18, inner.top() + inner.height() * 0.70), "ARC"),
            ("dep", QPointF(inner.left() + inner.width() * 0.16, inner.top() + inner.height() * 0.36), "DEP"),
        )
        for key, point, code_label in node_slots:
            score = max(1, min(5, int(self._scores.get(key, 2) or 2)))
            active = score >= 4
            node_radius = 3.2 + score * 0.32
            lane = QLinearGradient(center, point)
            lane.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane.setColorAt(0.50, QColor(255, 255, 255, 5 + score * 2))
            lane.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lane), 0.40))
            painter.drawLine(center, point)
            _paint_source_port(painter, point, node_radius * 2.1, theme.FG, active=active)
            _paint_signal_pixel(
                painter,
                point,
                2.4,
                QColor(255, 255, 255, 66 if active else 36),
            )

            painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            label_y = point.y() + node_radius + 3
            painter.drawText(QRectF(point.x() - 26, label_y, 52, 12), Qt.AlignmentFlag.AlignCenter, f"{score}/5")
            painter.setPen(QColor(theme.FG_FAINT))
            _draw_pixel_text(
                painter,
                QPointF(point.x() - _pixel_text_size(code_label, 1).width() / 2, label_y + 13),
                code_label,
                scale=1,
                color=QColor(255, 255, 255, 34),
            )

        painter.setFont(_mono_font(7))
        painter.setPen(QColor(theme.FG_FAINT))
        label_text = " / ".join(self._LABELS.get(key, key) for key in ("path", "concept", "test"))
        painter.drawText(QRectF(center.x() - 78, center.y() + 11, 156, 14), Qt.AlignmentFlag.AlignCenter, label_text)
        painter.end()

    def _paint_black_field_grazing(self, painter: QPainter, rect: QRectF, *, phase: float = 0.0) -> None:
        score_total = sum(max(1, min(5, int(self._scores.get(key, 2) or 2))) for key in self._LABELS)
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            phase + (score_total % 7) * 0.031,
            tone="#D6E8EE",
            intensity=0.26 if not self._compact else 0.18,
            upper_bias=0.26 if not self._compact else 0.32,
        )
        wash = QLinearGradient(rect.topLeft(), QPointF(rect.right(), rect.top() + rect.height() * 0.42))
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.36, QColor(255, 255, 255, 4))
        wash.setColorAt(0.62, QColor(255, 255, 255, 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(2, 2, -2, -2))

        falloff = QLinearGradient(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
        falloff.setColorAt(0.0, QColor(0, 0, 0, 0))
        falloff.setColorAt(0.58, QColor(0, 0, 0, 58))
        falloff.setColorAt(1.0, QColor(0, 0, 0, 148))
        painter.setBrush(QBrush(falloff))
        painter.drawRect(rect)

        grain_phase = int(score_total)
        signal_phase = int((phase % 1.0) * 80)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(rect.top()) + 10, int(rect.bottom()) - 8, 13):
            for x in range(int(rect.left()) + 10, int(rect.right()) - 8, 17):
                checksum = (x * 11 + y * 19 + grain_phase * 5 + signal_phase) % 73
                if checksum in {0, 11}:
                    painter.setBrush(QColor(255, 255, 255, 4 + checksum // 14))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))


class _LessonSourceNode(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        color = theme.FG if tone == "accent" else theme.FG_DIM
        self.setAccessibleName(f"复盘源节点: {text}")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(24)
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: transparent; "
            "border: none; padding: 3px 0; "
            f"font-size: 11px; }}"
        )

    def uses_source_ports(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False


class _CockpitTile(QFrame):
    def __init__(self, title: str, body: str, *, tone: str = "accent", parent=None):
        super().__init__(parent)
        self.setObjectName("CockpitTile")
        color = theme.FG if tone == "accent" else theme.FG_DIM
        self.setStyleSheet(
            "QFrame#CockpitTile { background: transparent; border: none; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 3, 0, 3)
        v.setSpacing(5)
        title_label = QLabel(title)
        title_label.setStyleSheet(
            f"color: {color}; font-size: 11px; font-weight: 650; "
            "background: transparent; border: none; padding: 3px 0;"
        )
        v.addWidget(title_label)
        body_label = QLabel(body)
        body_label.setWordWrap(True)
        body_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; line-height: 145%; "
            f"background: transparent;"
        )
        v.addWidget(body_label)


class _LessonCockpit(_SourceFieldFrame):
    stage_requested = Signal(int)

    def __init__(self, spec: LessonSpec, detail: LessonDetail, exercise_count: int,
                 language: str = "Python", parent=None,
                 checkpoint_roles: list[str] | None = None):
        super().__init__(parent, fill_alpha=4, frame_alpha=12, signal_alpha=14, corner=16.0)
        self.setObjectName("LessonCockpit")
        self.setAccessibleName("复盘节点主内容")
        self.setMinimumHeight(306)
        self.setStyleSheet(
            "QFrame#LessonCockpit { background: transparent; border: none; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 28, 32, 30)
        root.setSpacing(18)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(18)
        top.addWidget(_PixelLabel("DEBRIEF ROUTE", scale=1, color=theme.FG_FAINT), 0)
        language_name = profile_for_language(language).name
        part_name = {
            1: f"{language_name} 入门",
            2: "项目代码" if language_name == "Python" else f"项目 {language_name}",
            3: "进阶概念",
            4: "综合复盘",
        }.get(spec.part, f"Part {spec.part}")
        self._part_node = _LessonSourceNode(f"Part {spec.part} · {part_name}", tone="accent")
        self._duration_node = _LessonSourceNode(f"{spec.estimated_minutes} 分钟", tone="neutral")
        roles = set(checkpoint_roles or [])
        action_label = (
            "理解 + 迁移"
            if {"understanding", "transfer"}.issubset(roles)
            else f"{exercise_count or 1} 个完成动作"
        )
        self._action_node = _LessonSourceNode(action_label, tone="amber")
        top.addWidget(self._part_node)
        top.addWidget(self._duration_node)
        top.addWidget(self._action_node)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel(spec.title)
        self._title.setWordWrap(True)
        apply_pixel_title(self._title, 27, accent_light=True)
        root.addWidget(self._title)
        subtitle_row = QHBoxLayout()
        subtitle_row.setContentsMargins(0, 0, 0, 0)
        subtitle_row.setSpacing(20)
        self._subtitle = QLabel("把项目代码、AI 痕迹和练习验证接成一条可回看的复盘路线。")
        self._subtitle.setWordWrap(True)
        self._subtitle.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 14px; line-height: 155%; "
            "background: transparent;"
        )
        subtitle_row.addWidget(self._subtitle, 1)
        self._primary_button = _LessonCommandButton("从头学习", mode="start")
        self._primary_button.setAccessibleName("从课程讲解与项目证据开始")
        self._primary_button.setProperty("lessonStage", 0)
        self._primary_button.clicked.connect(self._request_primary_stage)
        subtitle_row.addWidget(self._primary_button, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(subtitle_row)

        refs = detail.user_code_refs or spec.user_code_refs
        ref_text = refs[0].file if refs else "待补代码证据"
        concepts = ", ".join(spec.concept_refs[:5]) if spec.concept_refs else "本节关联代码和上下文"
        console = QHBoxLayout()
        console.setContentsMargins(0, 0, 0, 0)
        console.setSpacing(28)
        console.addWidget(_CockpitTile("复盘重点", concepts, tone="mint"), 1)
        console.addWidget(_CockpitTile("入口线索", ref_text, tone="accent"), 1)
        console.addWidget(_CockpitTile("完成条件", "沿复盘路线回看证据，完成练习后归档。", tone="amber"), 1)
        root.addLayout(console)

    def _request_primary_stage(self) -> None:
        stage = int(self._primary_button.property("lessonStage") or 0)
        self.stage_requested.emit(max(0, min(stage, 2)))

    def set_stage(self, stage: int) -> None:
        current = max(0, min(int(stage), 2))
        button_text, accessible_name = {
            0: ("从头学习", "从课程讲解与项目证据开始"),
            1: ("继续当前检查", "回到当前尚未完成的检查点"),
            2: ("查看归档条件", "查看当前关卡的归档条件"),
        }[current]
        self._primary_button.setProperty("lessonStage", current)
        self._primary_button.setText(button_text)
        self._primary_button.setAccessibleName(accessible_name)

    def uses_source_ports(self) -> bool:
        return True

    def uses_pixel_title_language(self) -> bool:
        return bool(self._title.property("debriefPixelTitle"))

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_quiet_lesson_workspace(self) -> bool:
        return True

    def uses_code_memory_backdrop(self) -> bool:
        return False

    def uses_quiet_workspace_surface(self) -> bool:
        return True

    def uses_compact_route_map(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)


class _LessonTeachingGate(QFrame):
    """A quiet handoff from the completed explanation to its first check."""

    checkpoint_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LessonTeachingGate")
        self.setAccessibleName("课程讲解结束，准备进入理解检查")
        self.setStyleSheet(
            "QFrame#LessonTeachingGate { background: transparent; border: none; "
            "border-top: 1px solid rgba(255,255,255,18); }"
            "QLabel { background: transparent; border: none; }"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 18, 0, 4)
        root.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(4)
        self._title_label = QLabel("讲解结束，检查刚学到的判断")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 680;"
        )
        self._body_label = QLabel(
            "下面只检查这一关的新概念；答错会回到对应证据，不会丢失进度。"
        )
        self._body_label.setWordWrap(True)
        self._body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%;"
        )
        copy.addWidget(self._title_label)
        copy.addWidget(self._body_label)
        root.addLayout(copy, 1)

        self._start_button = _LessonCommandButton("开始理解检查", mode="start")
        self._start_button.setAccessibleName("完成课程讲解并进入理解检查")
        self._start_button.clicked.connect(self.checkpoint_requested.emit)
        root.addWidget(self._start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setAccessibleDescription(
            f"{self._title_label.text()}。{self._body_label.text()}"
        )

    def uses_unboxed_teaching_handoff(self) -> bool:
        return True

    def show_save_failure(self, message: str) -> None:
        self._title_label.setText("学习位置还没有保存")
        self._body_label.setText(message)
        self._start_button.setText("重试保存并继续")
        self._start_button.setAccessibleName("重试保存学习位置并进入理解检查")
        self.setAccessibleDescription(
            f"{self._title_label.text()}。{self._body_label.text()}"
        )


class _LessonTeachingDock(QFrame):
    """Keep the teaching-to-checkpoint handoff visible below long explanations."""

    checkpoint_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("LessonTeachingDock")
        self.setAccessibleName("继续到理解检查")
        self.setStyleSheet(
            f"QFrame#LessonTeachingDock {{ background: {theme.WORKSPACE_PANEL}; "
            "border: none; border-top: 1px solid rgba(255,255,255,18); }"
            "QLabel { background: transparent; border: none; }"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 10, 24, 10)
        root.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self._title_label = QLabel("本关讲解")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 680;"
        )
        self._body_label = QLabel(
            "阅读讲解后，继续到理解检查；答错不会丢失进度。"
        )
        self._body_label.setWordWrap(True)
        self._body_label.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self._body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px;"
        )
        copy.addWidget(self._title_label)
        copy.addWidget(self._body_label)
        root.addLayout(copy, 1)

        self._continue_button = _LessonCommandButton(
            "继续到理解检查",
            mode="start",
        )
        self._continue_button.setAccessibleName("完成课程讲解并进入理解检查")
        self._continue_button.clicked.connect(self.checkpoint_requested.emit)
        root.addWidget(
            self._continue_button,
            0,
            Qt.AlignmentFlag.AlignVCenter,
        )
        self.setAccessibleDescription(
            f"{self._title_label.text()}。{self._body_label.text()}"
        )

    def show_save_failure(self, message: str) -> None:
        self._title_label.setText("学习位置还没有保存")
        self._body_label.setText(message)
        self._continue_button.setText("重试保存并继续")
        self._continue_button.setAccessibleName(
            "重试保存学习位置并进入理解检查"
        )
        self.setAccessibleDescription(
            f"{self._title_label.text()}。{self._body_label.text()}"
        )


class _ArchiveReceiptSignal(QWidget):
    """Open motion cue for writing a completed lesson into project memory."""

    _NODES = ("证据", "项目记忆", "下一节点")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(64)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(190, 68)
        self.setMaximumHeight(72)
        self.setAccessibleName("复盘归档写回信号")
        self.setAccessibleDescription("证据、项目记忆、下一节点的写回路径")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(208, 70)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self.set_animation_phase(self._phase + 0.024)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_signal_nodes(self) -> bool:
        return True

    def _draw_node(self, painter: QPainter, point: QPointF, *, active: bool = False) -> None:
        size = 3.2 if active else 2.4
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(174, 231, 255, 176) if active else QColor(232, 238, 240, 88))
        painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        y = rect.center().y() - 4
        left = QPointF(rect.left() + rect.width() * 0.17, y)
        mid = QPointF(rect.center().x(), y)
        right = QPointF(rect.right() - rect.width() * 0.17, y)
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.62))
        painter.drawLine(left, right)

        pulse_t = self._phase
        pulse_x = left.x() + (right.x() - left.x()) * pulse_t
        pulse_y = y
        trail_t = max(0.0, pulse_t - 0.16)
        trail_x = left.x() + (right.x() - left.x()) * trail_t
        trail_y = y
        painter.setPen(QPen(QColor(174, 231, 255, 38), 0.66))
        painter.drawLine(QPointF(trail_x, trail_y), QPointF(pulse_x, pulse_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(174, 231, 255, 112))
        painter.drawRect(QRectF(pulse_x - 1.0, pulse_y - 1.0, 2.0, 2.0))

        for label, point, active in (
            (self._NODES[0], left, False),
            (self._NODES[1], mid, True),
            (self._NODES[2], right, False),
        ):
            self._draw_node(painter, point, active=active)
            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 16, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _ArchiveReceiptField(QFrame):
    def __init__(self, parent=None, *, next_label: str = "下一节点准备中"):
        super().__init__(parent)
        self.setObjectName("ArchiveReceiptField")
        self.setAccessibleName("复盘归档结果")
        self.setAccessibleDescription(f"知识路径已写入项目记忆，{next_label}")
        self.setMinimumHeight(104)
        self.setMaximumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#ArchiveReceiptField { background: transparent; border: none; }"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(15, 12, 15, 12)
        row.setSpacing(14)

        self._signal = _ArchiveReceiptSignal()
        row.addWidget(self._signal, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(5)
        self._status_label = QLabel("知识路径已写回")
        self._status_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 760; "
            "background: transparent;"
        )
        copy.addWidget(self._status_label)
        self._body_label = QLabel("当前节点的代码证据、练习验证和复盘结论已经进入项目记忆。")
        self._body_label.setWordWrap(True)
        self._body_label.setStyleSheet(f"color: {theme.FG}; font-size: 12px; background: transparent;")
        copy.addWidget(self._body_label)
        row.addLayout(copy, 1)

        self._next_label = QLabel(next_label)
        self._next_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._next_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,22); "
            "border-bottom: 1px solid rgba(174,231,255,10); "
            "padding: 6px 10px; font-size: 11px; font-weight: 700;"
        )
        row.addWidget(self._next_label, 0, Qt.AlignmentFlag.AlignVCenter)

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_signal_path(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)


class _LessonArchivePath(QWidget):
    """Quiet lesson closure path for the bottom action dock."""

    _NODES = ("证据", "验证", "归档")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(184, 44)
        self.setMaximumHeight(46)
        self.setAccessibleName("复盘归档路径信号")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(196, 44)

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_signal_nodes(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)

        left = rect.left() + 16
        right = rect.right() - 16
        y = rect.center().y() - 3
        width = max(1.0, right - left)
        points = [QPointF(left + width * i / 2, y) for i in range(3)]

        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.56))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(174, 231, 255, 26), 0.62))
        painter.drawLine(QPointF(points[1].x(), y), QPointF(right, y))

        for index, (label, point) in enumerate(zip(self._NODES, points)):
            active = index == len(self._NODES) - 1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(174, 231, 255, 176) if active else QColor(232, 238, 240, 88))
            size = 3.2 if active else 2.4
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(QRectF(point.x() - 24, rect.bottom() - 10, 48, 11), Qt.AlignmentFlag.AlignCenter, label)
        painter.end()


class _LessonActionDock(_SourceFieldFrame):
    """Bottom lesson actions with a quiet closure signal."""

    ask_requested = Signal()
    complete_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, fill_alpha=6, frame_alpha=15, signal_alpha=20, corner=14.0)
        self.setObjectName("LessonActionDock")
        self.setAccessibleName("复盘操作栏")
        self.setStyleSheet(
            "QFrame#LessonActionDock { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(14)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        title = QLabel("节点收束")
        apply_pixel_title(title, 13)
        self._detail = QLabel("完成检查点后，才能把这条知识路径写回项目记忆。")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        copy.addWidget(title)
        copy.addWidget(self._detail)
        top.addLayout(copy, 1)

        self._path = _LessonArchivePath()
        top.addWidget(self._path, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(10)
        actions.addStretch(1)

        self._ask_btn = _LessonCommandButton("继续复盘", mode="ask")
        self._ask_btn.setAccessibleName("继续复盘当前节点证据")
        self._ask_btn.clicked.connect(self.ask_requested.emit)
        actions.addWidget(self._ask_btn)

        self._next_btn = _LessonCommandButton("归档并继续", mode="archive")
        self._next_btn.setAccessibleName("归档当前节点并继续下一节点")
        self._next_btn.clicked.connect(self.complete_requested.emit)
        actions.addWidget(self._next_btn)
        root.addLayout(actions)
        self._archived = False
        self.set_checkpoint_progress(0, 0)

    def set_checkpoint_progress(self, resolved: int, total: int) -> None:
        if self._archived:
            return
        total_count = max(0, int(total))
        resolved_count = max(0, min(total_count, int(resolved)))
        pending = total_count - resolved_count
        if total_count == 0:
            self._detail.setText("当前关卡缺少可验证练习，需要重新生成后才能归档。")
            self._next_btn.setText("等待练习")
            self._next_btn.setAccessibleName("当前关卡缺少练习，归档暂不可用")
            self._next_btn.setEnabled(False)
        elif pending:
            self._detail.setText(
                f"检查点 {resolved_count}/{total_count} · 再验证 {pending} 个即可解锁下一关。"
            )
            self._next_btn.setText(f"待验证 {pending} 项")
            self._next_btn.setAccessibleName(f"还有 {pending} 个检查点未验证，归档暂不可用")
            self._next_btn.setEnabled(False)
        else:
            self._detail.setText(f"检查点 {total_count}/{total_count} · 已满足归档条件。")
            self._next_btn.setText("归档并继续")
            self._next_btn.setAccessibleName("归档当前节点并继续下一节点")
            self._next_btn.setEnabled(True)
        self.setAccessibleDescription(self._detail.text())

    def set_archived(self, *, course_complete: bool, has_next: bool) -> None:
        self._archived = True
        if course_complete:
            detail = "当前节点已归档 · 整套课程已经完成。"
            button_text = "课程已完成"
            accessible_name = "整套课程已完成，当前节点已经归档"
        elif has_next:
            detail = "当前节点已归档 · 下一节点已经解锁。"
            button_text = "已归档"
            accessible_name = "当前节点已归档，下一节点已经解锁"
        else:
            detail = "当前节点已归档 · 可返回课程地图。"
            button_text = "已归档"
            accessible_name = "当前节点已归档，可返回课程地图"
        self._detail.setText(detail)
        self._next_btn.setText(button_text)
        self._next_btn.setAccessibleName(accessible_name)
        self._next_btn.setEnabled(False)
        self.setAccessibleDescription(detail)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self.hasFocus()

        if engaged:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0))
            painter.drawRect(rect.adjusted(0.0, 0.5, -0.0, -0.5))

        painter.end()


class _LessonAssistPath(QWidget):
    """Quiet stuck-state handoff path with open signal coordinates."""

    _NODES = ("卡点", "思路", "复盘")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(176, 44)
        self.setMaximumHeight(46)
        self.setAccessibleName("卡点求助路径信号")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(188, 44)

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_signal_nodes(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)

        left = rect.left() + 15
        right = rect.right() - 15
        y = rect.center().y() - 3
        width = max(1.0, right - left)
        points = [QPointF(left + width * i / 2, y) for i in range(3)]

        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.56))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(174, 231, 255, 26), 0.62))
        painter.drawLine(QPointF(points[1].x(), y), QPointF(right, y))

        for index, (label, point) in enumerate(zip(self._NODES, points)):
            active = index == len(self._NODES) - 1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(174, 231, 255, 176) if active else QColor(232, 238, 240, 88))
            size = 3.2 if active else 2.4
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(QRectF(point.x() - 26, rect.bottom() - 10, 52, 11), Qt.AlignmentFlag.AlignCenter, label)
        painter.end()


class _LessonAssistField(_SourceFieldFrame):
    """Stuck-state field that decomposes one code-evidence bottleneck."""

    ask_requested = Signal()

    def __init__(self, message: str, parent=None):
        super().__init__(parent, fill_alpha=6, frame_alpha=15, signal_alpha=20, corner=0.0)
        self.setObjectName("retry_capped_field")
        self.setAccessibleName("卡点证据拆解")
        self.setStyleSheet(
            "QFrame#retry_capped_field { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(14)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(4)
        copy.addWidget(_PixelLabel("RETRY", scale=1, color=theme.FG_FAINT))
        self._title = QLabel("拆开这个卡点")
        apply_pixel_title(self._title, 13)
        self._body = QLabel("")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; line-height: 140%;")
        copy.addWidget(self._title)
        copy.addWidget(self._body)
        top.addLayout(copy, 1)

        self._path = _LessonAssistPath()
        top.addWidget(self._path, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addStretch(1)

        self._ask_btn = _LessonCommandButton("梳理证据", mode="assist")
        self._ask_btn.setAccessibleName("复盘卡住的题目与证据")
        self._ask_btn.clicked.connect(self.ask_requested.emit)
        actions.addWidget(self._ask_btn)
        root.addLayout(actions)
        self.set_message(message)

    def set_message(self, message: str) -> None:
        clean = (message or "这道题已经卡住，先拆开执行顺序和结果去向。").strip()
        self._body.setText(clean)
        self.setAccessibleDescription(clean)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self.hasFocus()

        if engaged:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0))
            painter.drawRect(rect.adjusted(0.0, 0.5, -0.0, -0.5))

        painter.setPen(QPen(QColor(255, 255, 255, 16 if engaged else 9), 0.66))
        painter.drawLine(QPointF(rect.left() + 12, rect.top() + 0.5), QPointF(rect.left() + 128, rect.top() + 0.5))
        painter.setPen(QPen(QColor(174, 231, 255, 11 if engaged else 5), 0.56))
        painter.drawLine(QPointF(rect.right() - 144, rect.top() + 0.5), QPointF(rect.right() - 12, rect.top() + 0.5))
        painter.setPen(QPen(QColor(255, 255, 255, 5 if engaged else 2), 0.52))
        painter.drawLine(QPointF(rect.left() + 28, rect.bottom() - 0.5), QPointF(rect.left() + 138, rect.bottom() - 0.5))

        painter.end()


class _LessonEmptySignal(QWidget):
    """Static intake path before a lesson is selected."""

    _STEPS = (
        ("项目", theme.FG_DIM),
        ("复盘", theme.FG),
        ("练习", theme.FG_DIM),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(76)
        self.setMaximumHeight(90)
        self.setAccessibleName("复盘路线接入信号")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        left = rect.left() + 34
        right = rect.right() - 34
        y = rect.center().y() - 5
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.58))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(174, 231, 255, 7), 0.52))
        painter.drawLine(points[0], points[1])

        for index, ((label, tone), point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            _paint_signal_pixel(
                painter,
                point,
                3.4 if active else 2.4,
                QColor(theme.ACCENT if active else tone),
            )

            font = QFont()
            font.setPointSize(9)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 20, 64, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _LessonEmptyPathField(_SourceFieldFrame):
    """Text-backed empty state for the curriculum lesson surface."""

    start_requested = Signal(str)

    def __init__(self, message: str, quest: CourseQuestBrief | None = None, parent=None):
        super().__init__(parent, fill_alpha=7, frame_alpha=18, signal_alpha=24, corner=0.0)
        self._quest = quest
        self.setMinimumHeight(400 if quest else 260)
        self.setObjectName("LessonEmptyPathField")
        self.setAccessibleName("课程关卡地图")
        self.setStyleSheet(
            "QFrame#LessonEmptyPathField { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        top.addWidget(_PixelLabel("COURSE", scale=1, color=theme.FG_FAINT), 0)
        status_text = f"当前关卡 {quest.position}/{quest.total}" if quest else "课程地图已就绪"
        self._status_node = QLabel(status_text)
        self._status_node.setAccessibleName("课程地图状态")
        self._status_node.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,18); "
            "border-bottom: 1px solid rgba(174,231,255,8); "
            "padding: 5px 9px; font-size: 12px; font-weight: 760;"
        )
        top.addWidget(self._status_node, 0)
        detail_text = (
            f"第 {quest.part} 部分  ·  第 {quest.position} 关"
            if quest else "项目记忆 -> 课程关卡 -> 练习验证"
        )
        self._detail = QLabel(detail_text)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel(quest.title if quest else "选择当前关卡开始学习")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 24px; font-weight: 680; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        root.addWidget(self._title)

        clean_message = (message or "").strip()
        if quest and clean_message:
            body = clean_message
        elif quest:
            evidence = f"{quest.evidence_count} 处项目证据" if quest.evidence_count else "当前项目上下文"
            body = f"从{evidence}出发，完成「{quest.micro_goal}」，通过验证后解锁下一关。"
        elif clean_message:
            stop = "" if clean_message.endswith(("。", "！", "？", ".", "!", "?")) else "。"
            body = (
                f"{clean_message}{stop}每一关会用项目代码讲清一个目标，"
                "并通过练习验证后解锁下一关。"
            )
        else:
            body = (
                "从左侧课程地图选择当前关卡。每一关会用项目代码讲清一个目标，"
                "并通过练习验证后解锁下一关。"
            )
        self._body = QLabel(body)
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 14px; line-height: 150%;")
        root.addWidget(self._body)

        self._signal = _LessonEmptySignal()
        root.addWidget(self._signal)

        rows = QHBoxLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        concepts = " / ".join(quest.concepts[:3]) if quest and quest.concepts else "由项目证据生成"
        rows_data = (
            (
                ("位置", f"第 {quest.position} / {quest.total} 关"),
                ("项目证据", f"{quest.evidence_count} 处" if quest.evidence_count else "生成中"),
                ("核心概念", concepts),
                ("预计", f"{quest.estimated_minutes} 分钟"),
            )
            if quest else
            (
                ("地图", "左侧课程关卡"),
                ("每关", "目标讲解 · 代码证据 · 练习验证"),
                ("下一步", "选择高亮关卡开始学习"),
            )
        )
        self._brief_values: dict[str, str] = {}
        for label, value in rows_data:
            self._brief_values[label] = value
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(2)
            key = QLabel(label)
            key.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; font-weight: 720;")
            val = QLabel(value)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {theme.FG}; font-size: 13px;")
            item.addWidget(key)
            item.addWidget(val)
            rows.addLayout(item, 1)
        root.addLayout(rows)
        if quest:
            outcome = QLabel(
                f"通关后  能用项目代码解释「{quest.title}」，并独立验证相关运行结果。"
            )
            outcome.setWordWrap(True)
            outcome.setStyleSheet(
                f"color: {theme.FG_DIM}; font-size: 14px; "
                "border-top: 1px solid rgba(255,255,255,10); padding-top: 12px;"
            )
            root.addWidget(outcome)
            root.addStretch(1)
            action = QHBoxLayout()
            action.setContentsMargins(0, 6, 0, 0)
            action.setSpacing(12)
            self._goal = QLabel(f"当前任务  {quest.micro_goal}")
            self._goal.setWordWrap(True)
            self._goal.setStyleSheet(
                f"color: {theme.FG}; font-size: 14px; font-weight: 650;"
            )
            action.addWidget(self._goal, 1)
            self._start_button = _LessonCommandButton(quest.action_label, mode="start")
            self._start_button.setAccessibleName(f"{quest.action_label}: {quest.title}")
            self._start_button.clicked.connect(
                lambda _checked=False, lesson_id=quest.lesson_id: self.start_requested.emit(lesson_id)
            )
            action.addWidget(self._start_button, 0)
            root.addLayout(action)
        metrics_description = "; ".join(
            f"{label}: {value}" for label, value in self._brief_values.items()
        )
        self.setAccessibleDescription(f"{self._body.text()}; {metrics_description}")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self.hasFocus()

        if engaged:
            field = QLinearGradient(QPointF(rect.left() + 18, rect.center().y()), QPointF(rect.right() - 18, rect.center().y()))
            field.setColorAt(0.0, QColor(255, 255, 255, 0))
            field.setColorAt(0.28, QColor(255, 255, 255, 6))
            field.setColorAt(0.62, QColor(174, 231, 255, 3))
            field.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(field))
            painter.drawRect(rect.adjusted(0.0, 0.5, -0.0, -0.5))

        painter.setPen(QPen(QColor(255, 255, 255, 16 if engaged else 9), 0.66))
        painter.drawLine(QPointF(rect.left() + 12, rect.top() + 0.5), QPointF(rect.left() + 136, rect.top() + 0.5))
        painter.setPen(QPen(QColor(174, 231, 255, 10 if engaged else 4), 0.54))
        painter.drawLine(QPointF(rect.right() - 150, rect.top() + 0.5), QPointF(rect.right() - 12, rect.top() + 0.5))
        painter.setPen(QPen(QColor(255, 255, 255, 5 if engaged else 2), 0.52))
        painter.drawLine(QPointF(rect.left() + 28, rect.bottom() - 0.5), QPointF(rect.left() + 150, rect.bottom() - 0.5))

        _paint_source_scan_spine(painter, rect, signal_alpha=16 if engaged else 8)
        painter.end()


class _LessonStatePanel(_SourceFieldFrame):
    """Loading/error state panel using the same black-field language."""

    def __init__(self, parent=None):
        super().__init__(parent, fill_alpha=6, frame_alpha=16, signal_alpha=22, corner=0.0)
        self.setObjectName("LessonStatePanel")
        self.setStyleSheet(
            "QFrame#LessonStatePanel { background: transparent; border: none; }"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        QFrame.paintEvent(self, event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._hovered or self.hasFocus()

        if engaged:
            field = QLinearGradient(QPointF(rect.left() + 18, rect.center().y()), QPointF(rect.right() - 18, rect.center().y()))
            field.setColorAt(0.0, QColor(255, 255, 255, 0))
            field.setColorAt(0.36, QColor(174, 231, 255, 3))
            field.setColorAt(0.70, QColor(255, 255, 255, 6))
            field.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(field))
            painter.drawRect(rect.adjusted(0.0, 0.5, -0.0, -0.5))

        painter.setPen(QPen(QColor(255, 255, 255, 16 if engaged else 9), 0.66))
        painter.drawLine(QPointF(rect.left() + 12, rect.top() + 0.5), QPointF(rect.left() + 146, rect.top() + 0.5))
        painter.setPen(QPen(QColor(174, 231, 255, 10 if engaged else 4), 0.54))
        painter.drawLine(QPointF(rect.right() - 156, rect.top() + 0.5), QPointF(rect.right() - 12, rect.top() + 0.5))
        painter.setPen(QPen(QColor(255, 255, 255, 5 if engaged else 2), 0.52))
        painter.drawLine(QPointF(rect.left() + 28, rect.bottom() - 0.5), QPointF(rect.left() + 156, rect.bottom() - 0.5))

        _paint_source_scan_spine(painter, rect, signal_alpha=16 if engaged else 8)
        painter.end()


class LessonPage(QWidget):
    """显示一个 lesson 的完整内容. 详情没有的时候显示 loading."""

    code_ref_clicked = Signal(str, int)  # file, line
    exercise_submitted = Signal(str, str)  # lesson_id, user_answer
    exercise_draft_changed = Signal(str, str)
    exercise_executed = Signal(str, str, str, int, int)
    exercise_runtime_started = Signal(str, str)
    exercise_runtime_recorded = Signal(str, str, str, str, int, int, str)
    exercise_runtime_invalidated = Signal(str, str)
    repair_retry_requested = Signal(str)
    lesson_completed = Signal(str)        # lesson_id
    teaching_completed = Signal(str)      # lesson_id
    ask_chat = Signal(str)                # lesson_id
    quest_started = Signal(str)           # course brief primary action
    # Step 2m: 段落级 inline review — emit 给 CurriculumView → main_window → curriculum_ctrl
    # 参数: lesson_title, lesson_content_md, paragraph_text, question, widget
    inline_review_submitted = Signal(str, str, str, str, object)
    state_action_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lesson_id = ""
        self._current_spec: LessonSpec | None = None
        self._current_detail: LessonDetail | None = None
        self._language_name = "Python"
        self._exercise_widget: PredictOutputWidget | None = None
        self._exercise_widgets: list[PredictOutputWidget] = []
        self._retired_exercise_widgets: set[PredictOutputWidget] = set()
        self._active_exercise_index: int | None = None
        self._stepper: _StepperBar | None = None
        self._shake_anims: list[QPropertyAnimation] = []  # 防 GC
        self._entry_anims: list[QPropertyAnimation] = []
        self._thinking_indicator: ThinkingIndicator | None = None
        self._archive_receipt_field: _ArchiveReceiptField | None = None
        self._action_dock: _LessonActionDock | None = None
        self._assist_field: _LessonAssistField | None = None
        self._empty_path_field: _LessonEmptyPathField | None = None
        self._state_action_button: _LessonCommandButton | None = None
        self._progression_feedback_widgets: dict[int, QWidget] = {}
        self._cockpit: _LessonCockpit | None = None
        self._paragraph_widgets: list[_ParagraphWidget] = []
        self._teaching_gate: _LessonTeachingGate | None = None
        self._teaching_dock: _LessonTeachingDock | None = None
        self._teaching_complete = False
        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 滚动容器
        self._scroll = QScrollArea()
        self._scroll.setAccessibleName("复盘内容滚动区")
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(_lesson_scroll_area_qss())
        self._scroll.verticalScrollBar().setStyleSheet(_lesson_source_scrollbar_qss())
        outer.addWidget(self._scroll, 1)

        # 滚动内的实际内容容器
        self._content = QWidget()
        self._content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._content.setStyleSheet("background: transparent;")
        self._content.setMaximumWidth(1100)
        self._scroll.setWidget(self._content)
        self._v = QVBoxLayout(self._content)
        self._v.setContentsMargins(24, 18, 24, 28)
        self._v.setSpacing(16)

        self._teaching_dock = _LessonTeachingDock()
        self._teaching_dock.checkpoint_requested.connect(
            self._open_first_checkpoint
        )
        self._teaching_dock.hide()
        outer.addWidget(self._teaching_dock, 0)

        # 默认显示 loading
        self.show_loading()

    def uses_source_scrollbar(self) -> bool:
        return True

    def uses_graphite_lesson_canvas(self) -> bool:
        return True

    def set_language(self, language: str) -> None:
        self._language_name = profile_for_language(language).name

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor(theme.WORKSPACE_SURFACE))
        base.setColorAt(0.46, QColor(theme.WORKSPACE_PANEL))
        base.setColorAt(1.0, QColor(theme.WORKSPACE_BG))
        painter.fillRect(rect, QBrush(base))

        painter.end()

    def _clear(self) -> None:
        if self._thinking_indicator is not None:
            try:
                if isValid(self._thinking_indicator):
                    self._thinking_indicator.stop()
            except RuntimeError:
                pass
        self._thinking_indicator = None
        for anim in self._entry_anims:
            anim.stop()
        self._entry_anims = []
        current_exercises = tuple(self._exercise_widgets)
        for widget in current_exercises:
            lesson_key = str(getattr(widget, "_runtime_lesson_key", "") or "")
            runtime_token = str(getattr(widget, "_runtime_token", "") or "")
            if lesson_key and runtime_token:
                self.exercise_runtime_invalidated.emit(lesson_key, runtime_token)
        self.request_stop()
        for widget in current_exercises:
            if widget.isRunning() or widget.has_pending_runtime():
                self._retire_exercise_widget(widget)
        while self._v.count():
            item = self._v.takeAt(0)
            self._dispose_layout_item(item)
        self._exercise_widget = None
        self._exercise_widgets = []
        self._active_exercise_index = None
        self._exercise_index = 0  # 当前判分回来时是第几道题
        self._stepper = None
        self._shake_anims = []
        self._archive_receipt_field = None
        self._action_dock = None
        self._assist_field = None
        self._empty_path_field = None
        self._state_action_button = None
        self._progression_feedback_widgets = {}
        self._cockpit = None
        self._paragraph_widgets = []
        self._teaching_gate = None
        if self._teaching_dock is not None:
            self._teaching_dock.hide()
        self._teaching_complete = False

    def isRunning(self) -> bool:  # noqa: N802 - shutdown protocol
        return any(widget.isRunning() for widget in self._runtime_widgets())

    def request_stop(self) -> None:
        for widget in self._runtime_widgets():
            widget._flush_draft_save()
            widget.request_stop()

    def wait(self, wait_ms: int) -> bool:
        deadline = time.monotonic() + max(0, int(wait_ms)) / 1000
        for widget in self._runtime_widgets():
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            if widget.isRunning() and not widget.wait(remaining):
                return False
        return True

    def _runtime_widgets(self) -> tuple[PredictOutputWidget, ...]:
        return tuple(dict.fromkeys((*self._exercise_widgets, *self._retired_exercise_widgets)))

    def _retire_exercise_widget(self, widget: PredictOutputWidget) -> None:
        if widget in self._retired_exercise_widgets:
            return
        self._retired_exercise_widgets.add(widget)
        widget.runtime_settled.connect(
            lambda retired=widget: self._release_retired_exercise_widget(retired)
        )

    def _release_retired_exercise_widget(self, widget: PredictOutputWidget) -> None:
        if widget not in self._retired_exercise_widgets or widget.isRunning():
            return
        self._retired_exercise_widgets.discard(widget)
        widget.hide()
        widget.setParent(None)
        widget.deleteLater()

    def _dispose_layout_item(self, item) -> None:
        widget = item.widget()
        if widget is not None:
            if widget in self._retired_exercise_widgets:
                widget.hide()
                return
            widget.setParent(None)
            widget.deleteLater()
            return
        layout = item.layout()
        if layout is None:
            return
        while layout.count():
            self._dispose_layout_item(layout.takeAt(0))
        layout.setParent(None)

    def show_loading(self, text: str | None = None, preset: str = "lesson_detail",
                     start_ts: float | None = None) -> None:
        """text=None 时用动画 indicator + preset 文案;
        text 给字符串则退回到静态 label (空状态/路过).

        start_ts: 若给了 (worker.start_ts), indicator 跨 widget 重建也能显示真实 elapsed.
        """
        self._clear()
        if text is None:
            indicator = ThinkingIndicator()
            indicator.start(preset, start_ts=start_ts)
            self._thinking_indicator = indicator
            self._v.addSpacing(10)
            self._v.addWidget(indicator, 0, Qt.AlignmentFlag.AlignHCenter)
        else:
            self._v.addWidget(self._state_panel("等待复盘路径", text, {
                "path": 4, "concept": 3, "test": 1, "arch": 2, "dep": 2,
            }))
        self._v.addStretch(1)

    def apply_generation_progress(self, event: dict | object) -> None:
        if isinstance(event, dict) and str(event.get("task") or "") == "retry":
            lesson_id = str(event.get("lesson_id") or "")
            if lesson_id and lesson_id != self._lesson_id:
                return
            index = self._active_exercise_index
            if index is not None and 0 <= index < len(self._exercise_widgets):
                self._exercise_widgets[index].apply_backend_progress(event)
                self._scroll.ensureWidgetVisible(self._exercise_widgets[index], 0, 28)
            return
        indicator = self._thinking_indicator
        if indicator is None:
            return
        try:
            if not isValid(indicator):
                self._thinking_indicator = None
                return
        except RuntimeError:
            self._thinking_indicator = None
            return
        indicator.apply_generation_progress(event)

    def show_retry_failure(self, message: str) -> None:
        index = self._active_exercise_index
        if index is None or not (0 <= index < len(self._exercise_widgets)):
            return
        self._exercise_widgets[index].show_repair_failure(message)
        self._scroll.ensureWidgetVisible(self._exercise_widgets[index], 0, 28)

    def show_grade_failure(self, lesson_key: str, message: str) -> None:
        if "#" in lesson_key:
            lesson_id, index_text = lesson_key.split("#", 1)
            try:
                index = int(index_text)
            except ValueError:
                index = 0
        else:
            lesson_id, index = lesson_key, 0
        if lesson_id != self._lesson_id or not (0 <= index < len(self._exercise_widgets)):
            return
        self._teaching_complete = True
        self._sync_checkpoint_surface()
        if self._stepper is not None:
            self._stepper.set_step(1)
        if self._cockpit is not None:
            self._cockpit.set_stage(1)
        self._exercise_widgets[index].show_grading_failure(message)
        self._focus_stage(1)

    def show_teaching_save_failure(self, lesson_id: str, message: str) -> None:
        if lesson_id != self._lesson_id:
            return
        self._teaching_complete = False
        if self._teaching_gate is not None:
            self._teaching_gate.show_save_failure(message)
        if self._teaching_dock is not None:
            self._teaching_dock.show_save_failure(message)
        if self._stepper is not None:
            self._stepper.set_step(0)
        if self._cockpit is not None:
            self._cockpit.set_stage(0)
        self._sync_checkpoint_surface()
        self._focus_stage(0)

    def show_runtime_save_failure(self, lesson_key: str, message: str) -> None:
        if "#" in lesson_key:
            lesson_id, index_text = lesson_key.split("#", 1)
            try:
                index = int(index_text)
            except ValueError:
                index = 0
        else:
            lesson_id, index = lesson_key, 0
        if lesson_id != self._lesson_id or not (0 <= index < len(self._exercise_widgets)):
            return
        self._exercise_widgets[index].show_runtime_save_failure(message)
        self._scroll.ensureWidgetVisible(self._exercise_widgets[index], 0, 28)

    def show_empty_state(
        self,
        text: str = "从左侧选择一个复盘节点",
        quest: CourseQuestBrief | None = None,
    ) -> None:
        self._clear()
        message = text or "从左侧选择一个复盘节点"
        self._empty_path_field = _LessonEmptyPathField(message, quest)
        self._empty_path_field.start_requested.connect(self.quest_started)
        self._v.addWidget(self._empty_path_field)
        self._v.addStretch(1)

    def show_error(
        self,
        text: str,
        *,
        title: str = "复盘路线中断",
        action_text: str | None = None,
    ) -> None:
        self._clear()
        self._v.addWidget(self._state_panel(title, text, {
            "path": 5, "concept": 2, "test": 3, "arch": 3, "dep": 4,
        }, risk=True, action_text=action_text))
        self._v.addStretch(1)

    def show_model_recovery(
        self,
        text: str,
        *,
        title: str,
        action_text: str,
    ) -> None:
        """Keep cached teaching content visible while model access is restored."""
        band = _SourceFieldFrame(
            fill_alpha=5,
            frame_alpha=15,
            signal_alpha=18,
            corner=0.0,
        )
        band.setAccessibleName(title)
        band.setAccessibleDescription(text)
        row = QHBoxLayout(band)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(5)
        copy.addWidget(_PixelLabel("MODEL / RECOVERY", scale=1, color=theme.FG_FAINT))
        title_label = QLabel(title)
        title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 700; "
            "background: transparent;"
        )
        copy.addWidget(title_label)
        body_label = QLabel(text)
        body_label.setWordWrap(True)
        body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%; "
            "background: transparent;"
        )
        copy.addWidget(body_label)
        row.addLayout(copy, 1)

        self._state_action_button = _LessonCommandButton(action_text, mode="start")
        self._state_action_button.setMinimumWidth(210)
        self._state_action_button.setAccessibleName(action_text)
        self._state_action_button.clicked.connect(self.state_action_requested.emit)
        row.addWidget(
            self._state_action_button,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        self._v.insertWidget(0, band)
        self._scroll.verticalScrollBar().setValue(0)

    def _state_panel(self, title: str, body: str, scores: dict[str, int], *,
                     risk: bool = False, action_text: str | None = None) -> QFrame:
        panel = _LessonStatePanel()
        panel.setAccessibleName(title)
        row = QHBoxLayout(panel)
        row.setContentsMargins(22, 18, 22, 18)
        row.setSpacing(20)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        eyebrow = _PixelLabel("LESSON", scale=1, color=theme.FG_FAINT)
        copy.addWidget(eyebrow)
        title_label = QLabel(title)
        title_label.setWordWrap(True)
        title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 750; "
            "background: transparent;"
        )
        copy.addWidget(title_label)
        body_label = QLabel(body)
        body_label.setWordWrap(True)
        body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 13px; line-height: 150%; "
            "background: transparent;"
        )
        copy.addWidget(body_label)
        if action_text:
            self._state_action_button = _LessonCommandButton(action_text, mode="start")
            if "API Key" in action_text:
                self._state_action_button.setMinimumWidth(210)
            self._state_action_button.setAccessibleName(action_text)
            self._state_action_button.clicked.connect(self.state_action_requested.emit)
            copy.addWidget(self._state_action_button, 0, Qt.AlignmentFlag.AlignLeft)
        copy.addStretch(1)
        row.addLayout(copy, 3)

        repair = _LessonSignalMap(scores, compact=False)
        repair.setAccessibleName(f"{title}复盘图谱")
        row.addWidget(repair, 4)
        return panel

    def show_lesson(
        self,
        spec: LessonSpec,
        detail: LessonDetail,
        *,
        teaching_complete: bool = False,
        course_complete: bool = False,
        has_next: bool = True,
    ) -> None:
        self._clear()
        self._lesson_id = spec.id
        self._current_spec = spec
        self._current_detail = detail

        ex_list = list(detail.exercises) if detail.exercises else (
            [detail.exercise] if detail.exercise else []
        )
        root_indices = [
            index for index, exercise in enumerate(ex_list)
            if getattr(exercise, "repair_for", None) is None
            and not getattr(exercise, "review", False)
        ]
        root_order = {exercise_index: order for order, exercise_index in enumerate(root_indices)}
        root_roles = [
            _checkpoint_role(ex_list[index], order, len(root_indices))
            for order, index in enumerate(root_indices)
        ]

        cockpit = _LessonCockpit(
            spec,
            detail,
            len(ex_list),
            self._language_name,
            checkpoint_roles=root_roles,
        )
        self._cockpit = cockpit
        cockpit.stage_requested.connect(self._focus_stage)
        self._v.addWidget(cockpit)
        self._fade_in(cockpit, duration_ms=260)

        # Step 2h.B: 3 步 stepper, 默认第 1 步「理解复盘」高亮
        self._stepper = _StepperBar()
        self._stepper.stage_requested.connect(self._focus_stage)
        self._v.addWidget(self._stepper)

        # 代码引用 (lesson 关联的项目实际代码位置)
        refs = detail.user_code_refs or spec.user_code_refs
        if refs:
            refs_title = QLabel("项目里的证据")
            apply_pixel_title(refs_title, 13)
            self._v.addWidget(refs_title)
            for r in refs[:5]:
                bar = _CodeRefBar(r.file, r.lines, getattr(r, "why_relevant", ""))
                bar.clicked.connect(self.code_ref_clicked)
                self._v.addWidget(bar)

        # 解释 markdown — Step 2m: 按 ## 拆段, 每段 _ParagraphWidget 带段落复盘按钮.
        # 旧版整块 QTextBrowser 渲染无法在段下挂 inline review widget, 这里换成 widget list.
        content_md = str(detail.content_md or "").strip()
        paragraphs = _split_md_into_paragraphs(content_md) if content_md else []
        for pmd in paragraphs:
            pw = _ParagraphWidget(pmd)
            pw.review_requested.connect(self._on_review_requested)
            self._v.addWidget(pw)
            self._paragraph_widgets.append(pw)

        attempted = any(
            str(getattr(exercise, "grade", "") or "").strip()
            or str(getattr(exercise, "user_answer", "") or "").strip()
            for exercise in ex_list
        )
        self._teaching_complete = (
            bool(teaching_complete)
            or not self._paragraph_widgets
            or attempted
        )
        if root_indices and self._paragraph_widgets:
            self._teaching_gate = _LessonTeachingGate()
            self._teaching_gate.checkpoint_requested.connect(
                self._open_first_checkpoint
            )
            self._v.addWidget(self._teaching_gate)

        # 例题
        # Step 2g: 支持多道例题 (exercises 数组), 兼容老的单题 (exercise)
        review_indices = [
            index for index, exercise in enumerate(ex_list)
            if getattr(exercise, "review", False)
            and getattr(exercise, "repair_for", None) is None
        ]
        review_order = {exercise_index: order for order, exercise_index in enumerate(review_indices)}
        for i, ex in enumerate(ex_list):
            base_title = _exercise_action_label(ex, spec)
            repair_for = getattr(ex, "repair_for", None)
            if getattr(ex, "review", False):
                review_number = review_order.get(i, 0) + 1
                eyebrow_text = f"REVIEW {review_number:02d} / {max(1, len(review_indices)):02d}"
                title_text = f"间隔复习：{base_title}"
            elif repair_for is None:
                checkpoint_number = root_order.get(i, i) + 1
                role = _checkpoint_role(ex, checkpoint_number - 1, len(root_indices))
                if role == "understanding":
                    eyebrow_text = f"UNDERSTAND {checkpoint_number:02d} / {max(1, len(root_indices)):02d}"
                    title_text = f"理解检查：{base_title}"
                elif role == "transfer":
                    eyebrow_text = f"TRANSFER {checkpoint_number:02d} / {max(1, len(root_indices)):02d}"
                    title_text = f"迁移检查：{base_title}"
                else:
                    eyebrow_text = f"PRACTICE {checkpoint_number:02d} / {max(1, len(root_indices)):02d}"
                    title_text = f"递进检查：{base_title}"
            else:
                checkpoint_number = root_order.get(int(repair_for), 0) + 1
                eyebrow_text = f"REPAIR {checkpoint_number:02d} / {max(1, len(root_indices)):02d}"
                title_text = f"修复：{base_title}"
            w = PredictOutputWidget(
                intro=ex.intro, code=ex.code, hint=ex.hint,
                ex_type=ex.type, title_text=title_text,
                options=ex.options,
                eyebrow_text=eyebrow_text,
                user_answer=getattr(ex, "user_answer", ""),
                draft_answer=getattr(ex, "draft_answer", ""),
                language=getattr(ex, "language", self._language_name),
                runtime_required=checkpoint_runtime_required(ex),
            )
            # 每个 widget 提交时带上自己的 index, main_window 知道判哪个
            idx = i
            w.submit_requested.connect(
                lambda ans, lid=spec.id, j=idx, widget=w:
                self._on_checkpoint_submit(lid, j, widget, ans)
            )
            w.draft_changed.connect(
                lambda draft, lid=spec.id, j=idx:
                self.exercise_draft_changed.emit(f"{lid}#{j}", draft)
            )
            w.continue_requested.connect(
                lambda j=idx: self._advance_from_checkpoint(j)
            )
            w.runtime_finished.connect(
                lambda code, stdout, stderr, exit_code, elapsed_ms, lid=spec.id, j=idx, widget=w:
                self._on_checkpoint_runtime(
                    lid, j, widget, code, stdout, stderr, exit_code, elapsed_ms
                )
            )
            w.repair_retry_requested.connect(
                lambda lid=spec.id, j=idx: self.repair_retry_requested.emit(
                    f"{lid}#{j}"
                )
            )
            self._v.addWidget(w)
            self._exercise_widgets.append(w)
            # 老答案直接显示
            if ex.grade:
                w._runtime_receipt = _restored_runtime_receipt(ex)
                w.show_feedback(ex.grade, ex.feedback, ex.expected_output, ex.explanation)
        # 兼容老路径: _exercise_widget 指第一个, 老代码读它不挂
        if self._exercise_widgets:
            self._exercise_widget = self._exercise_widgets[0]

        action_dock = _LessonActionDock()
        action_dock.ask_requested.connect(lambda: self.ask_chat.emit(spec.id))
        action_dock.complete_requested.connect(lambda: self.lesson_completed.emit(spec.id))
        self._action_dock = action_dock
        self._update_completion_gate()
        if spec.status == "completed":
            action_dock.set_archived(
                course_complete=course_complete,
                has_next=has_next,
            )
        self._v.addWidget(action_dock)
        self._sync_checkpoint_surface()

        self._v.addStretch(1)
        self._scroll.verticalScrollBar().setValue(0)

    def _focus_stage(self, stage: int) -> None:
        """Move through the lesson like a mission without hiding its full content."""
        target: QWidget | None
        if stage <= 0:
            target = (
                self._stepper
                or (self._paragraph_widgets[0] if self._paragraph_widgets else None)
                or self._cockpit
            )
        elif stage == 1:
            if not self._teaching_complete and self._teaching_gate is not None:
                target = self._teaching_gate
            elif self._active_exercise_index is not None:
                target = self._exercise_widgets[self._active_exercise_index]
            else:
                target = self._exercise_widgets[0] if self._exercise_widgets else self._action_dock
        else:
            target = self._archive_receipt_field or self._action_dock
        if target is None:
            return
        self._scroll_to_widget(target)
        if isinstance(target, PredictOutputWidget):
            target.focus_answer()

            def _restore_answer_focus() -> None:
                if isValid(target) and target.isVisible():
                    target.focus_answer()

            schedule_owned_callback(target, 0, _restore_answer_focus)
            schedule_owned_callback(target, 80, _restore_answer_focus)

    def _scroll_to_widget(self, target: QWidget, *, top_margin: int = 28) -> None:
        def _scroll() -> None:
            if (
                not isValid(target)
                or not isValid(self._content)
                or not self._content.isAncestorOf(target)
            ):
                return
            self._v.activate()
            target_y = target.mapTo(self._content, QPoint(0, 0)).y()
            bar = self._scroll.verticalScrollBar()
            bar.setValue(max(0, min(bar.maximum(), target_y - top_margin)))

        _scroll()
        schedule_owned_callback(self, 0, _scroll)
        schedule_owned_callback(self, 80, _scroll)

    def _open_first_checkpoint(self) -> None:
        if self._teaching_complete:
            return
        self._teaching_complete = True
        self.teaching_completed.emit(self._lesson_id)
        if not self._teaching_complete:
            self._sync_checkpoint_surface()
            self._focus_stage(0)
            return
        if self._stepper is not None:
            self._stepper.set_step(1)
        if self._cockpit is not None:
            self._cockpit.set_stage(1)
        self._sync_checkpoint_surface()
        self._focus_stage(1)

    def focus_active_checkpoint(self) -> None:
        """重建题目列表后，把用户留在当前可作答的检查点。"""
        index = self._active_exercise_index
        if index is None or not (0 <= index < len(self._exercise_widgets)):
            return
        target = self._exercise_widgets[index]
        self._scroll_to_widget(target)

    def show_archive_transition(
        self,
        *,
        next_label: str = "下一节点准备中",
        course_complete: bool = False,
        has_next: bool = True,
    ) -> None:
        if self._stepper:
            self._stepper.set_step(2)
        if self._cockpit:
            self._cockpit.set_stage(2)
        if self._archive_receipt_field is not None:
            return
        receipt = _ArchiveReceiptField(self, next_label=next_label)
        self._archive_receipt_field = receipt
        insert_at = 2 if self._v.count() >= 2 else self._v.count()
        self._v.insertWidget(insert_at, receipt)
        if self._action_dock is not None:
            self._action_dock.set_archived(course_complete=course_complete, has_next=has_next)
        self._fade_in(receipt, duration_ms=220)

    def _fade_in(self, widget: QWidget, *, duration_ms: int) -> None:
        if theme.reduce_motion_enabled():
            return
        start_opacity = 0.42
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(start_opacity)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", widget)
        anim.setDuration(duration_ms)
        anim.setStartValue(start_opacity)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            widget.setGraphicsEffect(None)
            if anim in self._entry_anims:
                self._entry_anims.remove(anim)

        anim.finished.connect(_cleanup)
        self._entry_anims.append(anim)
        anim.start()

    def _on_user_submit(self, lesson_id: str, ex_idx: int, ans: str) -> None:
        """用户提交答案 — stepper 推进到「做例题」(若还在 1) 然后转发给外层."""
        if self._stepper and self._stepper._current < 1:
            self._stepper.set_step(1)
        if self._cockpit:
            self._cockpit.set_stage(1)
        self.exercise_submitted.emit(f"{lesson_id}#{ex_idx}", ans)

    def _on_checkpoint_submit(
        self,
        lesson_id: str,
        ex_idx: int,
        widget: PredictOutputWidget,
        answer: str,
    ) -> None:
        lesson_key = f"{lesson_id}#{ex_idx}"
        if widget._runtime_eligible:
            widget._runtime_lesson_key = lesson_key
            widget._runtime_token = uuid4().hex
            self.exercise_runtime_started.emit(lesson_key, widget._runtime_token)
            if widget.runtime_persistence_failed():
                return
        self._on_user_submit(lesson_id, ex_idx, answer)

    def _on_checkpoint_runtime(
        self,
        lesson_id: str,
        ex_idx: int,
        widget: PredictOutputWidget,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
    ) -> None:
        lesson_key = f"{lesson_id}#{ex_idx}"
        self.exercise_executed.emit(code, stdout, stderr, exit_code, elapsed_ms)
        self.exercise_runtime_recorded.emit(
            lesson_key,
            code,
            stdout,
            stderr,
            exit_code,
            elapsed_ms,
            str(getattr(widget, "_runtime_token", "") or ""),
        )
        self._update_completion_gate()
        self._sync_checkpoint_surface()

    def apply_grade(self, grade: str, feedback: str, expected: str, explanation: str) -> None:
        """main_window 拿到判分后调 (老接口, 兼容单题)."""
        self.apply_grade_indexed(0, grade, feedback, expected, explanation)

    def apply_grade_indexed(self, idx: int, grade: str, feedback: str,
                            expected: str, explanation: str) -> None:
        """Step 2g: 多题时把判分应用到第 idx 个 widget."""
        detail = self._current_detail
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        if 0 <= idx < len(exercises):
            exercises[idx].grade = grade
            exercises[idx].feedback = feedback
        if 0 <= idx < len(self._exercise_widgets):
            w = self._exercise_widgets[idx]
            if w._runtime_receipt is None and 0 <= idx < len(exercises):
                w._runtime_receipt = _restored_runtime_receipt(exercises[idx])
            w.show_feedback(grade, feedback, expected, explanation)
            self._play_feedback_animation(w, grade)
        self._update_completion_gate()
        if grade == "correct" and 0 <= idx < len(self._exercise_widgets):
            from ..engine.gameful_learning import checkpoint_progress

            progress = checkpoint_progress(exercises)
            if progress.complete:
                next_action = "完成本关"
            else:
                next_exercise = (
                    exercises[idx + 1]
                    if idx + 1 < len(exercises)
                    else None
                )
                next_role = str(
                    getattr(next_exercise, "checkpoint_role", "") or ""
                ).strip().casefold()
                next_action = (
                    "进入迁移验证"
                    if next_role == "transfer"
                    else "继续下一项"
                )
            self._exercise_widgets[idx].set_continue_label(next_action)

    def _update_completion_gate(self) -> None:
        detail = self._current_detail
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        from ..engine.gameful_learning import checkpoint_progress

        progress = checkpoint_progress(exercises)
        attempted = any(
            str(getattr(exercise, "grade", "") or "").strip()
            for exercise in exercises
        )
        if self._action_dock is not None:
            self._action_dock.set_checkpoint_progress(progress.resolved, progress.total)
        if self._stepper is not None:
            if not progress.complete and self._stepper._current > 1:
                self._stepper.set_step(1)
        if self._cockpit is not None and not progress.complete:
            self._cockpit.set_stage(1 if progress.resolved or attempted else 0)

    def _sync_checkpoint_surface(self) -> None:
        detail = self._current_detail
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        from ..engine.gameful_learning import active_checkpoint_index, checkpoint_progress

        progress = checkpoint_progress(exercises)
        active = active_checkpoint_index(exercises)
        self._active_exercise_index = active
        for index, widget in enumerate(self._exercise_widgets):
            widget.setVisible(
                self._teaching_complete
                and active is not None
                and index == active
            )
        for index, panel in self._progression_feedback_widgets.items():
            panel.setVisible(
                self._teaching_complete
                and active is not None
                and index == active
            )
        if self._teaching_gate is not None:
            self._teaching_gate.setVisible(
                not self._teaching_complete and active is not None
            )
        if self._teaching_dock is not None:
            self._teaching_dock.setVisible(
                not self._teaching_complete
                and bool(self._paragraph_widgets)
                and active is not None
            )
        if self._action_dock is not None:
            self._action_dock.setVisible(progress.total == 0 or progress.complete)
        if self._stepper is not None:
            if progress.complete:
                self._stepper.set_step(2)
            elif self._teaching_complete and active is not None:
                self._stepper.set_step(1)
        if self._cockpit is not None:
            if progress.complete:
                self._cockpit.set_stage(2)
            elif self._teaching_complete and active is not None:
                self._cockpit.set_stage(1)

    def _advance_from_checkpoint(self, index: int) -> None:
        if index != self._active_exercise_index:
            return
        widget = self._exercise_widgets[index] if 0 <= index < len(self._exercise_widgets) else None
        if widget is None or widget._grade != "correct":
            return
        if (
            widget._runtime_eligible
            and (
                widget._runtime_receipt is None
                or widget._runtime_receipt.status != "passed"
            )
        ):
            lesson_key = f"{self._lesson_id}#{index}"
            widget._runtime_lesson_key = lesson_key
            widget._runtime_token = uuid4().hex
            widget.prepare_runtime_attempt()
            widget.set_continue_label("代码验证中")
            self.exercise_runtime_started.emit(lesson_key, widget._runtime_token)
            if widget.runtime_persistence_failed():
                return
            widget._start_runtime_validation()
            return
        self._sync_checkpoint_surface()
        target = (
            self._exercise_widgets[self._active_exercise_index]
            if self._active_exercise_index is not None
            else self._action_dock
        )
        if target is not None:
            self._scroll.ensureWidgetVisible(target, 0, 28)

    def show_progress_award(self, idx: int, payload: dict) -> None:
        """Mount one evidence-backed checkpoint rail beside the graded exercise."""
        if not (0 <= idx < len(self._exercise_widgets)):
            return
        from .progression_feedback import LearningCheckpointFeedback

        panel = self._progression_feedback_widgets.get(idx)
        if panel is None:
            panel = LearningCheckpointFeedback(self._content)
            exercise = self._exercise_widgets[idx]
            insert_at = self._v.indexOf(exercise) + 1
            self._v.insertWidget(max(0, insert_at), panel)
            self._progression_feedback_widgets[idx] = panel
        panel.set_award(payload)
        panel.show()
        self._scroll.ensureWidgetVisible(panel, 0, 28)

    def show_retry_capped(self, message: str) -> None:
        """Task C: 重试达到上限 (或 LLM 出新题挂了) 时, 显示求助交接源场.

        位置: action dock 之前. 避免重复加多条同样提示.
        """
        # 找现存 field, 防重复.
        for i in range(self._v.count()):
            it = self._v.itemAt(i)
            w = it.widget() if it else None
            if isinstance(w, _LessonAssistField):
                w.set_message(message)
                return
        field = _LessonAssistField(message)
        field.ask_requested.connect(lambda: self.ask_chat.emit(self._lesson_id))
        self._assist_field = field
        insert_at = max(0, self._v.count() - 1)
        if self._action_dock is not None:
            for i in range(self._v.count()):
                it = self._v.itemAt(i)
                if it and it.widget() is self._action_dock:
                    insert_at = i
                    break
        self._v.insertWidget(insert_at, field)
        # 滚到底让用户看到
        bar = self._scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _play_feedback_animation(self, target: QWidget, grade: str) -> None:
        """Pulse the existing lineframe instead of adding a heavy temporary border."""
        alpha_map = {
            "correct": (56, 42),
            "wrong": (38, 26),
            "partial": (46, 34),
        }
        highlight = alpha_map.get(grade)
        if not highlight:
            return
        if theme.reduce_motion_enabled():
            return
        if isinstance(target, _SourceFieldFrame):
            original = (target._frame_alpha, target._signal_alpha)
            target._frame_alpha, target._signal_alpha = highlight
            target.update()

            def _restore() -> None:
                if isValid(target):
                    target._frame_alpha, target._signal_alpha = original
                    target.update()

            schedule_owned_callback(target, 800, _restore)

    # ===================== Step 2m: 段落 inline review =====================

    def _on_review_requested(self, paragraph_md: str) -> None:
        """段落 widget 的复盘按钮被点击 — 在该段下方插入 InlineReviewWidget."""
        sender = self.sender()
        if not isinstance(sender, _ParagraphWidget):
            return
        widget = sender.insert_review_widget()
        # 接 widget.submitted → 转发到外层 (CurriculumView → main_window → curriculum_ctrl)
        widget.submitted.connect(
            lambda question, w=widget, pmd=paragraph_md: self._emit_inline_review(pmd, question, w)
        )
        # followup_requested 不用单独接 — widget 内部 _on_followup 已重置 UI;
        # 下一次 _on_submit 自动 emit submitted, 走相同链路再问一遍.

        def _focus_review_input() -> None:
            if not isValid(self) or not isValid(widget):
                return
            self._v.activate()
            self._scroll.ensureWidgetVisible(widget, 0, 36)
            widget._input.setFocus(Qt.FocusReason.ShortcutFocusReason)

        _focus_review_input()
        schedule_owned_callback(widget, 0, _focus_review_input)

    def _emit_inline_review(self, paragraph_md: str, question: str,
                            widget: InlineReviewWidget) -> None:
        """把 inline review 请求转给外层 — 带上 lesson 标题 + 全文 + widget 引用."""
        if self._current_spec is None or self._current_detail is None:
            widget.append_error("当前复盘节点上下文丢失，请回到复盘路线后再继续。")
            return
        self.inline_review_submitted.emit(
            self._current_spec.title or "",
            self._current_detail.content_md or "",
            paragraph_md,
            question,
            widget,
        )
