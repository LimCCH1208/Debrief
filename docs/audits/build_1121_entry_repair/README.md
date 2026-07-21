# Build 1121 stale entry evidence repair

## Real-project finding

The local outline builder already resolved declared project entry points, but
the cache-recovery binder trusted any existing lesson reference. An older
course could therefore keep a semantically wrong file even after the project
entry became known.

The repair now:

- corrects only lessons that explicitly describe the project entry;
- accepts only a declared or conventional entry file for that correction;
- preserves existing learner answers, grades, and runtime receipts;
- replaces the old project-evidence section in place instead of adding a
  duplicate section; and
- leaves complete non-entry lessons untouched without reopening the project
  tree.

## Installed Hermes acceptance

- Installed `/Applications/debrief.app` reports build `1121`.
- The real Hermes index supplied 980 concepts in read-only mode.
- Its declared console entry resolved to `hermes_cli/main.py:10931`.
- Starting the first quest and selecting the code-evidence route opened that
  file at `if __name__ == "__main__"` and bound the review input to line 10931.
- The installed application closed normally after the walkthrough.
- The user database SHA-256 stayed unchanged across replacement:
  `c5e534193c58fdd901ad6aa481005fb779096c13d2e47884d3b9ccd88187232d`.

## Verification

- Entry, curriculum, project-scanner, main-window, and lesson tests:
  `183 passed`.
- Full packaged source suite: `905 passed`.
- Quest, product, local-model interruption, cross-process resume, exercise
  sandbox, cross-build Keychain, reinstall persistence, idle-power, and native
  crash gates passed.
- Foreground animated idle budget: `2.094%` of one core and `0.016 MB` RSS
  growth.
- DMG SHA-256:
  `fa8fcf3963091e6845f3a5a65983726f99130508551fad24d68b96b42eb7800c`.

## Evidence

- `installed-hermes-code-evidence.png`
- `package-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
