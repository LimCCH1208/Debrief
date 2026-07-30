#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

WRITER_APP="${1:-}"
READER_APP="${2:-}"

fail() {
  printf 'keychain upgrade gate error: %s\n' "$1" >&2
  exit 1
}

[[ "$(uname -s)" == "Darwin" ]] || fail "macOS is required"
[[ -d "$WRITER_APP" ]] || fail "writer app is missing: $WRITER_APP"
[[ -d "$READER_APP" ]] || fail "reader app is missing: $READER_APP"

WRITER="$WRITER_APP/Contents/MacOS/debrief"
READER="$READER_APP/Contents/MacOS/debrief"
[[ -x "$WRITER" ]] || fail "writer executable is missing"
[[ -x "$READER" ]] || fail "reader executable is missing"

SMOKE_DATA_DIR="${DEBRIEF_DATA_DIR:-$PWD/build/keychain-upgrade-smoke-data}"
mkdir -p "$SMOKE_DATA_DIR"
export DEBRIEF_DATA_DIR="$SMOKE_DATA_DIR"

RUN_ID="$(uuidgen | tr '[:upper:]' '[:lower:]')"
SERVICE="com.debrief.qa.keychain-upgrade.$RUN_ID"
PREVIOUS_SERVICE="$SERVICE.v3"
CURRENT_SERVICE="$SERVICE.v4"
RAW_PREVIOUS_SERVICE="$SERVICE.raw-v2"
RAW_CURRENT_SERVICE="$SERVICE.raw-v4"
ACCOUNT="local-qa"
SECRET="qa-$(uuidgen)-$(uuidgen)"

cleanup() {
  for service in \
    "$SERVICE" \
    "$PREVIOUS_SERVICE" \
    "$CURRENT_SERVICE" \
    "$RAW_PREVIOUS_SERVICE" \
    "$RAW_CURRENT_SERVICE"; do
    DEBRIEF_KEYCHAIN_SERVICE="$service" \
    DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
    "$READER" --credential-store-smoke delete >/dev/null 2>&1 || true
  done
}
trap cleanup EXIT

DEBRIEF_KEYCHAIN_SERVICE="$SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$WRITER" --credential-store-smoke write \
  || fail "writer build could not store the isolated credential"

DEBRIEF_KEYCHAIN_SERVICE="$SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke read \
  || fail "reader build could not recover the writer build credential"

DEBRIEF_KEYCHAIN_SERVICE="$SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
"$READER" --credential-store-smoke delete \
  || fail "reader build could not remove the isolated credential"

DEBRIEF_KEYCHAIN_SERVICE="$PREVIOUS_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$WRITER" --credential-store-smoke write \
  || fail "writer build could not store the isolated previous-slot credential"

DEBRIEF_KEYCHAIN_SERVICE="$CURRENT_SERVICE" \
DEBRIEF_KEYCHAIN_PREVIOUS_SERVICE="$PREVIOUS_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke migrate \
  || fail "reader build could not migrate the previous-slot credential"

DEBRIEF_KEYCHAIN_SERVICE="$CURRENT_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke read \
  || fail "reader build could not recover the migrated credential"

DEBRIEF_KEYCHAIN_SERVICE="$RAW_PREVIOUS_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke write-legacy \
  || fail "reader build could not store the isolated raw legacy credential"

DEBRIEF_KEYCHAIN_SERVICE="$RAW_CURRENT_SERVICE" \
DEBRIEF_KEYCHAIN_PREVIOUS_SERVICE="$RAW_PREVIOUS_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke migrate-legacy \
  || fail "reader build could not migrate the raw legacy credential"

DEBRIEF_KEYCHAIN_SERVICE="$RAW_CURRENT_SERVICE" \
DEBRIEF_KEYCHAIN_ACCOUNT="$ACCOUNT" \
DEBRIEF_QA_CREDENTIAL_SECRET="$SECRET" \
"$READER" --credential-store-smoke read \
  || fail "reader build could not recover the raw migrated credential"

trap - EXIT
cleanup

printf 'macOS Keychain cross-build identity gate passed\n'
