# Build 925 current user journey

Current frozen-App walkthrough of the real local Agent index and course-first route.

## Verified journey

1. `01-agent-home.jpeg`: real local scan found 9 Agent sources and 10 projects.
2. `02-codex-projects.jpeg`: Codex opens its four discovered project memories.
3. `03-course-map.jpeg`: the selected `debrief` project opens the course-first route.

## Course color correction

The original course map used saturated cyan for labels and nodes, a large blue-violet
background field, and a pure electric-blue primary button at the same time. This made
the accent feel detached from the restrained graphite shell.

The corrected system keeps the layout and behavior unchanged while:

- returning large surfaces to graphite;
- reserving muted ice-steel blue for current-state endpoints;
- using sage and low-chroma gold only for semantic state variation;
- replacing the solid blue CTA with a dark material button and a restrained cold edge.

Evidence:

- `04-course-map-muted-source.png`: inspected source render at the target logical viewport.
- `05-course-map-color-comparison.png`: direct before/after comparison.

## Verification

- `57 passed`: curriculum view and theme accessibility tests.
- `756 passed`: full suite run by `scripts/build-mac.sh`.
- Cross-platform frozen-bundle smoke passed for `dist/debrief/debrief`.
- `git diff --check` passed.
