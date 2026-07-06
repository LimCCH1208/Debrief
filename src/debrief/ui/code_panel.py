"""代码阅读器：文件树 + Pygments 高亮的只读代码区。"""
from __future__ import annotations

import ast
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QPointF, QRectF, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen,
    QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import (
    QFileSystemModel, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSizePolicy, QSplitter,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView, QVBoxLayout, QWidget,
)

from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

from . import theme


# ---------- Pygments-driven syntax highlighter ----------

_TOKEN_COLORS: dict = {
    Token.Keyword:                theme.ACCENT_LILAC,
    Token.Keyword.Namespace:      theme.ACCENT_LILAC,
    Token.Keyword.Constant:       theme.ACCENT_CORAL,
    Token.Name.Function:          theme.ACCENT_AMBER,
    Token.Name.Class:             theme.ACCENT_MINT,
    Token.Name.Builtin:           theme.ACCENT_AMBER,
    Token.Name.Decorator:         theme.ACCENT_MINT,
    Token.String:                 theme.ACCENT_CORAL,
    Token.String.Doc:             theme.FG_FAINT,
    Token.Number:                 theme.ACCENT_MINT,
    Token.Comment:                theme.FG_FAINT,
    Token.Operator:               theme.ACCENT_CYAN,
    Token.Punctuation:            theme.ACCENT_CYAN,
}


def _resolve_color(tok) -> str | None:
    cur = tok
    while cur is not None:
        if cur in _TOKEN_COLORS:
            return _TOKEN_COLORS[cur]
        cur = cur.parent
    return None


def _code_metrics(text: str) -> dict[str, int]:
    lines = text.splitlines()
    non_empty = sum(1 for line in lines if line.strip())
    try:
        tree = ast.parse(text or "\n")
    except SyntaxError:
        return {"lines": len(lines), "non_empty": non_empty, "symbols": 0, "classes": 0}
    symbols = 0
    classes = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            classes += 1
            symbols += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols += 1
    return {"lines": len(lines), "non_empty": non_empty, "symbols": symbols, "classes": classes}


def _metric_label_qss(color: str = theme.FG_DIM) -> str:
    return (
        f"color: {color}; background: {theme.BG_ELEVATED}; "
        f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; "
        "padding: 5px 9px; font-size: 11px; font-weight: 600;"
    )


def _tone(color: str, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(alpha)
    return qcolor


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, doc):
        super().__init__(doc)
        self._lexer = PythonLexer(stripnl=False)

    def highlightBlock(self, text: str) -> None:
        if not text:
            return
        index = 0
        for ttype, value in lex(text, self._lexer):
            length = len(value)
            color = _resolve_color(ttype)
            if color:
                fmt = QTextCharFormat()
                fmt.setForeground(QColor(color))
                self.setFormat(index, length, fmt)
            index += length


# ---------- 带行号的只读代码视图 ----------

class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeView"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self._editor.line_number_area_paint_event(event)


class CodeView(QPlainTextEdit):
    line_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("代码证据阅读器")
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: {theme.BG_EDITOR}; "
            f"color: {theme.FG}; border: none; "
            f"selection-background-color: {theme.ACCENT_DIM}; }}"
            "QPlainTextEdit QScrollBar:horizontal { background: #0D0E10; height: 8px; margin: 0; }"
            "QPlainTextEdit QScrollBar::handle:horizontal { "
            "background: rgba(255,255,255,54); border-radius: 4px; min-width: 28px; }"
            "QPlainTextEdit QScrollBar::add-line:horizontal, "
            "QPlainTextEdit QScrollBar::sub-line:horizontal { width: 0; height: 0; }"
            "QPlainTextEdit QScrollBar:vertical { background: #0D0E10; width: 8px; margin: 0; }"
            "QPlainTextEdit QScrollBar::handle:vertical { "
            "background: rgba(255,255,255,54); border-radius: 4px; min-height: 28px; }"
            "QPlainTextEdit QScrollBar::add-line:vertical, "
            "QPlainTextEdit QScrollBar::sub-line:vertical { width: 0; height: 0; }"
        )
        f = QFont()
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self.setFont(f)
        self._line_number_area = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_lna_width)
        self.updateRequest.connect(self._update_lna)
        self._update_lna_width(0)
        self._highlighter: PythonHighlighter | None = None
        self.cursorPositionChanged.connect(self._on_cursor_changed)
        # Step 2e+: 当前行黄底高亮 — 选行的确认感
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self._highlight_current_line()

    def _on_cursor_changed(self):
        cur = self.textCursor()
        line = cur.blockNumber() + 1
        self.line_clicked.emit(line)

    def _highlight_current_line(self) -> None:
        """选中行整行加半透明黄底 — 在 VSCode 暗底之上很显眼, 强化"点了哪行"."""
        from PySide6.QtWidgets import QTextEdit
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(126, 174, 211, 18))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        self.setExtraSelections([sel])
        # 行号区一并刷新, 让数字底也变黄
        self._line_number_area.update()

    def set_source(self, text: str) -> None:
        self.blockSignals(True)
        self.setPlainText(text)
        if self._highlighter is None:
            self._highlighter = PythonHighlighter(self.document())
        # Workflow F: 应用 line-height 1.5 (150% proportional) 给所有 block
        cursor = self.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        block_fmt = QTextBlockFormat()
        # PySide6 要求 (height: float, heightType: int), enum.value 取 int
        block_fmt.setLineHeight(150.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor.mergeBlockFormat(block_fmt)
        self.blockSignals(False)

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 12 + QFontMetrics(self.font()).horizontalAdvance("9") * digits

    def _update_lna_width(self, _new_block_count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_lna(self, rect, dy):
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_lna_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(cr.left(), cr.top(), self.line_number_area_width(), cr.height())

    def line_number_area_paint_event(self, event):
        painter = QPainter(self._line_number_area)
        # 行号区底色 — VSCode editorGutter.background 暗一点
        painter.fillRect(event.rect(), QColor(theme.BG_EDITOR))
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        offset_y = self.contentOffset().y()
        top = int(self.blockBoundingGeometry(block).translated(0, offset_y).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        fm = QFontMetrics(self.font())
        cur_line = self.textCursor().blockNumber()
        lna_w = self._line_number_area.width()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                # Step 2e+: 选中行的行号区底色也变黄, 与代码区高亮连成一片
                if block_number == cur_line:
                    painter.fillRect(0, top, lna_w, fm.height(), QColor(126, 174, 211, 18))
                number = str(block_number + 1)
                if block_number == cur_line:
                    painter.setPen(QColor(theme.FG))
                else:
                    painter.setPen(QColor(theme.FG_FAINT))
                painter.drawText(
                    0, top, lna_w - 6, fm.height(),
                    Qt.AlignmentFlag.AlignRight, number,
                )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def current_line_number(self) -> int:
        return self.textCursor().blockNumber() + 1

    def get_line_text(self, line_1based: int) -> str:
        block = self.document().findBlockByNumber(max(0, line_1based - 1))
        return block.text() if block.isValid() else ""

    def get_all_lines(self) -> list[str]:
        return self.toPlainText().splitlines()

    def select_line(self, line_1based: int) -> None:
        block = self.document().findBlockByNumber(max(0, line_1based - 1))
        if not block.isValid():
            return
        cur = QTextCursor(block)
        self.setTextCursor(cur)


# ---------- 文件树 + 代码区 复合组件 ----------

_SKIP_TREE_DIRS = {
    ".venv", "venv", ".git", "__pycache__", "node_modules", ".idea", ".vscode", ".vs",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "site-packages", ".tox", ".eggs", "egg-info",
}


class _PyOnlyProxy(QSortFilterProxyModel):
    """只显示 .py 文件 + 含 .py 的子目录, 排除常见噪音目录。"""
    def __init__(self, fs_model: QFileSystemModel, root: Path):
        super().__init__()
        self.setSourceModel(fs_model)
        self._fs = fs_model
        self._root = root

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        src_index = self._fs.index(source_row, 0, source_parent)
        name = self._fs.fileName(src_index)
        if self._fs.isDir(src_index):
            if name in _SKIP_TREE_DIRS:
                return False
            if name.endswith(".egg-info"):
                return False
            return True
        return name.endswith(".py")


class _FileEvidenceTreeDelegate(QStyledItemDelegate):
    """Draw the file tree as quiet evidence rows instead of hard IDE selection."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.showDecorationSelected = False
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        opt.state &= ~QStyle.StateFlag.State_Selected
        opt.state &= ~QStyle.StateFlag.State_HasFocus

        if selected or hovered:
            painter.save()
            rect = QRectF(option.rect).adjusted(2.0, 2.0, -2.0, -2.0)
            material = QLinearGradient(rect.topLeft(), rect.bottomRight())
            material.setColorAt(0.0, QColor(255, 255, 255, 10 if selected else 5))
            material.setColorAt(0.58, _tone(theme.ACCENT if selected else theme.FG, 24 if selected else 8))
            material.setColorAt(1.0, QColor(0, 0, 0, 24 if selected else 10))
            painter.setPen(QPen(_tone(theme.ACCENT if selected else theme.FG_DIM, 82 if selected else 20), 1))
            painter.setBrush(QBrush(material))
            painter.drawRoundedRect(rect, theme.RADIUS_MD, theme.RADIUS_MD)
            if selected:
                spine = QRectF(rect.left() + 2.0, rect.top() + 5.0, 2.2, rect.height() - 10.0)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_tone(theme.ACCENT, 142))
                painter.drawRoundedRect(spine, 1.1, 1.1)
                painter.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
                painter.drawLine(
                    QPointF(rect.left() + 9, rect.bottom() - 1.0),
                    QPointF(rect.right() - 8, rect.bottom() - 1.0),
                )
            painter.restore()

        super().paint(painter, opt, index)


class _CodeEvidenceIntakeSignal(QWidget):
    """Static project -> file -> line signal for the empty code reader."""

    _STEPS = (
        ("项目", theme.DEBT_PRIMARY),
        ("文件", theme.ACCENT),
        ("行号", theme.STATUS_MASTERED),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("代码证据接入信号")
        self.setMinimumHeight(104)
        self.setMaximumHeight(126)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.52, _tone(theme.DEBT_PRIMARY, 18))
        material.setColorAt(1.0, QColor(0, 0, 0, 20))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        floor = rect.adjusted(26, rect.height() * 0.52, -26, -14)
        vanish = QPointF(rect.center().x(), rect.top() + 16)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 4), 0.8))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 8), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanish)

        y = rect.top() + rect.height() * 0.43
        left = rect.left() + 42
        right = rect.right() - 42
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(0, 0, 0, 56), 3.4))
        painter.drawLine(QPointF(left, y + 2.1), QPointF(right, y + 2.1))
        painter.setPen(QPen(QColor(255, 255, 255, 32), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        scan_left = points[1].x() - 34
        scan_rect = QRectF(scan_left, y - 24, 68, 48)
        scan = QLinearGradient(scan_rect.topLeft(), scan_rect.bottomRight())
        scan.setColorAt(0.0, _tone(theme.ACCENT, 32))
        scan.setColorAt(1.0, QColor(255, 255, 255, 4))
        painter.setPen(QPen(_tone(theme.ACCENT, 44), 1))
        painter.setBrush(QBrush(scan))
        painter.drawRoundedRect(scan_rect, 6, 6)

        for offset in (-11, 0, 11):
            painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
            painter.drawLine(
                QPointF(scan_rect.left() + 10, y + offset),
                QPointF(scan_rect.right() - 10, y + offset),
            )

        for index, ((label, tone), point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            radius = 6.8 if active else 5.2
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 50 if active else 28))
            node.setColorAt(0.55, _tone(tone, 116 if active else 72))
            node.setColorAt(1.0, QColor(0, 0, 0, 72))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 50))
            painter.drawEllipse(QPointF(point.x() + 1.3, point.y() + 2.1), radius + 2.2, radius + 2.2)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_tone(tone, 128 if active else 82), 1.0))
            painter.drawEllipse(point, radius, radius)

            font = QFont()
            font.setPointSize(8)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 25, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _CodeEvidenceIntakeCard(QFrame):
    """Text-backed empty state before code evidence is available."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CodeEvidenceIntakeCard")
        self.setAccessibleName("代码证据接入空状态")
        self.setMinimumHeight(320)
        self.setMaximumHeight(390)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"QFrame#CodeEvidenceIntakeCard {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-left: 3px solid {theme.ACCENT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self._badge = QLabel("证据待接入")
        self._badge.setStyleSheet(
            f"color: {theme.ACCENT}; background: rgba(126,174,211,18); "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 7px; "
            "padding: 4px 8px; font-size: 10px; font-weight: 760;"
        )
        self._badge.setFixedHeight(28)
        top.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignTop)
        self._detail = QLabel("项目 -> Python 文件 -> 选中行")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        top.addWidget(self._detail, 0, Qt.AlignmentFlag.AlignTop)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel()
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 18px; font-weight: 760;")
        root.addWidget(self._title)

        self._body = QLabel()
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px; line-height: 150%;")
        root.addWidget(self._body)

        self._signal = _CodeEvidenceIntakeSignal()
        root.addWidget(self._signal)

        rows = QHBoxLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        self._row_values: dict[str, QLabel] = {}
        for label, value in (
            ("来源", "本地项目文件"),
            ("证据", "Python 文件 · 符号 · 行号"),
            ("下一步", "选择项目或等待自动载入"),
        ):
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(2)
            key = QLabel(label)
            key.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 720;")
            val = QLabel(value)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
            item.addWidget(key)
            item.addWidget(val)
            rows.addLayout(item, 1)
            self._row_values[label] = val
        root.addLayout(rows)
        root.addStretch(1)

        self.configure(
            "等待代码证据接入",
            "打开项目后，debrief 会从 Python 文件中抽取行级证据，把讲解和追问绑定到具体代码。",
        )

    def configure(
        self,
        title: str,
        body: str,
        *,
        source: str = "本地项目文件",
        evidence: str = "Python 文件 · 符号 · 行号",
        next_step: str = "选择项目或等待自动载入",
    ) -> None:
        self._title.setText(title)
        self._body.setText(body)
        self._row_values["来源"].setText(source)
        self._row_values["证据"].setText(evidence)
        self._row_values["下一步"].setText(next_step)
        self.setAccessibleDescription(f"{title}。{body}")


class _CodeEvidenceRouteStrip(QWidget):
    """Compact route strip for the active code evidence context."""

    _LABELS = ("项目", "文件", "行证据")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file = "等待文件"
        self._line = 0
        self._symbols = 0
        self._lines = 0
        self.setMinimumWidth(245)
        self.setMaximumWidth(360)
        self.setMinimumHeight(44)
        self.setMaximumHeight(52)
        self.setAccessibleName("代码证据路径")
        self.setAccessibleDescription("等待项目 -> Python 文件 -> 行级证据")
        self.setToolTip("本地项目、Python 文件和选中行的代码证据路径")
        self.setStyleSheet("background: transparent;")

    def set_context(self, file_label: str, *, line: int, lines: int, symbols: int) -> None:
        self._file = file_label or "等待文件"
        self._line = max(0, int(line))
        self._lines = max(0, int(lines))
        self._symbols = max(0, int(symbols))
        focus = f"第 {self._line} 行" if self._line else "未选行"
        self.setAccessibleDescription(
            f"本地项目 -> {self._file} -> {focus}; {self._lines} 行, {self._symbols} 个入口"
        )
        self.update()

    def reset(self, title: str) -> None:
        self._file = title or "等待文件"
        self._line = 0
        self._lines = 0
        self._symbols = 0
        self.setAccessibleDescription(f"等待代码证据: {self._file}")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.42, _tone(theme.ACCENT, 16))
        material.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        left = rect.left() + 17
        right = rect.right() - 17
        span = max(1.0, right - left)
        y = rect.center().y() - 2

        track = QLinearGradient(QPointF(left, y), QPointF(right, y))
        track.setColorAt(0.0, _tone(theme.DEBT_PRIMARY, 36))
        track.setColorAt(0.52, _tone(theme.ACCENT, 74))
        track.setColorAt(1.0, _tone(theme.STATUS_MASTERED, 32))
        painter.setPen(QPen(QBrush(track), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        active_index = 2 if self._line else (1 if self._lines else 0)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]
        for index, point in enumerate(points):
            active = index == active_index
            tone = theme.ACCENT if active else (theme.DEBT_PRIMARY if index < 2 else theme.STATUS_MASTERED)
            radius = 6.8 if active else 4.8
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 64 if active else 32))
            node.setColorAt(0.55, _tone(tone, 110 if active else 68))
            node.setColorAt(1.0, QColor(0, 0, 0, 66))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 1.8), radius + 2.0, radius + 2.0)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_tone(tone, 130 if active else 80), 0.9))
            painter.drawEllipse(point, radius, radius)

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 15, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                self._LABELS[index],
            )

        meta_font = QFont()
        meta_font.setPointSize(7)
        meta_font.setBold(True)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        focus = f"LINE {self._line}" if self._line else "WAITING LINE"
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 5, rect.width() - 20, 11),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"CODE EVIDENCE -> {focus}",
        )
        painter.end()


class CodePanel(QWidget):
    file_opened = Signal(str, int)         # (file_path, line=1)
    line_focused = Signal(str, int, str)   # (file_path, line, line_text)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"CodePanel {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 4, 8)
        layout.setSpacing(8)

        header = QFrame()
        header.setObjectName("CodeEvidenceHeader")
        header.setMinimumHeight(76)
        header.setMaximumHeight(86)
        header.setStyleSheet(
            f"QFrame#CodeEvidenceHeader {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(13, 10, 13, 10)
        header_layout.setSpacing(11)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title = QLabel("CODE EVIDENCE")
        title.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 780;")
        self._file_label = QLabel("打开项目后自动载入第一份 Python 文件")
        self._file_label.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 720;")
        title_box.addWidget(title)
        title_box.addWidget(self._file_label)
        header_layout.addLayout(title_box, 1)

        self._route_strip = _CodeEvidenceRouteStrip()
        header_layout.addWidget(self._route_strip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._line_metric = QLabel("0 行")
        self._line_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._line_metric.setMinimumWidth(58)
        self._line_metric.setMaximumHeight(30)
        self._line_metric.setStyleSheet(_metric_label_qss())
        self._symbol_metric = QLabel("0 个入口")
        self._symbol_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._symbol_metric.setMinimumWidth(76)
        self._symbol_metric.setMaximumHeight(30)
        self._symbol_metric.setStyleSheet(_metric_label_qss())
        self._focus_metric = QLabel("未选行")
        self._focus_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._focus_metric.setMinimumWidth(68)
        self._focus_metric.setMaximumHeight(30)
        self._focus_metric.setStyleSheet(_metric_label_qss(theme.ACCENT))
        for metric in (self._line_metric, self._symbol_metric, self._focus_metric):
            header_layout.addWidget(metric, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(header)

        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setStyleSheet(
            f"QSplitter::handle {{ background: {theme.BORDER_SOFT}; }}"
        )
        self._tree = QTreeView()
        self._tree.setAccessibleName("Python 文件证据树")
        self._tree.setHeaderHidden(True)
        self._tree.setMinimumWidth(180)
        self._tree.setMaximumWidth(360)
        self._tree.setStyleSheet(
            f"QTreeView {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 6px; }}"
            f"QTreeView::item {{ padding: 7px 8px; border-radius: {theme.RADIUS_MD}px; }}"
            "QTreeView::item:hover { background: transparent; }"
            f"QTreeView::item:selected {{ background: transparent; color: {theme.FG}; }}"
            "QTreeView { show-decoration-selected: 0; }"
        )
        self._tree.setItemDelegate(_FileEvidenceTreeDelegate(self._tree))

        self._code = CodeView()
        self._code.line_clicked.connect(self._on_line_clicked)

        self._splitter.addWidget(self._tree)
        self._splitter.addWidget(self._code)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([220, 600])

        layout.addWidget(self._splitter, 100)

        self._empty_card = _CodeEvidenceIntakeCard()
        layout.addWidget(self._empty_card)
        layout.addStretch(1)
        self._splitter.hide()

        self._project_root: Path | None = None
        self._current_file: Path | None = None
        self._fs_model: QFileSystemModel | None = None
        self._proxy: _PyOnlyProxy | None = None
        self._show_evidence_intake(
            "等待代码证据接入",
            "打开项目后，debrief 会从 Python 文件中抽取行级证据，把讲解和追问绑定到具体代码。",
        )

    def set_project(self, root: Path) -> None:
        self._project_root = root
        self._fs_model = QFileSystemModel(self)
        self._fs_model.setRootPath(str(root))
        self._fs_model.setNameFilters(["*.py"])
        self._fs_model.setNameFilterDisables(False)
        # 让文件夹排在文件前面
        from PySide6.QtCore import QDir
        self._fs_model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot
        )
        self._proxy = _PyOnlyProxy(self._fs_model, root)
        # SortFilterProxy 默认按文字字典序; QFileSystemModel 还有自己的 DirsFirst
        self._proxy.setDynamicSortFilter(True)
        self._tree.setModel(self._proxy)
        self._tree.setSortingEnabled(False)
        src_root_idx = self._fs_model.index(str(root))
        proxy_root_idx = self._proxy.mapFromSource(src_root_idx)
        self._tree.setRootIndex(proxy_root_idx)
        # 只显示第一列
        for col in range(1, self._fs_model.columnCount()):
            self._tree.setColumnHidden(col, True)
        self._tree.clicked.connect(self._on_tree_clicked)
        # 自动打开第一个 .py
        first = self._find_first_py(root)
        if first:
            self.open_file(first)
        else:
            self._show_evidence_intake(
                "这个项目暂未找到 Python 证据",
                f"{root.name} 里没有可载入的 .py 文件。拖入包含 Python 代码的项目后，行级证据会在这里接入课程和追问。",
                source=root.name,
                evidence="未发现 .py 文件",
                next_step="选择含 Python 代码的项目",
            )

    def _find_first_py(self, root: Path) -> Path | None:
        from ..engine.project_scanner import list_python_files
        files = list_python_files(root)
        return files[0] if files else None

    def _on_tree_clicked(self, proxy_idx: QModelIndex):
        if not self._proxy or not self._fs_model:
            return
        src_idx = self._proxy.mapToSource(proxy_idx)
        path = Path(self._fs_model.filePath(src_idx))
        if path.is_file() and path.suffix == ".py":
            self.open_file(path)

    def open_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            self._show_evidence_intake(
                "这份代码证据暂时无法读取",
                f"{path.name} 无法打开。保留项目路径后，可以换一份文件继续绑定行级复盘。",
                source=self._rel(path),
                evidence="读取被系统拒绝",
                next_step="选择另一份 Python 文件",
            )
            return
        self._current_file = path
        self._select_tree_path(path)
        self._empty_card.hide()
        self._splitter.setMaximumHeight(16777215)
        self._splitter.show()
        self._code.set_source(text)
        self._code.select_line(1)
        rel = self._rel(path)
        self._update_file_context(rel, text)
        self._update_focus_context(1)
        self.file_opened.emit(rel, 1)
        self.line_focused.emit(rel, 1, self._code.get_line_text(1))

    def _select_tree_path(self, path: Path) -> None:
        if not self._proxy or not self._fs_model:
            return
        src_idx = self._fs_model.index(str(path))
        proxy_idx = self._proxy.mapFromSource(src_idx)
        if not proxy_idx.isValid():
            return
        self._tree.setCurrentIndex(proxy_idx)
        selection = self._tree.selectionModel()
        if selection is not None:
            selection.select(
                proxy_idx,
                QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._tree.scrollTo(proxy_idx, QTreeView.ScrollHint.PositionAtCenter)

    def _on_line_clicked(self, line: int):
        if not self._current_file:
            return
        rel = self._rel(self._current_file)
        self._update_focus_context(line)
        self.line_focused.emit(rel, line, self._code.get_line_text(line))

    def _update_file_context(self, rel: str, text: str) -> None:
        metrics = _code_metrics(text)
        self._file_label.setText(rel)
        self._file_label.setToolTip(rel)
        self._line_metric.setText(f"{metrics['lines']} 行")
        symbol_label = f"{metrics['symbols']} 个入口"
        if metrics["classes"]:
            symbol_label += f" · {metrics['classes']} 类"
        self._symbol_metric.setText(symbol_label)
        self._symbol_metric.setToolTip(f"{metrics['non_empty']} 行有效代码线索")
        current_line = 1
        try:
            current_line = max(1, self._code.textCursor().blockNumber() + 1)
        except Exception:
            current_line = 1
        self._route_strip.set_context(
            rel,
            line=current_line,
            lines=metrics["lines"],
            symbols=metrics["symbols"],
        )

    def _update_focus_context(self, line: int) -> None:
        snippet = self._code.get_line_text(line).strip()
        if len(snippet) > 28:
            snippet = snippet[:28] + "…"
        self._focus_metric.setText(f"第 {line} 行")
        self._focus_metric.setToolTip(snippet or "空行")
        if self._current_file:
            rel = self._rel(self._current_file)
            metrics = _code_metrics(self._code.toPlainText())
            self._route_strip.set_context(
                rel,
                line=line,
                lines=metrics["lines"],
                symbols=metrics["symbols"],
            )

    def _show_evidence_intake(
        self,
        title: str,
        body: str,
        *,
        source: str = "本地项目文件",
        evidence: str = "Python 文件 · 符号 · 行号",
        next_step: str = "选择项目或等待自动载入",
    ) -> None:
        self._current_file = None
        self._code.set_source("")
        self._empty_card.configure(title, body, source=source, evidence=evidence, next_step=next_step)
        self._empty_card.show()
        self._splitter.hide()
        self._splitter.setMaximumHeight(0)
        self._file_label.setText(title)
        self._file_label.setToolTip(body)
        self._line_metric.setText("0 行")
        self._line_metric.setToolTip("等待代码证据")
        self._symbol_metric.setText("0 个入口")
        self._symbol_metric.setToolTip("等待 Python 符号")
        self._focus_metric.setText("未选行")
        self._focus_metric.setToolTip(next_step)
        self._route_strip.reset(title)

    def _rel(self, path: Path) -> str:
        if not self._project_root:
            return str(path)
        try:
            return str(path.relative_to(self._project_root)).replace("\\", "/")
        except ValueError:
            return str(path)

    def current_file_lines(self) -> list[str]:
        return self._code.get_all_lines()

    def current_file_rel(self) -> str | None:
        return self._rel(self._current_file) if self._current_file else None
