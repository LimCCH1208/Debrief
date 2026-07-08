# debrief UI-Backend Support Matrix

Date: 2026-07-07

Question: the UI now has a more cinematic future-lab layer. Does the backend
actually support those product promises, or are they only visual?

## Executive Answer

The core product surfaces are backed by real application logic: agent discovery,
project import, concept extraction, Claude Code history ingestion, project
memory indexes, curriculum generation, lesson detail generation, inline review,
exercise grading, practice execution records, cross-project knowledge state,
calendar replay, daily summaries, settings, and onboarding state.

Not every new visual element should have a backend counterpart. Pixel labels,
DNA-like paths, planet/orbit motion, cold-white button material, hover depth,
and page-transition motion are intentionally presentation-layer signals. Their
contract is reduced-motion compliance, stable layout, and clear state mapping,
not new database tables.

The main backend gaps are not "missing APIs for animation." They are product
evidence gaps:

- Project memory index is richer now, but still primarily stored in a JSON cache
  rather than normalized into SQLite.
- Knowledge tree v3 has fields for classification, coordinates, prerequisites,
  review due dates, and XP, but there is no full automatic classification and
  spaced-review scheduling pipeline yet.
- Award-grade proof still lacks real learning-outcome telemetry: before/after
  recall, retention, review cadence, and cognitive-load evidence.
- Some UI state is driven by worker lifecycle and local widget state, but not
  yet by a unified event/provenance ledger.

## Support Matrix

| UI surface | User-facing promise | Backend / behavior support already present | Status | Gap / next backend slice |
| --- | --- | --- | --- | --- |
| Agent entry / project memory source | Find projects from AI coding tools and enter a replayable project route. | `agent_discovery.discover_all()` scans dedicated sources for Hermes, Claude Code, Cursor, VSCode, and Codex, then uses profile-driven generic trace discovery for Qoder, ZCode, OpenClaw, Trae, Windsurf, Continue, Cline, Roo Code, Aider, Copilot, Kiro, Tabnine, and configured future tools. `AgentDiscoveryView.set_agents()` renders the discovered projects. `ImportController.on_agent_project_selected()` imports real folders. | Real support | Generic trace parsing is conservative and local-file based. Add explicit source confidence and failure reason storage if we need stronger auditability. |
| Project memory index | Let users recognize a project by title, purpose, details, cues, and tech stack instead of folder name. | `project_namer.build_local_project_index()` reads README and project metadata. `summarize_project_index()` upgrades the index with LLM JSON. `project_tagline_cache.json` stores schema v2 entries. `AgentDiscoveryView.apply_taglines()` refreshes the UI. | Real support | Move project index from JSON-only cache into SQLite or a synced `project_memory_index` table so import, search, and UI can share one durable source. |
| Project import / handoff overlay | Dropping or selecting a project should scan it, extract concepts, ingest agent history, then move into curriculum. | `ImportWorker` validates project files, extracts concepts, parses Claude Code sessions, and writes `project`, `concept`, and `agent_history`. `ProjectTransitionOverlay` mirrors that lifecycle visually. | Real support | Overlay is driven by import lifecycle but does not persist step-level provenance. Add an import event ledger if support/debug history matters. |
| Knowledge debt banner / repair ribbon | Show what the user probably does not understand yet. | `DebtWorker` calls `knowledge_debt.generate_summary()`, then `DB.set_debt_summary()` persists it on `project`. `RepairContextRibbon` and `DebtInsightBanner` display the generated summary. | Real support | Store prompt/model/version metadata with the debt summary if we want reproducible review evidence. |
| Curriculum path | Turn the imported project into an AI-guided learning route. | `CurriculumController.show_curriculum()` loads cache or starts `CurriculumSkeletonWorker`; `curriculum_planner` persists `curriculum_<project_id>.json`; regenerate clears cache and starts a new worker. | Real support | Curriculum cache is file-based. A DB-backed curriculum table would make cross-device/search/history stronger, but is not required for current Mac client. |
| Lesson detail / code evidence | Open a lesson, explain the relevant code, and jump to real code lines. | `LessonDetailWorker` generates lesson content and code refs. `CurriculumView` emits `code_ref_clicked`; `on_curriculum_code_ref()` opens `CodePanel` at the real file/line. | Real support | Code refs depend on LLM output quality. Add source-validation scoring if we want to flag weak or missing code evidence. |
| Inline paragraph review | Ask a follow-up under a specific lesson paragraph without leaving the lesson. | `CurriculumView.inline_review_submitted` routes to `CurriculumController.on_inline_review_submitted()`, then `ChatController.send_inline_review()` streams through `StreamWorker`. | Real support | Inline replies are streamed to UI but not persisted as structured lesson annotations yet. |
| Code-bound review composer | Bind a user question to selected code and past agent history, then form a replayable teaching review rather than a generic chat. | `ChatController.on_line_focused()` records `LineContext`; `send_to_llm()` gathers code slice, prior messages, Claude history snippets, and user profile; DB writes `session` and `message`. | Real support | Add explicit "AI development trace used" citations if users need to inspect which history snippets shaped the answer. |
| Practice sandbox | Let users run small Python checks safely and keep evidence of attempts. | `ExercisePanel` runs code in an isolated Python process with safety checks and timeout; `MainWindow._on_exercise_finished()` writes `exercise_attempt`. | Real support | Sandbox is intentionally minimal. Add per-exercise linkage if attempts should attach to a lesson exercise id, not only session. |
| Exercise grading and retry | Grade answers and keep generating similar practice when the user is wrong or partial. | `GradeWorker` calls `curriculum_planner.grade_exercise()`; correct answers update cross-project knowledge. Wrong/partial answers trigger `ExerciseRetryWorker` and append new exercises to curriculum cache. | Real support | Retry count is per controller session. Persist retry history if long-term spaced practice depends on it. |
| Knowledge tree / Concept DNA | Show concepts, domains, mastery, source projects, and repair focus as a concept repair map. | `DB.migrate_user_knowledge_v3()` adds domain, subdomain, parent, mastery level, XP, review due date, prerequisites, and coordinates. `KnowledgeTreeView.load_data()` reads `get_user_knowledge_for_tree()`. | Partial real support | The viewer is real, but automatic classification, graph coordinates, XP persistence, and due-review scheduling are only partly wired. This is the biggest backend follow-up. |
| Calendar replay | Show learning activity by day and generate a daily debrief. | `DB.list_active_days()`, `get_messages_for_day()`, `get_daily_summary()`, and `upsert_daily_summary()` support `CalendarPanel` and `DaySummaryDialog`. `DailySummaryWorker` generates the summary. | Real support | Daily summaries should store prompt/model/version and source message ids for stronger audit trails. |
| Settings / model routing | Let users configure model route and API settings on Mac. | `ConfigManager` merges env and `config.json`, coerces values, saves updates, and notifies subscribers. `MainWindow` updates `LLMRouter` on config changes. | Real support | Add connection test history if users need diagnostics beyond current UI status. |
| Onboarding and reduced motion | First-run guidance and motion should respect user preference. | Onboarding has persisted seen state. Most motion-heavy widgets call `theme.reduce_motion_enabled()` and tests cover reduced-motion behavior across shells, chat, calendar, exercise, knowledge tree, and onboarding. | Real support | Reduced motion is env/config based. Native macOS accessibility preference integration would be a polish slice. |
| Future-lab motion, pixel labels, orbit/DNA visuals | Make product state feel precise, advanced, and memorable. | Implemented in Qt paint events, timers, hover/focus states, and widget-level state. Many widgets disable timers under reduced motion. | Presentation only by design | Do not invent backend for decoration. Bind motion only to real process states: importing, generating, selected concept, active replay, running sandbox. |

## Backend Follow-Up Priority

1. Project index persistence: add a SQLite-backed project memory index table or
   project-index columns, sync the v2 cache into it, and make AgentDiscoveryView
   read DB first when available.
2. Concept graph pipeline: classify concepts into domain/subdomain/parent,
   compute stable coordinates, and write prerequisites through the existing v3
   DB methods.
3. Review scheduling: write `last_practiced_at`, `next_review_due_at`, and XP
   updates from lesson completion, exercise grading, and retry outcomes.
4. Provenance ledger: record import steps, LLM prompt version/model, generated
   summary source ids, and history snippets used by chat answers.
5. Learning-outcome proof: capture before/after concept recall and retention
   metrics so the award package can prove the UI is not only beautiful but also
   measurably useful.

## Design Rule From This Audit

Backend should support learning truth, not visual noise.

If a UI element claims the user has progressed, understood, reviewed, imported,
generated, or validated something, it needs data behind it. If it is only a
focus cue, transition, atmosphere, or material treatment, it should stay in UI
code, remain cheap, and obey reduced-motion behavior.

## Verification

Audit evidence was read from:

- `src/debrief/data/db.py`
- `src/debrief/data/schema.sql`
- `src/debrief/data/config_store.py`
- `src/debrief/engine/project_namer.py`
- `src/debrief/engine/agent_discovery.py`
- `src/debrief/engine/curriculum_planner.py`
- `src/debrief/engine/daily_summary.py`
- `src/debrief/engine/knowledge_debt.py`
- `src/debrief/engine/mastery_ladder.py`
- `src/debrief/app/import_controller.py`
- `src/debrief/app/curriculum_controller.py`
- `src/debrief/app/chat_controller.py`
- `src/debrief/app/workers.py`
- `src/debrief/ui/main_window.py`
- `src/debrief/ui/agent_discovery_view.py`
- `src/debrief/ui/knowledge_tree_view.py`
- `src/debrief/ui/calendar_panel.py`
- `src/debrief/ui/exercise_panel.py`

Commands run:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/pytest tests/test_project_namer.py tests/test_agent_discovery_view.py tests/test_curriculum_view.py tests/test_knowledge_tree_view.py tests/test_calendar_panel.py tests/test_settings_dialog.py tests/test_exercise_panel.py tests/test_inline_review_widget.py tests/test_main_window_shell.py
```

Result: 53 passed.

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/pytest
```

Result: 166 passed.
