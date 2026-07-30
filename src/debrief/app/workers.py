"""QThread workers — 后台异步任务 (LLM / 项目扫描).

从 main_window.py 抽出, 避免 UI 文件被 worker 实现细节淹没.
所有 AsyncWorker 子类的 `asyncio.new_event_loop()` 模板都在基类里.
"""
from __future__ import annotations

from copy import deepcopy
import time
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QThread, Signal
from loguru import logger

from ..engine import (
    agent_discovery, agent_icons, concept_extractor, conversation_parser,
    daily_summary, knowledge_debt, project_namer, project_scanner,
)
from ..util.async_worker import AsyncWorker

if TYPE_CHECKING:
    from ..core.llm_router import LLMRouter
    from ..data.config_store import ConfigManager
    from ..data.db import DB


def _snapshot_task_router(router):
    snapshot = getattr(router, "snapshot", None)
    return snapshot() if callable(snapshot) else router


class KeychainRecoveryWorker(QThread):
    """Read a recoverable credential without blocking the Qt event loop."""

    finished_ok = Signal(str)

    def __init__(self, config: "ConfigManager", parent=None):
        super().__init__(parent)
        self._config = config

    def request_stop(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        recovered = self._config.read_api_key_recovery_candidate()
        if not self.isInterruptionRequested():
            self.finished_ok.emit(recovered)


class AgentScanWorker(QThread):
    """Prepare agent icons and discover local projects without blocking first paint."""
    finished_ok = Signal(list)
    finished_err = Signal(str)

    def __init__(self, icons: dict[str, Path] | None = None, parent=None):
        super().__init__(parent)
        self._icons = dict(icons) if icons is not None else None
        self.project_indexes: dict[str, dict] = {}

    def request_stop(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        try:
            started = time.monotonic()
            icons = (
                self._icons
                if self._icons is not None
                else agent_icons.ensure_all_icons(force=False)
            )
            if self.isInterruptionRequested():
                return
            agents = agent_discovery.discover_all(
                icons,
                cancelled=self.isInterruptionRequested,
            )
            discovered_at = time.monotonic()
            if self.isInterruptionRequested():
                return
            project_paths = [
                project.path
                for agent in agents
                for project in agent.projects
            ]
            self.project_indexes = project_namer.prepare_local_project_indexes(project_paths)
            if self.isInterruptionRequested():
                return
            finished_at = time.monotonic()
            logger.info(
                "agent 后台准备完成: discovery={:.3f}s index={:.3f}s total={:.3f}s",
                discovered_at - started,
                finished_at - discovered_at,
                finished_at - started,
            )
            self.finished_ok.emit(agents)
        except Exception as e:
            logger.exception("agent 扫描失败")
            self.finished_err.emit(str(e))


class ProjectIndexWorker(QThread):
    """Enrich one opened Agent's project labels from bounded local metadata."""

    finished_ok = Signal(dict)

    def __init__(self, paths: list[str], parent=None):
        super().__init__(parent)
        self._paths = list(dict.fromkeys(str(path) for path in paths if path))

    def request_stop(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        try:
            indexes = project_namer.prepare_detailed_local_project_indexes(
                self._paths
            )
        except Exception:
            logger.exception("本地项目记忆索引生成失败")
            indexes = {}
        if not self.isInterruptionRequested():
            self.finished_ok.emit(indexes)


class ImportWorker(QThread):
    """后台扫描项目: concept 提取 + 多 Agent 项目记忆解析."""
    progress = Signal(str)
    finished_ok = Signal(int, dict)   # project_id, summary_dict
    finished_err = Signal(str)

    def __init__(self, project_root: Path, db: "DB"):
        super().__init__()
        self._root = project_root
        self._db = db

    def run(self) -> None:
        started = time.monotonic()
        try:
            self.progress.emit("正在扫描项目文件…")
            files = project_scanner.list_code_files(self._root)
            scanned_at = time.monotonic()
            if self.isInterruptionRequested():
                return
            project_identity = project_scanner.fingerprint_project_files(
                self._root,
                files,
                stop_requested=self.isInterruptionRequested,
            )
            if self.isInterruptionRequested():
                return
            name = project_scanner.project_display_name(self._root)

            self.progress.emit(f"正在提取学习概念 · 0 / {len(files):,} 个文件")
            extracted_concepts = concept_extractor.extract_all(
                files,
                self._root,
                stop_requested=self.isInterruptionRequested,
                progress_callback=lambda completed, total: self.progress.emit(
                    f"正在提取学习概念 · {completed:,} / {total:,} 个文件"
                ),
            )
            concepts_at = time.monotonic()
            if self.isInterruptionRequested():
                return
            protected_names: set[str] = set()
            get_project = getattr(self._db, "get_project_by_path", None)
            list_concepts = getattr(self._db, "list_concepts", None)
            if callable(get_project) and callable(list_concepts):
                existing = get_project(str(self._root))
                if existing is not None:
                    protected_names = {
                        str(item.get("name") or "").strip()
                        for item in list_concepts(int(existing["id"]))
                        if str(item.get("status") or "pending") != "pending"
                        and str(item.get("name") or "").strip()
                    }
            if protected_names:
                concepts = concept_extractor.select_learning_concepts(
                    extracted_concepts,
                    protected_names=protected_names,
                )
            else:
                concepts = concept_extractor.select_learning_concepts(
                    extracted_concepts
                )
            concept_count = len({str(item.get("name") or "") for item in concepts})

            self.progress.emit("匹配本机 Agent 项目记忆…")
            histories, history_sessions = conversation_parser.parse_project_agent_history(
                self._root,
                stop_requested=self.isInterruptionRequested,
            )
            histories_at = time.monotonic()
            if self.isInterruptionRequested():
                return

            self.progress.emit(f"正在建立本地课程索引 · {concept_count} 个概念")
            import_with_identity = getattr(
                self._db,
                "import_project_snapshot_with_identity",
                None,
            )
            if callable(import_with_identity):
                identity = project_identity or {}
                result = import_with_identity(
                    str(self._root),
                    name,
                    concepts,
                    histories,
                    identity_sha256=str(identity.get("sha256") or ""),
                    identity_file_count=int(identity.get("file_count") or 0),
                    identity_byte_count=int(identity.get("byte_count") or 0),
                )
                project_id, added, history_items = result
                relocated_from = str(
                    getattr(result, "relocated_from", "") or ""
                )
            else:
                project_id, added, history_items = self._db.import_project_snapshot(
                    str(self._root),
                    name,
                    concepts,
                    histories,
                )
                relocated_from = ""
            finished_at = time.monotonic()
            timings = {
                "scan_seconds": round(scanned_at - started, 3),
                "concept_seconds": round(concepts_at - scanned_at, 3),
                "history_seconds": round(histories_at - concepts_at, 3),
                "write_seconds": round(finished_at - histories_at, 3),
                "total_seconds": round(finished_at - started, 3),
            }
            logger.info(
                "项目导入耗时: root={} scan={:.3f}s concepts={:.3f}s "
                "history={:.3f}s write={:.3f}s total={:.3f}s",
                self._root,
                timings["scan_seconds"],
                timings["concept_seconds"],
                timings["history_seconds"],
                timings["write_seconds"],
                timings["total_seconds"],
            )
            self.finished_ok.emit(project_id, {
                "files": len(files),
                "concepts_added": added,
                "concepts_total": concept_count,
                "concept_evidence": len(concepts),
                "concept_occurrences": len(extracted_concepts),
                "history_sources": len(histories),
                "history_sessions": history_sessions,
                "history_items": history_items,
                "relocated_from": relocated_from,
                **timings,
            })
        except Exception as e:
            logger.exception("导入失败")
            self.finished_err.emit(str(e))


class TaglineWorker(AsyncWorker):
    """LLM 给每个项目生成中文记忆索引. 跑完一个就 emit one_done."""
    one_done = Signal(str, str)
    all_done = Signal()

    def __init__(self, router: "LLMRouter", paths: list[str]):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._paths = paths

    async def _work(self) -> None:
        for path in self._paths:
            if self.isInterruptionRequested():
                break
            try:
                tag = await project_namer.summarize_and_cache(self._router, path)
            except Exception:
                logger.exception("summarize {} 失败", path)
                continue
            if tag:
                self.one_done.emit(path, tag)

    def _on_ok(self, _result) -> None:
        self.all_done.emit()

    def _on_err(self, _e: Exception) -> None:
        self.all_done.emit()


class DebtWorker(AsyncWorker):
    """LLM 生成知识负债摘要."""
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, router: "LLMRouter", concepts: list[dict], project_name: str):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._concepts = concepts
        self._project_name = project_name

    async def _work(self) -> str:
        return await knowledge_debt.generate_summary(
            self._router, self._concepts, self._project_name,
        )

    def _on_ok(self, summary: str) -> None:
        self.finished_ok.emit(summary)

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(str(e))


class CurriculumSkeletonWorker(AsyncWorker):
    """LLM 生成课程骨架."""
    progress = Signal(object)
    finished_ok = Signal(object)
    finished_err = Signal(str)

    def __init__(self, router: "LLMRouter", project_id: int, project_path: str,
                 concepts: list, user_profile: dict | None,
                 cross_mastered: list[str] | None = None,
                 cross_learning: list[str] | None = None):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._project_id = project_id
        self._project_path = project_path
        self._concepts = concepts
        self._user_profile = user_profile
        self._cross_mastered = cross_mastered or []
        self._cross_learning = cross_learning or []
        # 用于 thinking_indicator 跨 widget 重建时显示真实 elapsed
        self.start_ts: float = time.time()

    async def _work(self):
        from ..engine import curriculum_planner
        return await curriculum_planner.generate_skeleton(
            self._router, self._project_id, self._project_path,
            self._concepts, self._user_profile,
            cross_mastered=self._cross_mastered,
            cross_learning=self._cross_learning,
            progress=self.progress.emit,
            persist=False,
        )

    def _on_ok(self, curr) -> None:
        if curr:
            self.finished_ok.emit(curr)
        else:
            self.finished_err.emit("LLM 没返回合法 JSON, 重试或换个项目看看")

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(str(e))


class LessonDetailWorker(AsyncWorker):
    """LLM 生成单 lesson 详情."""
    progress = Signal(object)
    finished_ok = Signal(str, object)
    finished_err = Signal(str, str)

    def __init__(self, router, curriculum, lesson_id: str, user_profile: dict | None):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._curr = deepcopy(curriculum)
        self._lesson_id = lesson_id
        self._profile = user_profile
        # 用于 thinking_indicator 跨 widget 重建时显示真实 elapsed
        self.start_ts: float = time.time()

    async def _work(self):
        from ..engine import curriculum_planner
        return await curriculum_planner.generate_lesson_detail(
            self._router, self._curr, self._lesson_id, self._profile,
            progress=self.progress.emit,
            persist=False,
        )

    def _on_ok(self, detail) -> None:
        if detail:
            self.finished_ok.emit(self._lesson_id, detail)
        else:
            self.finished_err.emit(
                self._lesson_id,
                "模型没有生成完整、可练习的课程内容。当前关卡已保留，可以重新生成。",
            )

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(self._lesson_id, str(e))


class GradeWorker(AsyncWorker):
    """LLM 判分."""
    progress = Signal(object)
    finished_ok = Signal(str, str, str)
    finished_err = Signal(str, str)

    def __init__(self, router, lesson_id: str, exercise, user_answer: str):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._lesson_id = lesson_id
        self._exercise = exercise
        self._answer = user_answer
        self._result_receipt: tuple["DB", int, str, str] | None = None

    def configure_result_receipt(
        self,
        db: "DB",
        *,
        project_id: int,
        exercise_sha256: str,
        answer_sha256: str,
    ) -> None:
        self._result_receipt = (
            db,
            int(project_id),
            str(exercise_sha256),
            str(answer_sha256),
        )

    async def _work(self):
        from ..engine import curriculum_planner
        return await curriculum_planner.grade_exercise(
            self._router, self._exercise, self._answer,
            progress=self._emit_progress,
        )

    def _emit_progress(self, event: dict) -> None:
        if isinstance(event, dict):
            event = dict(event)
            event["lesson_id"] = self._lesson_id
        self.progress.emit(event)

    def _on_ok(self, result) -> None:
        grade, fb = result
        if self._result_receipt is not None:
            db, project_id, exercise_sha256, answer_sha256 = self._result_receipt
            config = getattr(self._router, "config", None)
            model_route = ":".join(
                value
                for value in (
                    str(getattr(config, "provider", "") or "").strip(),
                    str(getattr(config, "model", "") or "").strip(),
                )
                if value
            )
            try:
                db.upsert_grade_result_receipt(
                    project_id=project_id,
                    lesson_key=self._lesson_id,
                    exercise_sha256=exercise_sha256,
                    answer_sha256=answer_sha256,
                    grade=grade,
                    feedback=fb,
                    model_route=model_route,
                )
            except Exception:
                logger.exception(
                    "判分结果回执写入失败，继续交给当前界面保存: {}",
                    self._lesson_id,
                )
        self.finished_ok.emit(self._lesson_id, grade, fb)

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(self._lesson_id, str(e))


class GradeProgressWorker(QThread):
    """Persist one graded checkpoint without blocking the Qt event loop."""

    finished_ok = Signal(str, str, str, object)
    finished_err = Signal(str, str, str, str)

    def __init__(
        self,
        db: "DB",
        *,
        project_id: int,
        lesson_key: str,
        grade: str,
        feedback: str,
        occurred_at: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._db_path = Path(db.path)
        self._project_id = int(project_id)
        self._lesson_key = lesson_key
        self._grade = grade
        self._feedback = feedback
        self._occurred_at = occurred_at

    def request_stop(self) -> None:
        self.requestInterruption()

    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        db = None
        try:
            from ..data.db import DB
            from ..engine import learning_progress

            db = DB(self._db_path)
            award = learning_progress.record_grade(
                db,
                project_id=self._project_id,
                lesson_key=self._lesson_key,
                grade=self._grade,
                occurred_at=self._occurred_at,
                cancelled=self.isInterruptionRequested,
            )
            if not self.isInterruptionRequested():
                self.finished_ok.emit(
                    self._lesson_key,
                    self._grade,
                    self._feedback,
                    award,
                )
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.finished_err.emit(
                    self._lesson_key,
                    self._grade,
                    self._feedback,
                    str(exc),
                )
        finally:
            if db is not None:
                db.close()


class ExerciseRetryWorker(AsyncWorker):
    """Task C: 用户答错时, 后台让 LLM 出一道同 type、同目标的新证据题."""
    progress = Signal(object)
    finished_ok = Signal(str, object)   # lesson_key, new_exercise
    finished_err = Signal(str, str)     # lesson_key, error_msg

    def __init__(self, router: "LLMRouter", lesson_key: str, curriculum,
                 lesson_id: str, old_exercise, user_answer: str, grade_feedback: str,
                 retry_level: int = 1):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._lesson_key = lesson_key
        self._curr = curriculum
        self._lesson_id = lesson_id
        self._old_ex = old_exercise
        self._answer = user_answer
        self._feedback = grade_feedback
        self._retry_level = max(1, int(retry_level))
        # 后台任务, 不阻 UI
        self._user_facing = False

    async def _work(self):
        from ..engine import curriculum_planner
        return await curriculum_planner.generate_retry_exercise(
            self._router, self._curr, self._lesson_id,
            self._old_ex, self._answer, self._feedback,
            progress=self.progress.emit,
            retry_level=self._retry_level,
        )

    def _on_ok(self, new_ex) -> None:
        if new_ex is None:
            self.finished_err.emit(self._lesson_key, "LLM 没出合法 JSON")
        else:
            self.finished_ok.emit(self._lesson_key, new_ex)

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(self._lesson_key, str(e))


class DailySummaryWorker(AsyncWorker):
    """LLM 生成每日复盘总结."""
    progress = Signal(object)
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, router: "LLMRouter", date_str: str, day_messages: list[dict]):
        super().__init__()
        self._router = _snapshot_task_router(router)
        self._date = date_str
        self._msgs = day_messages

    async def _work(self) -> str:
        return await daily_summary.generate_summary(
            self._router, self._date, self._msgs,
            progress=self.progress.emit,
        )

    def _on_ok(self, summary: str) -> None:
        self.finished_ok.emit(summary)

    def _on_err(self, e: Exception) -> None:
        self.finished_err.emit(str(e))
