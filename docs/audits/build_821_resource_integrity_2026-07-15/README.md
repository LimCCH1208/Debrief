# Build 821 runtime resource integrity audit

Scope: remove repeatable font and PNG warnings from the packaged Mac runtime while preserving the approved teacher artwork, then fix the teacher-choice copy clipping revealed by the fresh visual pass.

## Root causes

- The macOS monospace stack ended with `SF Mono`, but Qt's installed family list contains Menlo and Monaco, not `SF Mono`; Qt rebuilt a missing-family alias on every launch.
- Mira and Rowan contained the same Display P3 profile in malformed PNG `iCCP` chunks. Their pixels loaded correctly, but libpng reported extra compressed data every time a teacher portrait appeared.
- Teacher cards were only 110px high with a fixed 56px copy area, which clipped the final line of the Chinese teaching-style description at the real onboarding width.

## Fixed

- Removed the unavailable `SF Mono` alias from the font stack; macOS retains Menlo and Monaco.
- Re-embedded the original Display P3 profile through macOS ColorSync without changing any RGBA pixel.
- Increased teacher cards to 126px and made the copy area consume the available card height.
- Added tests for valid Display P3 color spaces, zero Qt PNG warnings, valid font aliases, and font-metric proof that both teacher descriptions fit.

## Pixel invariants

- Mira RGBA SHA-256 before and after: `6bac5b0d9c632fcdb41bfc7fa6b6eea33982f2566749f711c944634c2d166059`.
- Rowan RGBA SHA-256 before and after: `1d8f3f95cb09c339c517d98f72474d087fb2fd4fba14f6620139eeac4a00b98f`.
- Both source and bundled portraits report `Display P3` after repair.

## Verification

- Resource, onboarding, theme, pixel-title, and release tests: `51 passed`.
- Full suite during the final Build 821 build: `522 passed`.
- Qt scan of all 35 production PNG assets: `0` libpng/iCCP warnings.
- Final installed-app log: `0` matches for `SF Mono`, `SFMono`, `font family aliases`, `iCCP`, or `libpng`; crash log absent.
- DMG CRC, mounted launch, installed launch, replacement launch, and database preservation: passed.
- Local QA DMG: `dist/qa/debrief-0.1.0-821-arm64-local-qa.dmg` (72,478,208 bytes).
- SHA-256: `30dbbe93f41b9e3346bf913d04ba24f96d991d11327ad4389f76714c52d4436a`.

## Evidence

- `01-teacher-selection.png`: fresh Build 821 render with both teacher descriptions fully visible.
- `02-installed-launch.log`: final installed-bundle launch output used for the forbidden-warning scan.

## Boundary

The offscreen Qt test platform still prints its generic `propagateSizeHints` capability message. It is unrelated to font or image resources and is not emitted as an application crash. Public distribution remains gated by Developer ID signing and Apple notarization.
