# Build 987 Database Foreign-Key Gate

The current database layer already enabled a two-second busy timeout, WAL
journaling, a process-local reentrant lock, and migration recovery. The earlier
review claim that SQLite WAL was missing is therefore stale.

The schema did declare project relationships, but each SQLite connection left
`PRAGMA foreign_keys` disabled. That made the declarations inert and allowed a
session, learning event, quest run, or learning-node state to reference a
project that did not exist.

## Fix

- Every `DB` connection enables `PRAGMA foreign_keys = ON` before schema work.
- A regression test confirms WAL, the busy timeout, and foreign-key enforcement
  are all active together.
- A write referencing an unknown project now fails immediately with
  `sqlite3.IntegrityError`.
- Learning-state and progress tests now create real projects instead of relying
  on orphan numeric IDs.

## Verification

- Focused database and learning-state tests: `23 passed`.
- Focused progress, state, and migration tests: `20 passed`.
- Full source suite: `801 passed`.
- Read-only `PRAGMA foreign_key_check` against the current macOS user database:
  `0` violations.

This is a data-integrity change only. It does not alter the UI, and no new UI
screenshot is required for this build.
