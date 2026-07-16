# Build 866 Agent startup audit

## Problem reproduced

Build 865 twice needed about 133 seconds before the installed app published its
Agent list:

- 23:03:18 -> 23:05:31: 133.1 seconds
- 23:25:09 -> 23:27:22: 133.4 seconds

The window remained alive, but startup discovery was blocked in local file I/O.
Quitting during the delay could also leave `AgentScanWorker` beyond its shutdown
deadline.

## Root cause

Three startup operations were too broad for macOS File Provider paths:

1. Claude/Cursor encoded-path decoding enumerated every child of broad parents
   such as `~/Documents` to preserve hyphenated folder names.
2. Trace-backed project discovery recursively checked each project tree for code.
3. A missing project-index cache opened project manifests and README files while
   the Agent list was still loading.

An unavailable provider-backed directory or file could block one of these calls
for the system I/O timeout even though the relevant Agent traces were local.

## Fix

- Encoded paths now probe only token-derived candidates and never list a parent
  directory.
- Startup discovery trusts direct `cwd`, workspace and session evidence, then
  checks only fixed shallow project markers. Full content validation remains in
  the explicit import/replay flow.
- Cold startup indexes are path-only placeholders. Existing detailed indexes are
  preserved; new projects can be enriched after the learner enters them.
- Agent discovery and index preparation complete in `AgentScanWorker`; the GUI
  only renders the prepared result.
- The worker starts after the shell is fully constructed, while overview motion
  waits for scan results. This avoids both repaint starvation and constructor-time
  Qt thread races.

## Installed acceptance

The final `/Applications/debrief.app` Build 866 was launched with the real project
index cache temporarily removed, without changing the Hermes or Agent traces.

- LaunchServices start to visible Agent handoff: 1.251 seconds.
- Worker discovery: 0.163 seconds.
- Startup index preparation: 0.000 seconds.
- Result: 9 Agent sources and 8 projects.
- Gemini CLI, Cursor and VSCode remained visible with explicit zero-project states.
- The App exited normally after capture.
- Both real SQLite databases returned `quick_check: ok`.
- The original project index cache was restored after acceptance.
- No new `debrief` crash report was created; the only report remains the earlier
  2026-07-16 13:04:56 reproduction.

## Visual evidence

![Build 866 cold-start Agent list](01-cold-start-agent-list.jpeg)

## Verification

- Focused startup, discovery, scanner and shell tests: 83 passed.
- Full suite: 607 passed.
- Cold source worker with empty index cache: 0.809 seconds total, 9 sources / 8 projects.
- `scripts/package-mac-qa.sh`: passed.
- Mounted DMG exercise sandbox, quest flow and five-route product flow: passed.
- Installed replacement and second-launch data/database persistence: passed.
- App version: `0.1.0 (866)`.
- DMG: `debrief-0.1.0-866-arm64-local-qa.dmg`.
- SHA-256: `bccb10666c273bce75b07106bc81420a24017942b08aa672629f0b6fafc9f0ab`.

## Remaining boundary

The local QA DMG remains ad-hoc signed and not notarized. Public distribution
still requires a Developer ID identity and Apple notarization credentials.
