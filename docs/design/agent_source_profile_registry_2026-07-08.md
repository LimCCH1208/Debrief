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

The initial catalog covers the existing discoverers plus Qoder, ZCode,
OpenClaw, Trae, Windsurf, Continue, Cline, Roo Code, Aider, GitHub Copilot,
Kiro, and Tabnine. Unknown agent ids receive deterministic fallback profiles,
so future tools still render with a usable source tile and cache icon.

## Product Rule

The source selector should show discovered or intentionally configured tools,
not every catalog entry. Extra profiles are available for adaptation, but empty
market-wide placeholders would make the entry page noisy.

## UI Rule

The hero graph uses source categories such as `CHAT`, `CODE`, `IDE`, `LOCAL`,
and `REVIEW`. Specific products live inside the larger source tiles, where the
user needs recognition and project counts.
