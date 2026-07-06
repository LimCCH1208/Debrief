# Full-Page Future UI Reference Audit

Date: 2026-07-07

Purpose: satisfy the stricter design requirement that the references are
reviewed as whole pages, not as isolated hero screenshots, before continuing the
Debrief UI overhaul.

## Evidence Captured

All reference pages were opened in the browser and saved under:

`tools/test_reports/ui_audit/reference_sites_full_2026-07-07/`

| Reference | Whole-page / scroll evidence | What matters for debrief |
| --- | --- | --- |
| Nothing | `nothing_full.png`; `nothing_segments/metadata.json` shows bottom reached at `5942 / 6662`. | Dot-matrix identity, black field, visible system codes, product-first whitespace. |
| Raycast | `raycast_full.png`; `raycast_segments/metadata.json` shows bottom reached at `14904 / 15636`. | Command-surface confidence, dense dark UI, thin dividers, restrained glow only around action/focus. |
| Neuralink | `neuralink_full.png`; `neuralink_segments/metadata.json` shows bottom reached at `2362 / 3083`. | Clinical precision, very sparse copy, microscopic detail, strong evidence hierarchy. |
| Spline | `spline_full.png` is a full-page capture at `1280 x 13440`; `spline_segments/` contains scroll slices used to inspect the page structure. | 3D-like floating geometry is strongest when it is rare and anchored to a real action surface. |
| Endel | `endel_full.png`; `endel_segments/scroll_audit.json` shows bottom reached at `11446 / 12166`. | Slow ambient rhythm and soft focus fields; useful as atmosphere, not as reading-surface decoration. |
| Vercel | `vercel_full.png`; `vercel_segments/scroll_audit.json` shows bottom reached at `4870 / 5590`. | Dematerialized cloud space, black/white hierarchy, triangle/node motifs, partner-proof rhythm. |
| Cursor | `cursor_full.png`; `cursor_segments/scroll_audit.json` shows bottom reached at `7408 / 8127`. | Code viewport should remain visually dominant; AI/command chrome stays quiet. |
| Fantasy | `fantasy_full.png`; `fantasy_segments/metadata.json` shows bottom reached at `11232 / 11952`. | Motion and grid can feel experimental if they are tied to pointer/focus, not sprayed everywhere. |
| Oura | `oura_full.png`; `oura_segments/metadata.json` shows bottom reached at `4521 / 5241`. | Product-object calm, edge light, circular progress, health-data restraint. |
| Apple HIG | `apple_hig_full.png`; `apple_hig_segments/metadata.json` shows bottom reached at `3093 / 3812`. | Clarity, platform familiarity, accessible structure, and motion that clarifies continuity. |

Contact sheet used for whole-page visual inspection:

`tools/test_reports/ui_audit/reference_sites_full_2026-07-07/fullpage_overview_contact_sheet.png`

## Design Decisions Extracted

- Stop using third-party brand badges as the main entry visual. The product is
  debrief; agent sources should appear as debrief source-protocol nodes.
- Keep dark UI mostly monochrome. Use color only as a sparse live/focus signal,
  not as category decoration.
- Replace "card decoration" with route evidence: source -> project index ->
  replay route -> lesson path.
- Pixel typography should remain an instrument layer: source code, route code,
  state code. Chinese teaching text stays readable system typography.
- Motion should bind to true state: scanning, importing, generating, active
  selection, running sandbox. Static reading screens should not constantly move.

## Applied In This Slice

- Rebuilt `AgentDiscoveryView` source glyphs into provider-neutral protocol
  apertures: fine dot fields, cold-white linework, micro sigils, bottom status
  rails, and pixel source codes.
- Reworked `agent_icons.py` fallback generation so cached icon paths also use
  the same debrief protocol-glyph language instead of old brand-color circles.
- Preserved existing UI behavior and accessibility contracts: card size,
  `accessibleName`, hover state, active state, and project source rail.

Verification screenshot:

`tools/test_reports/ui_audit/322_agent_protocol_glyphs_fullpage.png`
