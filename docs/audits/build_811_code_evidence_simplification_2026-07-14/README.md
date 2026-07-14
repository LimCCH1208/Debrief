# build 811 code evidence simplification

## Result

- The first viewport keeps only the code replay and current-line review surfaces.
- Practice and related concepts are full-width chapters below the primary workspace.
- The two compact tool commands scroll directly to those chapters and return to the code surface when selected again.
- The project context ribbon is reduced to one 46 px status line with no ambient animation timer.

## Visual evidence

- `01-code-evidence-default.png`: primary code and replay workspace.
- `02-practice-section.png`: full-width practice chapter.
- `03-concepts-section.png`: full-width concept chapter.

## Verification

- `500 passed` with `.venv/bin/python -m pytest tests -q`.
- build 811 produced as an arm64 ad-hoc signed application bundle.
- QA DMG mount, checksum verification, exercise sandbox smoke, and offscreen packaged-app startup passed.
- DMG: `dist/qa/debrief-0.1.0-811-arm64-local-qa.dmg`.
- SHA-256: `d4a062ec66f657a03f7794998060935b778b2c1efec4689084bbcd0fd266c3c1`.

## Residual note

The prior macOS accessibility crash was not reproduced by the build 810 full-tree probes; the process remained alive, but the external full-tree capture timed out. Build 811 is therefore backed by unit, render, package, mount, sandbox, and startup evidence, while another packaged accessibility walkthrough remains a release gate before public distribution.
