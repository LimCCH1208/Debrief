"""CurriculumController — 课程骨架生成 / lesson 详情懒加载+预生成 / 例题判分.

从 MainWindow 抽出来的最大业务模块. 三大功能:
- 课表骨架: 项目导入后异步生成当前课季的主线 lesson
- lesson 详情: 用户点开才生成, 同时后台预生成 N+1/N+2
- 例题判分: predict_output / cloze / MCQ 三种 grading
"""
from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime
import hashlib
import json
from typing import TYPE_CHECKING

from loguru import logger

from ..util.async_worker import worker_is_active
from .import_controller import count_project_concepts
from .model_readiness import has_model_credentials

if TYPE_CHECKING:
    from ..ui.main_window import MainWindow


_GRADE_RECEIPT_VERSION = 1


def _grade_exercise_sha256(exercise: object) -> str:
    payload = {
        "version": _GRADE_RECEIPT_VERSION,
        "type": str(getattr(exercise, "type", "") or ""),
        "intro": str(getattr(exercise, "intro", "") or ""),
        "options": [
            str(value or "") for value in (getattr(exercise, "options", []) or [])
        ],
        "code": str(getattr(exercise, "code", "") or ""),
        "language": str(getattr(exercise, "language", "") or ""),
        "expected_output": str(
            getattr(exercise, "expected_output", "") or ""
        ),
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _grade_answer_sha256(answer: str) -> str:
    normalized = str(answer or "").strip().replace("\r\n", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _lesson_field(lesson: object, name: str, default):
    if isinstance(lesson, dict):
        return lesson.get(name, default)
    return getattr(lesson, name, default)


def _lesson_progress_identity(
    lesson: object,
) -> tuple[int, str, frozenset[str], frozenset[str]]:
    try:
        part = max(1, int(_lesson_field(lesson, "part", 1) or 1))
    except (TypeError, ValueError):
        part = 1
    title = " ".join(
        str(_lesson_field(lesson, "title", "") or "").casefold().split()
    )
    concepts = {
        str(value or "").strip().casefold()
        for value in (_lesson_field(lesson, "concept_refs", []) or [])
        if str(value or "").strip()
    }
    files: set[str] = set()
    for ref in (_lesson_field(lesson, "user_code_refs", []) or []):
        file_value = _lesson_field(ref, "file", "")
        normalized = str(file_value or "").strip().replace("\\", "/").casefold()
        if normalized:
            files.add(normalized)
    return part, title, frozenset(concepts), frozenset(files)


def _source_refresh_lesson_map(
    old_lessons: list[object],
    new_lessons: list[object],
) -> dict[str, str]:
    """Map only lessons whose refreshed semantic identity is still trustworthy."""
    new_by_id = {
        str(_lesson_field(lesson, "id", "") or "").strip(): lesson
        for lesson in new_lessons
        if str(_lesson_field(lesson, "id", "") or "").strip()
    }
    mapping: dict[str, str] = {}
    used_new_ids: set[str] = set()

    def compatible(old: object, new: object) -> bool:
        old_part, old_title, old_concepts, old_files = _lesson_progress_identity(old)
        new_part, new_title, new_concepts, new_files = _lesson_progress_identity(new)
        return (
            old_part == new_part
            and old_title == new_title
            and (
                bool(old_concepts.intersection(new_concepts))
                or bool(old_files.intersection(new_files))
                or (
                    not old_concepts
                    and not new_concepts
                    and not old_files
                    and not new_files
                )
            )
        )

    for old in old_lessons:
        old_id = str(_lesson_field(old, "id", "") or "").strip()
        if not old_id:
            continue
        same_id = new_by_id.get(old_id)
        if same_id is not None and compatible(old, same_id):
            mapping[old_id] = old_id
            used_new_ids.add(old_id)
            continue
        old_part, _old_title, old_concepts, old_files = _lesson_progress_identity(old)
        if not old_concepts:
            continue
        candidates: list[tuple[tuple[int, int], str]] = []
        for new_id, new in new_by_id.items():
            if new_id in used_new_ids:
                continue
            new_part, _new_title, new_concepts, new_files = (
                _lesson_progress_identity(new)
            )
            concept_overlap = old_concepts.intersection(new_concepts)
            if old_part != new_part or not concept_overlap:
                continue
            score = (
                len(concept_overlap),
                len(old_files.intersection(new_files)),
            )
            candidates.append((score, new_id))
        if not candidates:
            continue
        best_score = max(score for score, _new_id in candidates)
        best_ids = [
            new_id for score, new_id in candidates if score == best_score
        ]
        if len(best_ids) == 1:
            mapping[old_id] = best_ids[0]
            used_new_ids.add(best_ids[0])
    return mapping


class CurriculumController:
    """处理: 课表骨架 / lesson 详情 / 后台预生成 / 例题判分 / 跳代码 / 切 chat."""

    _MAX_CONCURRENT_PREFETCH = 1  # 模型长请求串行执行，当前课始终优先
    _MAX_SUPPORT_LEVEL = 5        # 教学支持强度封顶，但练习可以继续重出
    _WAITING_MODEL_GRADE_BEAT = "waiting_model_grade"

    def __init__(self, mw: "MainWindow"):
        self._mw = mw
        self._pending_model_lesson_id: str | None = None
        self._visible_generation_status_key: tuple[str, str] | None = None
        self._pending_model_submission: tuple[str, str] | None = None
        self._pending_model_submissions: dict[str, str] = {}
        self._pending_model_retry_key: str | None = None
        self._pending_interrupted_grade_keys: dict[str, str] = {}
        self._pending_model_skeleton = False
        # Task C: lesson_id -> 已经重出过几道题 (per lesson, 非 per exercise)
        self._retry_count: dict[str, int] = {}
        # Task C: lesson_key -> ExerciseRetryWorker, 防 GC + dedup
        self._retry_workers: dict[str, object] = {}
        self._pending_runtime_retry_keys: set[str] = set()
        self._runtime_project_tokens: dict[
            str,
            tuple[
                str,
                tuple[int, int | None, str],
                int,
                tuple[str | None, int | None],
            ],
        ] = {}
        self._runtime_evidence_snapshots: dict[str, tuple[str, tuple]] = {}
        self._pending_review_lessons: set[str] = set()
        self._progress_workers: dict[str, object] = {}
        self._curriculum_epoch = 0
        self._pending_source_refresh_count = 0
        self._pending_source_refresh_lessons: list[dict] | None = None
        self._pending_source_refresh_activity: dict[str, list[dict]] | None = None
        self._pending_source_refresh_reason = ""
        self._regeneration_fallback_curriculum = None

    def reset_project_context(self) -> None:
        """Clear controller state that must never cross a project boundary."""
        self._curriculum_epoch += 1
        self._pending_model_lesson_id = None
        self._visible_generation_status_key = None
        self._pending_model_submission = None
        self._pending_model_submissions.clear()
        self._pending_model_retry_key = None
        self._pending_interrupted_grade_keys.clear()
        self._pending_model_skeleton = False
        self._retry_count.clear()
        self._pending_runtime_retry_keys.clear()
        self._runtime_project_tokens.clear()
        self._runtime_evidence_snapshots.clear()
        self._pending_review_lessons.clear()
        self._progress_workers.clear()
        self._pending_source_refresh_count = 0
        self._pending_source_refresh_lessons = None
        self._pending_source_refresh_activity = None
        self._pending_source_refresh_reason = ""
        self._regeneration_fallback_curriculum = None

    def _current_project_token(self) -> tuple[int, int | None, str]:
        mw = self._mw
        return (
            int(getattr(mw, "_project_epoch", 0)),
            getattr(mw, "_project_id", None),
            str(getattr(mw, "_project_root", "") or ""),
        )

    def _stamp_project_worker(self, worker) -> None:
        mw = self._mw
        setattr(worker, "_debrief_project_epoch", int(getattr(mw, "_project_epoch", 0)))
        setattr(worker, "_debrief_model_epoch", int(getattr(mw, "_model_epoch", 0)))
        setattr(worker, "_debrief_project_id", getattr(mw, "_project_id", None))
        setattr(worker, "_debrief_project_root", str(getattr(mw, "_project_root", "") or ""))
        setattr(worker, "_debrief_curriculum_epoch", self._curriculum_epoch)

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
            and int(getattr(worker, "_debrief_curriculum_epoch", -1))
            == self._curriculum_epoch
        )

    def _progress_worker_is_current(self, worker) -> bool:
        """Accept local progress writes across model-only configuration changes."""
        mw = self._mw
        return (
            int(getattr(worker, "_debrief_project_epoch", -1))
            == int(getattr(mw, "_project_epoch", 0))
            and getattr(worker, "_debrief_project_id", None)
            == getattr(mw, "_project_id", None)
            and str(getattr(worker, "_debrief_project_root", ""))
            == str(getattr(mw, "_project_root", "") or "")
            and int(getattr(worker, "_debrief_curriculum_epoch", -1))
            == self._curriculum_epoch
        )

    def _dispatch_project_worker(self, worker, callback, *args) -> None:
        if not self._project_worker_is_current(worker):
            logger.info("丢弃已切换项目的 {} 结果", type(worker).__name__)
            return
        callback(*args)

    def _dispatch_lesson_worker(self, worker, callback, *args) -> None:
        setattr(worker, "_debrief_request_pending", False)
        self._dispatch_project_worker(worker, callback, *args)

    def _dispatch_grade_worker(self, worker, callback, *args) -> None:
        setattr(worker, "_debrief_request_pending", False)
        self._dispatch_project_worker(worker, callback, *args)

    def _dispatch_grade_success(
        self,
        worker,
        lesson_id: str,
        grade: str,
        feedback: str,
    ) -> None:
        setattr(worker, "_debrief_request_pending", False)
        if not self._project_worker_is_current(worker):
            logger.info(
                "判分结果已保存为本地回执，等待返回原项目后恢复: {}",
                lesson_id,
            )
            return
        if self.on_grade_ok(lesson_id, grade, feedback):
            self._delete_grade_result_receipt(lesson_id)

    @staticmethod
    def _worker_error_kind(worker: object) -> str:
        error = getattr(worker, "_debrief_last_error", None)
        return str(getattr(error, "kind", "") or "")

    @staticmethod
    def _requires_model_setup(error_kind: str, message: str) -> bool:
        if error_kind:
            return error_kind == "authentication"
        lowered = str(message or "").lower()
        return any(
            marker in lowered
            for marker in (
                "401",
                "403",
                "api key 无效",
                "invalid api key",
                "authentication",
                "unauthorized",
                "forbidden",
            )
        )

    # ===================== 入口: 展示复盘路线 =====================

    def show_curriculum(self, *, source_scan_current: bool = False) -> None:
        mw = self._mw
        recovered_route_replacement = False
        logger.info(
            "show_curriculum 触发: project_id={}, project_root={}",
            mw._project_id, mw._project_root,
        )
        try:
            if mw._project_id is None or mw._project_root is None:
                mw._curriculum_view.show_no_project()
                mw._show_page(mw._curriculum_view)
                return
            memory_label = getattr(mw, "_debt_label", None)
            if memory_label is not None:
                memory_label.setText(
                    f"{mw._project_root.name} · "
                    f"{count_project_concepts(mw._concepts)} 个概念"
                )
            mw._curriculum_view.set_project_context(mw._project_root)
            mw._show_page(mw._curriculum_view)
            from ..engine import curriculum_planner
            if (
                mw._curriculum is not None
                and curriculum_planner.invalidate_curriculum_if_source_changed(
                    mw._curriculum
                )
            ):
                mw._curriculum = None
            if mw._curriculum is None:
                mw._curriculum = curriculum_planner.load_curriculum(
                    mw._project_id,
                    expected_project_path=mw._project_root,
                )
            source_refresh_pending = (
                curriculum_planner.curriculum_source_change_pending(
                    mw._project_id
                )
            )
            notice = {}
            if source_refresh_pending:
                notice = (
                    curriculum_planner.read_curriculum_source_change(
                        mw._project_id
                    )
                    or {}
                )
            refresh_reason = str(
                notice.get("refresh_reason") or "source_changed"
            )
            pending_refresh_was_loaded = (
                self._pending_source_refresh_lessons is not None
            )
            if source_refresh_pending:
                self._restore_pending_source_refresh_notice(notice)
            if (
                source_refresh_pending
                and mw._curriculum is not None
                and mw._curriculum.skeleton
                and curriculum_planner.curriculum_route_replacement_matches(
                    mw._curriculum
                )
            ):
                refresh_mapping = self._prepare_source_refresh_progress(
                    mw._curriculum
                )
                if not self._apply_source_refresh_progress(refresh_mapping):
                    self._defer_unreconciled_curriculum()
                    return
                recovered_route_replacement = self._finalize_source_refresh(
                    True
                )
                if recovered_route_replacement:
                    self._regeneration_fallback_curriculum = None
            elif (
                source_refresh_pending
                and mw._curriculum is not None
                and refresh_reason == "manual_regeneration"
            ):
                curriculum_planner.clear_curriculum_source_change(
                    mw._project_id
                )
                self._pending_source_refresh_lessons = None
                self._pending_source_refresh_activity = None
                self._pending_source_refresh_reason = ""
            if (
                mw._curriculum is None
                and source_refresh_pending
            ):
                refresh_message = (
                    (
                        "debrief 已升级课程结构，正在按新版教学标准重新编排路线；"
                        "原课程中的作答、判分和学习进度会迁移到对应关卡。"
                    )
                    if refresh_reason == "prompt_upgrade"
                    else (
                        "检测到课程引用的项目代码已更新。debrief 正在重新扫描项目并重建路线；"
                        "作答、XP、已掌握概念和历史复盘都会保留。"
                    )
                )
                if refresh_reason == "source_changed":
                    mw._curriculum_view.show_refreshing_project_evidence(
                        refresh_message
                    )
                else:
                    mw._curriculum_view.show_generating(refresh_message)
                if (
                    not source_scan_current
                    and not pending_refresh_was_loaded
                    and refresh_reason == "source_changed"
                ):
                    mw._status_label.setText("项目代码已更新 · 正在重新扫描并刷新课程")
                    mw._import_ctrl.import_project(mw._project_root)
                    return
            if mw._curriculum is not None and mw._curriculum.skeleton:
                self._reconcile_durable_lesson_completions()
                evidence_changed = (
                    curriculum_planner.reconcile_generated_curriculum_evidence(
                        mw._curriculum,
                        mw._concepts or [],
                    )
                    if mw._curriculum.outline_source == "model"
                    else curriculum_planner.bind_curriculum_evidence(
                        mw._curriculum,
                        mw._concepts or [],
                    )
                )
                if evidence_changed:
                    curriculum_planner.save_curriculum(mw._curriculum)
                self._reconcile_runtime_receipts()
                mw._curriculum_view.set_curriculum(mw._curriculum)
                self._reconcile_grade_result_receipts()
                self._sync_game_states()
                if recovered_route_replacement:
                    self._announce_source_refresh()
                    if self._pending_source_refresh_count <= 0:
                        mw._status_label.setText(
                            "课程已重新编排 · 学习进度和历史记录已恢复"
                        )
                self._reconcile_cached_grade_progress()
                pending_submissions = self._find_persisted_model_submissions()
                if pending_submissions:
                    for pending_submission in pending_submissions:
                        self._remember_pending_model_submission(*pending_submission)
                    first_lesson = pending_submissions[0][0].split("#", 1)[0]
                    self._pending_model_lesson_id = first_lesson
                    if self._has_model_credentials():
                        self.resume_after_model_setup()
                    else:
                        self.on_lesson_open_requested(first_lesson)
                else:
                    interrupted_submission = (
                        self._find_persisted_ungraded_submission()
                    )
                    if interrupted_submission is not None:
                        self.on_lesson_open_requested(
                            interrupted_submission[0].split("#", 1)[0]
                        )
                return
            self.kick_off_skeleton_worker()
        except Exception as e:
            # Hotfix 2: 防御性处理 — 异常不冒泡, 让用户停在 curriculum_view 看到错误
            # 否则 on_import_done 的 except 会强制切到 split_view, 用户彻底看不到复盘路线
            logger.exception("show_curriculum 失败")
            try:
                mw._curriculum_view.show_error(
                    f"复盘路线加载失败: {type(e).__name__}: {str(e)[:200]}"
                )
                mw._show_page(mw._curriculum_view)
            except Exception:
                logger.exception("show_curriculum fallback 也失败")

    def _restore_pending_source_refresh_notice(self, notice: dict) -> None:
        if self._pending_source_refresh_lessons is not None:
            return
        self._pending_source_refresh_count = len(
            notice.get("changed_files") or []
        )
        self._pending_source_refresh_reason = str(
            notice.get("refresh_reason") or "source_changed"
        )
        rows = notice.get("route_lessons")
        self._pending_source_refresh_lessons = (
            [dict(row) for row in rows if isinstance(row, dict)]
            if isinstance(rows, list)
            else []
        )
        activity = notice.get("recovery_activity")
        self._pending_source_refresh_activity = (
            {
                str(lesson_id): [
                    dict(entry)
                    for entry in entries
                    if isinstance(entry, dict)
                ]
                for lesson_id, entries in activity.items()
                if isinstance(entries, list)
            }
            if isinstance(activity, dict)
            else {}
        )

    # ===================== 骨架生成 =====================

    def kick_off_skeleton_worker(self) -> None:
        mw = self._mw
        if mw._curriculum_worker and mw._curriculum_worker.isRunning():
            return
        if self._pending_source_refresh_reason == "source_changed":
            if self._recover_with_local_curriculum(
                "项目代码已更新，课程地图改用最新本地证据刷新。",
                model_failed=False,
            ):
                return
        if not self._has_model_credentials():
            preserved = self._regeneration_fallback_curriculum
            if (
                preserved is not None
                and str(getattr(preserved, "outline_source", "model") or "model")
                != "local"
            ):
                mw._curriculum = preserved
                self._pending_model_skeleton = True
                mw._curriculum_view.show_regeneration_failed_preserving_course(
                    "重新编排需要先连接复盘模型。",
                    model_setup_required=True,
                )
                mw._status_label.setText(
                    "重新编排需要先连接复盘模型 · 原课程和学习进度已保留"
                )
                return
            from ..engine.curriculum_planner import (
                build_local_curriculum_outline,
            )

            regenerated_existing = self._regeneration_fallback_curriculum is not None
            curriculum = build_local_curriculum_outline(
                mw._project_id,
                str(mw._project_root),
                mw._concepts or [],
            )
            refresh_mapping = self._prepare_source_refresh_progress(
                curriculum
            )
            try:
                saved = self._save_curriculum_with_refresh_journal(
                    curriculum,
                    refresh_mapping,
                )
            except Exception:
                logger.exception("本地课程地图缓存写入失败")
                saved = False
            reconciled = self._apply_source_refresh_progress(
                refresh_mapping
            ) if saved is not False else False
            refresh_finalized = self._finalize_source_refresh(
                saved is not False and reconciled
            )
            if saved is False:
                self._reject_unsaved_curriculum()
                return
            if not reconciled:
                self._defer_unreconciled_curriculum()
                return
            mw._curriculum = curriculum
            mw._curriculum_view.set_curriculum(curriculum)
            if refresh_finalized:
                self._sync_game_states()
                self._announce_source_refresh()
            if regenerated_existing and self._pending_source_refresh_count <= 0:
                mw._status_label.setText(
                    "课程已重新编排 · 学习进度和历史记录已保留"
                )
            self._regeneration_fallback_curriculum = None
            return
        if self._regeneration_fallback_curriculum is not None:
            mw._curriculum_view.show_regenerating_preserving_course()
        else:
            mw._curriculum_view.show_generating(
                (
                    "项目代码已重新扫描，正在按最新证据编排课程。"
                    "XP、已掌握概念和历史复盘保持不变。"
                )
                if self._pending_source_refresh_count
                else None
            )
        profile = mw._chat_ctrl.build_user_profile()
        # 跨项目知识 — 看用户在其它项目里已掌握/在学的概念
        cross_mastered: list[str] = []
        cross_learning: list[str] = []
        if mw._db is not None:
            try:
                (
                    cross_mastered,
                    cross_learning,
                ) = mw._db.list_transferable_user_concepts(
                    mw._project_id,
                    mw._concepts or [],
                    str(mw._project_root),
                )
            except Exception:
                logger.exception("拉跨项目知识库失败, 用空列表")
        from .workers import CurriculumSkeletonWorker
        worker = CurriculumSkeletonWorker(
            mw._router, mw._project_id, str(mw._project_root),
            mw._concepts or [], profile,
            cross_mastered=cross_mastered, cross_learning=cross_learning,
        )
        self._stamp_project_worker(worker)
        worker.progress.connect(
            lambda event, worker=worker: self._dispatch_project_worker(
                worker, self.on_generation_progress, event
            )
        )
        worker.finished_ok.connect(
            lambda curriculum, worker=worker: self._dispatch_project_worker(
                worker, self.on_skeleton_ok, curriculum
            )
        )
        worker.finished_err.connect(
            lambda error, worker=worker: self._dispatch_project_worker(
                worker,
                self.on_skeleton_err,
                error,
                self._worker_error_kind(worker),
            )
        )
        mw._curriculum_worker = worker
        worker.start()

    def on_skeleton_ok(self, curr) -> None:
        mw = self._mw
        self._pending_model_skeleton = False
        regenerated_existing = self._regeneration_fallback_curriculum is not None
        from ..engine import curriculum_planner
        curriculum_planner.reconcile_generated_curriculum_evidence(
            curr,
            mw._concepts or [],
        )
        refresh_mapping = self._prepare_source_refresh_progress(curr)
        try:
            saved = self._save_curriculum_with_refresh_journal(
                curr,
                refresh_mapping,
            )
        except Exception:
            logger.exception("课程地图缓存写入失败")
            saved = False
        reconciled = self._apply_source_refresh_progress(
            refresh_mapping
        ) if saved is not False else False
        refresh_finalized = self._finalize_source_refresh(
            saved is not False and reconciled
        )
        if saved is False:
            self._reject_unsaved_curriculum()
            return
        if not reconciled:
            self._defer_unreconciled_curriculum()
            return
        mw._curriculum = curr
        mw._curriculum_view.set_curriculum(curr)
        if refresh_finalized:
            self._sync_game_states()
            self._announce_source_refresh()
        if regenerated_existing and self._pending_source_refresh_count <= 0:
            mw._status_label.setText(
                "课程已重新编排 · 学习进度和历史记录已保留"
            )
        self._regeneration_fallback_curriculum = None
        logger.info("复盘路线生成: {} 个 lesson", len(curr.skeleton))

    def _reject_unsaved_curriculum(self) -> None:
        """Keep an uncommitted route out of the learner-facing state."""
        mw = self._mw
        preserved = self._regeneration_fallback_curriculum
        message = (
            "新课程地图已经生成，但没有安全写入磁盘。"
            "请检查磁盘空间或应用数据目录权限后重新生成。"
        )
        if preserved is not None:
            mw._curriculum = preserved
            mw._curriculum_view.set_curriculum(preserved)
            mw._curriculum_view.show_regeneration_failed_preserving_course(
                f"{message}\n原课程和学习进度仍然保留。",
            )
            mw._status_label.setText(
                "新课程未保存 · 原课程和学习进度已保留"
            )
            return
        mw._curriculum = None
        mw._curriculum_view.show_error(message)
        mw._status_label.setText(
            "课程地图未保存 · 恢复记录尚未安全保存 · 尚未发布到学习路线"
            if self._pending_source_refresh_lessons is not None
            else "课程地图未保存 · 尚未发布到学习路线"
        )

    def _defer_unreconciled_curriculum(self) -> None:
        """Hide a saved replacement until its learning history is migrated."""
        mw = self._mw
        message = (
            "新课程地图已经安全保存，但原课程的作答、XP、掌握度和关卡位置"
            "还没有完整迁移。点击“继续恢复课程”会在本地重试，"
            "不会重新调用复盘模型。"
        )
        mw._curriculum = None
        show_pending = getattr(
            mw._curriculum_view,
            "show_route_recovery_pending",
            None,
        )
        if callable(show_pending):
            show_pending(message)
        else:
            mw._curriculum_view.show_error(message)
        mw._status_label.setText(
            "课程地图已保存 · 学习进度迁移待恢复 · 尚未发布"
        )

    def _prepare_source_refresh_progress(
        self,
        curriculum,
    ) -> dict[str, str] | None:
        old_lessons = self._pending_source_refresh_lessons
        if old_lessons is None:
            return None
        mw = self._mw
        new_lessons = curriculum.skeleton
        mapping = _source_refresh_lesson_map(old_lessons, new_lessons)
        completed_ids = {
            new_id
            for old_id, new_id in mapping.items()
            if (
                (row := mw._db.get_learning_node_state(mw._project_id, old_id))
                and str(row.get("state") or "") in {"archived", "review_due"}
            )
        }
        for lesson in new_lessons:
            lesson_id = str(_lesson_field(lesson, "id", "") or "").strip()
            if lesson_id in completed_ids:
                if isinstance(lesson, dict):
                    lesson["status"] = "completed"
                else:
                    lesson.status = "completed"
        pending_activity = self._pending_source_refresh_activity or {}
        old_titles = {
            str(_lesson_field(lesson, "id", "") or "").strip(): str(
                _lesson_field(lesson, "title", "") or ""
            ).strip()
            for lesson in old_lessons
            if str(_lesson_field(lesson, "id", "") or "").strip()
        }
        for old_lesson_id, entries in pending_activity.items():
            new_lesson_id = mapping.get(old_lesson_id)
            if not new_lesson_id:
                new_lesson_id = f"unmapped:{old_lesson_id}"
            destination = curriculum.recovery_activity.setdefault(
                new_lesson_id,
                [],
            )
            known = {
                repr(sorted(entry.items()))
                for entry in destination
                if isinstance(entry, dict)
            }
            for entry in entries:
                entry = dict(entry)
                entry.setdefault(
                    "source_lesson_title",
                    old_titles.get(str(old_lesson_id), ""),
                )
                fingerprint = repr(sorted(entry.items()))
                if fingerprint not in known:
                    destination.append(entry)
                    known.add(fingerprint)
        return mapping

    def _apply_source_refresh_progress(
        self,
        mapping: dict[str, str] | None,
    ) -> bool:
        if mapping is None:
            return True
        mw = self._mw
        try:
            result = mw._db.reconcile_learning_route_state(
                mw._project_id,
                mapping,
            )
        except Exception:
            logger.exception("课程刷新后的学习状态迁移失败")
            mw._status_label.setText(
                "新课程已保存，但学习进度尚未安全迁移 · 可重新生成重试"
            )
            return False
        logger.info(
            "课程刷新后保留学习状态: lessons={} nodes={} runs={} events={} mastery={} answers={}",
            len(mapping),
            result.get("node_states", 0),
            result.get("quest_runs", 0),
            result.get("learning_events", 0),
            result.get("mastery_evidence", 0),
            sum(
                len(entries)
                for entries in (
                    self._pending_source_refresh_activity or {}
                ).values()
            ),
        )
        return True

    def _save_curriculum_with_refresh_journal(
        self,
        curriculum,
        mapping: dict[str, str] | None,
    ) -> bool:
        from ..engine import curriculum_planner

        if mapping is None:
            return curriculum_planner.save_curriculum(curriculum)
        staged = curriculum_planner.stage_curriculum_route_replacement(
            curriculum
        )
        if not staged and self._pending_source_refresh_lessons is not None:
            staged = (
                curriculum_planner.begin_curriculum_route_replacement_snapshot(
                    self._mw._project_id,
                    [
                        dict(row) if isinstance(row, dict) else asdict(row)
                        for row in self._pending_source_refresh_lessons
                    ],
                    self._pending_source_refresh_activity or {},
                    refresh_reason=(
                        self._pending_source_refresh_reason
                        or "manual_regeneration"
                    ),
                )
                and curriculum_planner.stage_curriculum_route_replacement(
                    curriculum
                )
            )
        if not staged:
            self._mw._status_label.setText(
                "课程刷新记录暂时无法安全保存 · 原课程和学习进度保持不变"
            )
            return False
        return curriculum_planner.save_curriculum(curriculum)

    def _finalize_source_refresh(self, saved: bool | None) -> bool:
        if self._pending_source_refresh_lessons is None:
            return True
        if saved is False:
            self._mw._status_label.setText(
                "新课程已生成，但恢复记录尚未安全保存 · 可重新生成重试"
            )
            return False
        from ..engine import curriculum_planner

        curriculum_planner.clear_curriculum_source_change(self._mw._project_id)
        self._pending_source_refresh_lessons = None
        self._pending_source_refresh_activity = None
        self._pending_source_refresh_reason = ""
        return True

    def _recover_with_local_curriculum(
        self,
        err: str,
        *,
        model_failed: bool = True,
    ) -> bool:
        """Keep the course usable when a configured model cannot finish its map."""
        mw = self._mw
        try:
            from ..engine.curriculum_planner import (
                build_local_curriculum_outline,
            )

            curriculum = build_local_curriculum_outline(
                mw._project_id,
                str(mw._project_root),
                mw._concepts or [],
            )
            if not curriculum.skeleton:
                return False
            source_refresh_count = self._pending_source_refresh_count
            refresh_mapping = self._prepare_source_refresh_progress(curriculum)
            try:
                saved = self._save_curriculum_with_refresh_journal(
                    curriculum,
                    refresh_mapping,
                )
            except Exception:
                logger.exception("本地恢复课程地图缓存写入失败")
                saved = False
            reconciled = self._apply_source_refresh_progress(
                refresh_mapping
            ) if saved is not False else False
            refresh_finalized = self._finalize_source_refresh(
                saved is not False and reconciled
            )
            if saved is False:
                self._reject_unsaved_curriculum()
                return True
            if not reconciled:
                self._defer_unreconciled_curriculum()
                return True
            mw._curriculum = curriculum
            mw._curriculum_view.set_curriculum(curriculum)
            if refresh_finalized:
                self._sync_game_states()
                self._announce_source_refresh()
            self._regeneration_fallback_curriculum = None
            self._pending_model_skeleton = False
            if saved:
                if model_failed:
                    status = (
                        "模型暂时未完成路线 · 已按最新本地代码生成可继续学习的课程地图"
                        if source_refresh_count
                        else "模型暂时未完成路线 · 已从本地项目证据生成课程地图"
                    )
                else:
                    status = "项目代码已更新 · 课程地图已按本地证据刷新"
            else:
                status = "本地课程地图已生成，但恢复记录尚未安全保存 · 可重新生成重试"
            mw._status_label.setText(status)
            log = logger.warning if model_failed else logger.info
            log(
                "recovered curriculum with local project evidence: {}",
                str(err or "")[:160],
            )
            return True
        except Exception:
            logger.exception("本地课程路线恢复失败")
            return False

    def _announce_source_refresh(self) -> None:
        count = self._pending_source_refresh_count
        if count <= 0:
            return
        self._pending_source_refresh_count = 0
        view = self._mw._curriculum_view
        announce = getattr(view, "show_source_refreshed", None)
        if callable(announce):
            announce(count)
        self._mw._status_label.setText(
            f"课程已按最新项目代码刷新 · {count} 个证据文件发生变化"
        )

    def on_skeleton_err(self, err: str, error_kind: str = "") -> None:
        self._pending_model_skeleton = True
        message = (
            f"复盘路线生成失败: {err}\n"
            "当前项目证据已经保留，重新生成即可从这里继续。"
        )
        if self._regeneration_fallback_curriculum is not None:
            self._mw._curriculum = self._regeneration_fallback_curriculum
            self._mw._curriculum_view.show_regeneration_failed_preserving_course(
                message,
                model_setup_required=self._requires_model_setup(error_kind, err),
            )
            self._mw._status_label.setText(
                "重新编排未完成 · 原课程和学习进度已保留"
            )
            return
        if (
            not self._requires_model_setup(error_kind, err)
            and self._recover_with_local_curriculum(err)
        ):
            return
        if self._requires_model_setup(error_kind, err):
            self._mw._curriculum_view.show_model_required(
                message,
                retry_enabled=True,
            )
        else:
            self._mw._curriculum_view.show_error(message)

    def regenerate_curriculum(self) -> None:
        mw = self._mw
        if mw._project_id is None:
            return
        if mw._curriculum is None:
            from ..engine import curriculum_planner

            if curriculum_planner.curriculum_source_change_pending(
                mw._project_id
            ):
                self.show_curriculum(source_scan_current=True)
                return

        progress_workers = [
            worker
            for worker in self._progress_workers.values()
            if worker_is_active(worker)
        ]
        workers = [
            mw._curriculum_worker,
            *mw._lesson_workers.values(),
            *mw._grade_workers.values(),
            *self._retry_workers.values(),
            *progress_workers,
        ]
        retired = getattr(mw, "_retired_project_workers", None)
        prune = getattr(mw, "_prune_retired_project_workers", None)
        for worker in dict.fromkeys(item for item in workers if item is not None):
            if not worker_is_active(worker):
                continue
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
            else:
                worker.requestInterruption()
            if isinstance(retired, list) and worker not in retired:
                retired.append(worker)
                finished = getattr(worker, "finished", None)
                if finished is not None and callable(prune):
                    finished.connect(prune)
        for worker in progress_workers:
            wait = getattr(worker, "wait", None)
            if not callable(wait) or not wait(5000):
                mw._status_label.setText(
                    "当前学习记录仍在保存 · 保存完成后再重新编排路线"
                )
                return
        self._curriculum_epoch += 1
        request_stop = getattr(mw._curriculum_view, "request_stop", None)
        if callable(request_stop):
            request_stop()
        mw._curriculum_worker = None
        mw._lesson_workers.clear()
        mw._grade_workers.clear()
        self._retry_workers.clear()
        self._progress_workers.clear()
        self._pending_model_lesson_id = None
        self._pending_model_submission = None
        self._pending_model_submissions.clear()
        self._pending_model_retry_key = None
        self._pending_model_skeleton = False
        self._pending_runtime_retry_keys.clear()
        self._runtime_project_tokens.clear()
        self._runtime_evidence_snapshots.clear()
        self._pending_review_lessons.clear()
        if mw._curriculum is not None:
            from ..engine import curriculum_planner

            if not curriculum_planner.begin_curriculum_route_replacement(
                mw._curriculum
            ):
                mw._status_label.setText(
                    "重新编排记录暂时无法安全保存 · 当前课程保持不变"
                )
                return
            self._regeneration_fallback_curriculum = mw._curriculum
            self._pending_source_refresh_lessons = [
                asdict(spec) for spec in mw._curriculum.skeleton
            ]
            self._pending_source_refresh_activity = (
                curriculum_planner.curriculum_recovery_activity(
                    mw._curriculum,
                    invalidate_runtime=False,
                )
            )
            self._pending_source_refresh_reason = "manual_regeneration"
            mw._curriculum_view.show_regenerating_preserving_course()
        self.kick_off_skeleton_worker()

    # ===================== Lesson 详情 (懒加载 + 预生成) =====================

    def on_lesson_open_requested(self, lesson_id: str) -> None:
        """用户在 sidebar 点 lesson — 主动看, 没缓存就生成 (UI loading)."""
        self._mw._current_lesson_id = lesson_id  # Task A: 记录当前选中, 后台 worker 完成时判断别抢焦点
        persisted_submission = self._find_persisted_model_submission(lesson_id)
        if persisted_submission is not None:
            self._remember_pending_model_submission(*persisted_submission)
            self._pending_model_lesson_id = lesson_id
            if self._has_model_credentials():
                self._mw._curriculum_view.show_lesson(lesson_id)
                self.on_exercise_submitted(*persisted_submission)
            else:
                self._show_lesson_model_required(
                    lesson_id,
                    "当前答案已经保存。选择复盘模型后，debrief 会自动继续判分。",
                    status="当前答案已保存 · 等待选择复盘模型",
                )
            return
        if (
            self._mw._curriculum is not None
            and lesson_id not in self._mw._curriculum.details
            and not self._has_model_credentials()
        ):
            self._pending_model_lesson_id = lesson_id
            self._show_lesson_model_required(
                lesson_id,
                "当前关卡还没有生成。选择官方 API 或中转站模型后，"
                "debrief 会自动回到这里继续，不会丢失课程地图。",
                status="当前关卡未生成 · 等待选择复盘模型",
            )
            return
        support_level = 0
        restored_state = ""
        interrupted_submission = self._find_persisted_ungraded_submission(
            lesson_id
        )
        interrupted_grade_key = (
            interrupted_submission[0]
            if interrupted_submission is not None
            else None
        )
        if self._mw._db is not None and self._mw._project_id is not None:
            try:
                row = self._mw._db.get_learning_node_state(self._mw._project_id, lesson_id)
                run = self._mw._db.get_learning_quest_run(
                    self._mw._project_id,
                    lesson_id,
                ) or {}
                restored_state = str(row.get("state") or "") if row else ""
                if restored_state == "repairing":
                    support_level = max(0, int(row.get("support_level") or 0))
                elif (
                    restored_state == "validating"
                    or str(run.get("beat") or "")
                    in {
                        self._WAITING_MODEL_GRADE_BEAT,
                        "validating",
                        "grading_interrupted",
                    }
                ):
                    support_level = max(0, int(row.get("support_level") or 0))
                    checkpoint_index = max(
                        1,
                        int(
                            run.get("checkpoint_index")
                            or (row.get("checkpoint_index") if row else 1)
                            or 1
                        ),
                    )
                    interrupted_grade_key = f"{lesson_id}#{checkpoint_index - 1}"
            except Exception:
                logger.exception("恢复关卡支持档位失败, 从 0 开始")
        self._retry_count[lesson_id] = support_level
        spec = next(
            (item for item in self._mw._curriculum.skeleton if item.id == lesson_id),
            None,
        ) if self._mw._curriculum else None
        if spec is not None and spec.status == "completed" and restored_state != "review_due":
            restored_state = "archived"
        elif interrupted_grade_key is not None:
            self._persist_game_state(
                interrupted_grade_key,
                "predicting",
                support_level=support_level,
                checkpoint_index=int(interrupted_grade_key.rsplit("#", 1)[1]) + 1,
            )
            self._mark_interrupted_quest_run(
                lesson_id,
                checkpoint_index=int(interrupted_grade_key.rsplit("#", 1)[1]) + 1,
            )
            restored_state = "predicting"
        elif restored_state not in {"repairing", "archived", "review_due"}:
            self._persist_game_state(lesson_id, "observing", support_level=support_level)
        if restored_state == "review_due":
            self._pending_review_lessons.add(lesson_id)
            if not self._ensure_review_exercise(lesson_id):
                return
            self._show_learning_event("review_due", support_level=support_level)
        else:
            self._show_learning_event("lesson_opened", support_level=support_level)
        detail_was_ready = bool(
            self._mw._curriculum is not None
            and lesson_id in self._mw._curriculum.details
        )
        self.kick_lesson_detail(lesson_id, prefetch=False)
        if interrupted_grade_key is not None:
            self._pending_interrupted_grade_keys[lesson_id] = interrupted_grade_key
            if detail_was_ready:
                self._show_pending_interrupted_grade(lesson_id)
        if restored_state == "repairing":
            self._resume_pending_repair(lesson_id)
        # QThread.start() can return just before isRunning() becomes true. If
        # prefetch starts in that window, the current node and N+1 compete for
        # the same model route. Wait for the current detail callback instead;
        # on_lesson_detail_ok() starts N+1 after the foreground request settles.
        if detail_was_ready:
            self.prefetch_ahead(lesson_id, count=1)

    def _mark_interrupted_quest_run(self, lesson_id: str, *, checkpoint_index: int) -> None:
        mw = self._mw
        if mw._db is None or mw._project_id is None:
            return
        try:
            current = mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            mw._db.upsert_learning_quest_run(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                beat="grading_interrupted",
                checkpoint_index=checkpoint_index,
                correct_chain=int(current.get("correct_chain") or 0),
                best_chain=int(current.get("best_chain") or 0),
                mistakes=int(current.get("mistakes") or 0),
            )
        except Exception:
            logger.exception("恢复中断判分会话失败, 保留可重新提交状态")

    def _show_pending_interrupted_grade(self, lesson_id: str) -> None:
        lesson_key = self._pending_interrupted_grade_keys.get(lesson_id)
        if lesson_key is None or self._mw._curriculum is None:
            return
        detail = self._mw._curriculum.details.get(lesson_id)
        if detail is None:
            return
        try:
            exercise_index = int(lesson_key.rsplit("#", 1)[1])
        except (IndexError, ValueError):
            exercise_index = 0
        exercises = detail.exercises or (
            [detail.exercise] if detail.exercise else []
        )
        answer_available = bool(
            0 <= exercise_index < len(exercises)
            and str(exercises[exercise_index].user_answer or "").strip()
        )
        view = self._mw._curriculum_view
        if not hasattr(view, "show_grade_failed"):
            return
        self._pending_interrupted_grade_keys.pop(lesson_id, None)
        if not answer_available:
            self._reset_unrecoverable_interrupted_grade(lesson_id)
        view.show_grade_failed(
            lesson_key,
            (
                "上次判分因应用退出而中断。答案已经保留，请重新判分。"
                if answer_available
                else (
                    "上次待判答案未能从旧课程缓存恢复。"
                    "请在当前检查点重新作答。"
                )
            ),
        )

    def _reset_unrecoverable_interrupted_grade(self, lesson_id: str) -> bool:
        """Stop replaying an interrupted grade when no answer can be restored."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return False
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if spec is None:
            return False
        try:
            from ..engine.gameful_learning import micro_goal_for

            current_run = (
                mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            )
            current_state = (
                mw._db.get_learning_node_state(mw._project_id, lesson_id) or {}
            )
            support_level = max(
                0,
                int(current_state.get("support_level") or 0),
            )
            checkpoint_index = max(
                0,
                int(
                    current_run.get("checkpoint_index")
                    or current_state.get("checkpoint_index")
                    or 0
                ),
            )
            goal = micro_goal_for("observing", support_level=support_level)
            with mw._db.write_transaction():
                mw._db.upsert_learning_node_state(
                    project_id=mw._project_id,
                    lesson_id=lesson_id,
                    part=spec.part,
                    state=goal.state,
                    support_level=goal.support_level,
                    checkpoint_index=checkpoint_index,
                    micro_goal=goal.label,
                )
                mw._db.upsert_learning_quest_run(
                    project_id=mw._project_id,
                    lesson_id=lesson_id,
                    beat="lesson_opened",
                    checkpoint_index=checkpoint_index,
                    correct_chain=int(current_run.get("correct_chain") or 0),
                    best_chain=int(current_run.get("best_chain") or 0),
                    mistakes=int(current_run.get("mistakes") or 0),
                )
            if hasattr(mw._curriculum_view, "update_game_state"):
                mw._curriculum_view.update_game_state(
                    lesson_id,
                    {
                        "lesson_id": lesson_id,
                        "state": goal.state,
                        "support_level": goal.support_level,
                        "checkpoint_index": checkpoint_index,
                        "micro_goal": goal.label,
                    },
                )
            return True
        except Exception:
            logger.exception(
                "无法重置已失去答案的中断判分状态, 下次进入关卡时重试"
            )
            return False

    def _resume_pending_repair(self, lesson_id: str) -> None:
        mw = self._mw
        if not mw._curriculum:
            return
        detail = mw._curriculum.details.get(lesson_id)
        if detail is None:
            return
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        from ..engine.gameful_learning import active_checkpoint_index

        index = active_checkpoint_index(exercises)
        if index is None or not (0 <= index < len(exercises)):
            return
        grade = str(getattr(exercises[index], "grade", "") or "").strip().lower()
        if grade not in {"wrong", "partial"}:
            return
        self._maybe_kick_retry(f"{lesson_id}#{index}")

    def kick_lesson_detail(self, lesson_id: str, *, prefetch: bool) -> None:
        """统一 lesson 详情调度. prefetch=True 时静默生成不刷 UI."""
        mw = self._mw
        if not mw._curriculum:
            return
        if lesson_id in mw._curriculum.details:
            if not prefetch:
                mw._curriculum_view.show_lesson(lesson_id)
                if self._visible_generation_status_key is None:
                    mw._status_label.setText("准备就绪。")
            return
        if not self._has_model_credentials():
            if not prefetch:
                self._pending_model_lesson_id = lesson_id
                self._show_lesson_model_required(
                    lesson_id,
                    "选择复盘模型后，debrief 会继续生成当前关卡。",
                    status="当前关卡未生成 · 等待选择复盘模型",
                )
            return
        if not prefetch:
            self._set_prefetch_suppressed(lesson_id, False)
        existing = mw._lesson_workers.get(lesson_id)
        if worker_is_active(existing):
            # prefetch 中转 user-facing: 加 marker, finished_ok 时判断
            if not prefetch:
                setattr(existing, "_user_facing", True)
                mw._curriculum_view.show_lesson_loading(lesson_id)
            return
        if not prefetch:
            self._cancel_background_prefetch(except_lesson_id=lesson_id)
        profile = mw._chat_ctrl.build_user_profile()
        from .workers import LessonDetailWorker
        w = LessonDetailWorker(
            mw._router, mw._curriculum, lesson_id, profile,
        )
        self._stamp_project_worker(w)
        setattr(w, "_user_facing", not prefetch)
        setattr(w, "_debrief_request_pending", True)
        w.progress.connect(
            lambda event, worker=w: self._dispatch_project_worker(
                worker, self.on_generation_progress, event
            )
        )
        w.finished_ok.connect(
            lambda finished_lesson_id, detail, worker=w: self._dispatch_lesson_worker(
                worker, self.on_lesson_detail_ok, finished_lesson_id, detail
            )
        )
        w.finished_err.connect(
            lambda failed_lesson_id, error, worker=w: self._dispatch_lesson_worker(
                worker,
                self.on_lesson_detail_err,
                failed_lesson_id,
                error,
                self._worker_error_kind(worker),
            )
        )
        mw._lesson_workers[lesson_id] = w
        w.start()
        if prefetch:
            logger.info("prefetch: 后台开始生成 {}", lesson_id)

    def _cancel_background_prefetch(self, *, except_lesson_id: str | None = None) -> None:
        """Stop speculative model work before a user-facing lesson takes priority."""
        for worker_lesson_id, worker in self._mw._lesson_workers.items():
            if worker_lesson_id == except_lesson_id or not worker_is_active(worker):
                continue
            if bool(getattr(worker, "_user_facing", True)):
                continue
            request_stop = getattr(worker, "request_stop", None)
            if callable(request_stop):
                request_stop()
                logger.info("取消后台预取 {}, 优先生成当前关卡", worker_lesson_id)

    def _set_prefetch_suppressed(self, lesson_id: str, suppressed: bool) -> None:
        curriculum = self._mw._curriculum
        if curriculum is None:
            return
        current = set(curriculum.prefetch_suppressed)
        before = set(current)
        if suppressed:
            current.add(lesson_id)
        else:
            current.discard(lesson_id)
        if current == before:
            return
        curriculum.prefetch_suppressed = sorted(current)
        from ..engine import curriculum_planner

        curriculum_planner.save_curriculum(curriculum)

    def _has_model_credentials(self) -> bool:
        return has_model_credentials(self._mw._cfg, self._mw._router)

    def _show_lesson_model_required(
        self,
        lesson_id: str,
        message: str,
        *,
        status: str,
        revalidation_required: bool = False,
    ) -> None:
        """Present one coherent waiting state across the lesson and app shell."""
        recovery_reader = getattr(self._mw._cfg, "api_key_recovery_message", None)
        recovery_message = (
            str(recovery_reader() or "").strip()
            if callable(recovery_reader)
            else ""
        )
        if recovery_message or revalidation_required:
            resumed_message = message.replace(
                "选择官方 API 或中转站模型后",
                "重新验证 API Key 后",
            ).replace(
                "选择复盘模型后",
                "重新验证 API Key 后",
            )
            self._mw._curriculum_view.show_lesson_model_required(
                lesson_id,
                (
                    f"{recovery_message}\n\n{resumed_message}"
                    if recovery_message
                    else resumed_message
                ),
                title="API Key 需要重新验证",
                action_text="重新验证 API Key",
                progress_text="等待 API Key",
            )
            status = status.replace(
                "等待选择复盘模型",
                "等待重新验证 API Key",
            ).replace("等待模型", "等待 API Key")
        else:
            self._mw._curriculum_view.show_lesson_model_required(lesson_id, message)
        self._visible_generation_status_key = None
        status_label = getattr(self._mw, "_status_label", None)
        if status_label is not None:
            status_label.setText(status)

    def resume_after_model_setup(self) -> None:
        """Resume the exact lesson that requested credentials, or the course map."""
        lesson_id = self._pending_model_lesson_id
        submissions = dict(self._pending_model_submissions)
        if self._pending_model_submission is not None:
            submissions.setdefault(*self._pending_model_submission)
        for lesson_key, answer in self._find_persisted_model_submissions(lesson_id):
            submissions.setdefault(lesson_key, answer)
        retry_key = self._pending_model_retry_key
        resume_skeleton = self._pending_model_skeleton
        self._pending_model_submission = None
        self._pending_model_submissions.clear()
        self._pending_model_retry_key = None
        self._pending_model_lesson_id = None
        self._pending_model_skeleton = False
        if resume_skeleton:
            self.kick_off_skeleton_worker()
            return
        if submissions:
            first_key = next(iter(submissions))
            lesson_base = first_key.split("#", 1)[0]
            if (
                self._mw._curriculum is not None
                and lesson_base in self._mw._curriculum.details
            ):
                self._mw._curriculum_view.show_lesson(lesson_base)
            for submission in submissions.items():
                self.on_exercise_submitted(*submission)
            return
        if retry_key is not None:
            lesson_base = retry_key.split("#", 1)[0]
            if (
                self._mw._curriculum is not None
                and lesson_base in self._mw._curriculum.details
            ):
                self._mw._curriculum_view.show_lesson(lesson_base)
            self._maybe_kick_retry(retry_key)
            return
        if lesson_id and self._mw._curriculum is not None:
            view = self._mw._curriculum_view
            set_model_ready = getattr(view, "set_model_ready", None)
            if callable(set_model_ready):
                set_model_ready(self._has_model_credentials())
            resume_lesson = getattr(view, "resume_lesson_after_model_setup", None)
            if callable(resume_lesson):
                resume_lesson(lesson_id)
            else:
                view.show_lesson_loading(lesson_id)
                self.on_lesson_open_requested(lesson_id)
            return
        self.show_curriculum()

    def prepare_lesson_model_recovery(self, lesson_id: str) -> None:
        """Remember a map quest without opening its unavailable lesson surface."""
        self._pending_model_lesson_id = lesson_id
        self._pending_model_submission = None
        self._pending_model_submissions.clear()
        self._pending_model_retry_key = None
        self._pending_model_skeleton = False

    def _remember_pending_model_submission(
        self,
        lesson_key: str,
        answer: str,
    ) -> None:
        """Keep every interrupted answer while retaining the legacy first item."""
        if not lesson_key or not answer:
            return
        self._pending_model_submissions[lesson_key] = answer
        if self._pending_model_submission is None:
            self._pending_model_submission = (lesson_key, answer)

    def _find_persisted_model_submissions(
        self,
        preferred_lesson_id: str | None = None,
    ) -> list[tuple[str, str]]:
        """Restore all answers explicitly waiting for a model."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return []
        lesson_ids = [spec.id for spec in mw._curriculum.skeleton]
        preferred = (preferred_lesson_id or "").split("#", 1)[0]
        if preferred in lesson_ids:
            lesson_ids.remove(preferred)
            lesson_ids.insert(0, preferred)
        submissions: list[tuple[str, str]] = []
        for lesson_id in lesson_ids:
            try:
                run = mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            except Exception:
                logger.exception("读取待判答案状态失败")
                return submissions
            if str(run.get("beat") or "") != self._WAITING_MODEL_GRADE_BEAT:
                continue
            index = max(0, int(run.get("checkpoint_index") or 1) - 1)
            detail = mw._curriculum.details.get(lesson_id)
            if detail is None:
                continue
            exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
            if not 0 <= index < len(exercises):
                continue
            answer = str(exercises[index].user_answer or "")
            if answer:
                submissions.append((f"{lesson_id}#{index}", answer))
        return submissions

    def _find_persisted_model_submission(
        self,
        preferred_lesson_id: str | None = None,
    ) -> tuple[str, str] | None:
        """Restore an answer saved before a model was available."""
        submissions = self._find_persisted_model_submissions(preferred_lesson_id)
        return submissions[0] if submissions else None

    def _find_persisted_ungraded_submission(
        self,
        preferred_lesson_id: str | None = None,
    ) -> tuple[str, str] | None:
        """Recover the narrow crash window after answer save but before DB intent."""
        mw = self._mw
        if not mw._curriculum:
            return None
        lesson_ids = [
            spec.id
            for spec in mw._curriculum.skeleton
            if str(spec.status or "") != "completed"
        ]
        preferred = (preferred_lesson_id or "").split("#", 1)[0]
        if preferred in lesson_ids:
            lesson_ids.remove(preferred)
            lesson_ids.insert(0, preferred)
        for lesson_id in lesson_ids:
            detail = mw._curriculum.details.get(lesson_id)
            if detail is None:
                continue
            exercises = detail.exercises or (
                [detail.exercise] if detail.exercise else []
            )
            for index, exercise in enumerate(exercises):
                answer = str(getattr(exercise, "user_answer", "") or "").strip()
                grade = str(getattr(exercise, "grade", "") or "").strip()
                lesson_key = f"{lesson_id}#{index}"
                worker = mw._grade_workers.get(lesson_key)
                if (
                    answer
                    and not grade
                    and not worker_is_active(worker)
                    and not bool(
                        getattr(worker, "_debrief_request_pending", False)
                    )
                ):
                    return lesson_key, answer
        return None

    def _delete_grade_result_receipt(self, lesson_key: str) -> None:
        mw = self._mw
        if mw._db is None or mw._project_id is None:
            return
        delete_receipt = getattr(mw._db, "delete_grade_result_receipt", None)
        if not callable(delete_receipt):
            return
        try:
            delete_receipt(mw._project_id, lesson_key)
        except Exception:
            logger.exception("判分结果回执清理失败: {}", lesson_key)

    def _apply_grade_result_receipt(
        self,
        receipt: dict,
        *,
        exercise: object,
        user_answer: str,
    ) -> bool:
        lesson_key = str(receipt.get("lesson_key") or "")
        matches = (
            str(receipt.get("exercise_sha256") or "")
            == _grade_exercise_sha256(exercise)
            and str(receipt.get("answer_sha256") or "")
            == _grade_answer_sha256(user_answer)
        )
        if not matches:
            self._delete_grade_result_receipt(lesson_key)
            return False
        saved = self.on_grade_ok(
            lesson_key,
            str(receipt.get("grade") or ""),
            str(receipt.get("feedback") or ""),
            recovered=True,
        )
        if saved:
            self._delete_grade_result_receipt(lesson_key)
        return True

    def _matching_grade_result_receipt(
        self,
        lesson_key: str,
        *,
        exercise: object,
        user_answer: str,
    ) -> bool:
        mw = self._mw
        if mw._db is None or mw._project_id is None:
            return False
        get_receipt = getattr(mw._db, "get_grade_result_receipt", None)
        if not callable(get_receipt):
            return False
        try:
            receipt = get_receipt(mw._project_id, lesson_key)
        except Exception:
            logger.exception("判分结果回执读取失败: {}", lesson_key)
            return False
        if not receipt:
            return False
        return self._apply_grade_result_receipt(
            receipt,
            exercise=exercise,
            user_answer=user_answer,
        )

    def _reconcile_grade_result_receipts(self) -> None:
        mw = self._mw
        if (
            mw._db is None
            or mw._project_id is None
            or mw._curriculum is None
        ):
            return
        list_receipts = getattr(mw._db, "list_grade_result_receipts", None)
        if not callable(list_receipts):
            return
        try:
            receipts = list_receipts(mw._project_id)
        except Exception:
            logger.exception("判分结果回执列表读取失败")
            return
        for receipt in receipts:
            lesson_key = str(receipt.get("lesson_key") or "")
            exercise = self._exercise_for_key(lesson_key)
            if exercise is None:
                self._delete_grade_result_receipt(lesson_key)
                continue
            if str(getattr(exercise, "grade", "") or "").strip():
                self._delete_grade_result_receipt(lesson_key)
                continue
            answer = str(getattr(exercise, "user_answer", "") or "")
            if not answer:
                self._delete_grade_result_receipt(lesson_key)
                continue
            self._apply_grade_result_receipt(
                receipt,
                exercise=exercise,
                user_answer=answer,
            )

    def _persist_waiting_model_submission(self, lesson_id: str, index: int) -> None:
        mw = self._mw
        if mw._db is None or mw._project_id is None:
            return
        try:
            current = mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            mw._db.upsert_learning_quest_run(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                beat=self._WAITING_MODEL_GRADE_BEAT,
                checkpoint_index=index + 1,
                correct_chain=int(current.get("correct_chain") or 0),
                best_chain=int(current.get("best_chain") or 0),
                mistakes=int(current.get("mistakes") or 0),
            )
        except Exception:
            logger.exception("待判答案状态写入失败, 仍保留课程缓存")

    def prefetch_ahead(self, current_id: str, count: int = 2) -> None:
        """从 current_id 往后找 count 个未缓存的, 后台预生成."""
        mw = self._mw
        if not mw._curriculum:
            return
        skel = mw._curriculum.skeleton
        idx = next((i for i, s in enumerate(skel) if s.id == current_id), -1)
        if idx < 0:
            return
        in_flight = sum(1 for w in mw._lesson_workers.values() if worker_is_active(w))
        room = self._MAX_CONCURRENT_PREFETCH - in_flight
        if room <= 0:
            return
        queued = 0
        for spec in skel[idx + 1:]:
            if queued >= room:
                break
            if spec.id in mw._curriculum.details:
                continue
            if spec.id in mw._curriculum.prefetch_suppressed:
                continue
            existing = mw._lesson_workers.get(spec.id)
            if worker_is_active(existing):
                continue
            self.kick_lesson_detail(spec.id, prefetch=True)
            queued += 1

    def on_lesson_detail_ok(self, lesson_id: str, detail) -> None:
        mw = self._mw
        if self._pending_model_lesson_id == lesson_id:
            self._pending_model_lesson_id = None
        if mw._curriculum is not None:
            from ..engine import curriculum_planner

            missing = object()
            previous_detail = mw._curriculum.details.get(lesson_id, missing)
            recovery_present = lesson_id in mw._curriculum.recovery_activity
            recovery_snapshot = mw._curriculum.recovery_activity.get(lesson_id)
            recovered_activity = (
                curriculum_planner.apply_curriculum_recovery_activity(
                    mw._curriculum,
                    lesson_id,
                    detail,
                )
            )
            mw._curriculum.details[lesson_id] = detail
            if recovered_activity:
                curriculum_planner.clear_curriculum_recovery_activity(
                    mw._curriculum,
                    lesson_id,
                )
            try:
                saved = curriculum_planner.save_curriculum(mw._curriculum)
            except Exception:
                logger.exception("课程节点缓存写入失败: {}", lesson_id)
                saved = False
            if saved is False:
                if previous_detail is missing:
                    mw._curriculum.details.pop(lesson_id, None)
                else:
                    mw._curriculum.details[lesson_id] = previous_detail
                if recovery_present:
                    mw._curriculum.recovery_activity[lesson_id] = recovery_snapshot
                else:
                    mw._curriculum.recovery_activity.pop(lesson_id, None)
                self.on_lesson_detail_err(
                    lesson_id,
                    "课程内容已经生成，但没有安全写入磁盘。"
                    "请检查磁盘空间或应用数据目录权限后重试；当前位置仍然保留。",
                    "storage",
                )
                return
        self._set_prefetch_suppressed(lesson_id, False)
        mw._curriculum_view.clear_lesson_progress(lesson_id)
        if lesson_id in self._pending_review_lessons:
            if not self._ensure_review_exercise(lesson_id):
                return
        w = mw._lesson_workers.get(lesson_id)
        user_facing = bool(getattr(w, "_user_facing", True)) if w else True
        if not user_facing:
            self._settle_lesson_generation_status(
                lesson_id,
                f"后台已准备「{self._lesson_title(lesson_id)}」",
            )
            logger.info(
                "prefetch 完成: {}, content_len={}",
                lesson_id, len(detail.content_md or ""),
            )
            return
        # Task A: 用户主动点了这个 lesson, 但可能已经切走 — 完成时再判断一次
        if lesson_id == mw._current_lesson_id:
            self._settle_lesson_generation_status(lesson_id, "准备就绪。")
            mw._curriculum_view.show_lesson(lesson_id)
            self._show_pending_interrupted_grade(lesson_id)
        else:
            self._settle_lesson_generation_status(
                lesson_id,
                f"后台已准备「{self._lesson_title(lesson_id)}」",
            )
            logger.info(
                "lesson {} 生成完成但用户已切到 {}, 静默缓存",
                lesson_id, mw._current_lesson_id,
            )
        self.prefetch_ahead(lesson_id, count=1)

    def on_lesson_detail_err(
        self,
        lesson_id: str,
        err: str,
        error_kind: str = "",
    ) -> None:
        mw = self._mw
        w = mw._lesson_workers.get(lesson_id)
        user_facing = bool(getattr(w, "_user_facing", True)) if w else True
        if not user_facing:
            self._set_prefetch_suppressed(lesson_id, True)
            mw._curriculum_view.clear_lesson_progress(lesson_id)
            self._settle_lesson_generation_status(
                lesson_id,
                f"后台暂未准备「{self._lesson_title(lesson_id)}」· 不影响当前关卡",
            )
            logger.warning("prefetch {} 失败, 静默忽略: {}", lesson_id, err)
            return
        # Task A: 用户已切到别的 lesson, 不打断当前体验
        if lesson_id != mw._current_lesson_id:
            mw._curriculum_view.clear_lesson_progress(lesson_id)
            self._settle_lesson_generation_status(
                lesson_id,
                f"「{self._lesson_title(lesson_id)}」生成中断 · 返回该关卡后可重试",
            )
            logger.warning(
                "lesson {} 失败但用户已切到 {}, 静默忽略: {}",
                lesson_id, mw._current_lesson_id, err,
            )
            return
        # Keep a failed user-facing node dormant until the learner explicitly
        # retries it. Otherwise returning to an earlier lesson can trigger the
        # same failed node again through speculative prefetch.
        self._set_prefetch_suppressed(lesson_id, True)
        self._cancel_background_prefetch(except_lesson_id=lesson_id)
        self._pending_model_lesson_id = lesson_id
        self._settle_lesson_generation_status(
            lesson_id,
            "课程节点生成中断 · 当前位置已保留，请重试",
        )
        mw._curriculum_view.show_lesson_error(
            lesson_id,
            err,
            model_setup_required=self._requires_model_setup(error_kind, err),
        )

    # ===================== 例题判分 =====================

    def _exercise_for_key(self, lesson_key: str):
        curriculum = self._mw._curriculum
        if curriculum is None:
            return None
        lesson_id, _, index_text = lesson_key.partition("#")
        try:
            index = int(index_text or 0)
        except ValueError:
            index = 0
        detail = curriculum.details.get(lesson_id)
        if detail is None:
            return None
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        return exercises[index] if 0 <= index < len(exercises) else None

    @staticmethod
    def _runtime_evidence_snapshot(exercise) -> tuple:
        return (
            exercise.runtime_status,
            exercise.runtime_stdout,
            exercise.runtime_error,
            exercise.runtime_exit_code,
            exercise.runtime_elapsed_ms,
            exercise.runtime_started_at,
        )

    @staticmethod
    def _restore_runtime_evidence(exercise, snapshot: tuple) -> None:
        (
            exercise.runtime_status,
            exercise.runtime_stdout,
            exercise.runtime_error,
            exercise.runtime_exit_code,
            exercise.runtime_elapsed_ms,
            exercise.runtime_started_at,
        ) = snapshot

    @staticmethod
    def _runtime_evidence_backup(snapshot: tuple) -> dict[str, object]:
        if not any(value not in ("", None, 0) for value in snapshot):
            return {}
        return {
            "status": snapshot[0],
            "stdout": snapshot[1],
            "error": snapshot[2],
            "exit_code": snapshot[3],
            "elapsed_ms": snapshot[4],
            "started_at": snapshot[5],
        }

    @staticmethod
    def _runtime_evidence_from_backup(exercise) -> tuple | None:
        backup = getattr(exercise, "runtime_previous_evidence", None)
        if not isinstance(backup, dict) or not backup:
            return None
        try:
            elapsed_ms = max(0, int(backup.get("elapsed_ms") or 0))
        except (TypeError, ValueError):
            elapsed_ms = 0
        try:
            exit_code = (
                int(backup["exit_code"])
                if backup.get("exit_code") is not None
                else None
            )
        except (TypeError, ValueError):
            exit_code = None
        return (
            str(backup.get("status") or ""),
            str(backup.get("stdout") or ""),
            str(backup.get("error") or ""),
            exit_code,
            elapsed_ms,
            str(backup.get("started_at") or ""),
        )

    def _remember_runtime_evidence(
        self,
        lesson_key: str,
        runtime_token: str,
        exercise,
    ) -> tuple:
        previous = self._runtime_evidence_snapshots.get(lesson_key)
        snapshot = (
            previous[1]
            if previous is not None
            else (
                self._runtime_evidence_from_backup(exercise)
                or self._runtime_evidence_snapshot(exercise)
            )
        )
        self._runtime_evidence_snapshots[lesson_key] = (
            runtime_token,
            snapshot,
        )
        return snapshot

    def _take_runtime_evidence_snapshot(
        self,
        lesson_key: str,
        runtime_token: str,
    ) -> tuple | None:
        remembered = self._runtime_evidence_snapshots.get(lesson_key)
        if remembered is None or remembered[0] != runtime_token:
            return None
        self._runtime_evidence_snapshots.pop(lesson_key, None)
        return remembered[1]

    def _reconcile_runtime_receipts(self) -> None:
        """Recover a completed run committed just before the app stopped."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or mw._curriculum is None:
            return
        recovered: list[tuple[object, tuple, dict[str, object]]] = []
        receipt_recoveries = 0
        previous_recoveries = 0
        from ..engine import curriculum_planner

        for spec in mw._curriculum.skeleton:
            detail = mw._curriculum.details.get(spec.id)
            if detail is None:
                continue
            exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
            for index, exercise in enumerate(exercises):
                if str(exercise.runtime_status or "").lower() != "interrupted":
                    continue
                started_at = str(getattr(exercise, "runtime_started_at", "") or "")
                if not started_at:
                    continue
                lesson_key = f"{spec.id}#{index}"
                try:
                    receipt = mw._db.latest_exercise_attempt(
                        mw._project_id,
                        lesson_key,
                        str(exercise.code or ""),
                        not_before=started_at,
                    )
                except Exception:
                    logger.exception("关卡运行回执恢复查询失败: {}", lesson_key)
                    continue
                previous_snapshot = None
                if receipt is None:
                    previous_snapshot = self._runtime_evidence_from_backup(exercise)
                    if previous_snapshot is None:
                        continue
                elif receipt.get("exit_code") is None:
                    continue
                recovered.append((
                    exercise,
                    self._runtime_evidence_snapshot(exercise),
                    dict(exercise.runtime_previous_evidence),
                ))
                if previous_snapshot is not None:
                    self._restore_runtime_evidence(exercise, previous_snapshot)
                    previous_recoveries += 1
                else:
                    curriculum_planner.record_runtime_evidence(
                        exercise,
                        stdout=str(receipt.get("stdout") or ""),
                        stderr=str(receipt.get("stderr") or ""),
                        exit_code=int(receipt["exit_code"]),
                        elapsed_ms=int(receipt.get("elapsed_ms") or 0),
                    )
                    receipt_recoveries += 1
                exercise.runtime_previous_evidence = {}
        if not recovered:
            return
        try:
            saved = curriculum_planner.save_curriculum(mw._curriculum)
        except Exception:
            logger.exception("恢复后的关卡运行状态无法写入课程缓存")
            saved = False
        if saved is False:
            for exercise, previous, previous_backup in recovered:
                self._restore_runtime_evidence(exercise, previous)
                exercise.runtime_previous_evidence = previous_backup
            return
        logger.info(
            "已恢复 {} 条关卡运行状态: SQLite 回执={} 上次可信证据={}",
            len(recovered),
            receipt_recoveries,
            previous_recoveries,
        )

    def on_exercise_runtime_started(
        self,
        lesson_key: str,
        runtime_token: str = "",
    ) -> None:
        exercise = self._exercise_for_key(lesson_key)
        if exercise is None:
            return
        context = getattr(self._mw, "_current_ctx", None)
        file_path = (
            str(getattr(context, "file_rel", "") or "") or None
            if context is not None
            else None
        )
        line = (
            int(getattr(context, "line", 0) or 0) or None
            if context is not None
            else None
        )
        active_runtime_token = str(runtime_token or "legacy")
        self._runtime_project_tokens[lesson_key] = (
            active_runtime_token,
            self._current_project_token(),
            self._curriculum_epoch,
            (file_path, line),
        )
        previous_runtime = self._remember_runtime_evidence(
            lesson_key,
            active_runtime_token,
            exercise,
        )
        exercise.runtime_previous_evidence = self._runtime_evidence_backup(
            previous_runtime
        )
        exercise.runtime_status = "running"
        exercise.runtime_stdout = ""
        exercise.runtime_error = ""
        exercise.runtime_exit_code = None
        exercise.runtime_elapsed_ms = 0
        exercise.runtime_started_at = datetime.now().isoformat(timespec="microseconds")
        from ..engine import curriculum_planner
        try:
            runtime_started_saved = curriculum_planner.save_curriculum(
                self._mw._curriculum
            )
        except Exception:
            logger.exception("关卡运行开始状态缓存保存失败: {}", lesson_key)
            runtime_started_saved = False
        if runtime_started_saved is False:
            self._runtime_project_tokens.pop(lesson_key, None)
            self._take_runtime_evidence_snapshot(
                lesson_key,
                active_runtime_token,
            )
            self._restore_runtime_evidence(exercise, previous_runtime)
            exercise.runtime_previous_evidence = {}
            self._show_runtime_persistence_failure(
                lesson_key,
                "运行验证尚未开始：运行状态没有安全保存。"
                "请重新运行验证。",
            )

    def on_exercise_runtime_recorded(
        self,
        lesson_key: str,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
        runtime_token: str = "",
    ) -> None:
        active = self._runtime_project_tokens.get(lesson_key)
        expected_runtime_token = str(runtime_token or "legacy")
        if active is None or active[0] != expected_runtime_token:
            logger.info("丢弃已失效的关卡运行证据: {}", lesson_key)
            return
        self._runtime_project_tokens.pop(lesson_key, None)
        self._take_runtime_evidence_snapshot(
            lesson_key,
            expected_runtime_token,
        )
        if active[1] != self._current_project_token():
            logger.info("丢弃已切换项目的关卡运行证据: {}", lesson_key)
            return
        if active[2] != self._curriculum_epoch:
            logger.info("丢弃已重新编排课程的关卡运行证据: {}", lesson_key)
            return
        exercise = self._exercise_for_key(lesson_key)
        if exercise is None or str(exercise.code or "") != str(code or ""):
            logger.warning("忽略无法关联的关卡运行证据: {}", lesson_key)
            return
        from ..engine import curriculum_planner
        curriculum_planner.record_runtime_evidence(
            exercise,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            elapsed_ms=elapsed_ms,
        )
        persist_attempt = getattr(self._mw, "_on_exercise_finished", None)
        if callable(persist_attempt):
            persisted = persist_attempt(
                code,
                stdout,
                stderr,
                exit_code,
                elapsed_ms,
                lesson_key,
                file_path=active[3][0],
                line=active[3][1],
            )
            if persisted is False:
                self._handle_runtime_persistence_failure(
                    lesson_key,
                    exercise,
                    "代码已经运行，但运行回执没有安全保存。"
                    "本关不会计入进度，请重新运行验证。",
                )
                return
        previous_evidence = dict(exercise.runtime_previous_evidence)
        exercise.runtime_previous_evidence = {}
        try:
            runtime_saved = curriculum_planner.save_curriculum(
                self._mw._curriculum
            )
        except Exception:
            logger.exception("关卡运行状态缓存保存失败: {}", lesson_key)
            runtime_saved = False
        if runtime_saved is False:
            exercise.runtime_previous_evidence = previous_evidence
            self._handle_runtime_persistence_failure(
                lesson_key,
                exercise,
                "代码已经运行，数据库回执也已保留，但课程状态没有完整保存。"
                "本关不会计入进度，请重新运行验证。",
                save_curriculum=False,
            )
            return
        if str(getattr(exercise, "grade", "") or "").lower() == "correct":
            from ..engine.gameful_learning import checkpoint_runtime_verified

            if checkpoint_runtime_verified(exercise):
                self._record_grade_progress(
                    lesson_key,
                    "correct",
                    str(getattr(exercise, "feedback", "") or ""),
                    exercise=exercise,
                    interactive=True,
                    recovered=False,
                )
            else:
                self._persist_game_state(lesson_key, "validating")
                self._maybe_kick_runtime_repair(lesson_key)
        was_waiting = lesson_key in self._pending_runtime_retry_keys
        self._pending_runtime_retry_keys.discard(lesson_key)
        if was_waiting and exercise.grade in {"wrong", "partial"}:
            self._maybe_kick_retry(lesson_key)

    def _handle_runtime_persistence_failure(
        self,
        lesson_key: str,
        exercise,
        message: str,
        *,
        save_curriculum: bool = True,
    ) -> None:
        exercise.runtime_status = "interrupted"
        exercise.runtime_error = message
        exercise.runtime_exit_code = None
        if save_curriculum:
            from ..engine import curriculum_planner
            try:
                curriculum_planner.save_curriculum(self._mw._curriculum)
            except Exception:
                logger.exception("关卡中断状态也无法写入课程缓存: {}", lesson_key)
        if str(getattr(exercise, "grade", "") or "").lower() == "correct":
            self._persist_game_state(lesson_key, "validating")
        self._show_runtime_persistence_failure(lesson_key, message)

    def _show_runtime_persistence_failure(
        self,
        lesson_key: str,
        message: str,
    ) -> None:
        self._pending_runtime_retry_keys.discard(lesson_key)
        curriculum_view = getattr(self._mw, "_curriculum_view", None)
        show_failure = getattr(
            curriculum_view,
            "show_runtime_save_failed",
            None,
        )
        if callable(show_failure):
            show_failure(lesson_key, message)
        logger.error("关卡运行证据未完整保存，已阻止进度推进: {}", lesson_key)

    def on_exercise_runtime_invalidated(
        self,
        lesson_key: str,
        runtime_token: str,
    ) -> None:
        active = self._runtime_project_tokens.get(lesson_key)
        active_runtime_token = str(runtime_token or "legacy")
        if active is not None and active[0] == active_runtime_token:
            self._runtime_project_tokens.pop(lesson_key, None)
            snapshot = self._take_runtime_evidence_snapshot(
                lesson_key,
                active_runtime_token,
            )
            exercise = self._exercise_for_key(lesson_key)
            if exercise is not None and exercise.runtime_status == "running":
                self._restore_runtime_evidence(
                    exercise,
                    snapshot
                    if snapshot is not None
                    else ("", "", "", None, 0, ""),
                )
                exercise.runtime_previous_evidence = {}
                from ..engine import curriculum_planner

                try:
                    restored = curriculum_planner.save_curriculum(
                        self._mw._curriculum
                    )
                except Exception:
                    logger.exception(
                        "失效运行的原证据无法写回课程缓存: {}",
                        lesson_key,
                    )
                    restored = False
                if restored is False:
                    logger.error(
                        "失效运行已从当前界面移除，但课程缓存恢复失败: {}",
                        lesson_key,
                    )

    def on_exercise_submitted(self, lesson_key: str, user_answer: str) -> None:
        """lesson_key 形如 'lesson_05#0' (lesson_id#exercise_index)."""
        mw = self._mw
        if not mw._curriculum:
            return
        if "#" in lesson_key:
            lid, idx_str = lesson_key.split("#", 1)
            try:
                idx = int(idx_str)
            except ValueError:
                idx = 0
        else:
            lid, idx = lesson_key, 0
        detail = mw._curriculum.details.get(lid)
        if not detail:
            return
        ex_list = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if idx >= len(ex_list):
            return
        exercise = ex_list[idx]
        if not self._has_model_credentials():
            previous_answer = str(
                getattr(exercise, "user_answer", "") or ""
            )
            try:
                exercise.user_answer = user_answer
                exercise.draft_answer = ""
            except AttributeError:
                pass
            from ..engine import curriculum_planner
            try:
                answer_saved = curriculum_planner.save_curriculum(mw._curriculum)
            except Exception:
                logger.exception("提交答案前课程缓存写入失败: {}", lesson_key)
                answer_saved = False
            if answer_saved is False:
                exercise.user_answer = previous_answer
                exercise.draft_answer = user_answer
                message = (
                    "当前答案仍在输入框，但没有安全写入磁盘，暂不继续判分。"
                    "请检查磁盘空间或应用数据目录权限后重新提交。"
                )
                mw._curriculum_view.show_grade_failed(lesson_key, message)
                mw._status_label.setText("答案未保存 · 当前关卡未推进")
                return
            self._persist_waiting_model_submission(lid, idx)
            self._remember_pending_model_submission(lesson_key, user_answer)
            self._pending_model_retry_key = None
            self._pending_model_lesson_id = lid
            self._show_lesson_model_required(
                lid,
                "当前答案已经保存。选择复盘模型后，debrief 会自动继续判分。",
                status="当前答案已保存 · 等待选择复盘模型",
            )
            return
        existing = mw._grade_workers.get(lesson_key)
        if worker_is_active(existing):
            logger.info("lesson_key {} 已有判分任务排队或运行, 跳过重复提交", lesson_key)
            return
        try:
            previous_answer = str(
                getattr(exercise, "user_answer", "") or ""
            )
            exercise.user_answer = user_answer
            exercise.draft_answer = ""
        except AttributeError:
            previous_answer = ""
            pass
        from ..engine import curriculum_planner
        try:
            answer_saved = curriculum_planner.save_curriculum(mw._curriculum)
        except Exception:
            logger.exception("提交答案前课程缓存写入失败: {}", lesson_key)
            answer_saved = False
        if answer_saved is False:
            exercise.user_answer = previous_answer
            exercise.draft_answer = user_answer
            message = (
                "当前答案仍在输入框，但没有安全写入磁盘，暂不继续判分。"
                "请检查磁盘空间或应用数据目录权限后重新提交。"
            )
            mw._curriculum_view.show_grade_failed(lesson_key, message)
            mw._status_label.setText("答案未保存 · 当前关卡未推进")
            return
        if self._matching_grade_result_receipt(
            lesson_key,
            exercise=exercise,
            user_answer=user_answer,
        ):
            return
        # A learner's visible grading request outranks speculative generation
        # for later lessons. This keeps provider retries and rate limits tied to
        # the action the learner is currently waiting on.
        self._cancel_background_prefetch(except_lesson_id=lid)
        self._persist_game_state(
            lesson_key,
            "validating",
            support_level=self._retry_count.get(lid, 0),
            checkpoint_index=idx + 1,
        )
        if mw._db is not None and mw._project_id is not None:
            try:
                current_run = mw._db.get_learning_quest_run(mw._project_id, lid) or {}
                mw._db.upsert_learning_quest_run(
                    project_id=mw._project_id,
                    lesson_id=lid,
                    beat="validating",
                    checkpoint_index=idx + 1,
                    correct_chain=int(current_run.get("correct_chain") or 0),
                    best_chain=int(current_run.get("best_chain") or 0),
                    mistakes=int(current_run.get("mistakes") or 0),
                )
            except Exception:
                logger.exception("关卡会话写入失败, 保留答题主流程")
        self._show_learning_event("answer_submitted", support_level=self._retry_count.get(lid, 0))
        worker_key = lesson_key
        from .workers import GradeWorker
        w = GradeWorker(mw._router, worker_key, exercise, user_answer)
        self._stamp_project_worker(w)
        configure_receipt = getattr(w, "configure_result_receipt", None)
        if (
            callable(configure_receipt)
            and mw._db is not None
            and mw._project_id is not None
        ):
            configure_receipt(
                mw._db,
                project_id=mw._project_id,
                exercise_sha256=_grade_exercise_sha256(exercise),
                answer_sha256=_grade_answer_sha256(user_answer),
            )
        setattr(w, "_debrief_request_pending", True)
        w.progress.connect(
            lambda event, worker=w: self._dispatch_project_worker(
                worker, self.on_generation_progress, event
            )
        )
        w.finished_ok.connect(
            lambda finished_lesson_id, grade, feedback, worker=w: self._dispatch_grade_success(
                worker, finished_lesson_id, grade, feedback
            )
        )
        w.finished_err.connect(
            lambda failed_lesson_id, error, worker=w: self._dispatch_grade_worker(
                worker,
                self.on_grade_err,
                failed_lesson_id,
                error,
                self._worker_error_kind(worker),
            )
        )
        mw._grade_workers[worker_key] = w
        w.start()

    def on_lesson_teaching_completed(self, lesson_id: str) -> None:
        """Persist the handoff from lesson explanation to its first checkpoint."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return
        lesson_id = str(lesson_id or "").strip()
        if not lesson_id:
            return
        try:
            current = (
                mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            )
            mw._db.upsert_learning_quest_run(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                beat="checkpoint_ready",
                checkpoint_index=0,
                correct_chain=int(current.get("correct_chain") or 0),
                best_chain=int(current.get("best_chain") or 0),
                mistakes=int(current.get("mistakes") or 0),
            )
            self._sync_game_states()
        except Exception:
            logger.exception("课程讲解进度写入失败, 阻止进入未持久化的检查点")
            message = (
                "讲解仍保留在当前页面，但学习位置没有保存。"
                "请重试后再进入理解检查。"
            )
            show_failure = getattr(
                mw._curriculum_view,
                "show_teaching_save_failed",
                None,
            )
            if callable(show_failure):
                show_failure(lesson_id, message)
            mw._status_label.setText("学习位置保存失败 · 请重试保存并继续")

    def on_lesson_story_entered(self, lesson_id: str) -> None:
        """Persist that the learner deliberately entered the lesson workspace."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return
        lesson_id = str(lesson_id or "").strip()
        if not lesson_id:
            return
        try:
            current = (
                mw._db.get_learning_quest_run(mw._project_id, lesson_id) or {}
            )
            current_beat = str(current.get("beat") or "")
            if current_beat not in {"", "story_intro", "lesson_opened"}:
                return
            mw._db.upsert_learning_quest_run(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                beat="lesson_opened",
                checkpoint_index=int(current.get("checkpoint_index") or 0),
                correct_chain=int(current.get("correct_chain") or 0),
                best_chain=int(current.get("best_chain") or 0),
                mistakes=int(current.get("mistakes") or 0),
            )
            self._sync_game_states()
        except Exception:
            logger.exception("进入关卡位置写入失败, 下次进入时重新显示关卡引导")

    def on_generation_progress(self, event: object) -> None:
        if not isinstance(event, dict):
            return
        mw = self._mw
        task = str(event.get("task") or "")
        title = str(event.get("title") or "").strip()
        message = str(event.get("message") or "").strip()
        model = str(event.get("model") or "").strip()
        if title or message:
            prefix = "模型任务"
            if task == "skeleton":
                prefix = "复盘路线"
            elif task == "lesson_detail":
                lesson_id = str(event.get("lesson_id") or "")
                if lesson_id:
                    worker = mw._lesson_workers.get(lesson_id)
                    background = (
                        lesson_id != mw._current_lesson_id
                        or (
                            worker is not None
                            and not bool(getattr(worker, "_user_facing", True))
                        )
                    )
                    scope = "后台准备" if background else "当前关卡"
                    prefix = f"{scope}「{self._lesson_title(lesson_id)}」"
                else:
                    prefix = "节点内容"
            elif task == "grade":
                prefix = "答案判分"
            elif task == "retry":
                prefix = "练习重出"
            status = f"{prefix}: {title or message}"
            if title and message:
                status = f"{status} · {message}"
            if model:
                status = f"{status} · {model}"
            try:
                mw._status_label.setText(status)
                self._visible_generation_status_key = (
                    task,
                    str(event.get("lesson_id") or ""),
                )
            except Exception:
                logger.exception("更新生成状态失败")

        if task in {"skeleton", "lesson_detail", "grade", "retry"}:
            try:
                mw._curriculum_view.apply_generation_progress(event)
            except Exception:
                logger.exception("更新复盘路线 queue 失败")

    def _lesson_title(self, lesson_id: str) -> str:
        curriculum = self._mw._curriculum
        if curriculum is not None:
            spec = next(
                (item for item in curriculum.skeleton if item.id == lesson_id),
                None,
            )
            if spec is not None and spec.title:
                return spec.title
        return lesson_id

    def _settle_lesson_generation_status(self, lesson_id: str, text: str) -> None:
        key = ("lesson_detail", lesson_id)
        if self._visible_generation_status_key not in {None, key}:
            return
        self._mw._status_label.setText(text)
        if self._visible_generation_status_key == key:
            self._visible_generation_status_key = None

    @staticmethod
    def _grade_progress_worker_key(lesson_id: str, grade: str) -> str:
        return f"{lesson_id}:{grade}"

    @staticmethod
    def _is_transient_progress_error(error: str) -> bool:
        text = str(error or "").lower()
        return any(
            marker in text
            for marker in (
                "database is locked",
                "database table is locked",
                "database is busy",
            )
        )

    def _start_grade_progress_worker(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        *,
        occurred_at: str | None,
        attempt: int,
    ) -> bool:
        mw = self._mw
        if mw._db is None or mw._project_id is None:
            return False
        worker_key = self._grade_progress_worker_key(lesson_id, grade)
        if worker_is_active(self._progress_workers.get(worker_key)):
            return False
        from .workers import GradeProgressWorker

        worker = GradeProgressWorker(
            mw._db,
            project_id=mw._project_id,
            lesson_key=lesson_id,
            grade=grade,
            feedback=feedback,
            occurred_at=occurred_at,
        )
        setattr(worker, "_debrief_progress_key", worker_key)
        setattr(worker, "_debrief_progress_attempt", max(0, int(attempt)))
        self._stamp_project_worker(worker)
        worker.finished_ok.connect(
            lambda finished_lesson_id, finished_grade, finished_feedback, award, worker=worker:
            self._dispatch_grade_progress_worker(
                worker,
                self._on_grade_progress_saved,
                finished_lesson_id,
                finished_grade,
                finished_feedback,
                award,
            )
        )
        worker.finished_err.connect(
            lambda failed_lesson_id, failed_grade, failed_feedback, error, worker=worker:
            self._dispatch_grade_progress_worker(
                worker,
                self._on_grade_progress_retry_error,
                failed_lesson_id,
                failed_grade,
                failed_feedback,
                error,
                int(getattr(worker, "_debrief_progress_attempt", 0)),
            )
        )
        self._progress_workers[worker_key] = worker
        worker.start()
        return True

    def on_exercise_draft_changed(
        self,
        lesson_key: str,
        user_answer: str,
    ) -> None:
        """Persist an unsubmitted checkpoint draft without advancing the route."""
        exercise = self._exercise_for_key(lesson_key)
        curriculum = self._mw._curriculum
        if exercise is None or curriculum is None:
            return
        answer = str(user_answer or "").strip()
        previous_answer = str(getattr(exercise, "draft_answer", "") or "")
        if previous_answer.strip() == answer:
            return
        exercise.draft_answer = answer
        from ..engine import curriculum_planner

        try:
            saved = curriculum_planner.save_curriculum(curriculum)
        except Exception:
            logger.exception("关卡草稿写入失败: {}", lesson_key)
            saved = False
        if saved is False:
            exercise.draft_answer = previous_answer
            self._mw._status_label.setText(
                "草稿未保存 · 当前输入仍在页面中，请检查磁盘空间"
            )

    def _dispatch_grade_progress_worker(self, worker, callback, *args) -> None:
        key = str(getattr(worker, "_debrief_progress_key", "") or "")
        if key and self._progress_workers.get(key) is worker:
            self._progress_workers.pop(key, None)
        if not self._progress_worker_is_current(worker):
            logger.info("丢弃已切换项目或课程的学习进度补写结果")
            return
        callback(*args)

    def _schedule_grade_progress_retry(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        *,
        occurred_at: str | None,
        attempt: int,
    ) -> None:
        delays = (350, 1200, 3200)
        if attempt >= len(delays):
            return
        from PySide6.QtCore import QTimer

        token = self._current_project_token()
        curriculum_epoch = self._curriculum_epoch
        delay = delays[attempt]

        def retry() -> None:
            if (
                token != self._current_project_token()
                or curriculum_epoch != self._curriculum_epoch
            ):
                return
            self._start_grade_progress_worker(
                lesson_id,
                grade,
                feedback,
                occurred_at=occurred_at,
                attempt=attempt + 1,
            )

        QTimer.singleShot(delay, retry)

    def _on_grade_progress_retry_error(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        error: str,
        attempt: int,
    ) -> None:
        logger.warning("学习进度后台补写失败 for {}: {}", lesson_id, error)
        exercise = self._exercise_for_key(lesson_id)
        occurred_at = str(getattr(exercise, "graded_at", "") or "") or None
        if self._is_transient_progress_error(error) and attempt < 3:
            self._mw._status_label.setText("判分已保存 · 学习进度正在后台补写")
            self._schedule_grade_progress_retry(
                lesson_id,
                grade,
                feedback,
                occurred_at=occurred_at,
                attempt=attempt,
            )
            return
        self._mw._status_label.setText(
            "判分已保存到本地 · 重新进入课程后会自动补写学习进度"
        )

    def _on_grade_progress_saved(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        award,
    ) -> None:
        self._finish_grade_progress(
            lesson_id,
            grade,
            feedback,
            award=award,
            interactive=False,
            recovered=True,
        )
        self._mw._status_label.setText("学习进度已补写 · 当前关卡已恢复")
        self._reconcile_cached_grade_progress()

    def _reconcile_cached_grade_progress(self) -> None:
        mw = self._mw
        if (
            mw._db is None
            or mw._project_id is None
            or mw._curriculum is None
            or any(worker_is_active(worker) for worker in self._progress_workers.values())
        ):
            return
        for spec in mw._curriculum.skeleton:
            detail = mw._curriculum.details.get(spec.id)
            if detail is None:
                continue
            exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
            for index, exercise in enumerate(exercises):
                grade = str(getattr(exercise, "grade", "") or "").strip().lower()
                if grade not in {"correct", "partial", "wrong"}:
                    continue
                if grade == "correct":
                    from ..engine.gameful_learning import checkpoint_runtime_verified

                    if not checkpoint_runtime_verified(exercise):
                        continue
                lesson_key = f"{spec.id}#{index}"
                try:
                    from ..engine import learning_progress

                    persisted = learning_progress.grade_event_recorded(
                        mw._db,
                        project_id=mw._project_id,
                        lesson_key=lesson_key,
                        grade=grade,
                    )
                except Exception:
                    persisted = False
                if persisted:
                    try:
                        self._reconcile_persisted_grade_derivatives(
                            lesson_key,
                            grade,
                            exercise=exercise,
                        )
                    except Exception:
                        logger.exception(
                            "已落盘判分的派生进度恢复失败, 下次进入课程时重试"
                        )
                    continue
                if self._start_grade_progress_worker(
                    lesson_key,
                    grade,
                    str(getattr(exercise, "feedback", "") or ""),
                    occurred_at=str(getattr(exercise, "graded_at", "") or "") or None,
                    attempt=0,
                ):
                    return

    def _reconcile_persisted_grade_derivatives(
        self,
        lesson_key: str,
        grade: str,
        *,
        exercise,
    ) -> None:
        """Repair derived route state after a process exits just after grade commit."""
        mw = self._mw
        if (
            mw._db is None
            or mw._project_id is None
            or mw._curriculum is None
        ):
            return
        from ..engine.gameful_learning import checkpoint_runtime_verified, state_for_grade

        is_review = self._is_review_checkpoint(lesson_key)
        runtime_verified = grade != "correct" or checkpoint_runtime_verified(exercise)
        if is_review and grade == "correct" and runtime_verified:
            if not self._complete_lesson_review(lesson_key):
                raise RuntimeError("persisted review derivatives remain incomplete")
            return
        if grade == "correct" and runtime_verified and not is_review:
            self._advance_lesson_mastery(lesson_key, completed=False)

        lesson_id = lesson_key.split("#", 1)[0]
        try:
            checkpoint_index = int(lesson_key.split("#", 1)[1]) + 1
        except (IndexError, ValueError):
            checkpoint_index = 1

        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if is_review:
            state = (
                "validating"
                if grade == "correct" and not runtime_verified
                else state_for_grade(grade)
            )
        else:
            state = (
                "archived"
                if spec is not None and spec.status == "completed"
                else "validating"
                if grade == "correct" and not runtime_verified
                else state_for_grade(grade)
            )
        current_node = mw._db.get_learning_node_state(mw._project_id, lesson_id)
        current_node_index = int(
            (current_node or {}).get("checkpoint_index") or 0
        )
        if (
            current_node is None
            or (
                str(current_node.get("state") or "") != "archived"
                and checkpoint_index >= current_node_index
                and str(current_node.get("state") or "") != state
            )
        ):
            self._persist_game_state(
                lesson_key,
                state,
                checkpoint_index=checkpoint_index,
            )

        repaired = (
            grade == "correct"
            and mw._db.has_lesson_learning_event(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                grades=("wrong", "partial"),
            )
        )
        beat = (
            "repair_complete"
            if repaired
            else "checkpoint_clear"
            if grade == "correct"
            else "repair_open"
        )
        current_run = mw._db.get_learning_quest_run(mw._project_id, lesson_id)
        current_run_index = int(
            (current_run or {}).get("checkpoint_index") or 0
        )
        if (
            current_run is not None
            and (
                str(current_run.get("beat") or "") == "lesson_complete"
                or
                current_run_index > checkpoint_index
                or (
                    current_run_index == checkpoint_index
                    and str(current_run.get("beat") or "") == beat
                )
            )
        ):
            return
        previous_chain = int((current_run or {}).get("correct_chain") or 0)
        previous_best = int((current_run or {}).get("best_chain") or 0)
        previous_mistakes = int((current_run or {}).get("mistakes") or 0)
        correct_chain = previous_chain + 1 if grade == "correct" else 0
        mw._db.upsert_learning_quest_run(
            project_id=mw._project_id,
            lesson_id=lesson_id,
            beat=beat,
            checkpoint_index=checkpoint_index,
            correct_chain=correct_chain,
            best_chain=max(previous_best, correct_chain),
            mistakes=previous_mistakes + (1 if grade in {"wrong", "partial"} else 0),
        )

    def on_grade_ok(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        *,
        recovered: bool = False,
    ) -> bool:
        mw = self._mw
        exercise = self._exercise_for_key(lesson_id)
        previous_grade = str(getattr(exercise, "grade", "") or "")
        previous_feedback = str(getattr(exercise, "feedback", "") or "")
        previous_graded_at = str(getattr(exercise, "graded_at", "") or "")
        if exercise is not None:
            exercise.grade = grade
            exercise.feedback = feedback
            exercise.graded_at = datetime.now().astimezone().isoformat(timespec="seconds")
        from ..engine import curriculum_planner
        grade_saved: bool | None = None
        if mw._curriculum:
            try:
                grade_saved = curriculum_planner.save_curriculum(mw._curriculum)
            except Exception:
                logger.exception("判分结果课程缓存写入失败: {}", lesson_id)
                grade_saved = False
        if grade_saved is False:
            if exercise is not None:
                exercise.grade = previous_grade
                exercise.feedback = previous_feedback
                exercise.graded_at = previous_graded_at
            mw._curriculum_view.show_grade_failed(
                lesson_id,
                "模型已经返回结果，但判分记录没有安全写入磁盘，"
                "本次不会计入进度。请检查磁盘空间或应用数据目录权限后重新判分。",
            )
            mw._status_label.setText("判分结果未保存 · 学习进度未推进")
            return False
        mw._curriculum_view.apply_grade(lesson_id, grade, feedback)

        from ..engine.gameful_learning import checkpoint_runtime_verified

        if (
            grade == "correct"
            and exercise is not None
            and not checkpoint_runtime_verified(exercise)
        ):
            self._persist_game_state(lesson_id, "validating")
            mw._status_label.setText(
                "模型判断已保存 · 本地代码验证通过后再计入学习进度"
            )
            self._sync_shell_learning_state()
            self._maybe_kick_runtime_repair(lesson_id)
            return True
        self._record_grade_progress(
            lesson_id,
            grade,
            feedback,
            exercise=exercise,
            interactive=not recovered,
            recovered=recovered,
        )
        return True

    def _record_grade_progress(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        *,
        exercise,
        interactive: bool,
        recovered: bool,
    ) -> None:
        """Commit durable rewards only after all checkpoint evidence is true."""
        mw = self._mw
        if mw._db is not None and mw._project_id is not None:
            try:
                from ..engine import learning_progress

                award = learning_progress.record_grade(
                    mw._db,
                    project_id=mw._project_id,
                    lesson_key=lesson_id,
                    grade=grade,
                    occurred_at=str(getattr(exercise, "graded_at", "") or "") or None,
                    busy_timeout_ms=120,
                )
            except Exception as exc:
                logger.exception("学习进度写入失败, 已保留课程缓存并转后台补写")
                self._mw._status_label.setText("判分已保存 · 学习进度正在后台补写")
                lesson_base = lesson_id.split("#", 1)[0]
                support_level = (
                    self._retry_count.get(lesson_base, 0) + 1
                    if grade in {"wrong", "partial"}
                    else 0
                )
                learning_event = (
                    "repair_completed"
                    if grade == "correct" and self._retry_count.get(lesson_base, 0) > 0
                    else f"answer_{grade}"
                )
                self._show_learning_event(
                    learning_event,
                    support_level=support_level,
                )
                if grade in {"wrong", "partial"}:
                    self._maybe_kick_retry(lesson_id)
                if self._is_transient_progress_error(str(exc)):
                    self._schedule_grade_progress_retry(
                        lesson_id,
                        grade,
                        feedback,
                        occurred_at=str(getattr(exercise, "graded_at", "") or "") or None,
                        attempt=0,
                    )
                return
            self._finish_grade_progress(
                lesson_id,
                grade,
                feedback,
                award=award,
                interactive=interactive,
                recovered=recovered,
            )
            return

        from ..engine import xp_calculator

        xp_gained = xp_calculator.xp_for_grade(grade)
        mw._total_xp = (mw._total_xp or 0) + xp_gained
        self._finish_grade_progress(
            lesson_id,
            grade,
            feedback,
            award=None,
            interactive=interactive,
            recovered=recovered,
            fallback_xp=xp_gained,
        )

    def _finish_grade_progress(
        self,
        lesson_id: str,
        grade: str,
        feedback: str,
        *,
        award,
        interactive: bool,
        recovered: bool,
        fallback_xp: int = 0,
    ) -> None:
        mw = self._mw
        is_review = self._is_review_checkpoint(lesson_id)
        exercise = self._exercise_for_key(lesson_id)
        from ..engine.gameful_learning import checkpoint_runtime_verified

        runtime_verified = (
            exercise is None or checkpoint_runtime_verified(exercise)
        )
        xp_gained = int(award.xp) if award is not None else int(fallback_xp)
        if award is not None:
            mw._total_xp = int(award.progress.get("total_xp", 0))

        if hasattr(mw._curriculum_view, "show_progress_award"):
            payload = (
                {
                    "event_type": award.event_type,
                    "xp": award.xp,
                    "progress": award.progress,
                    "support_level": (
                        self._retry_count.get(lesson_id.split("#", 1)[0], 0) + 1
                        if grade in {"wrong", "partial"}
                        else 0
                    ),
                }
                if award is not None
                else {
                    "event_type": f"exercise_{grade}",
                    "xp": xp_gained,
                    "progress": {
                        "total_xp": mw._total_xp,
                        "current_streak": 0,
                    },
                }
            )
            mw._curriculum_view.show_progress_award(lesson_id, payload)
            self._sync_daily_quest(
                animate=bool(interactive and award is not None and award.inserted)
            )

        if (
            grade == "correct"
            and not is_review
            and runtime_verified
        ):
            if not self._advance_lesson_mastery(lesson_id, completed=False):
                mw._status_label.setText(
                    "判分已保存 · 概念进度将在完成本关时自动补写"
                )
        reward = None
        if interactive and xp_gained > 0:
            title = "修复完成" if award and award.repaired else {
                "correct": "验证通过",
                "partial": "接近掌握",
            }.get(grade, "学习记录")
            reward = {"title": title, "xp": xp_gained}
        self._sync_shell_learning_state(reward=reward)

        from ..engine.gameful_learning import state_for_grade
        lesson_base = lesson_id.split("#", 1)[0]
        support_level = (
            self._retry_count.get(lesson_base, 0) + 1
            if grade in {"wrong", "partial"}
            else 0
        )
        try:
            checkpoint_index = int(lesson_id.split("#", 1)[1]) + 1 if "#" in lesson_id else 1
        except ValueError:
            checkpoint_index = 1
        if not (grade == "correct" and is_review):
            self._persist_game_state(
                lesson_id,
                (
                    "validating"
                    if grade == "correct" and not runtime_verified
                    else state_for_grade(grade)
                ),
                support_level=support_level,
                checkpoint_index=checkpoint_index,
            )
        learning_event = (
            "repair_completed" if grade == "correct" and self._retry_count.get(lesson_base, 0) > 0
            else f"answer_{grade}"
        )
        total_xp = int(award.progress.get("total_xp", 0)) if award is not None else 0
        surprise = bool(
            award is not None
            and award.inserted
            and (
                (learning_event == "answer_correct" and total_xp >= 50 and total_xp % 50 == 0)
                or (
                    learning_event == "repair_completed"
                    and self._retry_count.get(lesson_base, 0) >= 2
                )
            )
        )
        if interactive:
            self._show_learning_event(
                learning_event,
                support_level=support_level,
                surprise=surprise,
            )

        if award is None or award.inserted or recovered:
            correct_chain = 0
            repaired = bool(award and award.repaired) or learning_event == "repair_completed"
            try:
                if mw._db is not None and mw._project_id is not None:
                    current_run = mw._db.get_learning_quest_run(mw._project_id, lesson_base) or {}
                    previous_chain = int(current_run.get("correct_chain") or 0)
                    previous_best = int(current_run.get("best_chain") or 0)
                    previous_mistakes = int(current_run.get("mistakes") or 0)
                    correct_chain = previous_chain + 1 if grade == "correct" else 0
                    mistakes = previous_mistakes + (1 if grade in {"wrong", "partial"} else 0)
                    beat_name = (
                        "repair_complete" if repaired else
                        "checkpoint_clear" if grade == "correct" else
                        "repair_open"
                    )
                    if str(current_run.get("beat") or "") == "lesson_complete":
                        correct_chain = previous_chain
                    else:
                        mw._db.upsert_learning_quest_run(
                            project_id=mw._project_id,
                            lesson_id=lesson_base,
                            beat=beat_name,
                            checkpoint_index=checkpoint_index,
                            correct_chain=correct_chain,
                            best_chain=max(previous_best, correct_chain),
                            mistakes=mistakes,
                        )
                if interactive and hasattr(mw._curriculum_view, "show_quest_feedback"):
                    mw._curriculum_view.show_quest_feedback(
                        grade,
                        correct_chain=correct_chain,
                        support_level=support_level,
                        repaired=repaired,
                    )
            except Exception:
                logger.exception("关卡反馈状态更新失败, 保留判分结果")

        if grade == "correct" and is_review:
            review_completed = self._complete_lesson_review(lesson_id)
            if (
                review_completed
                and interactive
                and hasattr(mw._curriculum_view, "show_review_completed")
            ):
                mw._curriculum_view.show_review_completed(lesson_id)

        if interactive and grade in ("wrong", "partial"):
            self._maybe_kick_retry(lesson_id)

    def _maybe_kick_retry(self, lesson_key: str) -> None:
        """Task C: 答错后判断是否要 kick ExerciseRetryWorker 出新题."""
        mw = self._mw
        if not mw._curriculum:
            return
        lesson_id = lesson_key.split("#")[0]
        idx_str = lesson_key.split("#", 1)[1] if "#" in lesson_key else "0"
        try:
            idx = int(idx_str)
        except ValueError:
            idx = 0
        # 拿到错的那道题
        detail = mw._curriculum.details.get(lesson_id)
        if not detail:
            return
        ex_list = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if idx >= len(ex_list):
            return
        old_exercise = ex_list[idx]
        runtime_repair = (
            str(getattr(old_exercise, "grade", "") or "").lower() == "correct"
            and str(getattr(old_exercise, "runtime_status", "") or "").lower()
            == "blocked"
        )

        if str(getattr(old_exercise, "runtime_status", "") or "") == "running":
            self._pending_runtime_retry_keys.add(lesson_key)
            logger.info("等待 {} 的安全沙箱回执后再生成修复题", lesson_key)
            return

        if not self._has_model_credentials():
            self._pending_model_retry_key = lesson_key
            self._pending_model_submission = None
            self._pending_model_lesson_id = lesson_id
            self._show_lesson_model_required(
                lesson_id,
                (
                    "概念判断已经通过，但原验证代码被安全策略拦截。"
                    "选择复盘模型后，debrief 会自动换成可运行的最小验证题。"
                    if runtime_repair
                    else "错题证据已经保存。选择复盘模型后，"
                    "debrief 会自动生成下一道修复题。"
                ),
                status=(
                    "判断已通过 · 等待生成可运行验证题"
                    if runtime_repair
                    else "错题证据已保存 · 等待选择复盘模型"
                ),
            )
            return

        used = self._retry_count.get(lesson_id, 0)

        # Dedup: 同一 lesson_key 已经在跑 retry, 不重复 kick
        existing = self._retry_workers.get(lesson_key)
        if existing is not None and hasattr(existing, "isRunning") and existing.isRunning():
            logger.info("lesson_key {} 已有 retry worker 在跑, 跳过", lesson_key)
            return

        feedback_text = old_exercise.feedback or ""
        user_answer = old_exercise.user_answer or ""

        support_level = (
            1 if runtime_repair else min(used + 1, self._MAX_SUPPORT_LEVEL)
        )
        if not runtime_repair:
            self._retry_count[lesson_id] = support_level
        from .workers import ExerciseRetryWorker
        w = ExerciseRetryWorker(
            mw._router, lesson_key, mw._curriculum, lesson_id,
            old_exercise, user_answer, feedback_text,
            retry_level=support_level,
        )
        self._stamp_project_worker(w)
        w.progress.connect(
            lambda event, worker=w: self._dispatch_project_worker(
                worker, self.on_generation_progress, event
            )
        )
        w.finished_ok.connect(
            lambda finished_lesson_key, exercise, worker=w: self._dispatch_project_worker(
                worker, self.on_retry_ok, finished_lesson_key, exercise
            )
        )
        w.finished_err.connect(
            lambda failed_lesson_key, error, worker=w: self._dispatch_project_worker(
                worker,
                self.on_retry_err,
                failed_lesson_key,
                error,
                self._worker_error_kind(worker),
            )
        )
        self._retry_workers[lesson_key] = w
        w.start()
        logger.info("kick ExerciseRetryWorker for {} (第 {} 次重试)",
                    lesson_key, support_level)

    def _maybe_kick_runtime_repair(self, lesson_key: str) -> None:
        """Replace a model-generated checkpoint blocked by the safety policy."""
        exercise = self._exercise_for_key(lesson_key)
        if (
            exercise is None
            or str(getattr(exercise, "grade", "") or "").lower() != "correct"
            or str(getattr(exercise, "runtime_status", "") or "").lower()
            != "blocked"
        ):
            return
        lesson_id, _, index_text = lesson_key.partition("#")
        try:
            root_index = int(index_text or 0)
        except ValueError:
            root_index = 0
        detail = self._mw._curriculum.details.get(lesson_id)
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if any(
            getattr(candidate, "repair_for", None) == root_index
            for candidate in exercises
        ):
            return
        self._maybe_kick_retry(lesson_key)

    def retry_repair_exercise(self, lesson_key: str) -> None:
        """Retry one failed repair without regrading or losing its evidence."""
        lesson_id = lesson_key.split("#", 1)[0]
        if not self._has_model_credentials():
            self._pending_model_retry_key = lesson_key
            self._pending_model_submission = None
            self._pending_model_lesson_id = lesson_id
            self._show_lesson_model_required(
                lesson_id,
                "错题证据已经保存。选择复盘模型后，debrief 会自动重新生成修复题。",
                status="修复题待生成 · 等待选择复盘模型",
            )
            return
        self._pending_model_retry_key = None
        self._maybe_kick_retry(lesson_key)

    def on_retry_ok(self, lesson_key: str, new_exercise) -> None:
        """Task C: 新题出好了, 追加到 detail.exercises 并刷新 lesson 页."""
        mw = self._mw
        lesson_id = lesson_key.split("#")[0]
        if self._pending_model_retry_key == lesson_key:
            self._pending_model_retry_key = None
        if not mw._curriculum:
            return
        detail = mw._curriculum.details.get(lesson_id)
        if detail is None:
            logger.warning("on_retry_ok: lesson {} 没有 detail, 丢弃 new_exercise", lesson_id)
            return
        idx_text = lesson_key.split("#", 1)[1] if "#" in lesson_key else "0"
        try:
            source_index = int(idx_text)
        except ValueError:
            source_index = 0
        previous_exercises = detail.exercises
        exercises = list(detail.exercises or ([detail.exercise] if detail.exercise else []))
        if 0 <= source_index < len(exercises):
            parent = exercises[source_index]
            inherited = getattr(parent, "repair_for", None)
            new_exercise.repair_for = source_index if inherited is None else inherited
            if not getattr(new_exercise, "concept_refs", None):
                concept_source = parent
                if isinstance(inherited, int) and 0 <= inherited < len(exercises):
                    concept_source = exercises[inherited]
                new_exercise.concept_refs = list(
                    getattr(concept_source, "concept_refs", None) or []
                )
        new_exercise.checkpoint_role = "repair"
        detail.exercises = [*exercises, new_exercise]
        from ..engine import curriculum_planner

        try:
            saved = curriculum_planner.save_curriculum(mw._curriculum)
        except Exception:
            logger.exception("修复题缓存写入失败: {}", lesson_key)
            saved = False
        if saved is False:
            detail.exercises = previous_exercises
            self.on_retry_err(lesson_key, "修复题缓存写入失败", storage_failure=True)
            return
        logger.info("retry exercise 追加到 {} (现在 {} 道题)",
                    lesson_id, len(detail.exercises))
        # 用户还在该 lesson 才刷新 UI; 否则只缓存
        if lesson_id == mw._current_lesson_id:
            try:
                mw._curriculum_view.refresh_lesson(lesson_id)
                if self._retry_count.get(lesson_id, 0) >= self._MAX_SUPPORT_LEVEL:
                    mw._curriculum_view.show_retry_capped(
                        lesson_id,
                        "这道题已经缩到一个代码行为。先把证据拆成“哪一行先发生、"
                        "结果去了哪里”，再回到当前微练习；已有进度不会丢。",
                    )
            except Exception:
                logger.exception("refresh_lesson 失败 (静默)")

    def on_retry_err(
        self,
        lesson_key: str,
        err: str,
        error_kind: str = "",
        *,
        storage_failure: bool = False,
    ) -> None:
        """Task C: LLM 出新题挂了, 不打断用户, 显示复盘提示."""
        mw = self._mw
        lesson_id = lesson_key.split("#")[0]
        logger.warning("retry exercise 生成失败 for {}: {}", lesson_key, err)
        if (
            not storage_failure
            and not error_kind
            and str(err or "").strip() == "LLM 没出合法 JSON"
        ):
            exercise = self._exercise_for_key(lesson_key)
            if exercise is not None:
                from ..engine.curriculum_planner import build_local_repair_exercise

                fallback = build_local_repair_exercise(
                    exercise,
                    str(getattr(exercise, "user_answer", "") or ""),
                )
                if fallback is not None:
                    logger.info(
                        "retry exercise 使用本地证据对照关卡: {}", lesson_key
                    )
                    self.on_retry_ok(lesson_key, fallback)
                    return
        # 失败这次不算用户用掉的重试 (LLM 挂了不是用户的锅), 回退计数
        used = self._retry_count.get(lesson_id, 0)
        if used > 0:
            self._retry_count[lesson_id] = used - 1
        support_level = self._retry_count.get(lesson_id, 0)
        self._pending_model_retry_key = lesson_key
        self._pending_model_submission = None
        self._pending_model_lesson_id = lesson_id
        self._persist_game_state(
            lesson_key,
            "repairing",
            support_level=support_level,
            checkpoint_index=(
                int(lesson_key.split("#", 1)[1]) + 1
                if "#" in lesson_key and lesson_key.split("#", 1)[1].isdigit()
                else 1
            ),
        )
        # 只在用户还在该 lesson 时提示
        if lesson_id == mw._current_lesson_id:
            try:
                if self._requires_model_setup(error_kind, err):
                    self._show_lesson_model_required(
                        lesson_id,
                        "当前答案和错题证据已经保存。重新验证 API Key 或更换模型后，"
                        "debrief 会自动继续生成修复题。",
                        status="修复题待生成 · 等待重新验证 API Key",
                        revalidation_required=True,
                    )
                    return
                if hasattr(mw._curriculum_view, "show_retry_failed"):
                    if error_kind == "rate_limit":
                        failure_message = (
                            "模型服务当前请求较多，当前答案和错题证据已经保留。"
                        )
                    elif error_kind == "timeout":
                        failure_message = (
                            "模型没有在规定时间内完成修复题，"
                            "当前答案和错题证据已经保留。"
                        )
                    else:
                        failure_message = (
                            "模型连接中断，当前答案和错题证据已经保留。"
                        )
                    mw._curriculum_view.show_retry_failed(
                        lesson_id,
                        (
                            "修复题已经生成，但没有安全写入磁盘。"
                            "当前答案和错题证据仍然保留，可以重试。"
                            if storage_failure
                            else failure_message
                        ),
                    )
                mw._curriculum_view.show_retry_capped(
                    lesson_id,
                    (
                        "修复题暂未保存。请检查磁盘空间或应用数据目录权限后重试。"
                        if storage_failure
                        else "新题暂时没有生成成功。当前题目证据还在，"
                        "可以先把执行顺序和结果去向拆开。"
                    ),
                )
            except Exception:
                logger.exception("show_retry_capped 失败 (静默)")
        if storage_failure:
            mw._status_label.setText("修复题未保存 · 当前错题证据已保留")

    def on_grade_err(
        self,
        lesson_id: str,
        err: str,
        error_kind: str = "",
    ) -> None:
        base_lesson = lesson_id.split("#", 1)[0]
        try:
            checkpoint_index = int(lesson_id.split("#", 1)[1]) + 1 if "#" in lesson_id else 1
        except ValueError:
            checkpoint_index = 1
        self._persist_game_state(
            lesson_id,
            "predicting",
            support_level=self._retry_count.get(base_lesson, 0),
            checkpoint_index=checkpoint_index,
        )
        self._mark_interrupted_quest_run(
            base_lesson,
            checkpoint_index=checkpoint_index,
        )
        if self._requires_model_setup(error_kind, err):
            exercise = self._exercise_for_key(lesson_id)
            answer = str(getattr(exercise, "user_answer", "") or "")
            self._persist_waiting_model_submission(
                base_lesson,
                checkpoint_index - 1,
            )
            self._remember_pending_model_submission(lesson_id, answer)
            self._pending_model_retry_key = None
            self._pending_model_lesson_id = base_lesson
            self._show_lesson_model_required(
                base_lesson,
                "当前答案已经保存。重新验证 API Key 或更换模型后，"
                "debrief 会自动继续判分。",
                status="当前答案已保存 · 等待重新验证 API Key",
                revalidation_required=True,
            )
            return
        reason = (err or "模型暂时不可用").strip().rstrip("。")
        message = f"判分暂未完成：{reason}。当前答案已经保留，可以重新判分。"
        if hasattr(self._mw._curriculum_view, "show_grade_failed"):
            self._mw._curriculum_view.show_grade_failed(lesson_id, message)

    def _ensure_review_exercise(self, lesson_id: str) -> bool:
        """Append one delayed-recall checkpoint; block only on storage failure."""
        mw = self._mw
        if not mw._curriculum:
            return True
        detail = mw._curriculum.details.get(lesson_id)
        if detail is None:
            return True
        had_explicit_exercises = bool(detail.exercises)
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if not detail.exercises and exercises:
            detail.exercises = list(exercises)
            exercises = detail.exercises
        if any(
            getattr(exercise, "review", False)
            and not str(getattr(exercise, "grade", "") or "").strip()
            for exercise in exercises
        ):
            return True
        roots = [
            exercise for exercise in exercises
            if getattr(exercise, "repair_for", None) is None
            and not getattr(exercise, "review", False)
        ]
        if not roots:
            return True
        completed_reviews = sum(
            1 for exercise in exercises
            if getattr(exercise, "review", False)
            and getattr(exercise, "repair_for", None) is None
        )
        source = roots[completed_reviews % len(roots)]
        review_exercise = replace(
            source,
            user_answer="",
            grade="",
            feedback="",
            runtime_status="",
            runtime_stdout="",
            runtime_error="",
            runtime_exit_code=None,
            runtime_elapsed_ms=0,
            checkpoint_role="review",
            repair_for=None,
            review=True,
        )
        detail.exercises.append(review_exercise)
        from ..engine import curriculum_planner

        try:
            saved = curriculum_planner.save_curriculum(mw._curriculum)
        except Exception:
            logger.exception("间隔复习检查点写入失败: {}", lesson_id)
            saved = False
        if saved is False:
            if (
                detail.exercises
                and detail.exercises[-1] is review_exercise
            ):
                detail.exercises.pop()
            else:
                detail.exercises = [
                    exercise
                    for exercise in detail.exercises
                    if exercise is not review_exercise
                ]
            if not had_explicit_exercises:
                detail.exercises = []
            message = (
                "复习检查点没有安全写入磁盘，尚未开始本次复习。"
                "请检查磁盘空间或应用数据目录权限后重新进入课程。"
            )
            mw._status_label.setText("复习检查点未保存 · 本次复习尚未开始")
            mw._curriculum_view.show_retry_capped(lesson_id, message)
            return False
        return True

    def _is_review_checkpoint(self, lesson_key: str) -> bool:
        mw = self._mw
        if not mw._curriculum:
            return False
        lesson_id, _, index_text = lesson_key.partition("#")
        detail = mw._curriculum.details.get(lesson_id)
        if detail is None:
            return False
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        try:
            index = int(index_text or 0)
        except ValueError:
            return False
        if not (0 <= index < len(exercises)):
            return False
        exercise = exercises[index]
        if getattr(exercise, "review", False):
            return True
        root_index = getattr(exercise, "repair_for", None)
        return bool(
            isinstance(root_index, int)
            and 0 <= root_index < len(exercises)
            and getattr(exercises[root_index], "review", False)
        )

    def _complete_lesson_review(self, lesson_key: str) -> bool:
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return False
        lesson_id = lesson_key.split("#", 1)[0]
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if spec is None:
            return False
        failure_stage = "mastery"
        try:
            with mw._db.write_transaction():
                if not self._advance_lesson_mastery(
                    lesson_key,
                    completed=False,
                    review=True,
                ):
                    raise RuntimeError("review mastery settlement failed")
                failure_stage = "route"
                if not self._persist_game_state(lesson_id, "archived"):
                    raise RuntimeError("review route settlement failed")
        except Exception:
            logger.exception("复习原子结算失败, 已回滚并保留待复习状态")
            self._sync_game_states()
            message = (
                "复习答案已保留，但掌握度保存失败。请重试完成本次复习。"
                if failure_stage == "mastery"
                else
                "复习成果未完整保存，掌握度和课程路线均已回滚。"
                "请重试完成本次复习。"
            )
            mw._status_label.setText(message)
            mw._curriculum_view.show_retry_capped(lesson_id, message)
            return False
        self._pending_review_lessons.discard(lesson_id)
        self._sync_game_states()
        return True

    def on_lesson_completed(self, lesson_id: str) -> None:
        from ..engine import curriculum_planner
        mw = self._mw
        if not mw._curriculum:
            return
        lesson_base = lesson_id.split("#", 1)[0]
        detail = mw._curriculum.details.get(lesson_base)
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        from ..engine.gameful_learning import (
            checkpoint_block_message,
            checkpoint_progress,
        )

        progress = checkpoint_progress(exercises)
        if not progress.complete:
            mw._curriculum_view.show_retry_capped(
                lesson_base,
                checkpoint_block_message(progress),
            )
            return
        if mw._db is None or mw._project_id is None:
            self._reject_lesson_completion(
                lesson_base,
                "学习记录尚未连接本地数据库，请重试完成本关。",
            )
            return
        completed_spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_base),
            None,
        )
        if completed_spec is None:
            self._reject_lesson_completion(
                lesson_base,
                "当前关卡已经不在这条课程路线中，请返回课程地图后重试。",
            )
            return
        try:
            from ..engine.gameful_learning import micro_goal_for
            from ..engine.learning_progress import record_lesson_completed

            goal = micro_goal_for("archived")
            with mw._db.write_transaction():
                award = record_lesson_completed(
                    mw._db,
                    project_id=mw._project_id,
                    lesson_id=lesson_id,
                )
                if (
                    not self._ensure_lesson_checkpoint_mastery(lesson_base)
                    or not self._advance_lesson_mastery(
                        lesson_base,
                        completed=True,
                    )
                ):
                    raise RuntimeError("lesson mastery settlement failed")
                current_run = (
                    mw._db.get_learning_quest_run(
                        mw._project_id,
                        lesson_base,
                    )
                    or {}
                )
                mw._db.upsert_learning_quest_run(
                    project_id=mw._project_id,
                    lesson_id=lesson_base,
                    beat="lesson_complete",
                    checkpoint_index=int(
                        current_run.get("checkpoint_index") or 0
                    ),
                    correct_chain=int(current_run.get("correct_chain") or 0),
                    best_chain=int(current_run.get("best_chain") or 0),
                    mistakes=int(current_run.get("mistakes") or 0),
                )
                mw._db.upsert_learning_node_state(
                    project_id=mw._project_id,
                    lesson_id=lesson_base,
                    part=completed_spec.part,
                    state=goal.state,
                    support_level=goal.support_level,
                    checkpoint_index=0,
                    micro_goal=goal.label,
                )
        except Exception:
            logger.exception("关卡原子结算失败, 已回滚并保留当前关卡")
            self._reject_lesson_completion(
                lesson_base,
                "关卡结算保存失败，尚未写入部分进度。请重试完成本关。",
            )
            return

        mw._total_xp = int(award.progress.get("total_xp", 0))
        completed_spec.status = "completed"
        if hasattr(mw._curriculum_view, "update_game_state"):
            mw._curriculum_view.update_game_state(
                lesson_base,
                {
                    "lesson_id": lesson_base,
                    "state": goal.state,
                    "support_level": goal.support_level,
                    "checkpoint_index": 0,
                    "micro_goal": goal.label,
                },
            )
        try:
            if not curriculum_planner.save_curriculum(mw._curriculum):
                logger.warning(
                    "课程完成后的路线缓存未写入, 继续使用数据库进度"
                )
        except Exception:
            logger.exception("课程完成后的路线缓存写入失败, 继续使用数据库进度")
        self._sync_shell_learning_state(
            reward={"title": "节点归档", "xp": award.xp}
            if award.xp
            else None,
        )
        self._sync_game_states()

    def _reconcile_durable_lesson_completions(self) -> bool:
        """Restore course-cache completion flags from authoritative SQLite state."""
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return False
        completed = {
            str(row.get("lesson_id") or "")
            for row in mw._db.list_learning_node_states(mw._project_id)
            if str(row.get("state") or "") in {"archived", "review_due"}
        }
        changed = False
        for spec in mw._curriculum.skeleton:
            if spec.id in completed and spec.status != "completed":
                spec.status = "completed"
                changed = True
        if not changed:
            return False
        try:
            from ..engine import curriculum_planner

            if not curriculum_planner.save_curriculum(mw._curriculum):
                logger.warning(
                    "已从 SQLite 恢复完成关卡，但课程缓存暂未写回"
                )
        except Exception:
            logger.exception(
                "已从 SQLite 恢复完成关卡，但课程缓存暂未写回"
            )
        return True

    def _reject_lesson_completion(self, lesson_id: str, message: str) -> None:
        view = self._mw._curriculum_view
        reject = getattr(view, "reject_lesson_completion", None)
        if callable(reject):
            reject(lesson_id, message)
        else:
            view.show_retry_capped(lesson_id, message)
        self._mw._status_label.setText(message)

    def _persist_game_state(
        self,
        lesson_key: str,
        state: str,
        *,
        support_level: int = 0,
        checkpoint_index: int = 0,
    ) -> bool:
        mw = self._mw
        if mw._db is None or mw._project_id is None or not mw._curriculum:
            return False
        lesson_id = lesson_key.split("#", 1)[0]
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if spec is None:
            return
        try:
            from ..engine.gameful_learning import micro_goal_for

            goal = micro_goal_for(state, support_level=support_level)
            mw._db.upsert_learning_node_state(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                part=spec.part,
                state=goal.state,
                support_level=goal.support_level,
                checkpoint_index=checkpoint_index,
                micro_goal=goal.label,
            )
            if hasattr(mw._curriculum_view, "update_game_state"):
                mw._curriculum_view.update_game_state(
                    lesson_id,
                    {
                        "lesson_id": lesson_id,
                        "state": goal.state,
                        "support_level": goal.support_level,
                        "checkpoint_index": checkpoint_index,
                        "micro_goal": goal.label,
                    },
                )
            return True
        except Exception:
            logger.exception("关卡状态写入失败, 忽略")
            return False

    def _show_learning_event(
        self,
        event: str,
        *,
        support_level: int = 0,
        surprise: bool = False,
    ) -> None:
        mw = self._mw
        if not hasattr(mw._curriculum_view, "show_learning_event"):
            return
        from ..engine.teaching_policy import learning_event_feedback

        mw._curriculum_view.show_learning_event(
            "surprise_praise" if surprise else event,
            learning_event_feedback(
                event,
                support_level=support_level,
                surprise=surprise,
            ),
        )

    def _sync_game_states(self) -> None:
        mw = self._mw
        if (
            mw._db is None or mw._project_id is None or not mw._curriculum
            or not hasattr(mw._curriculum_view, "set_game_states")
        ):
            return
        try:
            active_lesson_ids = {
                str(spec.id or "").strip()
                for spec in mw._curriculum.skeleton
                if str(spec.id or "").strip()
            }
            removed = {"node_states": 0, "quest_runs": 0}
            with mw._db.write_transaction():
                prune_route = getattr(
                    mw._db,
                    "prune_learning_route_state",
                    None,
                )
                if active_lesson_ids and callable(prune_route):
                    removed = prune_route(
                        mw._project_id,
                        active_lesson_ids,
                    )
                states = {
                    str(row.get("lesson_id") or ""): row
                    for row in mw._db.list_learning_node_states(
                        mw._project_id
                    )
                }
                runs = {
                    str(row.get("lesson_id") or ""): row
                    for row in mw._db.list_learning_quest_runs(
                        mw._project_id
                    )
                }
                first_unfinished = next(
                    (
                        index
                        for index, spec in enumerate(
                            mw._curriculum.skeleton
                        )
                        if spec.status != "completed"
                        and str(
                            states.get(spec.id, {}).get("state") or ""
                        )
                        != "archived"
                    ),
                    len(mw._curriculum.skeleton),
                )
                active_states = {
                    "observing",
                    "predicting",
                    "validating",
                    "repairing",
                    "verified",
                }
                from ..engine.gameful_learning import micro_goal_for

                for index, spec in enumerate(mw._curriculum.skeleton):
                    current = states.get(spec.id)
                    current_state = (
                        str(current.get("state") or "")
                        if current
                        else ""
                    )
                    if (
                        spec.status == "completed"
                        and current_state
                        in active_states | {"review_due"}
                    ):
                        continue
                    if spec.status == "completed":
                        desired_state = "archived"
                    elif current_state == "archived":
                        continue
                    elif current_state in active_states:
                        continue
                    elif index == first_unfinished:
                        desired_state = "available"
                    else:
                        desired_state = "locked-risk"
                    if current_state == desired_state:
                        continue
                    goal = micro_goal_for(desired_state)
                    mw._db.upsert_learning_node_state(
                        project_id=mw._project_id,
                        lesson_id=spec.id,
                        part=spec.part,
                        state=goal.state,
                        support_level=0,
                        checkpoint_index=0,
                        micro_goal=goal.label,
                    )
                    states[spec.id] = {
                        "lesson_id": spec.id,
                        "state": goal.state,
                        "support_level": 0,
                        "checkpoint_index": 0,
                        "micro_goal": goal.label,
                    }
                due_rows = mw._db.get_due_reviews(
                    mw._project_id,
                    datetime.now().isoformat(timespec="seconds"),
                )
                due_by_concept = {
                    str(row.get("concept_name") or ""): str(
                        row.get("next_review_due_at") or ""
                    )
                    for row in due_rows
                }
                for spec in mw._curriculum.skeleton:
                    due_dates = [
                        due_by_concept[name]
                        for name in spec.concept_refs
                        if name in due_by_concept
                    ]
                    current = states.get(spec.id)
                    if (
                        due_dates
                        and current
                        and current.get("state") == "archived"
                    ):
                        goal = micro_goal_for("review_due")
                        mw._db.upsert_learning_node_state(
                            project_id=mw._project_id,
                            lesson_id=spec.id,
                            part=spec.part,
                            state=goal.state,
                            support_level=0,
                            checkpoint_index=0,
                            micro_goal=goal.label,
                            review_due_at=min(due_dates),
                        )
                        states[spec.id] = {
                            "lesson_id": spec.id,
                            "state": goal.state,
                            "support_level": 0,
                            "checkpoint_index": 0,
                            "micro_goal": goal.label,
                            "review_due_at": min(due_dates),
                        }
                for lesson_id, row in tuple(states.items()):
                    run = runs.get(lesson_id)
                    if run:
                        states[lesson_id] = {
                            **row,
                            "beat": str(run.get("beat") or ""),
                        }
            if any(int(value or 0) for value in removed.values()):
                logger.info(
                    "收敛失效课程状态: nodes={} runs={}",
                    removed.get("node_states", 0),
                    removed.get("quest_runs", 0),
                )
            mw._curriculum_view.set_game_states(
                list(states.values())
            )
            self._sync_daily_quest()
        except Exception:
            logger.exception("同步闯关路线状态失败, 保留课程页")
            mw._status_label.setText(
                "课程路线状态同步失败 · 已保留上次完整进度，"
                "重新打开课程即可重试"
            )

    def _sync_shell_learning_state(self, *, reward: dict | None = None) -> None:
        mw = self._mw
        if hasattr(mw, "sync_home_learning_state"):
            mw.sync_home_learning_state(reward=reward)
            return
        if not hasattr(mw, "_home_widget") or mw._home_widget is None:
            return
        mw._home_widget.update_state(mw._total_xp, 0, 0, 0)
        if reward:
            mw._home_widget.show_reward(reward)

    def _sync_daily_quest(self, *, animate: bool = False) -> None:
        mw = self._mw
        if (
            mw._db is None or not hasattr(mw._curriculum_view, "set_daily_quest")
        ):
            return
        try:
            mw._curriculum_view.set_daily_quest(
                mw._db.get_daily_quest_progress(),
                animate=animate,
            )
        except Exception:
            logger.exception("同步今日任务失败, 保留课程主流程")

    def _checkpoint_concept_refs(self, lesson_key: str) -> list[str]:
        """Return canonical concepts actually checked by one grade event."""
        mw = self._mw
        if not mw._curriculum:
            return []
        from ..engine.curriculum_planner import canonical_concept_refs

        lesson_id, _, index_text = lesson_key.partition("#")
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if spec is None or not spec.concept_refs:
            return []
        detail = mw._curriculum.details.get(lesson_id)
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        try:
            index = int(index_text or 0)
        except ValueError:
            index = 0
        if 0 <= index < len(exercises):
            exercise = exercises[index]
            refs = list(getattr(exercise, "concept_refs", None) or [])
            root_index = getattr(exercise, "repair_for", None)
            if (
                not refs
                and isinstance(root_index, int)
                and 0 <= root_index < len(exercises)
            ):
                refs = list(
                    getattr(exercises[root_index], "concept_refs", None) or []
                )
            resolved = canonical_concept_refs(refs, spec.concept_refs)
            if resolved:
                return resolved
        tagged_roots = any(
            getattr(exercise, "concept_refs", None)
            for exercise in exercises
            if getattr(exercise, "repair_for", None) is None
            and not getattr(exercise, "review", False)
        )
        return [] if tagged_roots else list(spec.concept_refs)

    def _verified_lesson_concept_refs(self, lesson_id: str) -> list[str]:
        """Return concepts backed by resolved core checkpoints in one lesson."""
        mw = self._mw
        if not mw._curriculum:
            return []
        from ..engine.curriculum_planner import canonical_concept_refs
        from ..engine.gameful_learning import checkpoint_resolved

        lesson_base = lesson_id.split("#", 1)[0]
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_base),
            None,
        )
        if spec is None or not spec.concept_refs:
            return []
        detail = mw._curriculum.details.get(lesson_base)
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        roots = [
            (index, exercise)
            for index, exercise in enumerate(exercises)
            if getattr(exercise, "repair_for", None) is None
            and not getattr(exercise, "review", False)
        ]
        tagged_roots = any(
            getattr(exercise, "concept_refs", None)
            for _, exercise in roots
        )
        verified: list[str] = []
        for index, exercise in roots:
            if not checkpoint_resolved(index, exercise, exercises):
                continue
            for concept in canonical_concept_refs(
                list(getattr(exercise, "concept_refs", None) or []),
                spec.concept_refs,
            ):
                if concept not in verified:
                    verified.append(concept)
        return verified if tagged_roots else list(spec.concept_refs)

    def _ensure_lesson_checkpoint_mastery(self, lesson_id: str) -> bool:
        """Recover any correct checkpoint mastery writes before settlement."""
        mw = self._mw
        if not mw._curriculum:
            return False
        detail = mw._curriculum.details.get(lesson_id.split("#", 1)[0])
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        for index, exercise in enumerate(exercises):
            if getattr(exercise, "review", False):
                continue
            if str(getattr(exercise, "grade", "") or "").lower() != "correct":
                continue
            from ..engine.gameful_learning import checkpoint_runtime_verified

            if not checkpoint_runtime_verified(exercise):
                continue
            if not self._advance_lesson_mastery(
                f"{lesson_id.split('#', 1)[0]}#{index}",
                completed=False,
            ):
                return False
        return True

    def _advance_lesson_mastery(
        self,
        lesson_id: str,
        *,
        completed: bool,
        review: bool = False,
    ) -> bool:
        """Advance only concepts backed by the persisted learning event."""
        mw = self._mw
        if mw._db is None or not mw._curriculum:
            return False
        try:
            refs = (
                self._verified_lesson_concept_refs(lesson_id)
                if completed
                else self._checkpoint_concept_refs(lesson_id)
            )
            if not refs:
                return True
            outcome = (
                "review_pass"
                if review
                else "lesson_completed"
                if completed
                else "grade_correct"
            )
            mw._db.apply_mastery_evidence_batch(
                project_id=mw._project_id,
                lesson_id=lesson_id,
                concepts=refs,
                outcome=outcome,
            )
            return True
        except Exception:
            logger.exception("学习证据推进掌握度失败, 保留可重试状态")
            return False

    # ===================== 课程页 → 分屏切换 =====================

    def _active_lesson_spec(self):
        mw = self._mw
        lesson_id = mw._current_lesson_id or getattr(
            mw._curriculum_view, "_active_lesson_id", None
        )
        if not mw._curriculum:
            return None
        if not lesson_id:
            from ..engine.gameful_learning import current_quest_brief

            brief = current_quest_brief(
                mw._curriculum.skeleton,
                getattr(mw._curriculum_view, "_game_states", None),
            )
            lesson_id = brief.lesson_id if brief is not None else None
        if not lesson_id:
            return None
        return next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )

    def preserve_active_lesson_return(self) -> bool:
        """Keep a visible route back when existing replay context is preserved."""
        mw = self._mw
        lesson_id = getattr(mw._curriculum_view, "_active_lesson_id", None)
        if not lesson_id or not mw._curriculum:
            return False
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        )
        if spec is None:
            return False
        mw._repair_ribbon.set_course_return(spec.title)
        return True

    def _focus_curriculum_code_ref(self, spec, file_rel: str, line: int) -> bool:
        """Focus one verified project-local ref without trusting model paths."""
        mw = self._mw
        if mw._project_root is None:
            return False
        from ..engine.project_scanner import is_safe_project_file

        full = mw._project_root / str(file_rel or "").strip()
        if not is_safe_project_file(mw._project_root, full):
            return False
        try:
            focus_line = max(1, int(line or 1))
        except (TypeError, ValueError):
            focus_line = 1
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.set_course_return(spec.title if spec else "当前关卡")
        mw._toggle_evidence_tool("review")
        focused_line = mw._code_panel.open_file(full, line=focus_line)
        if focused_line is None:
            return False
        mw._status_label.setText(
            f"已定位本关证据：{full.name} 第 {focused_line} 行"
        )
        return True

    def focus_current_lesson_evidence(self) -> bool:
        """Align the code route with the current quest's first valid evidence."""
        spec = self._active_lesson_spec()
        if spec is None:
            return False
        refs = list(getattr(spec, "user_code_refs", []) or [])
        for ref in refs:
            lines = list(getattr(ref, "lines", []) or [])
            line = lines[0] if lines else 1
            if self._focus_curriculum_code_ref(
                spec,
                str(getattr(ref, "file", "") or ""),
                line,
            ):
                return True
        if refs:
            self._mw._status_label.setText(
                "本关代码证据已移动或不在当前项目内，已保留项目代码索引。"
            )
        return False

    def on_curriculum_code_ref(self, file_rel: str, line: int) -> None:
        """课程页点了"项目里这一行" → 切到分屏视图 + code_panel 跳到那行."""
        mw = self._mw
        spec = self._active_lesson_spec()
        mw._show_split_view()
        if not self._focus_curriculum_code_ref(spec, file_rel, line):
            mw._status_label.setText(
                "本关代码证据已移动或不在当前项目内，已保留项目代码索引。"
            )

    def return_to_active_lesson(self) -> None:
        """Return from code evidence without rebuilding the active lesson surface."""
        mw = self._mw
        if hasattr(mw, "_repair_ribbon"):
            mw._repair_ribbon.clear_course_return()
        mw._show_page(mw._curriculum_view)
        lesson_id = mw._current_lesson_id or getattr(mw._curriculum_view, "_active_lesson_id", None)
        if lesson_id and mw._curriculum:
            spec = next((item for item in mw._curriculum.skeleton if item.id == lesson_id), None)
            if spec is not None:
                mw._status_label.setText(f"已返回关卡：{spec.title}")
                return
        mw._status_label.setText("已返回课程闯关。")

    def on_lesson_ask_chat(self, lesson_id: str) -> None:
        """Open this quest's evidence and continue its model-backed review."""
        mw = self._mw
        spec = next(
            (item for item in mw._curriculum.skeleton if item.id == lesson_id),
            None,
        ) if mw._curriculum else None
        if spec is None:
            mw._status_label.setText("当前关卡已经变化，请返回课程地图重新选择。")
            return
        mw._show_split_view()
        if not self.focus_current_lesson_evidence():
            mw._chat_panel.append_error(
                "本关代码证据已移动或暂时无法读取。请从左侧选择一份项目代码后继续复盘。"
            )
            return
        question = (
            f"请结合当前定位的项目代码，继续讲解「{spec.title}」："
            "先说明这行证据与本关目标的关系，再告诉我下一步应该观察或验证什么。"
        )
        mw._chat_panel.add_user_replay_entry(question)
        mw._chat_ctrl.send_to_llm(question, mode="free")

    # Step 2m: 段落 inline review 短复盘 — 不切屏, 直接在 lesson 段落下面流式答
    def on_inline_review_submitted(
        self,
        lesson_title: str,
        lesson_content_md: str,
        paragraph_text: str,
        question: str,
        widget,
    ) -> None:
        """LessonPage 里某段下方复盘线索 → 走 chat_controller.send_inline_review 流式短复盘.

        widget 是 InlineReviewWidget 引用, callback 直接挂它的 slot.
        widget 删了再被 callback 调时, Qt 信号自动 disconnect, 拿到 dead C++
        object 会 raise RuntimeError — 用 lambda + try/except 兜底.
        """
        mw = self._mw

        def safe_chunk(text: str) -> None:
            try:
                widget.append_chunk(text)
            except RuntimeError:
                pass

        def safe_done(full_text: str) -> None:
            try:
                widget.mark_done(full_text)
            except RuntimeError:
                pass

        def safe_err(err: str) -> None:
            try:
                widget.append_error(err)
            except RuntimeError:
                pass

        mw._chat_ctrl.send_inline_review(
            lesson_title=lesson_title,
            lesson_content_md=lesson_content_md,
            paragraph_text=paragraph_text,
            question=question,
            language_name=(
                str(getattr(mw._curriculum, "language", "") or "")
                if mw._curriculum is not None
                else None
            ),
            on_chunk=safe_chunk,
            on_done=safe_done,
            on_err=safe_err,
        )
