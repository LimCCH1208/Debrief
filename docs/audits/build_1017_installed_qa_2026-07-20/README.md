# Build 1017 clean Mac QA and installed-app acceptance

Build 1017 moves the installed Mac application onto the same source line as the
new frozen-bundle provenance contract. It was built from commit
`7b1590543fc4d1e70e73eede47b7ac2649d8e8e2` in a detached clean worktree with a
fresh Python 3.11 environment.

## Clean package result

- Full suite: 817 tests passed.
- Product version/build: `0.1.0` / `1017`.
- Host and both frozen executables: native Apple Silicon arm64.
- DMG: `debrief-0.1.0-1017-arm64-local-qa.dmg`, 84,285,440 bytes.
- SHA-256: `ab9aa920ceceb92c430726c677fa7fe44d674848266124a5076d9382c6677208`.
- Mounted-DMG exercise sandbox, course quest, five-route product flow,
  deterministic model relay, injected `503` recovery, and separate-process
  learning resume all passed.
- Isolated install, overwrite reinstall, and database/marker persistence passed.
- Package foreground-motion idle gate: 3.915% of one CPU core, 293.375 MB peak
  RSS, and 0 MB RSS growth against limits of 8%, 380 MB, and 24 MB.
- Package native-crash gate found no new report for `debrief` or
  `debrief-exercise-worker`.

The bundled `debrief-build-provenance.json` identifies build `1017`, source and
repository commit `7b1590543fc4d1e70e73eede47b7ac2649d8e8e2`, version `0.1.0`, and delivery
kind `local-build`.

## Installed application

The verified application replaced `/Applications/debrief.app` atomically. The
previous Build 1010 remains available at
`/Applications/debrief.app.build1010-backup-20260720-060156`.

The final `/Applications/debrief.app` then repeated the exercise, quest,
five-route product, deterministic-model, transient-failure, and cross-process
resume smokes. Its additional foreground-motion idle result was 4.362% of one
core, 290.125 MB peak RSS, and 0 MB growth. A fresh native-crash delta again
found no report for either release process.

All installed-path launches in this round used isolated temporary data roots;
the application replacement did not open or migrate the real user database.

## Evidence limits

Computer Use attempted to inspect the real installed window before the build,
but macOS remained locked and rejected screen access. Therefore this audit does
not claim a physical-pointer Agent-to-project-to-course walkthrough or provide a
new screenshot. The automated frozen and installed product routes are verified,
but the locked-screen visual click remains outstanding.

The artifact is ad-hoc signed and explicitly local-QA only. Developer ID,
notarization, GitHub-hosted Windows/Linux/macOS execution, and a metered real
provider call remain external release boundaries.
