# Build 882 notarization evidence binding

## Result

The signed-release manifest is now schema 3. It no longer accepts a caller's
plain `Accepted` string and submission ID as proof of notarization. The writer
loads the original Apple submission report and ticket log, then fails unless:

- the submission status is `Accepted`;
- the report contains a submission ID;
- the log job ID matches that exact submission;
- the log is accepted and contains no issues;
- ticket contents cover `debrief.app`;
- the native crash report covers both shipped processes and the same build.

The manifest records SHA-256 fingerprints for both Apple evidence files and now
also records the packaged live-model flow as a release verification gate.

## Verification

- Release-focused tests: `27 passed`.
- Full repository suite: `628 passed`.
- QA packaging reran the same `628` tests.
- Missing Developer ID fails before build or artifact generation.
- Fake unaccepted submission reports and crossed report/log job IDs are rejected.
- `/Applications/debrief.app` reports Build `882` and passed normal startup,
  exercise sandbox, quest flow, product flow, and live-model relay checks.
- QA and installed-app checks found no new native crash report for either
  `debrief` or `debrief-exercise-worker`.
- QA DMG SHA-256:
  `6e31a807f69592ea2b24f6cb85a1d89b43353ea6c9a635aac17ddba1671bfaec`.

## Evidence

- `schema3-synthetic-manifest.json` demonstrates the generated schema and hashes.
- `synthetic-notary-report.json` and `synthetic-notary-log.json` are explicit
  fixtures used only to exercise the validator. They are not Apple credentials
  or proof that Build 882 was notarized.
- `qa-manifest.json`, `qa-native-crash-gate.json`, and
  `installed-native-crash-gate.json` record the actual local package checks.
- `home-visual-regression.png` confirms that this release-only change did not
  alter the current Agent-first homepage.

Real Developer ID signing and Apple notarization remain an external acceptance
step. Build 882 improves the evidence contract; it does not claim that step ran.
