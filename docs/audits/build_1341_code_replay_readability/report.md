# Build 1341 code replay validation

- Source commit: `99f283e` (`Preserve active code replay context`)
- Installed app: `/Applications/debrief.app`
- QA image: `dist/qa/debrief-0.1.0-1341-arm64-local-qa.dmg`

## Changes validated

- Functional text in the code replay panel is one step larger while compact
  pixel labels remain secondary.
- Cancelling model setup keeps the selected code line and shows a retryable
  interruption state.
- Switching from code evidence to the course map and back preserves an active
  replay context instead of replacing it with the current quest evidence.

## Evidence

`01-code-replay-context-preserved.jpeg` shows `main.py:5` still selected after:

1. Starting a replay for line 5.
2. Cancelling the model picker.
3. Opening the course map.
4. Returning through the code evidence navigation item.

## Gates

- Full source suite: `1173 passed`
- Related code replay suite: `120 passed`
- Live model recovery and product flow smoke tests: passed
- Packaged cross-platform live model flow: passed
- Native crash gate: passed
- Foreground motion idle: `2.003%` of one core
- RSS growth: `0.016 MB`
