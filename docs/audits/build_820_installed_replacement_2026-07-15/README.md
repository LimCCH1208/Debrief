# Build 820 installed replacement audit

Scope: verify the local QA DMG as an installed Mac application, not only as an executable launched from a mounted disk image.

## Root cause

The existing QA gate verified the bundle, DMG checksum, read-only mount, exercise sandbox, and one launch from inside the mounted image. It did not reproduce the normal drag-to-Applications flow or prove that replacing the installed app preserves the user's database.

## Added gate

- Copy the app from the read-only DMG into an isolated `Applications` directory.
- Verify the copied bundle signature and `CFBundleVersion` before launch.
- Launch the installed copy once and require private data/database initialization.
- Record the initialized database SHA-256 and a private persistence marker.
- Replace only the installed app bundle from the same DMG, then launch it again against the same data directory.
- Require the marker and database SHA-256 to remain unchanged, permissions to remain private, and no `crash.log` to appear.
- Record both installed launches and both preservation results in the package manifest.

## Verification

- Release-focused tests: `18 passed`.
- Full suite during the Build 820 build: `520 passed`.
- App bundle: `CFBundleVersion=820`, `CFBundleShortVersionString=0.1.0`, `arm64`.
- Installed launches: `2`; installed data preserved: `true`; installed database preserved: `true`.
- Installed data directory: `0700`; database: `0600`; crash log: absent.
- DMG CRC verification, read-only mount, packaged exercise sandbox, mounted launch, installed launch, and reinstall launch: passed.
- Local QA DMG: `dist/qa/debrief-0.1.0-820-arm64-local-qa.dmg` (72,678,400 bytes).
- SHA-256: `df8264442cec21fc21539c323f82ed9ebe454a278d4b87a4c8ef94102a75c439`.

## Visual evidence

- `01-visual-baseline.png`: approved replay-trail layout retained by Build 820. This round changes packaging and installation validation only; no UI source changed.

## Remaining external gate

This is still an ad-hoc local QA package. Public distribution requires a real Developer ID Application identity, Apple notarization acceptance, stapling, and Gatekeeper verification through the existing signed release workflow.
