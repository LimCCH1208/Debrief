# Build 813 foreground app audit

## Root cause

The App bundle contains the windowed `debrief` executable and a console-mode exercise helper. PyInstaller inferred `LSBackgroundOnly=true` from the helper and applied it to the whole bundle, so macOS could treat debrief as a background application.

## Repair

- `installer/debrief.spec` explicitly sets `LSBackgroundOnly=false`.
- Local QA packaging, formal release and macOS CI reject any bundle whose resolved value is `true`.
- Missing keys remain compatible with normal foreground-app semantics.

## Verification

- Existing build 812 was rejected by the new QA gate with `bundle is marked as a background-only app`.
- Build 813 reports `CFBundleVersion=813` and `LSBackgroundOnly=false` from its real `Info.plist`.
- macOS Computer Use registered build 813 as a focused `standard window`, exposed its menu bar and normal close/minimize/full-screen controls, and reported `ai.debrief.app` as running.
- The window closed normally through its native close control.
- Full test suite: `506 passed`.
- DMG verification, packaged exercise sandbox smoke, app launch smoke and strict code-sign verification passed.
- Package: `dist/qa/debrief-0.1.0-813-arm64-local-qa.dmg`.
- SHA-256: `da31c4f8dd5bff8aae9556b9cca4a5ec5c5f2a4fecf4f1d433689591fcad84be`.

## Screenshot

`01-foreground-window.png` is the real build 813 course window captured after foreground activation.
