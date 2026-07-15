# Build 828 model setup and course resume audit

Date: 2026-07-15

## Scope

Verify the first-run recovery path in the real packaged Mac application:

1. Open a project with no configured model.
2. Enter an OpenAI-compatible relay owned by the learner.
3. Discover an available model from `/v1/models`.
4. Save the selected route.
5. Resume the interrupted curriculum request automatically.

No user credential, project prompt, or paid model was used. The relay was bound
to `127.0.0.1` and returned deterministic QA data.

## Isolation

- App copy: `/tmp/debrief-828-course-resume-v1.app`
- Bundle id: `ai.debrief.app.qa828course`
- Data: `/tmp/debrief-828-course-resume-data-v1`
- Keychain service override: `com.debrief.app.qa828-course-key`
- Relay: `http://127.0.0.1:18792/v1`

The production Keychain service and the user's existing debrief data were not
used.

## Packaged walkthrough

1. Build 828 launched with an empty isolated data directory.
2. Codex discovery exposed the real local `debrief` project.
3. `开始当前项目课程` indexed 163 Python files and preserved the project as
   project id 1.
4. The course page stopped at `复盘路线中断` and offered `选择复盘模型`.
5. The model picker accepted the loopback API Base and QA key.
6. Live discovery returned one OpenAI-compatible model,
   `openai/debrief-qa-teacher`.
7. `使用这个模型` closed the dialog and resumed the pending skeleton worker.
8. The app rendered five ordered quests across four parts without another
   click or restart.
9. The app exited normally. The process disappeared and the macOS unified log
   contained no crash, abort, or fatal event for `debrief` during the audit.

## Evidence

- `01-relay-model-discovered.jpeg`: live model catalog after `/v1/models`.
- `02-course-resumed.jpeg`: automatically resumed five-quest course map.
- Relay log contained exactly one model discovery and one streamed completion
  in the first-run path.
- Saved `config.json` contained provider, route, endpoint, and generation
  parameters, but no API key.
- `curriculum/curriculum_1.json` contained five lessons.
- Isolated data directory permissions were `0700`; config and SQLite were
  `0600`.

## Automated verification

- Targeted protocol, model picker, and secret-store tests: 14 passed.
- Full test suite: 531 passed.
- `scripts/package-mac-qa.sh`: passed.
- App: `0.1.0 (828)`, arm64, ad-hoc signed.
- DMG: `debrief-0.1.0-828-arm64-local-qa.dmg`.
- SHA-256: `562ce0afafff9cd38a58d097172910490d94aad34ec79c6600ad2a1385f6dbf7`.

## Remaining boundary

The ad-hoc isolated app did not recover the QA API key after a second launch on
this machine. The course cache, provider, model, and endpoint did persist, and
the key was never written to `config.json`. This does not invalidate the
first-run model-selection and automatic-resume result, but durable Keychain
recovery remains unverified until a normally signed build can access a usable
login Keychain entry.
