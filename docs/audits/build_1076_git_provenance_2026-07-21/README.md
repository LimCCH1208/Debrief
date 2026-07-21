# Build 1076 Git provenance audit

- Product source commit: `dc5f6daddd0b33d4b5b36064691c2b333cd51653`
- Build: `1076`
- QA DMG SHA-256: `7ddd07b0300e73860d3dc870040a7150d18044808c16ac7688f17ea3a70701c7`
- Installed app: `/Applications/debrief.app`

## Result

The local QA package now refuses to build when any packaged source input differs
from Git `HEAD`. Existing uncommitted audit documents and screenshots remain
outside that gate, so unrelated evidence work does not block packaging.

The packaged provenance record, repository `HEAD` at build time, and installed
bundle all reported the same source commit. The build completed with 875 tests,
the DMG verification suite, live-model recovery smoke, idle-power gate, native
crash gate, and cross-platform bundle smoke passing.

The installed Build 1076 also passed the isolated real-state audit:

- 9 Agent providers and 15 projects discovered in 0.268 seconds
- original user database unchanged
- isolated database copy unchanged
- network denied during the audit
- no native crash report or residual process

The first cross-platform verifier invocation ran under an extra Codex sandbox
and could not nest `sandbox-exec` (`exit 125`). Re-running through the already
approved verifier command executed the same bundle successfully. The mounted
DMG sandbox smoke also passed independently.

## Evidence

- `01-installed-course.png`: installed Build 1076 course state
- `build-provenance.json`: provenance copied from the installed bundle
- `real-state/report.json`: isolated real-user-state result
- `real-state/source-pre-run-state.json` and `source-post-run-state.json`:
  matching source database fingerprints
- `real-state/native-crash-gate.json`: native crash audit
