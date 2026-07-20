# Build 1019 large Codex project physical acceptance

Date: 2026-07-20

## Purpose

Close the remaining unlocked-Mac evidence gap for the real 203 GB
`quant-New-project-2` workspace. Earlier builds fixed the large-directory crash
path and indexed the project, but the final installed-app click-through was
blocked by the locked desktop session.

## Bundle under test

- Application: `/Applications/debrief.app`
- Version: `0.1.0`
- Bundle build: `1017`
- Source commit: `7b1590543fc4d1e70e73eede47b7ac2649d8e8e2`
- Repository evidence checkpoint: `1019`

The evidence checkpoint number does not claim that the installed bundle was
rebuilt.

## Physical flow

The installed application was operated through its real macOS accessibility
tree and pointer actions:

1. Opened Project Memory and selected Codex.
2. Activated `进入 量化鲸鱼与美股聚合监控 课程`.
3. Confirmed that the selected project resolved to
   `/Users/a1-6/Documents/AI-Migration-Projects/quant-New-project-2`.
4. Loaded the persisted 13-quest course map.
5. Opened quest 1 and its project-specific story beat.
6. Entered the stable lesson state without a configured model.
7. Opened code evidence at
   `.codex-temp/crypto-factor-lab/scripts/adaptive_parameter_lab.mjs:172`.
8. Confirmed the 2055-line JavaScript source and 148 discovered entry points.
9. Opened the project concept ledger and confirmed 800 bounded concepts.
10. Opened the replay trail and confirmed its honest first-review empty state.

## Stability result

- The installed `debrief` process remained alive after the complete route.
- The post-navigation process sample was `0.0%` CPU with `343264 KB` RSS.
- No new `debrief` or Python diagnostic report appeared after the audit marker.
- No provider credential was entered and no metered model request was made.

## Evidence

- `01-codex-large-project-entry.png`
- `02-large-project-course-map.png`
- `03-large-project-quest-entry.png`
- `04-large-project-lesson.png`
- `05-large-project-code-evidence.png`
- `06-large-project-concept-ledger.png`
- `07-large-project-replay-trail.png`
- `contact-sheet.png`

## Boundary

This closes the previously missing unlocked-Mac physical click evidence for the
large Codex project. Developer ID signing/notarization and hosted Windows/Linux
execution remain separate release boundaries.
