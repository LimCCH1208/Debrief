# Build 1071 Model Recovery Audit

- App: `/Applications/debrief.app`
- Version: `0.1.0 (1071)`
- Result: passed

## Automated Gates

- Full test suite: 864 passed
- Product flow smoke: passed
- Quest flow smoke: passed
- Exercise sandbox smoke: passed
- Live relay and model flow smoke: passed
- Separate-process curriculum resume: passed
- Native crash gate: passed
- Idle foreground animation: 2 active timers, 2.69% of one CPU core
- Idle memory growth: 0 MB

## Installed-App Recovery

The installed app was driven through Codex project memory into the real
debrief course without entering or exposing the user's API key.

- Existing provider retained: DeepSeek official
- Existing model retained: `deepseek-v4-pro`
- Existing API Base retained: `https://api.deepseek.com/v1`
- Existing remote-data consent retained: yes
- Existing course map retained: yes
- Saved learner answer retained: yes
- Course-local model recovery button opened the picker: yes
- App remained responsive and exited cleanly: yes

The recovery page now states that the local QA build may only retain a newly
entered key for the current session. The QA package manifest also reports
`keychain_identity_stable: false` instead of claiming cross-build persistence.

Visual evidence:

- `installed-course-waiting-model.jpeg`
- `installed-model-recovery.jpeg`

QA package:
`dist/qa/debrief-0.1.0-1071-arm64-local-qa.dmg`.
