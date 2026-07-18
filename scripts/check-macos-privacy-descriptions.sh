#!/usr/bin/env bash
set -euo pipefail

APP="${1:-}"

fail() {
  printf 'macOS privacy description error: %s\n' "$1" >&2
  exit 1
}

[[ -n "$APP" ]] || fail "usage: check-macos-privacy-descriptions.sh app-path"
PLIST="$APP/Contents/Info.plist"
[[ -f "$PLIST" ]] || fail "Info.plist does not exist: $PLIST"

for key in \
  NSDocumentsFolderUsageDescription \
  NSDesktopFolderUsageDescription \
  NSDownloadsFolderUsageDescription
do
  description="$(plutil -extract "$key" raw "$PLIST" 2>/dev/null || true)"
  [[ -n "$description" ]] || fail "$key is missing or empty"
done
