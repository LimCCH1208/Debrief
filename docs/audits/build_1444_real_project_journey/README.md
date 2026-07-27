# Build 1444 real project journey

This audit runs the installed Build 1444 against the real debrief repository,
using the product's complete Agent-to-course journey and the native macOS
Keychain. Model responses come from the deterministic loopback QA relay, so no
project data leaves the Mac.

## Real project

- Installed app: `/Applications/debrief.app`
- Build: `1444`
- Project: `/Users/a1-6/Documents/debrief`
- Project files indexed: 565
- Concepts indexed: 1845
- Generated course lessons: 5
- Lessons with real code evidence: 5
- Runtime verification attempts: 2
- Source fingerprint after the journey: unchanged
- Database integrity after restart: passed

## Learning journey

- All five lessons completed
- Course XP: 255
- Spaced-review XP after restart: 265
- Wrong-answer repair and replacement exercise: passed
- Runtime evidence included in adaptive repair: passed
- Same-process and separate-process course recovery: passed
- Native Keychain recovery across window and process restart: passed
- Project switch isolation and original project progress restoration: passed
- Course refresh history and archived answer detail: passed
- Background prefetch state and failed-prefetch suppression: passed

## Model and privacy

- Model discovery and custom compatible endpoint: passed
- Official provider protocol matrix: passed
- 503, 429, timeout, authentication, and partial-stream recovery: passed
- Request metadata rows: 53
- Raw prompt, source, history, API key, and answer content in the archived
  request log: none
- Synthetic source and Agent-history secrets reached the relay unredacted: no
- QA Keychain credential remaining after cleanup: no

## Evidence

- Complete journey state: `journey.json`
- Backend and source-integrity state: `backend-journey.json`
- Content-free request metadata: `requests.jsonl`
- Representative installed-App captures: `screenshots/`
- Build manifest and checksum: `qa-manifest.json`

The retained screenshots cover model selection, official-provider routing,
Agent empty state, real project entry, course map, teaching, validation,
adaptive repair, code replay, project switching, course settlement, results
handoff, spaced review, and archived learning history.
