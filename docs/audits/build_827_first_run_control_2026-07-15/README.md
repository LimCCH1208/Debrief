# Build 827 first-run control audit

## Problem reproduced

A packaged Build 826 launch with a new data directory opened the model picker
with these values even though the learner had never chosen a provider:

- API Base: `https://www.dmxapi.com/v1`
- model: `openai/gemini-2.5-pro`
- provider: automatic detection, resolved as a custom relay

This made an unrelated third-party relay look like a debrief default and could
lead a beginner to paste a credential into an endpoint they did not select.
The old defaults also hid a second coupling: choosing a teacher could not be
saved until the model-link form happened to contain a valid API Base.

An Agent with no discovered projects explained the empty state, but drag and
drop was the only local-project intake path. Keyboard and VoiceOver users had
no equivalent command.

## Fix

- A fresh configuration now starts with an empty API Base, model and key.
- The picker states that debrief will not connect to any service by default.
- Official provider selection still fills that provider's official endpoint;
  a relay endpoint is used only after the learner enters it.
- Existing saved configuration, environment variables and Keychain secrets
  still take precedence and are not cleared.
- Teacher and presence settings can be saved while the model link is wholly
  unconfigured; partially entered model links still receive validation.
- Agent empty states now expose a focused, accessible `选择项目文件夹` command.
  It opens the native macOS folder picker and imports through the same
  controller used by drag and Agent project entries.

## Packaged first-run acceptance

Build 827 was launched with a new isolated data directory and no copied model
configuration.

1. The real local Agent scan returned 9 sources and 8 projects.
2. Gemini CLI correctly reported 0 projects.
3. Its empty state exposed `选择项目文件夹` as a native accessibility button.
4. Activating the command opened the macOS `选择要复盘的项目文件夹` dialog.
5. The model picker opened with blank API Base, key and model fields.
6. Its use command remained disabled and the page announced that no service
   would be connected by default.
7. Opening and cancelling the picker did not create `config.json`.
8. The App exited normally and no Build 827 `debrief` crash report appeared.

## Visual evidence

![Empty Agent with folder command](01-empty-agent-project-picker.jpeg)

![Disconnected first-run model picker](02-disconnected-model-picker.jpeg)

## Verification

- Focused first-run, settings, model and Agent tests: 72 passed.
- Full suite: 528 passed.
- `scripts/package-mac-qa.sh`: passed.
- arm64 build, DMG CRC, mounted launch and installed replacement: passed.
- Exercise Seatbelt smoke: passed.
- Installed launches: 2; app data and database preserved.
- App version: `0.1.0 (827)`.
- DMG: `debrief-0.1.0-827-arm64-local-qa.dmg`.
- SHA-256: `4b703b57b33a246faf7d35406d4a1f477c0befbf3276a965ea6a3e44945023fb`.

## Remaining boundary

No paid-provider request was made. Provider-specific billing, quota and live
network behavior still require a credential owner to opt in. Public
distribution still requires Developer ID signing and Apple notarization.
