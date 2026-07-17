# Build 906 idle-power acceptance

Date: 2026-07-17

Platform: Apple Silicon macOS

Artifact: `debrief-0.1.0-906-arm64-local-qa.dmg`

## Result

Build 906 passes the installed-app idle-power gate while keeping the Agent-entry motion active.

| Check | Result | Gate |
| --- | ---: | ---: |
| Active visual timers | 3 | at least 1 |
| CPU, one core | 3.478% | at most 8% |
| Peak RSS | 278.5 MB | at most 380 MB |
| RSS growth | 0 MB | at most 24 MB |
| Native crash reports | 0 | 0 |

The same bundle also measured 6.872% CPU and 275.922 MB RSS in a separate foreground-motion run. Before this change, the default Agent-entry scene used about 25.3% of one core on this Mac.

## Change

- Refresh only visible Agent cards instead of repainting the full discovery page.
- Stop ambient motion when the page is hidden, another scene is open, reduced motion is enabled, or the app is in the background.
- Preserve the perceived drift rate while moving the ambient refresh interval to 800 ms.
- Run the installed release binary against an isolated data directory so the gate cannot read user credentials or mutate real project state.
- Make CPU, memory growth, active motion, clean exit, and native crash checks part of local QA packaging.

## Product gates exercised

- mounted-DMG integrity and ad-hoc signature verification
- exercise sandbox and quest-flow smoke tests
- project import, course route, checkpoint repair, and model-outage recovery
- reinstall with user-data and database preservation
- installed-app idle-power budget and native macOS crash-report gate

The DMG remains a local QA artifact. Public distribution still requires a Developer ID signature and Apple notarization.
