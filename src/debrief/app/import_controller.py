"""ImportController — 项目导入 + 拖拽 + 知识负债摘要.

从 MainWindow 抽出来的业务逻辑层. MainWindow 只保留 Qt 事件入口
(dragEnterEvent / dropEvent / nativeEvent), 实际处理委托给本类.
"""
from __future__ import annotations

from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from loguru import logger

from ..engine import curriculum_planner, project_scanner
from ..ui.import_issue_dialog import ProjectImportIssueDialog
from ..ui.qt_lifecycle import schedule_owned_callback
from ..util.async_worker import worker_is_active
from .model_readiness import has_model_credentials

if TYPE_CHECKING:
    from ..ui.main_window import MainWindow


def count_project_concepts(concepts: list[dict]) -> int:
    """Count indexed code concepts without collapsing case-sensitive symbols."""
    return len(
        {
            str(concept.get("name") or "").strip()
            for concept in concepts
            if str(concept.get("name") or "").strip()
        }
    )


class ImportController:
    """处理: 项目导入 / 拖拽 / 知识负债 / agent 项目选择."""

    def __init__(self, mw: "MainWindow"):
        self._mw = mw
        self._pending_import_root: Path | None = None
        self._active_import_worker = None
        self._active_import_root: Path | None = None
        self._queued_import_root: Path | None = None
        self._queued_existing_project: tuple[Path, dict] | None = None
        self._queued_resume_lesson_id = ""
        self._pending_import_result: tuple[Path, int, dict] | None = None
        self._pending_import_error: str | None = None
        self._last_agent_selection: tuple[str, float] | None = None
        self._project_request_epoch = 0
        self._active_import_request_epoch = 0
        self._queued_import_request_epoch = 0
        self._queued_existing_request_epoch = 0

    def _next_project_request_epoch(self) -> int:
        self._project_request_epoch += 1
        return self._project_request_epoch

    def _project_request_is_current(self, request_epoch: int) -> bool:
        return int(request_epoch) == self._project_request_epoch

    def _stamp_project_worker(self, worker) -> None:
        mw = self._mw
        setattr(worker, "_debrief_project_epoch", int(getattr(mw, "_project_epoch", 0)))
        setattr(worker, "_debrief_model_epoch", int(getattr(mw, "_model_epoch", 0)))
        setattr(worker, "_debrief_project_id", getattr(mw, "_project_id", None))
        setattr(worker, "_debrief_project_root", str(getattr(mw, "_project_root", "") or ""))

    def _project_worker_is_current(self, worker) -> bool:
        mw = self._mw
        return (
            int(getattr(worker, "_debrief_project_epoch", -1))
            == int(getattr(mw, "_project_epoch", 0))
            and int(getattr(worker, "_debrief_model_epoch", -1))
            == int(getattr(mw, "_model_epoch", 0))
            and getattr(worker, "_debrief_project_id", None) == getattr(mw, "_project_id", None)
            and str(getattr(worker, "_debrief_project_root", ""))
            == str(getattr(mw, "_project_root", "") or "")
        )

    def _dispatch_project_worker(self, worker, callback, *args) -> None:
        if not self._project_worker_is_current(worker):
            logger.info(
                "丢弃已切换项目的 {} 结果",
                type(worker).__name__,
            )
            return
        callback(*args)

    def _activate_project_context(self, root: Path, project_id: int) -> list[dict]:
        """Retire old project work before publishing a new project context."""
        mw = self._mw
        retire = getattr(mw, "_retire_project_tasks", None)
        if callable(retire):
            retire()
        else:
            reset = getattr(getattr(mw, "_curriculum_ctrl", None), "reset_project_context", None)
            if callable(reset):
                reset()
        mw._current_session_id = None
        mw._current_ctx = None
        mw._curriculum = None
        mw._debt_full_text = ""
        mw._debt_expanded = False
        chat_panel = getattr(mw, "_chat_panel", None)
        if chat_panel is not None:
            chat_panel.clear()
            chat_panel.set_current_context(None, None, None)
        code_panel = getattr(mw, "_code_panel", None)
        if code_panel is not None:
            code_panel.clear_project()
        debt_banner = getattr(mw, "_debt_banner", None)
        if debt_banner is not None:
            debt_banner.hide()
        mw._project_id = int(project_id)
        mw._project_root = root
        if str(mw._cfg.get("last_project_path", "") or "") != str(root):
            mw._cfg.set("last_project_path", str(root))
        mw._concepts = mw._db.list_concepts(mw._project_id)
        concept_count = count_project_concepts(mw._concepts)
        memory_label = getattr(mw, "_debt_label", None)
        if memory_label is not None:
            memory_label.setText(f"{root.name} · {concept_count} 个概念")
        return mw._concepts

    # ===================== 拖拽业务 (Qt 事件入口在 MainWindow) =====================

    def handle_drop_urls(self, urls) -> bool:
        """dropEvent 拿到 QUrl list 后调这里. 返回是否消化了."""
        for u in urls:
            if u.isLocalFile():
                p = Path(u.toLocalFile())
                if p.is_dir():
                    self.import_project(p)
                    return True
        return False

    def handle_wm_dropfiles(self, hdrop: int) -> None:
        """WM_DROPFILES native event 内部调用."""
        import ctypes
        from ctypes import wintypes
        shell32 = ctypes.windll.shell32
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragQueryFileW.argtypes = [
            ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT,
        ]
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        try:
            count = shell32.DragQueryFileW(ctypes.c_void_p(hdrop), 0xFFFFFFFF, None, 0)
            for i in range(count):
                buf = ctypes.create_unicode_buffer(1024)
                shell32.DragQueryFileW(
                    ctypes.c_void_p(hdrop), i, ctypes.cast(buf, ctypes.c_wchar_p), 1024,
                )
                p = Path(buf.value)
                logger.info("WM_DROPFILES received: {}", p)
                if p.is_dir():
                    self.import_project(p)
                    shell32.DragFinish(ctypes.c_void_p(hdrop))
                    return
        finally:
            try:
                shell32.DragFinish(ctypes.c_void_p(hdrop))
            except Exception:
                pass

    # ===================== 项目导入 =====================

    def import_project(
        self,
        path: Path,
        *,
        _request_epoch: int | None = None,
    ) -> None:
        mw = self._mw
        logger.info("import_project 触发: {}", path)
        # Project taglines are decorative. Once the user starts a replay, release
        # the model connection so the curriculum request owns the critical path.
        tagline_worker = getattr(mw, "_tagline_worker", None)
        if tagline_worker is not None and tagline_worker.isRunning():
            tagline_worker.request_stop()
        try:
            root = project_scanner.validate(path)
        except project_scanner.InvalidProject as e:
            self._show_project_issue(
                "这个文件夹暂时不能复盘",
                str(e),
                path_text=str(path),
                failed_step=1,
            )
            return
        request_epoch = (
            self._next_project_request_epoch()
            if _request_epoch is None
            else int(_request_epoch)
        )
        if not self._project_request_is_current(request_epoch):
            logger.info("丢弃已过期的项目接入请求: {}", root)
            return
        active = self._active_import_worker
        if worker_is_active(active):
            # A direct import request supersedes any indexed project that was
            # queued while this worker was winding down.
            self._queued_existing_project = None
            self._queued_resume_lesson_id = ""
            self._queued_existing_request_epoch = 0
            if root == self._active_import_root:
                if self._queued_import_root is None:
                    self._active_import_request_epoch = request_epoch
                    mw._status_label.setText(f"正在接入: {root.name} · 请稍候")
                else:
                    # The active worker was already cancelled for another
                    # selection. Queue a clean restart for the latest choice.
                    self._queued_import_root = root
                    self._queued_import_request_epoch = request_epoch
                    mw._status_label.setText(f"已切换回 {root.name} · 正在重新接入")
            else:
                self._queued_import_root = root
                self._queued_import_request_epoch = request_epoch
                request_stop = getattr(active, "request_stop", None)
                if callable(request_stop):
                    request_stop()
                else:
                    active.requestInterruption()
                mw._status_label.setText(
                    f"正在切换到 {root.name} · 正在结束 "
                    f"{self._active_import_root.name if self._active_import_root else '当前项目'} 的扫描"
                )
            return
        self._pending_import_root = root
        same_project = (
            mw._project_root is not None
            and Path(mw._project_root).resolve() == root
        )
        previous_root = (
            mw._project_root
            if mw._project_root and not same_project
            else None
        )
        if hasattr(mw, "_curriculum_view"):
            mw._curriculum_view.set_project_context(root, previous_root)
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_project(root, 0)
        if hasattr(mw, "_project_transition") and not same_project:
            mw._project_transition.begin(root, previous_path=previous_root)
        mw._status_label.setText(f"导入中: {root}")
        from .workers import ImportWorker
        worker = ImportWorker(root, mw._db)
        self._active_import_worker = worker
        self._active_import_root = root
        self._active_import_request_epoch = request_epoch
        self._pending_import_result = None
        self._pending_import_error = None
        mw._import_worker = worker
        setattr(worker, "_debrief_request_pending", True)
        worker.progress.connect(
            lambda message, worker=worker: self._on_import_worker_progress(worker, message)
        )
        worker.finished_ok.connect(
            lambda pid, summary, worker=worker: self._on_import_worker_ok(
                worker, root, pid, summary
            )
        )
        worker.finished_err.connect(
            lambda msg, worker=worker: self._on_import_worker_err(worker, msg)
        )
        worker.finished.connect(
            lambda worker=worker: self._on_import_worker_finished(worker)
        )
        worker.start()

    def _on_import_worker_progress(self, worker, message: str) -> None:
        if (
            worker is not self._active_import_worker
            or self._queued_import_root is not None
            or self._queued_existing_project is not None
        ):
            return
        self._mw._status_label.setText(message)
        transition = getattr(self._mw, "_project_transition", None)
        if transition is not None:
            transition.set_progress(message)

    def _on_import_worker_ok(
        self,
        worker,
        root: Path,
        project_id: int,
        summary: dict,
    ) -> None:
        if worker is not self._active_import_worker:
            return
        self._pending_import_result = (root, project_id, summary)
        self._pending_import_error = None

    def _on_import_worker_err(self, worker, message: str) -> None:
        if worker is not self._active_import_worker:
            return
        self._pending_import_error = message
        self._pending_import_result = None

    def _on_import_worker_finished(self, worker) -> None:
        """Release a QThread only after Qt confirms its native run has ended."""
        setattr(worker, "_debrief_request_pending", False)
        if worker is not self._active_import_worker:
            return
        result = self._pending_import_result
        error = self._pending_import_error
        self._pending_import_result = None
        self._pending_import_error = None
        self._active_import_worker = None
        self._active_import_root = None
        active_request_epoch = self._active_import_request_epoch
        self._active_import_request_epoch = 0
        if self._mw._import_worker is worker:
            self._mw._import_worker = None
        queued = self._queued_import_root
        queued_request_epoch = self._queued_import_request_epoch
        queued_existing = self._queued_existing_project
        queued_existing_request_epoch = self._queued_existing_request_epoch
        queued_resume_lesson_id = self._queued_resume_lesson_id
        self._queued_import_root = None
        self._queued_import_request_epoch = 0
        self._queued_existing_project = None
        self._queued_existing_request_epoch = 0
        self._queued_resume_lesson_id = ""
        try:
            # A queued root means the learner changed their mind while this
            # worker was running. Keep any atomic index it completed, but never
            # publish the superseded project into the current UI.
            if (
                queued is None
                and queued_existing is None
                and self._project_request_is_current(active_request_epoch)
            ):
                if result is not None:
                    self.on_import_done(*result)
                elif error is not None:
                    self.on_import_err(error)
        finally:
            if queued_existing is not None:
                self._pending_import_root = None
                root, project = queued_existing
                schedule_owned_callback(
                    self._mw,
                    0,
                    lambda root=root, project=project,
                    lesson_id=queued_resume_lesson_id,
                    request_epoch=queued_existing_request_epoch:
                    self._activate_queued_existing_project(
                        root,
                        project,
                        lesson_id=lesson_id,
                        request_epoch=request_epoch,
                    ),
                )
            elif queued is not None:
                schedule_owned_callback(
                    self._mw,
                    0,
                    lambda root=queued, request_epoch=queued_request_epoch:
                    self.import_project(root, _request_epoch=request_epoch),
                )

    def _activate_queued_existing_project(
        self,
        root: Path,
        project: dict,
        *,
        lesson_id: str = "",
        request_epoch: int,
    ) -> None:
        """Publish the last indexed-project selection after an old scan exits."""
        if not self._project_request_is_current(request_epoch):
            logger.info("丢弃已过期的本地项目恢复请求: {}", root)
            return
        if not self._ensure_replayable_project_path(root):
            return
        self.load_project_from_db(project, show_course=True)
        self._resume_course_lesson(lesson_id)
        transition = getattr(self._mw, "_project_transition", None)
        if transition is not None:
            transition.finish("已恢复本地课程路线")
        self._mw._status_label.setText(
            f"已从本地索引恢复 {root.name} · 继续课程闯关"
        )

    def on_import_done(self, root: Path, project_id: int, summary: dict) -> None:
        mw = self._mw
        relocated_from = str(summary.get("relocated_from") or "").strip()
        logger.info(
            "on_import_done 触发: root={}, project_id={}, files={}, relocated_from={}",
            root, project_id, summary.get("files"), relocated_from,
        )
        try:
            if relocated_from:
                curriculum_planner.relocate_curriculum_project_path(
                    project_id,
                    relocated_from,
                    root,
                )
            # 先退休旧项目任务，再发布新项目上下文。
            self._activate_project_context(root, project_id)
            mw._concept_panel.set_concepts(mw._concepts)
            if hasattr(mw, "_repair_ribbon"):
                mw._repair_ribbon.set_project(
                    root,
                    count_project_concepts(mw._concepts),
                )
            # 导入完成后直接进入项目复盘路线。
            mw._curriculum_ctrl.show_curriculum(source_scan_current=True)
            mw._remember_workspace_view("curriculum")
            history_sources = int(summary.get("history_sources") or 0)
            source_text = f" · {history_sources} 个来源" if history_sources else ""
            if relocated_from:
                mw._status_label.setText(
                    f"已识别移动后的 {root.name} · 原有课程与学习进度已恢复"
                )
            else:
                mw._status_label.setText(
                    f"已导入 {root.name} · {summary['files']} 文件 · "
                    f"{summary['history_items']} 条 Agent 轨迹{source_text}"
                )
            # 异步生成知识负债
            proj = mw._db.get_project_by_path(str(root))
            if proj and proj.get("debt_summary"):
                self.show_debt(proj["debt_summary"])
            else:
                self.kick_debt_generation()
            if hasattr(mw, "_project_transition"):
                mw._project_transition.finish(
                    "原有课程与学习进度已恢复"
                    if relocated_from
                    else "复盘路线准备就绪"
                )
        except Exception:
            # Keep the completed local index and give the learner a visible
            # recovery route instead of sending a beginner to an unknown log.
            logger.exception("on_import_done 失败")
            try:
                mw._status_label.setText(
                    "项目索引已保留，但课程路线未能打开。回到项目入口后可以直接重试。"
                )
                if hasattr(mw, "_project_transition"):
                    mw._project_transition.abort("复盘路线打开失败")
                self._show_project_issue(
                    "课程路线暂时没有打开",
                    "项目文件和 Agent 轨迹已经完成索引，这次只是课程页面没有成功初始化。",
                    path_text=str(root),
                    recovery=(
                        "回到项目入口后重新选择这个项目即可复用本地索引，不会重新扫描；"
                        "如果仍然失败，再检查复盘模型连接。"
                    ),
                    failed_step=2,
                )
            except Exception:
                logger.exception("课程路线恢复诊断显示失败")
        finally:
            self._pending_import_root = None

    def on_import_err(self, msg: str) -> None:
        mw = self._mw
        if hasattr(mw, "_project_transition"):
            mw._project_transition.abort("项目导入失败")
        active_root = mw._project_root
        if hasattr(mw, "_curriculum_view"):
            mw._curriculum_view.set_project_context(active_root)
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_project(
                active_root,
                count_project_concepts(getattr(mw, "_concepts", []))
                if active_root is not None
                else 0,
            )
        self._show_project_issue(
            "项目接入失败",
            msg,
            path_text=str(self._pending_import_root or active_root or ""),
            recovery="项目没有写入复盘路线。可以重新拖入文件夹，或回到 agent 入口选择另一条项目记忆。",
            failed_step=2,
        )
        self._pending_import_root = None
        if active_root is not None:
            mw._status_label.setText(
                f"{active_root.name} 仍是当前项目 · 新项目接入失败，可重新选择"
            )
        else:
            mw._status_label.setText("项目接入失败 · 尚未切换当前项目")

    def latest_project(self) -> dict | None:
        rows = self._mw._db.list_projects()
        return rows[0] if rows else None

    def _ensure_replayable_project_path(self, root: Path) -> bool:
        if not root.exists():
            detail = f"找不到: {root}"
            recovery = (
                "这个 agent 记忆里的路径可能已经移动或删除。"
                "可以拖入新的项目文件夹重新建立复盘路径。"
            )
        elif not root.is_dir():
            detail = f"路径已不再是项目文件夹: {root}"
            recovery = (
                "这个路径现在是普通文件，无法恢复旧课程。"
                "请选择实际项目文件夹重新建立复盘路径。"
            )
        elif not project_scanner.has_code_files(root):
            detail = f"目录中没有可复盘的代码或文档: {root}"
            recovery = (
                "这个项目目录可能已被清空或代码已经移动。"
                "请拖入仍包含源码的项目文件夹重新建立复盘路径。"
            )
        else:
            return True
        self._show_project_issue(
            "项目线索已失效",
            detail,
            path_text=str(root),
            recovery=recovery,
            failed_step=0,
        )
        return False

    def load_project_from_db(self, proj: dict, *, show_course: bool = False) -> None:
        mw = self._mw
        root = Path(proj["path"])
        if not self._ensure_replayable_project_path(root):
            return
        self._activate_project_context(root, int(proj["id"]))
        if not show_course:
            mw._code_panel.set_project(root)
        mw._concept_panel.set_concepts(mw._concepts)
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_project(
                root,
                count_project_concepts(mw._concepts),
            )
        if hasattr(mw, "_curriculum_view"):
            mw._curriculum_view.set_project_context(root)
        if show_course:
            mw._curriculum_ctrl.show_curriculum()
            mw._remember_workspace_view("curriculum")
            mw._status_label.setText(f"已恢复 {root.name} · 继续课程闯关")
        if proj.get("debt_summary"):
            self.show_debt(proj["debt_summary"])

    def reimport_current(self) -> None:
        if self._mw._project_root:
            self.import_project(self._mw._project_root)

    # ===================== 知识负债 =====================

    def kick_debt_generation(self) -> None:
        mw = self._mw
        if not has_model_credentials(mw._cfg, mw._router):
            if hasattr(mw, "_repair_ribbon"):
                mw._repair_ribbon.set_debt_status("选择并连接复盘模型后自动生成知识负债摘要")
            mw._debt_banner.set_config_missing()
            mw._debt_banner.show()
            return
        active = getattr(mw, "_debt_worker", None)
        if active is not None and active.isRunning():
            return
        if getattr(mw, "_debt_full_text", ""):
            return
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_debt_status("正在生成知识负债摘要")
        if not mw._concepts:
            mw._debt_banner.hide()
            return
        mw._debt_banner.set_generating()
        mw._debt_banner.show()
        name = mw._project_root.name if mw._project_root else "项目"
        from .workers import DebtWorker
        worker = DebtWorker(mw._router, mw._concepts, name)
        self._stamp_project_worker(worker)
        worker.finished_ok.connect(
            lambda summary, worker=worker: self._dispatch_project_worker(
                worker, self.on_debt_ok, summary
            )
        )
        worker.finished_err.connect(
            lambda error, worker=worker: self._dispatch_project_worker(
                worker, self.on_debt_err, error
            )
        )
        mw._debt_worker = worker
        worker.start()

    def on_debt_ok(self, summary: str) -> None:
        mw = self._mw
        if mw._project_id is not None:
            mw._db.set_debt_summary(mw._project_id, summary)
        self.show_debt(summary)

    def on_debt_err(self, msg: str) -> None:
        if hasattr(self._mw, "_repair_ribbon"):
            self._mw._repair_ribbon.set_debt_status(f"知识负债生成失败: {msg[:120]}")
        self._mw._debt_banner.set_error(msg)
        self._mw._debt_banner.show()

    def show_debt(self, summary: str) -> None:
        mw = self._mw
        mw._debt_full_text = summary
        mw._debt_expanded = False
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_debt_summary(summary)
        mw._debt_banner.set_summary(summary, expanded=False)
        mw._debt_banner.hide()

    def toggle_debt_banner(self, _ev=None) -> None:
        mw = self._mw
        if not mw._debt_full_text:
            return
        mw._debt_expanded = not mw._debt_expanded
        if mw._debt_expanded:
            mw._debt_banner.set_summary(mw._debt_full_text, expanded=True)
            mw._debt_banner.show()
        else:
            self.show_debt(mw._debt_full_text)

    # ===================== Agent project picker =====================

    def on_agent_project_selected(self, path: str) -> None:
        self._select_agent_project(path)

    def on_agent_course_resume_requested(self, path: str, lesson_id: str) -> None:
        self._select_agent_project(path, resume_lesson_id=lesson_id)

    def _select_agent_project(
        self,
        path: str,
        *,
        resume_lesson_id: str = "",
    ) -> None:
        p = Path(path)
        if not self._ensure_replayable_project_path(p):
            return
        resolved = str(p.resolve())
        now = monotonic()
        last_selection = self._last_agent_selection
        if (
            last_selection is not None
            and last_selection[0] == resolved
            and now - last_selection[1] < 0.5
        ):
            logger.debug("忽略重复项目激活: {}", resolved)
            return
        self._last_agent_selection = (resolved, now)
        existing = self._mw._db.get_project_by_path(resolved)
        if existing is None and resolved != str(p):
            existing = self._mw._db.get_project_by_path(str(p))
        if existing is not None:
            request_epoch = self._next_project_request_epoch()
            active = self._active_import_worker
            if worker_is_active(active):
                self._queued_import_root = None
                self._queued_import_request_epoch = 0
                self._queued_existing_project = (Path(resolved), existing)
                self._queued_existing_request_epoch = request_epoch
                self._queued_resume_lesson_id = str(resume_lesson_id or "")
                request_stop = getattr(active, "request_stop", None)
                if callable(request_stop):
                    request_stop()
                else:
                    active.requestInterruption()
                transition = getattr(self._mw, "_project_transition", None)
                if transition is not None:
                    transition.begin(
                        Path(resolved),
                        previous_path=self._mw._project_root,
                    )
                self._mw._status_label.setText(
                    f"正在切换到 {p.name} · 正在结束当前项目扫描"
                )
                return
            self.load_project_from_db(existing, show_course=True)
            self._resume_course_lesson(resume_lesson_id)
            self._mw._status_label.setText(
                f"已从本地索引恢复 {p.name} · 需要更新时再使用重新扫描"
            )
            return
        self.import_project(p)

    def _resume_course_lesson(
        self,
        lesson_id: str,
        *,
        request_epoch: int | None = None,
    ) -> None:
        lesson_id = str(lesson_id or "").strip()
        if not lesson_id:
            return
        resume = getattr(self._mw._curriculum_view, "resume_course_lesson", None)
        if callable(resume):
            expected_epoch = (
                self._project_request_epoch
                if request_epoch is None
                else int(request_epoch)
            )
            project_id = getattr(self._mw, "_project_id", None)
            project_root = str(getattr(self._mw, "_project_root", "") or "")

            def resume_if_current() -> None:
                if (
                    not self._project_request_is_current(expected_epoch)
                    or getattr(self._mw, "_project_id", None) != project_id
                    or str(getattr(self._mw, "_project_root", "") or "")
                    != project_root
                ):
                    logger.info("丢弃已过期的课程关卡恢复请求: {}", lesson_id)
                    return
                resume(lesson_id)

            schedule_owned_callback(
                self._mw,
                0,
                resume_if_current,
            )

    def on_session_unavailable(self, _agent_name: str, message: str) -> None:
        mw = self._mw
        mw._status_label.setText(message)
        schedule_owned_callback(
            mw,
            3000,
            lambda: mw._status_label.setText(
                "准备就绪。选你的 agent，或直接拖项目文件夹。"
            ),
        )

    def _show_project_issue(
        self,
        title: str,
        detail: str,
        *,
        path_text: str = "",
        recovery: str = "拖入包含代码的项目文件夹，或回到 agent 列表选择另一条项目记忆。",
        failed_step: int = 1,
    ) -> None:
        dialog = ProjectImportIssueDialog(
            title,
            detail,
            path_text=path_text,
            recovery=recovery,
            failed_step=failed_step,
            parent=self._mw,
        )
        dialog.exec()
