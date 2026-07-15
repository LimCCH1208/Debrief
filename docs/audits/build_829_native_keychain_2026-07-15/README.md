# Build 829 native Keychain relaunch audit

Date: 2026-07-15

## Scope

Close the persistence gap found after Build 828: a learner's API key must remain
available after quitting and reopening the packaged Mac application, without
writing the key to `config.json` or exposing it in a child-process argument.

## Change

`MacKeychainSecretStore` now calls Apple's Security Framework directly through
the generic-password `SecItem` API:

- `SecItemCopyMatching` reads the secret.
- `SecItemUpdate` updates an existing item.
- `SecItemAdd` creates a missing item.
- `SecItemDelete` clears an item.

The previous `/usr/bin/security` subprocess path was removed. A failed native
write still keeps the key only in the current process and never falls back to a
plaintext file.

## Isolation

- App: `/tmp/debrief-829-keychain-v1.app`
- Bundle id: `ai.debrief.app.qa829keychain`
- Data: `/tmp/debrief-829-keychain-data-v1`
- Keychain service: `com.debrief.app.qa829-keychain-key`
- Keychain account: `build-829`
- Relay: `http://127.0.0.1:18793/v1`

The user's production debrief service and data directory were not used.

## Real packaged walkthrough

1. Build 829 launched with an empty isolated data directory.
2. The model picker discovered `openai/debrief-qa-teacher` through the
   loopback `/v1/models` endpoint.
3. Saving the selection wrote provider, model, endpoint, and generation
   parameters to `config.json`; the API key was absent.
4. The app exited normally and was launched again from the same bundle.
5. The second startup did not emit the router's `api_key 为空` warning.
6. The model picker restored the relay endpoint, model route, and a populated
   masked API Key field.
7. The QA key was cleared through the model picker after the screenshot; the
   native delete completed without a Keychain warning.

## Evidence

- `01-key-restored-after-relaunch.jpeg`: second-launch model picker with the
  restored masked key, endpoint, and model route.
- The second-start log begins at `10:20:12` and contains no empty-key or
  Keychain warning.
- The isolated `config.json` remains mode `0600` and contains no `api_key`.
- The relay request log contains only the expected `/v1/models` discovery.

## Verification

- Full test suite: 531 passed.
- `scripts/package-mac-qa.sh`: passed.
- App: `0.1.0 (829)`, arm64, ad-hoc signed.
- DMG: `debrief-0.1.0-829-arm64-local-qa.dmg`.
- SHA-256: `5983d12a05dd7e1b513aa44e645fde1ee39a75927183b035ca05024b6d0b728b`.

## Remaining boundary

The full local persistence behavior is verified. Formal distribution still
requires a Developer ID signature, Apple notarization, and one real-provider
request with a user-owned credential.
