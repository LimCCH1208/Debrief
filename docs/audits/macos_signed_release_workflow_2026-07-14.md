# debrief macOS signed release workflow audit

Date: 2026-07-14; updated for Build 861 on 2026-07-16

## Implemented path

`.github/workflows/macos-release.yml` is a manual-only arm64 release workflow. It keeps the existing pull-request CI unsigned and performs the distribution path only after all five release credentials are present.

The workflow:

1. Fails closed when any release secret is absent.
2. Decodes the Developer ID P12 into the runner temporary directory without placing the certificate bytes or password in command arguments.
3. Imports the identity into an isolated temporary Keychain and grants only Apple code-signing tools access.
4. Stores the App Store Connect Notary API key in that same isolated Keychain.
5. Calls `scripts/release-mac.sh`, which builds, signs with Hardened Runtime, runs both core smokes, creates and signs the DMG, submits it to Apple, verifies the log covers `debrief.app`, staples the ticket, extracts and verifies the final distributed App, and writes SHA-256.
6. Generates a machine-readable manifest binding the DMG hash to version, Build, architecture, bundle identifier, Git commit, Developer ID Team, notarization submission and final verification gates.
7. Uploads the signed DMG, checksum, manifest, and Apple notary reports as a private workflow artifact; any missing item fails the job.
8. Deletes certificate files, Notary key files, and the temporary Keychain under `if: always()`.

The workflow has `contents: read`; it cannot create a GitHub Release, tag, commit, or repository write by itself.

## Required repository secrets

| Secret | Expected value |
| --- | --- |
| `DEBRIEF_DEVELOPER_ID_P12_BASE64` | Base64-encoded Developer ID Application certificate and private key in P12 format |
| `DEBRIEF_DEVELOPER_ID_P12_PASSWORD` | Password protecting that P12 |
| `DEBRIEF_NOTARY_KEY_BASE64` | Base64-encoded App Store Connect Notary API `.p8` private key |
| `DEBRIEF_NOTARY_KEY_ID` | App Store Connect API key ID |
| `DEBRIEF_NOTARY_ISSUER_ID` | App Store Connect issuer ID |

## Current external state

- `security find-identity -v -p codesigning`: `0 valid identities found`.
- `git remote -v`: no configured remote.
- `gh auth status`: the GitHub CLI is not installed.

Therefore the workflow is repository-ready but has not been executed on GitHub or accepted by Apple's notary service. These remain external acceptance gates, not code-complete claims.

## Validation

- GitHub's current hosted-runner reference lists `macos-14` as a standard M1/arm64 runner: <https://docs.github.com/en/actions/reference/runners/github-hosted-runners>
- Apple documents notarizing the outermost disk image and stapling the returned ticket to the distribution: <https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution>
- Workflow YAML parsed successfully with the local Ruby YAML parser.
- `tests/test_macos_release.py`: 23 passed at Build 861.
