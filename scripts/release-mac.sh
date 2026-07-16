#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP="$PWD/dist/debrief.app"
RELEASE_DIR="$PWD/dist/releases"
STAGING_DIR="$PWD/build/release-dmg"
VERSION="$(awk -F '"' '/^version = / { print $2; exit }' pyproject.toml)"
BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
TARGET_ARCH="${DEBRIEF_TARGET_ARCH:-arm64}"
CODESIGN_IDENTITY="${DEBRIEF_CODESIGN_IDENTITY:-}"
NOTARY_PROFILE="${DEBRIEF_NOTARY_PROFILE:-debrief-notary}"
DMG="$RELEASE_DIR/debrief-${VERSION}-${BUILD_NUMBER}-${TARGET_ARCH}.dmg"
NOTARY_REPORT="$RELEASE_DIR/notary-${VERSION}-${BUILD_NUMBER}.json"
NOTARY_LOG="$RELEASE_DIR/notary-log-${VERSION}-${BUILD_NUMBER}.json"

fail() {
  printf 'release error: %s\n' "$1" >&2
  exit 1
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "missing required command: $1"
}

preflight() {
  [[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
  [[ "$TARGET_ARCH" == "arm64" ]] || fail "current release channel supports arm64 only"
  [[ "$BUILD_NUMBER" =~ ^[0-9]+([.][0-9]+)*$ ]] || fail "DEBRIEF_BUILD_NUMBER must contain digits and dots"
  [[ -n "$CODESIGN_IDENTITY" ]] || fail "set DEBRIEF_CODESIGN_IDENTITY to a Developer ID Application identity"
  [[ "$CODESIGN_IDENTITY" == Developer\ ID\ Application:* ]] || fail "release identity must be Developer ID Application"
  require_command security
  require_command codesign
  require_command diskutil
  require_command hdiutil
  require_command ditto
  require_command spctl
  require_command shasum
  require_command xcrun
  security find-identity -v -p codesigning | grep -F "$CODESIGN_IDENTITY" >/dev/null \
    || fail "Developer ID identity is not installed in the current keychain"
  xcrun notarytool history --keychain-profile "$NOTARY_PROFILE" --output-format json >/dev/null \
    || fail "notary profile '$NOTARY_PROFILE' is missing or cannot authenticate"
}

preflight
[[ -n "$VERSION" ]] || fail "project version is missing from pyproject.toml"
if [[ "${1:-}" == "--preflight" ]]; then
  printf 'release preflight passed: version=%s build=%s arch=%s\n' "$VERSION" "$BUILD_NUMBER" "$TARGET_ARCH"
  exit 0
fi

[[ -z "$(git status --porcelain)" ]] \
  || fail "working tree must be clean before a release build"

export DEBRIEF_BUILD_NUMBER="$BUILD_NUMBER"
export DEBRIEF_TARGET_ARCH="$TARGET_ARCH"
export DEBRIEF_CODESIGN_IDENTITY="$CODESIGN_IDENTITY"
scripts/build-mac.sh

[[ -d "$APP" ]] || fail "signed app bundle was not produced"
BACKGROUND_ONLY="$(plutil -extract LSBackgroundOnly raw "$APP/Contents/Info.plist" 2>/dev/null || printf 'false')"
[[ "$BACKGROUND_ONLY" != "true" ]] \
  || fail "release bundle is marked as a background-only app"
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
"$APP/Contents/MacOS/debrief" --exercise-sandbox-smoke \
  || fail "packaged exercise sandbox smoke failed"
QT_QPA_PLATFORM=offscreen \
"$APP/Contents/MacOS/debrief" --quest-flow-smoke \
  || fail "packaged course quest smoke failed"

mkdir -p "$RELEASE_DIR"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"
ditto "$APP" "$STAGING_DIR/debrief.app"
ln -s /Applications "$STAGING_DIR/Applications"
rm -f "$DMG" "$DMG.sha256" "$NOTARY_REPORT" "$NOTARY_LOG"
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
.venv/bin/python -c 'import json,sys; data=json.load(open(sys.argv[1])); issues=data.get("issues") or []; print("notary issues:", len(issues)); raise SystemExit(0 if not issues else 1)' "$NOTARY_LOG" \
  || fail "Apple notarization log contains issues; inspect $NOTARY_LOG"

xcrun stapler staple -v "$DMG"
xcrun stapler validate -v "$DMG"
spctl -a -t open --context context:primary-signature -vv "$DMG"
spctl -a --type execute -vv "$APP"
shasum -a 256 "$DMG" > "$DMG.sha256"

printf 'Released: %s\nChecksum: %s\nNotary log: %s\n' "$DMG" "$DMG.sha256" "$NOTARY_LOG"
