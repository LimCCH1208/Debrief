# debrief Accessibility Proof

Date: 2026-07-06

Scope: Mac desktop UI, dark appearance, zero-base AI developer learning flow.

## Evidence Summary

Contrast:

- Automated tests: `tests/test_theme_accessibility.py`, `tests/test_settings_dialog.py`, and component-specific UI tests.
- Verified foreground contrast tokens: `FG`, `FG_DIM`, `ACCENT`, and primary action color.
- Palette guard: support and debt-map colors stay muted for long-session dark UI comfort.

Reduced Motion:

- Automated tests: `tests/test_theme_accessibility.py`, `tests/test_settings_dialog.py`, `tests/test_project_intake_signal.py`, `tests/test_app_navigation_rail.py`, `tests/test_home_widget.py`, `tests/test_main_window_shell.py`, `tests/test_thinking_indicator.py`, and component-specific UI tests.
- Runtime flags: `DEBRIEF_REDUCE_MOTION` and `QT_ACCESSIBILITY_REDUCE_MOTION`.
- Components respecting reduced motion: `DebtMapWidget` spatial repair pulses, debt insight banner signal, agent discovery memory-intake trace, project-intake drag signal, AI generation stage rail, curriculum project handoff rail, project-transition handoff projection stage, single-lesson repair signal, split-workbench repair context ribbon, chat repair lens, inline paragraph review question trace, practice action rail, static practice readiness fallback, concept mastery rail, calendar empty replay trail, settings model-link signal, Mac shell status rail, lesson feedback animation, app-shell page fade, onboarding tooltip fade, and project transition overlay.
- Selective motion guard: the shell status rail stays static in idle and completed states, and only animates during active process states such as import, diagnosis, AI review, scanning, generation, or practice-running. The code/chat repair context ribbon stays still when project memory is already bound and no process is running; it animates only for active repair/generation states. The practice repair strip also stays still until sandbox execution is active. The AI generation rail animates only the active-stage pulse and stays still under reduced motion. The knowledge-tree concept signal strip also respects reduced-motion settings; the concept ledger and evidence inspector remain static.

Keyboard and Focus:

- Agent cards, project cards, diagnosis panel, code reference bars, and lesson controls expose keyboard activation or standard button behavior.
- Focus states use `FOCUS_RING` / `BORDER_HOT` instead of color-only hover.
- The app-shell navigation rail exposes primary views as focusable buttons with text labels, icons, tooltips, and a text-backed active state rather than relying on the system menu alone.
- The knowledge tree uses a concept-repair signal strip with text-backed metrics, readable domain grouping, a full-row material selection state, a text-backed empty ledger state, and a right-side text inspector with static empty and selected-concept evidence rails rather than motion-dependent spatial navigation, raw empty table rows, hard per-cell selection blocks, or placeholder-only inspector fields.
- The concept panel empty state exposes title, body, code-evidence -> AI-explanation -> review-index steps, and a reduced-motion-safe trace instead of a decorative-only placeholder.
- Agent source cards expose source name, provenance blurb, project count, latest activity, active state, and a static agent-memory -> project-index -> replay rail as accessible text.
- The diagnosis readiness dock exposes ready state, expected knowledge-gap count, last active date, enter action, and a static project-index -> knowledge-gap -> course rail as text-backed state.
- The curriculum sidebar and top progress rail expose lesson sequence, status text, part, duration, concept count, code-evidence count, and read/total progress text instead of relying on color, icons, node glyphs, or rail fill alone. The latest lesson-node glyph is static support only; each row keeps an accessible name and description with the compressed index metadata.
- Curriculum sidebar waiting, generating, and error states expose status text and short recovery guidance in addition to the subdued signal rail.
- Single-lesson generation failures expose the failed lesson title, plain-text model reason, preserved-sidebar continuity, and a standard retry button scoped to the current lesson; the 3D repair signal is explanatory support only.
- The lesson path intake, checkpoint rail, and final action dock expose the learning path as text: source, content, next step, understanding project evidence, validating with practice, asking AI, and archiving into project memory.
- The onboarding path guide exposes current step count, title, short description, skip action, continue/start action, and focus cutout target without depending on motion.
- Agent discovery has a designed empty memory state with text labels for source, index, review readiness, and the memory-intake trace, so users without discovered agent projects are not left with an empty interactive container.
- Project memory cards expose title, purpose, last active date, technology cues, entry cues, suggested repair route, and a static file -> cue -> repair -> course index rail as text-backed accessible descriptions, so project recall is not dependent on the visual rail alone.
- The knowledge-debt repair graph exposes a stable accessible name and a text description of the current repair priority order, so the DNA lattice, volumetric nodes, and repair pulse are explanatory support rather than the only way to understand the state.
- Project handoff transition exposes previous project, current project, current step, step-rail position, and projection-stage description as text. The material stage and scan line stop under reduced motion, so the futuristic transfer effect is not the only way to understand project switching.
- Project intake exposes the drag target as text and as a reduced-motion-safe material signal with local folder, index, and replay stages plus an accessible description for the folder -> index -> replay path. Invalid folders and stale agent paths expose title, failed stage, path, reason, and recovery guidance in the project issue dialog; all spatial signal cores are decorative support only and stop animation when reduced motion is enabled.
- Knowledge-debt insight exposes model setup, generation, failure, collapsed summary, and expanded summary states as text. The compact signal strip animates only while debt insight is generating and stops when reduced motion is enabled.
- AI generation waiting exposes stage names, elapsed time, current stage, and matching text tips, so progress is not communicated by motion alone.
- Settings exposes model connection state, API key presence, local storage boundaries, model-link node state, and material field-slot descriptions as text, without depending on decorative graphics. The API Key slot reports filled/hidden state instead of exposing the secret. The live model-link signal respects reduced-motion settings.
- Calendar replay is reachable as a shell page from the app navigation rail and exposes active days, sessions, messages, summaries, peak day, and replay signal summary as text metrics in addition to the material replay ledger and signal strip. The year grid exposes a stable accessible name plus active-day and summary counts, so evidence nodes, summary rings, month partitions, and local trace lines are not the only way to read state. The first-replay empty state exposes source, record, next step, and a code-evidence -> AI-review -> learning-trail path in text; its DNA trail stops when reduced motion is enabled. The single-day replay card exposes session count, message count, summary state, generation/setup state, and evidence rail labels as text; failed summary generation resolves into a plain-text recovery card with preserved-evidence guidance. The day-summary rail animates only while generation is active and stops when reduced motion is enabled.
- Concept expansion choices expose standard button behavior, visible focus, text labels, tooltips, completion text, and a numeric progress label in addition to the visual rail.
- Inline paragraph review exposes scope, status, input, submit, collapse, question material-slot description, paragraph-evidence generation signal, answer, retry, follow-up, and recovery states as text, not color alone. Its question trace animates only while generating or answering and stops under reduced motion. Failed contextual questions expose preserved paragraph context, plain-text error detail, retry guidance, and a static paragraph -> question -> replay signal without relying on animation or color alone.
- Code evidence reader exposes current file, selected file tree state, line count, symbol count, class count, selected line, line numbers, selected-line tooltip text, and the pre-load project -> Python file -> selected line intake path in addition to syntax color.
- Concept mastery ledger exposes pending, learning, mastered, total count, source location text, tooltips, full-row material selection, and empty state text in addition to icons and rail color.
- Practice validation exposes runtime, timeout, run state, output state, unified sandbox-bench state, pre-run sandbox validation guidance, sandbox blocked state, pass/fail text, syntax status, and a plain-text validation receipt in addition to rail color.
- Lesson exercise cards expose exercise type, answer state, answer material-slot description, answer-validation signal state, pass/repair result, expected output, explanation text, and stuck-state AI handoff actions, not color alone.
- Learning pulse exposes rank, XP, next-rank distance, mastered count, due-review count, reward text, first-debrief idle text, and full accessible descriptions in addition to the visual progress rail.
- Chat replay composer exposes bound/unbound code state, material input-slot description, input placeholder, send button, user question label, AI replay label, generation-signal state, empty-reply recovery state, compact-width behavior, and replay-interruption recovery guidance as text.

Screen Reader Labels:

- Added accessible names for app-shell navigation, calendar replay page, calendar empty replay trail, lesson path intake, code evidence intake and signal, project import issue dialog and signal core, project diagnosis, debt maps, debt insight banner and signal, AI generation stage rail, loading/transition states, settings controls, onboarding actions, curriculum progress, curriculum sidebar, and regeneration.

Visual Evidence:

- Compact viewport: `tools/test_reports/ui_audit/24_agent_discovery_1024_accessibility.png`
- Agent discovery empty memory: `tools/test_reports/ui_audit/77_agent_discovery_empty_memory_state.png`
- Compact empty memory: `tools/test_reports/ui_audit/79_agent_discovery_empty_memory_1024.png`
- Agent memory intake trace: `tools/test_reports/ui_audit/109_agent_memory_intake_trace.png`
- Compact memory intake trace: `tools/test_reports/ui_audit/110_agent_memory_intake_trace_1024.png`
- Agent project-intake signal: `tools/test_reports/ui_audit/131_agent_discovery_project_intake_signal.png`
- Drop-zone project-intake signal: `tools/test_reports/ui_audit/132_drop_zone_project_intake_signal.png`
- Compact drop-zone project intake: `tools/test_reports/ui_audit/133_drop_zone_project_intake_compact.png`
- Material first-run project intake: `tools/test_reports/ui_audit/215_agent_discovery_project_intake_material.png`
- Material drop-zone project intake: `tools/test_reports/ui_audit/216_drop_zone_project_intake_material.png`
- Compact material project-intake signal: `tools/test_reports/ui_audit/217_project_intake_signal_compact_material.png`
- Full material project-intake signal: `tools/test_reports/ui_audit/218_project_intake_signal_full_material.png`
- Project import issue dialog: `tools/test_reports/ui_audit/146_project_import_issue_dialog.png`
- Agent source material cards: `tools/test_reports/ui_audit/232_agent_source_material_cards.png`
- Agent discovery source memory cards: `tools/test_reports/ui_audit/233_agent_discovery_source_memory_cards.png`
- Compact source memory cards: `tools/test_reports/ui_audit/234_agent_discovery_source_memory_cards_compact.png`
- Diagnosis readiness dock: `tools/test_reports/ui_audit/235_diagnosis_readiness_dock.png`
- Agent discovery diagnosis readiness dock: `tools/test_reports/ui_audit/236_agent_discovery_diagnosis_readiness_dock.png`
- Compact diagnosis readiness dock: `tools/test_reports/ui_audit/237_agent_discovery_diagnosis_readiness_compact.png`
- Project memory index card: `tools/test_reports/ui_audit/229_project_memory_index_card.png`
- Agent discovery project memory cards: `tools/test_reports/ui_audit/230_agent_discovery_project_memory_cards.png`
- Compact project memory cards: `tools/test_reports/ui_audit/231_agent_discovery_project_memory_cards_compact.png`
- Debt insight banner: `tools/test_reports/ui_audit/147_debt_insight_banner_expanded.png`
- AI generation stage rail: `tools/test_reports/ui_audit/137_thinking_generation_stage_skeleton.png`
- Lesson generation stage rail: `tools/test_reports/ui_audit/138_thinking_generation_stage_lesson.png`
- Compact grading stage rail: `tools/test_reports/ui_audit/139_thinking_generation_stage_grade_compact.png`
- Compact curriculum: `tools/test_reports/ui_audit/25_curriculum_1024_accessibility.png`
- Reduced motion debt map: `tools/test_reports/ui_audit/23_debt_map_reduce_motion.png`
- Depth motion debt map: `tools/test_reports/ui_audit/54_debt_map_depth_motion_strip.png`
- Material repair graph diagnosis: `tools/test_reports/ui_audit/219_agent_discovery_repair_graph_material.png`
- Repair graph hero: `tools/test_reports/ui_audit/220_debt_map_repair_graph_hero.png`
- Compact project repair graph: `tools/test_reports/ui_audit/221_project_card_repair_graph_compact.png`
- Material project transition handoff: `tools/test_reports/ui_audit/226_project_transition_material_handoff.png`
- Material project switch handoff: `tools/test_reports/ui_audit/227_project_switch_material_handoff.png`
- Compact material project handoff: `tools/test_reports/ui_audit/228_project_transition_material_handoff_compact.png`
- Compact curriculum handoff rail: `tools/test_reports/ui_audit/58_curriculum_handoff_1024.png`
- Handoff rail motion: `tools/test_reports/ui_audit/59_project_handoff_rail_motion_strip.png`
- Curriculum material progress rail: `tools/test_reports/ui_audit/197_curriculum_material_progress_rail.png`
- Compact curriculum material progress rail: `tools/test_reports/ui_audit/198_curriculum_material_progress_rail_compact.png`
- Curriculum repair-path sidebar: `tools/test_reports/ui_audit/111_curriculum_repair_path_sidebar.png`
- Compact curriculum repair-path sidebar: `tools/test_reports/ui_audit/112_curriculum_repair_path_sidebar_1024.png`
- Future lesson-node sidebar close-up: `tools/test_reports/ui_audit/238_curriculum_future_lesson_nodes.png`
- Compact future lesson-node sidebar: `tools/test_reports/ui_audit/239_curriculum_future_lesson_nodes_compact.png`
- Curriculum sidebar no-project state: `tools/test_reports/ui_audit/119_curriculum_sidebar_state_no_project.png`
- Curriculum sidebar generating state: `tools/test_reports/ui_audit/120_curriculum_sidebar_state_generating.png`
- Curriculum sidebar error state: `tools/test_reports/ui_audit/121_curriculum_sidebar_state_error.png`
- Single lesson repair card: `tools/test_reports/ui_audit/159_lesson_issue_repair_card.png`
- Compact single lesson repair card: `tools/test_reports/ui_audit/160_lesson_issue_repair_card_compact.png`
- Lesson path intake empty state: `tools/test_reports/ui_audit/185_lesson_empty_path_intake.png`
- Compact lesson path intake empty state: `tools/test_reports/ui_audit/186_lesson_empty_path_intake_compact.png`
- Lesson checkpoint rail understanding: `tools/test_reports/ui_audit/113_lesson_checkpoint_rail_understanding.png`
- Lesson checkpoint rail archived: `tools/test_reports/ui_audit/114_lesson_checkpoint_rail_archived.png`
- Compact lesson checkpoint rail: `tools/test_reports/ui_audit/115_lesson_checkpoint_rail_compact.png`
- Lesson action dock: `tools/test_reports/ui_audit/155_lesson_action_dock.png`
- Compact lesson action dock: `tools/test_reports/ui_audit/156_lesson_action_dock_compact.png`
- Onboarding path guide sidebar focus: `tools/test_reports/ui_audit/116_onboarding_path_guide_sidebar.png`
- Onboarding path guide regenerate focus: `tools/test_reports/ui_audit/117_onboarding_path_guide_regenerate.png`
- Compact onboarding path guide: `tools/test_reports/ui_audit/118_onboarding_path_guide_compact.png`
- Compact split workbench repair ribbon: `tools/test_reports/ui_audit/61_split_workbench_repair_ribbon_1024.png`
- Repair context ribbon motion: `tools/test_reports/ui_audit/62_repair_context_ribbon_motion_strip.png`
- Repair ribbon code-binding idle: `tools/test_reports/ui_audit/181_repair_context_ribbon_code_binding_idle.png`
- Compact repair ribbon code-binding idle: `tools/test_reports/ui_audit/182_repair_context_ribbon_code_binding_compact.png`
- Compact chat repair lens: `tools/test_reports/ui_audit/64_split_workbench_chat_lens_1024.png`
- Chat repair lens motion: `tools/test_reports/ui_audit/66_chat_repair_lens_motion_strip.png`
- Compact action dock: `tools/test_reports/ui_audit/68_repair_action_dock_1024.png`
- Action dock motion: `tools/test_reports/ui_audit/70_action_dock_motion_strip.png`
- Compact shell status rail: `tools/test_reports/ui_audit/72_shell_status_repair_rail_1024.png`
- Selective shell motion: `tools/test_reports/ui_audit/73_shell_status_motion_strip.png`
- App shell integration: `tools/test_reports/ui_audit/74_app_shell_status_rail.png`
- Knowledge tree concept atlas: `tools/test_reports/ui_audit/75_knowledge_tree_concept_atlas.png`
- Compact knowledge atlas: `tools/test_reports/ui_audit/76_knowledge_tree_concept_atlas_1024.png`
- Knowledge tree concept signal: `tools/test_reports/ui_audit/125_knowledge_tree_concept_signal.png`
- Empty knowledge signal: `tools/test_reports/ui_audit/126_knowledge_tree_concept_signal_empty.png`
- Compact knowledge signal: `tools/test_reports/ui_audit/127_knowledge_tree_concept_signal_compact.png`
- Knowledge ledger empty state: `tools/test_reports/ui_audit/173_knowledge_ledger_empty_state.png`
- Compact knowledge ledger empty state: `tools/test_reports/ui_audit/174_knowledge_ledger_empty_state_compact.png`
- Knowledge inspector evidence intake: `tools/test_reports/ui_audit/183_knowledge_inspector_empty_evidence_intake.png`
- Compact knowledge inspector evidence intake: `tools/test_reports/ui_audit/184_knowledge_inspector_empty_evidence_compact.png`
- Knowledge inspector selected signal: `tools/test_reports/ui_audit/189_knowledge_inspector_selected_signal.png`
- Compact knowledge inspector selected signal: `tools/test_reports/ui_audit/190_knowledge_inspector_selected_signal_compact.png`
- Knowledge tree material selection: `tools/test_reports/ui_audit/191_knowledge_tree_material_selection.png`
- Compact knowledge tree material selection: `tools/test_reports/ui_audit/192_knowledge_tree_material_selection_compact.png`
- Settings connected state: `tools/test_reports/ui_audit/80_settings_connection_ready.png`
- Settings missing-key state: `tools/test_reports/ui_audit/81_settings_connection_missing_key.png`
- Settings model-link signal: `tools/test_reports/ui_audit/128_settings_model_link_signal_ready.png`
- Settings missing-key signal: `tools/test_reports/ui_audit/129_settings_model_link_signal_missing_key.png`
- Compact settings model-link signal: `tools/test_reports/ui_audit/130_settings_model_link_signal_compact.png`
- Settings material field slots ready: `tools/test_reports/ui_audit/209_settings_material_field_slots_ready.png`
- Settings material field slots missing key: `tools/test_reports/ui_audit/210_settings_material_field_slots_missing_key.png`
- Compact settings material field slots: `tools/test_reports/ui_audit/211_settings_material_field_slots_compact.png`
- Home learning pulse: `tools/test_reports/ui_audit/134_home_learning_pulse.png`
- Home learning pulse reward: `tools/test_reports/ui_audit/135_home_learning_pulse_reward.png`
- Shell learning pulse integration: `tools/test_reports/ui_audit/136_shell_learning_pulse_statusbar.png`
- Home learning pulse idle: `tools/test_reports/ui_audit/175_home_learning_pulse_idle.png`
- Compact home learning pulse idle: `tools/test_reports/ui_audit/176_home_learning_pulse_idle_compact.png`
- Home material learning pulse idle: `tools/test_reports/ui_audit/212_home_learning_pulse_material_idle.png`
- Home material learning pulse active: `tools/test_reports/ui_audit/213_home_learning_pulse_material_active.png`
- Home material learning pulse reward: `tools/test_reports/ui_audit/214_home_learning_pulse_material_reward.png`
- App shell navigation rail: `tools/test_reports/ui_audit/140_app_shell_navigation_rail.png`
- Compact app shell navigation rail: `tools/test_reports/ui_audit/141_app_shell_navigation_rail_compact.png`
- Calendar shell page: `tools/test_reports/ui_audit/142_calendar_shell_page.png`
- Compact calendar shell page: `tools/test_reports/ui_audit/143_calendar_shell_page_compact.png`
- Material calendar replay ledger: `tools/test_reports/ui_audit/222_calendar_material_replay_ledger.png`
- Compact material calendar replay ledger: `tools/test_reports/ui_audit/223_calendar_material_replay_ledger_compact.png`
- Empty material calendar ledger: `tools/test_reports/ui_audit/224_calendar_empty_material_ledger.png`
- Heatmap material replay ledger: `tools/test_reports/ui_audit/225_heatmap_material_replay_ledger.png`
- Calendar replay trail: `tools/test_reports/ui_audit/82_calendar_replay_trail.png`
- Compact calendar replay trail: `tools/test_reports/ui_audit/83_calendar_replay_trail_compact.png`
- Day summary dialog: `tools/test_reports/ui_audit/84_day_summary_dialog_material.png`
- Day summary replay card: `tools/test_reports/ui_audit/144_day_summary_replay_card.png`
- Day summary generation state: `tools/test_reports/ui_audit/148_day_summary_generation_state.png`
- Day summary recovery card: `tools/test_reports/ui_audit/163_day_summary_error_recovery_card.png`
- Compact day summary recovery card: `tools/test_reports/ui_audit/164_day_summary_error_recovery_card_compact.png`
- Calendar replay signal strip: `tools/test_reports/ui_audit/122_calendar_replay_signal_strip.png`
- Empty calendar replay signal: `tools/test_reports/ui_audit/123_calendar_replay_signal_empty.png`
- Compact calendar replay signal: `tools/test_reports/ui_audit/124_calendar_replay_signal_compact.png`
- Calendar empty replay trail: `tools/test_reports/ui_audit/177_calendar_empty_replay_trail.png`
- Compact calendar empty replay trail: `tools/test_reports/ui_audit/178_calendar_empty_replay_trail_compact.png`
- Concept expansion path: `tools/test_reports/ui_audit/85_explanation_expansion_path.png`
- Concept expansion partially open: `tools/test_reports/ui_audit/86_explanation_expansion_partially_open.png`
- Compact concept expansion path: `tools/test_reports/ui_audit/87_explanation_expansion_compact.png`
- Compact concept expansion open state: `tools/test_reports/ui_audit/88_explanation_expansion_compact_open.png`
- Inline paragraph review idle: `tools/test_reports/ui_audit/89_inline_review_drawer_idle.png`
- Inline paragraph review generating: `tools/test_reports/ui_audit/90_inline_review_drawer_generating.png`
- Inline paragraph review answered: `tools/test_reports/ui_audit/91_inline_review_drawer_answered.png`
- Compact inline paragraph review: `tools/test_reports/ui_audit/92_inline_review_drawer_compact.png`
- Inline paragraph review question material slot: `tools/test_reports/ui_audit/203_inline_review_question_material_slot.png`
- Compact inline paragraph review question material slot: `tools/test_reports/ui_audit/204_inline_review_question_material_slot_compact.png`
- Active inline paragraph review question material slot: `tools/test_reports/ui_audit/205_inline_review_question_material_slot_active.png`
- Inline paragraph review signal: `tools/test_reports/ui_audit/151_inline_review_signal_generating.png`
- Compact inline paragraph review signal: `tools/test_reports/ui_audit/152_inline_review_signal_compact.png`
- Inline paragraph review recovery card: `tools/test_reports/ui_audit/161_inline_review_error_recovery_card.png`
- Compact inline paragraph review recovery card: `tools/test_reports/ui_audit/162_inline_review_error_recovery_card_compact.png`
- Code evidence reader: `tools/test_reports/ui_audit/93_code_evidence_reader.png`
- Compact code evidence reader: `tools/test_reports/ui_audit/94_code_evidence_reader_compact.png`
- Code evidence intake empty state: `tools/test_reports/ui_audit/187_code_evidence_intake_empty.png`
- Compact code evidence no-Python intake: `tools/test_reports/ui_audit/188_code_evidence_intake_no_python_compact.png`
- Code evidence tree material selection: `tools/test_reports/ui_audit/195_code_evidence_tree_material_selection.png`
- Compact code evidence tree material selection: `tools/test_reports/ui_audit/196_code_evidence_tree_material_selection_compact.png`
- Concept mastery ledger: `tools/test_reports/ui_audit/95_concept_mastery_ledger.png`
- Compact concept mastery ledger: `tools/test_reports/ui_audit/96_concept_mastery_ledger_compact.png`
- Empty concept mastery ledger: `tools/test_reports/ui_audit/97_concept_mastery_empty_ledger.png`
- Concept empty signal card: `tools/test_reports/ui_audit/169_concept_empty_signal_card.png`
- Compact concept empty signal card: `tools/test_reports/ui_audit/170_concept_empty_signal_card_compact.png`
- Concept panel material selection: `tools/test_reports/ui_audit/193_concept_panel_material_selection.png`
- Compact concept panel material selection: `tools/test_reports/ui_audit/194_concept_panel_material_selection_compact.png`
- Practice validation idle: `tools/test_reports/ui_audit/98_practice_validation_idle.png`
- Practice validation passed: `tools/test_reports/ui_audit/99_practice_validation_passed.png`
- Practice sandbox blocked: `tools/test_reports/ui_audit/100_practice_validation_sandbox_block.png`
- Compact practice validation: `tools/test_reports/ui_audit/101_practice_validation_compact.png`
- Practice output receipt passed: `tools/test_reports/ui_audit/165_practice_output_receipt_passed.png`
- Compact practice output receipt blocked: `tools/test_reports/ui_audit/166_practice_output_receipt_blocked_compact.png`
- Practice output validation well: `tools/test_reports/ui_audit/179_practice_output_empty_validation_well.png`
- Compact practice output validation well: `tools/test_reports/ui_audit/180_practice_output_empty_validation_compact.png`
- Practice sandbox validation bench idle: `tools/test_reports/ui_audit/206_practice_sandbox_bench_idle.png`
- Practice sandbox validation bench passed: `tools/test_reports/ui_audit/207_practice_sandbox_bench_passed.png`
- Compact practice sandbox validation bench running: `tools/test_reports/ui_audit/208_practice_sandbox_bench_compact_running.png`
- Practice readiness fallback: `tools/test_reports/ui_audit/171_practice_readiness_placeholder.png`
- Compact practice readiness fallback: `tools/test_reports/ui_audit/172_practice_readiness_placeholder_compact.png`
- Lesson exercise validation idle: `tools/test_reports/ui_audit/102_lesson_exercise_validation_idle.png`
- Lesson exercise validation correct: `tools/test_reports/ui_audit/103_lesson_exercise_validation_correct.png`
- Lesson exercise validation repair: `tools/test_reports/ui_audit/104_lesson_exercise_validation_wrong.png`
- Compact lesson exercise validation: `tools/test_reports/ui_audit/105_lesson_exercise_validation_compact.png`
- Lesson answer material slot: `tools/test_reports/ui_audit/201_lesson_answer_material_slot.png`
- Compact lesson answer material slot: `tools/test_reports/ui_audit/202_lesson_answer_material_slot_compact.png`
- Lesson exercise answer-validation signal: `tools/test_reports/ui_audit/153_lesson_exercise_validation_signal.png`
- Compact lesson exercise answer-validation signal: `tools/test_reports/ui_audit/154_lesson_exercise_validation_signal_compact.png`
- Lesson retry assist card: `tools/test_reports/ui_audit/157_lesson_retry_assist_card.png`
- Compact lesson retry assist card: `tools/test_reports/ui_audit/158_lesson_retry_assist_card_compact.png`
- Chat replay composer unbound: `tools/test_reports/ui_audit/106_chat_replay_composer_unbound.png`
- Chat replay composer bound: `tools/test_reports/ui_audit/107_chat_replay_composer_bound.png`
- Compact chat replay composer: `tools/test_reports/ui_audit/108_chat_replay_composer_compact.png`
- Chat composer material input: `tools/test_reports/ui_audit/199_chat_composer_material_input.png`
- Compact chat composer material input: `tools/test_reports/ui_audit/200_chat_composer_material_input_compact.png`
- Chat replay error card: `tools/test_reports/ui_audit/145_chat_replay_error_card.png`
- Chat replay generation signal: `tools/test_reports/ui_audit/149_chat_replay_signal.png`
- Compact chat replay generation signal: `tools/test_reports/ui_audit/150_chat_replay_signal_compact.png`
- Chat empty reply recovery card: `tools/test_reports/ui_audit/167_chat_empty_reply_recovery_card.png`
- Compact chat empty reply recovery card: `tools/test_reports/ui_audit/168_chat_empty_reply_recovery_card_compact.png`
- Onboarding focus layer: `tools/test_reports/ui_audit/43_onboarding_muted_focus_tooltip.png`
- Project transition motion: `tools/test_reports/ui_audit/52_project_to_cockpit_motion.gif`
- Project transition depth state: `tools/test_reports/ui_audit/55_project_transition_depth_overlay.png`
- Material project transition handoff: `tools/test_reports/ui_audit/226_project_transition_material_handoff.png`
- Material project switch handoff: `tools/test_reports/ui_audit/227_project_switch_material_handoff.png`
- Compact material project handoff: `tools/test_reports/ui_audit/228_project_transition_material_handoff_compact.png`

## Remaining Manual Checks

- VoiceOver walkthrough on a packaged Mac build.
- Full keyboard-only traversal across the calendar shell page and daily summary dialog generation.
- Color/contrast verification on an actual P3 Mac display in both bright and low-light rooms.
