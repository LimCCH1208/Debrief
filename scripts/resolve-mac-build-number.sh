#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

FLOOR_FILE="$PWD/installer/macos-build-number.txt"

fail() {
  printf 'build number error: %s\n' "$1" >&2
  exit 1
}

is_older() {
  local candidate="$1"
  local floor="$2"
  local candidate_part floor_part

  while [[ -n "$candidate" || -n "$floor" ]]; do
    if [[ "$candidate" == *.* ]]; then
      candidate_part="${candidate%%.*}"
      candidate="${candidate#*.}"
    else
      candidate_part="${candidate:-0}"
      candidate=""
    fi
    if [[ "$floor" == *.* ]]; then
      floor_part="${floor%%.*}"
      floor="${floor#*.}"
    else
      floor_part="${floor:-0}"
      floor=""
    fi

    candidate_part=$((10#$candidate_part))
    floor_part=$((10#$floor_part))
    (( candidate_part < floor_part )) && return 0
    (( candidate_part > floor_part )) && return 1
  done
  return 1
}

[[ -f "$FLOOR_FILE" ]] || fail "missing $FLOOR_FILE"
BUILD_FLOOR="$(tr -d '[:space:]' < "$FLOOR_FILE")"
[[ "$BUILD_FLOOR" =~ ^[0-9]+$ ]] || fail "the committed build floor must be an integer"

GIT_COUNT=0
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  GIT_COUNT="$(git rev-list --count HEAD)"
fi
[[ "$GIT_COUNT" =~ ^[0-9]+$ ]] || fail "Git commit count is not numeric"

DEFAULT_BUILD="$BUILD_FLOOR"
(( GIT_COUNT > BUILD_FLOOR )) && DEFAULT_BUILD="$GIT_COUNT"
BUILD_NUMBER="${DEBRIEF_BUILD_NUMBER:-$DEFAULT_BUILD}"
[[ "$BUILD_NUMBER" =~ ^[0-9]+([.][0-9]+)*$ ]] \
  || fail "DEBRIEF_BUILD_NUMBER must contain digits and dots"
is_older "$BUILD_NUMBER" "$BUILD_FLOOR" \
  && fail "DEBRIEF_BUILD_NUMBER $BUILD_NUMBER is below the committed floor $BUILD_FLOOR"

printf '%s\n' "$BUILD_NUMBER"
