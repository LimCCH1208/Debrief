#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

SOURCE_APP="${1:-$PWD/dist/debrief.app}"
DEST_APP="${DEBRIEF_INSTALL_APP:-/Applications/debrief.app}"
BACKUP_ROOT="${DEBRIEF_INSTALL_BACKUP_DIR:-$PWD/build/app-backups}"
DATA_ROOT="${DEBRIEF_INSTALL_DATA_DIR:-$HOME/Library/Application Support/debrief}"

fail() {
  printf 'mac QA install error: %s\n' "$1" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
[[ -d "$SOURCE_APP" ]] || fail "App bundle does not exist: $SOURCE_APP"
[[ "$SOURCE_APP" != "$DEST_APP" ]] || fail "source and destination App bundles must differ"
[[ -f "$SOURCE_APP/Contents/Info.plist" ]] || fail "source App is missing Info.plist"
[[ -x "$SOURCE_APP/Contents/MacOS/debrief" ]] || fail "source App is missing its executable"
[[ "$(plutil -extract CFBundleIdentifier raw "$SOURCE_APP/Contents/Info.plist")" == "ai.debrief.app" ]] \
  || fail "source App has an unexpected bundle identifier"
SOURCE_BUILD="$(plutil -extract CFBundleVersion raw "$SOURCE_APP/Contents/Info.plist")"
[[ -n "$SOURCE_BUILD" ]] || fail "source App is missing its build number"
codesign --verify --deep --strict "$SOURCE_APP" \
  || fail "source App failed deep signature verification"

DEST_EXECUTABLE="$DEST_APP/Contents/MacOS/debrief"
RUNNING_PIDS=""
if [[ -e "$DEST_EXECUTABLE" ]] && command -v lsof >/dev/null 2>&1; then
  RUNNING_PIDS="$(lsof -t "$DEST_EXECUTABLE" 2>/dev/null | sort -u || true)"
fi
if [[ -n "$RUNNING_PIDS" ]]; then
  fail "installed debrief is still in use (pid: $(printf '%s' "$RUNNING_PIDS" | tr '\n' ' ')). Quit it before installing; a live PyInstaller bundle must never be overwritten"
fi

LOCK_FILE="$DATA_ROOT/debrief.instance.lock"
LOCK_OWNER_PID=""
LOCK_OWNER_APP=""
if [[ -f "$LOCK_FILE" ]]; then
  LOCK_OWNER_PID="$(sed -n '1p' "$LOCK_FILE" 2>/dev/null || true)"
  LOCK_OWNER_APP="$(sed -n '2p' "$LOCK_FILE" 2>/dev/null || true)"
fi
if [[ "$LOCK_OWNER_PID" =~ ^[0-9]+$ ]] \
  && [[ "$LOCK_OWNER_APP" == "debrief" ]] \
  && kill -0 "$LOCK_OWNER_PID" 2>/dev/null; then
  fail "another debrief bundle owns the production data lock (pid: $LOCK_OWNER_PID). Quit it before installing; backup App copies must not keep the new build from launching"
fi

DEST_PARENT="$(dirname "$DEST_APP")"
STAGED_APP="$DEST_PARENT/.debrief-build${SOURCE_BUILD}-installing.app"
[[ ! -e "$STAGED_APP" ]] \
  || fail "staged App already exists from an earlier interrupted install: $STAGED_APP"

mkdir -p "$DEST_PARENT" "$BACKUP_ROOT"
ditto "$SOURCE_APP" "$STAGED_APP"
codesign --verify --deep --strict "$STAGED_APP" \
  || fail "staged App failed deep signature verification"
[[ "$(plutil -extract CFBundleVersion raw "$STAGED_APP/Contents/Info.plist")" == "$SOURCE_BUILD" ]] \
  || fail "staged App build does not match the source"

BACKUP_APP=""
if [[ -d "$DEST_APP" ]]; then
  PREVIOUS_BUILD="$(plutil -extract CFBundleVersion raw "$DEST_APP/Contents/Info.plist" 2>/dev/null || printf 'unknown')"
  BACKUP_APP="$BACKUP_ROOT/debrief-build${PREVIOUS_BUILD}-pre${SOURCE_BUILD}-$(date '+%Y%m%d-%H%M%S').app"
  mv "$DEST_APP" "$BACKUP_APP"
fi

if ! mv "$STAGED_APP" "$DEST_APP"; then
  if [[ -n "$BACKUP_APP" && ! -e "$DEST_APP" && -d "$BACKUP_APP" ]]; then
    mv "$BACKUP_APP" "$DEST_APP"
  fi
  fail "atomic App replacement failed; the previous App was restored when possible"
fi

codesign --verify --deep --strict "$DEST_APP" \
  || fail "installed App failed deep signature verification"
[[ "$(plutil -extract CFBundleVersion raw "$DEST_APP/Contents/Info.plist")" == "$SOURCE_BUILD" ]] \
  || fail "installed App build does not match the source"

printf 'Installed debrief Build %s at %s\n' "$SOURCE_BUILD" "$DEST_APP"
if [[ -n "$BACKUP_APP" ]]; then
  printf 'Previous App retained at %s\n' "$BACKUP_APP"
fi
