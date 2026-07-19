# Build 1002 Mac QA delivery

Build 1002 was produced from clean detached commit
`a838d0066aecceb52470779dcb51e6206aeaf32e` with a new frozen Python 3.11
environment. The resulting App was packaged as a versioned local-QA DMG,
verified from the mounted read-only image, installed into an isolated prefix,
then atomically installed at `/Applications/debrief.app`.

## Artifact

- Product version: 0.1.0
- Build: 1002
- Architecture: arm64
- Signature: ad-hoc local QA
- Notarized: no
- DMG: `dist/qa/debrief-0.1.0-1002-arm64-local-qa.dmg`
- Size: 84,289,536 bytes
- SHA-256: `0d4a56f0b247b21051bdade947947044017667353db5ed71f2241e2cea388a69`
- Previous installed App backup:
  `/tmp/debrief-build996-backup.ljuIlc/debrief.app`

## Clean build and package gates

- Complete test suite: 809 passed
- PyInstaller frozen App and exercise worker: arm64
- Deep ad-hoc signature verification: passed
- Read-only DMG verification: passed
- Mounted exercise sandbox smoke: passed
- Mounted quest-flow smoke: passed
- Mounted product-flow smoke: passed
- Deterministic model discovery, SSE generation, 503 recovery, repair exercise,
  and separate-process resume: passed
- Isolated install and reinstall preserved the database and marker: passed
- Native crash gate for `debrief` and `debrief-exercise-worker`: passed
- Foreground motion idle CPU: 4.031% of one core, below the 8% limit
- RSS peak: 290.141 MB; growth: 0 MB

## Installed Build 1002

The final `/Applications/debrief.app` reports `CFBundleVersion=1002` and passes:

- exercise sandbox smoke;
- quest-flow smoke;
- product-flow smoke;
- isolated startup with SQLite `integrity_check=ok` and 0 foreign-key
  violations;
- no residual process;
- no new native crash report.

The repeatable real-state gate then launched the installed App for 8 seconds
against an isolated copy of the current 372 MB state directory with Keychain
disabled and all network access denied by Seatbelt:

- 9 Agent providers / 11 projects discovered in 0.115 seconds;
- process exit code 0;
- copied database unchanged;
- original database unchanged;
- no residual process;
- native crash gate passed.

## Read-only audit correction

The first post-install SQLite CLI check used ordinary `mode=ro`. Because the
database uses WAL and the isolated directory carries macOS provenance metadata,
SQLite attempted shared-lock bookkeeping and returned `unable to open database
file`. The database file itself was present and readable. Reopening with
`mode=ro&immutable=1` immediately returned `integrity_check=ok` and 0 foreign-key
violations.

`audit_real_state_compatibility.py` was tightened accordingly: source-state
fingerprints now use immutable read-only connections that cannot create WAL
locking sidecars, while the writable isolated copy still uses ordinary
read-only mode so any copied WAL is included. A non-writable-directory
regression test covers this distinction. The complete current source suite,
including that post-package regression, passes 810 tests; the clean Build 1002
package gate remains the 809-test result recorded above.

## Evidence

- `delivery-summary.json`: compact machine-readable acceptance result.
- `artifacts/`: DMG manifest, checksum metadata, idle-power report, and package
  crash gate.
- `installed-smoke/`: final installed-App smoke and crash evidence.
- `real-state/`: source/copy fingerprints and bounded real-state report.

## Remaining boundary

This is an unsigned local-QA delivery, not a public distribution artifact.
Developer ID signing, Apple notarization, a GitHub-hosted release, SPDX license
selection, a paid-provider request, and the locked-screen physical pointer
walkthrough remain external acceptance boundaries.
