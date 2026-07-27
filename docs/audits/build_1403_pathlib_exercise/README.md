# Build 1403 Pathlib Exercise

## Result

- Installed app: `/Applications/debrief.app`
- Build: `1403`
- Source commit: `8a4b04af128e207f0a52fc74fbe4815f34de412f`
- Real project: `/Users/a1-6/Documents/debrief`
- The current course can teach `pathlib.Path` and let the learner verify
  lexical path operations in the isolated exercise sandbox.
- `Path("main.py").suffix` now completes with stdout `.py`.
- Filesystem access remains blocked before execution. The installed worker
  rejects `Path("secret.txt").read_text()` with exit code `126`.
- The blocked receipt now names a restricted capability instead of incorrectly
  describing a standard-library import as a forbidden keyword.

## Verification

- Focused exercise tests: `32 passed`
- Related teaching and exercise tests: `84 passed`
- Full test suite: `1201 passed`
- Packaged full test suite: `1201 passed`
- Installed frozen worker with macOS Seatbelt:
  - lexical `pathlib.Path` operation: exit `0`, stdout `.py`
  - filesystem read: exit `126`, `文件操作 read_text`
- Product and live-model flow gates: passed
- Quest motion and exercise sandbox gates: passed
- Keychain round-trip and cross-build gates: passed
- Native crash gate: passed, `0` new crash reports
- Foreground motion idle CPU: `2.049%` of one core
- Foreground motion RSS growth: `0.0 MB`

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1403-arm64-local-qa.dmg`
- SHA-256: `0c89320b0141faebbe42635b21f0fda859bba45ef4d6655fc5d074ee9bbfa01d`

## Screenshot

- `01-pathlib-exercise-passed.png`
- The desktop was locked during final capture, so this screenshot is a
  deterministic offscreen render of the production exercise component using
  the real sandbox result. The installed frozen worker was verified separately
  with the same code and macOS Seatbelt profile.
