# Lesson IDE and paragraph question audit

This audit covers the lesson-reading changes requested on 2026-08-02.

- Fenced lesson code now renders through the existing read-only `CodeView`,
  including line numbers, syntax highlighting, and the Cursor/Codex editor palette.
- The ambiguous `复盘这一段` command is now `针对这段提问` and expands a
  question field directly below the current lesson segment.
- Existing lesson prose and course progress are unchanged.

Evidence:

- `lesson-code-and-question.png`: deterministic Qt render at 1180 x 650.
- `installed-real-course.png`: `/Applications/debrief.app` Build 1609 opened
  the existing `screen-assistant` lesson and rendered its persisted Python
  examples as IDE viewports. Focusing a lesson segment revealed
  `针对这段提问` without changing course progress.
- Targeted tests: 57 passed.
- Full suite: 1540 passed.
- Local QA package gates passed, including product flow, live-model flow,
  Keychain, exercise sandbox, idle-power, and native-crash checks.
- Installed app remained running after the real-course walkthrough; no new
  native crash report was created.
