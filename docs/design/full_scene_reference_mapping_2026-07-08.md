# Debrief Full-Scene Reference Mapping

Date: 2026-07-08

This file translates the inspected reference sites into rules for every Debrief
scene. It is deliberately practical: each rule has an app surface, a visual
job, and an implementation direction.

## Evidence Used

- Cursor: `https://cursor.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/cursor_*`.
- Linear: `https://linear.app/`; live page inspected on 2026-07-08, including
  agent work, issue rows, planning, build, and diff sections.
- Raycast: `https://www.raycast.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/raycast_*`.
- Vercel: `https://vercel.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/vercel_*`.
- Nothing: `https://nothing.tech/`; local captures under `tools/test_reports/reference_audit/2026-07-08/nothing_*`.
- Neuralink: `https://neuralink.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/neuralink_*`.
- Spline: `https://spline.design/`; local captures under `tools/test_reports/reference_audit/2026-07-08/spline_*`.
- Endel: `https://endel.io/`; local captures under `tools/test_reports/reference_audit/2026-07-08/endel_*`.
- Fantasy: `https://www.fantasy.co/`; local captures under `tools/test_reports/reference_audit/2026-07-08/fantasy_*`.
- Oura: `https://ouraring.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/oura_*`.
- Apple: `https://www.apple.com/`; local captures under `tools/test_reports/reference_audit/2026-07-08/apple_*`.

## Cross-Scene Rules

| Debrief scene | Primary references | What must change |
| --- | --- | --- |
| First-open Agent entry | Cursor + Raycast + Vercel + Nothing | One spacious mission-control field, large source command cells, monochrome provider apertures, clear project-memory route count. |
| Global shell and navigation | Linear + Raycast + Apple | Larger command dock, route IDs, state labels, less cramped tabs, no decorative icon clutter. |
| Code reading and code question | Cursor + Linear | Code surface is the protagonist. Chat, explanations, and line review become quiet evidence tools around it. |
| Curriculum and lesson route | Linear + Cursor + Apple | Wide route rows, explicit generated/queued/done states, readable lesson titles, no tiny stacked tabs. |
| DeepSeek generation queue | Linear + Codex/Cursor | Queue rows must bind to real backend progress events: planning, outline, lesson draft, exercise, validation, error, retry. |
| Knowledge tree and concept repair | Spline + Linear + Nothing | Ledger remains flat and readable; depth only appears on selected concept focus and knowledge-DNA paths. |
| Calendar replay | Oura + Linear + Apple | Calm progress arcs and day rows; replay state is health-data-like and quiet, not an analytics dashboard. |
| Settings and recovery | Raycast + Apple + Neuralink | Trust surface with precise route diagnostics, one primary action, readable failure explanation. |
| Empty states and onboarding | Nothing + Raycast + Apple | One headline, one route, one action. Empty pages still look like product scenes, not placeholders. |

## Current Implementation Slice

- `theme.py` now adds shared scene-light tokens and tunes the graphite palette so
  pages can share a Cursor/Codex-like depth without falling back to dead black.
- `AgentSourceCell` now reads as a larger source command unit: source ID,
  route count, low-saturation provider color, local light band, and a precise
  route line are all visible without using pasted provider badges.
- `AgentDiscoveryView` now gives the source chooser more vertical room and a
  quieter black-field texture, so source cells do not feel like cramped tabs.
- The Agent entry now includes a single source command plane behind the source
  tiles. This follows the Vercel/Endel lesson: one quiet spatial field should
  hold the page together, while product-specific agent identity remains inside
  the command cells.
- `CodePanel` now paints a shared code evidence plane behind the file index and
  editor viewport, while `CodeView` adds a quieter internal read field and a
  larger monospace scale. This keeps Cursor's code-first hierarchy and Linear's
  evidence workflow without turning the editor into decoration.
- `CurriculumView` now paints a shared lesson route plane across the sidebar and
  lesson stage, with wider route rows and a less cramped lesson index. This
  moves the course navigator toward Linear's calm workflow rows while retaining
  the existing DeepSeek progress queue binding.
- `AppNavigationRail` now uses a taller, wider command dock so all scenes start
  from the same spacious workflow language.
- `KnowledgeTreeView` now paints a shared knowledge field plane behind the
  overview, concept DNA strip, ledger, and focus reactor. The top command now
  says "回到代码复盘" instead of positioning the product as a chat surface.
- `agent_discovery` now has a profile-driven generic trace layer, so source
  portraits are not limited to the four or five tools installed on this Mac.
  Qoder, ZCode, OpenClaw, Trae, Windsurf, Continue, Cline, Roo Code, Aider,
  Copilot, Kiro, Tabnine, and configured future agents can surface real local
  projects when their traces expose cwd/workspace/path evidence.
- Agent source portraits now follow a debrief-native protocol mark: a larger
  black-field aperture, sparse Nothing/Vercel dot structure, Raycast-like source
  command micro labels, and family-aware internal signatures for IDE, agent,
  open, terminal, extension, and assistant sources. This keeps the first screen
  from reading as pasted external logos.
- `AppNavigationRail` now behaves more like a global command runway than a
  compressed tab bar: larger weightless command nodes, `COMMAND VECTOR` route
  telemetry, a `REV` coordinate for code review, and the user-facing label
  "代码复盘" instead of a generic Q&A surface. This borrows Raycast's command
  launcher discipline and Vercel/Cursor's restrained black-field hierarchy.

## Quality Bar For The Next Pass

- Every surface must have one main object and one quiet support rail.
- AI progress UI must be data-bound to real worker events before it is allowed
  to animate.
- Color is a signal, not a category system: cold white first, muted blue-gray
  second, provider differences only as low-alpha local light.
- Any page crop should still look intentional: aligned text, hairlines, stable
  spacing, and no blurry pasted assets.
