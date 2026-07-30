from __future__ import annotations

import json
import os
from pathlib import Path

from debrief.engine import agent_discovery, project_scanner
from debrief.engine.agent_profiles import profile_for_agent


def test_generic_agent_discovery_reads_configured_trace_roots(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "qoder-lab"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname = 'qoder-lab'\n", encoding="utf-8")

    memory = home / "qoder-memory"
    log_dir = memory / "logs"
    log_dir.mkdir(parents=True)
    (log_dir / "session.log").write_text(
        json.dumps({"cwd": str(project)}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("DEBRIEF_AGENT_ROOTS_QODER", str(memory))
    monkeypatch.setenv("HOME", str(home))

    info = agent_discovery.discover_generic_agent(profile_for_agent("qoder"), max_files=12)

    assert info is not None
    assert info.id == "qoder"
    assert info.name == "Qoder"
    assert [p.name for p in info.projects] == ["qoder-lab"]
    assert info.projects[0].path == str(project)
    assert info.projects[0].raw["profile_family"] == "ide"
    assert info.has_local_records


def test_installed_generic_agent_with_no_project_stays_visible(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    memory = home / ".gemini"
    memory.mkdir(parents=True)
    (memory / "session.jsonl").write_text(
        json.dumps({"cwd": str(memory)}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))

    info = agent_discovery.discover_generic_agent(profile_for_agent("gemini_cli"), max_files=12)

    assert info is not None
    assert info.id == "gemini_cli"
    assert info.projects == []
    assert info.has_local_records


def test_installed_generic_agent_without_sessions_reports_no_local_records(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    (home / ".gemini").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))

    info = agent_discovery.discover_generic_agent(
        profile_for_agent("gemini_cli"),
        max_files=12,
    )

    assert info is not None
    assert info.projects == []
    assert not info.has_local_records


def test_gemini_cli_does_not_claim_nested_antigravity_records(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "antigravity-lab"
    project.mkdir(parents=True)
    (project / "main.py").write_text("print('ok')\n", encoding="utf-8")
    gemini_root = home / ".gemini"
    (gemini_root / "config").mkdir(parents=True)
    (gemini_root / "settings.json").write_text("{}", encoding="utf-8")
    (gemini_root / "config" / "config.json").write_text("{}", encoding="utf-8")
    antigravity_root = gemini_root / "antigravity"
    antigravity_root.mkdir()
    (antigravity_root / "conversation.pbtxt").write_text(
        f'workspace_path: "{project}"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))

    gemini = agent_discovery.discover_generic_agent(
        profile_for_agent("gemini_cli"),
        max_files=12,
    )
    antigravity = agent_discovery.discover_generic_agent(
        profile_for_agent("antigravity"),
        max_files=12,
    )

    assert gemini is not None
    assert gemini.projects == []
    assert not gemini.has_local_records
    assert antigravity is not None
    assert [item.path for item in antigravity.projects] == [str(project)]
    assert antigravity.has_local_records
    traces = agent_discovery.find_project_trace_files(project)
    assert traces["antigravity"] == [antigravity_root / "conversation.pbtxt"]
    assert "gemini_cli" not in traces


def test_generic_trace_scan_prunes_system_generated_directories(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "gemini-lab"
    project.mkdir(parents=True)
    (project / "main.py").write_text("print('ok')\n", encoding="utf-8")
    memory = home / ".gemini"
    generated = memory / ".system_generated" / "logs"
    generated.mkdir(parents=True)
    (generated / "ignored.jsonl").write_text(
        json.dumps({"cwd": str(project)}) + "\n",
        encoding="utf-8",
    )
    logs = memory / "logs"
    logs.mkdir()
    (logs / "session.jsonl").write_text(
        json.dumps({"cwd": str(project)}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))

    files = agent_discovery._iter_memory_files(memory, max_files=12)

    assert files == [logs / "session.jsonl"]


def test_generic_agent_ignores_projects_inside_vendor_directory(tmp_path) -> None:
    project = tmp_path / "project"
    copied = project / "vendor" / "copied-repo"
    copied.mkdir(parents=True)
    (copied / "main.py").write_text("print('copy')\n", encoding="utf-8")

    assert agent_discovery._generic_project_for_path(str(copied)) is None


def test_hermes_ignores_internal_and_temp_paths_but_keeps_manifest_project(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "hermes-lab"
    package = project / "venv" / "lib" / "site-packages" / "sample"
    package.mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='hermes-lab'\n", encoding="utf-8")
    (package / "worker.py").write_text("print('ok')\n", encoding="utf-8")
    internal = home / ".hermes" / "logs"
    internal.mkdir(parents=True)
    (internal / "gateway.py").write_text("print('internal')\n", encoding="utf-8")
    sessions = home / ".hermes" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "session.json").write_text(
        json.dumps({
            "messages": [{
                "content": f"inspect {internal / 'gateway.py'} then {package / 'worker.py'}",
            }],
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "debrief-data"))

    info = agent_discovery.discover_hermes(max_sessions=10)

    assert [agent_discovery.Path(item.path).resolve() for item in info.projects] == [project.resolve()]


def test_market_agent_profiles_expose_generic_memory_roots() -> None:
    for agent_id in ("qoder", "zcode", "openclaw", "trae"):
        profile = profile_for_agent(agent_id)

        assert profile.memory_roots
        assert profile.code
        assert profile.blurb


def test_discover_all_adds_future_agent_sources_from_json_config(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "future-agent-lab"
    project.mkdir(parents=True)
    (project / "README.md").write_text("# future agent lab\n", encoding="utf-8")

    memory = home / "future-memory"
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
    monkeypatch.setenv("HOME", str(home))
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


def test_decode_path_supports_posix_agent_project_names_without_listing_parents(
    monkeypatch, tmp_path
) -> None:
    project = tmp_path / "quant-lab"
    project.mkdir()
    encoded = agent_discovery.encode_project_path(str(project.resolve()))
    monkeypatch.setattr(
        agent_discovery.Path,
        "iterdir",
        lambda _path: (_ for _ in ()).throw(
            AssertionError("agent path decoding must not enumerate parent directories")
        ),
    )

    decoded = agent_discovery._decode_path(encoded)

    assert decoded is not None
    assert agent_discovery.Path(decoded).resolve() == project.resolve()


def test_cursor_discovers_posix_project_names_without_a_leading_separator(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "cursor-lab"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('cursor')\n", encoding="utf-8")
    encoded = agent_discovery.encode_project_path(str(project.resolve())).lstrip("-")
    cursor_project = home / ".cursor" / "projects" / encoded
    cursor_project.mkdir(parents=True)
    trace = cursor_project / "session.jsonl"
    trace.write_text(json.dumps({"workspace": str(project)}) + "\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    info = agent_discovery.discover_cursor()

    assert [agent_discovery.Path(item.path).resolve() for item in info.projects] == [
        project.resolve()
    ]
    assert agent_discovery.find_cursor_trace_files(project) == [trace]


def test_trace_backed_project_discovery_never_walks_project_tree(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "provider-backed-project"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='provider-backed-project'\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(
        agent_discovery.os,
        "walk",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("startup discovery must not walk a project tree")
        ),
    )

    assert agent_discovery._is_discoverable_user_project(project)


def test_claude_trace_files_are_ordered_newest_first(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "claude-lab"
    project.mkdir(parents=True)
    trace_root = (
        home
        / ".claude"
        / "projects"
        / agent_discovery.encode_project_path(str(project.resolve()))
    )
    trace_root.mkdir(parents=True)
    older = trace_root / "older.jsonl"
    newer = trace_root / "newer.jsonl"
    older.write_text("{}\n", encoding="utf-8")
    newer.write_text("{}\n", encoding="utf-8")
    older_mtime = older.stat().st_mtime
    newer_mtime = older_mtime + 60
    os.utime(older, (older_mtime, older_mtime))
    os.utime(newer, (newer_mtime, newer_mtime))
    monkeypatch.setenv("HOME", str(home))

    assert agent_discovery.find_claude_session_files(project) == [newer, older]


def test_empty_git_directory_is_not_a_discoverable_project(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "empty-course"
    (project / ".git").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))

    assert not agent_discovery._is_discoverable_user_project(project)


def test_git_only_project_uses_local_index_without_spawning_git(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "small-script"
    git_dir = project / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "index").write_bytes(b"DIRC" + b"\0" * 8)
    monkeypatch.setenv("HOME", str(home))

    def fail_git(*_args, **_kwargs):
        raise AssertionError("startup project discovery must not spawn Git")

    monkeypatch.setattr(project_scanner.subprocess, "run", fail_git)

    assert agent_discovery._is_discoverable_user_project(project)


def test_project_memory_is_sufficient_shallow_project_evidence(
    monkeypatch, tmp_path
) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "research-workspace"
    project.mkdir(parents=True)
    (project / "PROJECT_MEMORY.md").write_text("# research memory\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    assert agent_discovery._is_discoverable_user_project(project)


def test_find_codex_session_files_matches_recorded_cwd(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "debrief"
    project.mkdir(parents=True)
    sessions = home / ".codex" / "sessions" / "2026" / "07" / "10"
    sessions.mkdir(parents=True)
    matched = sessions / "rollout-matched.jsonl"
    other = sessions / "rollout-other.jsonl"
    matched.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": str(project)}}) + "\n",
        encoding="utf-8",
    )
    other.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": str(home / "other")}}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))

    files = agent_discovery.find_codex_session_files(project)

    assert files == [matched]


def test_agent_trace_scans_skip_symlinks_outside_registered_root(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "debrief"
    project.mkdir(parents=True)
    sessions = home / ".codex" / "sessions"
    sessions.mkdir(parents=True)
    outside = tmp_path / "rollout-private.jsonl"
    outside.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": str(project)}}) + "\n",
        encoding="utf-8",
    )
    (sessions / "rollout-linked.jsonl").symlink_to(outside)
    monkeypatch.setenv("HOME", str(home))

    assert agent_discovery.find_codex_session_files(project) == []


def test_discover_hermes_reads_posix_session_roots(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "hermes-lab"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
    sessions = home / ".hermes" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "session.json").write_text(
        json.dumps({
            "session_id": "hm-1",
            "messages": [
                {"role": "user", "content": f"请修改 {project / 'app.py'}"},
            ],
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "debrief-data"))

    info = agent_discovery.discover_hermes(max_sessions=10)

    assert any(agent_discovery.Path(item.path).resolve() == project.resolve() for item in info.projects)
    assert agent_discovery.find_hermes_session_files(project, max_sessions=10) == [sessions / "session.json"]


def test_hermes_cache_refreshes_when_a_session_grows(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "growing-hermes-lab"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
    sessions = home / ".hermes" / "sessions"
    sessions.mkdir(parents=True)
    session = sessions / "session.json"
    session.write_text(json.dumps({"messages": []}), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "debrief-data"))

    assert agent_discovery.discover_hermes(max_sessions=10).projects == []

    session.write_text(
        json.dumps({
            "messages": [
                {"role": "user", "content": f"请检查 {project / 'app.py'}"},
            ],
        }),
        encoding="utf-8",
    )

    refreshed = agent_discovery.discover_hermes(max_sessions=10)

    assert [Path(item.path).resolve() for item in refreshed.projects] == [
        project.resolve(),
    ]


def test_hermes_scan_reads_a_bounded_session_tail(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "tail-project"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
    session = tmp_path / "session.jsonl"
    session.write_text(
        ("x" * 300_000) + f"\ninspect {project / 'app.py'}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))

    assert agent_discovery._hermes_scan_session(session) == project


def test_hermes_scan_skips_schema_path_objects_and_keeps_real_path(
    monkeypatch,
    tmp_path,
) -> None:
    home = tmp_path / "home"
    project = home / "code" / "schema-safe-hermes"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
    session = tmp_path / "session.jsonl"
    session.write_text(
        json.dumps({
            "tool_schema": {
                "path": {
                    "type": "string",
                    "description": "Path to inspect",
                },
            },
            "content": f"inspect {project / 'app.py'}",
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(
        agent_discovery,
        "_iter_regex_path_candidates",
        lambda _text: iter([
            {"type": "string", "description": "Path to inspect"},
            str(project / "app.py"),
        ]),
    )

    assert agent_discovery._hermes_project_for_path(
        {"type": "string", "description": "Path to inspect"}
    ) is None
    assert agent_discovery._hermes_scan_session(session) == project


def test_discover_hermes_keeps_scanning_when_cache_is_unavailable(
    monkeypatch,
    tmp_path,
) -> None:
    home = tmp_path / "home"
    project = home / "code" / "hermes-lab"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
    sessions = home / ".hermes" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "session.json").write_text(
        json.dumps({"messages": [{"content": f"inspect {project / 'app.py'}"}]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(
        agent_discovery,
        "_hermes_cache_path",
        lambda: (_ for _ in ()).throw(PermissionError("cache unavailable")),
    )

    info = agent_discovery.discover_hermes(max_sessions=10)

    assert info.has_local_records
    assert [Path(item.path).resolve() for item in info.projects] == [project.resolve()]


def test_hermes_checks_root_level_session_dirs_on_any_windows_drive() -> None:
    roots = agent_discovery._windows_drive_hermes_session_dirs("win32")

    assert agent_discovery.Path("C:/.hermes/sessions") in roots
    assert agent_discovery.Path("G:/.hermes/sessions") in roots
    assert agent_discovery._windows_drive_hermes_session_dirs("linux") == []


def test_posix_trace_paths_stop_at_json_escaped_newlines() -> None:
    text = json.dumps({"content": "/Users/demo/one.py\n/Users/demo/two.py"})

    paths = list(agent_discovery._iter_regex_path_candidates(text))

    assert paths == ["/Users/demo/one.py", "/Users/demo/two.py"]


def test_claude_and_cursor_ignore_their_internal_code_directories(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "real-project"
    project.mkdir(parents=True)
    (project / "app.py").write_text("print('real')\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    cases = (
        (".claude", agent_discovery.discover_claude_code),
        (".cursor", agent_discovery.discover_cursor),
    )
    for state_dir, discover in cases:
        internal = home / state_dir / "tooling"
        internal.mkdir(parents=True)
        (internal / "worker.py").write_text("print('internal')\n", encoding="utf-8")
        encoded_root = home / state_dir / "projects"
        (encoded_root / agent_discovery.encode_project_path(str(project))).mkdir(parents=True)
        (encoded_root / agent_discovery.encode_project_path(str(internal))).mkdir(parents=True)

        info = discover()

        assert [agent_discovery.Path(item.path).resolve() for item in info.projects] == [
            project.resolve()
        ]


def test_codex_ignores_internal_cwds_but_keeps_user_project(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "codex-project"
    project.mkdir(parents=True)
    (project / "main.py").write_text("print('real')\n", encoding="utf-8")
    internal = home / ".codex" / "worktrees" / "internal-project"
    internal.mkdir(parents=True)
    (internal / "worker.py").write_text("print('internal')\n", encoding="utf-8")
    sessions = home / ".codex" / "sessions" / "2026" / "07" / "12"
    sessions.mkdir(parents=True)
    for name, cwd in (("real", project), ("internal", internal)):
        (sessions / f"rollout-{name}.jsonl").write_text(
            json.dumps({"type": "session_meta", "payload": {"cwd": str(cwd)}}) + "\n",
            encoding="utf-8",
        )
    monkeypatch.setenv("HOME", str(home))

    info = agent_discovery.discover_codex()

    assert [agent_discovery.Path(item.path).resolve() for item in info.projects] == [
        project.resolve()
    ]


def test_vscode_ignores_internal_workspaces_but_keeps_user_project(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "vscode-project"
    project.mkdir(parents=True)
    (project / "main.py").write_text("print('real')\n", encoding="utf-8")
    internal = home / "Library" / "Application Support" / "Code" / "cached-project"
    internal.mkdir(parents=True)
    (internal / "worker.py").write_text("print('internal')\n", encoding="utf-8")
    appdata = tmp_path / "appdata"
    storage = appdata / "Code" / "User" / "globalStorage" / "storage.json"
    storage.parent.mkdir(parents=True)
    storage.write_text(
        json.dumps({
            "backupWorkspaces": {
                "folders": [
                    {"folderUri": project.as_uri()},
                    {"folderUri": internal.as_uri()},
                ],
            },
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("DEBRIEF_VSCODE_STORAGE_PATHS", str(storage))

    info = agent_discovery.discover_vscode()

    assert [agent_discovery.Path(item.path).resolve() for item in info.projects] == [
        project.resolve()
    ]


def test_vscode_storage_paths_cover_windows_macos_and_linux(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    appdata = tmp_path / "appdata"
    xdg_config = tmp_path / "xdg-config"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))

    windows = agent_discovery._vscode_storage_paths("win32")
    macos = agent_discovery._vscode_storage_paths("darwin")
    linux = agent_discovery._vscode_storage_paths("linux")

    assert appdata / "Code" / "User" / "globalStorage" / "storage.json" in windows
    assert (
        home / "Library" / "Application Support" / "Code - Insiders"
        / "User" / "globalStorage" / "storage.json"
    ) in macos
    assert xdg_config / "VSCodium" / "User" / "globalStorage" / "storage.json" in linux


def test_vscode_merges_workspaces_across_installed_channels(monkeypatch, tmp_path) -> None:
    project_a = tmp_path / "project-a"
    project_b = tmp_path / "project-b"
    project_a.mkdir()
    project_b.mkdir()
    (project_a / "main.py").write_text("print('a')\n", encoding="utf-8")
    (project_b / "main.py").write_text("print('b')\n", encoding="utf-8")
    stable = tmp_path / "stable.json"
    insiders = tmp_path / "insiders.json"
    stable.write_text(
        json.dumps({"backupWorkspaces": {"folders": [{"folderUri": project_a.as_uri()}]}}),
        encoding="utf-8",
    )
    insiders.write_text(
        json.dumps({"profileAssociations": {"workspaces": {project_b.as_uri(): "default"}}}),
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "DEBRIEF_VSCODE_STORAGE_PATHS",
        os.pathsep.join((str(stable), str(insiders))),
    )
    monkeypatch.setattr(agent_discovery, "_is_discoverable_user_project", lambda _path: True)

    info = agent_discovery.discover_vscode()

    assert {Path(item.path).resolve() for item in info.projects} == {
        project_a.resolve(),
        project_b.resolve(),
    }


def test_profile_roots_translate_macos_registry_paths_to_windows_and_linux(
    monkeypatch,
    tmp_path,
) -> None:
    appdata = tmp_path / "appdata"
    xdg_config = tmp_path / "xdg-config"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    cline_root = "~/Library/Application Support/Code/User/globalStorage/saoudrizwan.claude-dev"

    assert agent_discovery._platform_profile_roots(cline_root, "win32") == [
        appdata / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev"
    ]
    assert agent_discovery._platform_profile_roots(cline_root, "linux") == [
        xdg_config / "Code" / "User" / "globalStorage" / "saoudrizwan.claude-dev"
    ]


def test_generic_agent_discovers_linux_xdg_trace_without_promoting_agent_state(
    monkeypatch,
    tmp_path,
) -> None:
    home = tmp_path / "home"
    project = home / "Projects" / "qoder-course"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='qoder-course'\n", encoding="utf-8")
    xdg_config = home / ".config"
    trace_root = xdg_config / "Qoder"
    trace_root.mkdir(parents=True)
    (trace_root / "session.jsonl").write_text(
        json.dumps({"cwd": str(project)}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setattr(agent_discovery.sys, "platform", "linux")

    info = agent_discovery.discover_generic_agent(profile_for_agent("qoder"), max_files=10)

    assert info is not None
    assert [Path(item.path).resolve() for item in info.projects] == [project.resolve()]


def test_windows_appdata_is_never_promoted_to_a_user_project(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    internal = home / "AppData" / "Roaming" / "Qoder" / "cached-workspace"
    internal.mkdir(parents=True)
    (internal / "pyproject.toml").write_text("[project]\nname='cache'\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    assert agent_discovery._is_agent_internal_path(internal)
    assert not agent_discovery._is_discoverable_user_project(internal)


def test_configured_generic_agent_root_cannot_promote_internal_state(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    internal = home / ".qoder" / "runtime-project"
    internal.mkdir(parents=True)
    (internal / "main.py").write_text("print('internal')\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEBRIEF_AGENT_ROOTS_QODER", str(internal))

    info = agent_discovery.discover_generic_agent(profile_for_agent("qoder"), max_files=10)

    assert info is not None
    assert info.projects == []


def test_system_temporary_filter_rejects_descendants_not_fake_home(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    project = home / "Documents" / "project"
    project.mkdir(parents=True)
    runtime_temp = tmp_path / "runtime-temp"
    transient = runtime_temp / "generated-project"
    transient.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(agent_discovery.tempfile, "gettempdir", lambda: str(runtime_temp))

    assert not agent_discovery._is_system_temporary_path(project)
    assert agent_discovery._is_system_temporary_path(transient)


def test_hermes_stale_cache_does_not_promote_empty_path(monkeypatch, tmp_path) -> None:
    home = tmp_path / "home"
    session_dir = home / ".hermes" / "sessions"
    session_dir.mkdir(parents=True)
    session = session_dir / "session.json"
    session.write_text(json.dumps({"messages": []}), encoding="utf-8")
    data_dir = tmp_path / "debrief-data"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    cache_path = agent_discovery._hermes_cache_path()
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps({str(session): str(home / "missing-project")}),
        encoding="utf-8",
    )

    info = agent_discovery.discover_hermes(max_sessions=10)

    assert info.projects == []
