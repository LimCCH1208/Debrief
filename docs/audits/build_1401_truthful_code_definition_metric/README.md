# Build 1401 Truthful Code Definition Metric

## Result

- Installed app: `/Applications/debrief.app`
- Build: `1401`
- Source commit: `8e4926563f6b75e1eb924319b4838d6c536e5ec6`
- Real project: `/Users/a1-6/Documents/debrief`
- The code evidence header now labels detected function, class, interface,
  struct, and enum declarations as code definitions.
- `main.py` now reports `15 行 · 0 个定义` instead of the misleading
  `0 个入口`.
- The preserved course context still returns to the current 14-quest route.

## Verification

- Focused code panel tests: `24 passed`
- Related UI tests: `164 passed`
- Full test suite: `1200 passed`
- Packaged full test suite: `1200 passed`
- Product and live-model flow gates: passed
- Quest motion and exercise sandbox gates: passed
- Keychain round-trip and cross-build gates: passed
- Native crash gate: passed, `0` new crash reports
- Foreground motion idle CPU: `2.448%` of one core
- Foreground motion RSS growth: `0.047 MB`
- Installed-app route: home resume -> course map -> code evidence

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1401-arm64-local-qa.dmg`
- SHA-256: `489a76e81befa4d611c398dca522763892088439438f99073e4a71eaabcf9a67`

## Screenshot

- `01-code-definition-metric.jpeg`
