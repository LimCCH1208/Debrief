# Build 1013 repeatable public-source QA

Build 1013 turns the internal public-source QA snapshot into a repeatable,
single-command delivery instead of a manually assembled artifact set. It was
built from main-repository commit
`a9f2a6453ec434a040288e5cbf583058a756741c` with:

```bash
python scripts/build_public_source_qa.py a9f2a64
```

This is an internal technical QA delivery. The project owner has not selected
an SPDX license, so every report remains `publish_ready: false`; no artifact is
represented as a public release.

## Reproducible boundary

The builder now performs the complete chain from a detached clean worktree:

- audits the public subset and rejects policy violations or dirty public files;
- exports an independent committed Git repository;
- installs the frozen Python 3.11 dependency graph inside that export;
- runs the complete test suite;
- builds the PyInstaller desktop app and exercise worker;
- runs the frozen credential-store startup, exercise sandbox, quest, product,
  deterministic model, 503 recovery, repair, and restart/resume flows;
- creates and starts a restored host-platform unsigned QA archive;
- creates a Git bundle and source tar;
- clones the bundle into a second directory and runs `git fsck --full`;
- writes a portable checksum file and atomically publishes the artifact set.

Global Git configuration, fsmonitor, and hooks are disabled for every Git
operation in this chain.

## Verification

- source commit: `a9f2a6453ec434a040288e5cbf583058a756741c`;
- exported repository commit: `fc381096c393775615fefca925114b305ca411f7`;
- public subset: 244 files included, 1,142 internal files excluded;
- source policy violations: 0;
- complete suite inside exported repository: 814 passed;
- host: macOS arm64;
- restored app symlinks: 123;
- host QA archive: 84,154,794 bytes;
- host QA SHA-256:
  `9ba4021748b2018c64da65d8cbb9cf475af9e5787dc4572a4c25c08c26c0376c`;
- final directory contains nine top-level files and no nested temporary
  directory;
- all eight entries in `SHA256SUMS` passed after final publication.

The final internal delivery is at `dist/public-source-qa/build-1013/` and
contains the host QA archive, source bundle, source tar, source manifest,
policy report, delivery report, and checksums.

## Defect found during acceptance

The first end-to-end run produced Build 1012 and passed tests, package startup,
bundle restore, and checksums. Final-directory inspection then found that its
temporary `host-qa/` directory had also been copied beside the already copied
QA zip, wasting roughly 84 MB. Commit `a9f2a64` moved that temporary directory
outside artifact staging and added a regression assertion. Build 1013 was
rebuilt from that commit and no longer contains the duplicate directory.

## Remaining external boundary

Public distribution still requires an owner-selected SPDX license and a real
GitHub remote. Windows and Linux source, packaging, sandbox implementations,
and hosted workflows are present, but native rejection probes and artifacts
still require GitHub-hosted Windows and Ubuntu runners. Developer ID signing,
Apple notarization, and a metered official model request remain separate
credential-bound release checks.
