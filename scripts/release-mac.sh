#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP="$PWD/dist/debrief.app"
RELEASE_DIR="$PWD/dist/releases"
STAGING_DIR="$PWD/build/release-dmg"
VERIFY_DIR="$PWD/build/release-verify"
VERIFY_MOUNT="$VERIFY_DIR/mount"
VERIFY_APP="$VERIFY_DIR/debrief.app"
VERSION="$(awk -F '"' '/^version = / { print $2; exit }' pyproject.toml)"
TARGET_ARCH="${DEBRIEF_TARGET_ARCH:-arm64}"
CODESIGN_IDENTITY="${DEBRIEF_CODESIGN_IDENTITY:-}"
NOTARY_PROFILE="${DEBRIEF_NOTARY_PROFILE:-debrief-notary}"
READINESS_REPORT="${DEBRIEF_RELEASE_READINESS_REPORT:-$PWD/build/macos-release-readiness.json}"
READINESS_PYTHON="${DEBRIEF_READINESS_PYTHON:-}"
if [[ -z "$READINESS_PYTHON" ]]; then
  if [[ -x "$PWD/.venv/bin/python" ]]; then
    READINESS_PYTHON="$PWD/.venv/bin/python"
  else
    READINESS_PYTHON="python3"
  fi
fi

fail() {
  printf 'release error: %s\n' "$1" >&2
  exit 1
}

preflight() {
  "$READINESS_PYTHON" -c 'import sys, tomllib; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
    >/dev/null 2>&1 \
    || fail "release preflight requires Python 3.11+; set DEBRIEF_READINESS_PYTHON to the project Python"
  DEBRIEF_TARGET_ARCH="$TARGET_ARCH" \
  DEBRIEF_CODESIGN_IDENTITY="$CODESIGN_IDENTITY" \
  DEBRIEF_NOTARY_PROFILE="$NOTARY_PROFILE" \
  "$READINESS_PYTHON" scripts/check_macos_release_readiness.py --output "$READINESS_REPORT" \
    || fail "release readiness is incomplete; inspect $READINESS_REPORT"
}

preflight
BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
DMG="$RELEASE_DIR/debrief-${VERSION}-${BUILD_NUMBER}-${TARGET_ARCH}.dmg"
NOTARY_REPORT="$RELEASE_DIR/notary-${VERSION}-${BUILD_NUMBER}.json"
NOTARY_LOG="$RELEASE_DIR/notary-log-${VERSION}-${BUILD_NUMBER}.json"
MANIFEST="$DMG.manifest.json"
CRASH_GATE_MARKER="$PWD/build/release-native-crash-gate.marker"
CRASH_GATE_REPORT="$DMG.native-crash-gate.json"
RELEASE_SMOKE_DATA_ROOT="$PWD/build/release-smoke-data"
[[ -n "$VERSION" ]] || fail "project version is missing from pyproject.toml"
if [[ "${1:-}" == "--preflight" ]]; then
  printf 'release preflight passed: version=%s build=%s arch=%s report=%s\n' \
    "$VERSION" "$BUILD_NUMBER" "$TARGET_ARCH" "$READINESS_REPORT"
  exit 0
fi

[[ -z "$(git status --porcelain)" ]] \
  || fail "working tree must be clean before a release build"
GIT_COMMIT="$(git rev-parse HEAD)"
mkdir -p "$PWD/build"
rm -rf "$RELEASE_SMOKE_DATA_ROOT"
printf 'build=%s\n' "$BUILD_NUMBER" > "$CRASH_GATE_MARKER"

export DEBRIEF_BUILD_NUMBER="$BUILD_NUMBER"
export DEBRIEF_TARGET_ARCH="$TARGET_ARCH"
export DEBRIEF_CODESIGN_IDENTITY="$CODESIGN_IDENTITY"
scripts/build-mac.sh

[[ -d "$APP" ]] || fail "signed app bundle was not produced"
BACKGROUND_ONLY="$(plutil -extract LSBackgroundOnly raw "$APP/Contents/Info.plist" 2>/dev/null || printf 'false')"
[[ "$BACKGROUND_ONLY" != "true" ]] \
  || fail "release bundle is marked as a background-only app"
scripts/check-macos-privacy-descriptions.sh "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
SIGN_INFO="$(codesign -dv --verbose=4 "$APP" 2>&1)"
TEAM_ID="$(printf '%s\n' "$SIGN_INFO" | sed -n 's/^TeamIdentifier=//p' | head -n 1)"
[[ -n "$TEAM_ID" && "$TEAM_ID" != "not set" ]] || fail "signed app has no TeamIdentifier"
printf '%s\n' "$SIGN_INFO" | grep -E 'flags=.*\(runtime\)' >/dev/null \
  || fail "release app is missing hardened runtime"
printf '%s\n' "$SIGN_INFO" | grep -E '^Timestamp=' >/dev/null \
  || fail "release app is missing a secure signing timestamp"
codesign -d --entitlements :- "$APP" 2>&1 | grep -F "com.apple.security.get-task-allow" >/dev/null \
  && fail "release app must not include get-task-allow"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/exercise-sandbox" \
  "$APP/Contents/MacOS/debrief" --exercise-sandbox-smoke \
  || fail "packaged exercise sandbox smoke failed"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/quest-flow" \
QT_QPA_PLATFORM=offscreen \
"$APP/Contents/MacOS/debrief" --quest-flow-smoke \
  || fail "packaged course quest smoke failed"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/product-flow" \
QT_QPA_PLATFORM=offscreen \
"$APP/Contents/MacOS/debrief" --product-flow-smoke \
  || fail "packaged product flow smoke failed"
scripts/run-live-model-flow-smoke.sh "$APP/Contents/MacOS/debrief" \
  || fail "packaged live model flow smoke failed"

mkdir -p "$RELEASE_DIR"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"
ditto "$APP" "$STAGING_DIR/debrief.app"
ln -s /Applications "$STAGING_DIR/Applications"
rm -f \
  "$DMG" "$DMG.sha256" "$MANIFEST" "$NOTARY_REPORT" "$NOTARY_LOG" \
  "$CRASH_GATE_REPORT"
diskutil image create from --format UDZO "$STAGING_DIR" "$DMG"
codesign --force --timestamp --sign "$CODESIGN_IDENTITY" "$DMG"
hdiutil verify "$DMG"

xcrun notarytool submit "$DMG" \
  --keychain-profile "$NOTARY_PROFILE" \
  --wait \
  --output-format json > "$NOTARY_REPORT"
.venv/bin/python -c 'import json,sys; data=json.load(open(sys.argv[1])); status=data.get("status"); print("notary status:", status); raise SystemExit(0 if status == "Accepted" else 1)' "$NOTARY_REPORT" \
  || fail "Apple notarization was not accepted; inspect $NOTARY_REPORT"
SUBMISSION_ID="$(.venv/bin/python -c 'import json,sys; print(json.load(open(sys.argv[1])).get("id", ""))' "$NOTARY_REPORT")"
[[ -n "$SUBMISSION_ID" ]] || fail "accepted notarization response has no submission id"
xcrun notarytool log "$SUBMISSION_ID" "$NOTARY_LOG" \
  --keychain-profile "$NOTARY_PROFILE"
.venv/bin/python scripts/verify-macos-notary-log.py "$NOTARY_LOG" debrief.app \
  || fail "Apple notarization log does not cover debrief.app; inspect $NOTARY_LOG"

xcrun stapler staple -v "$DMG"
xcrun stapler validate -v "$DMG"
spctl -a -t open --context context:primary-signature -vv "$DMG"

rm -rf "$VERIFY_DIR"
mkdir -p "$VERIFY_MOUNT"
MOUNT_ATTACHED=0
cleanup_mount() {
  if [[ "$MOUNT_ATTACHED" == "1" ]]; then
    diskutil eject "$VERIFY_MOUNT" >/dev/null 2>&1 || true
    MOUNT_ATTACHED=0
  fi
}
trap cleanup_mount EXIT
MOUNT_ATTACHED=1
diskutil image attach --readOnly --mountOptions nobrowse --mountPoint "$VERIFY_MOUNT" "$DMG" >/dev/null
[[ -x "$VERIFY_MOUNT/debrief.app/Contents/MacOS/debrief" ]] \
  || fail "stapled DMG is missing debrief.app"
[[ ! -e "$VERIFY_MOUNT/LOCAL-QA-ONLY.txt" ]] \
  || fail "release DMG contains the local-QA marker"
ditto "$VERIFY_MOUNT/debrief.app" "$VERIFY_APP"
cleanup_mount
trap - EXIT

[[ "$(plutil -extract CFBundleShortVersionString raw "$VERIFY_APP/Contents/Info.plist")" == "$VERSION" ]] \
  || fail "distributed app version does not match pyproject.toml"
[[ "$(plutil -extract CFBundleVersion raw "$VERIFY_APP/Contents/Info.plist")" == "$BUILD_NUMBER" ]] \
  || fail "distributed app build number does not match the release"
[[ "$(plutil -extract CFBundleIdentifier raw "$VERIFY_APP/Contents/Info.plist")" == "ai.debrief.app" ]] \
  || fail "distributed app bundle identifier does not match the release channel"
scripts/check-macos-privacy-descriptions.sh "$VERIFY_APP"
[[ "$(lipo -archs "$VERIFY_APP/Contents/MacOS/debrief")" == "$TARGET_ARCH" ]] \
  || fail "distributed app architecture does not match the release channel"
codesign --verify --deep --strict --verbose=2 "$VERIFY_APP"
spctl -a --type execute -vv "$VERIFY_APP"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/distributed-exercise-sandbox" \
  "$VERIFY_APP/Contents/MacOS/debrief" --exercise-sandbox-smoke \
  || fail "distributed app exercise sandbox smoke failed"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/distributed-quest-flow" \
QT_QPA_PLATFORM=offscreen \
"$VERIFY_APP/Contents/MacOS/debrief" --quest-flow-smoke \
  || fail "distributed app course quest smoke failed"
DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/distributed-product-flow" \
QT_QPA_PLATFORM=offscreen \
"$VERIFY_APP/Contents/MacOS/debrief" --product-flow-smoke \
  || fail "distributed app product flow smoke failed"
scripts/run-live-model-flow-smoke.sh "$VERIFY_APP/Contents/MacOS/debrief" \
  || fail "distributed app live model flow smoke failed"
.venv/bin/python scripts/check-new-macos-crashes.py \
  --marker "$CRASH_GATE_MARKER" \
  --process debrief \
  --process debrief-exercise-worker \
  --expected-build "$BUILD_NUMBER" \
  --output "$CRASH_GATE_REPORT" \
  || fail "macOS wrote a native debrief crash report during signed release verification"
(cd "$RELEASE_DIR" && shasum -a 256 "$(basename "$DMG")" > "$(basename "$DMG.sha256")")
.venv/bin/python scripts/write-macos-release-manifest.py \
  --dmg "$DMG" \
  --output "$MANIFEST" \
  --version "$VERSION" \
  --build "$BUILD_NUMBER" \
  --arch "$TARGET_ARCH" \
  --bundle-id ai.debrief.app \
  --git-commit "$GIT_COMMIT" \
  --team-id "$TEAM_ID" \
  --notary-report "$NOTARY_REPORT" \
  --notary-log "$NOTARY_LOG" \
  --native-crash-report "$CRASH_GATE_REPORT"

printf 'Released: %s\nChecksum: %s\nManifest: %s\nNotary log: %s\nNative crash gate: %s\n' \
  "$DMG" "$DMG.sha256" "$MANIFEST" "$NOTARY_LOG" "$CRASH_GATE_REPORT"
