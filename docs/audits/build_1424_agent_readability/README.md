# Build 1424 Agent readability

## Scope

- Installed bundle: `/Applications/debrief.app`
- Bundle build: `1424`
- Product commit packaged in the bundle: `418b009`
- Real project: `/Users/a1-6/Documents/debrief`

## Verified

- Agent source metadata and queue text render one size larger without changing
  card dimensions.
- Project route signatures, labels, scores, and route receipt render one size
  larger without overlap.
- Disabled non-project navigation remains visibly disabled but no longer
  disappears into the black field.
- The installed model picker recovered after two injected catalog HTTP 503
  responses.
- The installed real-project flow completed all five lessons, retained 255
  course XP, completed spaced review, and survived separate process restarts.
- Model-key, rate-limit, timeout, Agent entry, project switch, code replay,
  adaptive repair, and course refresh recovery gates all passed.
- No debrief process remained after the audit.

## Evidence

- `screenshots/00a-agent-empty-state.png`: disabled navigation readability.
- `screenshots/00b-agent-project-entry.png`: selected Agent project route.
- `screenshots/13-course-complete-celebration.png`: full-course completion.
- `screenshots/18-process-restarted-reviewed-course.png`: reviewed course after
  a separate process restart.
- `requests.jsonl`: two model catalog 503 failures followed by successful model
  discovery, plus the model-generation recovery matrix.
- `journey.json`: visible UI, completion, XP, mastery, and restart gates.
- `backend-journey.json`: real-project source, privacy, sandbox, and persistence
  gates.
