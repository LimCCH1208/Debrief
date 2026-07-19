# Public source release gate audit

Date: 2026-07-19

## Implemented

- Added a manually triggered `Public source release` GitHub workflow.
- The formal workflow runs the public-source audit without
  `--allow-missing-license` or `--allow-dirty`.
- The exported manifest must report `license_present: true`,
  `publish_ready: true`, a clean source snapshot, and the same source commit as
  the workflow run.
- A successful run produces a source tarball, a complete Git bundle, the audit
  report, the public-source manifest, and `SHA256SUMS`.
- Public export Git commands ignore system/global Git configuration and disable
  fsmonitor and hooks.

## Local evidence

- Public snapshot: 236 tracked public files, approximately 5.7 MB.
- Technical violations: 0.
- The strict audit exits with code 2 because `LICENSE` is intentionally still
  absent; the report remains `publish_ready: false`.
- A QA export with the explicit internal-only overrides created a clean,
  independent Git repository and a complete bundle accepted by
  `git bundle verify`.
- YAML syntax parsing, 14 focused public-source/cross-platform tests, and the
  complete 759-test suite passed.

## Remaining external gates

1. The project owner must select an SPDX source license.
2. A GitHub remote must exist and the hosted Windows, macOS, and Linux jobs must
   pass for the release commit.
3. The formal public-source workflow must then produce its first hosted artifact.

Until all three are true, the repository is technically exportable but not
claimed as publicly releasable.
