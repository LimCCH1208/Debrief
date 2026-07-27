# Build 1437 course route visual truth

The course-route renderer now marks onboarding as seen before loading the
curriculum. This keeps the first-run dimming mask out of the route screenshots.

## Verification

- `uv run pytest -q tests/test_ui_render_tools.py`
- Result: `6 passed`
- Render: `01-course-map-daily-active.png`

No production palette or layout changed in this audit. The screenshot shows the
existing neutral course route without the onboarding overlay.
