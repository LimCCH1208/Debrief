# Build 1452 model recovery story lifecycle

## Failure

The exact-HEAD clean build caught a packaged product-flow regression after the
project-selection epoch change. Selecting a teaching model reopened the correct
lesson and started its controller request, but the blocking quest story never
finished presenting its continue action.

## Root cause

The model-recovery callback used a child `QTimer` that deleted itself after
dispatch. In the real product-flow event sequence this changed the Qt animation
lifecycle for the quest overlay. The overlay started, but its completion action
did not become visible.

## Fix

- Keep the project-context epoch and curriculum identity checks.
- Use Qt's native deferred single-shot callback for the modal-to-lesson handoff.
- Capture the curriculum view through a weak reference so closing the view does
  not retain it or invoke a dead owner.

## Verification

- Model-recovery product-flow smoke: 3 consecutive passes.
- Old-project deferred lesson callback test: passed.
- Full suite: `1242 passed in 64.34s`.
- Exact-HEAD clean package and installed-app gates are recorded separately once
  the package is produced.
