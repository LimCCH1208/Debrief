# Build 1083 concept readability audit

## Scope

This round increases the concept ledger's information hierarchy without changing its interaction model. Domain, subdomain, concept, route, and focus-lens text are one step larger; rows and the inspector are taller so the larger type does not clip. Narrow windows intentionally show fewer rows and keep scrolling instead of compressing text.

## Source and package

- Source commit: `e3c7a4eeff77f0559d97e3753a114c0659af879b`
- Installed build: `1083`
- QA DMG SHA-256: `b3f2bdd76f83fff78301f0e12c89a483fa162827bfb832ea2274a44c054e4946`
- Full package suite: `876 passed`
- Focused knowledge-tree and shell suite: `74 passed`

## Real app evidence

- `01-installed-concept-ledger.jpeg`: installed `/Applications/debrief.app` using the user's existing local state.
- `02-offscreen-concept-wide.png`: deterministic wide scene.
- `03-offscreen-concept-narrow.png`: deterministic narrow scene and scrolling layout.
- `real-state/report.json`: 9 providers and 15 projects discovered; source and copied databases unchanged; no crash or residual process.

## Runtime gates

- Native crash gate: passed for `debrief` and `debrief-exercise-worker`.
- Foreground-motion idle gate: 2.91% of one CPU core, 296.922 MB peak RSS, 0 MB RSS growth.
- Seatbelt audit denied network access and preserved both the original and copied database.
- Cross-platform bundle smoke: first cold run exceeded the 30-second startup timeout; the immediate second run passed on the same bundle and verified build `1083` plus the source commit above. This cold-start variance remains visible as a delivery risk rather than being treated as a clean first-pass result.

