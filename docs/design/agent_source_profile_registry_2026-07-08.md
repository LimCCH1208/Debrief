# Agent Source Profile Registry

Date: 2026-07-08

## Why

The current Mac only exposes a few installed agent systems, but debrief must feel
ready for the broader AI coding-tool market. Source identity can no longer be a
handwritten UI table for Claude Code, Codex, Cursor, VSCode, and Hermes.

## Decision

`src/debrief/engine/agent_profiles.py` is now the shared source of truth for AI
development agent portraits:

- stable normalized id
- display name
- two-character source code
- restrained graphite-compatible accent
- short memory-source blurb
- optional bundled or local logo hints
- optional memory roots for generic trace discovery

The initial catalog covers the existing discoverers plus Qoder, ZCode,
OpenClaw, Trae, Windsurf, Continue, Cline, Roo Code, Aider, GitHub Copilot,
Kiro, and Tabnine. Unknown agent ids receive deterministic fallback profiles,
so future tools still render with a usable source tile and cache icon.

The backend now has two discovery tiers:

- Dedicated parsers for Hermes, Claude Code, Cursor, VSCode, and Codex.
- Generic trace scanning for the broader catalog. Profiles such as Qoder,
  ZCode, OpenClaw, Trae, Windsurf, Continue, Cline, Roo Code, Aider, Copilot,
  Kiro, and Tabnine can expose local memory roots. debrief scans recent
  JSON/JSONL/workspace/log files for `cwd`, `workspace`, `projectPath`,
  `folderUri`, `file://`, and absolute path evidence, then resolves those paths
  back to real local projects.

Future or private agent systems can be added without a code release through
`DEBRIEF_AGENT_SOURCES_JSON`, for example:

```json
[
  {
    "id": "super-agent-os",
    "name": "Super Agent OS",
    "roots": ["~/Library/Application Support/Super Agent OS"],
    "blurb": "未来 agent 复盘轨迹"
  }
]
```

## Product Rule

The source selector should show discovered or intentionally configured tools,
not every catalog entry. Extra profiles are available for adaptation, but empty
market-wide placeholders would make the entry page noisy.

## UI Rule

The hero graph uses source categories such as `AGENT`, `CODE`, `IDE`, `LOCAL`,
and `REVIEW`. Specific products live inside the larger source tiles, where the
user needs recognition, project counts, and a clear path into code review.
