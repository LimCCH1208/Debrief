# Build 1110 macOS credential upgrade audit

Date: 2026-07-21

## Root cause

Local QA builds were ad-hoc signed. Even with the same bundle identifier and an
explicit stable designated requirement, macOS bound a generic-password item to
the individual build hash. Build 1108 wrote an isolated credential, while Build
1108.1 returned `errSecAuthFailed (-25293)` when reading it. An untrusted local
self-signed certificate produced the same result, so it was not installed as a
trust root and no system trust prompt was introduced.

## Fix

- New credentials use `com.debrief.app.llm-api-key.v3`.
- `/usr/bin/security`, whose Apple-signed identity is stable across debrief
  rebuilds, performs the v3 Keychain operation.
- The raw API key is never included in process arguments. It is Base64 encoded
  in memory, sent through `security -i` standard input, decoded only after the
  Keychain read, and never logged.
- Service and account identifiers are restricted to a small safe character set.
- The existing Security.framework bridge remains read-only migration support for
  v2 and legacy slots, with authentication UI disabled.
- Old inaccessible credentials require one final in-app re-entry. Credentials
  saved after that point survive later local app replacements.

## Cross-build proof

Build 1109 and Build 1109.1 had different code hashes:

- writer: `16292505f53f2c591bc6e1186d810c7f1ea79f5d`
- reader: `547292be82aaa07eef716d5059480c7f216f5bae`

The writer stored an isolated synthetic credential. The reader recovered and
deleted it without an authorization dialog. The final Build 1110 package then
repeated the cross-build gate against Build 1109.

## Final package

- DMG: `dist/qa/debrief-0.1.0-1110-arm64-local-qa.dmg`
- SHA-256: `81cdb04041b002ca35d51228e01ec28def9c6ced9a39076a024c39b73a423231`
- Manifest: `keychain_roundtrip_gate=true`
- Manifest: `keychain_cross_build_gate=true`
- Tests: 897 passed
- Idle CPU: 2.577% of one core
- Peak RSS: 281.766 MB
- RSS growth: 0 MB
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`

## Installed-app acceptance

`/Applications/debrief.app` was replaced with Build 1110 after backing up the
previous app and user data:

- app backup: `/private/tmp/debrief-before-1110-20260721-221100.app`
- data backup: `/private/tmp/debrief-data-before-1110-20260721-221100`

The installed app reopened the real `debrief` course without regenerating it.
The saved answer remained present, and authored checkpoint roles remained
`understanding` followed by `transfer`. The UI correctly showed that the current
lesson was waiting for a model because the inaccessible legacy key was not
silently bypassed.

![Installed Build 1110 course recovery](installed-build-1110.png)
