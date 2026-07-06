# Minimal Future UI Reference Research

Date: 2026-07-06

Scope: debrief Mac client, especially lesson evidence and project-memory recall surfaces.

## References

- Linear UI refresh: `https://linear.app/now/how-we-redesigned-the-linear-ui`
- Raycast: `https://www.raycast.com/`
- Vercel Geist design system: `https://vercel.com/geist/introduction`
- Vercel Geist typeface: `https://vercel.com/font`
- Apple Human Interface Guidelines, Materials: `https://developer.apple.com/design/human-interface-guidelines/materials`
- Apple Human Interface Guidelines, Dark Mode: `https://developer.apple.com/design/human-interface-guidelines/dark-mode`
- Apple Human Interface Guidelines, Motion: `https://developer.apple.com/design/human-interface-guidelines/motion`

## What To Borrow

Linear:

- Use hierarchy before decoration. Linear describes working with black/white opacity, surface variables, contrast, and structured layouts across lists, boards, split views, and timelines.
- Translation for debrief: future feeling should come from consistent elevation, thin dividers, selected-row material, and predictable information columns, not from ornamental glow.

Raycast:

- Keep power-user surfaces fast, keyboard-first, and text-dense.
- Translation for debrief: every futuristic component must still read like a command surface. If the user cannot identify the target, status, and action in one scan, the visual is failing.

Vercel / Geist:

- Use grid, 1px rules, developer typography, high-contrast tokens, and precise component boundaries.
- Translation for debrief: code evidence should feel like a coordinate system. File path, line number, reason, and route should be separate, stable parts rather than one glowing label.

Apple HIG:

- Materials should separate foreground from background; dark mode needs comfortable contrast; motion should clarify continuity or state.
- Translation for debrief: motion is allowed only for process, focus, or transition. It should never be the main way to understand a learning state.

## What Not To Borrow

- Do not copy marketing-site hero treatment into dense learning screens.
- Do not use neon rainbow accents, sweeping light bars, or decorative energy orbs on reading surfaces.
- Do not make every panel 3D. Reserve depth for project handoff, active generation, and important evidence anchors.
- Do not hide practical index information behind abstract DNA graphics.

## Debrief Rule

Minimal future means: precise coordinates, quiet material, sparse accent, text-first state, and one restrained motion channel. The product should feel like a serious Mac learning instrument, not a course funnel or AI landing page.

## Applied In This Pass

- Reworked lesson code references from a generic file link into a code-evidence coordinate anchor.
- Replaced the earlier capsule/sweep-light direction with a thin-line coordinate marker.
- Split file path and line range so compact widths can elide the path while preserving the line target.
- Kept hover/focus feedback local to the clickable evidence anchor and guarded it with reduced-motion behavior.
- Reworked the practice readiness fallback as a web-style feature card: headline, concise supporting copy, and a calm concept -> code evidence -> sandbox result preview replace the rigid grid experiment while preserving compact proof.
- Reworked the chat thread from generic bot bubbles into web-style replay article cards: user question, AI replay setup, evidence-path meta, subdued rail accents, muted action controls, and dark custom scrollbars replace the earlier blue-button chat-window feel.
- Reworked top agent source cards into source-index chips: the large dashboard number became a small project-memory count, source labels were shortened to avoid clipping, and the project list gained the same dark slim scrollbar treatment as the chat replay surface.
- Reworked calendar history metrics from four detached KPI cards into one replay-summary rail with subtle dividers, a single material shell, and text-backed totals, keeping the page historical rather than dashboard-like.
- Reworked the single-day replay dialog to match that history rail: three-part evidence summary, muted close action, dark content scrollbar, and cleaned markdown rendering replace raw heading markers and generic dialog controls.
- Reworked the Mac shell status rail into a web-product command dock: current state, evidence line, and project-memory summary share one material surface, while the DNA-like evidence trace animates only for live work states and stays static for opened/completed states.
- Reworked the top app navigation into a web-product route bar: the product loop is named as a repair route, active state uses a thin hairline instead of a strong blue box, and the route signal remains text-backed for accessibility.
- Reworked the first-run empty project-memory state into a web-product intake surface: a precise headline, compact source/index/replay chips, restrained DNA trace, and static intake receipt replace the earlier template-like empty card rows.
- Reworked the drag-and-drop project entry into a web-style project-intake surface: `PROJECT INTAKE`, local code -> evidence index -> next lesson route text, a centered restrained DNA signal, and a standalone empty page with eyebrow/headline/route composition replace the generic "drag folder" prompt language.
- Reworked the practice readiness fallback into a Practice Lab surface: restrained spatial background, product-like eyebrow/headline hierarchy, and concept -> code evidence -> isolated sandbox -> proof route replace the earlier small readiness card.
- Reworked the code evidence reader header into a compact Evidence Dock: local project -> Python file -> line evidence route, selected-line proof text, and dark compact scrollbars replace the old IDE-like file title plus metric pills.
- Reworked the knowledge-tree overview from five detached metric cards into a Knowledge Ledger Dock: one material shell, product-style hierarchy, and a concept -> repair -> mastered -> domain rail replace the dashboard-like KPI strip while keeping dense recall static.
- Reworked the knowledge-tree main ledger from a four-column table into a one-column concept lineage surface: domain bands, subdomain waypoints, selected concept nodes, and inline concept -> evidence -> practice rails replace table headers and backend-style property columns.
- Reworked the knowledge-tree right inspector into a Concept Focus Lens: one material surface narrates project evidence -> practice validation -> memory write-back, replacing stacked property rows and making the selected concept feel like a focused product state.
- Connected the selected concept back into the Knowledge Ledger Dock: the top ledger now exposes the active focus and stage node, while nonselectable domain/subdomain waypoints keep the left lineage and right focus lens on the same repair target.
- Wrapped the knowledge lineage and Concept Focus Lens in one Concept Repair Stage: the tree loses its separate panel frame and shares a restrained stage field with the focus lens, reducing the three-container desktop-tool feeling.
- Reworked that right-side lens into a Concept Repair Reactor: the selected concept gains a core/orbit signature, text-backed now-practice / why / result guidance, and a real primary practice button that routes back to the code/chat context. The practice control now sits in the reactor core with native reactor-control styling, so the signature visual is also the behavior driver rather than decorative status art.
- Promoted the selected concept's practice result into a first-screen outcome capsule and added a selected-row result endpoint, so the lineage, stage, Reactor, and result signal visibly point to the same ability outcome.
