# Reference Site Audit

Date: 2026-07-08

Purpose: ground the Debrief redesign in actual visible reference pages rather
than generic "future UI" tropes.

Screenshot evidence:

- Nothing: `tools/test_reports/reference_audit/2026-07-08/nothing_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/nothing_fullpage.png`
- Raycast: `tools/test_reports/reference_audit/2026-07-08/raycast_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/raycast_fullpage.png`
- Neuralink: `tools/test_reports/reference_audit/2026-07-08/neuralink_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/neuralink_fullpage.png`
- Spline: `tools/test_reports/reference_audit/2026-07-08/spline_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/spline_fullpage.png`
- Endel: `tools/test_reports/reference_audit/2026-07-08/endel_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/endel_fullpage.png`
- Vercel: `tools/test_reports/reference_audit/2026-07-08/vercel_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/vercel_fullpage.png`
- Cursor: `tools/test_reports/reference_audit/2026-07-08/cursor_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/cursor_fullpage.png`
- Fantasy: `tools/test_reports/reference_audit/2026-07-08/fantasy_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/fantasy_fullpage.png`
- Oura: `tools/test_reports/reference_audit/2026-07-08/oura_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/oura_fullpage.png`
- Apple: `tools/test_reports/reference_audit/2026-07-08/apple_viewport.png`,
  `tools/test_reports/reference_audit/2026-07-08/apple_fullpage.png`
- Linear: opened live on 2026-07-08 at `https://linear.app/`; page copy and
  product mock content were inspected in browser. Key live signals included
  "The product development system for teams and agents", product rows such as
  `ENG-2703`, agent activity, PR review, product planning, and diff sections.

Observation notes:

- Nothing and Neuralink showed consent layers in the captured viewport. Treat
  those captures as evidence of typography/spacing constraints only, not as
  hero-composition references.
- Fantasy rendered with minimal DOM dimensions in this browser run. Keep it as
  a weak source until a more reliable capture is available.
- Oura and Apple are not "dark UI" references in the captured pages. Their
  useful lesson is product-scale restraint: one primary object, broad negative
  space, and copy that does not compete with the visual object.

## Reference Lessons For Debrief

- Raycast: use a dark system extension language. Commands should feel fast,
  dense, and native, with very thin dividers and a single active light point.
- Cursor: keep code and working text dominant. AI chrome should support the
  editor instead of becoming a decorative dashboard.
- Vercel: use dematerialized infrastructure space. Black fields, tiny labels,
  logo-like route glyphs, and sparse line networks are more premium than soft
  panels.
- Spline: reserve depth for a small number of semantic objects. Floating forms
  work when they are the main object, not when every control tries to be 3D.
- Endel: motion should be slow and peripheral. A calm waveform or field pulse
  can support focus, but the reading plane must stay still.
- Nothing: pixel/system type should be a brand accent, not body copy. Use it
  for route codes, source IDs, and micro labels only.
- Apple/Oura: give every page one visual protagonist. Avoid scattered equal
  cards; create a strong main surface, then quiet supporting rails.
- Linear: make complex work feel simple through wider rows, clear issue-like
  IDs, strong state labels, and text-first information hierarchy. For debrief,
  this means the AI queue, course route, project memory, and code review states
  should read as one calm product workflow, not as separate sci-fi widgets.

## Immediate UI Rules

- No generic material/card/badge language in newly refined product surfaces.
- Hard-edged source fields should be the default for working UI.
- Motion is allowed only for live work, active focus, or data handoff.
- Color accents must be scarce: cold white first, then one muted signal color.
- The Agent entry should be treated as a product memory instrument, not as a
  provider-logo chooser.
- The bottom app navigation should feel like a spacious command dock. Tiny tabs
  make the product feel timid; each scene can use vertical space and scroll
  instead of compressing every route into small controls.
