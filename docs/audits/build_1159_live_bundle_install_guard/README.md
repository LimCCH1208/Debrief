# Build 1159 live bundle install guard

## Scope

This audit verifies the installed macOS bundle after fixing the curriculum
decompression failure seen when entering a project review route.

## Root cause

The failure was not damaged project data or a damaged curriculum cache. An
older packaged process was still running while `/Applications/debrief.app` was
replaced. A later lazy import then read the new PyInstaller archive with offsets
from the old process and failed in `pyimod01_archive.extract` with:

```text
zlib.error: Error -3 while decompressing data: incorrect header check
```

The fix has two layers:

- preload the onboarding module with the curriculum view instead of importing
  it for the first time after a project is selected;
- install through `scripts/install-mac-qa-app.sh`, which refuses to replace a
  running bundle, validates the staged app, keeps the previous app as a backup,
  and replaces the destination atomically.

## Installed artifact

- App: `/Applications/debrief.app`
- Bundle build: `1159`
- Bundle ID: `ai.debrief.app`
- Signature: `codesign --verify --deep --strict` passed
- Previous app retained at
  `build/app-backups/debrief-build1157-pre1159-20260722-220712.app`
- QA DMG: `dist/qa/debrief-0.1.0-1159-arm64-local-qa.dmg`
- DMG SHA-256:
  `81a8be2848b9d6fca77c17c7370830b15cea35849d78fbd68c6187eccf2f04b9`

## Verification

- Focused packaging and curriculum checks: `92 passed`
- Full test suite: `935 passed`
- Packaging, installed-app smoke, credential store, exercise sandbox,
  curriculum cache recovery, idle power, and native crash gates passed
- A real Hermes project selection triggered project `14` after the clean
  install without a new `zlib` or curriculum-controller failure
- The installed executable completed the provider-neutral learning flow with
  same-process restart, separate-process restart, model-key recovery, replay
  trail recovery, transfer settlement, and entry into the next quest

## Visual evidence

- `screenshots/01-course-map.png`: restrained graphite course map
- `screenshots/02b-model-key-recovery.png`: model configuration recovery
- `screenshots/03-repair-route.png`: adaptive repair route
- `screenshots/04-settlement.png`: evidence and transfer settlement
- `screenshots/08-process-restarted-course-map.png`: separate-process recovery
- `screenshots/09-process-restarted-next-quest.png`: next quest after restart
- `screenshots/10-process-restarted-next-lesson.png`: next lesson entered

The installed visual direction remains the restrained black/graphite version;
this reliability fix does not reintroduce the rejected saturated-blue course
surface.
