"""AI 对话面板。流式输出，最小化气泡。"""
from __future__ import annotations

import asyncio
import traceback
from typing import Callable

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
)

from . import theme
from .explanation_card import ExplanationCard
from .icon_loader import load_icon


class StreamWorker(QObject):
    """跑一次 LLM 流式调用的 QThread worker。"""
    chunk = Signal(str)
    finished = Signal(str)   # 完整文本
    failed = Signal(str)

    def __init__(self, build_stream: Callable):
        super().__init__()
        self._build = build_stream

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            text = loop.run_until_complete(self._consume())
            self.finished.emit(text)
        except Exception:
            self.failed.emit(traceback.format_exc())
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

    async def _consume(self) -> str:
        out: list[str] = []
        async for chunk in self._build():
            out.append(chunk)
            self.chunk.emit(chunk)
        return "".join(out)


class _ChatInput(QTextEdit):
    submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("继续问下去 (Enter 发送, Shift+Enter 换行)…")
        self.setFixedHeight(70)
        self.setStyleSheet(
            f"QTextEdit {{ background: {theme.BG_EDITOR}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 9px 10px; }}"
            f"QTextEdit:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            text = self.toPlainText().strip()
            if text:
                self.clear()
                self.submitted.emit(text)
            event.accept()
            return
        super().keyPressEvent(event)


class ChatPanel(QWidget):
    """聊天面板。

    外部接口：
      • set_current_context(file_path, line, line_text) — 主窗口告知当前选中点
      • request_debrief(question, on_assistant_done) — 调 LLM, 流式渲染
      • clear() — 清空显示
    """
    user_sent = Signal(str)                 # 用户输入了问题
    assistant_finished = Signal(str)        # 完整回复
    explain_line_requested = Signal(int)    # 「解释第 N 行」按钮 — main_window 用这条触发 anchor 模式
    expansion_requested = Signal(str)       # 3 按钮 — kind: principle/alternatives/if_not

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"ChatPanel {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 8, 8)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self._context_label = QLabel("尚未选中代码")
        # Workflow B+: 加左 2px accent 竖线让 "选中代码上下文" 区域有视觉锚点
        self._context_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent; "
            f"border-left: 2px solid {theme.ACCENT_CYAN}; padding-left: 10px;"
        )
        # Step 2e+: 防止长文件路径/长行 snippet 撑宽 chat 区导致 splitter 抖动
        from PySide6.QtWidgets import QSizePolicy
        self._context_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._context_label.setMinimumWidth(0)
        header_row.addWidget(self._context_label, 1)

        self._quick_btn = QPushButton("解释这一行")
        self._quick_btn.setObjectName("primaryQuickBtn")
        self._quick_btn.setAccessibleName("解释这一行")
        # Workflow B+: 加 light-bulb SVG, 跟 chat 区其它按钮的视觉一致
        try:
            self._quick_btn.setIcon(load_icon("light-bulb", 14, "white"))
        except Exception:
            pass
        self._quick_btn.setStyleSheet(
            f"QPushButton#primaryQuickBtn {{"
            f"  background: {theme.ACCENT_ACTION}; color: white; font-weight: 600;"
            f"  border: 1px solid {theme.FOCUS_RING}; border-radius: 6px;"
            f"  padding: 8px 18px;"
            f"}}"
            f"QPushButton#primaryQuickBtn:hover {{"
            f"  background: {theme.ACCENT_ACTION_HOVER};"
            f"}}"
            f"QPushButton#primaryQuickBtn:disabled {{"
            f"  background: {theme.BG_HOVER}; color: {theme.FG_DIM};"
            f"  border: 1px solid {theme.BORDER};"
            f"}}"
        )
        self._quick_btn.setEnabled(False)  # 没选中行时不可点
        self._quick_btn.clicked.connect(self._on_quick_btn_clicked)
        header_row.addWidget(self._quick_btn)
        layout.addLayout(header_row)

        # Step 2 Part A: 跟踪当前选中行 + 文件, 按钮文字 / enabled 状态同步
        self._current_line: int | None = None
        self._current_file_path: str | None = None

        self._view = QTextBrowser()
        self._view.setOpenExternalLinks(True)
        f = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        f.setPointSize(10)
        self._view.setFont(f)
        self._view.setStyleSheet(
            f"QTextBrowser {{ background: {theme.BG_SURFACE}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 12px; }}"
        )
        layout.addWidget(self._view, 1)

        # Step 2c+: 「思考中…」指示器. 在 _view 和 _input 之间, 平时隐藏.
        # Workflow B+: 默认样式加左 3px accent 竖线 — 区别于普通 label, 醒目度↑
        self._thinking_label = QLabel("")
        self._thinking_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; padding: 4px 12px; "
            f"background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-left: 3px solid {theme.ACCENT_CYAN}; "
            f"border-radius: {theme.RADIUS_LG}px;"
        )
        self._thinking_label.setVisible(False)
        layout.addWidget(self._thinking_label)
        self._thinking_timer = QTimer(self)
        self._thinking_timer.setInterval(400)
        self._thinking_timer.timeout.connect(self._tick_thinking)
        self._thinking_dots = 0

        self._input = _ChatInput()
        self._input.submitted.connect(self._on_user_submit)
        layout.addWidget(self._input)

        self._thread: QThread | None = None
        self._worker: StreamWorker | None = None
        self._buffer: list[str] = []
        self._streaming = False
        self._explanation_card: ExplanationCard | None = None
        # 当前流式属于哪种模式 — main_window 在 start_stream 前用 set_stream_mode 标好
        # "anchor" 表示这次流完要插 3 按钮卡片, "free" 表示不要
        self._stream_mode: str = "free"

    # ---------- 上下文显示 ----------
    def set_current_context(self, file_path: str | None, line: int | None, line_text: str | None) -> None:
        # 切到无选中状态 (e.g. 切项目, 还没开文件): 灰按钮 + 默认文字 + 清掉老的展开卡片
        if not file_path or line is None or line < 1:
            if self._current_line is not None:
                self.clear_explanation_card()
            self._current_line = None
            self._current_file_path = None
            self._context_label.setText("尚未选中代码")
            self._context_label.setTextFormat(Qt.TextFormat.PlainText)
            self._quick_btn.setText("解释这一行")
            self._quick_btn.setAccessibleName("解释这一行")
            self._quick_btn.setEnabled(False)
            return
        # Step 2 Part C: 行或文件变了, 老的 3 按钮卡片不再适用, 清掉
        if (self._current_line != line) or (self._current_file_path != file_path):
            self.clear_explanation_card()
        snippet = (line_text or "").strip()
        if len(snippet) > 50:
            snippet = snippet[:50] + "…"
        # 文件路径也截断, 只显示最后 2 段, 防止深层路径撑宽
        from pathlib import PurePosixPath
        try:
            parts = PurePosixPath(file_path.replace("\\", "/")).parts
            short_path = "/".join(parts[-2:]) if len(parts) > 2 else file_path
        except Exception:
            short_path = file_path
        self._context_label.setText(f"📍 <code>{short_path}</code>:{line} — <span style='color:{theme.FG_FAINT}'>{snippet}</span>")
        self._context_label.setTextFormat(Qt.TextFormat.RichText)
        # Step 2 Part A: 按钮文字带行号 + 启用
        self._current_line = line
        self._current_file_path = file_path
        self._quick_btn.setText(f"解释第 {line} 行")
        self._quick_btn.setAccessibleName(f"解释第 {line} 行")
        self._quick_btn.setEnabled(True)

    def _on_quick_btn_clicked(self) -> None:
        """按钮点击: 发 explain_line_requested 信号, main_window 用 anchor 模式调 LLM."""
        if self._current_line is None:
            return  # disabled 状态下不该走到这里, 兜底
        # 先把"你"气泡显示出来, 让用户知道按了"解释第 N 行"
        self._append_bubble("user", f"解释第 {self._current_line} 行")
        # 切走老卡片 (上一行的)
        self.clear_explanation_card()
        self.explain_line_requested.emit(self._current_line)

    # ---------- ExplanationCard 管理 (Step 2 Part B) ----------
    def show_explanation_card(self) -> None:
        """流式锚点结束后调用. 在输入框上方插入 3 按钮卡片. 老卡片自动顶掉."""
        self.clear_explanation_card()
        card = ExplanationCard()
        card.expansion_requested.connect(self.expansion_requested.emit)
        # 插入到 _input 之前 (layout 最末项是 _input)
        layout = self.layout()
        layout.insertWidget(layout.count() - 1, card)
        self._explanation_card = card

    def clear_explanation_card(self) -> None:
        if self._explanation_card is not None:
            self._explanation_card.disable_all()
            self._explanation_card.setParent(None)
            self._explanation_card.deleteLater()
            self._explanation_card = None

    # ---------- 流式输出 ----------
    def _on_user_submit(self, text: str) -> None:
        self.user_sent.emit(text)
        self._append_bubble("user", text)

    # ---------- 思考中 / 思考失败 指示器 (Step 2c+) ----------
    def _start_thinking_indicator(self) -> None:
        self._thinking_dots = 0
        self._thinking_label.setText("AI 思考中")
        # Workflow B+: 蓝底 + 左 3px accent 竖线 (区别于普通 label)
        self._thinking_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; padding: 6px 12px; "
            f"background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-left: 3px solid {theme.ACCENT_CYAN}; "
            f"border-radius: {theme.RADIUS_LG}px;"
        )
        self._thinking_label.setVisible(True)
        self._thinking_timer.start()

    def _tick_thinking(self) -> None:
        self._thinking_dots = (self._thinking_dots + 1) % 4
        self._thinking_label.setText(f"AI 思考中{'.' * self._thinking_dots}")

    def _stop_thinking_indicator(self) -> None:
        if self._thinking_timer.isActive():
            self._thinking_timer.stop()
        self._thinking_label.setVisible(False)

    def _show_thinking_failed(self, reason: str) -> None:
        self._thinking_timer.stop()
        # Workflow B+: 红底 + 左 3px 红竖线 (跟思考中的蓝竖线对应, 一眼区分成败)
        self._thinking_label.setText(f"思考失败 — {reason}")
        self._thinking_label.setStyleSheet(
            f"color: #ff6b6b; font-size: 12px; padding: 6px 12px; font-weight: 600; "
            f"background: rgba(255,107,107,18); "
            f"border: 1px solid rgba(255,107,107,80); "
            f"border-left: 3px solid #ff6b6b; "
            f"border-radius: 4px;"
        )
        self._thinking_label.setVisible(True)
        # 10 秒后自动隐藏 (不让红框一直挂着)
        QTimer.singleShot(10000, lambda: self._thinking_label.setVisible(False))

    def append_assistant_start(self) -> None:
        """流式开头：插入"复盘"标题，把光标定位到正文起点。"""
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        # Workflow B+: 复盘标题加 accent 色 + 加粗 + 用 border-left 模拟 section title
        # (QTextBrowser HTML 支持 border-left)
        cur.insertHtml(
            f'<div style="margin:10px 0; padding-left:10px; '
            f'border-left:2px solid {theme.ACCENT_CYAN}; color:{theme.ACCENT}; '
            f'font-weight:600">复盘</div>'
        )
        # 进入一个新 block 作为正文容器
        cur.insertBlock()
        # 设置 char format 让后续 insertText 走默认前景色 + 12px 左缩进
        fmt = QTextCharFormat()
        # 把 'rgba(245,246,248,230)' 解析回 QColor
        fmt.setForeground(QColor(245, 246, 248))
        cur.setCharFormat(fmt)
        block_fmt = cur.blockFormat()
        block_fmt.setLeftMargin(12)
        block_fmt.setBottomMargin(12)
        cur.setBlockFormat(block_fmt)
        self._view.setTextCursor(cur)
        self._buffer = []
        self._streaming = True
        self._view.ensureCursorVisible()
        # 启动「思考中」指示器, 等第一个 chunk 到了再关
        self._start_thinking_indicator()

    def append_assistant_chunk(self, chunk: str) -> None:
        if not self._streaming or not chunk:
            return
        # 第一个 chunk = 思考完, 关掉指示器
        if not self._buffer:
            self._stop_thinking_indicator()
        self._buffer.append(chunk)
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        # insertText 会用当前 charFormat —— 我们 start 时设的 FG 色 + 缩进 block
        cur.insertText(chunk)
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def append_assistant_done(self) -> None:
        self._streaming = False
        # 兜底: 万一一个 chunk 都没收到 (LLM 立即结束 stream) 也要关指示器
        self._stop_thinking_indicator()
        full = "".join(self._buffer)
        self._buffer = []
        # 万一 LLM 流完返回空, 给用户一个明确反馈, 别只挂个秃秃的 "🤖 复盘" 头
        if not full.strip():
            cur = self._view.textCursor()
            cur.movePosition(QTextCursor.MoveOperation.End)
            cur.insertHtml(
                f'<div style="margin:6px 0 10px 12px;color:{theme.FG_FAINT}">'
                f'(AI 这次没生成回复, 可能是 LLM 流提前结束. 再点一下按钮试试.)'
                f'</div>'
            )

            self._view.setTextCursor(cur)
        # 收尾：插一个空 block 给下一条消息留间距
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        cur.setBlockFormat(cur.blockFormat())  # reset 缩进
        self._view.setTextCursor(cur)
        self.assistant_finished.emit(full)

    def append_error(self, msg: str) -> None:
        self._streaming = False
        # 短的原因贴到"思考失败"红框, 长的细节贴到聊天区
        short = msg.split("\n")[0].strip()[:80] or "未知原因"
        self._show_thinking_failed(short)
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertHtml(
            f'<div style="margin:10px 0;color:#ff6b6b">'
            f'<b>AI 思考失败</b><br>'
            f'<span style="font-size:11px;color:rgba(255,107,107,0.75);white-space:pre-wrap">'
            f'{_escape(msg)}</span></div>'
        )
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def add_user_bubble(self, text: str) -> None:
        """对外暴露的 "贴一个你的气泡" — main_window 在 3 按钮回调里用."""
        self._append_bubble("user", text)

    def _append_bubble(self, role: str, text: str) -> None:
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if role == "user":
            html = (
                f'<div style="margin:10px 0;color:{theme.ACCENT}"><b>你</b></div>'
                f'<div style="margin:0 0 12px 12px;color:{theme.FG};'
                f'white-space:pre-wrap">{_escape(text)}</div>'
            )
        else:
            html = f'<div style="margin:10px 0;color:#ff6b6b">{_escape(text)}</div>'
        cur.insertHtml(html)
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def set_stream_mode(self, mode: str) -> None:
        """main_window 在 start_stream 前调一下, 告诉 panel 这次是 anchor 还是 free.
        anchor 模式下流完会插 3 按钮卡片 (前提是 LLM 真按格式回了)."""
        self._stream_mode = mode

    # ---------- 启动 worker ----------
    def start_stream(self, build_stream: Callable) -> None:
        """启动后台流式调用。build_stream() 必须返回 async generator。"""
        if self._thread is not None:
            return  # 简化：一次只跑一个
        self.append_assistant_start()
        self._thread = QThread()
        self._worker = StreamWorker(build_stream)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.chunk.connect(self.append_assistant_chunk)
        self._worker.finished.connect(self._on_stream_done)
        self._worker.failed.connect(self._on_stream_failed)
        self._thread.start()

    def _on_stream_done(self, full: str) -> None:
        self.append_assistant_done()
        self._cleanup_thread()
        # Step 2 Part B/C: anchor 模式且 LLM 严格按 2 段格式回了, 才挂 3 按钮卡片
        if self._stream_mode == "anchor":
            if "💡" in full and "🎯" in full:
                self.show_explanation_card()
            else:
                # 兜底降级 — LLM 没按格式, 不挂卡片. 普通解释照样可读.
                from loguru import logger
                logger.info("anchor 输出未含 💡/🎯, 跳过 ExplanationCard 挂载")
            # 模式只对当次流式有效, 用完归零
            self._stream_mode = "free"

    def _on_stream_failed(self, err: str) -> None:
        self.append_error(f"LLM 调用失败:\n{err}")
        self._cleanup_thread()

    def _cleanup_thread(self) -> None:
        if self._thread:
            self._thread.quit()
            self._thread.wait(2000)
            self._thread = None
            self._worker = None

    def clear(self) -> None:
        self._view.clear()
        self._buffer = []


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )
