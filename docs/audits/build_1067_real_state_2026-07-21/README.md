# Build 1067 Real-State Compatibility Audit

- App: `/Applications/debrief.app`
- Version: `0.1.0 (1067)`
- Source commit: `08652151`
- Result: passed

The audit copied the current local debrief data into an isolated directory,
launched the installed app with outbound network access denied, and compared
the source and copied databases before and after the run.

## Results

- Agent providers discovered: 9
- Projects discovered: 14
- Discovery time: 0.172 seconds
- Source database unchanged: yes
- Copied database unchanged: yes
- Native crash gate: passed
- Residual processes: none
- Process exit code: 0

The local QA DMG is
`dist/qa/debrief-0.1.0-1067-arm64-local-qa.dmg`.
