# Agent Entry Future UI Reference - 2026-07-06

This pass resets the Agent selection page around a restrained future-lab UI:
crisp monochrome geometry, pixel status labels, and a source graph that feels
like a product web hero instead of a desktop settings panel.

## References Opened

- Nothing: dot-matrix brand language and industrial system labels.
- Raycast: near-black product hero, quiet typography, limited accent use.
- Linear: black surface discipline, thin borders, premium monochrome depth.
- Radix UI: sparse dark surfaces and small precise controls.
- Resend: developer-tool dark hero with sharp interface framing.
- Spline / Vercel / Cursor / Fantasy / Oura / Apple Vision Pro: checked for
  spacing, product-first hero hierarchy, 3D/ambient restraint, and typography.

Screenshot evidence:

- `tools/test_reports/ui_audit/reference_sites_2026-07-06/`
- `tools/test_reports/ui_audit/restrained_gradients_2026-07-06/`
- `tools/test_reports/ui_audit/pixel_typography_refs_2026-07-06/`

## Rules Applied

- No rainbow gradients. Accent color is only a functional signal.
- No blurred screenshot-like textures. All new hero/source visuals are Qt vector
  drawing: 1px lines, dot grids, nodes, and deterministic motion.
- Pixel typography is limited to machine-facing English labels:
  `DEBRIEF / PROJECT MEMORY`, `SOURCE NODES`, `MEMORY / INDEX`,
  `INTAKE RECEIPT`, `WAITING`.
- Body copy, Chinese teaching text, and action labels stay in the normal system
  UI font for readability.
- Agent brand icons were replaced by unified source glyphs so the page feels
  like debrief's own system, not a row of third-party badges.

## Verification Screenshots

- `tools/test_reports/ui_audit/294_agent_discovery_crisp_pixel_lab.png`
- `tools/test_reports/ui_audit/295_agent_discovery_crisp_pixel_lab_compact.png`

## Shell Follow-Up

The next pass applies the same rules to the macOS app chrome:

- App navigation becomes a transparent icon launch bar with a monochrome repair
  route strip.
- Bottom command status becomes a compact evidence-line instrument panel.
- The XP pulse is reduced to a quiet monochrome rank/progress readout.
- Legacy blue/green accent gradients were removed from these shell surfaces.

Verification screenshot:

- `tools/test_reports/ui_audit/297_main_shell_monochrome_future_chrome.png`

## Code Learning Surface Follow-Up

The code evidence panel now follows the same restrained system:

- Syntax colors were shifted from category colors to cold monochrome hierarchy.
- Current-line focus uses a very light read band instead of a blue teaching
  highlight.
- File tree selection, evidence route, empty intake, and metrics use flat black
  panels with hairline white borders.
- The code viewport is the visual priority; chrome stays quiet around it.

Verification screenshots:

- `tools/test_reports/ui_audit/302_code_evidence_cursor_lab.png`
- `tools/test_reports/ui_audit/303_code_evidence_cursor_lab_compact.png`

## Curriculum Path Follow-Up

The curriculum sidebar now uses pixel typography as a precise system accent,
not as body text:

- Nothing's public site and Nothing Playground were rechecked as live references
  for dot-matrix / glyph-matrix identity restraint:
  `https://nothing.tech/`, `https://playground.nothing.tech/`.
- Pixel labels are limited to route/system codes such as `LESSON PATH`,
  `PATH 01`, `LIVE`, `TODO`, `STATE`, and `REPAIR NODE`.
- Lesson rows keep Chinese titles and teaching metadata in readable system
  typography.
- Course nodes moved from colored glass orbs to monochrome code-path markers.
- The project handoff rail keeps a single thin pulse animation; other depth is
  made with hairline borders, small shadows, and stable layout.
- Sidebar empty/error cards were flattened into diagnostic panels instead of
  colored warning cards.

Verification screenshots:

- `tools/test_reports/ui_audit/304_curriculum_pixel_path_full.png`
- `tools/test_reports/ui_audit/305_curriculum_pixel_path_sidebar.png`

## Lesson Surface Follow-Up

The right-side lesson surface was rebuilt around the same near-future lab
language:

- The lesson cockpit now uses a monochrome `LEARNING GRAPH` instead of the
  older colored repair map.
- Paragraph cards, code evidence bars, exercise validation, empty/error states,
  archive receipt, assist handoff, and the bottom action dock use hairline
  white borders and dark vector surfaces.
- Pixel typography is used only for system labels: `LESSON NODE`,
  `LEARNING GRAPH`, `CODE EVIDENCE`, `VALIDATION NODE`, `LESSON INTAKE`, and
  `KNOWLEDGE PATH`.
- Exercise and action buttons use a local cold-white button system instead of
  the app-wide blue primary button.
- Grade feedback still communicates result textually, but the visual material
  stays monochrome to avoid red/green/orange UI spikes.

Verification screenshots:

- `tools/test_reports/ui_audit/306_lesson_page_pixel_lab.png`
- `tools/test_reports/ui_audit/307_lesson_page_empty_pixel_lab.png`
- `tools/test_reports/ui_audit/308_lesson_page_error_pixel_lab.png`
- `tools/test_reports/ui_audit/309_lesson_page_pixel_lab_bottom.png`
- `tools/test_reports/ui_audit/310_lesson_page_archive_pixel_lab.png`

## Chat Replay Surface Follow-Up

The AI chat panel now uses the same replay-lab language:

- The empty chat lens is a monochrome `REPLAY LENS` with a thin code ->
  question -> replay signal path.
- The message transcript is rendered as black replay cards with white side
  rails instead of colored prompt/assistant cards.
- The composer becomes a cold-white evidence-bound input bay with
  `ASK WITH CODE` pixel labeling.
- The streaming/error signal helix keeps subtle movement, but all nodes and
  beams are monochrome.
- Context binding and quick actions use the local white button system instead
  of accent-blue controls.

Verification screenshots:

- `tools/test_reports/ui_audit/311_chat_panel_empty_lens_pixel_lab.png`
- `tools/test_reports/ui_audit/312_chat_panel_bound_lens_pixel_lab.png`
- `tools/test_reports/ui_audit/313_chat_panel_replay_thread_pixel_lab.png`

## Calendar Replay Surface Follow-Up

The Calendar / learning rhythm page now uses pixel typography only as a
machine-facing index layer:

- Nothing's dot-matrix identity and Glyph Matrix direction were used as the
  reference constraint: low-resolution typography and motion should communicate
  status, not decorate every paragraph.
- `REPLAY CALENDAR`, `REPLAY SIGNAL`, `TRAIL INTAKE`, `NO TRAIL YET`, and
  `DAY REPLAY` are the pixel-coded affordances; Chinese teaching copy stays in
  the readable system UI font.
- The calendar heatmap moved from blue/amber material gradients to crisp
  monochrome density cells with white hairline traces.
- The history signal, empty trail, day-summary dialog, and recovery state now
  use black vector surfaces, white rails, and restrained motion nodes.
- The day-summary action buttons use the local cold-white button language
  instead of app-wide accent-blue controls.

Reference notes:

- Fonts In Use documents Nothing's custom NDot / NType system as being inspired
  by raw digital mainframe-era type, which supports using pixel typography as
  a brand/system signal rather than long-form text.
- Design Milk's interview on Nothing Phone (3)'s Glyph Matrix frames pixel-level
  responsiveness as subtle, functional communication, which maps directly to
  Debrief's replay and intake states.

Verification screenshots:

- `tools/test_reports/ui_audit/314_calendar_replay_field_pixel_lab.png`
- `tools/test_reports/ui_audit/315_calendar_empty_trail_pixel_lab.png`
- `tools/test_reports/ui_audit/316_day_summary_dialog_pixel_lab.png`

## Knowledge Repair DNA Follow-Up

The knowledge tree / concept repair surface now carries the same restrained
future-lab language:

- The old blue/amber/green mastery colors were replaced by grayscale concept
  states so the page reads as a monochrome knowledge instrument instead of a
  gamified dashboard.
- The concept signal strip uses a thin `CONCEPT DNA` pixel label and white
  double-helix paths inspired by Nothing's low-resolution system language and
  Neuralink-style microscopic precision.
- The overview, repair stage, empty ledger, and focus lens were flattened into
  black vector surfaces with hairline white borders and low-noise rails.
- The concept tree rows are drawn as precise ledger entries with white progress
  routes, small evidence nodes, and a single cold-white repair action.
- Pixel typography remains limited to system labels such as `KNOWLEDGE REPAIR`,
  `CONCEPT DNA`, `FOCUS REACTOR`, and `KNOWLEDGE LEDGER`; Chinese learning text
  stays readable in the system UI font.

Verification screenshots:

- `tools/test_reports/ui_audit/317_knowledge_tree_dna_pixel_lab.png`
- `tools/test_reports/ui_audit/318_knowledge_tree_empty_ledger_pixel_lab.png`

## Practice Sandbox Follow-Up

The exercise / run-verification surface now matches the same future-lab system:

- The old red/green/blue run states were reduced to textual states plus
  grayscale evidence nodes, keeping feedback clear without color noise.
- The practice editor is locally forced into a deep code viewport so the run
  surface reads as a Cursor-like sandbox instead of a default white text area.
- The repair strip, sandbox bench, output signal, empty output card, and status
  bar now use black vector panels, cold-white rails, and monochrome scan motion.
- Pixel typography is limited to `PRACTICE SANDBOX` and `RUN RECEIPT`; code,
  output, and Chinese guidance remain in readable UI / mono fonts.

Verification screenshots:

- `tools/test_reports/ui_audit/319_exercise_sandbox_empty_pixel_lab.png`
- `tools/test_reports/ui_audit/320_exercise_sandbox_passed_pixel_lab.png`
- `tools/test_reports/ui_audit/321_exercise_sandbox_syntax_pixel_lab.png`

## Inline Review Pixel Follow-Up

The paragraph follow-up widget now applies pixel typography as a precise
instrument layer instead of a retro skin:

- Awwwards' minimal reference frame emphasizes balance, alignment, and
  contrast; the inline review surface follows that by keeping one calm panel,
  one input rail, and one evidence path.
- Pixel-site references such as Sasha.works, MakeReign Academy, WorkOS Launch
  Week, and Y-N10 show that pixel typography works best when mixed with clean
  sans-serif UI text, so Debrief uses 5x7 labels only for machine-facing cues.
- `QUESTION NODE`, `ANSWER RECEIPT`, `INLINE REVIEW`, `PARA`, `ASK`, `RECAP`,
  and `RECOVERY NODE` are the pixel-coded points; Chinese learning copy remains
  in the readable system UI font.
- The old blue/green/red follow-up states were replaced by grayscale node
  brightness plus explicit Chinese state text, preserving clarity without
  adding rainbow status noise.
- The paragraph input, answer receipt, streaming signal, and retry card now use
  black vector panels, cold-white rails, and restrained motion.

Reference links:

- https://www.awwwards.com/websites/minimal/
- https://medium.com/design-bootcamp/web-design-style-website-with-pixels-757e41ac447e
- https://www.awwwards.com/inspiration/minimalist-animaton-and-typographic-based-layout

Verification screenshots:

- `tools/test_reports/ui_audit/322_inline_review_question_node_pixel_lab.png`
- `tools/test_reports/ui_audit/323_inline_review_answer_receipt_pixel_lab.png`
- `tools/test_reports/ui_audit/324_inline_review_recovery_node_pixel_lab.png`

## Agent Source Glyph Follow-Up

The first-run Agent selection surface now has stronger source identity:

- Real reference captures were taken from Nothing, Raycast, Neuralink, Spline,
  Endel, Vercel, Cursor, Fantasy, Oura, and Apple before this pass. The local
  contact sheet is saved at
  `tools/test_reports/ui_audit/reference_sites_2026-07-06/future_ui_sources/reference_contact_sheet.png`.
- The strongest transferable patterns were Raycast's command-launcher tiles,
  Nothing's dot-matrix coding, Vercel's single glowing geometry, Cursor's dark
  code-tool framing, and Oura / Apple's floating-product restraint.
- Agent logos were replaced with compact source glyphs: black micro-glass
  housings, cold-white geometric signatures, dot-matrix identity codes, and
  a subtle active-state rail.
- The glyphs intentionally avoid official colorful bitmap badges so the first
  screen stays monochrome and precise instead of looking like a folder of mixed
  app icons.
- Card size and accessibility contracts were preserved while the visual
  identity became more future-lab and product-like.

Reference links:

- https://nothing.tech
- https://raycast.com
- https://neuralink.com
- https://spline.design
- https://endel.io
- https://vercel.com
- https://cursor.com
- https://fantasy.co
- https://ouraring.com
- https://www.apple.com

Verification screenshots:

- `tools/test_reports/ui_audit/325_agent_discovery_current_before_glyph_refine.png`
- `tools/test_reports/ui_audit/326_agent_discovery_source_glyph_refine.png`

## Agent Digital Space Follow-Up

The first Agent selection page now carries a stronger ambient digital field:

- The old page-level orbit/grid backdrop was replaced with a low-noise dot
  matrix, sparse node network, and thin flowing signal paths so the screen
  reads closer to Nothing / Vercel / Endel while staying readable.
- The hero signal card moved from orbital decoration to a single source prism:
  a black vector panel, dot field, scan line, cold-white triangle, and five
  source nodes routed into local review.
- Motion cadence was slowed so the background breathes quietly instead of
  looking like a decorative screensaver.
- The page still avoids large colorful blobs or physical-material shadows;
  color appears only as very low-alpha signal traces.

Verification screenshot:

- `tools/test_reports/ui_audit/327_agent_discovery_digital_space_hero.png`

## Shell Command Chrome Follow-Up

The persistent app shell now better matches the same de-materialized system:

- The top navigation rail was lightened from a solid toolbar into a transparent
  command dock with cold-white icon light points, thin active rings, and a
  restrained route signal.
- The bottom status rail was reduced into a black vector command line with a
  quiet evidence path, sparse dot texture, and low-alpha motion pulse.
- Raycast's launcher-like icon strip informed the active-state treatment,
  while Vercel / Nothing informed the line-and-dot language.
- The chrome avoids colorful app-icon noise and heavy material fills so the
  learning surface remains the visual focus.

Verification screenshots:

- `tools/test_reports/ui_audit/328_app_shell_nav_status_before.png`
- `tools/test_reports/ui_audit/329_app_shell_transparent_command_chrome.png`

## Learning Pulse Follow-Up

The persistent XP / rank widget now matches the lighter shell chrome:

- The old solid badge / linear bar was replaced with a compact Oura-like
  learning orbit plus a short cold-white rank rail.
- The widget keeps `kyu`, XP, mastered concepts, and due-review copy readable,
  but no longer competes with the command status rail.
- The material is now a black vector capsule with a faint edge light, sparse
  points, and monochrome progress instead of a heavy block.

Verification screenshots:

- `tools/test_reports/ui_audit/330_app_shell_oura_learning_pulse.png`
- `tools/test_reports/ui_audit/331_home_widget_oura_learning_pulse.png`

## Settings Model Link Pixel Follow-Up

The macOS settings dialog now treats pixel typography as a machine-facing
instrument layer rather than a retro skin:

- The model link hero uses crisp 5x7 vector labels for `MODEL LINK`,
  `READY`, `KEY MISS`, and node codes, while all Chinese teaching copy stays in
  the normal system UI font.
- Field slots now carry tiny route codes (`MODEL`, `KEY`, `BASE`, `TOK`,
  `TEMP`) so the form reads more like a local model bus instead of a generic
  account settings screen.
- The previous multi-color field tones were removed. Readiness and missing-key
  states are expressed through grayscale brightness, active node geometry, and
  explicit Chinese text.
- The right-side connection summary was reduced after screenshot review so the
  route diagram and receipt rows no longer compete for the same vertical space.

Reference links:

- https://www.wix.com/blog/web-design-trends
- https://www.figma.com/resource-library/web-design-trends/
- https://www.awwwards.com/websites/minimal/

Verification screenshots:

- `tools/test_reports/ui_audit/332_settings_model_link_pixel_lab_ready.png`
- `tools/test_reports/ui_audit/333_settings_model_link_pixel_lab_missing_key.png`
- `tools/test_reports/ui_audit/334_settings_model_link_pixel_lab_compact.png`

## Onboarding Guide Pixel Follow-Up

The first-run curriculum guide now matches the future-lab shell instead of
appearing as a legacy blue tooltip:

- The book icon was replaced with a monochrome vector guide beacon, and the
  step label now uses the same crisp 5x7 pixel typography as the rest of the
  system.
- The overlay backdrop uses a slow dot-field and thin drifting light lines,
  taking cues from Nothing / Vercel / Endel while staying dark enough not to
  compete with the highlighted lesson region.
- The target highlight is now a cold-white scanning frame with corner ticks and
  a tiny `FOCUS` code label, closer to a lab instrument than a tutorial mask.
- The tooltip panel, progress rail, and buttons were moved from blue accent
  styling to grayscale vector material, preserving readability and reducing
  visual noise for first-time users.

Verification screenshots:

- `tools/test_reports/ui_audit/335_onboarding_overlay_focus_path_pixel_lab.png`
- `tools/test_reports/ui_audit/336_onboarding_overlay_centered_pixel_lab.png`
- `tools/test_reports/ui_audit/337_onboarding_overlay_last_step_pixel_lab.png`

## Drop Zone Local Intake Follow-Up

The direct project-drop entry now matches the Agent entry surface:

- The old blue eyebrow and mixed blue/warm wash were replaced by monochrome
  pixel system labels: `LOCAL PROJECT / INTAKE`, `DRAG FOLDER TO START`, and
  `LOCAL SOURCE`.
- The background now uses a sparse moving dot field, thin diagonal vector
  routes, and one cold-white horizon line instead of colored gradients.
- The existing `ProjectIntakeSignal` remains the focal object, but it now
  switches to compact drawing on narrow widths so the intake copy does not clip.
- The result keeps the zero-onboarding drag target readable while making the
  empty project state feel like the same de-materialized digital space as the
  first Agent screen.

Verification screenshots:

- `tools/test_reports/ui_audit/338_drop_zone_local_project_intake_pixel_lab.png`
- `tools/test_reports/ui_audit/339_drop_zone_local_project_intake_compact_pixel_lab.png`

## Import Issue Diagnostic Follow-Up

The project import failure dialog now follows the same cold diagnostic language
as the local project intake screen:

- Warm risk colors and blue scan beams were removed from the issue rail; failed
  nodes now use grayscale brightness, `NODE` codes, and explicit Chinese state
  text.
- The dialog shell now uses pixel system labels (`INTAKE INTERRUPT`,
  `INTAKE CHECK`, `LOCAL PATH`, `RECOVERY PATH`) for machine-facing structure,
  while the failure explanation remains regular readable Chinese copy.
- The recovery path and local path boxes were flattened into black vector
  panels with hairline edges, and the primary action is a cold-white button.
- The rail keeps the DNA/diagnostic geometry but turns it into a subdued
  grayscale intake scan instead of a colorful warning illustration.

Verification screenshots:

- `tools/test_reports/ui_audit/340_import_issue_intake_diagnostic_pixel_lab.png`
- `tools/test_reports/ui_audit/341_import_issue_missing_folder_pixel_lab.png`

## Thinking Indicator Pixel Signal Follow-Up

The long-running AI generation state now uses pixel typography as a restrained
machine-status layer instead of a retro skin:

- The old repair-map widget was replaced with a local `GenerationSignalCore`
  that renders a grayscale knowledge-DNA signal, score nodes, and a tiny
  `REPAIR QUEUE` readout.
- Pixel labels are limited to system codes such as `SIGNAL CORE`, `KNOWLEDGE
  DNA`, `GENERATION PATH`, `NODE`, and `AI GENERATION`; all Chinese teaching
  copy stays in the normal readable UI font.
- Blue accents and colored debt tones were removed from the stage rail, tip
  panel, compact grading state, and active pulse. Motion now comes from a
  cold-white scan beam and line pulse.
- The compact grading preset keeps the same signal language but collapses into
  a single horizontal answer-check rail so the effect is present without making
  the whole UI feel animated or decorative.

Reference links:

- https://www.awwwards.com/websites/typography/
- https://www.awwwards.com/inspiration/pixel-transition-eduard-bodak-portfolio
- https://medium.com/design-bootcamp/web-design-style-website-with-pixels-757e41ac447e

Verification screenshots:

- `tools/test_reports/ui_audit/344_thinking_indicator_generation_signal_core_pixel_lab.png`
- `tools/test_reports/ui_audit/345_thinking_indicator_grade_signal_core_pixel_lab.png`

## Agent Source Aperture Follow-Up

The first visible Agent selection row no longer presents each source as a
miniature app icon:

- The previous filled rounded-square glyph was replaced with a dematerialized
  `AgentGlyph` aperture: thin rings, sparse source dots, a provider-specific
  vector trace, and a tiny pixel ID.
- The treatment borrows Raycast's compact command-surface discipline, Vercel's
  dot/line source graph language, Nothing's machine-code pixel labels, and
  Apple's restraint around small navigation marks.
- Active state is expressed through a low-alpha halo and partial arc, not a
  colorful badge or app-logo tile, so the first screen feels more like a
  precision memory-source selector.
- The glyph remains accessible as an AI memory source node and keeps the same
  card information density for the Agent row.

Reference links:

- https://www.raycast.com/
- https://vercel.com/
- https://nothing.tech/
- https://www.apple.com/

Verification screenshot:

- `tools/test_reports/ui_audit/346_agent_discovery_source_aperture_glyphs.png`

## Agent Diagnosis Orbit Follow-Up

The selected-project diagnosis band on the first screen no longer embeds the
old debt-map widget:

- `DiagnosisPanel` now uses a local `DiagnosisLearningOrbit` with an Oura-like
  progress arc, Vercel-style source nodes, and a Neuralink-inspired internal
  signal trace.
- The center language moved from `修复图谱` to a colder `REVIEW ORBIT /
  VECTOR` instrument layer, while the Chinese route copy remains readable in
  the side column.
- The old blue diagnosis action was reduced into a cold-white line button so
  the first screen remains monochrome and precise.
- Accessibility still exposes the recommended repair route through the orbit's
  description, preserving the product meaning while replacing the dated
  material graph.

Reference links:

- https://ouraring.com/
- https://vercel.com/
- https://neuralink.com/
- https://www.raycast.com/

Verification screenshots:

- `tools/test_reports/ui_audit/347_agent_discovery_diagnosis_learning_orbit.png`
- `tools/test_reports/ui_audit/348_agent_discovery_diagnosis_learning_orbit_cold_action.png`
- `tools/test_reports/ui_audit/349_agent_discovery_diagnosis_orbit_monochrome.png`

## Agent Project Trace Follow-Up

The secondary project row under the selected Agent now reads as a memory trace
instead of a generic list card:

- `_ProjectMemoryIndexStrip` no longer draws a nested rounded panel; it is now
  an unframed route rail with a small `PROJECT TRACE` pixel readout, a
  `CUES / TECH` metric, and cold-white nodes.
- Compact project rows only show the Chinese node labels to preserve
  legibility, while full project cards can still use the extra machine-code
  labels.
- `_Chip` tones were moved from amber/mint semantic colors to monochrome alpha
  levels, so project metadata no longer breaks the first screen's cold lab
  palette.
- The treatment borrows Raycast's command-row restraint and Vercel's thin
  connected-path language while keeping the project title and route readable.

Reference links:

- https://www.raycast.com/
- https://vercel.com/
- https://nothing.tech/

Verification screenshots:

- `tools/test_reports/ui_audit/350_agent_project_trace_rail_monochrome.png`
- `tools/test_reports/ui_audit/351_agent_project_trace_rail_compact_refined.png`

## Agent Empty Intake Follow-Up

The no-project Agent entry state now feels less like nested product cards and
more like a waiting digital intake field:

- `_MemoryIntakeTrace` and `_EmptyMemoryStageRail` no longer draw their own
  rounded panels inside `EmptyMemoryPanel`; both are now transparent trace /
  receipt instruments with pixel readouts and cold-white nodes.
- Direct debt-tone references were removed from the empty intake traces, so the
  state stays monochrome even before a project has been selected.
- `ProjectIntakeSignal` keeps the DNA-style drag target, but its shell was
  reduced from a heavy dock to a transparent line frame with only a faint inner
  field and three edge points.
- The composition follows Nothing/Vercel dot-line precision and Raycast-style
  command restraint, keeping Endel-like quiet motion for the waiting state.

Reference links:

- https://nothing.tech/
- https://vercel.com/
- https://www.raycast.com/
- https://endel.io/

Verification screenshots:

- `tools/test_reports/ui_audit/352_agent_empty_memory_current_before_intake_refine.png`
- `tools/test_reports/ui_audit/353_agent_empty_memory_dematerialized_intake.png`
- `tools/test_reports/ui_audit/354_agent_empty_memory_intake_dock_dematerialized.png`

## Shared Debt Map Learning Orbit Follow-Up

The shared `DebtMapWidget` has been moved out of the older colored
knowledge-debt diagram language:

- The semantic API and accessibility strings remain compatible, but the visible
  core now reads as `学习轨道` with a cold-white route receipt instead of a
  colored `修复图谱` badge.
- Debt category tones are mapped to grayscale brightness levels, removing the
  remaining amber/mint/blue debt colors from shared map rendering.
- The DNA helix, route path, node halos, repair pulses, and compact strip now
  use one monochrome signal palette so pages that still embed `DebtMapWidget`
  inherit the future-lab visual system.
- Screenshots are verified against a black parent surface because the widget is
  intentionally transparent in production layouts.

Reference links:

- https://ouraring.com/
- https://vercel.com/
- https://neuralink.com/
- https://nothing.tech/

Verification screenshots:

- `tools/test_reports/ui_audit/358_debt_map_learning_orbit_hero_black_parent.png`
- `tools/test_reports/ui_audit/359_debt_map_learning_orbit_compact_black_parent.png`

## Planetary Orbit Motion Follow-Up

The shared route/graph elements now use selective planetary motion instead of
static dots:

- `DebtMapWidget` category nodes (`路径 / 概念 / 测试 / 架构 / 依赖`) now have
  individual low-speed orbital phases, depth, hit boxes, hover magnification,
  and text-backed tooltips. The animation runs only while visible and obeys
  Reduce Motion.
- `ProjectIntakeSignal` now routes `本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径`
  with four small planetary nodes. Hovering a node brightens only that planet and
  exposes its semantic stage, keeping the rest of the intake dock calm.
- The project transition overlay has been cleaned into a cold-white learning
  orbit handoff, removing the remaining blue/mint accent rails and old
  `修复图谱投影舱` language.
- Pixel typography remains a texture layer for codes, route labels, and small
  system receipts, following the Geist Pixel idea that bitmap type should be a
  system extension, not a novelty face.

Reference links:

- https://vercel.com/blog/introducing-geist-pixel
- https://vercel.com/font
- https://developer.apple.com/help/app-store-connect/manage-app-accessibility/reduced-motion-evaluation-criteria/
- https://nothing.tech/

Verification screenshots:

- `tools/test_reports/ui_audit/360_debt_map_planet_hover_orbit.png`
- `tools/test_reports/ui_audit/361_project_intake_ai_trace_planet_hover.png`
- `tools/test_reports/ui_audit/362_project_transition_learning_orbit_planets.png`

## Agent Source Glyph Follow-Up

Reference sampling was performed against live sites before this pass:

- `tools/test_reports/reference_audit/nothing.png`
- `tools/test_reports/reference_audit/raycast.png`
- `tools/test_reports/reference_audit/vercel.png`
- `tools/test_reports/reference_audit/cursor.png`
- `tools/test_reports/reference_audit/neuralink.png`
- `tools/test_reports/reference_audit/spline.png`
- `tools/test_reports/reference_audit/endel.png`
- `tools/test_reports/reference_audit/oura.png`
- `tools/test_reports/reference_audit/fantasy.png`
- `tools/test_reports/reference_audit/apple-design.png`

The Agent selection page now treats each AI provider as a source node rather
than an app-logo badge:

- Reference decoupling matrix:
  - Nothing: keep dot-matrix identity and black/white precision; do not import
    large product-marketing white cards or the cookie-wall composition.
  - Raycast: keep the command-panel containment, slim border hierarchy, and
    hover affordance; do not import the saturated red hero glow.
  - Vercel: keep the single dark field, quiet geometric signal, and code-agent
    tone; do not turn every section into a large logo monument.
  - Cursor: keep the dense editor/productivity legitimacy and code-workflow
    context; do not use beige screenshots or full marketing hero blocks inside
    the app shell.
  - Neuralink: keep clinical calm, minimal text, and precise instrumentation;
    do not use literal medical imagery.
  - Spline/Fantasy: keep object-in-space and cursor-responsive energy only for
    selected route nodes; do not flood the product with colorful blobs.
  - Endel/Oura: keep slow breathing motion and one-object focus; do not import
    lifestyle/product-photo language into a code teaching tool.
  - Apple: keep legible spacing, restraint, and native-feeling hierarchy; do
    not use their bright, glassy system-control hero palette inside Debrief's
    dark lab shell.
- The source glyph has been rebuilt as a cold-white aperture: black shell,
  thin line icon, dot-matrix field, pixel code, and a restrained connector. This
  borrows Nothing's dot typography, Vercel's monochrome geometry, and Raycast's
  command-panel containment without copying their color-heavy hero treatments.
- Agent cards now have a hover state that raises only the border, side rail, and
  glyph intensity. The page avoids broad glow, material shadows, and colorful
  blobs, so the first screen stays more like a precise lab surface.
- The discovery background's remaining blue/mint rails were neutralized into
  cold white and gray linework to keep the screen inside the current Debrief
  palette.

Verification screenshot:

- `tools/test_reports/ui_audit/363_agent_discovery_source_node_glyphs.png`

## Project Evidence Node Follow-Up

The Agent first screen now carries the same source-node language into project
memory rows:

- Project rows gained a compact code-evidence aperture that compresses memory
  cues and technology markers into a single cold-white node. This is the project
  equivalent of the Agent source glyph, so the page no longer drops back into a
  generic desktop list after the Agent cards.
- Hover state is intentionally local: the row border, side rail, bottom signal,
  and aperture intensity lift, while the rest of the learning surface stays
  quiet. This follows the Raycast/Apple lesson that affordance should be precise
  rather than theatrical.
- The evidence node uses the same Nothing/Vercel extraction as the Agent glyph:
  dot matrix, thin linework, black shell, and text-backed machine receipts.

Verification screenshot:

- `tools/test_reports/ui_audit/364_agent_discovery_project_evidence_nodes.png`

## Code Evidence Viewport Follow-Up

The core code-reading surface now carries the same decoupled reference system
without making the whole application theatrical:

- The code reader gained a dedicated evidence viewport shell: cold-black
  material, thin corner brackets, a small pixel-like receipt row, and a slow
  monochrome scan line. This borrows Raycast/Vercel precision and Neuralink-like
  instrumentation while avoiding saturated hero gradients or decorative blobs.
- Hover interaction is local to code rows and line numbers. The user gets
  immediate evidence targeting feedback, but the rest of the learning interface
  stays quiet.
- The editor plane adds a very faint perspective grid only at the bottom of the
  viewport. It gives depth and a future-lab feeling without hiding code or
  turning source reading into a visual effect.
- Motion remains low cost: one lightweight timer drives the shell scan line only
  while visible, and it respects the reduced-motion setting.

Verification screenshot:

- `tools/test_reports/ui_audit/365_code_evidence_viewport_shell.png`

## App Shell Command Dock Follow-Up

The persistent app chrome has moved closer to the requested de-materialized
future-lab shell:

- Main navigation now lives at the bottom of the content area, above the command
  status rail. This gives the Agent entry screen a cleaner first read and turns
  navigation into a lightweight dock instead of a classic top toolbar.
- The dock removes the previous rounded material capsule. It now uses a black
  field, hairline separators, a dot-matrix Debrief mark, icon-only view controls,
  and a small cold-white active point.
- The route signal keeps the Raycast/Vercel production-tool precision, but no
  longer behaves like a card. It is a thin evidence route with a slow scan line.
- Motion is intentionally low-cost and local: one 140 ms timer drives only the
  dock scan/active glint while visible, and it stops when Reduce Motion is
  enabled.

Verification screenshot:

- `tools/test_reports/ui_audit/366_app_shell_bottom_command_dock.png`

## Agent Source Memory Ring Follow-Up

The Agent selection cards have moved further away from app-logo tiles and toward
source nodes:

- The ordinary numeric project badge has been replaced by a small Oura-like
  project memory ring. It keeps the project count visible, but the visual reads
  as an instrument rather than a badge.
- Agent cards now use a lighter black field with internal dot traces and
  crossing source lines. The hover/active response is still local: side rail,
  border, memory ring, and source aperture lift together without flooding the
  page with color.
- The route label changed from `MEMORY / INDEX` to `SOURCE / MEMORY`, aligning
  the card language with the first-screen task: choosing the memory source
  before entering diagnosis.
- Layout was checked so longer provider names such as `Claude Code` remain fully
  readable after the ring replacement.

Verification screenshot:

- `tools/test_reports/ui_audit/367_agent_source_memory_rings.png`

## Lesson Exercise Code Viewport Follow-Up

Lesson validation exercises now share the same code-evidence visual language as
the main code reader:

- The old plain `QTextBrowser` exercise code block has been replaced by a
  dematerialized exercise code viewport with a thin instrument header, cold
  black shell, corner ticks, side signal rail, and a faint depth grid.
- The viewport embeds the existing `CodeView`, so lesson exercises inherit
  stable line numbers, Python syntax highlighting, current-line feedback, and
  the same readable code metrics as the main evidence reader.
- Short exercise snippets are sized to show the full code whenever possible,
  avoiding unnecessary scrolling during prediction tasks.
- The visual treatment stays static and local; no additional timer is introduced
  for exercise snippets, keeping the learning task calm and low power.

Verification screenshot:

- `tools/test_reports/ui_audit/368_lesson_exercise_code_viewport.png`

## Practice Sandbox Command Header Follow-Up

The standalone practice sandbox now matches the colder command-lab language:

- The previous solid white `运行验证` button has been replaced by a transparent
  cold-white command button. It keeps the play icon and clear action label, but
  no longer breaks the black instrument surface.
- The practice header is now a painted sandbox command chamber with thin
  borders, a dot trace, a small side rail, and a subtle command line. This
  borrows the Raycast command feeling without bringing in its saturated color.
- The change is intentionally local to the command surface. Sandbox execution,
  safety checks, repair strip behavior, and output receipts are unchanged.

Verification screenshot:

- `tools/test_reports/ui_audit/369_practice_sandbox_command_header.png`

## Chat Evidence Composer Dock Follow-Up

The chat composer has been refined as a code-evidence input dock rather than a
normal text box with a send button:

- The outer composer is now a painted cold-black command surface with dot
  traces, a side route, and thin hairline rails. It stays monochrome and flat
  enough to remain Apple-like, but it no longer reads as a generic form card.
- The inner input slot exposes the active code line as a small `L12` pixel
  coordinate and a left evidence port. Hover/focus/bound states lift the rail
  locally without turning the whole panel into animated decoration.
- The send action is now an icon-first replay node with a tiny `SEND` system
  label. Accessibility still carries the Chinese command name.
- Motion is intentionally low-cost: one local 72 ms timer runs only while the
  input shell is visible and engaged, and it stops under Reduce Motion.

Verification screenshots:

- `tools/test_reports/ui_audit/370_chat_evidence_composer_dock.png`
- `tools/test_reports/ui_audit/371_chat_evidence_composer_dock_compact.png`

## Replay Branch Command Card Follow-Up

The post-explanation expansion card now behaves like a restrained replay branch
instrument instead of a colored three-button card:

- The old accent-colored icons and gradient path nodes were removed. Principle,
  alternatives, and risk expansion now use monochrome vector glyphs drawn inside
  each branch node.
- The card header uses pixel system labels (`REPLAY BRANCH`, `PATH 0/3`) while
  the Chinese teaching labels remain in the normal UI font for readability.
- The branch rail keeps a single low-contrast scan segment inspired by Raycast /
  Vercel command-route precision. Completion state becomes brighter white, not
  green/red status color.
- Motion is local and low-power: the rail owns one 92 ms timer while visible,
  exposes a deterministic phase for screenshots, and stops under Reduce Motion.

Verification screenshots:

- `tools/test_reports/ui_audit/372_explanation_branch_command_card.png`
- `tools/test_reports/ui_audit/373_explanation_branch_command_card_done.png`
- `tools/test_reports/ui_audit/374_explanation_branch_command_card_compact.png`

## Knowledge Focus Action Node Follow-Up

The concept map focus lens no longer uses a bright white primary CTA in the
middle of the reactor:

- The old `开始练习` pill was replaced by a custom painted black action node.
  It keeps the action readable, but the visual material now belongs to the
  focus reactor instead of floating above it.
- The button uses a monochrome route node, a thin side rail, and a tiny
  `ACTION`/`WAIT` pixel label. This borrows Raycast's command certainty and
  Nothing's system-label discipline without copying their brand color.
- The action is still a normal Qt button for accessibility and keyboard focus;
  only the paint layer changed.
- Tests now assert that the focus lens uses the custom action node and does not
  regress to the previous white CTA palette.

Verification screenshot:

- `tools/test_reports/ui_audit/375_knowledge_focus_action_node.png`

## Onboarding Path Advance Node Follow-Up

The first-run curriculum guide no longer uses a bright white primary button:

- The `继续` / `开始复盘` action is now a custom painted black path-advance
  node with a small route glyph, side rail, and `NEXT` / `START` pixel status.
- The guide keeps its existing tooltip, progress segments, target cutout, and
  completion behavior; only the primary action material was replaced.
- This keeps the onboarding overlay aligned with the same dematerialized
  command language as the app shell and concept focus lens, avoiding the old
  product-tour CTA look.
- Tests now assert that the guide uses the custom primary node and does not
  regress to the previous white primary button palette.

Verification screenshots:

- `tools/test_reports/ui_audit/376_onboarding_black_path_button.png`
- `tools/test_reports/ui_audit/377_onboarding_black_path_button_last.png`

## Import Issue Return Command Follow-Up

The project intake failure dialog no longer ends with a bright white return
button:

- The `回到项目入口` action is now a custom painted black return command with a
  left route node, thin rail, and `RETURN` pixel status.
- The dialog keeps its existing diagnostic signal, recovery copy, path display,
  accept behavior, and reduced-motion support. Only the CTA material changed.
- The button is intentionally wider than the old pill so the Chinese command
  remains fully readable while the pixel status stays as a small machine layer.
- Tests now assert that the dialog uses the custom return command and does not
  regress to the previous white primary button palette.

Verification screenshot:

- `tools/test_reports/ui_audit/378_import_issue_return_command_node.png`

## Settings Save Command Node Follow-Up

The local model settings dialog no longer uses a bright white save CTA:

- The `保存` action is now a custom painted black command node with a check
  glyph, thin side rail, and small `OK` pixel status. The Chinese command stays
  as the readable primary label.
- The secondary cancel action remains transparent and quiet, so the form keeps
  Apple-like hierarchy without introducing a white marketing-style button.
- The save control remains a normal `QPushButton`; only the paint layer changed,
  preserving focus, click, and config-save behavior.
- Tests now assert that the dialog uses the custom save node and does not
  regress to the previous white primary button palette.

Verification screenshot:

- `tools/test_reports/ui_audit/380_settings_save_command_node_ready.png`

## Inline Review Submit Command Node Follow-Up

The paragraph review composer no longer uses a white `提问` CTA next to the
evidence input:

- The submit action is now a custom painted cold-black command node with a
  small message glyph, side rail, and `ASK` / `WAIT` / `MORE` / `RETRY` pixel
  status.
- The Chinese action label remains the readable control text, while the pixel
  layer behaves as a compact machine state rather than decoration.
- The button stays local and static; motion remains in the existing evidence
  slot and signal components where it explains generation state.
- Tests now assert that the paragraph review submit action uses the custom
  command node and does not regress to the old white CTA palette.

Verification screenshots:

- `tools/test_reports/ui_audit/382_inline_review_submit_command_node_idle.png`
- `tools/test_reports/ui_audit/383_inline_review_submit_command_node_answered.png`
- `tools/test_reports/ui_audit/384_inline_review_submit_command_node_error.png`

## Lesson Step Command Node Follow-Up

The lesson page no longer mixes its dematerialized code and archive surfaces
with generic primary buttons:

- Exercise validation, lesson archive, and stuck-state AI assist now share one
  custom painted black command node.
- The command keeps the Chinese action as the readable label and moves machine
  state into a tiny `CHECK` / `SYNC` / `DONE` / `WRITE` / `ASK` pixel layer.
- The nodes stay static and local. Motion remains reserved for validation,
  archive, and evidence signals where movement explains state rather than
  decorating every control.
- The old primary QSS and white action icons were removed from these lesson
  actions. Tests now assert the custom command class and guard against white
  CTA regressions.

Verification screenshots:

- `tools/test_reports/ui_audit/385_lesson_validation_command_node.png`
- `tools/test_reports/ui_audit/386_lesson_archive_command_node.png`
- `tools/test_reports/ui_audit/387_lesson_assist_command_node.png`

## Practice Sandbox Run Command Follow-Up

The standalone practice sandbox no longer starts from a generic translucent
Run button:

- The `运行验证` action is now a custom painted execution node with a play
  glyph, side rail, and `RUN` / `EXEC` pixel state.
- The button remains static and restrained. The existing repair strip and run
  receipt signal still own motion because they communicate sandbox progress.
- The old exercise primary QSS and imported play icon were removed, reducing
  generic button styling in the core practice loop.
- Tests now assert the custom run command node and guard against the previous
  translucent primary-button style.

Verification screenshots:

- `tools/test_reports/ui_audit/388_practice_run_command_node_idle.png`
- `tools/test_reports/ui_audit/389_practice_run_command_node_exec.png`

## Chat Line Explain Command Follow-Up

The chat panel's selected-line quick action no longer uses a generic primary
button:

- The `解释这一行` / `解释第 N 行` action is now a cold-black line command
  node with a code-line glyph, side rail, and `WAIT` / `LINE` pixel state.
- The node stays quiet while no code line is selected, then becomes legible
  only after the left code evidence is bound.
- The old chat primary QSS, `primaryQuickBtn` object styling, and light-bulb
  icon path were removed. The quick action now belongs to the same command
  language as the replay composer and lesson/practice actions.
- Tests now assert the custom line command node and guard against the previous
  generic primary-button styling.

Verification screenshots:

- `tools/test_reports/ui_audit/390_chat_line_explain_command_node_wait.png`
- `tools/test_reports/ui_audit/391_chat_line_explain_command_node_bound.png`

## Curriculum Lesson Retry Command Follow-Up

The lesson-generation recovery card no longer asks the learner to recover from
an error through a generic primary button:

- The `重新生成当前课` action is now a custom painted retry command node with a
  compact circular glyph, side rail, and `RETRY` pixel state.
- The recovery card keeps the lesson title, failure reason, continuity copy,
  and repair signal unchanged; only the recovery action material was replaced.
- The old global primary button style and white refresh icon were removed from
  this card, so the interruption state now belongs to the same restrained
  repair-command language as chat, lesson, and practice.
- Tests now assert the custom retry command node and guard against the old
  `PRIMARY_BTN_QSS` / white-icon treatment.

Verification screenshot:

- `tools/test_reports/ui_audit/392_curriculum_lesson_retry_command_node.png`

## Day Summary Close Command Follow-Up

The single-day replay dialog no longer ends with a bright white close CTA:

- The `关闭` action is now a custom painted completion command node with a
  compact check glyph, side rail, and `DONE` pixel state.
- The `重新生成` action remains secondary, while closing the replay reads as a
  quiet completion command instead of a marketing-style primary button.
- The old day-summary primary QSS and dark check icon were removed from the
  dialog, keeping the calendar replay surface aligned with the same cold-black
  command language used by chat, lesson, practice, and recovery flows.
- Tests now assert the custom close command node and guard against the old
  white CTA palette.

Verification screenshot:

- `tools/test_reports/ui_audit/393_day_summary_close_command_node.png`

## Debt Insight Settings Command Follow-Up

The knowledge-debt insight banner no longer routes missing model setup through
a generic secondary settings button:

- The `打开设置` action is now a custom painted model-link command node with a
  compact link glyph, side rail, and `LINK` pixel state.
- The button only appears in the config-missing state and stays visually
  subordinate to the evidence/risk signal and setup copy.
- The old settings icon and global secondary button QSS were removed from this
  banner, so the setup gate now matches the same cold-black command language as
  the rest of the learning and recovery flow.
- Tests now assert the custom settings command node and guard against the old
  generic secondary-button styling.

Verification screenshot:

- `tools/test_reports/ui_audit/394_debt_insight_settings_command_node.png`

## Curriculum Regenerate Command Follow-Up

The curriculum top bar no longer exposes full-course regeneration as a generic
secondary button:

- The `重新生成课程` action is now a custom painted cold-black curriculum command
  node with a small circular regenerate glyph, side rail, and `REGEN` / `WAIT`
  pixel state.
- The decoupled reference logic is Raycast's command certainty, Nothing's
  machine-facing micro label, and Apple's restrained hierarchy. The treatment
  intentionally drops color gradients, broad glow, and decorative motion.
- The node stays static because the nearby handoff rail and lesson signal
  already own motion. This keeps regeneration available without making the
  lesson cockpit feel like every control is animated.
- The old refresh SVG icon and border-button QSS were removed. Tests now assert
  the custom command node, accessible name, and click emission.

Verification screenshot:

- `tools/test_reports/ui_audit/395_curriculum_regenerate_command_node.png`

## Day Summary Regenerate Command Follow-Up

The day replay dialog no longer mixes a cold-black close command with a legacy
refresh secondary button:

- The `重新生成` action is now a custom painted replay command node with a
  compact regenerate glyph, side rail, and `REGEN` / `WAIT` pixel state.
- The command is deliberately quieter than the `关闭` completion node, keeping
  Apple-like hierarchy while borrowing Raycast's command certainty and
  Nothing's machine-facing status label.
- No new timer was added. The single-day evidence strip already owns motion, so
  the bottom actions stay static and local instead of making the whole dialog
  feel animated.
- The old refresh SVG icon and calendar secondary-button QSS were removed.
  Tests now assert the custom command node, accessible name, and click emission.

Verification screenshot:

- `tools/test_reports/ui_audit/396_day_summary_regenerate_command_node.png`

## Lesson Paragraph Review Command Follow-Up

The lesson reading surface no longer repeats a generic icon-bordered `问这一段`
button under every paragraph:

- The paragraph review action is now a compact cold-black review node with a
  small speech glyph, side rail, and `ASK` / `WAIT` pixel state.
- The treatment keeps the paragraph body as the visual priority. It borrows
  Raycast's precise command affordance and Nothing's micro status label, but
  drops the old `message-circle` icon, border-button QSS, and any extra motion.
- This is a high-frequency reading control, so the effect is intentionally
  smaller than lesson/archive commands. Hover only lifts the local rail and
  border brightness.
- Tests now assert the custom review node, accessible name, no old icon-button
  styling, and that clicking still emits the original paragraph markdown.

Verification screenshots:

- `tools/test_reports/ui_audit/397_lesson_paragraph_review_command_node.png`
- `tools/test_reports/ui_audit/398_lesson_paragraph_review_command_node_closeup.png`

## Lesson Action Dock Ask Command Follow-Up

The bottom lesson closure dock no longer pairs a cold-black archive command with
a legacy secondary `问 AI` button:

- The `问 AI` action now uses the shared lesson command node in a compact `ask`
  mode, with the same black material, side rail, speech glyph, and `ASK` pixel
  state as the rest of the lesson command system.
- The command remains visually lighter than `归档并继续`, preserving the dock's
  hierarchy: ask is an optional replay branch, archive is the closure action.
- The old `message-circle` icon and lesson secondary-button QSS were removed
  from the dock. No motion was added because the archive path already provides
  the local learning-route signal.
- Tests now assert the custom command mode, accessible name, old-style removal,
  and unchanged ask / complete signal emission.

Verification screenshot:

- `tools/test_reports/ui_audit/399_lesson_action_dock_ask_command_node.png`

## Lesson Exercise Hint Receipt Follow-Up

The validation exercise no longer reveals hints through a legacy text-link
button with a light-bulb icon:

- The `卡了? 看提示` action is now a low-priority cold-black hint receipt with a
  small lamp glyph, side rail, and `HINT` / `READ` pixel state.
- The receipt expands in place after click, keeping the hint inside the exercise
  surface instead of turning it into a separate bright CTA or animated element.
- The design keeps the submit command and code viewport as the main hierarchy.
  This follows the selective-motion rule: validation signals can move, but
  helper receipts stay static and readable.
- The old `light-bulb` icon path and text-link QSS were removed from the
  exercise surface. Tests now assert the custom hint node, accessible name,
  revealed hint copy, tooltip, and accessibility description.

Verification screenshots:

- `tools/test_reports/ui_audit/400_lesson_exercise_hint_command_node_idle.png`
- `tools/test_reports/ui_audit/401_lesson_exercise_hint_command_node_revealed.png`

## Onboarding Skip Command Follow-Up

The first-run curriculum guide no longer pairs its black path-advance button
with a legacy secondary `跳过` control:

- The `跳过` action is now a quiet cold-black exit command with a small cross
  glyph, side rail, and `SKIP` pixel state.
- The skip node is deliberately dimmer and narrower than `继续` / `开始复盘`,
  preserving the onboarding hierarchy while keeping the tooltip in one visual
  system from the user's first guided moment.
- No motion was added. The overlay field and focus frame already carry the
  guide's movement, so the exit command stays static and low-power.
- The old guide secondary-button QSS was removed. Tests now assert the custom
  skip command, accessible name, old-style removal, and that clicking skip
  still marks onboarding as seen.

Verification screenshots:

- `tools/test_reports/ui_audit/402_onboarding_skip_command_node.png`
- `tools/test_reports/ui_audit/403_onboarding_skip_command_node_closeup.png`

## Inline Review Collapse Command Follow-Up

The paragraph follow-up composer no longer pairs the black `提问` command with
a legacy secondary `收起` button:

- The `收起` action is now a quiet collapse command node with a small retreat
  glyph, side rail, and `HIDE` / `WAIT` pixel state.
- The node is intentionally lower contrast than `提问`, keeping collapse as a
  secondary escape while preserving one coherent command language inside the
  inline review row.
- No timer or motion was introduced. The input slot and replay signal already
  own movement when evidence is being generated.
- The old inline secondary-button QSS was removed. Tests now assert the custom
  collapse node, accessible name, old-style removal, and unchanged cancelled
  signal emission.

Verification screenshot:

- `tools/test_reports/ui_audit/404_inline_review_collapse_command_node.png`

## Knowledge Tree Back Command Follow-Up

The concept repair map no longer routes back to code/chat through a legacy
icon-secondary button:

- The `回到代码 + 聊天` action is now a cold-black return command node with a
  small back-route glyph, side rail, and `BACK` / `WAIT` pixel state.
- The command sits inside the overview instrument panel, so moving between
  concept repair and code/chat feels like following a repair route rather than
  pressing a generic desktop button.
- The old `message-circle` icon and knowledge secondary-button QSS were removed
  from this entry. Concept ledger tree icons remain unchanged in this slice
  because they serve row identification rather than command affordance.
- Tests now assert the custom back command, accessible name, old-style removal,
  and unchanged `back_to_main` signal emission.

Verification screenshot:

- `tools/test_reports/ui_audit/405_knowledge_tree_back_command_node.png`

## Settings Cancel Command Follow-Up

The local model settings dialog no longer pairs its black `保存` command with a
legacy link-style `取消` button:

- The `取消` action is now a low-priority cold-black exit command with a small
  cross glyph, side rail, and `CANCEL` / `WAIT` pixel state.
- The save action remains the stronger `OK` node, preserving the form hierarchy:
  cancel exits, save commits the model route.
- No motion was added. The model-link signal already owns the settings dialog's
  state movement, while bottom actions stay static and readable.
- The old secondary-link QSS was removed. Tests now assert the custom cancel
  command, accessible name, old-style removal, and unchanged reject behavior.

Verification screenshot:

- `tools/test_reports/ui_audit/406_settings_cancel_command_node.png`
