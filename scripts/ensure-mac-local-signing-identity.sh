#!/usr/bin/env bash
set -euo pipefail

[[ "$(uname -s)" == "Darwin" ]] || {
  printf 'local signing identity is only available on macOS\n' >&2
  exit 1
}

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SIGNING_DIR="$ROOT/build/local-signing"
KEYCHAIN="$SIGNING_DIR/debrief-local-qa.keychain-db"
PASSWORD_FILE="$SIGNING_DIR/keychain-password"
CERTIFICATE_FILE="$SIGNING_DIR/certificate.pem"
IDENTITY="debrief Local QA"

umask 077
mkdir -p "$SIGNING_DIR"

if [[ -f "$KEYCHAIN" && -f "$PASSWORD_FILE" ]]; then
  PASSWORD="$(cat "$PASSWORD_FILE")"
  security unlock-keychain -p "$PASSWORD" "$KEYCHAIN"
  if security find-identity -v -p codesigning "$KEYCHAIN" | grep -Fq "\"$IDENTITY\""; then
    printf '%s\n' "$KEYCHAIN"
    exit 0
  fi
  if security find-identity -p codesigning "$KEYCHAIN" | grep -Fq "\"$IDENTITY\""; then
    security export -k "$KEYCHAIN" -t certs -f pemseq -o "$CERTIFICATE_FILE" >/dev/null
    LOGIN_KEYCHAIN="$(security default-keychain -d user)"
    LOGIN_KEYCHAIN="${LOGIN_KEYCHAIN#*\"}"
    LOGIN_KEYCHAIN="${LOGIN_KEYCHAIN%\"*}"
    security add-trusted-cert -d -r trustRoot -k "$LOGIN_KEYCHAIN" "$CERTIFICATE_FILE"
    if security find-identity -v -p codesigning "$KEYCHAIN" | grep -Fq "\"$IDENTITY\""; then
      printf '%s\n' "$KEYCHAIN"
      exit 0
    fi
  fi
  printf 'local signing keychain does not contain a valid %s identity\n' "$IDENTITY" >&2
  exit 1
fi

[[ ! -e "$KEYCHAIN" ]] || {
  printf 'local signing keychain exists without its password file: %s\n' "$KEYCHAIN" >&2
  exit 1
}

if [[ -f "$PASSWORD_FILE" ]]; then
  PASSWORD="$(cat "$PASSWORD_FILE")"
else
  PASSWORD="$(openssl rand -hex 24)"
  printf '%s\n' "$PASSWORD" > "$PASSWORD_FILE"
fi
TMP_DIR="$(mktemp -d "$SIGNING_DIR/bootstrap.XXXXXX")"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

printf '%s\n' \
  '[req]' \
  'prompt = no' \
  'distinguished_name = subject' \
  'x509_extensions = extensions' \
  '[subject]' \
  'CN = debrief Local QA' \
  'O = debrief Local Product QA' \
  '[extensions]' \
  'basicConstraints = critical,CA:false' \
  'keyUsage = critical,digitalSignature' \
  'extendedKeyUsage = codeSigning' \
  'subjectKeyIdentifier = hash' \
  > "$TMP_DIR/openssl.cnf"

openssl req -new -newkey rsa:2048 -x509 -sha256 -days 3650 -nodes \
  -config "$TMP_DIR/openssl.cnf" \
  -keyout "$TMP_DIR/private-key.pem" \
  -out "$TMP_DIR/certificate.pem"
openssl pkcs12 -export \
  -inkey "$TMP_DIR/private-key.pem" \
  -in "$TMP_DIR/certificate.pem" \
  -name "$IDENTITY" \
  -passout "pass:$PASSWORD" \
  -out "$TMP_DIR/identity.p12"

security create-keychain -p "$PASSWORD" "$KEYCHAIN"
security set-keychain-settings -lut 21600 "$KEYCHAIN"
security unlock-keychain -p "$PASSWORD" "$KEYCHAIN"
security import "$TMP_DIR/identity.p12" \
  -k "$KEYCHAIN" \
  -P "$PASSWORD" \
  -T /usr/bin/codesign >/dev/null
security set-key-partition-list \
  -S apple-tool:,apple: \
  -s \
  -k "$PASSWORD" \
  "$KEYCHAIN" >/dev/null

cp "$TMP_DIR/certificate.pem" "$CERTIFICATE_FILE"
LOGIN_KEYCHAIN="$(security default-keychain -d user)"
LOGIN_KEYCHAIN="${LOGIN_KEYCHAIN#*\"}"
LOGIN_KEYCHAIN="${LOGIN_KEYCHAIN%\"*}"
security add-trusted-cert -d -r trustRoot -k "$LOGIN_KEYCHAIN" "$CERTIFICATE_FILE"

security find-identity -v -p codesigning "$KEYCHAIN" | grep -Fq "\"$IDENTITY\"" || {
  printf 'failed to create local signing identity %s\n' "$IDENTITY" >&2
  exit 1
}

printf '%s\n' "$KEYCHAIN"
