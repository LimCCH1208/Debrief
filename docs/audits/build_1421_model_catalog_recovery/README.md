# Build 1421 model catalog recovery

## Scope

- Installed bundle: `/Applications/debrief.app`
- Bundle build: `1421`
- Product commit packaged in the bundle: `2b00871`
- QA harness commit: `79576f7`
- Project used for the installed flow: `/Users/a1-6/Documents/debrief`

## Verified

- The loopback model catalog returned HTTP 503 twice before succeeding.
- The installed model picker retried within its shared deadline and rendered
  `openai/debrief-qa-learning`.
- The official Gemini protocol catalog also rendered its available model.
- The real-project journey completed all five lessons and retained 255 course XP.
- Spaced review raised total XP to 265 and survived a separate process restart.
- Agent entry, project switching, code replay, adaptive repair, model-key
  recovery, rate-limit recovery, timeout recovery, and course refresh history
  all passed in the same installed flow.
- The installed bundle signature remained valid and no debrief process remained
  after the audit.

## Evidence

- `requests.jsonl`: two `catalog_transient` GET failures followed by successful
  catalog requests, plus the model-generation recovery matrix.
- `journey.json`: visible UI, course completion, mastery, XP, and restart gates.
- `backend-journey.json`: real-project source, privacy, sandbox, and persistence
  gates.
- `screenshots/00-model-picker-ready.png`: recovered relay catalog.
- `screenshots/00-official-provider-ready.png`: official provider catalog.
- `screenshots/13-course-complete-celebration.png`: full-course completion.
- `screenshots/18-process-restarted-reviewed-course.png`: reviewed course after
  a separate process restart.
