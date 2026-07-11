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
