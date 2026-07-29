from __future__ import annotations

import json

from debrief.engine import conversation_parser


def test_parse_codex_rollout_keeps_user_and_final_messages(tmp_path) -> None:
    rollout = tmp_path / "rollout.jsonl"
    records = [
        {"type": "session_meta", "timestamp": "2026-07-10T10:00:00", "payload": {"id": "cx-1"}},
        {
            "type": "response_item",
            "timestamp": "2026-07-10T10:00:01",
            "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "检查 app.py"}]},
        },
        {
            "type": "response_item",
            "timestamp": "2026-07-10T10:00:02",
            "payload": {"type": "message", "role": "assistant", "phase": "commentary", "content": [{"type": "output_text", "text": "正在检查"}]},
        },
        {
            "type": "response_item",
            "timestamp": "2026-07-10T10:00:03",
            "payload": {"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "app.py 已验证"}]},
        },
    ]
    rollout.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in records), encoding="utf-8")

    rows = conversation_parser.parse_codex_session_file(rollout)

    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert all(row["session_uuid"] == "cx-1" for row in rows)
    assert rows[0]["content"] == "检查 app.py"
    assert rows[1]["content"] == "app.py 已验证"


def test_parse_codex_rollout_reads_only_the_bounded_tail(monkeypatch, tmp_path) -> None:
    rollout = tmp_path / "rollout.jsonl"
    old = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": "user",
            "content": [{"type": "input_text", "text": "旧消息"}],
        },
    }
    recent = {
        "type": "response_item",
        "payload": {
            "type": "message",
            "role": "assistant",
            "phase": "final_answer",
            "content": [{"type": "output_text", "text": "最近消息"}],
        },
    }
    rollout.write_text(
        json.dumps(old, ensure_ascii=False)
        + "\n"
        + ("x" * 200)
        + "\n"
        + json.dumps(recent, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(conversation_parser, "_MAX_CODEX_SESSION_BYTES", 180)

    rows = conversation_parser.parse_codex_session_file(rollout)

    assert [row["content"] for row in rows] == ["最近消息"]


def test_parse_claude_rollout_reads_only_the_bounded_tail(monkeypatch, tmp_path) -> None:
    rollout = tmp_path / "claude.jsonl"
    old = {
        "type": "user",
        "sessionId": "cc-old",
        "message": {"role": "user", "content": "旧消息"},
    }
    recent = {
        "type": "assistant",
        "sessionId": "cc-new",
        "message": {"role": "assistant", "content": "最近消息"},
    }
    rollout.write_text(
        json.dumps(old, ensure_ascii=False)
        + "\n"
        + ("x" * 200)
        + "\n"
        + json.dumps(recent, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(conversation_parser, "_MAX_AGENT_SESSION_BYTES", 180)

    rows = conversation_parser.parse_session_file(rollout)

    assert [row["content"] for row in rows] == ["最近消息"]


def test_parse_large_generic_jsonl_reads_only_the_bounded_tail(
    monkeypatch,
    tmp_path,
) -> None:
    session = tmp_path / "session.jsonl"
    session.write_text(
        json.dumps({"role": "user", "content": "旧消息"}, ensure_ascii=False)
        + "\n"
        + ("x" * 200)
        + "\n"
        + json.dumps({"role": "assistant", "content": "最近消息"}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(conversation_parser, "_MAX_AGENT_SESSION_BYTES", 160)

    rows = conversation_parser.parse_generic_session_file(session)

    assert [row["content"] for row in rows] == ["最近消息"]


def test_parse_generic_hermes_session_inherits_session_metadata(tmp_path) -> None:
    session = tmp_path / "session.json"
    session.write_text(
        json.dumps({
            "session_id": "hm-9",
            "session_start": "2026-07-09T13:00:00",
            "messages": [
                {"role": "user", "content": "解释 route.py"},
                {"role": "tool", "content": "noise"},
                {"role": "assistant", "content": "route.py 负责组织复盘路线"},
            ],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    rows = conversation_parser.parse_generic_session_file(session)

    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert all(row["session_uuid"] == "hm-9" for row in rows)
    assert all(row["ts"] == "2026-07-09T13:00:00" for row in rows)


def test_parse_project_history_keeps_sources_separate(monkeypatch, tmp_path) -> None:
    claude = tmp_path / "claude.jsonl"
    claude.write_text(
        json.dumps({
            "type": "user",
            "sessionId": "cc-1",
            "timestamp": "2026-07-10T09:00:00",
            "message": {"role": "user", "content": "看看 main.py"},
        }, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    hermes = tmp_path / "hermes.json"
    hermes.write_text(
        json.dumps({"session_id": "hm-1", "messages": [{"role": "assistant", "content": "main.py 是入口"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    from debrief.engine import agent_discovery

    monkeypatch.setattr(
        agent_discovery,
        "find_project_trace_files",
        lambda _path: {"claude_code": [claude], "hermes": [hermes]},
    )

    histories, sessions = conversation_parser.parse_project_agent_history(tmp_path)

    assert sessions == 2
    assert set(histories) == {"claude_code", "hermes"}
    assert histories["claude_code"][0]["mentioned_files"] == ["main"]
    assert histories["hermes"][0]["mentioned_files"] == ["main"]


def test_precompute_mentioned_files_supports_all_replayable_languages() -> None:
    items = [{
        "content": (
            "检查 src/main.ts、ui/User-card.tsx、Sources/App.swift、"
            "crates/core/lib.rs、pyproject.toml 和 docs/README.md；"
            "不要把 example.com 或 notes.txt 当成代码证据。"
        ),
    }]

    conversation_parser.precompute_mentioned_files(items)

    assert items[0]["mentioned_files"] == [
        "App",
        "lib",
        "main",
        "pyproject",
        "README",
        "User-card",
    ]


def test_parse_project_history_indexes_non_python_file_references(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine import agent_discovery

    codex = tmp_path / "codex.jsonl"
    codex.write_text(
        "\n".join([
            json.dumps({
                "type": "session_meta",
                "payload": {"id": "cx-ts"},
            }),
            json.dumps({
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "phase": "final_answer",
                    "content": [{
                        "type": "output_text",
                        "text": "已验证 src/routes/user-profile.ts 和 Package.swift",
                    }],
                },
            }),
        ])
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        agent_discovery,
        "find_project_trace_files",
        lambda _path: {"codex": [codex]},
    )

    histories, sessions = conversation_parser.parse_project_agent_history(tmp_path)

    assert sessions == 1
    assert histories["codex"][0]["mentioned_files"] == [
        "Package",
        "user-profile",
    ]


def test_parse_project_history_caps_sessions_per_source(monkeypatch, tmp_path) -> None:
    from debrief.engine import agent_discovery

    files = []
    for index in range(5):
        path = tmp_path / f"session-{index}.jsonl"
        path.write_text(
            json.dumps({
                "type": "user",
                "sessionId": f"cc-{index}",
                "message": {"role": "user", "content": f"检查 file_{index}.py"},
            })
            + "\n",
            encoding="utf-8",
        )
        files.append(path)
    monkeypatch.setattr(
        agent_discovery,
        "find_project_trace_files",
        lambda _path: {"claude_code": files},
    )
    monkeypatch.setattr(conversation_parser, "_MAX_PROJECT_SESSIONS_PER_SOURCE", 2)

    histories, sessions = conversation_parser.parse_project_agent_history(tmp_path)

    assert sessions == 2
    assert [row["session_uuid"] for row in histories["claude_code"]] == ["cc-0", "cc-1"]


def test_parse_project_history_caps_total_rows_per_source(monkeypatch, tmp_path) -> None:
    from debrief.engine import agent_discovery

    files = []
    for session_index in range(3):
        path = tmp_path / f"session-{session_index}.jsonl"
        path.write_text(
            "\n".join(
                json.dumps({
                    "type": "user",
                    "sessionId": f"cc-{session_index}",
                    "message": {
                        "role": "user",
                        "content": f"session-{session_index}-row-{row_index}",
                    },
                })
                for row_index in range(2)
            )
            + "\n",
            encoding="utf-8",
        )
        files.append(path)
    monkeypatch.setattr(
        agent_discovery,
        "find_project_trace_files",
        lambda _path: {"claude_code": files},
    )
    monkeypatch.setattr(conversation_parser, "_MAX_PROJECT_ROWS_PER_SOURCE", 3)

    histories, sessions = conversation_parser.parse_project_agent_history(tmp_path)

    assert sessions == 2
    assert [row["content"] for row in histories["claude_code"]] == [
        "session-0-row-0",
        "session-0-row-1",
        "session-1-row-1",
    ]


def test_parse_project_history_stops_inside_a_large_trace(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine import agent_discovery

    trace = tmp_path / "large.jsonl"
    trace.write_text(
        "\n".join(
            json.dumps({
                "type": "user",
                "sessionId": "cc-large",
                "message": {
                    "role": "user",
                    "content": f"检查 module_{row_index}.py",
                },
            })
            for row_index in range(100)
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        agent_discovery,
        "find_project_trace_files",
        lambda _path: {"claude_code": [trace]},
    )
    checks = 0

    def stop_requested() -> bool:
        nonlocal checks
        checks += 1
        return checks > 8

    histories, sessions = conversation_parser.parse_project_agent_history(
        tmp_path,
        stop_requested=stop_requested,
    )

    assert sessions == 1
    assert 0 < len(histories["claude_code"]) < 100
    assert checks > 8
