# build 813-814 course-first flow audit

Date: 2026-07-14  
Platform: macOS, packaged arm64 app  
Project state: existing `screen-assistant` course, no configured model API key

## Walkthrough

1. Returning learner course recovery: healthy. The app restores the existing 23-level course and keeps `课程闯关` selected. Evidence: `01-resumed-course.jpg`.
2. Continue without a model key: healthy. The current level remains visible and changes to a recoverable `当前关卡等待模型` state instead of losing the course. Evidence: `02-after-continue.jpg`.
3. Model recovery entry: healthy. `选择复盘模型` opens the model picker directly, and cancel returns to the same course map. Evidence: `03-model-picker.jpg`, `04-returned-to-course.jpg`.
4. Project memory navigation: healthy. The bottom navigation returns to the Agent source overview. Evidence: `05-project-memory.jpg`.
5. Empty source explanation: healthy. Cursor reports that local configuration, sessions, and backup logs were checked and that no associated project data was found. Evidence: `06-agent-empty-sources.jpg`, `07-empty-agent-detail.jpg`.
6. Agent source accessibility: build 813 failed because custom frame cards were flattened into one text block in the macOS accessibility tree. Build 814 fixes this by exposing every source as a native button with its own name and description. The packaged app opened Hermes through that button. Evidence: `08-agent-buttons-build814.jpg`.

## Verification boundary

This audit did not send a paid provider request or use a real API key. It verifies the complete local recovery path up to model configuration, packaged-app navigation, empty-state honesty, and native Agent source activation.
