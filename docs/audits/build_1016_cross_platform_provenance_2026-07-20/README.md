# Build 1016 cross-platform bundle provenance

Build 1016 closes a release-integrity gap in the public-source QA path. The
hosted Windows, macOS, and Linux package matrix previously had no authoritative
build/source input, so PyInstaller could fall back to build `1` and produce an
archive that could not be tied to the internal product commit.

## Contract

- `installer/debrief.spec` derives the build and commits from explicit release
  variables or `PUBLIC_SOURCE_MANIFEST.json`, then bundles
  `debrief-build-provenance.json` into the frozen product.
- `verify-cross-platform-bundle.py` rejects a missing, malformed, mismatched, or
  conflicting provenance record.
- `package_cross_platform_qa.py` copies the verified version, build, source
  commit, public-repository commit, and delivery kind into the archive report.
- A macOS `.app` may expose the resource once under `Contents/Resources` and
  again through the PyInstaller `Contents/Frameworks` symlink. Identical
  resolved records are accepted; conflicting records are rejected.

## Real-build finding

The first clean attempt, Build 1015, reached the frozen-product verifier and
then failed because the verifier counted the legitimate macOS resource symlink
as a second independent record. Commit `7f5c8f2` fixed the reader to compare the
resolved JSON contents instead of counting paths. Dedicated tests cover both
the valid mirrored layout and a conflicting-record failure.

## Build 1016 evidence

- Internal source commit: `7f5c8f2b0e1feb171dd9511eddd7f6582958cf16`.
- Exported public repository commit:
  `a52b8645b2f6a7d8652a438c6a0d015ada319d15`.
- Public snapshot: 244 files; 1,146 internal files excluded; zero policy
  violations.
- Independent exported-repository suite: 817 tests passed.
- Frozen product: macOS arm64, version `0.1.0`, build `1016`.
- Restorable QA archive: 84,156,339 bytes, SHA-256
  `072b4c41ae18ca6576e12d59d69df856d1aa2318b6759f9a382ba041d12ad52a`.
- Archive startup restoration, full product flow, dependency freeze, source
  policy, Git bundle clone, and `git fsck --full` all passed.
- The delivery-level `SHA256SUMS` file verifies every top-level artifact.

The generated delivery is under `dist/public-source-qa/build-1016/`. Machine
evidence is copied next to this note in `delivery-report.json`,
`host-qa-report.json`, `public-source-report.json`, and
`PUBLIC_SOURCE_MANIFEST.json`.

## Remaining external boundaries

Build 1016 is technically restorable but is intentionally not described as a
public release. The owner still needs to select an SPDX license and configure a
GitHub remote before hosted Windows/Linux/macOS evidence can exist. Developer
ID signing, Apple notarization, and a metered real-provider request still need
their respective credentials. The installed Mac app remains Build 1010; its
locked-screen physical-pointer walkthrough is also still outstanding.
