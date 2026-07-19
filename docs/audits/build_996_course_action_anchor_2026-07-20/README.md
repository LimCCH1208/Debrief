# Build 996 course action anchor

## Scope

This round keeps the restrained graphite/eucalyptus course palette unchanged and
fixes one visible interaction defect: Qt's platform play icon rendered almost
black against the primary course action, so the button lost its action anchor.

The button now uses debrief's local monochrome icon renderer with a 14 px cool
white play glyph. No bright blue, gradient fill, new animation, or layout change
was introduced.

## Visual evidence

- `before-wide.png`: platform icon is nearly indistinguishable from the button.
- `after-wide.png`: the play glyph is legible without competing with the label.
- `after-narrow.png`: the same action remains legible at the 1024 px scene width.

## Verification

```text
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_curriculum_view.py -q
40 passed
```

The regression test renders the action icon and requires visible pixels with a
lightness of at least 180, preventing a return to the platform-dependent dark
glyph.

The complete deterministic UI scene renderer also finished successfully with
reduced motion enabled. The expected offscreen Qt `propagateSizeHints` warnings
were present; there were no render failures.
