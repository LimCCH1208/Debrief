# Build 998 course palette review

Date: 2026-07-20

## Scope

Review the course-route blue treatment called out in the supplied screenshot and
compare it with the current branch render. This round intentionally does not
change course behavior or add another palette revision when the current source
already resolves the reported visual defect.

## Finding

The supplied reference uses saturated blue across three competing layers:

- a cyan-to-indigo section field;
- a bright solid-blue primary button;
- cyan node outlines and labels.

Together they separate the course route from the restrained graphite shell and
make the action look like a generic web CTA. The current branch has already
replaced that treatment with graphite surfaces, desaturated grey-green route
signals, a neutral outlined action, and a small warm-grey progress accent.
Color now identifies state without becoming the page background.

## Evidence

- `user-reference.png`: user-supplied screenshot showing the saturated treatment.
- `rendered/01-curriculum-segments.png`: current 1400 x 920 course route.
- `rendered/01b-curriculum-narrow.png`: current 1040 x 760 responsive route.

Both current renders were generated with:

```bash
DEBRIEF_UI_AUDIT_DIR=docs/audits/build_998_course_palette_review_2026-07-20/rendered \
QT_QPA_PLATFORM=offscreen .venv/bin/python tools/render_ui_scenes.py
```

## Acceptance

- No saturated blue field behind the route.
- No solid system-blue CTA.
- Active route signals remain distinguishable from locked and completed states.
- The narrow layout preserves the same color hierarchy.
- Full deterministic UI rendering completed without blank-capture failures.
