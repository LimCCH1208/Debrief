"""ImportController — 项目导入 + 拖拽 + 知识负债摘要.

从 MainWindow 抽出来的业务逻辑层. MainWindow 只保留 Qt 事件入口
(dragEnterEvent / dropEvent / nativeEvent), 实际处理委托给本类.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from ..engine import project_scanner
from ..ui import theme
from ..ui.import_issue_dialog import ProjectImportIssueDialog

if TYPE_CHECKING:
    from ..ui.main_window import MainWindow


class ImportController:
    """处理: 项目导入 / 拖拽 / 知识负债 / agent 项目选择."""

    def __init__(self, mw: "MainWindow"):
        self._mw = mw
        self._pending_import_root: Path | None = None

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

    def import_project(self, path: Path) -> None:
        mw = self._mw
        logger.info("import_project 触发: {}", path)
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
        self._pending_import_root = root
        previous_root = mw._project_root if mw._project_root and mw._project_root != root else None
        if hasattr(mw, "_curriculum_view"):
            mw._curriculum_view.set_project_context(root, previous_root)
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_project(root, 0)
        if hasattr(mw, "_project_transition"):
            mw._project_transition.begin(root, previous_path=previous_root)
        mw._status_label.setText(f"导入中: {root}")
        from .workers import ImportWorker
        mw._import_worker = ImportWorker(root, mw._db)
        mw._import_worker.progress.connect(mw._status_label.setText)
        mw._import_worker.finished_ok.connect(
            lambda pid, summary: self.on_import_done(root, pid, summary)
        )
        mw._import_worker.finished_err.connect(self.on_import_err)
        mw._import_worker.start()

    def on_import_done(self, root: Path, project_id: int, summary: dict) -> None:
        mw = self._mw
        logger.info(
            "on_import_done 触发: root={}, project_id={}, files={}",
            root, project_id, summary.get("files"),
        )
        try:
            # 重置先于 set_project, 因为 set_project → open_file → line_focused 会把 _current_ctx 设上
            mw._current_session_id = None
            mw._current_ctx = None
            mw._curriculum = None  # 切项目要清旧课程
            mw._chat_panel.clear()
            mw._project_id = project_id
            mw._project_root = root
            mw._concepts = mw._db.list_concepts(project_id)
            mw._code_panel.set_project(root)
            mw._concept_panel.set_concepts(mw._concepts)
            if hasattr(mw, "_repair_ribbon"):
                mw._repair_ribbon.set_project(root, len(mw._concepts))
            # 导入完成默认直接进课程页 (AI 老师带着走 = 主路径)
            mw._curriculum_ctrl.show_curriculum()
            mw._status_label.setText(
                f"已导入 {root.name} · {summary['files']} 文件 · {summary['concepts_total']} 概念 · "
                f"{summary['history_items']} 条历史对话 — 老师正在为你备课"
            )
            # 异步生成知识负债
            proj = mw._db.get_project_by_path(str(root))
            if proj and proj.get("debt_summary"):
                self.show_debt(proj["debt_summary"])
            else:
                self.kick_debt_generation()
            if hasattr(mw, "_project_transition"):
                mw._project_transition.finish("课程 cockpit 准备就绪")
        except Exception:
            # Hotfix 2: 不再强制切 split_view, 让 show_curriculum 自己的 try/except 显示错误页
            # 至少在 status bar 提示用户去看日志
            logger.exception("on_import_done 失败")
            try:
                mw._status_label.setText("导入完成但课程页打开失败, 查看日志")
                if hasattr(mw, "_project_transition"):
                    mw._project_transition.abort("课程页打开失败")
            except Exception:
                pass
        finally:
            self._pending_import_root = None

    def on_import_err(self, msg: str) -> None:
        if hasattr(self._mw, "_project_transition"):
            self._mw._project_transition.abort("项目导入失败")
        self._show_project_issue(
            "项目接入失败",
            msg,
            path_text=str(self._pending_import_root or self._mw._project_root or ""),
            recovery="项目没有被写入课程路径。可以重新拖入文件夹，或回到 agent 入口选择另一条项目记忆。",
            failed_step=2,
        )
        self._pending_import_root = None
        self._mw._status_label.setText("导入失败")

    def latest_project(self) -> dict | None:
        rows = self._mw._db.list_projects()
        return rows[0] if rows else None

    def load_project_from_db(self, proj: dict) -> None:
        mw = self._mw
        root = Path(proj["path"])
        if not root.exists():
            return
        mw._project_id = int(proj["id"])
        mw._project_root = root
        mw._concepts = mw._db.list_concepts(mw._project_id)
        mw._code_panel.set_project(root)
        mw._concept_panel.set_concepts(mw._concepts)
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_project(root, len(mw._concepts))
        if hasattr(mw, "_curriculum_view"):
            mw._curriculum_view.set_project_context(root)
        mw._show_page(mw._split_view)
        if proj.get("debt_summary"):
            self.show_debt(proj["debt_summary"])

    def reimport_current(self) -> None:
        if self._mw._project_root:
            self.import_project(self._mw._project_root)

    # ===================== 知识负债 =====================

    def kick_debt_generation(self) -> None:
        mw = self._mw
        if not mw._cfg.get("api_key"):
            if hasattr(mw, "_repair_ribbon"):
                mw._repair_ribbon.set_debt_status("配置 API Key 后自动生成知识负债摘要")
            mw._debt_banner.setText(
                "<b>知识负债</b>：配置 API Key 后将自动生成。"
                "  <a href='#'>打开设置</a>"
            )
            if not mw._debt_link_wired:
                mw._debt_banner.linkActivated.connect(lambda _l: mw._open_settings())
                mw._debt_link_wired = True
            mw._debt_banner.show()
            return
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_debt_status("正在生成知识负债摘要")
        mw._debt_banner.setText("⏳ 正在生成知识负债摘要…")
        mw._debt_banner.hide()
        if not mw._concepts:
            return
        name = mw._project_root.name if mw._project_root else "项目"
        from .workers import DebtWorker
        mw._debt_worker = DebtWorker(mw._router, mw._concepts, name)
        mw._debt_worker.finished_ok.connect(self.on_debt_ok)
        mw._debt_worker.finished_err.connect(self.on_debt_err)
        mw._debt_worker.start()

    def on_debt_ok(self, summary: str) -> None:
        mw = self._mw
        if mw._project_id is not None:
            mw._db.set_debt_summary(mw._project_id, summary)
        self.show_debt(summary)

    def on_debt_err(self, msg: str) -> None:
        if hasattr(self._mw, "_repair_ribbon"):
            self._mw._repair_ribbon.set_debt_status(f"知识负债生成失败: {msg[:120]}")
        self._mw._debt_banner.setText(f"⚠️ 知识负债生成失败: {msg[:200]}")
        self._mw._debt_banner.show()

    def show_debt(self, summary: str) -> None:
        mw = self._mw
        mw._debt_full_text = summary
        mw._debt_expanded = False
        first_line = summary.strip().splitlines()[0] if summary.strip() else ""
        first_line = first_line.replace("**", "").replace("*", "").replace("`", "")
        if len(first_line) > 90:
            first_line = first_line[:88] + "…"
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_debt_summary(summary)
        mw._debt_banner.setText(
            f"<b>📋 知识负债</b>  <span style='color:{theme.FG_DIM}'>{first_line}</span>  "
            f"<span style='color:{theme.FG_FAINT}'>(点击展开)</span>"
        )
        mw._debt_banner.setToolTip(summary)
        mw._debt_banner.setMaximumHeight(34)
        mw._debt_banner.setWordWrap(False)
        mw._debt_banner.hide()

    def toggle_debt_banner(self, _ev=None) -> None:
        mw = self._mw
        if not mw._debt_full_text:
            return
        mw._debt_expanded = not mw._debt_expanded
        if mw._debt_expanded:
            mw._debt_banner.setMaximumHeight(16777215)
            mw._debt_banner.setWordWrap(True)
            from ..ui.main_window import _mini_md_to_html
            mw._debt_banner.setText(
                f"<b>📋 知识负债</b>  <span style='color:{theme.FG_FAINT}'>(点击折叠)</span><br/>"
                f"{_mini_md_to_html(mw._debt_full_text)}"
            )
            mw._debt_banner.show()
        else:
            self.show_debt(mw._debt_full_text)

    # ===================== Agent project picker =====================

    def on_agent_project_selected(self, path: str) -> None:
        p = Path(path)
        if not p.exists():
            self._show_project_issue(
                "项目线索已失效",
                f"找不到: {path}",
                path_text=path,
                recovery="这个 agent 记忆里的路径可能已经移动或删除。可以拖入新的项目文件夹重新建立复盘路径。",
                failed_step=0,
            )
            return
        self.import_project(p)

    def on_session_unavailable(self, _agent_name: str, message: str) -> None:
        mw = self._mw
        mw._status_label.setText(message)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(3000, lambda: mw._status_label.setText(
            "准备就绪。选你的 agent，或直接拖项目文件夹。"
        ))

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
