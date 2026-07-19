# Build 985 Hosted Origin Gate

The macOS release-readiness checker previously treated any non-empty Git
`origin` as hosted-release configuration. A clean local clone therefore passed
the hosted-origin check even though its remote was only a filesystem path and
could never produce GitHub-hosted Windows, macOS, or Linux evidence.

## Fix

- Hosted release now accepts only a credential-free GitHub repository remote.
- Supported forms are GitHub HTTPS, `git@github.com:` SCP syntax, and GitHub SSH.
- Local paths, `file://`, other hosts, insecure HTTP, credential-bearing HTTPS,
  and owner-only URLs fail closed.
- Readiness output never includes the remote URL or embedded credentials.
- A missing origin remains independent from local and signed Mac readiness.

## Verification

- Focused readiness tests: `12 passed`.
- Full source suite: `800 passed`.
- A clean clone whose `origin` points to the local source repository reports:
  `git_origin=fail` and `hosted_release_ready=false`.
- Local build readiness remains true on the native arm64 host.

This gate confirms repository routing only. It does not claim that GitHub
Actions has run; the first Windows, macOS, and Linux hosted results remain an
external release requirement.
