# macOS runtime audit — 2026-07-12

## Scope

Packaged Apple Silicon app startup, project discovery, idle memory, duplicate
launch behavior, and SQLite startup contention. All destructive or model-backed
actions used isolated data under `/tmp`; no external API request was sent.

## Findings before repair

- Six lingering `debrief` processes were observed at the same time.
- Individual RSS ranged from roughly 328 MB to 542 MB; combined RSS exceeded
  2.2 GB.
- A fresh packaged app using the real user database stalled before the first
  agent-scan completion event while legacy processes still had the database open.
- Rebuilding `dist/debrief.app` while an older process still lazily imported
  pages from that path produced `zlib.error: incorrect header check` inside the
  PyInstaller archive. This was a direct reproducible cause of broken replay
  navigation and apparent app crashes during iterative builds.
- An empty HOME completed discovery in about 1.1 seconds; the real HOME scan of
  9 agent families and 7 valid projects completed in about 2.8 seconds.
- `litellm` was imported before any model action, including when no API key was
  configured.

## Repairs

- Added a `QLockFile` single-instance guard scoped to the user-data directory.
- Added explicit database close and lock release during normal shutdown.
- Deferred LiteLLM import until the first model request.
- Added a read-only current-schema check so a current database skips repeated
  startup DDL and v3 migration writes.
- Set SQLite connection and busy timeouts to two seconds for bounded recovery.
- Added a build guard that refuses to replace the dist bundle while any
  `debrief` process is alive. It checks the process name rather than only the
  current executable inode, so it also catches processes running a previously
  replaced bundle.
- Made packaged crash logs respect `DEBRIEF_DATA_DIR` for isolated audits.

## Verification after repair

- Idle packaged-app RSS without a model call: about 175 MB, down from the
  observed 328 MB baseline by roughly 47%.
- A duplicate launch against the same data directory exited successfully in
  0.22 seconds while the first instance stayed alive.
- With a separate SQLite connection holding `BEGIN IMMEDIATE`, the packaged app
  entered the restored curriculum path in under one second and completed the
  9-agent / 7-project scan about one second later.
- A copied 18 MB real database started normally from an isolated data directory.
- Automated regression gate: 386 tests passed.
- `scripts/build-mac.sh` produced and launched the arm64 app successfully.
- The build guard rejected five legacy processes before PyInstaller started;
  after graceful `TERM` cleanup, the same build completed normally.

## Remaining release evidence

- Direct GUI clicking through every packaged-app route remains to be repeated
  after the Mac desktop is unlocked; offscreen route rendering and automated
  navigation tests remain green.
- Formal Developer ID notarization still requires the owner's Apple certificate
  and Keychain notary profile.
