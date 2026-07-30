#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DEFAULT_APP="$PWD/dist/debrief.app"
APP="${2:-${DEBRIEF_QA_APP:-$DEFAULT_APP}}"
QA_DIR="$PWD/dist/qa"
STAGING_DIR="$PWD/build/qa-dmg"
VERSION="$(awk -F '"' '/^version = / { print $2; exit }' pyproject.toml)"
MOUNT_DIR="$PWD/build/qa-dmg-mount"
INSTALL_ROOT="$PWD/build/qa-install-smoke"
INSTALL_APP="$INSTALL_ROOT/Applications/debrief.app"
INSTALL_DATA="$INSTALL_ROOT/user-data"
INSTALL_MARKER="$INSTALL_DATA/install-persistence.marker"
CRASH_GATE_MARKER="$PWD/build/qa-native-crash-gate.marker"
QA_SMOKE_DATA_ROOT="$PWD/build/qa-packaged-smoke-data"
PREVIOUS_APP="${DEBRIEF_QA_PREVIOUS_APP:-}"
SOURCE_HEAD_VERIFIED=false
if [[ -z "$PREVIOUS_APP" && -d "/Applications/debrief.app" ]]; then
  PREVIOUS_APP="/Applications/debrief.app"
fi

fail() {
  printf 'qa package error: %s\n' "$1" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
[[ "$(uname -m)" == "arm64" ]] || fail "local QA package requires Apple Silicon"
[[ -n "$VERSION" ]] || fail "project version is missing"
mkdir -p "$PWD/build"
rm -rf "$QA_SMOKE_DATA_ROOT"
printf 'qa-package-start\n' > "$CRASH_GATE_MARKER"

if [[ -n "${1:-}" && "${1:-}" != "--skip-build" ]]; then
  fail "usage: package-mac-qa.sh [--skip-build [app-path]]"
elif [[ "${1:-}" != "--skip-build" ]]; then
  [[ "$APP" == "$DEFAULT_APP" ]] \
    || fail "DEBRIEF_QA_APP requires --skip-build"
  SOURCE_CHECK_PYTHON="$PWD/.venv/bin/python"
  if [[ ! -x "$SOURCE_CHECK_PYTHON" ]]; then
    SOURCE_CHECK_PYTHON="$(command -v python3 || true)"
  fi
  [[ -n "$SOURCE_CHECK_PYTHON" ]] \
    || fail "Python 3 is required to verify packaged inputs"
  "$SOURCE_CHECK_PYTHON" scripts/check_build_source_clean.py \
    || fail "packaged inputs must match Git HEAD before a QA build"
  SOURCE_HEAD_VERIFIED=true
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
GIT_COMMIT="$(git rev-parse HEAD)"
GIT_SHORT_COMMIT="${GIT_COMMIT:0:12}"
DMG="$QA_DIR/debrief-${VERSION}-${BUILD_NUMBER}-arm64-local-qa.dmg"
CHECKSUM="$DMG.sha256"
MANIFEST="$DMG.manifest.json"
CRASH_GATE_REPORT="$DMG.native-crash-gate.json"
IDLE_POWER_REPORT="$DMG.idle-power.json"
LIVE_MODEL_AUDIT_DIR="$QA_DIR/debrief-${VERSION}-${BUILD_NUMBER}-${GIT_SHORT_COMMIT}-live-model"
QUEST_MOTION_AUDIT_DIR="$QA_DIR/debrief-${VERSION}-${BUILD_NUMBER}-${GIT_SHORT_COMMIT}-quest-motion"
KEYCHAIN_QA_SERVICE="com.debrief.qa.package-$BUILD_NUMBER"
KEYCHAIN_QA_ACCOUNT="local-qa"
KEYCHAIN_QA_SECRET="qa-$(uuidgen)-$(uuidgen)"
KEYCHAIN_CROSS_BUILD_GATE=false
codesign --verify --deep --strict "$APP"
SIGN_INFO="$(codesign -dv --verbose=4 "$APP" 2>&1)"
DESIGNATED_REQUIREMENT="$(codesign -dr - "$APP" 2>&1)"
[[ "$DESIGNATED_REQUIREMENT" != *"cdhash"* ]] \
  || fail "local QA app designated requirement is tied to one build hash"
if [[ "$SIGN_INFO" == *"Signature=adhoc"* ]]; then
  [[ "$DESIGNATED_REQUIREMENT" == *'designated => identifier "ai.debrief.app"'* ]] \
    || fail "local QA ad-hoc signature is missing the stable app requirement"
  SIGNATURE_MODE="local-adhoc"
  KEYCHAIN_IDENTITY_STABLE=false
else
  SIGNATURE_MODE="developer-id"
  KEYCHAIN_IDENTITY_STABLE=true
fi
[[ "$(plutil -extract CFBundleIdentifier raw "$APP/Contents/Info.plist")" == "ai.debrief.app" ]] \
  || fail "unexpected bundle identifier"
[[ "$(plutil -extract CFBundleShortVersionString raw "$APP/Contents/Info.plist")" == "$VERSION" ]] \
  || fail "bundle version does not match pyproject.toml"
[[ "$(plutil -extract CFBundleVersion raw "$APP/Contents/Info.plist")" == "$BUILD_NUMBER" ]] \
  || fail "bundle build number does not match the QA package"
BACKGROUND_ONLY="$(plutil -extract LSBackgroundOnly raw "$APP/Contents/Info.plist" 2>/dev/null || printf 'false')"
[[ "$BACKGROUND_ONLY" != "true" ]] \
  || fail "bundle is marked as a background-only app"
scripts/check-macos-privacy-descriptions.sh "$APP"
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
  'This disk image uses an ad-hoc local QA signature and is not notarized for distribution.' \
  'Credentials from older builds may need one final re-entry; credentials saved by this build survive later replacements.' \
  > "$STAGING_DIR/LOCAL-QA-ONLY.txt"

rm -f "$DMG" "$CHECKSUM" "$MANIFEST" "$CRASH_GATE_REPORT" "$IDLE_POWER_REPORT"
diskutil image create from --format UDZO "$STAGING_DIR" "$DMG"
hdiutil verify "$DMG"

rm -rf "$MOUNT_DIR"
mkdir -p "$MOUNT_DIR"
cleanup_mount() {
  diskutil eject "$MOUNT_DIR" >/dev/null 2>&1 || true
  rmdir "$MOUNT_DIR" >/dev/null 2>&1 || true
}
trap cleanup_mount EXIT
diskutil image attach --readOnly --mountOptions nobrowse --mountPoint "$MOUNT_DIR" "$DMG" >/dev/null
[[ -x "$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" ]] || fail "mounted DMG is missing debrief.app"
[[ -f "$MOUNT_DIR/LOCAL-QA-ONLY.txt" ]] || fail "mounted DMG is missing its QA-only marker"
DEBRIEF_KEYCHAIN_SERVICE="$KEYCHAIN_QA_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$KEYCHAIN_QA_ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$KEYCHAIN_QA_SECRET" \
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/credential-store" \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --credential-store-smoke write \
  || fail "mounted DMG credential-store write smoke failed"
DEBRIEF_KEYCHAIN_SERVICE="$KEYCHAIN_QA_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$KEYCHAIN_QA_ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$KEYCHAIN_QA_SECRET" \
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/credential-store" \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --credential-store-smoke read \
  || fail "mounted DMG credential-store read smoke failed"
DEBRIEF_KEYCHAIN_SERVICE="$KEYCHAIN_QA_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$KEYCHAIN_QA_ACCOUNT" \
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/credential-store" \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --credential-store-smoke delete \
  || fail "mounted DMG credential-store delete smoke failed"
if [[ -n "$PREVIOUS_APP" ]]; then
  DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/keychain-upgrade" \
    scripts/check-mac-keychain-upgrade.sh \
    "$PREVIOUS_APP" \
    "$MOUNT_DIR/debrief.app" \
    || fail "mounted DMG cross-build credential-store smoke failed"
  KEYCHAIN_CROSS_BUILD_GATE=true
fi
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/exercise-sandbox" \
  "$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --exercise-sandbox-smoke \
  || fail "mounted DMG exercise sandbox smoke failed"
rm -rf "$QUEST_MOTION_AUDIT_DIR"
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/quest-flow" \
DEBRIEF_REDUCE_MOTION=0 \
DEBRIEF_QA_QUEST_MOTION_DIR="$QUEST_MOTION_AUDIT_DIR" \
QT_QPA_PLATFORM=offscreen \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --quest-flow-smoke \
  || fail "mounted DMG quest flow smoke failed"
[[ -s "$QUEST_MOTION_AUDIT_DIR/report.json" ]] \
  || fail "quest motion report was not preserved"
[[ -s "$QUEST_MOTION_AUDIT_DIR/06-settlement.png" ]] \
  || fail "quest settlement screenshot was not preserved"
[[ -s "$QUEST_MOTION_AUDIT_DIR/07-next-quest-opened.png" ]] \
  || fail "direct next quest screenshot was not preserved"
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/curriculum-cache" \
  "$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --curriculum-cache-smoke \
  || fail "mounted DMG curriculum cache recovery smoke failed"
DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/product-flow" \
QT_QPA_PLATFORM=offscreen \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" --product-flow-smoke \
  || fail "mounted DMG product flow smoke failed"
.venv/bin/python scripts/run_live_model_flow_smoke.py \
  "$MOUNT_DIR/debrief.app/Contents/MacOS/debrief" \
  --project "$PWD" \
  --audit-dir "$LIVE_MODEL_AUDIT_DIR" \
  --native-credential-store \
  || fail "mounted DMG real-project live model flow smoke failed"
[[ -s "$LIVE_MODEL_AUDIT_DIR/journey.json" ]] \
  || fail "live model journey audit was not preserved"
[[ -s "$LIVE_MODEL_AUDIT_DIR/backend-journey.json" ]] \
  || fail "real-project backend journey audit was not preserved"
[[ -s "$LIVE_MODEL_AUDIT_DIR/requests.jsonl" ]] \
  || fail "live model request audit was not preserved"
[[ -d "$LIVE_MODEL_AUDIT_DIR/screenshots" ]] \
  || fail "live model screenshot audit was not preserved"
rm -rf "$PWD/build/qa-dmg-smoke"
DEBRIEF_DATA_DIR="$PWD/build/qa-dmg-smoke" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_USE_KEYCHAIN=0 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$MOUNT_DIR/debrief.app/Contents/MacOS/debrief"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke")" == "700" ]] \
  || fail "packaged app data directory is not private"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke/temp")" == "700" ]] \
  || fail "packaged app database directory is not private"
[[ "$(stat -f '%Lp' "$PWD/build/qa-dmg-smoke/temp/debrief.db")" == "600" ]] \
  || fail "packaged app database file is not private"

rm -rf "$INSTALL_ROOT"
mkdir -p "$INSTALL_ROOT/Applications"
ditto "$MOUNT_DIR/debrief.app" "$INSTALL_APP"
codesign --verify --deep --strict "$INSTALL_APP"
[[ "$(plutil -extract CFBundleVersion raw "$INSTALL_APP/Contents/Info.plist")" == "$BUILD_NUMBER" ]] \
  || fail "installed app build number does not match the QA package"
DEBRIEF_DATA_DIR="$INSTALL_DATA" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_USE_KEYCHAIN=0 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$INSTALL_APP/Contents/MacOS/debrief"
[[ -f "$INSTALL_DATA/temp/debrief.db" ]] \
  || fail "installed app did not initialize its database"
FIRST_DB_SHA256="$(shasum -a 256 "$INSTALL_DATA/temp/debrief.db" | awk '{print $1}')"
printf 'build=%s\n' "$BUILD_NUMBER" > "$INSTALL_MARKER"
chmod 600 "$INSTALL_MARKER"

rm -rf "$INSTALL_APP"
ditto "$MOUNT_DIR/debrief.app" "$INSTALL_APP"
codesign --verify --deep --strict "$INSTALL_APP"
DEBRIEF_DATA_DIR="$INSTALL_DATA" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_USE_KEYCHAIN=0 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$INSTALL_APP/Contents/MacOS/debrief"
[[ "$(cat "$INSTALL_MARKER")" == "build=$BUILD_NUMBER" ]] \
  || fail "reinstall did not preserve isolated user data"
[[ "$(shasum -a 256 "$INSTALL_DATA/temp/debrief.db" | awk '{print $1}')" == "$FIRST_DB_SHA256" ]] \
  || fail "reinstall changed the existing user database"
[[ "$(stat -f '%Lp' "$INSTALL_DATA")" == "700" ]] \
  || fail "installed app data directory is not private"
[[ "$(stat -f '%Lp' "$INSTALL_DATA/temp/debrief.db")" == "600" ]] \
  || fail "reinstalled app database file is not private"
[[ ! -e "$INSTALL_DATA/crash.log" ]] \
  || fail "installed app wrote a crash log during launch validation"
.venv/bin/python scripts/check-mac-app-idle.py \
  --app "$INSTALL_APP" \
  --data-dir "$INSTALL_ROOT/idle-power-data" \
  --expected-build "$BUILD_NUMBER" \
  --output "$IDLE_POWER_REPORT" \
  || fail "installed app exceeded the idle power budget"
cleanup_mount
trap - EXIT

.venv/bin/python scripts/check-new-macos-crashes.py \
  --marker "$CRASH_GATE_MARKER" \
  --process debrief \
  --process debrief-exercise-worker \
  --expected-build "$BUILD_NUMBER" \
  --output "$CRASH_GATE_REPORT" \
  || fail "macOS wrote a native debrief crash report during QA packaging"
(cd "$QA_DIR" && shasum -a 256 "$(basename "$DMG")" > "$(basename "$CHECKSUM")")
SHA256="$(awk '{print $1}' "$CHECKSUM")"
printf '{\n  "product": "debrief",\n  "version": "%s",\n  "build": "%s",\n  "git_commit": "%s",\n  "source_head_verified": %s,\n  "arch": "arm64",\n  "bundle_id": "ai.debrief.app",\n  "signature": "%s",\n  "notarized": false,\n  "installed_launches": 3,\n  "installed_data_preserved": true,\n  "installed_database_preserved": true,\n  "keychain_identity_stable": %s,\n  "keychain_roundtrip_gate": true,\n  "keychain_cross_build_gate": %s,\n  "keychain_gui_restart_gate": true,\n  "live_model_gate": true,\n  "live_model_audit_dir": "%s",\n  "quest_motion_gate": true,\n  "quest_motion_audit_dir": "%s",\n  "idle_power_gate": true,\n  "idle_power_report": "%s",\n  "native_crash_gate": true,\n  "native_crash_processes": ["debrief", "debrief-exercise-worker"],\n  "native_crash_report": "%s",\n  "sha256": "%s"\n}\n' \
  "$VERSION" "$BUILD_NUMBER" "$GIT_COMMIT" "$SOURCE_HEAD_VERIFIED" "$SIGNATURE_MODE" "$KEYCHAIN_IDENTITY_STABLE" "$KEYCHAIN_CROSS_BUILD_GATE" "$(basename "$LIVE_MODEL_AUDIT_DIR")" "$(basename "$QUEST_MOTION_AUDIT_DIR")" "$(basename "$IDLE_POWER_REPORT")" "$(basename "$CRASH_GATE_REPORT")" "$SHA256" > "$MANIFEST"

printf 'Local QA DMG: %s\nChecksum: %s\nManifest: %s\nIdle power gate: %s\nNative crash gate: %s\n' \
  "$DMG" "$CHECKSUM" "$MANIFEST" "$IDLE_POWER_REPORT" "$CRASH_GATE_REPORT"
printf 'Safe local install: scripts/install-mac-qa-app.sh %q\n' "$APP"
