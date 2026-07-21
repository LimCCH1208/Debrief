# Build 1095 Project Memory Index

## Reproduced Defect

The installed Hermes project page exposed legacy index fragments such as
`Python (prompt_too`, `Telegram、D`, and `agentskills.io 技能标`. The model output
had been truncated at the former 18-character list-item boundary before it was
cached, so the UI faithfully rendered broken project-memory cues.

## Repair

- Memory cues now retain up to 36 characters.
- Technology names now retain up to 30 characters.
- Legacy unclosed parenthetical suffixes are removed during cache normalization.
- A narrowly matched legacy `domain + short CJK fragment` keeps the domain and
  drops only the known truncated suffix.
- The migration rewrites only the project index cache; project files and learning
  progress are untouched.

## Installed-App Evidence

- Installed app: `/Applications/debrief.app`, Build 1095
- Source commits: `d5a2007`, `d9a0103`
- Tests: 883 passed
- Native crash gate: passed for `debrief` and `debrief-exercise-worker`
- Foreground idle: 2.197% of one core; RSS growth 0.016 MB
- DMG: `dist/qa/debrief-0.1.0-1095-arm64-local-qa.dmg`
- SHA-256: `90bed66e84486439da8e8f032696e20f43f650fc31f640f9aa66f6ddc9663313`

The final installed Hermes page is captured in `hermes-memory-index.jpeg`. Its
accessibility text exposes complete cues (`多平台消息网关`) and clean technology
names (`Python`, `OpenAI / Anthropic`, `Telegram / Discord`, `SQLite FTS5`, and
`agentskills.io`).
