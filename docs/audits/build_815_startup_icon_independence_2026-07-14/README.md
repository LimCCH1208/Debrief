# build 815 startup icon independence audit

Date: 2026-07-14  
Platform: macOS, packaged arm64 app  
Project state: existing `screen-assistant` course

## Change

The code-review return ribbon no longer asks `QStyle` for a native macOS standard icon while the main window is being constructed. It uses debrief's cached `arrow-left` icon instead, preserving the same button size, label, accessibility name, and return action.

A regression test replaces `QStyle.standardIcon` with a failing implementation and verifies that `RepairContextRibbon` still constructs with a non-null icon. This keeps the first window independent of the optional native standard-icon lookup.

## Packaged startup walkthrough

Five normal GUI launches of build 815 restored the existing course map and exposed `继续第 1 关`:

| Launch | Time to accessible course | Result |
| --- | ---: | --- |
| Cold | 5.26 s | healthy |
| Warm 1 | 1.36 s | healthy |
| Warm 2 | 1.50 s | healthy |
| Warm 3 | 1.47 s | healthy |
| Warm 4 | 1.51 s | healthy |

The cold launch exceeded Computer Use's five-second capture threshold, but the application log recorded course restoration at 5.26 seconds and the next accessibility capture found the complete course. No process remained after normal Command-Q exits.

## Evidence

- `01-course-restored.jpg`: real packaged build 815 course-first screen after the fifth launch.
- Targeted ribbon and shell tests: 40 passed.
- Full suite: 507 passed.

This audit does not claim Developer ID signing, Apple notarization, or a paid provider request.
