# Build 845 Agent Home Audit

Build 845 restores the intended product entry order after removing Mira and
Rowan:

`Agent chooser -> Agent project memory -> course quest map`

The virtual teachers stay removed. The Agent chooser is not a teacher surface
and remains the application homepage.

## Verified Behavior

- A packaged launch with an existing local database remains on the Agent
  chooser instead of automatically replacing it with the latest course.
- The homepage still exposes Hermes, Claude Code, Cursor, VSCode, Codex,
  OpenClaw, Antigravity, Gemini CLI, and GitHub Copilot in the first scan.
- Opening Claude Code and choosing the indexed `screen-assistant` project opens
  its existing 23-quest course map without rescanning or requesting a model.
- The course map contains no virtual-teacher portrait, selector, or dialogue.
- The application exits normally after the walkthrough.

## Evidence

- `01-agent-home.jpg`: real packaged Build 845 startup with the Agent chooser.
- `02-agent-project-course-map.jpg`: the real indexed `screen-assistant` course
  after selecting it through Claude Code.
- Full suite: `553 passed`.
- Package: `debrief-0.1.0-845-arm64-local-qa.dmg`.
- Package SHA-256:
  `aa5e3f4b9b3407c289ac06d3aee3d104e00e2a1503857bf9bac2ea6eb6e7c8c3`.
- QA gates: arm64 build, ad-hoc signing, CRC verification, exercise sandbox
  smoke, quest-flow smoke, two installed launches, and database preservation.

Developer ID signing and Apple notarization remain external release gates.
