# Build 909 state-bound route reveal

Date: 2026-07-17

## Product gap

The persisted quest state already changed the next lesson from `locked-risk` to
`available`, but returning from settlement only repainted the map. The learner
had to find the newly opened node without a visible cause-and-effect transition.

## Implemented behavior

- lesson settlement remains learner-controlled and visible first
- after settlement is dismissed, the map returns and scrolls the newly unlocked
  quest into view
- the route between the archived quest and the new quest opens once with a
  cyan-white signal, restrained warm-gold particles, and a clear Chinese label
- the reveal is allowed only when the backend state is no longer `locked-risk`
- restored progress, ordinary navigation, and locked quests never replay it
- reduced-motion mode resolves directly without starting an animation
- VoiceOver receives a polite announcement naming the unlocked quest
- the Agent homepage and the rest of the application shell are unchanged
- no virtual teacher, character portrait, lives, currency, or random reward was
  added

The result deliberately uses a brighter game beat inside the course route while
keeping the surrounding product language restrained.

## Verification

- focused course/gameful suite: `82 passed`
- full suite: `678 passed`
- wide route reveal renders without overlap
- narrow route reveal scrolls the new quest fully into view
- unlock animation uses one `QVariantAnimation` for `1080 ms` and no timer
- packaged quest, product, live-model recovery, relay, sandbox, reinstall, and
  DMG verification gates: passed
- native crash gate: passed for `debrief` and `debrief-exercise-worker`
- foreground-motion idle gate: `4.728%` of one core, `279.047 MB` peak RSS,
  `0 MB` RSS growth
- local QA DMG SHA-256:
  `1b4352c69f9d2df19bb8f7dffc5e6fe4e19e3f72dc0375244d88266d756c1bb7`
- installed `/Applications/debrief.app`: Build `909`, ad-hoc signature verified,
  launched with no new macOS crash report
- rollback copy: `build/install-backups/debrief-build908-pre909-20260717-154722.app`

## Evidence

- `01-route-unlock.gif`
- `02-route-unlock-mid.png`
- `03-route-unlock-narrow.png`
- `04-settlement-before-reveal.png`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`
