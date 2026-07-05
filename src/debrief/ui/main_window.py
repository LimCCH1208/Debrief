"""debrief 主窗口 — UI 构造 + Qt event handlers, 业务逻辑全部走 controller."""
from __future__ import annotations

import os
import platform
import re
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QThread, QTimer
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent, QFont
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect, QLabel, QMainWindow, QSplitter, QStackedWidget, QStatusBar,
    QVBoxLayout, QWidget,
)
from loguru import logger

from ..app.chat_controller import ChatController
from ..app.curriculum_controller import CurriculumController
from ..app.import_controller import ImportController
from ..app.workers import (
    CurriculumSkeletonWorker, DailySummaryWorker, DebtWorker,
    ImportWorker, TaglineWorker,
)
from ..core.llm_router import LLMConfig, LLMRouter
from ..data.config_store import ConfigManager
from ..data.db import DB
from ..engine import agent_icons, agent_discovery, project_namer
from ..util.line_context import LineContext
from . import theme
from .agent_discovery_view import AgentDiscoveryView
from .app_navigation_rail import AppNavigationRail
from .calendar_panel import CalendarPanel, DaySummaryDialog
from .chat_panel import ChatPanel
from .code_panel import CodePanel
from .concept_panel import ConceptPanel
from .exercise_panel import ExercisePanel
from .icon_loader import load_icon
from .project_transition import ProjectTransitionOverlay
from .repair_context_ribbon import RepairContextRibbon
from .settings_dialog import SettingsDialog
from .shell_status_rail import ShellStatusRail, StatusTextMirror


class MainWindow(QMainWindow):
    def __init__(self, config: ConfigManager, db: DB):
        super().__init__()
        self.setWindowTitle("debrief — AI 时代的代码复盘平台")
        self.resize(1400, 900)
        self.setAcceptDrops(True)

        self._cfg = config
        self._db = db
        self._router = LLMRouter(self._build_llm_config())
        self._cfg.subscribe(self._on_config_changed)

        self._project_id: int | None = None
        self._project_root: Path | None = None
        self._concepts: list[dict] = []
        self._current_session_id: int | None = None
        self._current_ctx: LineContext | None = None
        self._debt_link_wired = False
        self._current_lesson_id: str | None = None  # Task A: 跟踪用户当前看的 lesson, lesson worker 完成时判断是否抢焦点

        # Controllers — 业务逻辑层, 拆 MainWindow 到 3 个内聚模块
        self._import_ctrl = ImportController(self)
        self._chat_ctrl = ChatController(self)
        self._curriculum_ctrl = CurriculumController(self)

        # --- menubar (only Settings) ---
        menubar = self.menuBar()
        m = menubar.addMenu("文件")
        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self._open_settings)
        m.addAction(act_settings)
        act_reimport = QAction("重新扫描当前项目", self)
        act_reimport.triggered.connect(self._import_ctrl.reimport_current)
        m.addAction(act_reimport)

        m_view = menubar.addMenu("视图")
        # Workflow B+: 4 个视图 QAction 挂 SVG QIcon, 给纯文字菜单加视觉锚点
        # 已有 SVG: robot / book / message-circle / clock-3 (assets/icons/)
        act_my_agent = QAction("我的 agent", self)
        try:
            act_my_agent.setIcon(load_icon("robot", 14, theme.FG))
        except Exception:
            logger.exception("act_my_agent SVG 加载失败, 用纯文字")
        act_my_agent.triggered.connect(self._show_agent_view)
        m_view.addAction(act_my_agent)

        act_curriculum = QAction("课程 (AI 带你学)", self)
        try:
            act_curriculum.setIcon(load_icon("book", 14, theme.FG))
        except Exception:
            logger.exception("act_curriculum SVG 加载失败, 用纯文字")
        act_curriculum.triggered.connect(self._curriculum_ctrl.show_curriculum)
        m_view.addAction(act_curriculum)

        act_split = QAction("代码 + 聊天 (按需问)", self)
        try:
            act_split.setIcon(load_icon("message-circle", 14, theme.FG))
        except Exception:
            logger.exception("act_split SVG 加载失败, 用纯文字")
        act_split.triggered.connect(self._show_split_view)
        m_view.addAction(act_split)

        act_calendar = QAction("日历复盘", self)
        try:
            act_calendar.setIcon(load_icon("clock-3", 14, theme.FG))
        except Exception:
            logger.exception("act_calendar SVG 加载失败, 用纯文字")
        act_calendar.triggered.connect(self._open_calendar)
        m_view.addAction(act_calendar)

        # Workflow D: 知识树视图 — 黄金树仪式感
        act_tree = QAction("知识树 (概念修复地图)", self)
        try:
            act_tree.setIcon(load_icon("book", 14, theme.FG))
        except Exception:
            logger.exception("act_tree SVG 加载失败, 用纯文字")
        act_tree.triggered.connect(self._show_knowledge_tree)
        m_view.addAction(act_tree)

        # --- central stack: app navigation rail + AgentDiscoveryView | split view | curriculum view ---
        self._shell_root = QWidget()
        self._shell_root.setObjectName("AppShellRoot")
        shell_layout = QVBoxLayout(self._shell_root)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        self.setCentralWidget(self._shell_root)

        self._app_nav = AppNavigationRail()
        self._app_nav.view_selected.connect(self._on_navigation_selected)
        shell_layout.addWidget(self._app_nav)

        self._stack = QStackedWidget()
        shell_layout.addWidget(self._stack, 1)

        self._agent_view = AgentDiscoveryView()
        self._agent_view.project_selected.connect(self._import_ctrl.on_agent_project_selected)
        self._agent_view.session_unavailable.connect(self._import_ctrl.on_session_unavailable)
        self._stack.addWidget(self._agent_view)

        self._split_view = self._build_split_view()
        self._stack.addWidget(self._split_view)

        # Workflow E: XP memory, mounted after the status bar exists.
        self._total_xp = 0
        self._home_widget = None

        # Step 2f: 课程大纲 view (第 2 页)
        from .curriculum_view import CurriculumView
        self._curriculum_view = CurriculumView()
        self._curriculum_view.code_ref_clicked.connect(self._curriculum_ctrl.on_curriculum_code_ref)
        self._curriculum_view.exercise_submitted.connect(self._curriculum_ctrl.on_exercise_submitted)
        self._curriculum_view.lesson_completed.connect(self._curriculum_ctrl.on_lesson_completed)
        self._curriculum_view.ask_chat.connect(self._curriculum_ctrl.on_lesson_ask_chat)
        self._curriculum_view.regenerate_requested.connect(self._curriculum_ctrl.regenerate_curriculum)
        self._curriculum_view.lesson_open_requested.connect(self._curriculum_ctrl.on_lesson_open_requested)
        self._curriculum_view.inline_review_submitted.connect(self._curriculum_ctrl.on_inline_review_submitted)
        self._stack.addWidget(self._curriculum_view)
        self._calendar_panel: CalendarPanel | None = None
        self._project_transition = ProjectTransitionOverlay(self._stack)
        self._project_transition.setGeometry(self._stack.rect())
        self._curriculum: object = None  # Curriculum
        self._curriculum_worker = None
        self._lesson_workers: dict[str, QThread] = {}
        self._grade_workers: dict[str, QThread] = {}

        # 异步扫 agent 填卡片 (启动一瞬别卡)
        QTimer.singleShot(50, self._refresh_agents)

        # 启动总显示 agent 选择页 — 让用户每次都从「找老师」入口走起.
        # 历史项目通过 agent_view 的 5 张卡片 + 列表能直接找到, 不丢失.
        self._stack.setCurrentWidget(self._agent_view)
        self._sync_navigation_for_widget(self._agent_view)

        # --- statusbar ---
        sb = QStatusBar()
        sb.setSizeGripEnabled(False)
        sb.setMinimumHeight(42)
        sb.setStyleSheet(
            f"QStatusBar {{ background: {theme.BG_DEEPEST}; border-top: 1px solid {theme.BORDER_SOFT}; }}"
            "QStatusBar::item { border: 0; }"
        )
        self.setStatusBar(sb)
        self._shell_status = ShellStatusRail()
        sb.addWidget(self._shell_status, 1)
        self._status_label = StatusTextMirror("准备就绪。选你的 agent，或直接拖项目文件夹。", self)
        self._status_label.hide()
        self._status_label.text_changed.connect(self._shell_status.set_status)
        self._shell_status.set_status(self._status_label.text())
        self._debt_label = StatusTextMirror("", self)
        self._debt_label.hide()
        self._debt_label.setStyleSheet(f"color: {theme.FG_DIM};")
        self._debt_label.text_changed.connect(self._shell_status.set_debt)
        try:
            from .home_widget import HomeWidget
            self._home_widget = HomeWidget(self)
            sb.addPermanentWidget(self._home_widget)
        except Exception:
            logger.exception("HomeWidget 初始化失败")
            self._home_widget = None

        # Hotfix 4: 最简方案 — 先 setStyleSheet (GLOBAL_QSS 已删 QWidget font-family),
        # 再统一 setFont. 不再用多个 setStyleSheet 反复设, 避免渲染 bug.
        self.setStyleSheet(theme.GLOBAL_QSS)

        _font_family = "PingFang SC" if platform.system().lower() == "darwin" else "Microsoft YaHei"
        _zh_font = QFont(_font_family, 10)  # 用主 face 名 (无 UI 后缀, 兼容性最好)
        self.setFont(_zh_font)
        self.menuBar().setFont(_zh_font)
        # 给所有现存 QAction 强制 setFont (Qt 6 QMenuBar item 可能从 action 拿 font)
        for action in self.menuBar().actions():
            action.setFont(_zh_font)
            if action.menu() is not None:
                action.menu().setFont(_zh_font)
                for sub_action in action.menu().actions():
                    sub_action.setFont(_zh_font)

        self._import_worker: ImportWorker | None = None
        self._debt_worker: DebtWorker | None = None
        self._tagline_worker: TaglineWorker | None = None
        self._page_anims: list[QPropertyAnimation] = []

    # ------------------ UI 构造 ------------------

    def _build_split_view(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self._repair_ribbon = RepairContextRibbon()
        self._repair_ribbon.hide()
        self._repair_ribbon.mousePressEvent = self._import_ctrl.toggle_debt_banner  # type: ignore
        v.addWidget(self._repair_ribbon)

        # 顶部 debt banner — 单行折叠 + tooltip 看全文 + 点击展开/折叠
        self._debt_banner = QLabel("")
        self._debt_banner.setWordWrap(False)
        self._debt_banner.setTextFormat(Qt.TextFormat.RichText)
        self._debt_banner.setStyleSheet(
            f"background: {theme.BG_PANEL}; color: {theme.FG}; "
            f"padding: 6px 14px; border-bottom: 1px solid {theme.BORDER};"
        )
        self._debt_banner.setMaximumHeight(34)
        self._debt_banner.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self._debt_banner.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._debt_banner.setAccessibleName("知识负债摘要 (折叠)")
        self._debt_banner.hide()
        self._debt_full_text = ""
        self._debt_expanded = False
        self._debt_banner.mousePressEvent = self._import_ctrl.toggle_debt_banner  # type: ignore
        v.addWidget(self._debt_banner)

        outer = QSplitter(Qt.Orientation.Vertical)
        top = QSplitter(Qt.Orientation.Horizontal)
        bot = QSplitter(Qt.Orientation.Horizontal)

        self._code_panel = CodePanel()
        self._chat_panel = ChatPanel()
        self._exercise = ExercisePanel()
        self._exercise.attempt_finished.connect(self._on_exercise_finished)
        self._concept_panel = ConceptPanel()

        # Step 2e+: 防止 splitter 因内容尺寸变化而抖动 (长代码行挤窄 chat 区)
        # 每个 panel minimumWidth=0, sizeHint 不传播, 完全靠 splitter stretch / 用户拖动决定
        for w in (self._code_panel, self._chat_panel, self._exercise, self._concept_panel):
            w.setMinimumWidth(0)

        top.addWidget(self._code_panel)
        top.addWidget(self._chat_panel)
        top.setStretchFactor(0, 3)
        top.setStretchFactor(1, 2)
        top.setChildrenCollapsible(False)
        # 显式指定初始 sizes (像素), splitter 后续不再根据 sizeHint 自动调整
        top.setSizes([900, 600])

        bot.addWidget(self._exercise)
        bot.addWidget(self._concept_panel)
        bot.setStretchFactor(0, 3)
        bot.setStretchFactor(1, 2)
        bot.setChildrenCollapsible(False)
        bot.setSizes([900, 600])

        outer.addWidget(top)
        outer.addWidget(bot)
        outer.setStretchFactor(0, 4)
        outer.setStretchFactor(1, 1)
        outer.setChildrenCollapsible(False)
        outer.setSizes([720, 180])

        v.addWidget(outer)

        # 信号连接 — 全部走 controller
        self._code_panel.line_focused.connect(self._chat_ctrl.on_line_focused)
        self._chat_panel.user_sent.connect(self._chat_ctrl.on_user_question)
        self._chat_panel.assistant_finished.connect(self._chat_ctrl.on_assistant_done)
        self._chat_panel.explain_line_requested.connect(self._chat_ctrl.on_explain_line_requested)
        self._chat_panel.expansion_requested.connect(self._chat_ctrl.on_expansion_requested)
        self._concept_panel.concept_clicked.connect(self._chat_ctrl.on_concept_clicked)
        self._concept_panel.concept_ask_ai.connect(self._chat_ctrl.on_concept_ask_ai)

        return wrap

    # ------------------ Drag & Drop ------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                if u.isLocalFile() and Path(u.toLocalFile()).is_dir():
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if self._import_ctrl.handle_drop_urls(event.mimeData().urls()):
            event.acceptProposedAction()

    # ------------------ Win32 WM_DROPFILES fallback ------------------
    # 兼容老式 Win32 drag-drop 协议 (Explorer/legacy apps 仍在用)。
    # Qt 默认只走 OLE IDropTarget; 我们额外注册 DragAcceptFiles 让 WM_DROPFILES 也能进。
    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "_project_transition"):
            self._project_transition.setGeometry(self._stack.rect())
        if not getattr(self, "_dropfiles_ready", False):
            try:
                import ctypes
                ctypes.windll.shell32.DragAcceptFiles(int(self.winId()), True)
                self._dropfiles_ready = True
            except Exception:
                pass

    def nativeEvent(self, eventType, message):
        try:
            et = eventType.data().decode() if hasattr(eventType, "data") else str(eventType)
        except Exception:
            et = str(eventType)
        if "windows_generic_MSG" in et or "windows_dispatcher_MSG" in et:
            import ctypes
            from ctypes import wintypes
            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                    ("wParam", wintypes.WPARAM), ("lParam", wintypes.LPARAM),
                    ("time", wintypes.DWORD), ("pt_x", wintypes.LONG), ("pt_y", wintypes.LONG),
                ]
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(MSG)).contents
            except Exception:
                return super().nativeEvent(eventType, message)
            WM_DROPFILES = 0x0233
            if msg.message == WM_DROPFILES:
                try:
                    self._import_ctrl.handle_wm_dropfiles(msg.wParam)
                except Exception:
                    logger.exception("WM_DROPFILES 处理失败")
                return True, 0
        return super().nativeEvent(eventType, message)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_project_transition"):
            self._project_transition.setGeometry(self._stack.rect())

    # ------------------ 配置 ------------------

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self._cfg, self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self._router.update_config(self._build_llm_config())

    def _build_llm_config(self) -> LLMConfig:
        return LLMConfig(
            model=str(self._cfg.get("model", "openai/gemini-2.5-pro")),
            api_key=str(self._cfg.get("api_key") or "") or None,
            api_base=str(self._cfg.get("api_base") or "") or None,
            max_tokens=int(self._cfg.get("max_tokens", 2048)),
            temperature=float(self._cfg.get("temperature", 0.3)),
        )

    def _on_config_changed(self, changed: dict) -> None:
        if any(k in changed for k in ("model", "api_key", "api_base", "max_tokens", "temperature")):
            self._router.update_config(self._build_llm_config())

    # ------------------ App-shell navigation ------------------

    def _show_page(self, widget: QWidget, *, duration_ms: int = 180) -> None:
        """Switch central stack pages with a brief material fade."""
        self._sync_navigation_for_widget(widget)
        if self._stack.currentWidget() is widget:
            return
        self._stack.setCurrentWidget(widget)
        if theme.reduce_motion_enabled() or duration_ms <= 0:
            return
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.56)
        widget.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(0.56)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            widget.setGraphicsEffect(None)
            if anim in self._page_anims:
                self._page_anims.remove(anim)

        anim.finished.connect(_cleanup)
        self._page_anims.append(anim)
        anim.start()

    def _sync_navigation_for_widget(self, widget: QWidget) -> None:
        if not hasattr(self, "_app_nav"):
            return
        if getattr(self, "_project_root", None) is not None:
            self._app_nav.set_project_context(self._project_root.name)
        else:
            self._app_nav.set_project_context(None)
        if widget is getattr(self, "_agent_view", None):
            self._app_nav.set_current("agent")
        elif widget is getattr(self, "_curriculum_view", None):
            self._app_nav.set_current("curriculum")
        elif widget is getattr(self, "_split_view", None):
            self._app_nav.set_current("split")
        elif widget is getattr(self, "_knowledge_tree_view", None):
            self._app_nav.set_current("knowledge")
        elif widget is getattr(self, "_calendar_panel", None):
            self._app_nav.set_current("calendar")

    def _on_navigation_selected(self, key: str) -> None:
        if key == "agent":
            self._show_agent_view()
        elif key == "curriculum":
            self._curriculum_ctrl.show_curriculum()
        elif key == "split":
            self._show_split_view()
        elif key == "knowledge":
            self._show_knowledge_tree()
        elif key == "calendar":
            self._open_calendar()

    # ------------------ v0.3: 我的 agent 入口 ------------------

    def _refresh_agents(self) -> None:
        """后台扫 5 家 agent 填卡片. 注: 内部 IO, 但都是 ~/.claude 级目录, 总和 <100ms."""
        try:
            # force=True 保证每次启动都重新解析最新 logo (assets/agents/ 改动会被及时反映)
            icons = agent_icons.ensure_all_icons(force=True)
        except Exception:
            logger.exception("agent_icons 生成失败")
            icons = {}
        try:
            agents = agent_discovery.discover_all(icons)
        except Exception:
            logger.exception("agent_discovery 失败")
            agents = []
        self._agent_view.set_agents(agents)
        total = sum(a.project_count for a in agents)
        logger.info("agent 扫描: {} 家 / {} 个项目", len(agents), total)
        # 后台让 LLM 给没缓存的项目起中文标签
        self._kick_off_tagline_worker()

    def _kick_off_tagline_worker(self) -> None:
        """收集所有项目路径, 跳掉已缓存的, 剩下喂给 TaglineWorker."""
        if self._tagline_worker and self._tagline_worker.isRunning():
            return
        cached = project_namer.load_cache()
        all_paths = self._agent_view.all_project_paths()
        need = [
            p for p in all_paths
            if not project_namer.cache_entry_is_complete(cached.get(p))
        ]
        if not need:
            return
        if not (self._router.config.api_key or os.environ.get("OPENAI_API_KEY")):
            logger.info("没 LLM key, 跳过 tagline 生成")
            return
        logger.info("tagline 待生成: {} 个", len(need))
        self._tagline_worker = TaglineWorker(self._router, need)
        self._tagline_worker.one_done.connect(self._on_tagline_done)
        self._tagline_worker.start()

    def _on_tagline_done(self, path: str, tagline: str) -> None:
        self._agent_view.apply_taglines({path: tagline})

    def _show_agent_view(self) -> None:
        self._show_page(self._agent_view)

    def _show_split_view(self) -> None:
        if self._project_id is None:
            self._status_label.setText("先在「我的 agent」选个项目, 再切代码面板")
            self._sync_navigation_for_widget(self._stack.currentWidget())
            return
        self._show_page(self._split_view)

    def _show_knowledge_tree(self) -> None:
        """Workflow D: 切到黄金树知识树视图.

        - lazy import + lazy create (首次切才建)
        - 每次切都重新 load_data + play_entrance (用户随时看最新状态)
        """
        if not hasattr(self, "_knowledge_tree_view") or self._knowledge_tree_view is None:
            from .knowledge_tree_view import KnowledgeTreeView
            self._knowledge_tree_view = KnowledgeTreeView()
            self._knowledge_tree_view.back_to_main.connect(self._show_split_view)
            self._stack.addWidget(self._knowledge_tree_view)
        try:
            self._knowledge_tree_view.load_data(self)
        except Exception:
            logger.exception("知识树 load_data 失败")
        self._show_page(self._knowledge_tree_view)
        # 等 stack 切换 + paint 一帧后再放动画, 避免初帧黑屏闪
        QTimer.singleShot(80, self._knowledge_tree_view.play_entrance)

    # ------------------ v0.2: 练习区落库 ------------------
    def _on_exercise_finished(self, code: str, stdout: str, stderr: str, exit_code: int, elapsed_ms: int) -> None:
        try:
            self._db.add_exercise_attempt(self._current_session_id, code, stdout, stderr, exit_code, elapsed_ms)
        except Exception:
            logger.exception("练习记录写库失败")

    # ------------------ v0.2: 日历复盘 ------------------
    def _open_calendar(self) -> None:
        if self._calendar_panel is None:
            self._calendar_panel = CalendarPanel()
            self._calendar_panel.day_clicked.connect(lambda d: self._show_day_summary(d, self))
            self._stack.addWidget(self._calendar_panel)
        rows = self._db.list_active_days(self._project_id)
        self._calendar_panel.set_activity(rows)
        self._status_label.setText("复盘轨迹已更新。点一个日期查看当天总结。")
        self._show_page(self._calendar_panel)

    def _show_day_summary(self, date_str: str, parent_dialog) -> None:
        dlg = DaySummaryDialog(date_str, parent_dialog)
        existing = self._db.get_daily_summary(self._project_id, date_str)
        msgs = self._db.get_messages_for_day(self._project_id, date_str, limit=80)
        # session 计数: 用消息集去重
        sessions = len({m.get("file_path", "") + str(m.get("line", "")) for m in msgs if m.get("file_path")})
        dlg.set_meta(sessions, len(msgs))

        if existing and existing.get("summary"):
            dlg.set_summary(existing["summary"])
            dlg._regen.clicked.connect(lambda: self._generate_summary_for(date_str, msgs, dlg))
        else:
            if not msgs:
                dlg.set_summary("")
                dlg._regen.setEnabled(False)
            elif not self._cfg.get("api_key"):
                dlg.set_summary("⚠ 配置 API Key 后才能生成 LLM 总结")
            else:
                dlg.set_summary("⏳ 正在生成总结...")
                dlg._regen.clicked.connect(lambda: self._generate_summary_for(date_str, msgs, dlg))
                self._generate_summary_for(date_str, msgs, dlg)
        dlg.exec()

    def _generate_summary_for(self, date_str: str, day_messages: list[dict], dlg) -> None:
        worker = DailySummaryWorker(self._router, date_str, day_messages)
        worker.finished_ok.connect(lambda s: self._on_daily_ok(date_str, s, day_messages, dlg))
        worker.finished_err.connect(lambda e: dlg.set_summary(f"⚠ 生成失败: {e[:200]}"))
        worker.start()
        # 持引用避免被 gc
        self._last_daily_worker = worker

    def _on_daily_ok(self, date_str: str, summary: str, day_messages: list[dict], dlg) -> None:
        dlg.set_summary(summary)
        sessions = len({m.get("file_path", "") + str(m.get("line", "")) for m in day_messages if m.get("file_path")})
        try:
            self._db.upsert_daily_summary(
                self._project_id, date_str, summary,
                sessions, len(day_messages),
                self._db.count_concepts_learned_on(self._project_id, date_str),
            )
        except Exception:
            logger.exception("写 daily_summary 失败")


def _word_match(needle: str, haystack: str) -> bool:
    """精准匹配 — 用 \\b 词边界, 避免 "for" 匹配 "before"、"class" 匹配 "classmethod".

    - 长度 < 3 的 token 跳过 (避免 "re"/"id"/"os" 这种短 import 名误命中)
    - 含空格 / 点的 token (如 "async def X" / "typing.X") 走 re.escape + \\b 边界
    - 普通标识符走 \\b{needle}\\b 标准词边界

    用 Python re 的 \\b 而不是手写 _is_word_char + 双向滑动, 代码更短更清晰.
    """
    if not needle:
        return False
    if len(needle) < 3 and " " not in needle and "." not in needle:
        return False
    # \b 在 Python 视字母 / 数字 / 下划线为 word char
    # 对于 "typing.X", re.escape 把 . 转义为 \\.; \b 在 X 后面仍按词边界判
    pattern = rf"\b{re.escape(needle)}\b"
    return re.search(pattern, haystack) is not None


def _mini_md_to_html(md: str) -> str:
    """极简 markdown → html：仅 **bold** + `code` + 列表 + 换行。"""
    out = md
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    lines = []
    for raw in out.split("\n"):
        s = raw.rstrip()
        if s.lstrip().startswith("- "):
            lines.append(f"• {s.lstrip()[2:]}")
        else:
            lines.append(s)
    return "<br/>".join(lines)
