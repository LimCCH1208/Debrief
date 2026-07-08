# Premium Reference Matrix

Date: 2026-07-07

Purpose: reset the Debrief UI bar from "future-looking decoration" to a
finished product system that can stand beside Codex, Cursor, Linear, Raycast,
Spline, Vercel, and Nothing without feeling cheap.

## Reference Breakdown

| Reference | What to learn deeply | Debrief translation | What to avoid |
| --- | --- | --- | --- |
| Codex | Agentic coding command center, parallel worktrees, engineering task state, review/commit handoff. | Debrief should feel like a code-memory mission control: source agents, local index, diagnosis, lesson route, and archive write-back are one working system. | Do not turn agent activity into decorative sci-fi dashboards. |
| Linear | Noise reduction, dense product rows, precise IDs, thin dividers, workflow states, human + agent handoff. | IDE and ledger surfaces should be flat, text-first, row-based, and state-dense. Use dots, hairlines, and clear labels instead of decorative frames. | Do not turn every panel into a glowing module. |
| Cursor | Code viewport dominance, AI command chrome staying secondary, split-pane work rhythm. | Code, exercise, chat, and review surfaces should feel like one working IDE, not separate marketing cards. | Do not let concept art compete with code. |
| Raycast | Command speed, keyboard-first confidence, extremely clear action targets, restrained motion around focus. | Project entry, chat composer, run button, and route controls should read as fast command surfaces. | Do not make buttons look like sci-fi props. |
| Spline | Interactive 3D and depth become premium when tied to direct manipulation and real object tangibility. | Use depth only for concept DNA, project memory orbits, and selected knowledge nodes where hover/selection changes meaning. | Do not apply 3D to every list, editor, or receipt panel. |
| Vercel | Developer infrastructure language: monochrome hierarchy, CLI snippets, topology, sharp platform sections. | Evidence routes, sandbox status, project import, and agent handoff should feel like infrastructure traces. | Do not use generic rainbow gradients or soft stock-like glow. |
| Nothing | Pixel/system typography, industrial restraint, product-first empty space, memorable hardware-like signals. | Pixel labels are identity markers for system codes such as source, route, node, receipt. Chinese teaching text stays normal UI type. | Do not pixelize body copy or cover screens in dot effects. |

## Debrief Zone Mapping

| Zone | Primary references | Visual rule |
| --- | --- | --- |
| IDE workbench: code, exercise, chat, inline review | Codex + Cursor + Linear | Quiet surfaces, thin borders, dense rows, no corner chrome, no ambient gradients. |
| Project memory index | Linear + Vercel + Nothing | Searchable recall rows with memorable protocol glyphs and concise project signatures. |
| Knowledge tree / concept repair | Linear + Spline + Nothing | Ledger first; depth and DNA motion only for selected concept focus. |
| Agent/project intake | Codex + Cursor + Raycast + Vercel | Command-first entry with one premium source graph, not many decorative cards. |
| Empty states / onboarding | Raycast + Nothing + Apple | Strong headline, one route preview, one action, no template-looking feature grid. |

## Quality Gates

- Every surface must pass a "screenshot crop" test: a small crop should still
  look finished, aligned, and intentional.
- Every full page must pass a "scene test": if the page is viewed without any
  product explanation, its main object, rhythm, and negative space should still
  read as a deliberate composition worth looking at.
- Every page must also pass a "single-page gallery" test: cropped away from the
  rest of the app, it should still feel like a complete, appreciable product
  scene rather than a collection of controls.
- Motion appears only for live work, hover/focus, import, generation, running
  sandbox, or selected concept focus.
- 3D/depth appears only where the object is semantic: project memory, concept
  nucleus, path orbit, or handoff route.
- Gradients must be material or lighting, not decoration. Use low-saturation
  near-black, white, graphite, cold blue-gray, and occasional muted metal tones.
- Pixel typography is a product identity layer, never the main reading layer.
- If two adjacent panels both have a frame effect, one of them is wrong.

## Applied In This Pass

- The practice sandbox was pulled back toward Cursor/Linear: corner frames,
  scan rails, vertical device strips, 3D node gradients, and decorative `RUN`
  labels were removed.
- A local `_paint_source_field_surface` helper now gives practice surfaces one
  shared premium base: quiet fill, hairline edge, and optional active state.
- Run, repair, output, editor, and sandbox frames now rely on text, dots, and
  thin separators instead of cockpit-style chrome.
- The knowledge repair surface now follows the same rule: overview, DNA strip,
  concept stage, empty ledger, and ledger rows use quiet product planes while
  the selected Concept Reactor remains the single allowed focal object.
- The lesson page now treats the whole learning flow as one scene: a cockpit
  signal map anchors the page, code evidence rows form the working route,
  paragraph reviews stay calm, and validation/archive paths carry the only
  motion-like depth cues.
- Lesson explanation paragraphs now read as black-field coordinates rather than
  stacked content cards: default paragraphs keep only a faint reading spine,
  text, and the small review node, while hover or inline review expands a
  restrained local surface.
- Lesson validation now behaves like a black-field verification bench rather
  than a nested course form: exercise status nodes, the answer source slot,
  grading signal, and validation path use short coordinate lines, square ports,
  and sparse nodes so the code remains the main object.
- Lesson closure now behaves like a command runway instead of a bottom action
  card: ask/archive buttons, write-back receipt, and the evidence-validation-
  archive path use transparent command nodes, short topology lines, and
  monochrome receipt motion with no large gradient bands.
- Lesson stuck-state handoff now follows the same command runway language:
  the retry-capped "ask AI" card drops its nested panel, leaving only a
  black-field handoff route, sparse stuck/thinking/AI nodes, and one local
  command glyph.
- The agent discovery entry now opens as a project-memory intake scene:
  Raycast-like command hierarchy on the left, a Vercel/Spline-inspired source
  graph as the single hero object, and unified agent source apertures instead
  of pasted provider logos.
- The code workbench now treats source code as the primary object: file index,
  route strip, empty intake, header, and editor viewport share one quiet dark
  source viewport, while the selected line carries the only cursor-like signal.
- The code evidence reader now moves closer to Cursor/Linear restraint:
  viewport, gutter, file index, route strip, and header shed their remaining
  gray selection slabs in favor of black-field coordinates, hairline spines,
  subtle cold-white read signals, and sparse status nodes so code remains the
  main object instead of a decorated editor screenshot.
- The curriculum path now treats navigation as a quiet learning route: project
  handoff, progress, part headers, lesson rows, sidebar states, and retry
  commands share one dark surface language, while the selected lesson remains
  the single route signal.
- The curriculum sidebar now removes the last list-card residue: inactive
  lessons become coordinate rows made from hairline dividers, dim source nodes,
  and sparse evidence marks, while only the current/hovered lesson receives a
  faint surface and cold aperture glow.
- Curriculum navigation now gives lessons enough room to breathe: the sidebar
  uses wider graphite route rows, larger source glyphs, and a bowed progress
  surface so the course path reads like a deliberate learning route rather than
  a cramped tab list.
- Curriculum empty/generating/error sidebar states now use `_SidebarStateField`
  source fields rather than state-card/badge-fill language, so the same
  hard-edge diagnostic rail appears before and after lessons are generated.
- Curriculum lesson navigation now uses source-route rows in code as well as
  visuals: `LessonRouteRow`, `_lesson_rows`, and `source_route_surface` replace
  the old row-card/product-surface wording, so the long-lived lesson sidebar is
  an IDE route index rather than a set of course cards.
- The main shell now uses one quiet bottom command dock instead of stacked
  sci-fi chrome: navigation carries the active cold light point, while status
  and evidence progress collapse into a low-profile system information line.
- The chat replay surface now behaves like a focused code-evidence lens:
  empty state, quick explain command, composer, send control, and generation
  signal share one translucent dark product field instead of corner-frame
  prototypes or command labels.
- The chat composer now behaves less like a form dock and more like an
  evidence-bound command interface: quick explain, route strip, input port,
  send node, and scope chip shed heavier slabs in favor of transparent
  hairlines, circular cold-light ports, and low-power pulses that only appear
  around hover, focus, or a bound code line.
- The settings dialog now presents model setup as a local route calibration
  scene: connection status, field slots, and save/cancel commands share one
  quiet translucent surface, with API-key state shown as a precise link node
  rather than a generic form warning.
- The replay calendar now reads as a time-orbit scene rather than a report:
  metrics, signal curve, heatmap ledger, empty trail, and day-summary commands
  use the same translucent dark field, with activity carried by one restrained
  monochrome timeline.
- Project intake failures now behave like recoverable route diagnostics:
  failure copy, local path, recovery path, return command, and intake signal
  share one quiet dark field so an error state still feels like part of the
  product memory system.
- The first-use onboarding overlay now behaves as a route-aperture layer:
  the selected lesson is framed by hard-edged source brackets, the guide panel
  uses a low-opacity source field with micro-grid context, and the relation
  line is a straight IDE-like protocol path instead of a rounded tooltip scene.
- The first-open Agent entry now uses a unified source-wafer icon system:
  Claude Code, Codex, Cursor, VS Code, and Hermes read as distinct memory
  apertures inside one protocol, while the page surfaces retreat from gray
  slabs back into low-opacity black fields and hairline signals.
- The selected-project diagnosis area now stands as a black-field review
  field: the outer slab is replaced by a near-black scene, the learning source
  carries the focal light, and the launch command reads as a restrained gate
  rather than a raised action card.
- The shared project-intake dock now behaves like a low-power local-source
  runway: the old corner frame and heavy DNA lines give way to a black field,
  finer data rails, smaller hoverable source nodes, and a single page-level
  drag command.
- Secondary project memories now read as black-field route indexes rather than
  gray list cards: project copy, evidence glyph, date, launch gate, and trace
  rail sit in one quiet Linear-like memory row.
- Secondary project memory rows now use `ProjectMemoryRoute` as the internal
  design object: the old card name remains only as a compatibility alias,
  while the visible route uses hard-edged source fields, bracketed corners,
  and a hover-only low-power trace pulse.
- The Agent entry source graph now reads as a dematerialized topology field:
  the outer module chrome is reduced to a near-invisible boundary while the
  memory nodes, dotted space, and source route carry the page's first signal.
- The Agent hero source graph now drops the remaining card-like backing:
  Claude/Codex/Cursor/local/review nodes float directly in the black field with
  hairline topology, sparse pixel dust, and a low-power data wave so the first
  screen reads as one dematerialized project-memory space rather than text plus
  an inserted illustration.
- Agent source selection now reads as black-field source nodes rather than
  gray product cards: the source aperture, provenance rail, project-count ring,
  and active route line sit on a near-black plane with only local light and
  hairline depth.
- Agent source selection is now implemented as `AgentSourceCell`, not
  `AgentCard`: the provider chooser follows Raycast/Cursor command-cell
  discipline with hard-edged fields and source-cell state naming.
- The rest of the Agent entry now follows that same hard-edge rule: the hero
  source graph, debrief agent core, selected-project diagnosis field, diagnosis
  launch gate, and empty memory panel use source-field drawing with no rounded
  material helper or scrollbar radius residue.
- Cached Agent PNGs now mirror the first-open source aperture language instead
  of falling back to letter badges: each provider uses the same hard-edged
  source lattice, dot field, protocol code, and fine-line sigil system as the
  Agent selection row. The latest pass removes cached PNG circle/arc/rounded
  shell drawing and keeps the icon family monochrome enough to sit beside
  Nothing/Raycast-style command surfaces.
- The global app shell dock now dematerializes further into a transparent
  command runway: the old filled capsule gives way to hairline boundaries,
  sparse signal dust, a low-power route signal, and active source apertures that
  echo the Agent source aperture language without adding page-level spectacle.
- The project-memory entrance now reuses the exact source-aperture family from
  the Agent source cells: both the shared project-intake dock and the bottom
  `agent` navigation entry drop generic square/robot marks in favor of
  hard-edged source apertures, fine-line source nodes, and tiny low-power motion
  cues.
- The Agent hero now carries the same source-aperture image language as the
  project-memory page itself: Claude Code, Codex, Cursor, local, and review
  nodes appear as hard-edged protocol apertures in the topology field rather than
  generic constellation dots.
- The practice sandbox now behaves like a code lab bench rather than a framed
  desktop panel: the editor viewport, run command, output receipt, and
  verification rail share near-black planes, low-power grid lines, and a single
  state line.
- The knowledge-debt banner now reads as a black-field insight signal instead
  of a gray notification card: setup, generation, summary, and expanded debt
  evidence share one low-light strip with a quiet diagnostic graph.
- The concept mastery panel now reads as a black-field learning ledger rather
  than a gray list card: metric nodes, mastery rail, selected concept row, and
  empty evidence intake share one dematerialized concept-index surface.
- The concept panel internals now enforce that ledger language in code:
  source ports, list selection, panel fields, status recounting, and list QSS
  use hard-edged source geometry without material, radius, badge, or card
  naming residue.
- The knowledge tree now removes the last source-level product/card naming:
  overview, Concept DNA, selected focus lens, repair stage, empty ledger, and
  ledger rows share `_paint_source_field_surface`, a stable near-black field
  with hard edges and source brackets rather than translucent tiles.
- Inline paragraph review now behaves as a black-field question node rather
  than a bright form drawer: the input slot, submit/collapse commands, answer
  receipt, and recovery path share one low-light paragraph-evidence plane.
- Explanation expansion now reads as a black-field branch path instead of
  three raised cards: the replay rail, branch commands, completion state, and
  compact layout share one dematerialized route surface.
- Day replay details now use a black-field replay surface rather than gray
  dialog panels: the hero metrics, generated summary, generation state, and
  recovery node share one low-light evidence field.
- Agent entry source selection now gets a stronger first-open signal: the hero
  topology uses wider grazing-light planes and sparse black-field texture, while
  each Agent source cell expands into a larger protocol node with a more legible
  source aperture, fine lattice, local light band, and hover-only activity.
- Global theme defaults now use a black-field control floor rather than
  charcoal desktop widgets: token surfaces, lists, text inputs, scrollbars, and
  primary/secondary commands share near-black planes, transparent hit targets,
  and restrained hairline intent states.
- Global dark bases now avoid dead pure black: the shared shell background,
  major page paints, dialogs, navigation, status rails, and concept ledger use a
  graphite black-field token so Cursor/Codex-style code surfaces keep visible
  depth without turning into blue-gray chrome.
- Codex/Cursor alignment is now explicit across more than the entry page:
  Agent discovery uses a mission-control source field with Codex/Cursor/local
  lanes and one debrief agent core, the selected-project diagnosis surface
  replaces the old five-point radar with a task-route command center, empty
  project intake drops its perspective stage in favor of route traces, and
  lesson loading/error states use the same black-field lesson-route agent core
  instead of an isolated learning-graph card.
- Agent source icons now move away from circular badge/logo language toward
  Cursor/Raycast-like source command chips: each agent is rendered as a thin
  terminal port with corner brackets, provider sigil, command lanes, and one
  tiny moving source point, while the surrounding source cell becomes a lighter
  Linear-style command unit rather than a raised product tile.
- Project archive rows now continue the same route language below the diagnosis
  panel: the archive header drops its filled capsule, project rows become
  low-opacity memory routes with a left spine and short hairlines, and the
  replay command becomes a transparent route gate instead of a raised button.
- The shared project-intake dock now follows the same source-port runway as
  the Agent chips: the circular aperture and planet/tool-tip language are
  replaced by a bracketed intake port, tiny moving source point, low-opacity
  shell, and thin route nodes so dragging a project reads as a code-memory
  command rather than a decorative sci-fi object.
- The global shell now carries that language beyond the entrance page:
  bottom navigation, live status, evidence progress, and XP rank all move from
  circular glows and widget capsules into one bracketed source-port runway with
  straight Linear-like evidence lines and motion only on the active command.
- The full empty project intake state now follows the same rule beyond the
  entry hero: DropZone route nodes use bracketed source ports and square
  micro-signals, while the shared ProjectIntakeSignal removes its old radial
  glow and drifting circular nodes in favor of low-power code-memory rails.
- The curriculum path now inherits the same shell language: lesson-list number
  orbits, top handoff nodes, progress ticks, and row evidence marks become
  bracketed source-port nodes and square micro-signals, so the course sidebar
  reads as a precise learning command path instead of a separate card system.
- Lesson flow checkpoints now follow that same source-port grammar: the
  understanding/validation/archive stepper, answer-validation rail, and grading
  answer slot drop circular orbits and radial glow fields in favor of bracketed
  black ports, straight evidence lines, and square scan points that keep code
  and lesson text visually dominant.
- Lesson closure and recovery commands now use the same restrained command
  grammar: ask/archive/assist buttons, archive receipts, and stuck-state handoff
  paths replace circular command dots and hover glow with bracketed source
  ports, square write-back nodes, and black-field rails, staying quiet enough
  for code and lesson text to remain dominant.
- Project intake failure now follows the same non-orbital source-port standard:
  the import issue dialog replaces its central spherical diagnostic core with a
  LOCAL / EVIDENCE / ROUTE lattice, bracketed ports, square scan points, and
  direct recovery copy.
- Model settings now follow that same local-infrastructure standard: save and
  cancel commands, model-link status nodes, live pulse, and field-slot glyphs
  drop circular glow nodes in favor of bracketed source ports and square
  calibration pixels.
- The chat workbench now carries the same IDE-grade source-port language:
  explain-line quick actions, evidence-bound composer rails, route steps, and
  send command controls replace circular glow nodes with bracketed black ports,
  square micro-signals, and a single low-cost line pulse for focused input.
- The code reader now treats local code as the primary source viewport:
  empty evidence intake, file index status, route strip nodes, viewport header
  marks, and selected-line evidence drop radial nodes in favor of bracketed
  source ports and square scan marks that sit inside a Cursor/Codex-like editor
  frame.
- The code workbench now removes the last rounded control residue: source
  surfaces own their black field, viewport and index shells gain hard brackets,
  and tree/scrollbar QSS no longer uses border-radius language.
- The practice sandbox now completes the code-learning loop in the same visual
  system: run command, repair path, sandbox receipt, output intake, header
  status, and validation bench all drop circular status bulbs and radial fields
  for bracketed source ports, square pulses, and low-power line motion.
- Explanation and chat-generation states now share that same replay language:
  branch expansion choices, progress rail, selected-line repair lens, and AI
  replay signal replace circular branch nodes, helix bulbs, and radial ambient
  fields with bracketed source ports, rectangular scan frames, and restrained
  route motion.
- Inline paragraph review now uses the same source-port standard inside the
  teaching surface itself: submit/collapse commands, question slot glyph,
  generation path, and recovery route drop radial glow and circular nodes for
  bracketed ports, square micro-signals, and quiet Cursor/Codex-like evidence
  rails.
- Global AI generation waiting states now follow the same low-power protocol:
  the ThinkingIndicator stage rail, knowledge-DNA signal core, and repair queue
  replace circular bulbs, perspective slabs, and ambient waiting glow with
  black-field source ports, square scan pixels, and thin evidence rails.
- AI generation queues must be data-bound, not decorative: DeepSeek skeleton,
  lesson detail, grading, and retry workers emit progress events while they
  connect, receive chunks, parse JSON, and write cache; ThinkingIndicator,
  curriculum state copy, and the shell status line subscribe to those events.
- Replay calendar and day-summary details now use that standard end to end:
  close/regenerate commands, summary metrics, historical signal strip, heatmap
  summary marks, recovery route, single-day evidence rail, and empty trail
  replace circular indicators and radial day glow with bracketed source ports
  and square replay pixels.
- Knowledge-debt insight banner now follows the same top-of-workbench rule:
  the setup command, compact debt signal, generating pulse, and banner field
  replace round link nodes and radial ambient glow with source ports, square
  signal pixels, and a quiet evidence strip that can sit above code. Its
  command and banner paint paths now use source-field naming rather than
  generic material language.
- Code/chat/practice repair context ribbon now uses the same evidence rail:
  project memory, code evidence, AI Q&A, and practice solidification nodes drop
  circular status bulbs for bracketed source ports and square route pulses.
- Project-to-curriculum transition now uses the same source-port handoff:
  the app-shell transfer stage, step rail, active handoff pulse, and project
  switch label drop circular status nodes for bracketed black ports, square
  scan pixels, and quiet code-memory route language.
- Project transition now tightens from source-field staging to source-line
  handoff: the transfer frame, stage chamber, project route diagram, and
  previous-project label use square containers, bracket corners, and orthogonal
  route segments instead of rounded shells or curved handoff paths.
- First-run onboarding now follows the same black-field guidance protocol:
  guide glyphs, next/skip commands, tooltip progress, target relation lines,
  and focus frames replace radial guide haze and circular target dots with
  bracketed source ports, square scan pixels, and thin route lines.
- Concept mastery panel now uses the same knowledge-ledger source language:
  metric cards, mastery rail, empty evidence trace, ambient path particles,
  and mastered-state glyphs drop radial concept fields and circular status
  nodes for square ports, scan pixels, and check-square completion marks.
- Curriculum recovery surfaces now follow that command protocol too:
  lesson-generation failure signals, current-lesson retry, and full curriculum
  regeneration commands drop DNA bulbs, ellipse fields, circular buttons, and
  round retry arcs for square repair ports and low-power scan pixels.
- Lesson-generation recovery now reads as a repair route instead of a repair
  card: `LessonRepairRoute` and `LessonRepairSignal` use orthogonal source
  lines, square command states, and route-local copy while preserving the left
  lesson index.
- Lesson reading controls now carry the same source evidence language:
  paragraph review, exercise hints, code evidence glyphs, and code reference
  rails replace circular command dots, round hint arcs, and glow-state naming
  with bracketed ports, square scan pixels, and signal-state motion.
- Lesson empty/loading surfaces now keep the same entry protocol:
  lesson intake paths and state-panel hover fields replace circular empty
  nodes and radial background haze with source ports, square scan pixels, and
  thin horizontal signal sweeps.
- The project-memory and knowledge-repair pass now explicitly goes beyond the
  entry hero: agent source graph, empty memory trace, project archive rows,
  project replay gates, diagnosis source field, knowledge overview, concept
  DNA strip, focus reactor, repair stage, and concept ledger nodes all use the
  same bracketed source-port frames and square scan pulses instead of mixed
  circular apertures, planet dots, or radial wash.
- The app-shell navigation layer now follows that rule as a persistent global
  object, not an entrance-only treatment: the Debrief mark, route strip,
  active view node, command buttons, and shell dust use scan pixels and
  bracketed source ports instead of circular route dots or decorative lenses.
- The bottom shell now removes the last rounded badge/status residue:
  the Debrief mark is a hard-edged pixel source aperture, and
  `ShellStatusRail` uses `_paint_source_floor` with square evidence nodes
  instead of material naming, rounded status spines, or radius-based ports.
- The editable code viewport now inherits the same Cursor/Codex evidence
  language at the pixel level: the current line signal is a square source
  port with a thin evidence beam, not a round glow dot beside the code.
- Editable code scrollbars now use straight source rails with hover-only
  brightness, removing rounded viewport chrome from the primary coding surface.
- Code reading and editing now share a calibrated Cursor/Codex graphite
  viewport: `CodeView` and `CodeEditor` use `theme.EDITOR_BG_QSS` for the
  working code canvas, keep the app shell black around it, and rely on quiet
  read lines, sparse source pixels, and a bound current-line signal instead of
  pure-black canvas fills or decorative perspective grids.
- The practice-readiness placeholder now stands on its own as a black-field
  proof path: the former gray card, perspective floor, and colored mini-panels
  become source ports, square signal pixels, and one quiet code-proof route.
  Its container is now `_readiness_field`, and the preview signal uses hard
  rectangular clipping rather than rounded placeholder-card geometry.
- The knowledge repair focus surfaces now remove their last capsule/orbit
  residue: the post-practice outcome and concept focus lens now read as source
  traces and field frames instead of rounded sci-fi badges or decorative
  orbital shells.
- Day replay regeneration now follows the same square route language: the
  circular refresh arc becomes a straight replay path with source pixels, so
  summary recovery actions no longer import generic app-icon chrome.
- The standalone knowledge-debt map now follows the same source-field rule:
  the old learning-orbit/planet treatment is replaced by fixed debt-vector
  ports, rectangular field frames, square route pulses, and muted DNA traces,
  so debt diagnosis reads as a precise code-memory instrument instead of
  decorative space UI.
- Debt map paint paths now use hard-edged source fields in code as well:
  rounded rectangles and generic material naming are removed from compact,
  full, core, depth, and lattice states.
- The shell learning pulse now uses source-field naming for its compact XP
  surface, keeping the persistent app chrome aligned with the same black-field
  language as the heavier lesson and debt-map views.
- This pass also hardens the non-entry surfaces: the selected-project
  diagnosis now reads as a `REVIEW FIELD`, the code evidence index uses
  Cursor/Linear-like scan rows instead of soft selection slabs, and debt-map
  repair pulses are named and tested as route traces rather than ambient
  glow. Source tests now guard Agent Discovery, Code Panel, and Debt Map
  against `orbit` / `glow` language returning.
- The next source-line sweep carries that standard through the learning loop:
  curriculum project handoff, sidebar state signals, project transition steps,
  repair context, concept mastery, practice repair actions, and single-day
  replay evidence now use source-line/source-field language. The transition,
  repair ribbon, and day replay evidence strip also shed rounded material
  shells for harder black-field rectangles, so the main workflow reads more
  like a Codex/Cursor instrument than a generic dashboard.
- Shared fallback icons now follow the same product language. When Lucide SVG
  assets are absent, `icon_loader` draws square source-port glyphs, broken
  route marks, and fine-line command symbols rather than circles, arcs,
  rounded gear shapes, or generic chat bubbles. This keeps menus, navigation,
  concept status, and knowledge-tree rows aligned with the Nothing/Vercel
  micro-circuit layer.
- Project drag intake now starts in that same language: `ProjectIntakeSignal`
  and `DropZone` use hard-edged source fields, square route ports, and a
  bracketed local-source runway rather than dock/capsule affordances. The first
  manual action in the app therefore feels like a code-memory instrument, not a
  generic upload panel.
- Project intake signal paint now uses `source_field` naming for its black
  route wash, removing the last generic material term from the drag/drop entry
  path.
- Model setup now follows the same rule: Settings uses source input slots,
  hard-edged save/cancel command nodes, and square model-link ports instead of
  rounded material fields or soft form buttons. The local API key path now
  reads as a precise infrastructure route rather than a preferences dialog.
- Settings paint paths now use `_paint_source_field_surface`, removing the last
  generic product-surface naming from the trust-link dialog so implementation
  language matches the visual system.
- Project import failures now stay inside the same source-field system:
  unreadable folders, missing evidence, the diagnostic rail, and the return
  command use square ports, flat command lines, and hard-edged recovery fields
  instead of alert-card rounding. Error recovery therefore remains part of the
  project-memory instrument rather than a generic modal interruption.
- Import failure diagnostics now use an evidence lattice:
  LOCAL, EVIDENCE, and ROUTE sit as hard-edged source ports connected by
  orthogonal protocol lines, so failed intake reads like a Cursor/Vercel
  infrastructure trace instead of an illustrative sci-fi object.
- AI waiting and generation states now carry that standard across the product,
  not only at the entrance: `ThinkingIndicator` uses hard-edged black fields,
  thin source traces, square scan ports, and a low-power moving read line for
  course generation, lesson preparation, and answer grading. The result reads
  closer to a Codex/Cursor workbench state than a separate loading card.
- Generation waiting states also remove the old fallback icon lane:
  `ThinkingIndicator` now depends on the signal core, stage rail, repair queue,
  and source tip field only, keeping the waiting experience inside the same
  restrained lab-console system instead of slipping back into decorative
  loading artwork.
- Chat replay generation now follows the same high-frequency workbench rule:
  the old helix/perspective signal is replaced by a hard-edged source trace,
  flat scan field, square replay ports, and straight command lines. Asking AI,
  waiting for a replay, and recovering from an interruption therefore share
  the same precise code-memory language instead of switching to a sci-fi card.
- The practice sandbox now uses the same hard-edged verification field:
  command header, run button, repair strip, code input, output receipt, and
  empty/syntax states shed the remaining rounded lab surfaces for black-field
  rectangles, bracketed ports, and straight verification lines. The hands-on
  learning loop now stays visually continuous with code and chat.
- The knowledge tree now follows the same source-field discipline:
  overview, concept DNA strip, focus lens, repair stage, empty ledger, and
  selected ledger rows shed rounded progress pills and circular command
  strokes for hard-edged rectangles, square source ports, and fine evidence
  lines. Concept repair now reads as a precise learning ledger, not a dashboard.
- Knowledge-tree list chrome now removes the last border-radius residue:
  concept rows and scrollbars use straight source rails, matching the
  Cursor/Linear-like ledger treatment instead of platform-default rounded bars.
- Replay history now follows the hard-edged memory-field rule as well:
  calendar heat cells, replay signal strips, day-summary surfaces, recovery
  states, and empty trail intake use square cells, source ports, and straight
  memory lines instead of rounded contribution tiles or soft report cards.
- Single-day replay failure states now keep that rule in code naming too:
  `_DaySummaryRecoveryField` and `_summary_error_field` preserve the failed
  generation path inside the same evidence plane, with source ports and
  hard-edged recovery copy instead of a detached alert surface.
- Replay calendar internals now carry the same naming discipline across the
  whole page: metric rails, signal strips, heatmap shell, day-summary surfaces,
  command buttons, and empty trail use source-field/source-label language
  without product-material, rounded, badge, or generic card residues.
- Knowledge-debt insight prompts now follow the same command-field rule:
  setup, generating, summary, and expanded evidence states use hard-edged black
  fields, square diagnostic ports, and straight setting routes instead of
  rounded notification material or soft prompt cards.
- Inline paragraph review now follows the embedded-composer rule:
  question input, submit/collapse commands, running evidence path, answer
  receipt, and recovery state use square source fields and bracketed signal
  nodes instead of chat bubbles, status pills, or detached error cards.
- Line-level explanation expansion now follows the route-field rule:
  the post-explanation branch selector is an embedded source field with square
  branch commands, indexed route ports, and straight scan lines instead of a
  rounded suggestion card or soft material button cluster.
- Chat composer scope now follows the same source-node rule:
  the code-binding label and replay input no longer use pill/material naming;
  the persistent ask-with-code area reads as a square source field with a
  bracketed context node and low-noise scan line.
- Chat transcript entries now follow the source-article rule:
  user questions, AI replay drafts, empty replies, and interruption receipts
  share one rectangular evidence article builder instead of separate web-card
  helpers or recovery-card language.
- Chat transcript scroll chrome now uses a straight source rail instead of a
  rounded scrollbar, keeping AI replay reading aligned with the code viewport.
- Repair context ribbon ports now use hard rectangular source fields with no
  rounded draw path, so the code/chat/practice handoff line matches the rest
  of the workbench chrome.
- Code evidence now follows the hard source-viewport rule:
  the Python file index, route strip, empty evidence state, and code viewport
  use square source surfaces and straight scan spines instead of rounded
  product material or intake-card language.
- Lesson path handoff now follows the same source-field rule:
  the no-lesson intake and retry-capped AI handoff are source fields with
  route ports, hard scan layers, and field naming instead of assist/empty
  cards. Loading/error lesson states also shed rounded hover fields so the
  learning loop stays closer to a Codex/Cursor workbench than a course page.
- Lesson archive now writes back as a receipt field, not a banner:
  completion uses `ArchiveReceiptField`, square source ports, and a thin moving
  writeback trace. The post-lesson state reads as project-memory evidence rather
  than a congratulatory course notification.
- Lesson exercise validation now drops the material-slot/status-pill residue:
  answer entry uses `AnswerSourceSlot`, type and grade are source nodes, and
  feedback output no longer carries rounded code blocks. Doing an exercise now
  reads as code verification inside the same Cursor-like workbench.
- Lesson exercise feedback now uses a source receipt instead of a web-style
  code block: `PredictOutputWidget` writes `RESULT TRACE` and
  `EXPECTED OUTPUT SOURCE` into Qt-safe rich text, pins the output to a cold
  black evidence field, and moves feedback scrolling onto a transparent source
  rail. This pass was checked against fresh Cursor, Raycast, and Vercel viewport
  captures: code remains dominant, lines stay light, and the bright signal is
  concentrated rather than spread across the whole exercise.
- Lesson cockpit now follows the same source-node rule:
  part, duration, and completion metadata use `LessonSourceNode`, while the
  central lesson signal map uses a hard-edged source core instead of rounded
  status pills or soft cockpit badges.
- Lesson reading controls now use hard-edged source controls:
  paragraph review, hint commands, code evidence rows, and paragraph hover
  fields shed rounded product surfaces, chat bubbles, and round-cap strokes.
  Inline reading now feels closer to an IDE evidence lane than a course card.
- Lesson shared paint helpers now use `_paint_source_field_surface` in code,
  so reading controls, cockpit fields, and validation inputs no longer depend
  on generic product-surface naming.
- Lesson detail scrolling now pins the source content to the top of the
  viewport while retaining horizontal centering, so short lessons no longer
  float in the middle of an empty black page.
- Curriculum and lesson scroll chrome now share straight source rails, removing
  the last rounded scrollbar residue from the primary learning route.
- Lesson main reading viewport now uses `_lesson_scroll_area_qss`: the hard
  `#111318` / `#1B2026` scroll handles are replaced by a thin transparent
  source rail with hover-only cool-white feedback, keeping long lessons focused
  on reading rather than desktop chrome.
- Lesson entry motion now starts from a readable low opacity instead of full
  transparency, preserving a soft arrival without leaving an empty black
  placeholder during the first rendered frame.
- Lesson checkpoint rail now follows the source-port naming rule:
  the old checkpoint orb class is `CheckpointSourcePort`, and each step node
  owns a `_port` rather than a numbered orb. Understand, validate, and archive
  now read as route coordinates instead of material course checkpoints.
- Practice sandbox status now follows the source-node rule:
  runtime, timeout, run state, and output state use source nodes instead of
  pill helpers. Running code now reads as a sandbox receipt surface, not a
  dashboard header with badge labels.
- Practice sandbox internals now remove the last product/card/radius naming:
  `_paint_source_field_surface` and `_PracticeOutputEmptyField` own the run
  command, repair strip, output intake, bench, editor shell, and receipt field.
- Model settings now follow the same source-node rule:
  local-save, provider-switch, and course-generation traits use
  `SettingsSourceNode` instead of settings pills, keeping model setup in the
  same local infrastructure language as the rest of the app.
- Onboarding guidance now follows the same hard-edged source-field rule:
  guide ports, tooltip fields, focus apertures, and scan overlays use
  rectangular geometry with corner brackets instead of rounded callouts, so
  first-run teaching feels like an IDE route overlay rather than a generic
  product tour.
- Curriculum learning-route chrome now removes the remaining radius-based
  draw paths: project handoff, progress rail, lesson rows, sidebar state
  fields, repair signals, and retry commands share rectangular source
  geometry instead of soft lesson cards or rounded route widgets.
- Knowledge-tree source fields now remove their old radius parameter entirely:
  overview, signal strip, concept focus, repair stage, ledger empty states,
  and tree selection surfaces use one rectangular source-field API.
- Project import issue diagnostics now share the same rectangular source-field
  API: return commands, intake checks, and evidence lattice panels no longer
  carry unused radius parameters.
- Chat replay and composer surfaces now use the same rectangular source-field
  API without radius or corner parameters, keeping the AI trace lane aligned
  with curriculum and knowledge-tree geometry.
- Agent source glyphs now share a Debrief aperture core behind their
  provider-specific protocol marks, so the first screen reads as one product
  memory instrument instead of a row of unrelated provider icons.
- Agent entry source cells now inherit the shared scan/spine layer used by the
  rest of the app: provider cells, empty-memory intake, and secondary project
  rows drop local left-edge bars, while Codex and project-evidence glyphs use
  path-built linework instead of polygon badge shapes.
- The selected-project diagnosis core now reads as a source matrix rather than
  a logo-like agent emblem: its center is a restrained evidence grid, scan line,
  proof rail, and low-brightness data points, keeping first-screen futurism
  close to Cursor/Codex instrumentation instead of decorative sci-fi symbolism.
- Global Qt chrome now follows the same hard-edged source default:
  scrollbar handles, text inputs, menu items, and primary/secondary buttons no
  longer use rounded QSS or radius tokens before page-specific custom drawing
  takes over.
- Lesson learning surfaces now use `SourceFieldFrame` naming and shared source
  scan geometry: cockpit, paragraphs, exercise fields, assist states, and
  action docks gain consistent corner marks, hairline scans, and source spines
  without material/card terminology.
- Inline paragraph review now shares the same source-field scan language:
  submit/collapse commands, question slots, recovery fields, and streaming
  answer panels use top/bottom hairlines plus a left evidence spine so local
  questions feel attached to the lesson route instead of floating as forms.
- Concept tracking now uses true source-field brackets and scan spines:
  mastery rails, metric fields, empty states, and the concept ledger share
  the same hard-edged field grammar as lessons and inline review.
- Line-level explanation expansion now behaves like a compact Codex/Cursor
  command matrix: the three follow-up branches use source ports, scan rails,
  left evidence spines, and completion write-back lines, so deeper teaching
  actions feel connected to the current code route instead of appearing as
  generic buttons under the answer.
- AI waiting states now read as a source console instead of a generic loading
  block: generation paths, signal fields, and the current tip share black
  rectangular source fields with bottom scans and left evidence spines, while
  the top signal label shifts from literal knowledge-DNA wording to
  `SOURCE VECTOR` to stay closer to Codex/Cursor workbench language.
- Practice validation now tightens its source-console geometry: the sandbox
  header, code input shell, output receipt, run command, and empty validation
  states share the same bottom scan line and left evidence spine, while corner
  frames use their actual hard-edge mark length instead of flattening into a
  generic rectangle.
- Lesson exercise validation now connects to the same source-console grammar:
  answer slots, active grading signals, and the answer -> expected -> feedback
  path reuse the lesson source-field frame instead of isolated hand-drawn
  strips, keeping the teaching exercise and the practice sandbox visually
  continuous.
- Code Q&A now shares that source-console chassis: composer fields, replay
  generation status, and evidence-bound input surfaces use the same bottom
  scan and left evidence spine instead of local one-off strips, so asking AI
  about a line feels like the same workbench as validation and practice.
  The quick line-explain command and send node now inherit that same field
  instead of drawing independent top, bottom, or left-edge accents.
- Code evidence reading now uses the same chassis at the IDE core: file
  index, empty intake, route strip, code header, and viewport shells inherit a
  shared scan/spine layer, keeping line-level code inspection closer to a
  Codex/Cursor workbench than separate Qt panes.
  The latest pass removes local index/viewport spines and left-edge intake
  badges, so selected files, empty evidence, and focused code lines all resolve
  through the shared source scan rather than one-off strip accents.
- The current color-system pass also removes `#010203`, `#010204`, `#020304`,
  and `rgba(1,2,4,...)` from the reader/editor canvas path. The tested core UI
  contract is now black-field shell + graphite IDE canvas + desaturated cold
  focus color, so the workbench feels closer to Cursor/Codex than a flat pure
  black prototype.
- The palette now propagates beyond the IDE: agent entry, project-memory rows,
  knowledge surfaces, concept ledgers, debt insight, day replay, paragraph
  recovery, lesson feedback, project handoff, and generation fields use the
  same `BG_SURFACE` / `BG_ELEVATED` / `BG_EDITOR` graphite scale instead of
  local dead-black fills, so color behavior is governed at the theme layer.
- Replay calendar and day-summary detail now share that same chassis: summary
  metrics, history signal, heatmap field, day hero, text body, recovery state,
  and replay commands inherit one bottom scan and left evidence spine, replacing
  local one-off side strips with a quieter Codex/Cursor source console.
- Knowledge tree surfaces now inherit the same source-console base: overview
  strip, concept focus lens, empty ledger, selected concept rows, and action
  commands share a bottom scan and left evidence spine while keeping the concept
  DNA motion confined to the actual knowledge signal.
- First-run onboarding now uses that source-console base from the first course
  overlay: guide panels and advance/skip commands inherit the shared scan/spine
  layer, while command glyphs use flat, mitered strokes instead of rounded
  tutorial marks.
- Curriculum route surfaces now inherit the same base as well: the project
  handoff rail, progress strip, lesson rows, sidebar states, repair route, and
  regenerate commands share one scan/spine layer instead of local line accents.
- Model settings now follow the same source-console base: hero shell, model
  link signal, form panel, input slots, and save/cancel commands inherit one
  scan/spine layer so first-run configuration feels like the same lab system.
- Project import issue diagnostics now inherit the same source-console base:
  recovery frames, local-path fields, evidence lattice, and return command share
  one scan/spine layer instead of local one-off side strips, making intake
  failures feel like a precise IDE diagnostic state.
- Project-to-curriculum transition now inherits that same source-console base:
  the handoff panel, stage chamber, route diagram, and step rail share one
  bottom scan and left source spine so the project switch reads as a continuous
  Codex/Cursor handoff rather than separate sci-fi panels.
- Global learning progress and command status chrome now use the same
  source-console scan/spine layer: the XP rank pulse and shell status rail drop
  their local side strips so persistent progress, command state, and evidence
  stages read as one quiet system surface.
- Global shell navigation now removes the remaining toolbar-icon dependency:
  bottom view switches and top shell commands render with Debrief-owned source
  glyphs, keeping every page closer to a Linear/Cursor command surface instead
  of a dark desktop toolbar with generic SVG icons.
- Knowledge-debt insight banners now share the same source-console base:
  setup, generation, error, summary, signal strip, and model-link command
  inherit one bottom scan and left evidence spine so model/config states stay
  inside the same restrained lab system.
- Practice readiness placeholder now inherits that same base as a full waiting
  surface: the outer readiness field and inner proof-route preview share the
  scan/spine layer, keeping concept -> code evidence -> sandbox -> proof inside
  one quiet practice lab instead of a floating placeholder graphic.
- Practice validation now uses the same scan/spine grammar inside the real
  sandbox surface: runtime nodes, status strip, empty output badge, code input,
  output receipt, and run command avoid left-edge status bars and read as one
  Codex/Cursor-style validation console.
- Concept mastery ledger now inherits the same source-console base:
  count metrics, repair rail, empty evidence state, and selected concept rows
  share the scan/spine layer so concept tracking reads as one stable learning
  ledger instead of separate status boxes.
- Concept ledger rows now remove the remaining SVG status-icon dependency:
  each concept is drawn as a hard-edged source row with a square source port,
  compact status code, evidence location, and bottom index rail, making the
  concept panel feel like a Cursor/Linear evidence ledger rather than a native
  list with decorative markers.
- Code/chat repair context ribbon now inherits the same source-console base:
  project memory copy, code evidence route, AI question state, and practice
  write-back sit on one scan/spine surface instead of local underline accents.
- Inline paragraph review now inherits the same source-console base:
  question command, collapse command, paragraph input slot, running signal,
  recovery state, and answer shell share one scan/spine layer instead of local
  left-edge accents.
- Lesson detail now applies that rule across the full learning page, not just
  the entry: paragraph shells, exercise code viewport, validation feedback,
  checkpoint rows, archive receipt, assist handoff, empty path, and state panels
  share one scan/spine helper instead of local side bars or QSS left borders.
- Cross-page source labels now remove the remaining left-bar emphasis:
  curriculum repair reasons, chat source nodes, knowledge summaries, import
  issue stages, and shared section titles use top/bottom scan hairlines so the
  app reads as one Codex/Cursor console instead of mixed warning strips.
- Knowledge-tree hierarchy now reads as a source-coordinate ledger rather than
  a native tree widget: domain rows use top scan lines and source ports,
  subdomains use inline `SOURCE` labels, selected concepts use a top scan
  instead of a left active rail, and indentation is reduced for Linear-like
  row density.
- Knowledge-tree concept rows now remove the last native status icon layer:
  source rows render `E0/R1/P2/M3` mastery coordinates, subdomain source counts,
  repair-rate meters, and right-side proof routes through the custom delegate,
  keeping project-memory navigation closer to a Codex/Cursor evidence index.
- Chat replay entries now drop the final bubble/left-rail transcript model:
  user questions and AI starts insert single-column source articles, keeping
  the thread closer to Codex/Cursor evidence logs than a consumer chat window.
- Chat replay body now sits inside `ReplayLedgerView` instead of a bare rich-text
  window: the message plane paints a black-field source grid, scan spine, and
  sparse source pixels, while each replay article exposes a compact
  `REPLAY SOURCE / USER|AI|ERR` marker. The interaction therefore reads as an
  evidence ledger rather than chat transcript chrome.
- Replay calendar metrics now drop the remaining opaque KPI blocks:
  active days, sessions, message evidence, and summaries render as
  `DAY/SES/MSG/SUM` replay coordinates with source ports and bottom proof rails,
  so the history page reads like a time-indexed evidence surface.
- Practice output empty states now use source status nodes instead of badges:
  idle and syntax-repair labels share the same top/bottom source-line styling
  as runtime/output nodes, so validation reads as one sandbox ledger.
- Practice run output now uses `PracticeOutputLedger` instead of a bare text
  console: stdout, stderr, exit code, and elapsed time remain copyable text, but
  the viewport paints a black-field receipt grid and every result starts with a
  `RUN RECEIPT / PASS|FAIL|TIMEOUT|BLOCKED` marker. The practice loop therefore
  ends as evidence, not a generic terminal dump.
- Code evidence intake now follows the same source-node rule: the empty reader
  status label is a code-evidence source node rather than a badge, keeping the
  first code viewport state aligned with the later file index and route strip.
- Code evidence file navigation now removes the remaining native tree drawing:
  Python files and folders render as hard-edged source rows with square ports,
  compact `PY`/`DIR` codes, evidence metadata, and a small right-side rail, so
  the code page reads like a Cursor-style evidence index instead of a desktop
  filesystem browser.
- Inline paragraph review recovery now follows that source-node rule too:
  interrupted question state uses a recovery status node instead of badge
  wording, keeping paragraph-level AI handoff inside the same evidence system.
- Lesson and knowledge interiors now remove the remaining badge semantics:
  code-reference line markers, lesson empty intake, lesson repair recovery, and
  knowledge XP telemetry use source/status node language so the app-wide
  Codex/Cursor console grammar is not limited to the entry page.
- The global app shell now replaces native status-bar chrome with a custom
  source-line footer: command status, evidence stage, project memory, and XP
  pulse live inside Debrief's own bottom source field rather than a desktop
  utility strip.
- The top app shell now removes the native File/View menu bar from the first
  viewport. Global settings and re-scan commands sit in a thin Debrief command
  source line, while view switching remains in the bottom Debrief Route rail.
- Lesson multiple-choice validation now removes native radio controls. Options
  render as source-line answer nodes with letter ports and de-duplicated answer
  text, keeping exercises inside the same evidence-validation grammar.
- Curriculum reading progress now removes the native progress-bar dependency.
  The sidebar top bar keeps the same value/format behavior but renders progress
  as a self-painted source route with lesson nodes and PATH telemetry.
- Global navigation now behaves as a route-coordinate runway rather than an
  icon dock: each primary view exposes a small protocol coordinate such as
  `01 MEM`, `02 PATH`, `03 ASK`, `04 MAP`, and `05 LOG`, while the center route
  strip carries the active source scan. This keeps page switching close to
  Codex/Cursor command chrome and Linear-style state clarity without adding
  another decorative hero layer.
- Top shell commands now use Debrief-owned source command cells instead of
  desktop text buttons: `/CONFIG` and `/RESCAN` sit on a thin black-field command
  line with hover-only local scans. Motion remains constrained to the active
  system route, preserving the low-power rule while making the frame feel more
  future-facing across every page, not only the entrance.
- Agent source selection now gives each source room to breathe instead of
  squeezing every option into one row. The old compact strip becomes a large
  two-column, vertically scrollable source-tile field, so Claude Code, Codex,
  Cursor, local folders, and empty sources read as deliberate choices rather
  than cramped tabs.
- The Agent entry black field now studies the Agentic Infrastructure reference
  as lighting behavior, not as a copied symbol: diagonal grazing light, thin
  falloff layers, sparse grain, and faint topology lines create the sense of
  illuminated black space while leaving the source graph and large source tiles
  readable.
- Project intake empty state follows the same black-field rule. The outer
  DropZone drops its broad scenic gradient and becomes a local source-coordinate
  layer with a restrained bus line, so dragging a project feels like connecting
  code to an internal system runway instead of entering a generic web hero.
- Lesson cockpit now has a stronger first-screen learning object instead of a
  compressed instrument strip. The lesson signal map is larger, carries the same
  abstract black-field grazing light and sparse grain as the Agent entry, and
  gives the route core more spatial weight while keeping paragraphs and code
  evidence readable below it.

## Visual Evidence Captured

Current reference screenshots are stored under
`tools/test_reports/reference_research/2026-07-07/` for Nothing, Raycast,
Neuralink, Spline, Endel, Vercel, Cursor, Fantasy, and Oura. They are used as
design evidence only; Debrief keeps its own product language rather than
copying any one page literally.

## Source URLs

- https://linear.app/
- https://openai.com/codex/
- https://cursor.com/
- https://www.raycast.com/
- https://spline.design/
- https://vercel.com/
- https://nothing.tech/
- https://neuralink.com/
- https://endel.io/
- https://fantasy.co/
- https://ouraring.com/
