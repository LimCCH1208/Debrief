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


def test_language_detection_accepts_database_file_path_evidence(tmp_path) -> None:
    from debrief.engine.project_language import detect_project_language

    project = tmp_path / "source-only"
    project.mkdir()

    profile = detect_project_language(
        project,
        [
            {"file_path": "src/main.rs", "name": "main", "kind": "function_def"},
            {"file_path": "src/store.rs", "name": "Store", "kind": "class_def"},
        ],
    )

    assert profile.name == "Rust"


def test_local_outline_exposes_complete_route_without_model(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "client"
    project.mkdir()
    concepts = [
        {"file_path": "src/main.ts", "line": 4, "name": "start", "kind": "async_def"},
        {"file_path": "src/router.ts", "line": 11, "name": "Router", "kind": "class_def"},
        {"file_path": "src/store.ts", "line": 20, "name": "loadState", "kind": "call"},
    ]

    curriculum = build_local_curriculum_outline(18, str(project), concepts)

    assert curriculum.outline_source == "local"
    assert curriculum.language == "TypeScript"
    assert len(curriculum.skeleton) == 6
    assert {lesson.part for lesson in curriculum.skeleton} == {1, 2, 3, 4}
    assert curriculum.skeleton[0].status == "current"
    assert all(lesson.id == f"local_{index:02d}" for index, lesson in enumerate(curriculum.skeleton, 1))
    assert any(lesson.user_code_refs for lesson in curriculum.skeleton)
    assert curriculum.details == {}


def test_local_outline_binds_first_lesson_to_declared_console_entry(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "agent"
    entry = project / "agent_cli" / "main.py"
    unrelated = project / "acp_adapter" / "server.py"
    entry.parent.mkdir(parents=True)
    unrelated.parent.mkdir()
    entry.write_text("def main():\n    return 0\n", encoding="utf-8")
    unrelated.write_text("async def send_usage():\n    return None\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        "[project]\nname='agent'\nversion='0.1.0'\n"
        "[project.scripts]\nagent='agent_cli.main:main'\n",
        encoding="utf-8",
    )

    curriculum = build_local_curriculum_outline(20, str(project), [
        {
            "file_path": "acp_adapter/server.py",
            "line": 1,
            "name": "async def send_usage",
            "kind": "async_def",
        },
        {
            "file_path": "agent_cli/main.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        },
    ])

    first = curriculum.skeleton[0]
    assert first.title == "从 Python 项目入口读懂执行顺序"
    assert first.concept_refs == ["entry_point", "main"]
    assert first.user_code_refs[0].file == "agent_cli/main.py"


def test_python_local_outline_closes_beginner_foundations_before_project_lessons(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "python-client"
    project.mkdir()
    (project / "main.py").write_text(
        'status = "ready"\n'
        "print(status)\n\n"
        "def capture() -> None:\n"
        "    return None\n",
        encoding="utf-8",
    )
    curriculum = build_local_curriculum_outline(26, str(project), [
        {
            "file_path": "main.py",
            "line": 1,
            "name": "status",
            "kind": "variable",
        },
        {
            "file_path": "main.py",
            "line": 2,
            "name": "print",
            "kind": "call",
        },
        {
            "file_path": "main.py",
            "line": 4,
            "name": "capture",
            "kind": "function_def",
        },
    ])

    foundations = [lesson for lesson in curriculum.skeleton if lesson.part == 1]
    assert [lesson.title for lesson in foundations] == [
        "从 Python 项目入口读懂执行顺序",
        "先看懂值和变量怎样保存项目状态",
        "先看懂 Python 怎样显示可见结果",
        "先看懂函数怎样被定义和调用",
    ]
    assert foundations[1].concept_refs == ["value", "variable", "assignment"]
    assert foundations[2].concept_refs == ["print"]
    assert foundations[3].concept_refs == ["function", "def", "call"]
    assert curriculum.skeleton[4].part == 2
    assert len(curriculum.skeleton) <= 9


def test_local_outline_capstone_starts_at_entry_and_crosses_files(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "agent"
    project.mkdir()
    (project / "main.py").write_text(
        "from app import main\n\n"
        'if __name__ == "__main__":\n'
        "    main()\n",
        encoding="utf-8",
    )
    (project / "app.py").write_text(
        "from controller import AppController\n\n"
        "def main():\n"
        "    return AppController()\n",
        encoding="utf-8",
    )
    (project / "controller.py").write_text(
        "class AppController:\n"
        "    pass\n",
        encoding="utf-8",
    )

    curriculum = build_local_curriculum_outline(
        26,
        str(project),
        [
                {
                    "file_path": "main.py",
                    "line": 3,
                    "name": "main",
                    "kind": "call",
                },
                {
                    "file_path": "app.py",
                    "line": 3,
                    "name": "main",
                    "kind": "function_def",
                },
                {
                    "file_path": "controller.py",
                    "line": 1,
                    "name": "AppController",
                    "kind": "class_def",
                },
            ],
        )

    final = curriculum.skeleton[-1]
    assert final.title == "用真实代码完成一次综合复盘"
    assert [ref.file for ref in final.user_code_refs] == [
        "main.py",
        "app.py",
        "controller.py",
    ]
    assert "调用 `main`" in final.user_code_refs[1].why_relevant
    assert "调用 `AppController`" in final.user_code_refs[2].why_relevant


def test_local_outline_uses_main_guard_instead_of_nearby_import(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "desktop-app"
    project.mkdir()
    entry = project / "main.py"
    entry.write_text(
        '"""Desktop entry."""\n'
        "from __future__ import annotations\n"
        "\n"
        "import sys\n"
        "from pathlib import Path\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(0)\n",
        encoding="utf-8",
    )

    curriculum = build_local_curriculum_outline(
        25,
        str(project),
        [
            {
                "file_path": "main.py",
                "line": 4,
                "name": "sys",
                "kind": "import",
            },
            {
                "file_path": "main.py",
                "line": 5,
                "name": "Path",
                "kind": "import",
            },
        ],
    )

    first = curriculum.skeleton[0]
    assert first.concept_refs == ["entry_point"]
    assert first.user_code_refs[0].file == "main.py"
    assert first.user_code_refs[0].lines == [7]


def test_local_outline_locates_main_in_a_large_declared_entry(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "large-agent"
    entry = project / "agent_cli" / "main.py"
    entry.parent.mkdir(parents=True)
    padding = "\n".join(f"VALUE_{index} = {index}" for index in range(18_000))
    entry.write_text(f"{padding}\n\ndef main():\n    return 0\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        "[project]\nname='large-agent'\nversion='0.1.0'\n"
        "[project.scripts]\nagent='agent_cli.main:main'\n",
        encoding="utf-8",
    )

    curriculum = build_local_curriculum_outline(22, str(project), [])

    first_ref = curriculum.skeleton[0].user_code_refs[0]
    assert first_ref.file == "agent_cli/main.py"
    assert first_ref.lines == [18_002]


def test_local_outline_does_not_call_arbitrary_source_a_project_entry(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "worker-library"
    source = project / "src" / "worker.py"
    source.parent.mkdir(parents=True)
    source.write_text("async def consume():\n    return 1\n", encoding="utf-8")

    curriculum = build_local_curriculum_outline(21, str(project), [{
        "file_path": "src/worker.py",
        "line": 1,
        "name": "async def consume",
        "kind": "async_def",
    }])

    first = curriculum.skeleton[0]
    assert first.title == "从 consume 看懂一段真实执行路径"
    assert first.user_code_refs[0].file == "src/worker.py"


def test_local_outline_scales_with_large_project_and_adds_validation_quest(tmp_path) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "large-client"
    project.mkdir()
    concepts = [
        {
            "file_path": f"src/area_{index % 4}/module_{index}.ts",
            "line": index + 1,
            "name": f"Component{index}",
            "kind": "class_def",
        }
        for index in range(120)
    ]
    concepts.extend([
        {"file_path": "src/main.ts", "line": 1, "name": "start", "kind": "async_def"},
        {"file_path": "tests/test_router.ts", "line": 12, "name": "testRoute", "kind": "call"},
        {"file_path": "tests/test_store.ts", "line": 9, "name": "testStore", "kind": "call"},
        {"file_path": "tools/qa_relay.ts", "line": 7, "name": "QAHandler", "kind": "class_def"},
        {"file_path": "scripts/check_release.ts", "line": 3, "name": "ReleaseCheck", "kind": "class_def"},
        {"file_path": "installer/worker.ts", "line": 4, "name": "InstallerWorker", "kind": "class_def"},
    ])

    curriculum = build_local_curriculum_outline(19, str(project), concepts)

    project_lessons = [lesson for lesson in curriculum.skeleton if lesson.part == 2]
    assert len(project_lessons) == 8
    assert all(
        ref.file.startswith("src/")
        for lesson in project_lessons
        for ref in lesson.user_code_refs
    )
    assert len(curriculum.skeleton) == 12
    assert any(
        lesson.title == "用测试与错误路径验证项目行为"
        and len(lesson.user_code_refs) == 2
        for lesson in curriculum.skeleton
    )
    assert curriculum.skeleton[-1].part == 4
    assert curriculum.skeleton[-1].concept_refs == ["control_flow"]


def test_local_outline_prefers_distinct_production_files_for_core_quests(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "multi-module-client"
    project.mkdir()
    concepts = [
        {
            "file_path": f"src/domain_{index % 3}/module_{index % 10}.py",
            "line": index + 1,
            "name": f"Service{index}",
            "kind": "class_def",
        }
        for index in range(60)
    ]

    curriculum = build_local_curriculum_outline(23, str(project), concepts)

    project_lessons = [lesson for lesson in curriculum.skeleton if lesson.part == 2]
    selected_files = [
        lesson.user_code_refs[0].file
        for lesson in project_lessons
        if lesson.user_code_refs
    ]
    assert len(project_lessons) == 5
    assert len(set(selected_files)) == len(selected_files)


def test_local_outline_teaches_beginner_concepts_before_internal_symbols(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "teaching-client"
    project.mkdir()
    concepts = [
        {
            "file_path": "src/native.py",
            "line": 1,
            "name": "_NativeStruct",
            "kind": "class_def",
        },
        {
            "file_path": "src/controller.py",
            "line": 3,
            "name": "__init__",
            "kind": "function_def",
        },
        {
            "file_path": "src/runner.py",
            "line": 8,
            "name": "run_once",
            "kind": "call",
        },
        {
            "file_path": "src/controller.py",
            "line": 12,
            "name": "ChatController",
            "kind": "class_def",
        },
        {
            "file_path": "src/worker.py",
            "line": 5,
            "name": "wait_for_result",
            "kind": "async_def",
        },
        {
            "file_path": "src/store.py",
            "line": 9,
            "name": "open",
            "kind": "context_mgr",
        },
        {
            "file_path": "src/routes.py",
            "line": 4,
            "name": "route_guard",
            "kind": "decorator",
        },
    ]

    curriculum = build_local_curriculum_outline(24, str(project), concepts)
    project_lessons = [lesson for lesson in curriculum.skeleton if lesson.part == 2]

    assert [lesson.title for lesson in project_lessons[:4]] == [
        "从初始化开始看懂对象怎样保存状态",
        "看懂程序怎样调用一个现成工具",
        "在 ChatController 里分清对象的状态和职责",
        "看懂程序为什么会等待后台任务",
    ]
    assert all(
        "_NativeStruct" not in lesson.title
        and "_NativeStruct" not in lesson.concept_refs
        and "__init__" not in lesson.concept_refs
        for lesson in project_lessons
    )
    assert project_lessons[0].concept_refs[:3] == ["对象", "初始化", "状态"]
    assert project_lessons[1].concept_refs[:3] == ["函数调用", "输入", "返回值"]
    assert project_lessons[3].concept_refs[:3] == ["异步任务", "等待", "执行顺序"]


def test_local_outline_filters_nearby_but_unrelated_evidence_on_first_build(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import build_local_curriculum_outline

    project = tmp_path / "teaching-evidence"
    source = project / "src" / "app.py"
    source.parent.mkdir(parents=True)
    source.write_text(
        "def capture() -> None:\n"
        "    return None\n\n"
        "json.dumps(report)\n"
        "subprocess.Popen(command)\n",
        encoding="utf-8",
    )
    concepts = [
        {
            "file_path": "src/app.py",
            "line": 1,
            "name": "capture",
            "kind": "function_def",
        },
        {
            "file_path": "src/app.py",
            "line": 4,
            "name": "json.dumps",
            "kind": "call",
        },
        {
            "file_path": "src/app.py",
            "line": 5,
            "name": "subprocess.Popen",
            "kind": "call",
        },
    ]

    curriculum = build_local_curriculum_outline(25, str(project), concepts)
    capture_lesson = next(
        lesson
        for lesson in curriculum.skeleton
        if lesson.title == "从 capture 看懂无参数函数怎样完成一项操作"
    )

    assert [(ref.file, ref.lines) for ref in capture_lesson.user_code_refs] == [
        ("src/app.py", [1]),
    ]
    assert capture_lesson.concept_refs[:3] == ["函数", "调用", "无返回值"]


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
    responses = [json.dumps({"content_md": "太短", "exercises": []}, ensure_ascii=False)] * 3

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
    assert "Rust 练习只允许纯内存、确定性的最小代码" in prompt_text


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


def test_toml_language_profile_is_read_only_configuration() -> None:
    from debrief.engine.project_language import profile_for_language

    profile = profile_for_language("TOML")

    assert profile.name == "TOML"
    assert profile.code_fence == "toml"
    assert "不能当作 Python 代码" in profile.syntax_note
