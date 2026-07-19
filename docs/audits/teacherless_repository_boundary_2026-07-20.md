# Teacherless repository boundary

The shipped product already teaches through its course, evidence, practice,
repair, and settlement flow without a virtual character teacher. This pass
aligns the current engineering repository with that product decision.

## Changes

- Removed the retired `tools/extract_teacher_portraits.py` utility.
- Removed the now-unnecessary public-source exclusion for that tool.
- Updated the multi-model teaching harness document to forbid provider-created
  teacher personas, avatar dialogue, and character portraits.
- Replaced teacher-themed model and project fixture names with neutral names.
- Added a release-boundary assertion that the retired portrait tool cannot
  return unnoticed.

Historical audit artifacts remain unchanged because they document prior builds;
they are excluded from the public-source snapshot and are not runtime assets.

## Verification

- Focused public-source, teaching-harness, and packaging tests: `19 passed`.
- Full source suite: `791 passed`.
- Public-source technical audit: `240` public files, `0` technical violations.
- The snapshot remains intentionally not publish-ready because the repository
  owner has not selected an SPDX `LICENSE`.

The current runtime references to teacher terminology are only negative policy
guards and migration cleanup for retired `teacher_id` and `teacher_presence`
configuration keys.
