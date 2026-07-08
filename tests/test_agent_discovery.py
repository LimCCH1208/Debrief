from __future__ import annotations

import json

from debrief.engine import agent_discovery
from debrief.engine.agent_profiles import profile_for_agent


def test_generic_agent_discovery_reads_configured_trace_roots(monkeypatch, tmp_path) -> None:
    project = tmp_path / "qoder-lab"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\nname = 'qoder-lab'\n", encoding="utf-8")

    memory = tmp_path / "qoder-memory"
    log_dir = memory / "logs"
    log_dir.mkdir(parents=True)
    (log_dir / "session.log").write_text(
        json.dumps({"cwd": str(project)}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("DEBRIEF_AGENT_ROOTS_QODER", str(memory))

    info = agent_discovery.discover_generic_agent(profile_for_agent("qoder"), max_files=12)

    assert info is not None
    assert info.id == "qoder"
    assert info.name == "Qoder"
    assert [p.name for p in info.projects] == ["qoder-lab"]
    assert info.projects[0].path == str(project)
    assert info.projects[0].raw["profile_family"] == "ide"


def test_market_agent_profiles_expose_generic_memory_roots() -> None:
    for agent_id in ("qoder", "zcode", "openclaw", "trae"):
        profile = profile_for_agent(agent_id)

        assert profile.memory_roots
        assert profile.code
        assert profile.blurb


def test_discover_all_adds_future_agent_sources_from_json_config(monkeypatch, tmp_path) -> None:
    project = tmp_path / "future-agent-lab"
    project.mkdir()
    (project / "README.md").write_text("# future agent lab\n", encoding="utf-8")

    memory = tmp_path / "future-memory"
    memory.mkdir()
    (memory / "workspace.jsonl").write_text(
        json.dumps({"workspace": project.as_uri()}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv(
        "DEBRIEF_AGENT_SOURCES_JSON",
        json.dumps([
            {
                "id": "super-agent-os",
                "name": "Super Agent OS",
                "roots": [str(memory)],
                "blurb": "未来 agent 复盘轨迹",
            }
        ]),
    )
    monkeypatch.setattr(agent_discovery, "discover_hermes", lambda icon=None: agent_discovery.AgentInfo("hermes", "Hermes", icon, []))
    monkeypatch.setattr(agent_discovery, "discover_claude_code", lambda icon=None: agent_discovery.AgentInfo("claude_code", "Claude Code", icon, []))
    monkeypatch.setattr(agent_discovery, "discover_cursor", lambda icon=None: agent_discovery.AgentInfo("cursor", "Cursor", icon, []))
    monkeypatch.setattr(agent_discovery, "discover_vscode", lambda icon=None: agent_discovery.AgentInfo("vscode", "VSCode", icon, []))
    monkeypatch.setattr(agent_discovery, "discover_codex", lambda icon=None: agent_discovery.AgentInfo("codex", "Codex", icon, []))

    agents = agent_discovery.discover_all({})
    future = next(agent for agent in agents if agent.id == "super_agent_os")

    assert future.name == "Super Agent OS"
    assert future.projects[0].name == "future-agent-lab"
    assert future.projects[0].path == str(project)


def test_uri_to_path_supports_mac_and_windows_file_uris() -> None:
    assert agent_discovery._uri_to_path("file:///Users/a1/demo") == "/Users/a1/demo"
    assert agent_discovery._uri_to_path("file:///c%3A/Users/a1/demo") == r"c:\Users\a1\demo"
