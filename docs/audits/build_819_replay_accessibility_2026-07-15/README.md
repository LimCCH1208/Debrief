# Build 819 replay accessibility audit

Scope: close the native accessibility gap in the replay calendar without changing the approved visual layout.

## Root cause

The heatmap exposed the calendar as one page-level accessible object. Active dates could be opened with a mouse, but assistive technology and keyboard users could not discover, focus, or activate each replay day independently. Dates that contained only a saved summary were also treated as empty.

## Fixed

- Exposed every active replay date as a native, focusable Qt button in chronological order.
- Added date, evidence count, replay segment count, summary state, and activation guidance to the accessible text.
- Added keyboard activation with Space or Enter and a restrained one-pixel focus indicator.
- Kept the default buttons visually transparent so the existing heatmap composition remains unchanged.
- Treated evidence, replay segments, or a saved summary as replay activity, so summary-only dates remain visible and openable.

## Verification

- Calendar-focused tests: `18 passed`.
- Full suite: `520 passed`.
- Native accessibility query returned chronological button children with focusable Button roles and complete descriptions.
- A 365-active-day stress run produced 365 native accessibility children in 143.52 ms, used 0.47 MB peak traced memory, and created no timers.
- App bundle: `CFBundleVersion=819`, `CFBundleShortVersionString=0.1.0`, `arm64`.
- DMG CRC verification, read-only mount, packaged exercise sandbox, application launch smoke, and private data permissions: passed.
- Local QA DMG: `dist/qa/debrief-0.1.0-819-arm64-local-qa.dmg`.
- SHA-256: `f24b42e15d508746a991d1dd0487589d9e653f34b101efc106d97b0036a6eb0f`.

## Visual evidence

- `01-replay-trail.png`: Build 819 replay trail with the approved layout preserved.

## Remaining manual gate

VoiceOver's spoken order and rotor grouping still require a manual pass in an authorized interactive macOS session. Automated verification covers the native accessibility tree, focus order, descriptions, and activation behavior, but does not claim that final manual acceptance.
