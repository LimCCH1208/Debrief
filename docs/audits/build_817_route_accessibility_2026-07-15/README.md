# Build 817 route and accessibility audit

Scope: close the remaining rapid-route callback queue and native accessibility page-order gaps without changing the approved visual layout.

## Fixed

- Replaced queued 80 ms knowledge-page entrance callbacks with one reusable single-shot timer. Leaving the page cancels the pending focus operation.
- Reused one page opacity animation instead of creating an animation object per route change.
- Coalesced delayed accessibility refreshes and ignored stale pages.
- Added complete page names, descriptions, and strong focus support to the course and code-evidence roots.
- Simplified the Agent page announcement to `项目记忆页面` and kept scrolling guidance in its description.

## Native accessibility evidence

The five visible navigation items are exposed by Qt's native accessibility interface in this order:

1. 项目记忆
2. 课程闯关
3. 代码证据
4. 概念账本
5. 复盘轨迹

Every destination now emits a non-empty page announcement using the same route order.

## Extreme route stress

The original no-wait scenario was repeated with 300 rounds across five pages, for 1500 route changes total.

- Before event-loop flush: one active reusable page animation, no knowledge entrance, 3.15 MB Python current allocation.
- After flush and 260 ms settle: zero active page animations, zero route timers, zero stale knowledge entrances, 0.16 MB Python current allocation.
- Final route: `复盘轨迹页面`.
- Process peak RSS: 268.36 MB.

## Visual evidence

- `01-code-route.png`: code-evidence route after the runtime changes; layout and visual hierarchy remain unchanged.

## Verification

- Focused navigation tests: `31 passed`.
- Full suite: `514 passed`.
- Local QA DMG: `dist/qa/debrief-0.1.0-817-arm64-local-qa.dmg`.
- SHA-256: `0876447f2406e01ba9b52a38611356b8bd37dc1ddf01d6d3b96414c18788e4f9`.
