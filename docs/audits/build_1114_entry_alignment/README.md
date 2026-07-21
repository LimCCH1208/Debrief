# Build 1114 entry alignment audit

## Real-user finding

The installed Build 1113 imported the local Hermes project successfully, but its
first lesson was titled `从 Python 项目入口读懂执行顺序` while the evidence pointed
at an unrelated `_send_usage_update` function in `acp_adapter/server.py`. For a
beginner, the lesson title, target concept, and evidence did not describe the
same execution path.

Hermes declares its CLI entry in `pyproject.toml` as
`hermes = "hermes_cli.main:main"`. The real module guard is at
`hermes_cli/main.py:10931`.

## Fix

- Reuse declared and conventional entry-file discovery when building a local
  curriculum.
- Prefer the entry file's `main` concept instead of the first arbitrary indexed
  concept.
- Create a truthful `entry_point` reference when the concept index omits a large
  entry file.
- Avoid calling an arbitrary source file a project entry when no entry can be
  established.
- Present `entry_point` to learners as `项目启动入口`.

## Verification

- Focused curriculum, project scanner, and gameful-learning tests passed.
- Full repository suite: `902 passed`.
- Read-only rebuild against local Hermes project `project_id=14` resolved the
  first lesson to `hermes_cli/main.py:10931`.
- Deterministic UI capture:
  `hermes-entry-alignment.png`.

Packaging is deferred while the already-running installed Build 1113 process
holds `/Applications/debrief.app`; no elevated termination or permission prompt
was used.
