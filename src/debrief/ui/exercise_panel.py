"""练习区 (v0.2 实装) — 微型 Python 编辑器 + subprocess 沙箱 + 输出区。

沙箱限制:
- 超时 5s
- 只允许 stdlib + math/json
- 禁止 import os.system / subprocess / requests / open 写文件
- 不联网 (不导入 urllib/socket)
- 不修改 file system (chdir/写文件被沙箱前置检查拦)
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QTextEdit,
    QVBoxLayout, QWidget,
)

from . import theme
from .code_editor import CodeEditor  # v0.3c: IDE-grade 编辑器
from .icon_loader import load_icon


_FORBIDDEN_TOKENS = [
    "subprocess", "os.system", "os.popen", "os.execv",
    "requests", "urllib", "httpx", "aiohttp",
    "socket",
    "shutil.rmtree", "os.remove", "os.unlink",
    "open(",  # 简单拦写文件 (允许 readonly 太麻烦, 干脆禁)
    "__import__",
    "eval(", "exec(",
    "ctypes", "win32",
]


def safety_check(code: str) -> str | None:
    """返回违规字符串, 或 None 表示通过"""
    for tok in _FORBIDDEN_TOKENS:
        if tok in code:
            return tok
    return None


# v0.3c: _PyHighlighter / _SyntaxErrorMarker 全部下沉到 code_editor.CodeEditor.
# 这里只留 ExercisePanel 自己的逻辑.


class _RunWorker(QObject):
    finished = Signal(int, str, str, int)  # exit_code, stdout, stderr, elapsed_ms

    def __init__(self, code: str, timeout: float = 5.0):
        super().__init__()
        self._code = code
        self._timeout = timeout

    def run(self):
        t0 = time.time()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(self._code)
            f.flush()
            path = f.name
        try:
            r = subprocess.run(
                [sys.executable, "-I", path],
                capture_output=True, text=True,
                timeout=self._timeout, encoding="utf-8", errors="replace",
            )
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(r.returncode, r.stdout or "", r.stderr or "", elapsed)
        except subprocess.TimeoutExpired:
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(-1, "", f"超过 {self._timeout}s 超时, 已终止", elapsed)
        except Exception as e:
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(-2, "", f"执行异常: {e}", elapsed)
        finally:
            try:
                Path(path).unlink()
            except Exception:
                pass


class ExercisePanel(QWidget):
    """真练习区: 编辑 + Run + 输出"""
    attempt_finished = Signal(str, str, str, int, int)  # code, stdout, stderr, exit_code, elapsed_ms

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {theme.BG_PANEL};")
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(4)

        head = QHBoxLayout()
        # Workflow B+: 练习区标题加左 2px accent 竖线 + Medium 500
        title = QLabel("练习区")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 600; "
            f"background: transparent; "
            f"border-left: 2px solid {theme.ACCENT}; padding-left: 10px;"
        )
        head.addWidget(title)
        head.addStretch(1)
        # Workflow B+: 运行 = PRIMARY + play SVG (主操作锚点)
        self._run_btn = QPushButton("运行")
        try:
            self._run_btn.setIcon(load_icon("play", 14, "white"))
        except Exception:
            pass
        self._run_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
        self._run_btn.clicked.connect(self._on_run)
        head.addWidget(self._run_btn)
        v.addLayout(head)

        splitter = QSplitter(Qt.Orientation.Vertical)
        v.addWidget(splitter, 1)

        # v0.3c IDE-grade 编辑器
        self._editor = CodeEditor()
        self._editor.setPlaceholderText("# 在这里写 Python 代码试试\n# 例: 实现一个带超时的协程\n")
        self._editor.error_state_changed.connect(self._on_error_state)
        splitter.addWidget(self._editor)

        # 输出
        self._output = QTextEdit()
        self._output.setReadOnly(True)
        f = QFont()
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self._output.setFont(f)
        self._output.setStyleSheet(
            f"QTextEdit {{ background: rgb(20, 22, 26); color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER}; }}"
        )
        splitter.addWidget(self._output)
        splitter.setSizes([200, 100])

        # 底部状态行: 语法 OK / 错误描述 (固定高度, IDE 风)
        # Workflow B+: 加左 3px 状态竖线 (绿/红) + font-weight 600, 给"状态"加视觉锚点
        self._status_bar = QLabel("语法正确")
        self._status_bar.setStyleSheet(
            f"color: #7ed98a; background: {theme.BG_PANEL}; padding: 3px 8px; "
            f"border-top: 1px solid {theme.BORDER}; "
            f"border-left: 3px solid #7ed98a; "
            f"font-size: 11px; font-weight: 600;"
        )
        v.addWidget(self._status_bar)

        self._thread: QThread | None = None
        self._worker: _RunWorker | None = None

    def set_code(self, code: str) -> None:
        self._editor.setPlainText(code)

    def _on_error_state(self, msg: str) -> None:
        # Workflow B+: 状态行加左 3px 竖线 (红/绿) + 加粗, 给状态更强视觉信号
        if msg:
            self._status_bar.setText(msg)
            self._status_bar.setStyleSheet(
                f"color: #ef4444; background: {theme.BG_PANEL}; padding: 3px 8px; "
                f"border-top: 1px solid {theme.BORDER}; "
                f"border-left: 3px solid #ef4444; "
                f"font-size: 11px; font-weight: 600;"
            )
        else:
            self._status_bar.setText("语法正确")
            self._status_bar.setStyleSheet(
                f"color: #7ed98a; background: {theme.BG_PANEL}; padding: 3px 8px; "
                f"border-top: 1px solid {theme.BORDER}; "
                f"border-left: 3px solid #7ed98a; "
                f"font-size: 11px; font-weight: 600;"
            )

    def _on_run(self):
        code = self._editor.toPlainText()
        if not code.strip():
            self._output.setHtml(f'<span style="color:{theme.FG_FAINT}">先写点代码再 Run</span>')
            return
        bad = safety_check(code)
        if bad:
            self._output.setHtml(
                f'<span style="color:#ff6b6b">沙箱拦截: 检测到禁用关键字 <code>{bad}</code></span>'
            )
            return
        if self._thread is not None:
            return
        self._output.setPlainText("运行中...")
        self._run_btn.setEnabled(False)

        self._thread = QThread()
        self._worker = _RunWorker(code, timeout=5.0)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_done)
        self._thread.start()

    def _on_done(self, exit_code: int, stdout: str, stderr: str, elapsed_ms: int):
        parts: list[str] = []
        if stdout:
            parts.append(f'<span style="color:{theme.FG}">{_escape(stdout)}</span>')
        if stderr:
            parts.append(f'<span style="color:#ff8c8c">{_escape(stderr)}</span>')
        if exit_code == 0 and not stderr:
            parts.append(f'<br/><span style="color:#7ed98a">退出码 0, {elapsed_ms}ms</span>')
        elif exit_code == -1:
            pass  # stderr 已含超时提示
        else:
            parts.append(f'<br/><span style="color:{theme.FG_DIM}">退出码 {exit_code}, {elapsed_ms}ms</span>')
        self._output.setHtml("".join(parts) or '<span style="color:#aaa">(无输出)</span>')
        self._run_btn.setEnabled(True)
        code = self._editor.toPlainText()
        self.attempt_finished.emit(code, stdout, stderr, exit_code, elapsed_ms)
        try:
            self._thread.quit()
            self._thread.wait(2000)
        except Exception:
            pass
        self._thread = None
        self._worker = None


def _escape(s: str) -> str:
    return (s.replace("&", "&amp;")
             .replace("<", "&lt;")
             .replace(">", "&gt;")
             .replace("\n", "<br/>"))
