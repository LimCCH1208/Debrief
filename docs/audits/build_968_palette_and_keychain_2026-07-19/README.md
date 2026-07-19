# Build 968 Palette and Keychain Acceptance

Build 968 is the current installed Apple Silicon QA build. It keeps the muted
mist-silver course palette from Build 966 and closes the macOS Keychain prompt
regression found during the first real installation walkthrough.

## Visual result

- `course-route-muted-accent.png` shows the accepted 1400 x 920 course route.
- The large saturated blue action surface is gone. Current progress uses the
  restrained `#91A39F` accent while graphite, muted green, and brass carry the
  larger surfaces.
- Builds 967 and 968 only change credential access. The UI source and rendered
  pixels are unchanged from the Build 966 palette acceptance image.

## Keychain result

The previous frozen app could leave `SecItemCopyMatching` running after its
1.5-second startup timeout. With an old ACL-bound item, macOS could then show a
password prompt after the learner entered a project.

Build 968 now:

- asks `SecItemCopyMatching` to skip protected items;
- disables Keychain user interaction around every read, update, add, and
  delete operation, restoring the previous process setting afterward;
- touches secure storage only when the API key itself changes, so ordinary
  project and settings saves do not rewrite credentials;
- preserves an empty local tombstone when an old inaccessible key cannot be
  deleted, preventing it from being restored on the next launch.

The installed app was launched against the real user data directory while the
Mac was locked and an old ACL-bound key existed. The Keychain call returned in
about 9 ms with status `-25293`; it did not time out, did not create a new
SecurityAgent process, and the app reached Agent discovery with 9 sources and
11 projects. A second launch through `open /Applications/debrief.app` produced
the same result and remained alive.

## Verification

- Source tests: `782 passed`.
- Frozen product, quest, exercise sandbox, local model, injected 503 recovery,
  and cross-process resume smokes: passed.
- DMG checksum and mounted-image verification: passed.
- Installed data and database preservation across three launches: passed.
- Foreground-motion idle CPU: `3.301%` of one core; RSS growth: `0 MB`.
- Package and installed crash gates: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `CFBundleVersion=968`, arm64, ad-hoc QA signature.
- DMG SHA-256: `7f8dbe1f2dc52fffe63e0da88430bde643f18f93e01712873ba1b225885d7fdf`.

The remaining distribution boundary is unchanged: a public release still
requires a stable Developer ID signature and Apple notarization. An ad-hoc QA
build deliberately fails closed when an older signature owns the Keychain
item; it never falls back to plaintext or prompts the learner.
