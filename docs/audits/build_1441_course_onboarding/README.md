# Build 1441 course onboarding

Build 1441 keeps the real course route visible while the first-run guide points
to one control. The guide remains blocking and keyboard accessible, but no
longer turns the rest of the product into an almost-black field.

## Product evidence

- Installed app: `/Applications/debrief.app`
- Build: `1441`
- Architecture: native `arm64`
- Real project import: 563 files, 1425 Agent traces, 3 sources
- Agent discovery on isolated real state: 9 providers, 15 projects, 0.674 s
- First-run screenshot: `01-installed-real-project-onboarding.png`
- Daily route screenshot: `02-installed-real-project-route.png`

## Verification

- Full source suite: `1231 passed`
- Clean-build suite: `1231 passed`
- Onboarding and render regression suite: `13 passed`
- Product flow, live model recovery, quest flow, curriculum recovery,
  Keychain cross-build, exercise sandbox, checksum, signature, and native crash
  gates: passed
- Real-state source database and curriculum cache: unchanged
- Isolated real-state copy: unchanged
- Network during real-state audit: denied
- Residual debrief processes: none
- Idle motion sample: 3.466% of one CPU core, 0.016 MB RSS growth over 8.4 s

The prior installed Build 1437 is retained at
`build/app-backups/debrief-build1437-pre1441-20260728-051645.app`.
