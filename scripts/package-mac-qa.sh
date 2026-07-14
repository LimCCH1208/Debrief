#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DEFAULT_APP="$PWD/dist/debrief.app"
APP="${2:-${DEBRIEF_QA_APP:-$DEFAULT_APP}}"
QA_DIR="$PWD/dist/qa"
STAGING_DIR="$PWD/build/qa-dmg"
VERSION="$(awk -F '"' '/^version = / { print $2; exit }' pyproject.toml)"
MOUNT_DIR="$PWD/build/qa-dmg-mount"

fail() {
  printf 'qa package error: %s\n' "$1" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
[[ "$(uname -m)" == "arm64" ]] || fail "local QA package requires Apple Silicon"
[[ -n "$VERSION" ]] || fail "project version is missing"

if [[ -n "${1:-}" && "${1:-}" != "--skip-build" ]]; then
  fail "usage: package-mac-qa.sh [--skip-build [app-path]]"
elif [[ "${1:-}" != "--skip-build" ]]; then
  [[ "$APP" == "$DEFAULT_APP" ]] \
    || fail "DEBRIEF_QA_APP requires --skip-build"
  BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
  DEBRIEF_BUILD_NUMBER="$BUILD_NUMBER" DEBRIEF_TARGET_ARCH=arm64 scripts/build-mac.sh
elif [[ -n "${3:-}" ]]; then
  fail "usage: package-mac-qa.sh [--skip-build [app-path]]"
else
  [[ -d "$APP" ]] || fail "QA app bundle does not exist: $APP"
  APP_BUILD_NUMBER="$(plutil -extract CFBundleVersion raw "$APP/Contents/Info.plist")"
  BUILD_NUMBER="$(DEBRIEF_BUILD_NUMBER="${DEBRIEF_BUILD_NUMBER:-$APP_BUILD_NUMBER}" scripts/resolve-mac-build-number.sh)"
fi

[[ -d "$APP" ]] || fail "QA app bundle does not exist: $APP"
[[ "$BUILD_NUMBER" =~ ^[0-9]+([.][0-9]+)*$ ]] \
  || fail "DEBRIEF_BUILD_NUMBER must contain digits and dots"
DMG="$QA_DIR/debrief-${VERSION}-${BUILD_NUMBER}-arm64-local-qa.dmg"
CHECKSUM="$DMG.sha256"
MANIFEST="$DMG.manifest.json"
codesign --verify --deep --strict "$APP"
[[ "$(plutil -extract CFBundleIdentifier raw "$APP/Contents/Info.plist")" == "ai.debrief.app" ]] \
  || fail "unexpected bundle identifier"
[[ "$(plutil -extract CFBundleShortVersionString raw "$APP/Contents/Info.plist")" == "$VERSION" ]] \
  || fail "bundle version does not match pyproject.toml"
[[ "$(plutil -extract CFBundleVersion raw "$APP/Contents/Info.plist")" == "$BUILD_NUMBER" ]] \
  || fail "bundle build number does not match the QA package"
BACKGROUND_ONLY="$(plutil -extract LSBackgroundOnly raw "$APP/Contents/Info.plist" 2>/dev/null || printf 'false')"
[[ "$BACKGROUND_ONLY" != "true" ]] \
  || fail "bundle is marked as a background-only app"
[[ "$(lipo -archs "$APP/Contents/MacOS/debrief")" == "arm64" ]] \
  || fail "bundle executable is not arm64-only"
WORKER="$APP/Contents/MacOS/debrief-exercise-worker"
[[ -x "$WORKER" ]] || fail "bundle is missing the exercise worker"
[[ "$(lipo -archs "$WORKER")" == "arm64" ]] \
  || fail "exercise worker is not arm64-only"
! otool -L "$WORKER" | grep -q Qt \
  || fail "exercise worker must not link Qt"

mkdir -p "$QA_DIR"
rm -rf "$STAGING_DIR"
mkdir -p "$STAGING_DIR"
ditto "$APP" "$STAGING_DIR/debrief.app"
ln -s /Applications "$STAGING_DIR/Applications"
printf '%s\n' \
  'LOCAL QA BUILD ONLY' \
  'This disk image uses an ad-hoc signature and is not notarized for distribution.' \
  > "$STAGING_DIR/LOCAL-QA-ONLY.txt"

rm -f "$DMG" "$CHECKSUM" "$MANIFEST"
diskutil image create from --format UDZO "$STAGING_DIR" "$DMG"
hdiutil verify "$DMG"

rm -rf "$MOUNT_DIR"
mkdir -p "$MOUNT_DIR"
cleanup_mount() {
  hdiutil detach "$MOUNT_DIR" >/dev/null 2>&1 || true
  rmdir "$MOUNT_DIR" >/dev/null 2>&1 || true
}
trap cleanup_mount EXIT
diskutil image attach --readOnly --mountOptions nobrowse --mountPoint "$MOUNT_DIR" "$DMG" >/dev/null
[[ -x "$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" ]] || fail "mounted DMG is missing debrief.app"
[[ -f "$MOUNT_DIR/LOCAL-QA-ONLY.txt" ]] || fail "mounted DMG is missing its QA-only marker"
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --exercise-sandbox-smoke \
  || fail "mounted DMG exercise sandbox smoke failed"
rm -rf "$PWD/build/qa-dmg-smoke"
DEBRIEF_DATA_DIR="$PWD/build/qa-dmg-smoke" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke")" == "700" ]] \
  || fail "packaged app data directory is not private"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke/temp")" == "700" ]] \
  || fail "packaged app database directory is not private"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke/temp/debrief.db")" == "600" ]] \
  || fail "packaged app database file is not private"
cleanup_mount
trap - EXIT

shasum -a 256 "$DMG" > "$CHECKSUM"
SHA256="$(awk '{print $1}' "$CHECKSUM")"
printf '{\n  "product": "debrief",\n  "version": "%s",\n  "build": "%s",\n  "arch": "arm64",\n  "bundle_id": "ai.debrief.app",\n  "signature": "ad-hoc",\n  "notarized": false,\n  "sha256": "%s"\n}\n' \
  "$VERSION" "$BUILD_NUMBER" "$SHA256" > "$MANIFEST"

printf 'Local QA DMG: %s\nChecksum: %s\nManifest: %s\n' "$DMG" "$CHECKSUM" "$MANIFEST"
