# Build 1090 replay trail entry

- Commit: `4830d9b` (`Add first replay trail entry point`)
- Installed app: `/Applications/debrief.app`
- Package: `dist/qa/debrief-0.1.0-1090-arm64-local-qa.dmg`
- SHA-256: `2b2abe2994a1618ff643515ecc79ceff24e78bdcb6e90bac603c13539c908684`

## Acceptance

1. An empty replay trail explains that the next step is to select one line from the current project.
2. The `开始一次代码复盘` command is visible and has an accessibility description.
3. Activating the command opens the current project's code evidence page.
4. The code evidence page exposes the line-level replay command.

## Evidence

- `01-empty-trail-entry.jpeg`: installed Build 1090 empty replay trail.
- `02-entry-opens-code-evidence.jpeg`: installed Build 1090 after activating the entry.

## Gates

- Targeted UI/navigation/accessibility tests: `65 passed`
- Full test suite: `881 passed`
- Product flow smoke: passed
- Live-model recovery and resume smoke: passed
- Exercise sandbox smoke: passed
- Native crash gate: passed
- Foreground-motion idle power gate: passed (`0.571%` of one core; `1.016 MB` RSS growth)
