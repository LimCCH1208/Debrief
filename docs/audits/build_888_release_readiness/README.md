# Build 888 macOS release readiness gate

## Result

The macOS release preflight now reports every prerequisite in one run instead
of stopping at the first missing credential. The machine-readable report keeps
three boundaries separate:

- `local_build_ready`: host, architecture, tools, version, build number, and
  Git provenance needed to build and test locally.
- `signed_release_ready`: the local checks plus a clean checkout, selected and
  installed Developer ID Application identity, and authenticated Notary profile.
- `hosted_release_ready`: the signed-release checks plus a configured Git
  `origin` for the manual GitHub release workflow.

Certificate names, keychain output, and Notary responses are never copied into
the JSON report. The report contains only status, a short summary, and a repair
action. `scripts/release-mac.sh --preflight` now writes the report before it
fails closed, so independent omissions can be fixed together.

## Verification

- Focused readiness and macOS release tests: `30 passed`.
- Full repository suite: `637 passed`.
- The real-machine report says `local_build_ready: true`, while signed and
  hosted release are blocked. This checkout has unrelated uncommitted files,
  no selected or installed Developer ID Application identity, no authenticated
  Notary profile, and no Git `origin`.
- The same frozen App passed exercise sandbox, course quest, five-page product,
  live-model retry/recovery, isolated startup, strict code-signature, and arm64
  checks from `/Applications/debrief.app`.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `844b73365f42e17fa0e4be6b316951afbbf6e094306f34fa3fd696056d7f547b`.

## Evidence

- `release-readiness.json` is the real, read-only Build 888 prerequisite report.
- `qa-manifest.json`, `qa-dmg.sha256`, and both native crash reports bind this
  audit to the Build 888 QA artifact and final installation.
- `01-course-map.png` is a fresh deterministic visual regression of the
  teacherless, course-first interface. This release-only round does not claim a
  UI redesign or duplicate the already-audited animation artifacts.

Build 888 is locally reproducible and installable. It is not represented as a
publicly distributable build until the external Developer ID, Apple Notary,
clean release checkout, and hosted workflow conditions are actually satisfied.
