# Build 922 macOS accessibility window audit

## Scope

This audit checks the frozen macOS app after opening the local `debrief`
project from the Agent memory page and entering the course route.

## Findings

- The project action completes and the visible route is the course page. The
  frozen app exposes the page title, five lesson nodes, the daily check-in, the
  next-mission summary, and the `继续第 1 关` action through macOS accessibility.
- A combined Computer Use click-and-immediate-capture call can exceed its fixed
  five-second capture window and retain the previous frame. A fresh read of the
  same running process completed in 1.9 seconds and returned the course page.
- A three-second process sample taken after the timeout found the main thread
  idle in the normal AppKit event loop. There was no crash or blocked Python
  frame.
- The previous Swift audit recursively walked the application root, which can
  contain only macOS menu items and still appear to succeed. It now audits only
  `AXFocusedWindow`, `AXMainWindow`, and `AXWindows`, and exits with code 4 when
  no product window is available.
- Page transitions now publish one immediate `PageChanged` event and one
  settled `VisibleDataChanged` event plus announcement. The former burst of
  `PageChanged`, `ObjectShow`, `VisibleDataChanged`, and repeated animation
  updates has been removed.

## Evidence

- `01-course-window.png`: frozen Build 922 course page after the project action.
- `02-course-ax-tree.txt`: active product-window accessibility tree captured
  from that same process.

The standalone Swift audit intentionally fails instead of traversing system
menus when the target app has no externally exposed product window while it is
inactive. Active-window evidence is therefore captured with the macOS Computer
Use accessibility client.

## Verification

- `swiftc -typecheck tools/audit_macos_accessibility.swift`
- 102 focused accessibility, shell, curriculum, theme, and packaging tests
- Full macOS build: 757 tests passed; frozen product smoke, live model flow,
  separate-process resume, relay evidence, and native crash gate passed

## Residual risk

The external Computer Use client can still report its own five-second timeout
when an action and a full accessibility capture are requested in one call. The
frozen app remains responsive and a subsequent capture succeeds, so this is
recorded as an automation timing limitation rather than an application crash.
