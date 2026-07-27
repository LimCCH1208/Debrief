# Build 1347 navigation paint validation

- Source commit: `04b6d55`
- Package: `dist/qa/debrief-0.1.0-1347-arm64-local-qa.dmg`
- Test suite: `1173 passed`

## Defect

The concept-ledger transition could capture an incomplete global-navigation
frame. The page and route state were correct, but only the code-evidence and
concept-ledger commands were visibly painted during the initial fade.

## Fix

`MainWindow` now raises and refreshes the complete shell chrome immediately
after a page swap and again when the page fade finishes. The regression test
also requires the global navigation to repaint during page changes.

## Evidence

- `01-before-partial-navigation.png`: incomplete initial navigation frame
- `02-after-complete-navigation.png`: all five project routes remain visible
- `03-installed-concept-ledger.jpeg`: physical Build 1347 click-through with real user data
- Installed-bundle live model flow: passed against the real debrief project
- Cross-platform live model flow: passed
- Native crash gate: passed
- Foreground motion idle gate: 2.019% of one CPU core, 0.016 MB RSS growth

Build 1347 was atomically installed at `/Applications/debrief.app` after the
previous process exited normally. The physical course-to-concept-ledger
transition kept all five project routes visible and retained the explicit
return-to-course action.
