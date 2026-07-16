# Build 847 Character Teacher Removal Audit

Build 847 completes the latest product boundary: the Agent chooser remains the
homepage, teaching remains in the course flow, and the removed Mira/Rowan
character system leaves no portrait assets or runtime modules in the product.

## Verified behavior

- The packaged app still opens on the Agent chooser.
- Project routes remain unavailable until an Agent project is selected.
- Selecting Claude Code and `screen-assistant` opens the existing 23-quest
  course map without rescanning.
- No character portrait, avatar dialogue, teacher selector, or character
  celebration appears in the live flow.
- Course signals, practice, repair feedback, XP, and quest progression remain.

## Removal and regression gates

- Deleted `assets/teachers/mira.png`, `mira-cutout.png`, `rowan.png`, and
  `rowan-cutout.png` from Git.
- Source and packaged-bundle scans contain no Mira/Rowan asset, character
  celebration module, teacher profile module, or `assets/teachers` path.
- `tests/test_macos_packaging.py` prevents the character asset directory or
  removed modules from returning to the macOS bundle.
- The teaching policy test continues to reject Mira/Rowan persona instructions
  in provider-neutral prompts.

## Evidence

- `01-agent-home.jpg`: real Build 847 packaged startup.
- `02-course-map-no-character-teacher.jpg`: the same app after selecting the
  indexed Claude Code project.
- Full suite: `554 passed`.
- Package: `debrief-0.1.0-847-arm64-local-qa.dmg`.
- SHA-256:
  `3f700419afc746ee7f05174a48b1b24ecf707953c8d23c45882f1a3910ea9567`.
- QA gates: arm64 build, ad-hoc signing, CRC verification, exercise sandbox
  smoke, quest-flow smoke, two installed launches, and database preservation.

Developer ID signing and Apple notarization remain external release gates.
