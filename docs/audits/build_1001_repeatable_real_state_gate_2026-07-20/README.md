# Build 1001 repeatable real-state compatibility gate

Build 999 proved that the installed Build 996 could start against an isolated
copy of the current 372 MB user-state directory. This round converts that
manual procedure into `scripts/audit_real_state_compatibility.py` and runs the
new gate against the same current state.

## Privacy and isolation contract

- The source user-state directory must be supplied explicitly.
- The output directory must be outside the source directory.
- The source database is opened with SQLite `mode=ro`, `immutable=1`, and
  `query_only`, so the audit cannot create WAL locking sidecars beside it.
- The full state is copied to a private temporary directory before launch.
- Symlinks that resolve outside the copy fail the audit before launch.
- API key and provider token environment variables are removed.
- Keychain access is disabled for the audited process.
- `/usr/bin/sandbox-exec` denies all network access.
- The temporary copy is deleted automatically after the run.

## Current installed-App result

- Installed version: `0.1.0 (996)`
- Bounded runtime: 8 seconds
- Exit code: 0
- Agent discovery: 9 providers / 11 projects in 0.126 seconds
- Residual processes: 0
- Fatal log entries: 0
- Copied database unchanged: yes
- Source database unchanged: yes
- Native crash gate: passed for `debrief` and `debrief-exercise-worker`
- Final report: `report.json` with `passed: true`

The pre/post snapshots contain only table counts, database size, integrity and
foreign-key results, and a logical dump hash. They do not contain project names,
source code, Agent messages, credentials, or database rows.

## Verification

```bash
.venv/bin/pytest -q \
  tests/test_real_state_compatibility_audit.py \
  tests/test_macos_release.py \
  tests/test_macos_packaging.py
```

Targeted result: `44 passed`.

The complete repository suite then passed: `809 passed in 22.86s`.

The installed-App run used:

```bash
.venv/bin/python scripts/audit_real_state_compatibility.py \
  --source-data-dir "$HOME/Library/Application Support/debrief" \
  --app /Applications/debrief.app \
  --output-dir "$PWD/docs/audits/build_1001_repeatable_real_state_gate_2026-07-20" \
  --expected-build 996 \
  --run-seconds 8
```

## Clean-checkout release preflight

Commit `e27cbaa683b10605098cb960e35b61c756e66c1a` was checked again from an
independent clean detached worktree:

- Resolved build: 1001
- Native arm64 host and target: passed
- Required release commands: passed
- Clean worktree: passed
- Local build ready: yes
- Public snapshot: 242 files, 0 violations, `technical_ready: true`
- Public publish ready: no, because the project owner has not selected an SPDX
  license
- Signed/hosted release ready: no, because Developer ID, an authenticated
  notary profile, and a GitHub `origin` are not available

The machine-readable results are retained in `release-readiness.json` and
`public-source-check.json`.

## Remaining boundary

This is a repeatable local recovery and corruption gate. It does not replace a
physical pointer walkthrough, a paid-provider request, Developer ID signing and
notarization, or GitHub-hosted Windows/Linux evidence.
