# Build 873 packaged course-navigation gate

## Scope

This round turns the course-first navigation contract into one frozen-App
release gate. The packaged product flow now has to exercise the same UI signal
chain a learner uses:

1. open an Agent project through its course action;
2. show the complete course map before any lesson content;
3. expose exactly one enabled next quest and keep later quests locked;
4. reject activation of a locked quest without changing the active lesson or
   starting generation;
5. open the available quest, wait for explicit story confirmation, and preserve
   the exact pending lesson through model setup;
6. open project code evidence from the generated lesson;
7. expose and activate `返回当前关卡`, restoring the same lesson widget rather
   than rebuilding it; and
8. return from the lesson to the course map through its visible map action.

The smoke uses Qt's production event loop and keyboard/button events. It does
not ship or depend on the development-only `PySide6.QtTest` module. Virtual
teachers remain removed; this gate covers course, evidence, and navigation.

## Release coverage

- Source product-flow, quest-flow, curriculum, and main-window tests cover the
  combined interaction path.
- `scripts/build-mac.sh` runs the product flow inside the newly frozen arm64
  executable.
- Local QA packaging repeats the product flow from the mounted DMG.
- The installed `/Applications/debrief.app` Build 873 passed quest flow,
  complete product navigation, and the real-model quest-loop gate.

## Visual evidence

No production styling changed in this round. macOS remained locked during final
Computer Use acceptance, so these are deterministic offscreen renders from the
Build 873 production widgets rather than claims of a live GUI walkthrough:

- [Course map with one active route and later locks](01-curriculum-segments.png)
- [Project-derived lesson and code evidence action](02-lesson-segments.png)
- [Code replay with a visible return to the active quest](08b-code-evidence-return.png)

## Verification

- Focused packaged navigation tests: 63 passed.
- Full suite: 616 passed.
- Frozen-App product-flow gate: passed.
- Mounted-DMG product-flow gate: passed.
- Installed-App quest, product, and real-model gates: passed.
- Strict installed-App code-signature verification: passed.
- QA DMG: `dist/qa/debrief-0.1.0-873-arm64-local-qa.dmg`.
- SHA-256: `d02a3ac951d3ee241608c513c200382696e13b5cb3f1622ef896f4c0528ece07`.
- Final live GUI click-through: not run because the Mac was locked.
