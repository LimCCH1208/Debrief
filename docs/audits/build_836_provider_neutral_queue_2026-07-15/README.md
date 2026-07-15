# Build 836 provider-neutral live queue

Date: 2026-07-15

## Defect

The curriculum generation queue received the selected model from real backend
progress events, but its visible header was hard-coded as `LIVE / DEEPSEEK`.
Claude, Gemini, OpenAI, and relay requests therefore showed the wrong provider.

## Change

- Renamed the component from a DeepSeek-specific queue to a live model queue.
- The visible header now uses the model attached to each backend progress event.
- Official Claude, Gemini, OpenAI, DeepSeek, and custom relay model names use the
  same display path.
- Character counts reserve their own width and remain readable on darker fields.
- Route endpoints moved into a safe text margin so the first and last Chinese
  labels are not clipped.

## Verification

- `540 passed` in the package build test run.
- Regression coverage verifies Claude, Gemini, OpenAI relay, and DeepSeek labels.
- Build `0.1.0 (836)` passed app build, signature verification, DMG mount,
  exercise-worker smoke, installed-copy launch, reinstall, and persisted-data
  checks.
- DMG SHA-256:
  `605b2ef6e1291bc854d3f58a0efde2309bdd4bb5f0783391443c3b6aa5b2c76f`.

## Visual artifacts

- `claude-official.png`
- `relay-custom.png`
