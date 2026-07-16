from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace


def test_language_detection_uses_indexed_evidence_and_manifests(tmp_path) -> None:
    from debrief.engine.project_language import detect_project_language

    project = tmp_path / "web-app"
    project.mkdir()
    (project / "package.json").write_text("{}", encoding="utf-8")
    (project / "tsconfig.json").write_text("{}", encoding="utf-8")

    profile = detect_project_language(
        project,
        [
            {"file": "src/app.ts", "name": "start"},
            {"file": "src/routes.ts", "name": "route"},
            {"file": "scripts/build.js", "name": "build"},
        ],
    )

    assert profile.name == "TypeScript"
    assert profile.example_filename == "exercise.ts"
    assert profile.code_fence == "typescript"


def test_language_detection_falls_back_to_rust_manifest(tmp_path) -> None:
    from debrief.engine.project_language import course_part_title, detect_project_language

    project = tmp_path / "rust-app"
    project.mkdir()
    (project / "Cargo.toml").write_text("[package]\nname='demo'\n", encoding="utf-8")

    assert detect_project_language(project, []).name == "Rust"
    assert course_part_title(1, "Rust") == "Rust 入门"
    assert course_part_title(2, "Rust") == "你项目里的 Rust"


def test_generate_skeleton_binds_non_python_language_to_prompt_and_cache(
    tmp_path, monkeypatch,
) -> None:
    from debrief.engine.curriculum_planner import generate_skeleton, load_curriculum

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "client"
    project.mkdir()
    (project / "package.json").write_text("{}", encoding="utf-8")
    (project / "tsconfig.json").write_text("{}", encoding="utf-8")
    (project / "index.ts").write_text("export const start = () => 1;\n", encoding="utf-8")

    class _Router:
        config = SimpleNamespace(model="openai/gpt-5-mini")

        def __init__(self):
            self.messages = []

        async def ask_with_messages(self, messages, **_kwargs):
            self.messages.append(messages)
            yield json.dumps({
                "lessons": [{
                    "id": "lesson_01",
                    "title": "沿入口看懂 start",
                    "part": 2,
                    "concept_refs": ["start"],
                    "user_code_refs": [{"file": "index.ts", "lines": [1]}],
                    "estimated_minutes": 6,
                }],
            }, ensure_ascii=False)

    router = _Router()
    curriculum = asyncio.run(generate_skeleton(
        router,
        project_id=71,
        project_path=str(project),
        concepts=[{"file": "index.ts", "name": "start", "kind": "function_def"}],
    ))

    assert curriculum is not None
    assert curriculum.language == "TypeScript"
    prompt_text = "\n".join(message["content"] for message in router.messages[0])
    assert "本项目主语言: TypeScript" in prompt_text
    assert "严禁把示例偷换成 Python" in prompt_text
    assert "Part 1 · TypeScript 入门" in prompt_text
    assert load_curriculum(71).language == "TypeScript"


def test_non_python_lesson_prompt_and_exercises_keep_project_language(
    tmp_path, monkeypatch,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        generate_lesson_detail,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "rust-app"
    project.mkdir()
    responses = [json.dumps({"content_md": "太短", "exercises": []}, ensure_ascii=False)] * 2

    class _Router:
        config = SimpleNamespace(model="openai/gpt-5-mini")

        def __init__(self):
            self.messages = []

        async def ask_with_messages(self, messages, **_kwargs):
            self.messages.append(messages)
            yield responses.pop(0)

    router = _Router()
    curriculum = Curriculum(
        project_id=72,
        project_path=str(project),
        generated_at="2026-07-16T00:00:00",
        language="Rust",
        skeleton=[LessonSpec(id="l1", title="看懂所有权", concept_refs=["ownership"])],
    )

    assert asyncio.run(generate_lesson_detail(router, curriculum, "l1")) is None
    prompt_text = "\n".join(message["content"] for message in router.messages[0])
    assert "本项目主语言: Rust" in prompt_text
    assert "代码块使用 ```rust```" in prompt_text
    assert "禁止生成 Python 代码" in prompt_text


def test_parsed_exercise_carries_language_into_grading_and_highlighting() -> None:
    from debrief.engine.curriculum_planner import _lesson_detail_from_data

    detail = _lesson_detail_from_data({
        "content_md": "",
        "exercises": [{
            "type": "predict_output",
            "code": "console.log('ok')",
            "expected_output": "ok",
        }],
    }, "TypeScript")

    assert detail.exercises[0].language == "TypeScript"
