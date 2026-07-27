# Build 1450: Project Selection Epoch

Date: 2026-07-28

## Scope

- Give every project import or indexed-project activation a monotonically
  increasing request identity.
- Discard queued project activations when the learner has selected a newer
  project before the Qt callback runs.
- Bind delayed course-resume callbacks to both the selected project identity
  and the request identity.
- Prevent the model-setup return callback from opening a lesson after the
  curriculum view has switched project context.
- Keep all delayed callbacks owned by their Qt widget so window destruction
  cancels them.

## Acceptance Evidence

- `uv run python -m py_compile src/debrief/app/import_controller.py src/debrief/ui/curriculum_view.py`
- `uv run pytest -q tests/test_import_controller.py tests/test_curriculum_view.py tests/test_qt_lifecycle.py -x`
  - 84 passed
- `uv run pytest -q tests/test_main_window_shell.py tests/test_import_controller.py tests/test_curriculum_view.py tests/test_qt_lifecycle.py -x`
  - 163 passed
- `uv run pytest -q`
  - 1242 passed in 63.99s
- `git diff --check`

## Regression Scenarios

- A queued indexed-project restore cannot override a newer Agent project
  selection.
- A queued lesson resume cannot open after the current project changes.
- A model-setup resume cannot open an identically named lesson from the next
  project.

## Notes

This round changes lifecycle behavior only. It does not change the visible UI,
so no new application screenshot or installed build was produced.
