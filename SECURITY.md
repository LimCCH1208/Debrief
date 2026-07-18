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
