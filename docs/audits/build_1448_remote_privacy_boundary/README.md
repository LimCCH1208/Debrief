# Build 1448 remote privacy boundary

Date: 2026-07-28

## Scope

- Block model catalog discovery until the user confirms the current endpoint.
- Explain that discovery sends the API Key to that endpoint.
- Redact model output before parse-failure excerpts enter local logs.
- Preserve the unredacted in-memory response used by the existing repair flow.

## Verification

- Focused privacy, model picker, project index, and lesson tests: `70 passed`.
- Live model discovery, official protocol, relay, course, and grading smoke:
  `7 passed`.
- Full source suite: `1235 passed in 64.27s`.
- `git diff --check`: passed.
- Wide and 760 px source renders were visually inspected for wrapping and overlap.

## Evidence

- `model-picker-wide.png`
- `model-picker-narrow.png`

This round verifies source behavior and deterministic UI rendering. It does not
claim a new signed or installed application build.
