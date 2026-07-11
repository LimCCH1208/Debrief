# Lumen Gold review: rounds 2-8

Date: 2026-07-12

Target: The Lumen Prize 2026, Experiential Innovation. The official judging
dimensions are Category Alignment, Technical Merit, Artistic Merit, and
Conceptual Strength. The numeric weighting below is debrief's internal strict
operationalization: 25 points per dimension, with a Gold gate of at least
92/100 and at least 22/25 in every dimension.

Official sources:

- https://lumenprize.org/faq
- https://lumenprize.org/about-the-prize
- https://en.bandainamcoent.eu/elden-ring/elden-ring/media

Official Elden Ring reference used by the judge:

- `https://p325k7wa.twic.pics/high/elden-ring/elden-ring/02-screenshots/ELDENRING_01_4K.jpg`

## Score progression

| Round | Alignment | Technical | Artistic | Conceptual | Total | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 17 | 18 | 12 | 18 | 65 | Rejected |
| 2 | 20 | 20 | 16 | 20 | 76 | Longlist |
| 3 | 21 | 22 | 17 | 21 | 81 | Longlist |
| 4 | 22 | 23 | 19 | 22 | 86 | Finalist |
| 5 | 23 | 23 | 20 | 22 | 88 | Finalist |
| 6 | 23 | 24 | 21 | 22 | 90 | Finalist |
| 7 | 23 | 24 | 22 | 22 | 91 | Finalist |
| 8 | 23 | 24 | 22 | 23 | 92 | Category Winner level / Gold contender |

Round 8 met the internal Gold gate at its minimum threshold. This is not a
claim that the work is guaranteed to win the Lumen Gold Award. The judge's
remaining concern is Artistic Merit: the procedural tree still has less
environmental depth and atmospheric scale than the official Erdtree reference.

## Evidence

- Mature product view: `tools/test_reports/ui_audit/2026-07-11-readability-golden-tree/04i-calendar-mature-erdtree.png`
- Immersive tree: `tools/test_reports/ui_audit/2026-07-11-readability-golden-tree/04j-calendar-immersive-tree.png`
- Semantic zoom: `tools/test_reports/ui_audit/2026-07-11-readability-golden-tree/04g-calendar-semantic-zoom.png`
- Seedling state: `tools/test_reports/ui_audit/2026-07-11-readability-golden-tree/04h-calendar-seedling.png`

Fresh, non-leading 10% silhouette test: eight independent agents identified
the first object as a tree. Seven used `luminous`; one used `ghostly`. This
replaced an earlier anchored test in which repeated reviewers kept describing
an organizational chart.

## Implemented system

- Real topology: project root -> date trunk -> concept bough -> evidence twig.
- Real date gaps determine trunk spacing.
- Each terminal has one primary path back to the project root.
- Semantic zoom keeps the complete target-to-root route in frame.
- Mature overview hides evidence endpoints, date labels, and cross-links;
  detail view restores them.
- White-gold canopy luminance is derived from real bough paths.
- Pointer lighting redraws only on mouse movement; there is no continuous loop.
- Immersive overview removes product chrome and uses an original pixel observer
  plus a directional shadow as a scale reference.
- Existing `concept.status` drives knowledge-life lighting: `pending` is cool
  and distant, `learning` is warm gold, and `mastered` is white-gold.

