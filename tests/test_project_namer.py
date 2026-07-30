from __future__ import annotations

import asyncio
import json
from pathlib import Path

from debrief.engine import project_namer


def test_build_local_project_index_reads_metadata_and_cues(tmp_path):
    project = tmp_path / "knowledge-debt-course"
    project.mkdir()
    (project / "src").mkdir()
    (project / "tests").mkdir()
    (project / "pyproject.toml").write_text(
        """
[project]
name = "debrief"
description = "帮 0 基础 AI 开发者复盘 Claude Code 项目的知识负债教学软件"
dependencies = ["PySide6>=6.6", "litellm>=1.50"]
""".strip(),
        encoding="utf-8",
    )
    (project / "README.md").write_text(
        "# debrief\n\n把 AI 写过的代码重新变成用户能学会的课程。\n",
        encoding="utf-8",
    )

    idx = project_namer.build_local_project_index(project)

    assert idx["schema"] == 3
    assert idx["title"] == "debrief"
    assert "知识负债教学软件" in idx["tagline"]
    assert "src" in idx["cues"]
    assert "tests" in idx["cues"]
    assert "Python" in idx["tech"]
    assert "PySide6" in idx["tech"]
    assert "LLM" in idx["tech"]
    assert idx["source"] == "local"


def test_local_project_index_prioritizes_real_entry_cues_over_repo_noise(tmp_path):
    project = tmp_path / "debrief"
    project.mkdir()
    for directory in ("$tmp", ".github", "temp", "src", "tests", "tools"):
        (project / directory).mkdir()
    (project / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
    (project / "reference.png").write_bytes(b"not-an-entry")
    (project / "uv.lock").write_text("", encoding="utf-8")
    (project / "main.py").write_text("print('debrief')\n", encoding="utf-8")
    (project / "README.md").write_text("# debrief\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        "[project]\nname = 'debrief'\n",
        encoding="utf-8",
    )

    idx = project_namer.build_local_project_index(project)

    assert idx["cues"] == ["main.py", "src", "README.md", "tests"]
    assert idx["detail"].endswith("入口线索: main.py / src / README.md / tests")
    assert not {
        "$tmp",
        ".github",
        ".env.example",
        "temp",
        "reference.png",
        "uv.lock",
    }.intersection(idx["cues"])


def test_cached_project_index_normalizes_legacy_cache(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    project = tmp_path / "screen-copilot"
    project.mkdir()
    (project / "package.json").write_text(
        json.dumps(
            {
                "name": "screen-copilot",
                "description": "人人可用的 AI 桌面屏幕助手",
                "dependencies": {"react": "^19.0.0", "vite": "^6.0.0"},
            }
        ),
        encoding="utf-8",
    )

    project_namer.save_cache({str(project): {"tagline": "AI 桌面屏幕助手"}})

    idx = project_namer.get_cached_project_index(str(project))

    assert idx is not None
    assert idx["schema"] == 3
    assert idx["title"] == "screen-copilot"
    assert idx["tagline"] == "AI 桌面屏幕助手"
    assert idx["detail"]
    assert "React" in idx["tech"]
    assert not project_namer.cache_entry_is_complete({"schema": 1, "tagline": "旧标签"})
    assert not project_namer.cache_entry_is_complete({"schema": "bad", "tagline": "坏缓存"})
    assert not project_namer.cache_entry_is_complete(
        {
            "schema": 3,
            "title": "本地占位",
            "tagline": "本地代码项目",
            "detail": "等待模型补全",
            "source": "local",
        }
    )
    assert project_namer.cache_entry_is_complete(
        {
            "schema": 3,
            "title": "项目记忆",
            "tagline": "把开发轨迹整理成复盘课程",
            "detail": "从真实入口文件和会话线索建立课程路线",
            "source": "llm",
        }
    )


def test_local_project_index_never_recursively_scans_for_databases(monkeypatch, tmp_path):
    project = tmp_path / "bounded-index"
    project.mkdir()
    (project / "main.py").write_text("print('ok')\n", encoding="utf-8")

    monkeypatch.setattr(
        Path,
        "rglob",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("local project index must stay bounded")
        ),
    )

    idx = project_namer.build_local_project_index(project)

    assert "Python" in idx["tech"]


def test_prepare_local_project_indexes_caches_fallbacks(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    project = tmp_path / "cached-project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\nname = 'cached-project'\ndescription = 'bounded local index'\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    monkeypatch.setattr(
        project_namer,
        "build_local_project_index",
        lambda _path: (_ for _ in ()).throw(
            AssertionError("startup index must not open project files")
        ),
    )

    first = project_namer.prepare_local_project_indexes([str(project), str(project)])
    second = project_namer.prepare_local_project_indexes([str(project)])

    assert first == second
    assert first[str(project)]["title"] == "cached-project"
    cached = project_namer.load_cache()[str(project)]
    assert cached["source"] == "local"
    assert not project_namer.cache_entry_is_complete(cached)


def test_detailed_local_indexes_replace_generic_startup_entries(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project-memory"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\n"
        "name = 'debrief-memory'\n"
        "description = '把 Agent 开发轨迹整理成可复盘课程'\n"
        "dependencies = ['PySide6>=6.6']\n",
        encoding="utf-8",
    )

    startup = project_namer.prepare_local_project_indexes([str(project)])
    detailed = project_namer.prepare_detailed_local_project_indexes([str(project)])
    cached = project_namer.load_cache()[str(project)]

    assert startup[str(project)]["tagline"] == "本地代码项目"
    assert detailed[str(project)]["title"] == "debrief-memory"
    assert "可复盘课程" in detailed[str(project)]["tagline"]
    assert detailed[str(project)]["tech"] == ["Python", "PySide6", "Qt"]
    assert cached == detailed[str(project)]


def test_detailed_local_indexes_preserve_model_enriched_memory(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project-memory"
    project.mkdir()
    model_index = {
        "schema": 3,
        "title": "Agent 课程复盘",
        "tagline": "把真实开发轨迹转成循序渐进的代码课程",
        "detail": "从项目证据生成课程、练习和间隔复习路线",
        "cues": ["项目记忆", "课程路线"],
        "tech": ["Python", "SQLite"],
        "source": "llm",
    }
    project_namer.save_cache({str(project): model_index})
    monkeypatch.setattr(
        project_namer,
        "build_local_project_index",
        lambda _path: (_ for _ in ()).throw(
            AssertionError("model-enriched memory must remain authoritative")
        ),
    )

    indexes = project_namer.prepare_detailed_local_project_indexes([str(project)])

    assert indexes[str(project)] == {
        **model_index,
        "name_hint": "project-memory",
    }


def test_detailed_local_indexes_use_memory_docs_and_disambiguate_copies(
    monkeypatch,
    tmp_path,
):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    snapshot = tmp_path / "agent-snapshots" / "hermes-agent"
    source = tmp_path / "source-package" / "hermes-agent"
    snapshot.mkdir(parents=True)
    source.mkdir(parents=True)
    for project in (snapshot, source):
        (project / "pyproject.toml").write_text(
            "[project]\n"
            "name = 'hermes-agent'\n"
            "description = 'The self-improving AI agent'\n",
            encoding="utf-8",
        )
    research = tmp_path / "grok-lab"
    research.mkdir()
    (research / "CURRENT_GOAL.md").write_text(
        "# Grok lab current goal\n\n"
        "## Isolation\n"
        "Never write another agent tree.\n",
        encoding="utf-8",
    )

    indexes = project_namer.prepare_detailed_local_project_indexes(
        [str(snapshot), str(source), str(research)]
    )

    assert indexes[str(snapshot)]["title"] == "hermes-agent · agent-snapshots"
    assert indexes[str(source)]["title"] == "hermes-agent · source-package"
    assert indexes[str(research)]["title"] == "grok-lab"
    assert indexes[str(research)]["tagline"] == (
        "grok-lab 的当前研究目标、验收标准与下一步路线"
    )


def test_prepare_local_project_indexes_removes_only_invalid_empty_cache_keys(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    active = tmp_path / "active-project"
    offline = tmp_path / "offline-project"
    active.mkdir()
    project_namer.save_cache(
        {
            "": {
                "schema": 2,
                "title": "无路径项目",
                "tagline": "历史脏数据",
                "detail": "不对应任何项目目录",
                "source": "llm",
            },
            str(offline): {
                "schema": 3,
                "title": "离线项目",
                "tagline": "暂时没有被 Agent 扫描到",
                "detail": "缓存仍需保留，以便项目重新出现时恢复",
                "source": "llm",
            },
        }
    )

    project_namer.prepare_local_project_indexes([str(active)])
    cache = project_namer.load_cache()

    assert "" not in cache
    assert str(offline) in cache
    assert str(active) in cache


def test_project_index_keeps_specific_memory_cues_and_technology_names(tmp_path):
    project = tmp_path / "agent-memory"
    project.mkdir()

    index = project_namer._normalize_index(
        {
            "title": "自进化代理助手",
            "tagline": "从真实会话里整理可复盘的项目记忆",
            "detail": "通过终端入口与跨平台消息网关，把使用经验沉淀为下一次课程。",
            "cues": ["多平台消息网关（Telegram、Discord）", "终端全功能交互（slash 命令、流式响应）"],
            "tech": ["Python (prompt_toolkit)", "OpenAI / Anthropic"],
        },
        project,
    )

    assert index["cues"] == [
        "多平台消息网关（Telegram、Discord）",
        "终端全功能交互（slash 命令、流式响应）",
    ]
    assert index["tech"] == ["Python (prompt_toolkit)", "OpenAI / Anthropic"]


def test_prepare_local_project_indexes_repairs_truncated_legacy_fragments(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "hermes-agent-src"
    project.mkdir()
    project_namer.save_cache(
        {
            str(project): {
                "schema": 2,
                "title": "自进化代理助手",
                "tagline": "具备技能自创建与跨平台记忆的自我改进型代理",
                "detail": "从终端对话和多平台网关整理项目记忆并生成复盘课程。",
                "cues": ["多平台消息网关（Telegram、D"],
                "tech": ["Python (prompt_too", "OpenAI / Anthropic", "agentskills.io 技能标"],
                "source": "llm",
            }
        }
    )

    index = project_namer.prepare_local_project_indexes([str(project)])[str(project)]

    assert index["cues"] == ["多平台消息网关"]
    assert index["tech"] == ["Python", "OpenAI / Anthropic", "agentskills.io"]
    assert index["schema"] == 3
    assert index["needs_refresh"] is True
    assert project_namer.load_cache()[str(project)] == index


def test_extract_json_object_handles_markdown_and_braces_in_strings():
    raw = """
先给你结果:
```json
{
  "title": "桌面复盘台",
  "tagline": "把 Claude Code 项目变成可复盘课程",
  "detail": "入口在 src/main.py, 配置字段里可能出现 {project_root} 这种线索",
  "cues": ["src/main.py", "课程生成", "知识负债"],
  "tech": ["Python", "PySide6"]
}
```
"""

    parsed = project_namer._extract_json_object(raw)

    assert parsed is not None
    assert parsed["title"] == "桌面复盘台"
    assert "{project_root}" in parsed["detail"]
    assert parsed["cues"][0] == "src/main.py"


class _FakeRouter:
    def __init__(self, response: str):
        self.response = response
        self.calls = 0
        self.messages: list[dict] | None = None

    async def ask_with_messages(self, messages, **_kwargs):
        self.calls += 1
        self.messages = messages
        for chunk in (self.response[:30], self.response[30:]):
            if chunk:
                yield chunk


def test_project_index_parse_failure_redacts_model_output_in_logs(
    monkeypatch, tmp_path
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "README.md").write_text("# project\n", encoding="utf-8")
    messages: list[tuple[str, tuple[object, ...]]] = []
    monkeypatch.setattr(
        project_namer.logger,
        "info",
        lambda message, *args: messages.append((message, args)),
    )
    router = _FakeRouter("not-json api_key=supersecret123")

    asyncio.run(project_namer.summarize_project_index(router, str(project)))

    assert messages
    logged = repr(messages)
    assert "supersecret123" not in logged
    assert "<redacted:secret>" in logged


def test_summarize_and_cache_writes_detailed_index(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    project = tmp_path / "debrief"
    project.mkdir()
    (project / "src").mkdir()
    (project / "README.md").write_text(
        "# debrief\n\nAI 时代的代码复盘平台。\n",
        encoding="utf-8",
    )
    response = json.dumps(
        {
            "title": "代码复盘教室",
            "tagline": "把 AI 写过的项目拆成能学会的课程",
            "detail": "从 Claude Code 会话和本地文件树提取线索, 生成知识负债与课程入口",
            "cues": ["Claude 会话", "知识负债", "课程入口"],
            "tech": ["Python", "PySide6", "LLM"],
        },
        ensure_ascii=False,
    )
    router = _FakeRouter(response)

    tagline = asyncio.run(project_namer.summarize_and_cache(router, str(project)))
    cached_tagline = asyncio.run(project_namer.summarize_and_cache(router, str(project)))
    cache = project_namer.load_cache()
    idx = cache[str(project)]

    assert tagline == "把 AI 写过的项目拆成能学会的课程"
    assert cached_tagline == tagline
    assert router.calls == 1
    assert idx["schema"] == 3
    assert idx.get("needs_refresh") is None
    assert idx["title"] == "代码复盘教室"
    assert idx["detail"].startswith("从 Claude Code 会话")
    assert idx["cues"] == ["Claude 会话", "知识负债", "课程入口"]


def test_summarize_and_cache_refreshes_legacy_llm_index_once(monkeypatch, tmp_path):
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "agent-gateway"
    project.mkdir()
    (project / "README.md").write_text("# Agent Gateway\n", encoding="utf-8")
    project_namer.save_cache(
        {
            str(project): {
                "schema": 2,
                "title": "代理网关",
                "tagline": "连接终端会话和多平台消息",
                "detail": "旧版项目记忆索引",
                "cues": ["多平台消息网关（Telegram、D"],
                "tech": ["Python (prompt_too"],
                "source": "llm",
            }
        }
    )
    response = json.dumps(
        {
            "title": "代理消息网关",
            "tagline": "把终端协作会话接入多个消息平台",
            "detail": "从 gateway.py 分发 Telegram 与 Discord 消息并保留会话记忆",
            "cues": ["gateway.py", "Telegram 与 Discord", "会话记忆"],
            "tech": ["Python", "prompt_toolkit"],
        },
        ensure_ascii=False,
    )
    router = _FakeRouter(response)

    first = asyncio.run(project_namer.summarize_and_cache(router, str(project)))
    second = asyncio.run(project_namer.summarize_and_cache(router, str(project)))
    refreshed = project_namer.load_cache()[str(project)]

    assert first == second == "把终端协作会话接入多个消息平台"
    assert router.calls == 1
    assert project_namer.cache_entry_is_complete(refreshed)
    assert refreshed["schema"] == 3
    assert refreshed["cues"] == ["gateway.py", "Telegram 与 Discord", "会话记忆"]
    assert refreshed.get("needs_refresh") is None
