# Build 900 project transition paint audit

## Scope

Build 899 could emit `QPainter` and `QWidgetEffectSourcePrivate::pixmap`
warnings while project import changed into the generated course map. The import
overlay and the destination page both owned opacity effects during the same
frame.

## Change

- Project import now owns the transition while it is visible, so the destination
  page does not add a second opacity effect.
- The transition overlay keeps its staged line motion and completion hold, but
  no longer composites the entire custom-painted widget through a graphics
  opacity effect.
- Completion uses an owned one-shot timer, which is stopped on abort and hide.

## Verification

- Full suite: `653 passed in 17.70s`.
- Packaged product-flow smoke: passed.
- Packaged live-model failure and retry smoke: passed.
- DMG: `debrief-0.1.0-900-arm64-local-qa.dmg`.
- Installed app bundle build: `900`.
- Installed import used `build/visible-live-898/project` with default motion.
- `visible-app.log` contains no `QPainter::`,
  `QWidgetEffectSourcePrivate::pixmap`, `Painter not active`, traceback, or
  error entry.
- Package and post-install native crash gates both passed for `debrief` and
  `debrief-exercise-worker`.

## Evidence

- `installed-course-map.png`: visible installed course map after import and
  transition completion.
- `visible-app.log`: installed runtime log.
- `package-manifest.json` and `package.sha256`: packaged build identity.
- `package-native-crash-gate.json` and `installed-native-crash-gate.json`:
  native crash evidence.

The QA bundle is ad-hoc signed and not notarized. Developer ID signing and
notarization remain release-channel work rather than a Build 900 regression.
