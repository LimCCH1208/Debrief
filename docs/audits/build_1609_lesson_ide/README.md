# Lesson IDE and paragraph question audit

This audit covers the lesson-reading changes requested on 2026-08-02.

- Fenced lesson code now renders through the existing read-only `CodeView`,
  including line numbers, syntax highlighting, and the Cursor/Codex editor palette.
- The ambiguous `复盘这一段` command is now `针对这段提问` and expands a
  question field directly below the current lesson segment.
- Existing lesson prose and course progress are unchanged.

Evidence:

- `lesson-code-and-question.png`: deterministic Qt render at 1180 x 650.
- Targeted tests: 57 passed.
- Full suite: 1540 passed.
