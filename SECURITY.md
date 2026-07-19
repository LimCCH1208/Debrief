# Security policy

debrief reads local source code, Agent history, and user-provided model
credentials. Security reports should avoid attaching real projects, session
logs, API keys, or databases to a public issue.

For a public GitHub repository, use GitHub private vulnerability reporting.
Include a minimal reproduction with synthetic data, affected platform, debrief
commit, and whether the issue crosses a filesystem, network, process, or secret
storage boundary.

The exercise runner fails closed when a supported operating-system sandbox is
not available. A change that executes learner code without an OS-level boundary
is considered a security regression even if AST validation remains enabled.
macOS uses Seatbelt and Linux uses Bubblewrap with an empty mount namespace,
an unshared network/process namespace, and no inherited model credentials.
Frozen Windows builds use a dedicated AppContainer profile with no network
capabilities. The self-contained worker and each run stay inside that profile;
the release smoke must prove both outside-file and localhost denial. Windows
source mode fails closed instead of running learner code without AppContainer.

Source and packaged builds keep model API keys in the operating system
credential store: Windows Credential Manager, macOS Keychain, or Linux Secret
Service. If that store is unavailable or rejects a write, debrief keeps the key
only for the current process and does not silently fall back to plaintext
`config.json`. Isolated QA can explicitly set `DEBRIEF_USE_KEYCHAIN=0` so tests
never read or modify a developer's real credential store.

Remote model providers and OpenAI-compatible relays are external trust
boundaries. Before any model request can include project data, the user must
confirm the exact provider endpoint in the model picker. Consent is versioned
and bound to that endpoint, so changing the API base invalidates it. The shared
model router copies and redacts every outbound message for common API keys,
Bearer tokens, private keys, passwords, credential URLs, and home-directory
usernames before loading the provider client. Redaction is best effort: users
should connect only services they trust and should not rely on pattern matching
as a complete secret-management system.
