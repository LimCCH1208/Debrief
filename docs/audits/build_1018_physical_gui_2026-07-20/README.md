# Build 1018 physical GUI acceptance

Date: 2026-07-20

## Scope

This is a physical pointer and accessibility-tree walkthrough of the installed
`/Applications/debrief.app`. The installed bundle is version `0.1.0`, build
`1017`, sourced from repository commit
`7b1590543fc4d1e70e73eede47b7ac2649d8e8e2`.

The audit sequence is numbered 1018 because it is the next repository evidence
checkpoint; it does not claim that the installed bundle was rebuilt.

## Result

- Opened Codex and confirmed five discovered project memories.
- Opened the current debrief project and entered its generated course route.
- Entered the first quest and reached the stable lesson state.
- Opened and dismissed the model picker without a key, consent, or network call.
- Opened code evidence, concept ledger, and replay trail from the bottom route.
- The installed app stayed alive throughout the walkthrough.
- No new debrief or Python diagnostic report appeared during the acceptance window.

## Course palette check

The high-saturation blue field in the earlier 2026-07-19 screenshot is not
present in the installed build used here. The course route now uses a muted
graphite, grey-green, warm-grey, and restrained amber hierarchy:

- the route background no longer reads as a blue flood;
- the primary action is a dark outlined control instead of a solid electric-blue block;
- color distinguishes progress and state without competing with the lesson title;
- an automated scan of `02-course-map.png`, excluding the macOS title bar, found
  zero strongly saturated blue pixels.

Relevant verification:

```text
58 passed in 5.36s
```

Command:

```bash
.venv/bin/python -m pytest tests/test_curriculum_view.py tests/test_theme_accessibility.py -q
```

## Screenshots

1. `01-codex-project-list.png` - Codex project-memory list.
2. `02-course-map.png` - current muted course-route palette.
3. `03-quest-entry.png` - first-quest transition.
4. `04-quest-entry-stable.png` - stable lesson state awaiting a model.
5. `05-model-picker.png` - external-model configuration surface.
6. `06-code-evidence.png` - real project code evidence.
7. `07-concept-ledger.png` - project concept ledger.
8. `08-replay-trail.png` - honest empty replay-trail state.

## Remaining release boundaries

This walkthrough closes the previously missing unlocked-Mac physical GUI gate.
Public Git hosting, a repository license, Developer ID signing/notarization, and
a real user-supplied model credential remain separate release boundaries.
