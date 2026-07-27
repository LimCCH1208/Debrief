# Build 1386 - clean code evidence index

## Goal

Keep the code-evidence tree aligned with the project's Git-aware evidence
index. Generated caches, copied temporary trees, build output, and unrelated
assets must not compete with source files in the teaching workspace. A tracked
source file inside an unusually named directory must remain visible.

## Change

- `project_scanner.list_programming_files()` now exposes the scanner's existing
  Git-aware programming-file index.
- `_StablePythonTreeModel` freezes that index when a project is opened and only
  renders indexed files plus their ancestor directories.
- The tree does not introduce a broad directory-name blacklist. A tracked
  source file still wins over a generic name such as `temp`.

For the real debrief repository, the visible root changed from a raw filesystem
listing containing generated and unrelated directories to:

```text
installer
scripts
src
tests
tools
main.py
```

## Evidence

- `01-source-clean-code-index.png`: source-run visual acceptance.
- `02-installed-build-1386-clean-code-index.jpeg`: `/Applications/debrief.app`
  after selecting Codex, opening the real debrief project, and navigating to
  Code Evidence.
- The installed tree contains no `.pycache`, `temp`, `build`, `dist`, or
  unrelated asset directories.
- The installed app retained the current project, course route, code reader,
  line-level review action, practice entry, and return-to-current-quest action.

## Verification

- Targeted scanner and code-panel suite: `30 passed`.
- Full suite: `1193 passed`.
- Packaged real-model course refresh, history restart, and relay evidence:
  passed.
- Product flow, project switch, quest flow, exercise sandbox, DMG launch,
  install/restart, credential-store, and Keychain cross-build gates: passed.
- Native crash gate: no new crash reports for `debrief` or
  `debrief-exercise-worker`.
- Foreground-motion idle gate: `1.996%` of one CPU core, `0 MB` RSS growth
  during the measured window.
- DMG checksum: valid.
- Installed bundle: `/Applications/debrief.app`, Build `1386`.
- Packaged source commit:
  `f081d8c124f6ba3aea75ab7d6faffb4094a4f7ba`.
