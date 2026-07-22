# Build 1146 course clarity acceptance

- Installed bundle: `/Applications/debrief.app`
- Bundle version: `1146`
- Visual direction: the restored black/graphite two-column course layout remains unchanged.
- Removed visible internal jargon from the course flow, including `REPLAY ROUTE`, `LEARNING SIGNAL`, `MEM`, `RTE`, `NEXT MISSION`, `DAILY SIGNAL`, and `SIGNAL FIELD`.
- Replaced opaque metadata such as `P2 · 8 MIN · 3 EVIDENCE` with direct labels such as `第 2 部分 · 8 分钟 · 3 处证据`.
- Lesson state codes remain in the internal state model and accessibility path but are no longer rendered beside the Chinese status.
- Focused UI tests: 80 passed.
- Full source and packaging tests: 925 passed.
- Installed `--product-flow-smoke`: passed.
- Package gates: credential store, cross-build Keychain identity, exercise sandbox, quest flow, live-model recovery, idle power, and native crash gates passed.
- QA DMG SHA-256: `8da3a36a9c9429aa8935654e3fa57a881e55cbaac99560ff3757db619ecfcacb`
- Screenshot: `01-installed-course-clarity.jpeg`
