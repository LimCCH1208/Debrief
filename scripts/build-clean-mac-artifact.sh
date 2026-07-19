#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:-qa}"
REVISION="${2:-HEAD}"
OUTPUT_ROOT="${DEBRIEF_MAC_ARTIFACT_DIR:-$ROOT/dist}"
UV_BIN="${DEBRIEF_UV:-uv}"

fail() {
  printf 'clean mac artifact error: %s\n' "$1" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
[[ "$MODE" == "qa" || "$MODE" == "release" ]] \
  || fail "usage: build-clean-mac-artifact.sh [qa|release] [git-revision]"
command -v git >/dev/null 2>&1 || fail "git is required"
command -v "$UV_BIN" >/dev/null 2>&1 \
  || fail "uv is required; install it or set DEBRIEF_UV"

COMMIT="$(git -C "$ROOT" rev-parse --verify "$REVISION^{commit}")" \
  || fail "cannot resolve Git revision: $REVISION"
TEMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/debrief-clean-mac.XXXXXX")"
TEMP_ROOT="$(cd "$TEMP_ROOT" && pwd -P)"
WORKTREE="$TEMP_ROOT/repository"

cleanup() {
  if git -C "$ROOT" worktree list --porcelain | grep -Fqx "worktree $WORKTREE"; then
    git -C "$ROOT" worktree remove --force "$WORKTREE" >/dev/null
  fi
  rmdir "$TEMP_ROOT" >/dev/null 2>&1 || true
}
trap cleanup EXIT

git -C "$ROOT" worktree add --detach "$WORKTREE" "$COMMIT" >/dev/null
[[ -z "$(git -C "$WORKTREE" status --porcelain)" ]] \
  || fail "temporary release worktree is not clean"

(
  cd "$WORKTREE"
  "$UV_BIN" sync --frozen --group dev
  if [[ "$MODE" == "qa" ]]; then
    scripts/package-mac-qa.sh
  else
    scripts/release-mac.sh
  fi
)

VERSION="$(awk -F '"' '/^version = / { print $2; exit }' "$WORKTREE/pyproject.toml")"
BUILD_NUMBER="$(cd "$WORKTREE" && scripts/resolve-mac-build-number.sh)"
[[ -n "$VERSION" && -n "$BUILD_NUMBER" ]] || fail "artifact version is incomplete"

if [[ "$MODE" == "qa" ]]; then
  SOURCE_DIR="$WORKTREE/dist/qa"
  TARGET_DIR="$OUTPUT_ROOT/qa"
  PREFIX="debrief-${VERSION}-${BUILD_NUMBER}-arm64-local-qa.dmg"
  REQUIRED=(
    "$PREFIX"
    "$PREFIX.sha256"
    "$PREFIX.manifest.json"
    "$PREFIX.native-crash-gate.json"
    "$PREFIX.idle-power.json"
  )
else
  SOURCE_DIR="$WORKTREE/dist/releases"
  TARGET_DIR="$OUTPUT_ROOT/releases"
  PREFIX="debrief-${VERSION}-${BUILD_NUMBER}-arm64.dmg"
  REQUIRED=(
    "$PREFIX"
    "$PREFIX.sha256"
    "$PREFIX.manifest.json"
    "$PREFIX.native-crash-gate.json"
    "notary-${VERSION}-${BUILD_NUMBER}.json"
    "notary-log-${VERSION}-${BUILD_NUMBER}.json"
  )
fi

mkdir -p "$TARGET_DIR"
for name in "${REQUIRED[@]}"; do
  source="$SOURCE_DIR/$name"
  target="$TARGET_DIR/$name"
  temporary="$target.incoming.$$"
  [[ -f "$source" ]] || fail "release chain did not produce $source"
  cp "$source" "$temporary"
  mv -f "$temporary" "$target"
done

(cd "$TARGET_DIR" && shasum -a 256 -c "$PREFIX.sha256") \
  || fail "exported artifact checksum verification failed"

printf 'Clean Mac artifact exported: mode=%s commit=%s build=%s path=%s/%s\n' \
  "$MODE" "$COMMIT" "$BUILD_NUMBER" "$TARGET_DIR" "$PREFIX"
