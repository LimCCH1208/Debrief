from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class _FakeConfig:
    model: str = "deepseek/deepseek-v4-pro"


class _StreamingRouter:
    def __init__(self, chunks: list[str]):
        self.config = _FakeConfig()
        self._chunks = chunks

    async def ask_with_messages(self, *args, **kwargs):
        for chunk in self._chunks:
            yield chunk


def test_generate_skeleton_emits_backend_progress(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "quant-lab"
    project.mkdir()
    (project / "app.py").write_text("value = 1\nprint(value)\n", encoding="utf-8")
    raw = (
        '{"lessons":['
        '{"id":"lesson_01","title":"变量入口","part":1,'
        '"concept_refs":["variable"],"estimated_minutes":5,'
        '"user_code_refs":[{"file":"app.py","lines":[1]}]}'
        ']}'
    )
    router = _StreamingRouter([raw[:36], raw[36:92], raw[92:]])
    events: list[dict] = []

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=42,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            progress=events.append,
        )
    )

    assert curriculum is not None
    assert curriculum.skeleton[0].title == "变量入口"
    assert [event["active_index"] for event in events[:3]] == [0, 1, 2]
    assert any(event["title"] == "DeepSeek 正在返回复盘路线" for event in events)
    assert any(event["title"] == "正在解析复盘路线 JSON" for event in events)
    assert events[-1]["title"] == "正在写入复盘路线缓存"
    assert events[-1]["queue"][-1] == {
        "code": "04",
        "label": "解析缓存",
        "state": "active",
    }
