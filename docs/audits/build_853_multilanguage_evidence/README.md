# Build 853 multi-language evidence acceptance

Date: 2026-07-16

## Scope

This round replaced Python-only project indexing with a Git-aware, multi-language
evidence path and verified it against the real `quant-New-project-2` Codex
workspace. It also removed retired virtual-teacher configuration keys.

## Product behavior

- Repository roots follow `git ls-files --cached --others --exclude-standard`,
  so tracked work under `.codex-temp/crypto-factor-lab` remains visible while
  ignored work copies do not enter debrief.
- Dependency and generated directories such as `vendor`, `node_modules`,
  `.system_generated`, build output, virtual environments, and caches are pruned.
- Code Evidence now reads Python, JavaScript, TypeScript, shell, Go, Rust, Java,
  Swift, C/C++, and the other supported project languages with filename-aware
  Pygments highlighting.
- Large repositories keep all code files browsable, while the learning ledger is
  bounded to 800 distinct concepts and five representative evidence locations per
  concept. Existing learning status follows the concept when its representative
  file changes.
- `teacher_id` and `teacher_presence` are removed when an older configuration is
  loaded.

## Verification

- Full suite: `570 passed`.
- Packaged smoke: 9 Agent sources / 8 projects, exercise sandbox passed, quest
  flow passed, mounted-DMG launch passed, copied-install launch and second launch
  passed.
- Finder-like empty `PATH`: Git resolved to `/usr/bin/git`; real Agent discovery
  completed in 0.244 seconds.
- Real installed Build 853 import: 3423 project files completed in about 45
  seconds and exited normally after the 70-second smoke window.
- Real database before rescan: 8469 concept evidence rows, including 6995 stale
  `vendor` rows.
- Real database after rescan: 800 distinct concepts / 1521 representative
  evidence rows; `vendor` and four ignored historical work-copy families all
  returned zero rows; SQLite `integrity_check` returned `ok`.
- Real `config.json`: no retired teacher keys remain.

Build 851 and Build 852 were rejected during installed acceptance because a GUI
launch did not inherit the terminal `PATH`; Git lookup failed and Agent discovery
fell back to a slow filesystem walk. Build 853 adds explicit macOS and Homebrew
Git fallbacks and is the accepted package for this round.

## Artifact

- QA DMG: `dist/qa/debrief-0.1.0-853-arm64-local-qa.dmg`
- SHA-256: `cd39a1803d1534abfa1123dcb27f63c52a7b4a6ee41de4e6162b48bab4c15842`
- Screenshot: `code-evidence-real-quant.png`

The Mac locked before the final visible click-through, so the Build 853 image was
rendered offscreen from the real database and project rather than captured through
Computer Use. Build 850 remains the latest visible desktop click-through; Build
853 still needs the equivalent unlocked-screen click pass before a signed public
release.
