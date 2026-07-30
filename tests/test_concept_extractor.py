from __future__ import annotations

from pathlib import Path

from debrief.engine import concept_extractor


def test_typescript_concepts_come_from_fast_token_stream(
    tmp_path,
    monkeypatch,
) -> None:
    project = tmp_path / "project"
    source = project / "src"
    source.mkdir(parents=True)
    path = source / "route.ts"
    path.write_text(
        '''import api from "client";
export class RouteBuilder {}
export async function replay() {}
export const buildRoute = async () => api();
console.log(api());
const count = 1;
''',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        concept_extractor,
        "get_lexer_for_filename",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("JS/TS extraction must not use Pygments"),
        ),
    )

    concepts = concept_extractor.extract_from_file(path, project)
    by_key = {(item["name"], item["kind"]) for item in concepts}

    assert ("client", "import") in by_key
    assert ("RouteBuilder", "class_def") in by_key
    assert ("async replay", "async_def") in by_key
    assert ("async buildRoute", "async_def") in by_key
    assert ("count", "variable") in by_key
    assert all(item["name"] not in {"api", "log"} for item in concepts)


def test_javascript_fast_path_ignores_comments_strings_and_regex(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    path = project / "worker.cjs"
    path.write_text(
        r'''
// const commentOnly = async () => {};
const message = "function stringOnly() {}";
const arrowPattern = /=>/g;
const keywordPattern = /function fakeFunction/;
const worker = require("worker_threads");
const run = async () => worker;
const ordinary = () => asyncWork();
''',
        encoding="utf-8",
    )

    concepts = concept_extractor.extract_from_file(path, project)
    by_key = {(item["name"], item["kind"]) for item in concepts}

    assert ("commentOnly", "async_def") not in by_key
    assert ("stringOnly", "function_def") not in by_key
    assert ("fakeFunction", "function_def") not in by_key
    assert ("message", "variable") in by_key
    assert ("arrowPattern", "variable") in by_key
    assert ("worker_threads", "import") in by_key
    assert ("async run", "async_def") in by_key
    assert ("ordinary", "function_def") in by_key
    assert ("async ordinary", "async_def") not in by_key


def test_javascript_fast_path_uses_destructured_binding_names(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    path = project / "bindings.mjs"
    path.write_text(
        """
const {source: projectSource, fallback = ignoredDefault} = state;
const [firstItem] = items;
""",
        encoding="utf-8",
    )

    concepts = concept_extractor.extract_from_file(path, project)
    by_key = {(item["name"], item["kind"]) for item in concepts}

    assert ("projectSource", "variable") in by_key
    assert ("firstItem", "variable") in by_key
    assert ("source", "variable") not in by_key
    assert ("ignoredDefault", "variable") not in by_key


def test_python_functions_are_course_concepts(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    path = project / "app.py"
    path.write_text("def build_route():\n    return 1\n", encoding="utf-8")

    concepts = concept_extractor.extract_from_file(path, project)

    assert {item["name"] for item in concepts} == {"build_route"}
    assert concepts[0]["kind"] == "function_def"


def test_learning_concepts_are_bounded_and_keep_structural_evidence() -> None:
    concepts = [
        {"name": f"helper_{index}", "file": f"src/{index}.js", "line": 1, "kind": "function_def"}
        for index in range(805)
    ]
    concepts.extend(
        {"name": "async replay", "file": f"src/replay_{index}.js", "line": 2, "kind": "async_def"}
        for index in range(9)
    )

    selected = concept_extractor.select_learning_concepts(concepts)
    names = {item["name"] for item in selected}

    assert len(names) == 320
    assert "async replay" in names
    assert sum(item["name"] == "async replay" for item in selected) == 5


def test_learning_concepts_balance_functions_with_classes_and_imports() -> None:
    concepts = [
        {
            "name": f"Screen{index}",
            "file": f"src/screens/screen_{index}.py",
            "line": 1,
            "kind": "class_def",
        }
        for index in range(80)
    ]
    concepts.extend(
        {
            "name": f"build_route_{index}",
            "file": f"src/routes/route_{index}.py",
            "line": 3,
            "kind": "function_def",
        }
        for index in range(80)
    )
    concepts.extend(
        {
            "name": f"package_{index}",
            "file": f"src/routes/route_{index}.py",
            "line": 1,
            "kind": "import",
        }
        for index in range(80)
    )

    selected = concept_extractor.select_learning_concepts(
        concepts,
        max_concepts=30,
    )
    kinds = {item["kind"] for item in selected}

    assert kinds == {"class_def", "function_def", "import"}
    assert sum(item["kind"] == "function_def" for item in selected) >= 12
    assert sum(item["kind"] == "class_def" for item in selected) >= 8


def test_learning_concepts_use_test_scaffolding_only_after_real_source() -> None:
    concepts = [
        {
            "name": f"test_stub_{index}",
            "file": f"tests/test_stub_{index}.py",
            "line": 1,
            "kind": "class_def",
        }
        for index in range(100)
    ]
    concepts.extend(
        {
            "name": f"business_rule_{index}",
            "file": f"src/rules/rule_{index}.py",
            "line": 5,
            "kind": "function_def",
        }
        for index in range(20)
    )

    selected = concept_extractor.select_learning_concepts(
        concepts,
        max_concepts=12,
    )

    assert all(item["file"].startswith("src/") for item in selected)
    assert {item["name"] for item in selected} == {
        f"business_rule_{index}" for index in range(12)
    }


def test_learning_concept_evidence_prefers_source_over_matching_test() -> None:
    selected = concept_extractor.select_learning_concepts(
        [
            {
                "name": "build_route",
                "file": "tests/test_route.py",
                "line": 4,
                "kind": "function_def",
            },
            {
                "name": "build_route",
                "file": "src/route.py",
                "line": 12,
                "kind": "function_def",
            },
        ],
        max_concepts=1,
        max_evidence_per_concept=1,
    )

    assert selected == [{
        "name": "build_route",
        "file": "src/route.py",
        "line": 12,
        "kind": "function_def",
    }]


def test_learning_concepts_preserve_existing_progress_across_a_tighter_index() -> None:
    concepts = [
        {
            "name": f"candidate_{index}",
            "file": f"src/candidate_{index}.py",
            "line": 1,
            "kind": "function_def",
        }
        for index in range(20)
    ]

    selected = concept_extractor.select_learning_concepts(
        concepts,
        max_concepts=4,
        protected_names={"candidate_18", "candidate_19"},
    )
    names = {item["name"] for item in selected}

    assert len(names) == 4
    assert {"candidate_18", "candidate_19"}.issubset(names)


def test_learning_concepts_never_drop_progress_when_it_exceeds_the_soft_cap() -> None:
    concepts = [
        {
            "name": f"mastered_{index}",
            "file": f"src/mastered_{index}.py",
            "line": 1,
            "kind": "function_def",
        }
        for index in range(6)
    ]

    selected = concept_extractor.select_learning_concepts(
        concepts,
        max_concepts=4,
        protected_names={item["name"] for item in concepts},
    )

    assert {item["name"] for item in selected} == {
        f"mastered_{index}" for index in range(6)
    }


def test_learning_concepts_reserve_evidence_for_each_available_kind() -> None:
    concepts = [
        {
            "name": f"async task_{index}",
            "file": f"src/task_{index}.js",
            "line": 1,
            "kind": "async_def",
        }
        for index in range(900)
    ]
    concepts.append({
        "name": "status",
        "file": "src/state.js",
        "line": 3,
        "kind": "variable",
    })

    selected = concept_extractor.select_learning_concepts(
        concepts,
        max_concepts=8,
    )

    assert len(selected) == 8
    assert any(item["kind"] == "variable" for item in selected)


def test_extract_all_stops_between_files_when_cancelled(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    first = project / "first.py"
    second = project / "second.py"
    first.write_text("def first():\n    return 1\n", encoding="utf-8")
    second.write_text("def second():\n    return 2\n", encoding="utf-8")
    checks = iter((False, True))

    concepts = concept_extractor.extract_all(
        [first, second],
        project,
        stop_requested=lambda: next(checks),
    )

    assert {item["name"] for item in concepts} == {"first"}


def test_extract_all_reports_bounded_file_progress(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    files = []
    for index in range(250):
        path = project / f"part_{index:03d}.py"
        path.write_text(f"value_{index} = {index}\n", encoding="utf-8")
        files.append(path)
    progress = []

    concept_extractor.extract_all(
        files,
        project,
        progress_callback=lambda completed, total: progress.append(
            (completed, total)
        ),
    )

    assert progress[0] == (2, 250)
    assert progress[-1] == (250, 250)
    assert len(progress) == 125
