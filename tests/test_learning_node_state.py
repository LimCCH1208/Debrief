from debrief.data.db import DB


def test_learning_node_state_persists_latest_micro_goal(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        db.upsert_learning_node_state(
            project_id=4,
            lesson_id="lesson-2#1",
            part=2,
            state="repairing",
            support_level=2,
            checkpoint_index=1,
            micro_goal="观察唯一变化点",
        )
        db.upsert_learning_node_state(
            project_id=4,
            lesson_id="lesson-2#2",
            part=2,
            state="verified",
            support_level=0,
            checkpoint_index=2,
            micro_goal="解释为什么成立",
            review_due_at="2026-07-12T10:00:00",
        )

        row = db.get_learning_node_state(4, "lesson-2")
        assert row is not None
        assert row["state"] == "verified"
        assert row["checkpoint_index"] == 2
        assert row["micro_goal"] == "解释为什么成立"
        assert len(db.list_learning_node_states(4)) == 1
    finally:
        db.close()


def test_concept_review_is_scheduled_from_mastery_level(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        db.upsert_user_concept_v3("await", 2, source_project_id=4)
        due = db.schedule_concept_review(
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
