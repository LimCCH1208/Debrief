# Build 867 local course map audit

## Goal

Keep the course-first product flow usable before a learner configures an API:

1. Open an indexed project.
2. See the complete course route immediately.
3. Understand what each quest teaches.
4. Configure a review model only when generated teaching and exercises are needed.

## Reproduction before the fix

Build 866 opened the `复盘路线中断` state for the indexed debrief project when
no API key was configured. The only course row was `选择模型后生成课程`, so the
learner could not see what the course would contain.

## Build 867 result

- A deterministic local outline is built from the existing concept index.
- The outline contains language foundations, project-specific symbols,
  cross-module data flow, and a final review quest.
- Local outlines contain no fabricated lesson body or exercise. Those remain
  model-generated after the learner selects an official or relay provider.
- Quest titles use two readable lines instead of truncating the learning goal.
- Existing model-generated curricula and cached progress retain their behavior.
- Database concept rows using `file_path` now participate in language detection.

## Evidence

- Visual: [01-local-course-map.png](01-local-course-map.png)
- Focused course tests: 73 passed.
- Full suite: 612 passed with `PYTHONPATH=.:src uv run pytest -q`.
- Package smoke: product flow, quest flow, and exercise sandbox passed.
- Installed app: `/Applications/debrief.app`, build 867.
- Installed executable matches `dist/debrief.app` byte for byte.
- `codesign --verify --deep --strict /Applications/debrief.app` passed.
- No new `debrief` crash report was created during this round.
- DMG SHA-256: `bb4e1a226f0f1917b7b171df67677232759648fca75c3677f1f490718107e859`.

The screenshot was rendered from the production `CurriculumView` with the real
debrief project index. The installed application was launched successfully, but
macOS was locked during the final Computer Use pass, so this round does not claim
an unlocked-window screenshot.
