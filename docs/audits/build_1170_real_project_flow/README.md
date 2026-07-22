# Build 1170 real-project acceptance

Build 1170 was installed at `/Applications/debrief.app` and exercised against
the real debrief repository through the production `--import` path. The audit
used isolated application data and did not modify the project.

## Result

- 551 replayable project files (5,408,738 bytes) fingerprinted before and after.
- 1,846 code concepts imported into an integrity-checked SQLite database.
- 14 local course lessons persisted with 14 matching learning-node states.
- 36 course references resolved to existing source files and valid line numbers.
- Import completed in 2.187 seconds; restart validation completed in 4.189 seconds.
- Restart preserved the active project path, curriculum, and learning-node state.
- No application error or critical log entries were recorded.
- The project fingerprint remained `d86e141edf335eea680c5921115f123cda279e11e72ba6de966d5810c611991a`.

The installed-state compatibility audit also passed against the existing local
debrief data: 9 providers and 14 projects were discovered, the source and copied
databases remained unchanged, no native crash was produced, and no child process
was left running.

## Release gates

- Full test suite: 951 passed during packaging; 952 passed after the audit-contract fix.
- Package source matched Git HEAD before the build.
- Product-flow, curriculum-cache, live-model, exercise-sandbox, idle-power, and
  native-crash gates passed.
- Idle foreground motion used 2.364% of one CPU core with 0 MB RSS growth during
  the eight-second sample.
- Local QA artifact: `debrief-0.1.0-1170-arm64-local-qa.dmg`.
- SHA-256: `e29b15b0b3fed27ecaabf161749bd9d489082ef670aedb13e2cad8ea1568a345`.

The captured course screen uses the retained graphite, warm-white, and muted
gray-green visual language. It does not contain the discarded saturated-blue
course treatment.
