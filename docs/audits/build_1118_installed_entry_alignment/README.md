# Build 1118 installed entry alignment audit

## Installed real-project acceptance

- Installed `/Applications/debrief.app` reports build `1118`.
- The existing user database was preserved byte-for-byte during replacement:
  `c5e534193c58fdd901ad6aa481005fb779096c13d2e47884d3b9ccd88187232d`.
- The installed app reopened the existing `hermes-agent-src` project and its
  13-stage course route.
- The first quest now names `hermes_cli/main.py` and presents the internal
  `entry_point` concept as `项目启动入口`.
- The previous false pairing with `acp_adapter/server.py` no longer appears in
  the first-quest story beat.

## Model recovery behavior

The older local QA keychain slot cannot be read by this build. The installed
model picker keeps the provider, endpoint, selected model, course map, and
current lesson position, then asks for one final API-key entry. It also states
the exact outbound endpoint, project-data scope, and automatic secret
redaction boundary before model use is enabled.

No real API key is recorded in this audit.

## Package gates

- Full source suite: `902 passed`.
- macOS packaging, sandbox, quest flow, product flow, live-model interruption,
  separate-process resume, data preservation, idle power, and native crash
  gates passed.
- Foreground animated idle budget: `2.536%` of one core, `0.016 MB` RSS growth.
- DMG SHA-256:
  `166b44f1b1b20e36ee7e75b9f05a061ca3a767ae1ee6e9714f56319a5577d9c0`.

## Evidence

- `hermes-entry-installed.jpeg`
- `model-recovery-installed.jpeg`
- `package-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
