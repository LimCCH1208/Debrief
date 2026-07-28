"""ChatController — code line 选中 + 流式 LLM 调用 + concept 状态升级.

从 MainWindow 抽出来. 三个主入口:
- on_user_question: 用户在输入框打字 → free 模式
- on_replay_line_requested: 「复盘第 N 行」按钮 → anchor 模式 (≤110 字 3 段)
- on_expansion_requested: 概念展开面板 → free + 预定 prompt
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from ..core.llm_router import LLMConfig
from ..engine import debrief_prompter
from ..engine.agent_profiles import profile_for_agent
from ..engine.project_scanner import is_safe_project_file
from ..util.line_context import LineContext
from .model_readiness import has_model_credentials

if TYPE_CHECKING:
    from ..ui.main_window import MainWindow


def _snapshot_task_router(router):
    snapshot = getattr(router, "snapshot", None)
    return snapshot() if callable(snapshot) else router


class ChatController:
    """处理: code panel 行选中 / chat panel 流式提问 / concept 状态升级 / 概念点击."""

    def __init__(self, mw: "MainWindow"):
        self._mw = mw
        self._active_session_id: int | None = None
        self._active_project_epoch: int | None = None
        self._active_project_id: int | None = None
        self._active_model_epoch: int | None = None

    def _stop_inline_threads(self) -> tuple:
        entries = tuple(getattr(self, "_inline_threads", ()))
        for thread, worker in entries:
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
            thread.requestInterruption()
            thread.quit()
        return tuple(thread for thread, _worker in entries)

    def reset_project_context(self) -> None:
        """Cancel project-bound chat work and prevent late concept updates."""
        self._active_session_id = None
        self._active_project_epoch = None
        self._active_project_id = None
        self._active_model_epoch = None
        self._stop_inline_threads()

    def retire_model_context(self) -> None:
        """Invalidate chat work started with the previously selected model."""
        self._active_session_id = None
        self._active_project_epoch = None
        self._active_project_id = None
        self._active_model_epoch = None
        self._stop_inline_threads()

    # ===================== 行选中 =====================

    def on_line_focused(self, file_rel: str, line: int, line_text: str) -> None:
        previous = self._mw._current_ctx
        if previous is not None and (previous.file_rel != file_rel or previous.line != line):
            self._mw._current_session_id = None
        self._mw._current_ctx = LineContext(file_rel=file_rel, line=line, line_text=line_text)
        self._mw._chat_panel.set_current_context(file_rel, line, line_text)
        if hasattr(self._mw, "_repair_ribbon"):
            self._mw._repair_ribbon.set_code_context(file_rel, line, line_text)

    # ===================== 用户画像 =====================

    def build_user_profile(self) -> dict | None:
        """把 self._concepts 按 status 分桶, 倒序去重 — 没项目/没概念返回 None."""
        mw = self._mw
        if not mw._concepts:
            return None
        mastered, learning, pending = [], [], []
        for c in sorted(mw._concepts, key=lambda x: x.get("id", 0), reverse=True):
            name = (c.get("name") or "").strip()
            if not name:
                continue
            status = c.get("status") or "pending"
            if status == "mastered":
                mastered.append(name)
            elif status == "learning":
                learning.append(name)
            else:
                pending.append(name)
        return {"mastered": mastered, "learning": learning, "pending": pending}

    # ===================== 模型链路检查 =====================

    def ensure_api_key(self) -> bool:
        mw = self._mw
        if has_model_credentials(mw._cfg, getattr(mw, "_router", None)):
            return True
        recover_or_open = getattr(mw, "_recover_or_open_model_picker", None)
        if callable(recover_or_open):
            recover_or_open(
                resume_course=False,
                return_context="code_replay",
            )
        else:
            mw._open_model_picker()
        return has_model_credentials(mw._cfg, getattr(mw, "_router", None))

    # ===================== 用户提问入口 (3 种) =====================

    def on_user_question(self, question: str) -> None:
        """输入框打字 → 自由对话 (5-10 句话)."""
        self.send_to_llm(question, mode="free")

    def on_replay_line_requested(self, line: int) -> None:
        """「复盘第 N 行」按钮 → anchor 模式."""
        self.send_to_llm(f"复盘第 {line} 行", mode="anchor")

    def on_replay_retry_requested(self, line: int) -> None:
        """Retry the same anchor without duplicating its persisted user cue."""
        self.send_to_llm(
            f"复盘第 {line} 行",
            mode="anchor",
            persist_user_message=False,
        )

    def on_explain_line_requested(self, line: int) -> None:
        """Compatibility shim for older signal wiring; sends replay language."""
        self.on_replay_line_requested(line)

    def on_expansion_requested(self, kind: str) -> None:
        """Concept expansion card choice -> preset prompt + free mode."""
        context = getattr(self._mw, "_current_ctx", None)
        prompt = debrief_prompter.expansion_prompt(
            kind,
            context.file_rel if context is not None else "",
        )
        if not prompt:
            logger.warning("未知 expansion kind: {}", kind)
            return
        label = {
            "principle": "原理",
            "alternatives": "替代写法",
            "if_not": "不这么写",
        }.get(kind, kind)
        self._mw._chat_panel.add_user_replay_entry(f"点了 [{label}]")
        self.send_to_llm(prompt, mode="free")

    def send_to_llm(
        self,
        user_question: str,
        *,
        mode: str = "free",
        persist_user_message: bool = True,
    ) -> None:
        """共用的 LLM 流式调用入口.

        mode:
          - "free" (默认 5-10 句)
          - "anchor" (≤110 字 3 段, 「复盘第 N 行」按钮用)
        用户气泡由 chat_panel (input 提交) 或 caller 显式添加.
        """
        mw = self._mw
        if not mw._current_ctx:
            mw._chat_panel.append_error("先在左侧点一行代码再提问。")
            return
        if not self.ensure_api_key():
            mw._chat_panel.append_error("复盘模型尚未连接。")
            return
        file_rel = mw._current_ctx.file_rel
        line = mw._current_ctx.line
        line_text = mw._current_ctx.line_text
        source_lines = mw._code_panel.current_file_lines()
        code_ctx, _ = debrief_prompter.slice_code_context(source_lines, line)

        # 历史检索 (按当前文件 stem)
        stem = Path(file_rel).stem
        history = (
            mw._db.find_agent_history_for_file(mw._project_id, stem, limit=8)
            if mw._project_id else []
        )
        snippets = [
            f"[{profile_for_agent(h.get('source')).name} / {h['role']}] {h['content'][:600]}"
            for h in history
        ]

        # 同一 session 内的之前消息 (debrief 对话历史)
        prior: list[dict] = []
        if mw._current_session_id is None and mw._project_id is not None:
            mw._current_session_id = mw._db.create_session(mw._project_id, file_rel, line)
        elif mw._current_session_id is not None:
            prior = mw._db.list_messages(mw._current_session_id)[-6:]

        session_id = mw._current_session_id
        retry_reuses_last_cue = bool(
            not persist_user_message
            and prior
            and prior[-1].get("role") == "user"
            and prior[-1].get("content") == user_question
        )
        if retry_reuses_last_cue:
            prior = prior[:-1]

        # 拼用户画像 — 按 status 分桶, 给 LLM 看 ZPD
        user_profile = self.build_user_profile()

        messages = debrief_prompter.build_messages(
            file_path=file_rel,
            line=line,
            selected_line=line_text,
            code_context=code_ctx,
            history_snippets=snippets,
            user_question=user_question,
            prior_messages=prior,
            mode=mode,
            user_profile=user_profile,
        )

        # 告诉 chat_panel 这次流式属于哪种模式 (anchor 流完会插 3 按钮卡片)
        mw._chat_panel.set_stream_mode(mode)

        router = _snapshot_task_router(mw._router)

        def build_stream(retry_callback):
            return router.ask_with_messages(messages, retry_callback=retry_callback)

        started = mw._chat_panel.start_stream(build_stream, model=router.config.model)
        if started is False:
            mw._chat_panel.append_error(
                "上一条复盘仍在结束连接。完成后即可继续，当前输入和代码位置不会丢失。"
            )
            return
        if session_id is not None and persist_user_message:
            mw._db.add_message(session_id, "user", user_question)
        self._active_session_id = session_id
        self._active_project_epoch = int(getattr(mw, "_project_epoch", 0))
        self._active_project_id = mw._project_id
        self._active_model_epoch = int(getattr(mw, "_model_epoch", 0))

    # ===================== Step 2m: 段落 inline review 短复盘 =====================

    def send_inline_review(
        self,
        *,
        lesson_title: str,
        lesson_content_md: str,
        paragraph_text: str,
        question: str,
        language_name: str | None = None,
        on_chunk,
        on_done,
        on_err,
    ):
        """从 lesson 段落下方的 inline review widget 触发流式短复盘.

        callback 是 widget 的 slot (append_chunk / mark_done / append_error),
        Signal 跨线程会自动排队到 GUI 线程, 安全.

        持引用防 GC: 把 (thread, worker) 存到 self._inline_threads.
        """
        mw = self._mw
        if not self.ensure_api_key():
            on_err("复盘模型尚未连接")
            return None
        from ..engine import debrief_prompter
        from ..ui.chat_panel import StreamWorker
        from PySide6.QtCore import QThread

        profile = self.build_user_profile()
        messages = debrief_prompter.build_inline_review_messages(
            lesson_title=lesson_title,
            lesson_content_md=lesson_content_md,
            paragraph_text=paragraph_text,
            user_question=question,
            user_profile=profile,
            language_name=language_name,
        )

        router = _snapshot_task_router(mw._router)

        def build_stream(retry_callback):
            return router.ask_with_messages(messages, retry_callback=retry_callback)

        worker = StreamWorker(build_stream, model=router.config.model)
        thread = QThread()
        model_epoch = int(getattr(mw, "_model_epoch", 0))
        project_epoch = int(getattr(mw, "_project_epoch", 0))
        project_id = getattr(mw, "_project_id", None)

        def context_is_current() -> bool:
            return (
                model_epoch == int(getattr(mw, "_model_epoch", 0))
                and project_epoch == int(getattr(mw, "_project_epoch", 0))
                and project_id == getattr(mw, "_project_id", None)
            )

        def handle_chunk(text: str) -> None:
            if context_is_current():
                on_chunk(text)

        def handle_done(text: str) -> None:
            try:
                if context_is_current():
                    on_done(text)
            finally:
                thread.quit()

        def handle_error(error: str) -> None:
            try:
                if context_is_current():
                    on_err(error)
            finally:
                thread.quit()

        worker.moveToThread(thread)
        worker.chunk.connect(handle_chunk)
        worker.finished.connect(handle_done)
        worker.failed.connect(handle_error)
        thread.started.connect(worker.run)

        # 持引用防 GC. thread.finished 时清理.
        if not hasattr(self, "_inline_threads"):
            self._inline_threads: list[tuple] = []
        entry = (thread, worker)
        self._inline_threads.append(entry)

        def _cleanup():
            try:
                self._inline_threads.remove(entry)
            except ValueError:
                pass
            worker.deleteLater()
            thread.deleteLater()

        thread.finished.connect(_cleanup)
        thread.start()
        return worker

    # ===================== 流式结束 → concept 状态升级 =====================

    def on_assistant_done(self, full_text: str) -> None:
        from ..ui.main_window import _word_match
        mw = self._mw
        session_id = self._active_session_id
        project_epoch = self._active_project_epoch
        project_id = self._active_project_id
        model_epoch = self._active_model_epoch
        self._active_session_id = None
        self._active_project_epoch = None
        self._active_project_id = None
        self._active_model_epoch = None
        if (
            model_epoch is not None
            and model_epoch != int(getattr(mw, "_model_epoch", 0))
        ):
            return
        if session_id is not None:
            mw._db.add_message(session_id, "assistant", full_text)
        if (
            mw._project_id is None
            or project_id != mw._project_id
            or project_epoch != int(getattr(mw, "_project_epoch", 0))
        ):
            return
        mentioned = []
        for c in mw._concepts:
            name = c["name"] or ""
            if not name:
                continue
            candidates: set[str] = {name}
            stripped = name
            for prefix in ("async def ", "def ", "class "):
                if stripped.startswith(prefix):
                    stripped = stripped[len(prefix):]
                    candidates.add(stripped)
                    break
            if "." in stripped:
                candidates.add(stripped.rsplit(".", 1)[-1])
            if any(_word_match(c_, full_text) for c_ in candidates):
                mentioned.append(name)
                mw._concept_panel.update_status_by_name(name, "learning")
        if mentioned:
            mw._db.update_concepts_status_by_names(mw._project_id, mentioned, "learning")
            # 同步到跨项目知识库 (user_knowledge): chat 中提及 = learning
            try:
                mw._db.bulk_upsert_user_concepts(mentioned, "learning", mw._project_id)
            except Exception:
                logger.exception("bulk_upsert_user_concepts 失败 (chat learning)")
            # v3 mastery_ladder 链路 (聊天 = partial, 不变 level; 留接口可扩展)
            try:
                from ..engine import mastery_ladder
                for c in mentioned:
                    if hasattr(mw._db, "get_mastery_level"):
                        current = mw._db.get_mastery_level(c)
                    else:
                        current = 0
                    new_level = mastery_ladder.apply_grade(current, "partial")
                    if new_level != current and hasattr(mw._db, "update_mastery_level"):
                        mw._db.update_mastery_level(c, new_level)
            except Exception:
                logger.exception("mastery_ladder v3 升级失败 (chat partial, 静默)")

    # ===================== 概念面板交互 =====================

    def on_concept_clicked(self, concept_id: int, name: str) -> bool:
        mw = self._mw
        for c in mw._concepts:
            if c["id"] == concept_id and c.get("file_path"):
                full = mw._project_root / c["file_path"] if mw._project_root else None
                if full is None or not is_safe_project_file(mw._project_root, full):
                    return False
                focused_line = mw._code_panel.open_file(
                    full,
                    line=c.get("line") or 1,
                )
                if focused_line is None:
                    return False
                mw._toggle_evidence_tool("review")
                return True
        return False

    def on_concept_ask_ai(self, concept_id: int, name: str) -> None:
        """双击概念 → 跳代码 + 让 AI 解释这个概念."""
        mw = self._mw
        if not self.on_concept_clicked(concept_id, name):
            mw._chat_panel.append_error(f"{name} 暂无可定位的项目代码证据。")
            return
        mw._chat_panel._on_user_submit(f"什么是 {name}？我在这段代码里为什么用到它？")
