"""Render deterministic UI scenes for visual review.

Run with ``QT_QPA_PLATFORM=offscreen .venv/bin/python tools/render_ui_scenes.py``.
"""
from __future__ import annotations

from copy import deepcopy
import os
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
_AUDIT_RUNTIME = Path("/private/tmp/debrief-ui-audit")
os.environ.setdefault("APPDATA", str(_AUDIT_RUNTIME))
os.environ.setdefault("DEBRIEF_DATA_DIR", str(_AUDIT_RUNTIME / "app-data"))
os.environ.setdefault("DEBRIEF_USE_KEYCHAIN", "0")

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from debrief.data.config_store import ConfigManager
from debrief.core.model_catalog import DiscoveryResult, ModelOption
from debrief.data.db import DB
from debrief.engine import agent_icons
from debrief.engine.agent_discovery import AgentInfo, AgentProject
from debrief.engine.curriculum_planner import CodeRef, Curriculum, Exercise, LessonDetail, LessonSpec
from debrief.engine.teaching_policy import attributed_feedback, learning_event_feedback
from debrief.ui import theme
from debrief.ui.agent_discovery_view import AgentDiscoveryView
from debrief.ui.app_navigation_rail import AppNavigationRail
from debrief.ui.calendar_panel import CalendarPanel, DaySummaryDialog
from debrief.ui.chat_panel import ChatPanel
from debrief.ui.code_panel import CodePanel
from debrief.ui.concept_panel import ConceptPanel
from debrief.ui.curriculum_view import CurriculumView, _LearningGuideCue
from debrief.ui.drop_zone import DropZone
from debrief.ui.debt_insight_banner import DebtInsightBanner
from debrief.ui.explanation_card import ExplanationField
from debrief.ui.exercise_placeholder import ExercisePlaceholder
from debrief.ui.exercise_panel import ExercisePanel
from debrief.ui.import_issue_dialog import ProjectImportIssueDialog
from debrief.ui.inline_review_widget import InlineReviewWidget
from debrief.ui.knowledge_tree_view import KnowledgeTreeView
from debrief.ui.lesson_page import LessonPage, _LessonActionDock
from debrief.ui.main_window import MainWindow
from debrief.ui.model_picker_dialog import ModelPickerDialog
from debrief.ui.onboarding_overlay import OnboardingOverlay
from debrief.ui.project_transition import ProjectTransitionOverlay
from debrief.ui.settings_dialog import SettingsDialog
from debrief.ui.quest_celebration import QuestCelebrationOverlay
from debrief.ui.thinking_indicator import ThinkingIndicator
from debrief.util.platform_paths import user_data_dir


OUTPUT = Path(os.environ.get(
    "DEBRIEF_UI_AUDIT_DIR",
    "tools/test_reports/ui_audit/2026-07-12-replay-calendar-polish",
))
_RETAINED_WIDGETS: list[QWidget] = []


def _capture_luminance_span(pixmap: QPixmap, *, samples: int = 48) -> int:
    """Return sampled visual contrast so blank dark captures fail QA."""
    image = pixmap.toImage()
    if image.isNull() or image.width() <= 0 or image.height() <= 0:
        return 0
    luminance: list[int] = []
    columns = max(2, min(samples, image.width()))
    rows = max(2, min(samples, image.height()))
    for row in range(rows):
        y = round(row * (image.height() - 1) / (rows - 1))
        for column in range(columns):
            x = round(column * (image.width() - 1) / (columns - 1))
            color = image.pixelColor(x, y)
            luminance.append(
                (2126 * color.red() + 7152 * color.green() + 722 * color.blue())
                // 10000
            )
    return max(luminance) - min(luminance)


def render(
    app: QApplication,
    widget: QWidget,
    name: str,
    size: tuple[int, int],
    *,
    close: bool = True,
    retain: bool = False,
    repaint_children: tuple[QWidget, ...] = (),
    capture_mode: str = "render",
) -> None:
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    widget.resize(*size)
    widget.show()
    for _ in range(4):
        app.processEvents()
        widget.repaint()
    QTest.qWait(40)
    app.processEvents()
    widget.repaint()
    for child in repaint_children:
        if child.isVisible():
            child.repaint()
    if capture_mode == "grab":
        pixmap = widget.grab()
    else:
        pixmap = QPixmap(widget.size())
        pixmap.fill(QColor(theme.BG))
        widget.render(pixmap)
    contrast_span = _capture_luminance_span(pixmap)
    if contrast_span < 24:
        raise RuntimeError(
            f"UI audit capture appears blank: {name} (contrast={contrast_span})"
        )
    if not pixmap.save(str(OUTPUT / name)):
        raise RuntimeError(f"UI audit capture could not be saved: {name}")
    if close:
        if retain:
            widget.hide()
            _RETAINED_WIDGETS.append(widget)
            app.processEvents()
        else:
            widget.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            widget.close()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            app.processEvents()


def lesson_fixture() -> tuple[LessonSpec, LessonDetail]:
    ref = CodeRef(
        file="src/debrief/app/curriculum_controller.py",
        lines=[180, 212],
        why_relevant="这里把 Agent 轨迹、项目证据与练习状态接进同一条复盘路线。",
    )
    spec = LessonSpec(
        id="async-route",
        title="理解异步任务与等待点",
        part=2,
        concept_refs=["async", "await", "事件循环"],
        user_code_refs=[ref],
        estimated_minutes=12,
        status="current",
    )
    detail = LessonDetail(
        content_md="""## 0. 接上一课

上一关我们学会了按代码顺序追踪结果。这一关多加一个真实项目里常见的情况：有些工作需要等待，但等待时不必让整个程序停住。

## 1. 你将学会

学完后，你能在项目代码里找到 `await`，说清它正在等谁、结果会交给谁，以及结果回来后从哪一行继续。

## 2. 它是什么 (用类比复盘)

把它想成餐厅出单。服务员先把订单交给厨房，厨房开始做菜；等待期间，其他服务员仍能处理别桌的请求。菜做好后，厨房把对应餐点交回来，原来的订单才继续进入上菜步骤。

- 服务员手里的订单 → 当前正在执行的任务
- 厨房做菜的过程 → 需要时间完成的异步工作
- 菜品交回服务员 → `await` 取得结果后继续

类比只帮助建立直觉，真正执行规则是：`await` 暂停当前任务并等待右侧工作完成，不会要求整个程序陪它一起停住。

## 3. 用法逐步拆

例子 1：先看 `result = await load_trace()`。程序先调用 `load_trace()`，再在 `await` 处等结果，所以执行后 `result` 装的是读取到的轨迹。你可以这样判断：先找 `await` 右边等谁，再看等号左边谁接结果。

例子 2：现在下一行多了 `show(result)`。因为 `await` 没拿到结果前不会越过去，所以执行后，`show` 只能在 `result` 已经有值时运行。你可以这样判断：从等待点往下一行看，那里就是恢复后的第一步。

例子 3：最后连续读取项目和日志。代码先等项目数据，再等对应日志，所以执行后两个返回值会分别装进自己的变量，不会混在一起。你可以这样判断：逐个圈出 `await`，再沿每个等号把结果送回自己的变量。

## 4. 你的项目里在哪用了

在 `curriculum_controller.py` 中，课程控制器等待 Agent 轨迹读取完成，再把项目证据交给课程生成器。这里同时能看到等待对象、接收变量和结果的下一步用途。

## 5. 容易踩的坑

不要把 `await` 理解成让整个应用冻结；暂停的是当前任务。也不要只盯着 `await` 单词，等号左侧和下一行才告诉你结果去了哪里。

## 6. 关键点总结

- 右侧是等待对象
- 左侧接收返回结果
- 下一行是恢复位置
- 用实际运行结果验证判断
""",
        user_code_refs=[ref],
        exercises=[
            Exercise(
                type="predict_output",
                checkpoint_role="understanding",
                intro="执行到 await 时，当前任务会先发生什么？",
                code="result = await load_trace()\nprint(result)",
                expected_output="等待结果后继续",
                hint="先看 await 右侧，再看它的下一行。",
                explanation="先等待 load_trace 返回，再把结果交给 result，所以 print 只能在结果就绪后执行。",
            ),
            Exercise(
                type="mcq",
                checkpoint_role="transfer",
                intro="换到加载头像的新场景，哪个位置重新接回事件循环？",
                code="avatar = await load_avatar()\nrender(avatar)",
                options=["A. 调用函数前", "B. await 得到头像后", "C. 程序启动前", "D. 文件保存后"],
                expected_output="B",
                hint="回看例子 2 的恢复位置。",
                explanation="先等待 load_avatar 结束，再取得头像结果，所以程序从 await 后面的 render(avatar) 继续。",
            ),
        ],
    )
    return spec, detail


def transition_fixture(
    size: tuple[int, int],
    *,
    stage: int = 0,
    ready: bool = False,
) -> QWidget:
    host = QWidget()
    host.resize(*size)
    overlay = ProjectTransitionOverlay(host)
    overlay.begin(
        "/workspace/debrief",
        previous_path="/workspace/async-lab",
    )
    overlay.setGraphicsEffect(None)
    overlay._step_timer.stop()
    overlay._ambient_timer.stop()
    for _ in range(max(0, min(3, stage))):
        overlay._advance_step()
    if ready:
        overlay._apply_ready()
    return host


def curriculum_fixture(
    spec: LessonSpec,
    detail: LessonDetail,
    *,
    language: str = "Python",
) -> Curriculum:
    lessons = [
        LessonSpec(
            id="entry-route",
            title="确认项目入口与启动路径",
            part=2,
            concept_refs=["入口", "调用路径"],
            estimated_minutes=8,
            status="completed",
        ),
        spec,
        LessonSpec(
            id="agent-memory",
            title="把 Agent 轨迹接入项目记忆",
            part=2,
            concept_refs=["Agent 轨迹", "项目记忆"],
            estimated_minutes=10,
            status="pending",
        ),
        LessonSpec(
            id="error-recovery",
            title="验证错误恢复与重试回路",
            part=3,
            concept_refs=["错误恢复", "重试"],
            estimated_minutes=11,
            status="pending",
        ),
    ]
    return Curriculum(
        project_id=1,
        project_path="/workspace/debrief",
        generated_at="2026-07-10T10:00:00",
        language=language,
        skeleton=lessons,
        details={spec.id: detail},
    )


class _KnowledgeDb:
    def get_user_knowledge_for_tree(self) -> list[dict]:
        return [
            {
                "concept_name": "函数入口",
                "mastery_level": 2,
                "domain": "Python",
                "subdomain": "调用结构",
                "source_projects": "[1, 2]",
                "xp": 86,
            },
            {
                "concept_name": "事件循环",
                "mastery_level": 1,
                "domain": "Python",
                "subdomain": "运行时",
                "source_projects": "[1]",
                "xp": 18,
            },
            {
                "concept_name": "异步等待",
                "mastery_level": 2,
                "domain": "Python",
                "subdomain": "运行时",
                "source_projects": "[1]",
                "xp": 42,
            },
            {
                "concept_name": "错误恢复",
                "mastery_level": 3,
                "domain": "测试",
                "subdomain": "可靠性",
                "source_projects": "[1, 3]",
                "xp": 51,
            },
            {
                "concept_name": "测试桩",
                "mastery_level": 0,
                "domain": "测试",
                "subdomain": "可靠性",
                "source_projects": "[3]",
                "xp": 12,
            },
        ]


class _KnowledgeWindow:
    _db = _KnowledgeDb()
    _concepts: list[dict] = []


def render_day_summary_state(app: QApplication, state: str) -> None:
    dialog = DaySummaryDialog("2026-07-10")
    size = (680, 560) if state.endswith("-narrow") else (860, 620)
    dialog.resize(*size)
    dialog.set_meta(4, 38)
    dialog.show()
    app.processEvents()
    if state in {"ready", "ready-narrow"}:
        dialog.set_summary(
            "## 当日主线\n\n梳理 Agent 记忆进入项目复盘路线的调用链。\n\n"
            "## 已确认\n\n`worker.progress` 会把所选模型的流式事件同步到课程 queue。\n\n"
            "## 下一次复盘\n\n回到错误分支，确认中断后证据是否仍然保留。"
        )
        name = "28b-day-summary-narrow.png" if state == "ready-narrow" else "28-day-summary.png"
    elif state.startswith("error"):
        dialog.set_error("所选模型暂时没有返回可用的当日总结，现有证据片段仍然保留。")
        name = "29b-day-summary-recovery-narrow.png" if state.endswith("-narrow") else "29-day-summary-recovery.png"
    else:
        dialog.set_generating()
        dialog.apply_generation_progress(
            {
                "task": "daily_summary",
                "active_index": 2,
                "title": "Claude Opus 4.6 正在生成当日总结",
                "message": "已接收 180 字符，正在整理当天学习主线。",
                "model": "anthropic/claude-opus-4-6",
                "chars": 180,
                "queue": [
                    {"code": "01", "label": "读取证据", "state": "done"},
                    {"code": "02", "label": "连接模型", "state": "done"},
                    {"code": "03", "label": "生成总结", "state": "active"},
                    {"code": "04", "label": "写入复盘", "state": "pending"},
                ],
            }
        )
        name = "32-day-summary-generating.png"
    app.processEvents()
    capture_mode = "grab" if state.startswith("error") or state == "generating" else "render"
    render(app, dialog, name, size, capture_mode=capture_mode)


def render_practice_state(app: QApplication, state: str) -> None:
    practice = ExercisePanel()
    size = (760, 700) if state == "waiting-narrow" else (980, 760)
    practice.resize(*size)
    if state in {"waiting", "waiting-narrow"}:
        practice.set_code("async def fetch_trace():\n    return await load_trace()\n")
        name = "21b-practice-narrow.png" if state == "waiting-narrow" else "21-practice-waiting.png"
    elif state == "syntax":
        practice.set_code("def fetch_trace(:\n    return None\n")
        practice._on_error_state("SyntaxError: invalid syntax")
        name = "21c-practice-syntax.png"
    else:
        practice.set_code("import math\nprint(int(math.sqrt(144)))\n")
        if state == "running":
            practice.show()
            app.processEvents()
            practice._sandbox_bench.set_state("running")
            practice._show_output_text()
            practice._output.setPlainText("正在隔离沙箱中运行...")
            practice._output_signal.set_mode("running", "沙箱运行中")
            practice._run_state_node.setText("运行中")
            practice._output_state_node.setText("运行中")
            practice._run_btn.setEnabled(False)
            name = "22-practice-running.png"
        elif state == "blocked":
            practice.show()
            app.processEvents()
            practice._on_done(125, "", "macOS 练习沙箱不可用，已停止运行", 12)
            name = "23b-practice-sandbox-unavailable.png"
        else:
            practice.show()
            app.processEvents()
            practice._on_done(0, "12\n", "", 24)
            app.processEvents()
            name = "23-practice-done.png"
    render(
        app,
        practice,
        name,
        size,
        repaint_children=(
            practice._header,
            practice._editor.viewport(),
            practice._output.viewport(),
        ),
        capture_mode="grab",
    )


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    onboarding_flag = user_data_dir() / "onboarding_seen.json"
    onboarding_flag.parent.mkdir(parents=True, exist_ok=True)
    onboarding_flag.write_text('{"curriculum_v1": true}', encoding="utf-8")
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    family = "PingFang SC" if platform.system().lower() == "darwin" else "Microsoft YaHei UI"
    app.setFont(QFont(family, 10))
    if os.environ.get("DEBRIEF_AUDIT_EXPLANATION") == "1":
        expansion = ExplanationField()
        expansion._on_clicked("principle")
        render(app, expansion, "33-explanation-branches.png", (980, 220), close=False)
        render(app, expansion, "33-explanation-branches.png", (980, 220))
        return
    day_summary_state = os.environ.get("DEBRIEF_AUDIT_DAY_SUMMARY_STATE", "").strip()
    if day_summary_state:
        render_day_summary_state(app, day_summary_state)
        return
    practice_state = os.environ.get("DEBRIEF_AUDIT_PRACTICE_STATE", "").strip()
    if practice_state:
        render_practice_state(app, practice_state)
        return
    spec, detail = lesson_fixture()

    # Render this custom-painted command surface before complex overlay scenes;
    # Qt's offscreen plugin can otherwise retain stale backing-store regions.
    inline_review = InlineReviewWidget()
    render(app, inline_review, "17-inline-review.png", (760, 220), close=False)
    inline_review._input.setText("这里为什么需要 await？")
    inline_review._on_submit()
    render(app, inline_review, "17b-inline-review-generating.png", (760, 280), close=False)
    inline_review.append_error("模型连接中断，当前段落和复盘线索已经保留。")
    render(app, inline_review, "17c-inline-review-recovery.png", (760, 320))

    inline_review_narrow = InlineReviewWidget()
    render(app, inline_review_narrow, "17d-inline-review-narrow.png", (560, 240))

    with TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        claude_project = temp / "async-lab"
        codex_project = temp / "debrief-core"
        for project in (claude_project, codex_project):
            project.mkdir()
            (project / "app.py").write_text("def replay():\n    return 'memory route'\n", encoding="utf-8")
        icons = agent_icons.ensure_all_icons(force=False)
        market_agents = [
            AgentInfo(
                id="claude_code",
                name="Claude Code",
                icon_path=icons.get("claude_code"),
                projects=[AgentProject(str(claude_project), "async-lab", "2026-07-10T10:00:00")],
            ),
            AgentInfo(
                id="codex",
                name="Codex",
                icon_path=icons.get("codex"),
                projects=[AgentProject(str(codex_project), "debrief-core", "2026-07-10T09:00:00")],
            ),
            AgentInfo(id="cursor", name="Cursor", icon_path=icons.get("cursor"), projects=[]),
            AgentInfo(id="hermes", name="Hermes", icon_path=icons.get("hermes"), projects=[]),
            AgentInfo(id="trae", name="Trae", icon_path=icons.get("trae"), projects=[]),
            AgentInfo(id="antigravity", name="Antigravity", icon_path=icons.get("antigravity"), projects=[]),
            AgentInfo(id="qoder", name="Qoder", icon_path=icons.get("qoder"), projects=[]),
            AgentInfo(id="zcode", name="ZCode", icon_path=icons.get("zcode"), projects=[]),
            AgentInfo(id="github_copilot", name="GitHub Copilot", icon_path=icons.get("github_copilot"), projects=[]),
            AgentInfo(id="opencode", name="OpenCode", icon_path=icons.get("opencode"), projects=[]),
            AgentInfo(id="roo_code", name="Roo Code", icon_path=icons.get("roo_code"), projects=[]),
        ]
        agent_entry = AgentDiscoveryView()
        agent_entry.set_agents(market_agents)
        render(app, agent_entry, "00-agent-entry.png", (1400, 900))

        qoder_entry = AgentDiscoveryView()
        qoder_entry.set_agents([market_agents[6], market_agents[7]])
        render(app, qoder_entry, "00b-agent-entry-qoder-zcode.png", (1400, 900))

        market_entry = AgentDiscoveryView()
        market_entry.set_agents(
            [market_agents[4], market_agents[5], market_agents[8], market_agents[9], market_agents[10]]
        )
        render(app, market_entry, "00c-agent-entry-market.png", (1400, 900))

    curriculum = CurriculumView()
    curriculum.set_curriculum(curriculum_fixture(spec, detail))
    curriculum.set_game_states([
        {
            "lesson_id": "entry-route",
            "state": "archived",
            "support_level": 0,
            "micro_goal": "保持这条记忆",
        },
        {
            "lesson_id": spec.id,
            "state": "repairing",
            "support_level": 2,
            "micro_goal": "范围已经缩小",
        },
        {
            "lesson_id": "agent-memory",
            "state": "locked-risk",
            "support_level": 0,
            "micro_goal": "完成前一关后解锁",
        },
        {
            "lesson_id": "error-recovery",
            "state": "locked-risk",
            "support_level": 0,
            "micro_goal": "完成前一关后解锁",
        },
    ])
    curriculum.show_learning_event("answer_wrong")
    render(app, curriculum, "01-curriculum-segments.png", (1400, 920), close=False)
    curriculum.show_quest_feedback("correct", correct_chain=3)
    curriculum._beat_overlay._animation.stop()
    curriculum._beat_overlay._set_progress(0.42)
    render(app, curriculum, "01d-quest-chain-feedback.png", (1400, 920), close=False)
    curriculum._beat_overlay.dismiss()
    curriculum._open_lesson(spec.id)
    curriculum._beat_overlay._animation.stop()
    curriculum._beat_overlay._set_progress(0.42)
    render(app, curriculum, "01e-quest-story-beat.png", (1400, 920), close=False)
    curriculum._beat_overlay.dismiss()
    curriculum.show_course_map()
    render(app, curriculum, "01b-curriculum-narrow.png", (1040, 760))

    curriculum_history = CurriculumView()
    history_fixture = curriculum_fixture(spec, detail)
    history_fixture.recovery_activity = {
        "unmapped:legacy-entry": [
            {
                "source_lesson_title": "旧版程序入口",
                "exercise": {
                    "intro": "程序启动后，哪一行先把项目记忆交给复盘引擎？",
                    "code": (
                        "async def build_route(agent, project):\n"
                        "    trace = await agent.read_history(project)\n"
                        "    return await make_route(trace)"
                    ),
                    "user_answer": (
                        "先从 build_route 进入。\n"
                        "第 2 行等待 agent.read_history(project)，再把 trace 交给 make_route。"
                    ),
                    "grade": "partial",
                    "feedback": "方向正确，还需要说明异步任务何时进入事件循环。",
                },
            },
            {
                "source_lesson_title": "旧版异步任务",
                "exercise": {
                    "user_answer": "await 会暂停当前协程，把执行权交回事件循环。",
                    "grade": "correct",
                    "feedback": "证据与解释一致。",
                },
            },
        ],
    }
    curriculum_history.set_curriculum(history_fixture)
    curriculum_history.set_game_states([
        {"lesson_id": "entry-route", "state": "archived"},
        {"lesson_id": spec.id, "state": "available"},
        {"lesson_id": "agent-memory", "state": "locked-risk"},
        {"lesson_id": "error-recovery", "state": "locked-risk"},
    ])
    render(
        app,
        curriculum_history,
        "01g-curriculum-history-archive.png",
        (1400, 920),
        close=False,
    )

    def capture_history_dialog() -> None:
        dialog = QApplication.activeModalWidget()
        if dialog is None:
            raise RuntimeError("history archive dialog did not open")
        dialog.ensurePolished()
        if dialog.layout() is not None:
            dialog.layout().activate()
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        app.processEvents()
        pixmap = QPixmap(dialog.size())
        pixmap.fill(QColor(theme.WORKSPACE_BG))
        dialog.render(pixmap)
        if _capture_luminance_span(pixmap) < 24:
            raise RuntimeError("history archive dialog capture appears blank")
        if not pixmap.save(str(OUTPUT / "01h-curriculum-history-detail.png")):
            raise RuntimeError("history archive dialog capture could not be saved")
        dialog.close()

    QTimer.singleShot(80, capture_history_dialog)
    curriculum_history._quest_map._recovery_archive._open_archive()
    curriculum_history.close()

    curriculum_recovery = CurriculumView()
    curriculum_recovery.set_curriculum(curriculum_fixture(spec, detail))
    curriculum_recovery.show_lesson_loading(spec.id)
    curriculum_recovery.show_lesson_error(
        spec.id,
        "模型响应超时，自动重试后仍未完成。",
    )
    render(app, curriculum_recovery, "01c-curriculum-recovery.png", (1180, 760))

    pending_grade_curriculum = CurriculumView()
    pending_grade_curriculum.set_curriculum(curriculum_fixture(spec, detail))
    pending_grade_curriculum.show_lesson_model_required(
        spec.id,
        "当前答案已经保存。选择复盘模型后，debrief 会自动继续判分。",
    )
    render(
        app,
        pending_grade_curriculum,
        "01g-curriculum-pending-grade.png",
        (1180, 760),
    )

    ts_spec = LessonSpec(
        id="ts-route",
        title="沿异步入口看懂请求为什么会等待",
        part=2,
        concept_refs=["Promise", "async", "await"],
        user_code_refs=[CodeRef(file="src/router.ts", lines=[8, 12])],
        estimated_minutes=9,
        status="current",
    )
    ts_detail = LessonDetail(
        content_md=(
            "## 0. 接上一课\n\n上一关找到了请求入口，这一关把等待点接进执行路线。\n\n"
            "## 1. 你将学会\n\n看懂 Promise 返回值如何被 await 接住。\n\n"
            "## 2. 它是什么 (用类比复盘)\n\n先发出请求，再等待结果回来。\n\n"
            "## 3. 用法逐步拆\n\n例子 1：先调用，再等待，最后把结果交给 response。\n\n"
            "## 4. 你的项目里在哪用了\n\n`src/router.ts` 把模型请求接回课程路线。\n\n"
            "## 5. 容易踩的坑\n\n不要漏掉 await，也不要把 Promise 当成最终结果。\n\n"
            "## 6. 关键点总结\n\n先看右侧调用，再看左侧接收变量。"
        ),
        user_code_refs=ts_spec.user_code_refs,
        exercises=[
            Exercise(
                type="predict_output",
                intro="请求完成后，哪一行会先拿到结果？",
                code=(
                    "const response: Result = await loadRoute();\n"
                    "console.log(response.status);"
                ),
                expected_output="response 先接住结果",
                hint="沿 await 左右两侧看数据去向。",
                language="TypeScript",
            )
        ],
    )
    ts_curriculum = CurriculumView()
    ts_curriculum.set_curriculum(
        Curriculum(
            project_id=77,
            project_path="/workspace/agent-router",
            generated_at="2026-07-16T18:00:00",
            language="TypeScript",
            skeleton=[ts_spec],
            details={ts_spec.id: ts_detail},
        )
    )
    render(app, ts_curriculum, "01f-curriculum-typescript.png", (1180, 760))

    ts_lesson = LessonPage()
    ts_lesson.set_language("TypeScript")
    ts_lesson.show_lesson(ts_spec, ts_detail)
    render(app, ts_lesson, "02n-lesson-typescript.png", (960, 760))

    course_complete = QuestCelebrationOverlay()
    course_complete.resize(1400, 900)
    course_complete.show_celebration(4, course_complete=True)
    render(app, course_complete, "01d-course-complete.png", (1400, 900))

    lesson = LessonPage()
    lesson.show_lesson(spec, detail)
    render(app, lesson, "02-lesson-segments.png", (1120, 820), close=False)
    render(app, lesson, "02b-lesson-narrow.png", (860, 720), close=False)
    render(app, lesson, "02p-lesson-main-viewport.png", (790, 333), close=False)
    lesson.resize(920, 760)
    lesson.show()
    app.processEvents()
    lesson._scroll.verticalScrollBar().setValue(lesson._scroll.verticalScrollBar().maximum())
    render(app, lesson, "02f-lesson-single-checkpoint.png", (920, 760), close=False, capture_mode="grab")

    runtime_start_failure = LessonPage()
    runtime_start_failure.show_lesson(
        spec,
        deepcopy(detail),
        teaching_complete=True,
    )
    runtime_start_failure._exercise_widgets[0]._answer_input.setText(
        "先等待 load_trace 返回结果"
    )
    runtime_start_failure.show_runtime_save_failure(
        f"{spec.id}#0",
        "运行验证尚未开始：运行状态没有安全保存。请重新运行验证。",
    )
    runtime_start_failure.resize(920, 760)
    runtime_start_failure.show()
    app.processEvents()
    runtime_start_failure._scroll.ensureWidgetVisible(
        runtime_start_failure._exercise_widgets[0],
        0,
        28,
    )
    render(
        app,
        runtime_start_failure,
        "02q-lesson-runtime-start-retry.png",
        (920, 760),
        capture_mode="grab",
    )

    transfer_lesson = LessonPage()
    transfer_lesson.show_lesson(spec, deepcopy(detail))
    transfer_lesson.apply_grade_indexed(0, "correct", "理解检查通过", "", "")
    transfer_lesson._exercise_widgets[0]._submit_btn.click()
    transfer_lesson.resize(920, 760)
    transfer_lesson.show()
    app.processEvents()
    transfer_lesson._scroll.verticalScrollBar().setValue(
        transfer_lesson._scroll.verticalScrollBar().maximum()
    )
    render(
        app,
        transfer_lesson,
        "02o-lesson-transfer-checkpoint.png",
        (920, 760),
        capture_mode="grab",
    )

    repair_detail = LessonDetail(
        content_md=detail.content_md,
        user_code_refs=detail.user_code_refs,
        exercises=[
            Exercise(
                type="predict_output",
                intro="执行到 await 时，当前任务会先发生什么？",
                code="result = await load_trace()\nprint(result)",
                expected_output="等待结果后继续",
                grade="wrong",
                feedback="你跳过了 await 交还控制权的过程。",
            )
        ],
    )
    repair_lesson = LessonPage()
    repair_lesson.show_lesson(spec, repair_detail)
    repair_lesson.apply_generation_progress({
        "task": "retry",
        "lesson_id": spec.id,
        "title": "正在生成更小的修复题",
        "message": "只保留一个等待行为，降低当前检查点的干扰。",
        "model": "deepseek/deepseek-v4-flash",
        "queue": [
            {"state": "done"},
            {"state": "active"},
            {"state": "pending"},
        ],
    })
    repair_lesson.resize(920, 760)
    repair_lesson.show()
    app.processEvents()
    repair_lesson._scroll.verticalScrollBar().setValue(
        repair_lesson._scroll.verticalScrollBar().maximum()
    )
    render(app, repair_lesson, "02g-lesson-repair-queue.png", (920, 760), capture_mode="grab")

    grade_retry_lesson = LessonPage()
    grade_retry_lesson.show_lesson(spec, LessonDetail(
        content_md=detail.content_md,
        user_code_refs=detail.user_code_refs,
        exercises=[
            Exercise(
                type="predict_output",
                intro="执行到 await 时，当前任务会发生什么？",
                code="result = await load_trace()\nprint(result)",
                expected_output="等待结果后继续",
            )
        ],
    ))
    grade_retry_widget = grade_retry_lesson._exercise_widgets[0]
    grade_retry_widget._answer_input.setText("等待结果后继续")
    grade_retry_widget._on_submit()
    grade_retry_lesson.show_grade_failure(
        f"{spec.id}#0",
        "判分暂未完成：模型响应超时。当前答案已经保留，可以重新判分。",
    )
    grade_retry_lesson.resize(920, 760)
    grade_retry_lesson.show()
    app.processEvents()
    grade_retry_lesson._scroll.verticalScrollBar().setValue(
        grade_retry_lesson._scroll.verticalScrollBar().maximum()
    )
    render(
        app,
        grade_retry_lesson,
        "02j-lesson-grade-retry.png",
        (920, 760),
        capture_mode="grab",
    )

    review_lesson = LessonPage()
    review_lesson.show_lesson(spec, LessonDetail(
        content_md=detail.content_md,
        user_code_refs=detail.user_code_refs,
        exercises=[
            Exercise(
                type="predict_output",
                intro="执行到 await 时，当前任务会发生什么？",
                code="result = await load_trace()\nprint(result)",
                expected_output="等待结果后继续",
                user_answer="等待结果后继续",
                grade="correct",
                feedback="首次关卡已经验证通过。",
            ),
            Exercise(
                type="predict_output",
                intro="隔了一段时间，再判断一次：print 会在什么时候执行？",
                code="result = await load_trace()\nprint(result)",
                expected_output="load_trace 返回结果以后",
                hint="沿着 await 前后的执行顺序看。",
                review=True,
            ),
        ],
    ))
    review_lesson.resize(920, 760)
    review_lesson.show()
    app.processEvents()
    QTest.qWait(40)
    app.processEvents()
    review_lesson._scroll.ensureWidgetVisible(
        review_lesson._exercise_widgets[-1],
        0,
        96,
    )
    render(
        app,
        review_lesson,
        "02m-lesson-review-checkpoint.png",
        (920, 760),
    )

    feedback_detail = LessonDetail(
        content_md=detail.content_md,
        user_code_refs=detail.user_code_refs,
        exercises=[
            Exercise(
                type="predict_output",
                intro="执行到 await 时，当前任务会发生什么？",
                code="result = await load_trace()\nprint(result)",
                expected_output="等待结果后继续",
                hint="沿着 await 前后的执行顺序看。",
            )
        ],
    )
    lesson_feedback = LessonPage()
    lesson_feedback.show_lesson(spec, feedback_detail)
    lesson_feedback.apply_grade_indexed(
        0,
        "correct",
        attributed_feedback("对，这一步已经接通了：答案和代码行为一致。"),
        "等待结果后继续",
        "等待结果后继续",
    )
    lesson_feedback.show_progress_award(
        0,
        {
            "event_type": "exercise_repaired",
            "xp": 15,
            "progress": {"total_xp": 135, "current_streak": 3},
        },
    )
    lesson_feedback.resize(920, 760)
    lesson_feedback.show()
    app.processEvents()
    lesson_feedback._scroll.verticalScrollBar().setValue(
        lesson_feedback._scroll.verticalScrollBar().maximum()
    )
    render(
        app,
        lesson_feedback,
        "02d-lesson-feedback.png",
        (920, 760),
        close=False,
        capture_mode="grab",
    )
    render(
        app,
        lesson_feedback,
        "02e-lesson-feedback-narrow.png",
        (680, 760),
        capture_mode="grab",
    )

    lesson_action_dock = _LessonActionDock()
    lesson_action_dock.set_checkpoint_progress(1, 2)
    render(app, lesson_action_dock, "02c-lesson-action-dock.png", (680, 112), capture_mode="grab")

    repair_cue = _LearningGuideCue()
    repair_cue.play_event(
        "answer_wrong",
        learning_event_feedback("answer_wrong", support_level=2),
    )
    render(app, repair_cue, "02h-learning-signal-repair.png", (520, 124), capture_mode="grab")

    confirm_cue = _LearningGuideCue()
    confirm_cue.play_event(
        "surprise_praise",
        learning_event_feedback("answer_correct", surprise=True),
    )
    render(app, confirm_cue, "02k-learning-signal-confirm.png", (520, 124), capture_mode="grab")

    lesson.show_archive_transition()
    lesson._archive_receipt_field._signal.set_animation_phase(0.42)
    render(app, lesson, "16-lesson-archive.png", (860, 620), close=False, capture_mode="grab")
    render(app, lesson, "16b-lesson-archive-narrow.png", (680, 620), close=False, capture_mode="grab")

    lesson.show_lesson(spec, detail)
    app.processEvents()
    QTest.qWait(40)
    lesson.show_retry_capped("还差 1 个检查点。验证完成后，才会解锁下一关。")
    render(app, lesson, "15-lesson-completion-gate.png", (860, 620), close=False, capture_mode="grab")
    render(app, lesson, "15b-lesson-assist-narrow.png", (680, 620), capture_mode="grab")

    review_storage_failure = LessonPage()
    review_storage_failure.show_lesson(
        spec,
        deepcopy(detail),
        teaching_complete=True,
    )
    review_storage_failure.show_retry_capped(
        "复习检查点没有安全写入磁盘，尚未开始本次复习。"
        "请检查磁盘空间或应用数据目录权限后重新进入课程。"
    )
    review_storage_failure.resize(860, 620)
    review_storage_failure.show()
    app.processEvents()
    review_storage_failure._scroll.verticalScrollBar().setValue(
        review_storage_failure._scroll.verticalScrollBar().maximum()
    )
    render(
        app,
        review_storage_failure,
        "15c-review-storage-retry.png",
        (860, 620),
        capture_mode="grab",
    )

    review_settlement_failure = LessonPage()
    review_settlement_failure.show_lesson(
        spec,
        deepcopy(detail),
        teaching_complete=True,
    )
    review_settlement_failure.show_retry_capped(
        "复习成果未完整保存，掌握度和课程路线均已回滚。"
        "请重试完成本次复习。"
    )
    review_settlement_failure.resize(860, 620)
    review_settlement_failure.show()
    app.processEvents()
    review_settlement_failure._scroll.verticalScrollBar().setValue(
        review_settlement_failure._scroll.verticalScrollBar().maximum()
    )
    render(
        app,
        review_settlement_failure,
        "15d-review-settlement-rollback.png",
        (860, 620),
        capture_mode="grab",
    )

    knowledge = KnowledgeTreeView()
    knowledge.load_data(_KnowledgeWindow())
    render(app, knowledge, "03-concept-segments.png", (1400, 850), close=False)
    render(app, knowledge, "03b-concept-narrow.png", (1040, 760))

    replay_rows = [
        {"d": "2026-07-05", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-06", "mc": 18, "sc": 3, "has_summary": False},
        {"d": "2026-07-08", "mc": 30, "sc": 4, "has_summary": True},
        {"d": "2026-07-09", "mc": 12, "sc": 2, "has_summary": True},
    ]
    replay_concepts = [
        {"id": 1, "name": "build_route", "file_path": "app.py", "kind": "function"},
        {"id": 2, "name": "read_history", "file_path": "app.py", "kind": "call"},
        {"id": 3, "name": "await", "file_path": "app.py", "kind": "async"},
        {"id": 4, "name": "ReplayRoute", "file_path": "routes.py", "kind": "class"},
        {"id": 5, "name": "from_trace", "file_path": "routes.py", "kind": "function"},
        {"id": 6, "name": "EvidenceIndex", "file_path": "evidence.py", "kind": "class"},
        {"id": 7, "name": "bind_line", "file_path": "evidence.py", "kind": "call"},
        {"id": 8, "name": "ConceptDebt", "file_path": "concepts.py", "kind": "class"},
        {"id": 9, "name": "extract_ast", "file_path": "concepts.py", "kind": "function"},
        {"id": 10, "name": "asyncio.gather", "file_path": "workers.py", "kind": "async"},
        {"id": 11, "name": "Curriculum", "file_path": "curriculum.py", "kind": "class"},
        {"id": 12, "name": "generate_lesson", "file_path": "curriculum.py", "kind": "function"},
        {"id": 13, "name": "LLMRouter", "file_path": "router.py", "kind": "class"},
        {"id": 14, "name": "stream_reply", "file_path": "router.py", "kind": "async"},
        {"id": 15, "name": "pytest", "file_path": "test_routes.py", "kind": "import"},
        {"id": 16, "name": "test_replay", "file_path": "test_routes.py", "kind": "function"},
    ]
    for index, concept in enumerate(replay_concepts):
        concept["status"] = ("pending", "learning", "mastered")[index % 3]
    replay_evidence = {
        "2026-07-05": [{"file_path": "app.py"}, {"file_path": "routes.py"}],
        "2026-07-06": [{"file_path": "evidence.py"}, {"file_path": "concepts.py"}],
        "2026-07-08": [{"file_path": "workers.py"}, {"file_path": "curriculum.py"}, {"file_path": "router.py"}],
        "2026-07-09": [{"file_path": "test_routes.py"}, {"file_path": "app.py"}],
    }
    calendar = CalendarPanel()
    calendar.set_activity(
        replay_rows,
        concepts=replay_concepts,
        evidence_by_day=replay_evidence,
        project_name="debrief-core",
    )
    render(app, calendar, "04-calendar.png", (1180, 720), close=False, capture_mode="grab")
    render(app, calendar, "04b-calendar-narrow.png", (900, 680), capture_mode="grab")
    selected_day = CalendarPanel()
    selected_day.set_activity(
        replay_rows,
        concepts=replay_concepts,
        evidence_by_day=replay_evidence,
        project_name="debrief-core",
    )
    selected_day._select_day("2026-07-08")
    render(app, selected_day, "04c-calendar-selected-day.png", (1180, 720), capture_mode="grab")
    single_day = CalendarPanel()
    single_day.set_activity(
        replay_rows[:1],
        concepts=replay_concepts[:3],
        evidence_by_day={"2026-07-05": replay_evidence["2026-07-05"]},
        project_name="debrief-core",
    )
    render(app, single_day, "04d-calendar-single-day.png", (1180, 720), capture_mode="grab")

    with TemporaryDirectory() as project_dir:
        project = Path(project_dir)
        (project / "app.py").write_text(
            "async def build_route(agent, project):\n"
            "    trace = await agent.read_history(project)\n"
            "    return trace.to_replay_route()\n",
            encoding="utf-8",
        )
        code = CodePanel()
        code.set_project(project)
        render(app, code, "05-code-replay.png", (1180, 720), close=False, capture_mode="grab")
        render(app, code, "05b-code-replay-narrow.png", (900, 680), capture_mode="grab")

    with TemporaryDirectory() as temp_dir:
        config = ConfigManager(Path(temp_dir) / "config.json")
        config.update(
            {
                "model": "deepseek/deepseek-v4-pro",
                "api_base": "https://api.deepseek.com/v1",
                "api_key": "sk-local-audit-only",
                "max_tokens": 8192,
                "temperature": 0.35,
            },
            save=False,
        )
        settings = SettingsDialog(config)
        render(
            app,
            settings,
            "_warmup-settings.png",
            (900, 720),
            close=False,
            capture_mode="grab",
        )
        render(
            app,
            settings,
            "06-settings.png",
            (900, 720),
            close=False,
            repaint_children=tuple(settings.findChildren(QWidget)),
            capture_mode="grab",
        )
        (OUTPUT / "_warmup-settings.png").unlink(missing_ok=True)
        render(app, settings, "06b-settings-minimum.png", (780, 650), capture_mode="grab")

        missing_key_config = ConfigManager(Path(temp_dir) / "missing-key-config.json")
        missing_key_config.update(
            {
                "model": "deepseek/deepseek-v4-pro",
                "api_base": "https://api.deepseek.com/v1",
                "api_key": "",
                "max_tokens": 8192,
                "temperature": 0.35,
            },
            save=False,
        )
        render(
            app,
            SettingsDialog(missing_key_config),
            "06c-settings-key-missing.png",
            (900, 720),
            capture_mode="grab",
        )

        picker = ModelPickerDialog(
            {
                "provider": "relay",
                "model": "openai/gpt-5-mini",
                "api_base": "https://relay.example.com/v1",
                "api_key": "sk-local-audit-only",
            }
        )
        relay_result = DiscoveryResult(
            provider_id="relay",
            provider_name="自定义中转站",
            protocol="OpenAI 兼容",
            endpoint="https://relay.example.com/v1/models",
            models=(
                ModelOption("gpt-5-mini", "openai/gpt-5-mini", "GPT-5 mini", "openai", 400000),
                ModelOption(
                    "claude-opus-4-6",
                    "openai/claude-opus-4-6",
                    "Claude Opus 4.6",
                    "anthropic",
                    1000000,
                ),
                ModelOption(
                    "gemini-3.5-flash",
                    "openai/gemini-3.5-flash",
                    "Gemini 3.5 Flash",
                    "google",
                    1000000,
                ),
                ModelOption(
                    "deepseek-v4-pro",
                    "openai/deepseek-v4-pro",
                    "DeepSeek V4 Pro",
                    "deepseek",
                    128000,
                ),
            ),
        )
        picker._apply_discovery_result(relay_result)
        render(app, picker, "35-model-picker.png", (980, 720))

        narrow_picker = ModelPickerDialog(
            {
                "provider": "relay",
                "model": "openai/gpt-5-mini",
                "api_base": "https://relay.example.com/v1",
                "api_key": "sk-local-audit-only",
            }
        )
        narrow_picker._apply_discovery_result(relay_result)
        render(app, narrow_picker, "35b-model-picker-narrow.png", (760, 640))

        official_picker = ModelPickerDialog(
            {
                "provider": "anthropic",
                "model": "anthropic/claude-opus-4-6",
                "api_base": "https://api.anthropic.com/v1",
                "api_key": "sk-ant-audit-only",
            }
        )
        official_picker._apply_discovery_result(
            DiscoveryResult(
                provider_id="anthropic",
                provider_name="Claude 官方",
                protocol="Anthropic",
                endpoint="https://api.anthropic.com/v1/models",
                models=(
                    ModelOption(
                        "claude-opus-4-6",
                        "anthropic/claude-opus-4-6",
                        "Claude Opus 4.6",
                        "anthropic",
                        1000000,
                        128000,
                    ),
                    ModelOption(
                        "claude-sonnet-4-6",
                        "anthropic/claude-sonnet-4-6",
                        "Claude Sonnet 4.6",
                        "anthropic",
                        1000000,
                        64000,
                    ),
                ),
            )
        )
        render(app, official_picker, "35c-model-picker-official.png", (980, 700))

        recovery_picker = ModelPickerDialog(
            {
                "provider": "relay",
                "model": "openai/custom-recap-model",
                "api_base": "https://relay.example.com/v1",
                "api_key": "sk-relay-demo",
            }
        )
        recovery_picker._apply_discovery_error(
            "该地址没有提供模型列表接口，可以继续手动填写模型名称。"
        )
        render(app, recovery_picker, "35d-model-picker-recovery.png", (980, 720))

        credential_recovery_picker = ModelPickerDialog(
            {
                "provider": "deepseek",
                "model": "deepseek/deepseek-chat",
                "api_base": "https://api.deepseek.com/v1",
                "api_key": "",
                "api_key_recovery_message": (
                    "旧版安全槽位无法由当前版本读取。模型和 API Base 已保留；"
                    "请最后重新输入一次 API Key，保存后升级 debrief 不再需要重复输入。"
                ),
            }
        )
        render(
            app,
            credential_recovery_picker,
            "35e-model-picker-credential-recovery.png",
            (980, 720),
        )

    issue = ProjectImportIssueDialog(
        "这个文件夹暂时不能复盘",
        "目录里没有找到可复盘的代码或文档文件。",
        path_text="/Users/name/Projects/empty-folder",
        failed_step=1,
    )
    render(app, issue, "07-import-recovery.png", (860, 560), close=False)
    render(app, issue, "07b-import-recovery-narrow.png", (720, 520))

    course_issue = ProjectImportIssueDialog(
        "课程路线暂时没有打开",
        "项目文件和 Agent 轨迹已经完成索引，这次只是课程页面没有成功初始化。",
        path_text="/Users/name/Projects/indexed-project",
        recovery=(
            "回到项目入口后重新选择这个项目即可复用本地索引，不会重新扫描；"
            "如果仍然失败，再检查复盘模型连接。"
        ),
        failed_step=2,
    )
    render(app, course_issue, "07c-course-route-recovery.png", (860, 560))

    thinking = ThinkingIndicator()
    thinking.start("lesson_detail")
    thinking.apply_generation_progress(
        {
            "task": "lesson_detail",
            "active_index": 2,
            "title": "DeepSeek 正在生成复盘节点",
            "message": "已接收 1200 字符，正在校验代码证据与练习入口。",
            "model": "deepseek/deepseek-v4-pro",
            "chars": 1200,
            "queue": [
                {"code": "01", "label": "读取证据", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "生成节点", "state": "active"},
                {"code": "04", "label": "校验入口", "state": "pending"},
            ],
        }
    )
    render(app, thinking, "09-generation-progress.png", (860, 560))

    external_thinking = ThinkingIndicator()
    external_thinking.start("lesson_detail")
    external_thinking.apply_generation_progress(
        {
            "task": "lesson_detail",
            "active_index": 2,
            "title": "Claude Opus 4.6 正在生成复盘节点",
            "message": "已接收 1200 字符，正在校验代码证据与练习入口。",
            "model": "anthropic/claude-opus-4-6",
            "chars": 1200,
            "queue": [
                {"code": "01", "label": "读取证据", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "生成节点", "state": "active"},
                {"code": "04", "label": "校验入口", "state": "pending"},
            ],
        }
    )
    render(app, external_thinking, "09b-generation-progress-external.png", (860, 560))

    placeholder = ExercisePlaceholder()
    render(app, placeholder, "10-practice-empty.png", (980, 620), close=False)
    render(app, placeholder, "10b-practice-empty-narrow.png", (680, 520))

    model_link = DebtInsightBanner()
    model_link.set_config_missing()
    render(app, model_link, "34-model-link-recovery.png", (980, 72))

    model_link_narrow = DebtInsightBanner()
    model_link_narrow.set_config_missing()
    render(app, model_link_narrow, "34b-model-link-recovery-narrow.png", (680, 72))

    onboarding_config = ConfigManager(_AUDIT_RUNTIME / "onboarding-config.json")
    onboarding_host = CurriculumView(config=onboarding_config)
    onboarding_host.set_curriculum(curriculum_fixture(spec, detail))
    onboarding_target = onboarding_host._sidebar
    onboarding = OnboardingOverlay(onboarding_host, config=onboarding_config)
    onboarding.set_steps(
        [
            {
                "title": "沿复盘路线回看项目",
                "desc": "从项目证据开始，逐步理解概念、完成练习并写回项目记忆。",
                "target_fn": lambda: onboarding_target,
            },
            {
                "title": "在同一页理解并验证",
                "desc": "代码证据、复盘说明与练习验证保持在同一条路径上。",
                "target_fn": lambda: onboarding_target,
            },
        ]
    )
    onboarding.show()
    render(app, onboarding_host, "11-onboarding-route.png", (980, 620), close=False)
    render(
        app,
        onboarding_host,
        "11a-onboarding-route-narrow.png",
        (760, 520),
        close=False,
        capture_mode="grab",
    )
    onboarding._on_next()
    render(app, onboarding_host, "11b-onboarding-step-2.png", (980, 620), close=False, capture_mode="grab")
    render(app, onboarding_host, "11c-onboarding-narrow.png", (760, 520), capture_mode="grab")

    transition_start = transition_fixture((980, 620))
    render(app, transition_start, "12-project-transition.png", (980, 620), capture_mode="grab")

    transition_routing = transition_fixture((980, 620), stage=2)
    render(app, transition_routing, "12b-project-transition-routing.png", (980, 620))

    transition_narrow = transition_fixture((760, 520), stage=2)
    render(app, transition_narrow, "12c-project-transition-narrow.png", (760, 520), capture_mode="grab")

    transition_ready = transition_fixture((760, 520), stage=3, ready=True)
    render(app, transition_ready, "12d-project-transition-ready.png", (760, 520))

    concept_empty = ConceptPanel()
    concept_empty.set_concepts([])
    render(app, concept_empty, "13-concept-empty.png", (760, 520), close=False, capture_mode="grab")
    render(app, concept_empty, "13b-concept-empty-narrow.png", (620, 440), capture_mode="grab")

    lesson_empty = LessonPage()
    lesson_empty.show_empty_state()
    render(app, lesson_empty, "14-lesson-empty.png", (860, 620), close=False)
    render(app, lesson_empty, "14b-lesson-empty-narrow.png", (680, 520))

    project_drop = DropZone()
    render(app, project_drop, "18-project-drop.png", (1180, 720))

    project_drop_narrow = DropZone()
    render(app, project_drop_narrow, "18b-project-drop-narrow.png", (760, 680))

    project_drop_hover = DropZone()
    project_drop_hover._signal._hover_index = 1
    render(app, project_drop_hover, "18c-project-drop-hover.png", (1180, 720), capture_mode="grab")

    code_empty = CodePanel()
    render(app, code_empty, "19-code-empty.png", (1180, 720))

    calendar_empty = CalendarPanel()
    calendar_empty.set_activity([])
    render(app, calendar_empty, "20-calendar-empty.png", (1180, 720))

    navigation = AppNavigationRail()
    navigation.set_project_context("async-lab")
    navigation.set_current("split")
    render(app, navigation, "24-navigation-wide.png", (1400, 152))

    navigation_narrow = AppNavigationRail()
    navigation_narrow.set_project_context("async-lab")
    navigation_narrow.set_current("knowledge")
    render(app, navigation_narrow, "25-navigation-narrow.png", (980, 152))

    with TemporaryDirectory() as temp_dir:
        temp = Path(temp_dir)
        project = temp / "async-lab"
        project.mkdir()
        (project / "app.py").write_text(
            "async def build_route(agent, project):\n"
            "    trace = await agent.read_history(project)\n"
            "    return trace.to_replay_route()\n",
            encoding="utf-8",
        )
        agent_fixtures = [
            AgentInfo(
                id="claude_code",
                name="Claude Code",
                icon_path=None,
                projects=[
                    AgentProject(
                        path=str(project),
                        name="async-lab",
                        last_active="2026-07-10T10:00:00",
                    )
                ],
            ),
            AgentInfo(id="hermes", name="Hermes", icon_path=None, projects=[]),
        ]
        agent_memory = AgentDiscoveryView()
        agent_memory.set_agents(agent_fixtures)
        agent_memory._project_indexes[str(project)] = {
            "title": "异步复盘链路",
            "tagline": "把 Agent 会话、代码证据与练习结果串成可回看的项目记忆",
            "detail": "从 workers.py 接收 DeepSeek 流式事件，经 MainWindow 写入复盘路线与练习状态。",
            "cues": ["workers.py", "main_window.py", "project_namer.py"],
            "tech": ["Python", "PySide6", "DeepSeek"],
        }
        agent_memory.open_agent("claude_code")
        render(app, agent_memory, "26-claude-memory-page.png", (1400, 900), close=False)
        render(app, agent_memory, "26b-claude-memory-page-narrow.png", (1040, 760), close=False)
        agent_memory.open_agent("hermes")
        render(app, agent_memory, "27-hermes-memory-page.png", (1400, 900), close=False, capture_mode="grab")
        render(app, agent_memory, "27b-hermes-memory-page-narrow.png", (1040, 760))

        config = ConfigManager(temp / "config.json")
        db = DB(temp / "debrief.sqlite3")
        window = MainWindow(config, db)
        window._project_id = 1
        window._project_root = project
        window._code_panel.set_project(project)
        window._chat_panel.set_current_context("app.py", 2, "trace = await agent.read_history(project)")
        window._exercise.set_code("trace = await agent.read_history(project)\nprint(trace)")
        window._concept_panel.set_concepts(
            [
                {"id": 1, "name": "异步等待", "kind": "运行时", "file_path": "app.py", "line": 2, "status": "learning"},
                {"id": 2, "name": "函数入口", "kind": "调用结构", "file_path": "app.py", "line": 1, "status": "mastered"},
                {"id": 3, "name": "项目记忆", "kind": "数据流", "file_path": "app.py", "line": 3, "status": "pending"},
            ]
        )
        window._show_page(window._split_view, duration_ms=0)
        render(app, window, "08-main-workbench.png", (1400, 900), close=False)
        window._toggle_evidence_tool("practice")
        render(app, window, "08c-main-workbench-practice.png", (1400, 900), close=False)
        window._toggle_evidence_tool("practice")
        window._toggle_evidence_tool("concepts")
        render(app, window, "08d-main-workbench-concepts.png", (1400, 900), close=False)
        window._toggle_evidence_tool("concepts")
        window._repair_ribbon.set_project(project, 3)
        window._repair_ribbon.set_code_context(
            "app.py", 2, "trace = await agent.read_history(project)"
        )
        window._repair_ribbon.set_course_return("理解异步任务与等待点")
        render(app, window, "08b-code-evidence-return.png", (1400, 900))

    chat_generating = ChatPanel()
    chat_generating.set_current_context("src/debrief/app/workers.py", 144, "progress=self.progress.emit")
    chat_generating.append_assistant_start()
    chat_generating.apply_stream_progress(
        {
            "task": "chat_replay",
            "active_index": 2,
            "title": "接收回复",
            "message": "已接收 384 字符",
            "chars": 384,
            "queue": [
                {"code": "01", "label": "整理上下文", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "接收回复", "state": "active"},
                {"code": "04", "label": "完成复盘", "state": "pending"},
            ],
        }
    )
    render(app, chat_generating, "30-chat-generating.png", (820, 720), retain=True)
    render(app, chat_generating, "30b-chat-generating-narrow.png", (560, 720))

    external_chat_generating = ChatPanel()
    external_chat_generating.set_current_context(
        "src/debrief/app/workers.py", 144, "progress=self.progress.emit"
    )
    external_chat_generating.append_assistant_start()
    external_chat_generating.apply_stream_progress(
        {
            "task": "chat_replay",
            "active_index": 2,
            "title": "接收回复",
            "message": "已接收 384 字符",
            "model": "anthropic/claude-opus-4-6",
            "chars": 384,
            "queue": [
                {"code": "01", "label": "整理上下文", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "接收回复", "state": "active"},
                {"code": "04", "label": "完成复盘", "state": "pending"},
            ],
        }
    )
    render(app, external_chat_generating, "30c-chat-generating-external.png", (820, 720))

    chat_error = ChatPanel()
    chat_error.set_current_context("src/debrief/app/workers.py", 144, "progress=self.progress.emit")
    chat_error.append_error("模型连接中断，当前代码证据与复盘上下文已经保留。")
    render(app, chat_error, "31-chat-recovery.png", (820, 720), retain=True)
    render(app, chat_error, "31b-chat-recovery-narrow.png", (560, 720))

if __name__ == "__main__":
    if os.environ.get("DEBRIEF_AUDIT_CHILD") == "1":
        main()
    else:
        requested_day = os.environ.get("DEBRIEF_AUDIT_DAY_SUMMARY_STATE", "").strip()
        requested_practice = os.environ.get("DEBRIEF_AUDIT_PRACTICE_STATE", "").strip()
        if requested_day:
            jobs = (("DEBRIEF_AUDIT_DAY_SUMMARY_STATE", requested_day),)
        elif requested_practice:
            jobs = (("DEBRIEF_AUDIT_PRACTICE_STATE", requested_practice),)
        else:
            jobs = (
                ("", ""),
                *(("DEBRIEF_AUDIT_DAY_SUMMARY_STATE", state) for state in ("ready", "ready-narrow", "error", "error-narrow", "generating")),
                *(("DEBRIEF_AUDIT_PRACTICE_STATE", state) for state in ("waiting", "waiting-narrow", "syntax", "running", "done", "blocked")),
                ("DEBRIEF_AUDIT_EXPLANATION", "1"),
            )
        for state_key, state in jobs:
            env = os.environ.copy()
            env["DEBRIEF_AUDIT_CHILD"] = "1"
            env.pop("DEBRIEF_AUDIT_DAY_SUMMARY_STATE", None)
            env.pop("DEBRIEF_AUDIT_PRACTICE_STATE", None)
            env.pop("DEBRIEF_AUDIT_EXPLANATION", None)
            if state_key:
                env[state_key] = state
            subprocess.run([sys.executable, str(Path(__file__).resolve())], env=env, check=True)
