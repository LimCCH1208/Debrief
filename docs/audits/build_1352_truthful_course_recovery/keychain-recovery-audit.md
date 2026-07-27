# Build 1352 Keychain recovery audit

Date: 2026-07-27

## Scope

Determine whether the user's previously configured model credential can be
restored automatically without printing the secret, opening a macOS
authorization dialog, or weakening secure storage.

## Evidence

- `config.json` preserves the DeepSeek provider, model route, API base, consent
  scope, current project, and current view. It contains no plaintext API key.
- Metadata-only `security find-generic-password` checks found no readable item
  for the current v3 service, the previous v2 service, or the original service.
- The same three services returned `errSecItemNotFound` (`-25300`) when queried
  through the current source backends outside the packaged app.
- The installed app receives `errSecAuthFailed` (`-25293`) while probing the
  legacy native service. This is consistent with an older item whose ACL is
  bound to a previous ad-hoc application identity; it does not expose a secret
  that the current build can migrate silently.
- Build 1352's package gate already passed an isolated synthetic credential
  write, cross-process read, and delete using the upgrade-safe v3 service.
- Re-running that gate from the restricted automation shell returned
  `-60008` ("Unable to obtain authorization"). That result is a sandbox
  boundary, not evidence that the installed GUI cannot save a user-entered key.

No command in this audit printed a credential or sent a network request.

## Decision

Do not trigger a Keychain permission prompt and do not add a plaintext fallback.
The current one-time re-entry path is the only safe recovery for this historical
credential state. Once the user saves the key again, the v3 slot is designed to
survive later local app rebuilds without repeating the migration.

The product must continue to preserve the course route and explain that only the
credential needs re-entry. It must not claim that an answer or generated lesson
was recovered when the corresponding cache is absent.
