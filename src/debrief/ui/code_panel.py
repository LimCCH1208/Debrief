"""代码阅读器：文件树 + Pygments 高亮的只读代码区。"""
from __future__ import annotations

import ast
from pathlib import Path

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QSyntaxHighlighter, QTextBlockFormat,
    QTextCharFormat, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import (
    QFileSystemModel, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSplitter, QTreeView,
    QVBoxLayout, QWidget,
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
        header.setMinimumHeight(66)
        header.setMaximumHeight(74)
        header.setStyleSheet(
            f"QFrame#CodeEvidenceHeader {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 9, 12, 9)
        header_layout.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title = QLabel("代码证据")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 750;")
        self._file_label = QLabel("打开项目后自动载入第一份 Python 文件")
        self._file_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        title_box.addWidget(title)
        title_box.addWidget(self._file_label)
        header_layout.addLayout(title_box, 1)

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
            f"QTreeView::item:hover {{ background: rgba(255,255,255,16); }}"
            f"QTreeView::item:selected {{ background: {theme.BG_SELECTED}; "
            f"color: {theme.FG}; border-left: 2px solid {theme.ACCENT}; }}"
        )

        self._code = CodeView()
        self._code.line_clicked.connect(self._on_line_clicked)

        self._splitter.addWidget(self._tree)
        self._splitter.addWidget(self._code)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([220, 600])

        layout.addWidget(self._splitter)

        self._project_root: Path | None = None
        self._current_file: Path | None = None
        self._fs_model: QFileSystemModel | None = None
        self._proxy: _PyOnlyProxy | None = None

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
            return
        self._current_file = path
        self._code.set_source(text)
        self._code.select_line(1)
        rel = self._rel(path)
        self._update_file_context(rel, text)
        self._update_focus_context(1)
        self.file_opened.emit(rel, 1)
        self.line_focused.emit(rel, 1, self._code.get_line_text(1))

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

    def _update_focus_context(self, line: int) -> None:
        snippet = self._code.get_line_text(line).strip()
        if len(snippet) > 28:
            snippet = snippet[:28] + "…"
        self._focus_metric.setText(f"第 {line} 行")
        self._focus_metric.setToolTip(snippet or "空行")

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
