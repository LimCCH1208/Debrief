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

    assert idx["schema"] == 2
    assert idx["title"] == "debrief"
    assert "知识负债教学软件" in idx["tagline"]
    assert "src" in idx["cues"]
    assert "tests" in idx["cues"]
    assert "Python" in idx["tech"]
    assert "PySide6" in idx["tech"]
    assert "LLM" in idx["tech"]
    assert idx["source"] == "local"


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
    assert idx["schema"] == 2
    assert idx["title"] == "screen-copilot"
    assert idx["tagline"] == "AI 桌面屏幕助手"
    assert idx["detail"]
    assert "React" in idx["tech"]
    assert not project_namer.cache_entry_is_complete({"schema": 1, "tagline": "旧标签"})
    assert not project_namer.cache_entry_is_complete({"schema": "bad", "tagline": "坏缓存"})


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
    assert project_namer.load_cache()[str(project)]["source"] == "local"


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
    assert idx["schema"] == 2
    assert idx["title"] == "代码复盘教室"
    assert idx["detail"].startswith("从 Claude Code 会话")
    assert idx["cues"] == ["Claude 会话", "知识负债", "课程入口"]
