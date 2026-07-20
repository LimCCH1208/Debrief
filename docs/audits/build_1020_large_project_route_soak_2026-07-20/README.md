# Build 1020 large-project route soak

Date: 2026-07-20

## Scope

Stress the current installed application with the real
`quant-New-project-2` selection active. This test targets the lifecycle and
memory risk that previously made large-project replay entry unstable.

Installed bundle:

- `/Applications/debrief.app`
- version `0.1.0`
- bundle build `1017`
- source commit `7b1590543fc4d1e70e73eede47b7ac2649d8e8e2`

## Route sequence

The following five routes were activated in order for five complete cycles:

```text
项目记忆 -> 课程闯关 -> 代码证据 -> 概念账本 -> 复盘轨迹
```

Every action used the fresh macOS accessibility tree. A route counted only
when its navigation control reported `当前视图` after the click.

## Result

- Route switches: `25`
- Successful route activations: `25/25`
- Final route: `复盘轨迹`
- Baseline RSS: `342944 KB`
- Final idle RSS: `347008 KB`
- RSS delta: `4064 KB` (`1.185%`)
- Final idle CPU: `0.0%`
- New native crash reports: `0`
- Largest accessibility snapshot: `92559` text characters

The process remained alive and responsive after repeatedly materializing the
large JavaScript evidence view and the bounded 800-concept ledger.

## Public-release boundary check

The same checkpoint reran the strict public-source audit. It returned exit code
`2` with:

```text
technical_ready: true
license_present: false
publish_ready: false
source_dirty: false
violations: []
```

This confirms that missing a project license cannot be mistaken for a
publish-ready snapshot. Selecting the license remains an owner decision.

Focused public-source, cross-platform delivery, and release-readiness tests
also passed: `40 passed in 1.74s`.

## Evidence

- `01-final-replay-trail.png`
- `route-soak-result.json`
- `public-source-license-gate.json`

## Boundary

This is a local installed-app stability acceptance. It does not replace the
remaining Developer ID/notarization, hosted Windows/Linux, or metered provider
evidence.
