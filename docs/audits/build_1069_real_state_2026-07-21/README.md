# Build 1069 Real-State Compatibility Audit

- App: `/Applications/debrief.app`
- Version: `0.1.0 (1069)`
- Source commit: `2aaba56`
- Result: passed

The automated audit copied the current local debrief data into an isolated
directory, launched the installed app with outbound network access denied,
and compared the source and copied databases before and after the run.

## Results

- Automated tests: 863 passed
- Agent providers discovered: 9
- Projects discovered: 14
- Discovery time: 0.205 seconds
- Source database unchanged: yes
- Copied database unchanged: yes
- Native crash gate: passed
- Residual processes: none
- Process exit code: 0
- Idle foreground animation: 2 active timers, 2.128% of one CPU core
- Idle memory growth: 0 MB

## Curriculum Cache Recovery

The installed app then opened the real debrief project course to exercise the
new cache repair path. Before the launch, the cache contained five lesson
details. Four unstarted details failed the current teaching quality contract
and were removed for on-demand regeneration. `lesson_01` was preserved because
it contains a learner answer.

- Detail keys before: `lesson_01` through `lesson_05`
- Detail keys after: `lesson_01`
- Saved learner answer preserved byte-for-byte: yes
- Installed app remained responsive: yes
- Residual process after quit: none

Visual evidence: `installed-course-recovery.png`.

## Code Evidence Responsiveness

The installed app was then driven through the real Codex project-memory route
into the debrief course and Code Evidence page. The page and its large concept
index stayed interactive without a native crash or accessibility timeout.

- Code Evidence click: 0.214 seconds
- Code Evidence accessibility state: 1.493 seconds
- Related concepts: 850 concepts, 2,596 evidence locations
- Related concepts accessibility state: 1.521 seconds
- App remained responsive: yes

Visual evidence: `installed-code-evidence-responsive.jpeg`.

The local QA DMG is
`dist/qa/debrief-0.1.0-1069-arm64-local-qa.dmg`.
