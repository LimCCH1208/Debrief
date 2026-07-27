# Build 1403 Pathlib Exercise

## Result

- Installed app: `/Applications/debrief.app`
- Build: `1403`
- Source commit: `8a4b04af128e207f0a52fc74fbe4815f34de412f`
- Audit-gate commit: `8f328a860b11922464bb00dd994f5434d6b04170`
- Real project: `/Users/a1-6/Documents/debrief`
- The current course can teach `pathlib.Path` and let the learner verify
  lexical path operations in the isolated exercise sandbox.
- `Path("main.py").suffix` now completes with stdout `.py`.
- Filesystem access remains blocked before execution. The installed worker
  rejects `Path("secret.txt").read_text()` with exit code `126`.
- The blocked receipt now names a restricted capability instead of incorrectly
  describing a standard-library import as a forbidden keyword.

## Verification

- Focused exercise tests: `32 passed`
- Related teaching and exercise tests: `84 passed`
- Full test suite: `1201 passed`
- Packaged full test suite: `1201 passed`
- Installed frozen worker with macOS Seatbelt:
  - lexical `pathlib.Path` operation: exit `0`, stdout `.py`
  - filesystem read: exit `126`, `文件操作 read_text`
- Product and live-model flow gates: passed
- Quest motion and exercise sandbox gates: passed
- Keychain round-trip and cross-build gates: passed
- Native crash gate: passed, `0` new crash reports
- Foreground motion idle CPU: `2.049%` of one core
- Foreground motion RSS growth: `0.0 MB`
- Installed Build 1403 real-project flow:
  - imported `591` replayable files from the debrief repository
  - persisted `14` lessons and `36` source-evidence references
  - database integrity: `ok`
  - separate-process restart preserved all `14` learning-node rows
  - source fingerprint unchanged and application error log count `0`
- The real-project audit now opens a closed WAL database with an encoded,
  immutable read-only URI. It refuses a pending WAL or rollback journal rather
  than silently auditing stale database pages.
- Real-project audit and delivery regression tests: `39 passed`
- Installed Build 1403 real-state compatibility:
  - discovered `9` Agent providers and `15` projects in `0.17s`
  - source database and curriculum cache remained unchanged
  - isolated copy database data and curriculum cache remained unchanged
  - Seatbelt denied network access
  - `10s` run left no residual process and no native crash report

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1403-arm64-local-qa.dmg`
- SHA-256: `0c89320b0141faebbe42635b21f0fda859bba45ef4d6655fc5d074ee9bbfa01d`

## Screenshot

- `01-pathlib-exercise-passed.png`
- `real-project-flow/real-project-course.png`
- `real-project-flow/report.json`
- `real-state-compatibility/report.json`
- `real-state-compatibility/native-crash-gate.json`
- The desktop was locked during final capture, so this screenshot is a
  deterministic offscreen render of the production exercise component using
  the real sandbox result. The installed frozen worker was verified separately
  with the same code and macOS Seatbelt profile.
- The real-project screenshot was captured from the installed frozen app in an
  isolated data directory after importing the actual repository. It is not a
  component mock.
