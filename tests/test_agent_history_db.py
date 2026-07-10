from __future__ import annotations

import sqlite3

from debrief.data.db import DB


def test_replace_project_agent_history_is_atomic_across_sources(tmp_path) -> None:
    db_path = tmp_path / "debrief.db"
    db = DB(db_path)
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    db.replace_agent_history(project_id, "claude_code", [{
        "session_uuid": "old",
        "role": "user",
        "content": "old.py",
        "mentioned_files": ["old"],
    }])

    count = db.replace_project_agent_history(project_id, {
        "codex": [{
            "session_uuid": "cx-1",
            "ts": "2026-07-10T10:00:00",
            "role": "assistant",
            "content": "检查 route.py",
            "mentioned_files": ["route"],
        }],
        "hermes": [{
            "session_uuid": "hm-1",
            "ts": "2026-07-10T10:01:00",
            "role": "user",
            "content": "复盘 main.py",
            "mentioned_files": ["main"],
        }],
    })

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT source, session_uuid FROM agent_history WHERE project_id = ? ORDER BY source",
            (project_id,),
        ).fetchall()
    assert count == 2
    assert rows == [("codex", "cx-1"), ("hermes", "hm-1")]
    route_history = db.find_agent_history_for_file(project_id, "route")
    assert route_history[0]["source"] == "codex"
