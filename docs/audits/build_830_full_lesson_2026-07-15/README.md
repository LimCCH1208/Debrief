# Build 830 external-model lesson walkthrough

Date: 2026-07-15

## Scope

Prove that the external-model flow continues past model discovery and a course
skeleton into a complete beginner lesson in the packaged Mac application:

`model setup -> project import -> five-lesson map -> lesson content -> two
exercises -> teacher feedback -> XP -> archive -> next lesson unlock`

## Isolation

- App: `/tmp/debrief-830-course-v1.app`
- Bundle id: `ai.debrief.app.qa830course`
- Data: `/tmp/debrief-830-course-data-v1`
- Keychain service: `com.debrief.app.qa830-course-key`
- Keychain account: `build-830`
- Relay: `http://127.0.0.1:18794/v1`
- Model route: `openai/debrief-qa-teacher`

The relay was loopback-only and deterministic. No user credential, production
data directory, or paid model request was used.

## Real packaged walkthrough

1. The model picker read the relay's `/v1/models` catalog and saved the selected
   OpenAI-compatible route.
2. The Codex project entry imported the real `quant-New-project-2` workspace and
   generated a five-lesson course map.
3. The first lesson opened as a complete beginner lesson with a theatre analogy,
   three progressive examples, common mistakes, a summary, and two exercises.
4. The exact-state exercise was answered correctly and awarded 10 XP.
5. The multiple-choice exercise selected B, was graded correctly, and awarded
   another 10 XP.
6. Archiving the lesson awarded 30 XP. The total became 50 XP, lesson 1 changed
   to `archived`, and lesson 2 changed from locked to `observing`.
7. Mira's contextual next-step message appeared in the course header.
8. After quitting and reopening the packaged app, the 50 XP total, archived
   lesson, unlocked second lesson, selected model, and masked Keychain credential
   were restored. The isolated QA credential was then cleared through the model
   picker.

## Persistence evidence

The curriculum cache records:

- `lesson_01.status = completed`
- two `correct` exercise grades and their learner answers
- `lesson_02` detail available for the next step

SQLite records exactly three meaningful, deduplicated learning events:

| Event | XP |
| --- | ---: |
| `exercise_correct` for `lesson_01#0` | 10 |
| `exercise_correct` for `lesson_01#1` | 10 |
| `lesson_completed` for `lesson_01` | 30 |

`learning_node_state` records `lesson_01 = archived` and
`lesson_02 = observing`. The packaged process exited normally and produced no
new crash report.

The deterministic relay deliberately returns the same Part 1 lesson for every
prefetch request. The production quality gate accepted lessons 1 and 2 and
rejected the inappropriate Part 2/3 prefetches because section 4 was missing;
those background rejections were contained and did not affect the verified
first-lesson flow.

## Screenshots

- `01-full-lesson-restored-after-relaunch.jpeg`: complete lesson content restored
  from cache after reopening the packaged app.
- `02-first-lesson-complete-next-unlocked.jpeg`: lesson 1 archived, lesson 2
  active, Mira's message visible, and 50 XP persisted in the status floor.

## Verification

- Focused relay and lesson-quality tests: 13 passed.
- Full test suite: 532 passed.
- `scripts/package-mac-qa.sh`: passed.
- App: `0.1.0 (830)`, arm64, ad-hoc signed.
- DMG: `debrief-0.1.0-830-arm64-local-qa.dmg`.
- SHA-256: `2682f0a8604bd7f11e3376d06549e5743da55152a082545bb36a183fe42c9b06`.

## Remaining boundary

The packaged, protocol-level external-model lesson journey is verified. Formal
distribution still requires a Developer ID signature, Apple notarization, and
one end-to-end request using a user-owned official or relay credential.
