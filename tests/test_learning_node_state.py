import json

from debrief.data.db import DB


def test_learning_node_state_persists_latest_micro_goal(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = db.upsert_project(str(tmp_path / "project"), "project")
        db.upsert_learning_node_state(
            project_id=project_id,
            lesson_id="lesson-2#1",
            part=2,
            state="repairing",
            support_level=2,
            checkpoint_index=1,
            micro_goal="观察唯一变化点",
        )
        db.upsert_learning_node_state(
            project_id=project_id,
            lesson_id="lesson-2#2",
            part=2,
            state="verified",
            support_level=0,
            checkpoint_index=2,
            micro_goal="解释为什么成立",
            review_due_at="2026-07-12T10:00:00",
        )

        row = db.get_learning_node_state(project_id, "lesson-2")
        assert row is not None
        assert row["state"] == "verified"
        assert row["checkpoint_index"] == 2
        assert row["micro_goal"] == "解释为什么成立"
        assert len(db.list_learning_node_states(project_id)) == 1
    finally:
        db.close()


def test_concept_review_is_scheduled_from_mastery_level(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = db.upsert_project(str(tmp_path / "project"), "project")
        db.upsert_user_concept_v3("await", 2, source_project_id=project_id)
        due = db.schedule_concept_review(
            project_id,
            "await",
            2,
            practiced_at="2026-07-11T10:00:00",
        )
        row = next(item for item in db.get_user_knowledge_for_tree() if item["concept_name"] == "await")
        assert due == "2026-07-14T10:00:00"
        assert row["last_practiced_at"] == "2026-07-11T10:00:00"
        assert row["next_review_due_at"] == due
    finally:
        db.close()


def test_project_knowledge_tree_does_not_merge_project_specific_names(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        current_id, _added, _history = db.import_project_snapshot(
            "/tmp/current-project",
            "current-project",
            [
                {"name": "await", "file": "worker.py", "line": 4, "kind": "async_def"},
                {"name": "await", "file": "queue.py", "line": 9, "kind": "async_def"},
                {"name": "parse", "file": "parser.py", "line": 2, "kind": "function_def"},
            ],
            {},
        )
        other_id, _added, _history = db.import_project_snapshot(
            "/tmp/other-project",
            "other-project",
            [{"name": "foreign-only", "file": "other.py", "line": 1, "kind": "function_def"}],
            {},
        )
        db.upsert_user_concept_v3(
            "await",
            3,
            domain="Python",
            subdomain="异步",
            source_project_id=other_id,
        )
        db.upsert_user_concept_v3("foreign-only", 3, source_project_id=other_id)
        db.upsert_user_concept_v3(
            "entry_point",
            1,
            domain="当前课程",
            subdomain="第 1 部分",
            source_project_id=current_id,
        )

        rows = db.get_project_knowledge_for_tree(current_id)

        assert {row["concept_name"] for row in rows} == {"await", "parse", "entry_point"}
        await_row = next(row for row in rows if row["concept_name"] == "await")
        assert await_row["mastery_level"] == 0
        assert await_row["domain"] == "当前项目"
        assert await_row["subdomain"] == "async_def"
        assert await_row["evidence_count"] == 2
        assert json.loads(await_row["source_projects"]) == [current_id]

        parse_row = next(row for row in rows if row["concept_name"] == "parse")
        assert parse_row["domain"] == "当前项目"
        assert parse_row["subdomain"] == "function_def"
        assert json.loads(parse_row["source_projects"]) == [current_id]

        entry_row = next(row for row in rows if row["concept_name"] == "entry_point")
        assert entry_row["mastery_level"] == 1
        assert entry_row["domain"] == "当前课程"
        assert entry_row["evidence_count"] == 0
        assert entry_row["file_path"] is None
    finally:
        db.close()


def test_project_knowledge_tree_transfers_only_matching_reusable_api(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        current_id, _added, _history = db.import_project_snapshot(
            "/tmp/current-python",
            "current-python",
            [
                {
                    "name": "asyncio.gather",
                    "file": "worker.py",
                    "line": 4,
                    "kind": "call",
                },
            ],
            {},
        )
        source_id, _added, _history = db.import_project_snapshot(
            "/tmp/source-python",
            "source-python",
            [
                {
                    "name": "asyncio.gather",
                    "file": "tasks.py",
                    "line": 8,
                    "kind": "call",
                },
            ],
            {},
        )
        db.apply_mastery_evidence_batch(
            project_id=source_id,
            lesson_id="asyncio-lesson#0",
            concepts=["asyncio.gather"],
            outcome="grade_correct",
            occurred_at="2026-07-24T09:00:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=source_id,
            lesson_id="asyncio-lesson",
            concepts=["asyncio.gather"],
            outcome="lesson_completed",
            occurred_at="2026-07-24T09:05:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=source_id,
            lesson_id="asyncio-review",
            concepts=["asyncio.gather"],
            outcome="review_pass",
            occurred_at="2026-07-25T09:00:00",
        )

        rows = db.get_project_knowledge_for_tree(current_id)

        api_row = next(
            row for row in rows if row["concept_name"] == "asyncio.gather"
        )
        assert api_row["mastery_level"] == 3
        assert api_row["domain"] == "当前项目"
        assert set(json.loads(api_row["source_projects"])) == {
            current_id,
            source_id,
        }
        assert db.list_transferable_user_concepts(
            current_id,
            db.list_concepts(current_id),
            "/tmp/current-python",
        ) == (["asyncio.gather"], [])
    finally:
        db.close()


def test_transferable_knowledge_requires_matching_language(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        current_id, _added, _history = db.import_project_snapshot(
            "/tmp/current-typescript",
            "current-typescript",
            [
                {
                    "name": "client",
                    "file": "client.ts",
                    "line": 2,
                    "kind": "import",
                },
            ],
            {},
        )
        source_id, _added, _history = db.import_project_snapshot(
            "/tmp/source-python",
            "source-python",
            [
                {
                    "name": "client",
                    "file": "client.py",
                    "line": 2,
                    "kind": "import",
                },
            ],
            {},
        )
        db.update_concepts_status_by_names(source_id, ["client"], "mastered")

        assert db.list_transferable_user_concepts(
            current_id,
            db.list_concepts(current_id),
            "/tmp/current-typescript",
        ) == ([], [])
        row = db.get_project_knowledge_for_tree(current_id)[0]
        assert row["mastery_level"] == 0
        assert json.loads(row["source_projects"]) == [current_id]
    finally:
        db.close()


def test_current_project_mastery_evidence_is_not_replaced_by_global_name(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        current_id, _added, _history = db.import_project_snapshot(
            "/tmp/current-project",
            "current-project",
            [
                {
                    "name": "main",
                    "file": "main.py",
                    "line": 1,
                    "kind": "function_def",
                },
            ],
            {},
        )
        other_id = db.upsert_project("/tmp/other-project", "other-project")
        db.upsert_user_concept_v3("main", 3, source_project_id=other_id)
        db.apply_mastery_evidence_batch(
            project_id=current_id,
            lesson_id="main-lesson#0",
            concepts=["main"],
            outcome="grade_correct",
            occurred_at="2026-07-25T00:00:00",
        )

        row = db.get_project_knowledge_for_tree(current_id)[0]

        assert row["mastery_level"] == 1
        assert row["mastery"] == "learning"
        assert json.loads(row["source_projects"]) == [current_id]
        assert db.get_mastery_level("main") == 3
    finally:
        db.close()
