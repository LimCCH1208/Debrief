# Build 1388 - macOS Keychain v4 upgrade

## Problem

The installed app repeatedly received `errSecAuthFailed (-25293)` while reading
the saved model credential. The provider, endpoint, selected model, consent, and
course state survived each replacement, but an older generic-password item could
remain bound to a previous ad-hoc app identity.

Build 1110 moved Keychain operations behind Apple's stable
`/usr/bin/security` identity, but it reused the existing v3 service name. When a
v3 item had already been created by the old native app identity, a noninteractive
`-U` update could still be rejected. The promise that one final re-entry would
survive later builds was therefore not guaranteed for that historical state.

## Change

- New model credentials use `com.debrief.app.llm-api-key.v4`.
- A readable v3 credential is migrated first through the stable
  `/usr/bin/security` backend.
- v2 and the original service remain noninteractive, read-only migration
  sources.
- An inaccessible v3 item can report the truthful recovery state without
  blocking a user-entered credential from being written to v4.
- The raw API key remains absent from command arguments, logs, config files, and
  audit output.

## Durable gate

The packaged cross-build gate now proves both paths:

1. Build 1386 writes a synthetic credential and Build 1388 reads and deletes it
   from the same isolated service.
2. Build 1386 writes a second synthetic credential to an isolated previous
   slot.
3. Build 1388 migrates it to a distinct current slot, reads the migrated value,
   and deletes both slots.

The same gate was rerun after installation using the retained Build 1386 app and
`/Applications/debrief.app`. See `cross-build-migration.txt`.

## Installed-state truth

The user's historical credential remains inaccessible to the current process;
Build 1388 does not weaken Keychain security or fabricate a recovered secret.
The installed model page preserves DeepSeek V4 Pro, the official endpoint,
consent, and the current course, and asks for one final API Key re-entry. That
new value now lands in the fresh v4 slot and is covered by the cross-build gate.

See `01-installed-key-recovery.jpeg`.

## Verification

- Credential/config/package/release tests: `83 passed`.
- Full suite: `1196 passed`.
- Isolated source-level v3-to-v4 Keychain migration: passed.
- Packaged and post-install cross-build migration: passed.
- DMG checksum, mounted launch, install/restart, data preservation, exercise
  sandbox, quest flow, real-model recovery, product flow, and cross-platform
  model flow: passed.
- Package and post-install native crash gates: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Foreground-motion idle gate: `2.508%` of one CPU core; RSS growth `0.047 MB`.
- Installed app: `/Applications/debrief.app`, Build `1388`.
- Packaged source commit:
  `fbbd45c6a65a63c4542acc301290dfe76f6c8e7b`.
