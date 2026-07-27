# Build 1444 runtime stability

Build 1444 removes synchronous shell repaints from primary page transitions.
The shell still queues its normal Qt update and remains visible, while repeated
navigation no longer forces Cocoa to rebuild the same backing surfaces
immediately.

## Product evidence

- Installed app: `/Applications/debrief.app`
- Build: `1444`
- Commit: `1733e06894fb4cff3c962e25bf0bbdef4968deb7`
- Architecture: native `arm64`
- Previous app retained at
  `build/app-backups/debrief-build1441-pre1444-20260728-060745.app`
- Installed quest motion screenshots: `quest-motion/`
- Representative completion frame: `quest-motion/06-settlement.png`

## Runtime comparison

- Build 1441 five-minute stress:
  1004 route transitions, 17.312 MB warm-RSS growth
- Build 1444 five-minute stress:
  1082 route transitions, 11.593 MB warm-RSS growth
- Build 1444 ten-minute realistic pacing:
  120 route transitions, -1.547 MB warm-RSS change
- Realistic workflow coverage:
  7 lesson feedback cycles, 7 learning signals, 3 worker roundtrips,
  12 teaching workers, 6 panel workers, one settings cycle, and one model
  picker cycle
- Live widgets during both Build 1444 gates: unchanged at 644
- Retained dialogs, route errors, worker errors, and residual processes: none

## Verification

- Full source suite: `1232 passed`
- Clean-build suite: `1232 passed`
- Installed quest motion gate: passed with seven distinct rendered frames
- Product flow, live model recovery, separate-process resume, spaced review,
  course refresh history, Keychain cross-build, exercise sandbox, curriculum
  recovery, DMG checksum, signature, and native crash gates: passed
- Real-state discovery: 9 providers, 15 projects, 0.849 s
- Real-state source database and curriculum cache: unchanged
- Isolated real-state copy database and curriculum cache: unchanged
- Network during real-state audit: denied
- Idle motion sample: 2.601% of one CPU core, 0 MB RSS growth over 8 s

The stress test deliberately switches pages every 250 ms to expose rendering
pressure. The realistic gate uses the product default five-second interaction
pace and is the acceptance surface for long-running memory stability.
