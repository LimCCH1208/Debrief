# Build 991 Structured Outbound Privacy

The existing remote-data boundary already required consent for the exact
provider endpoint and sanitized plain string messages before loading LiteLLM.
Two message shapes could still bypass redaction: structured `content` values
and credential-bearing non-HTTP URLs.

## Fix

- Message content is now copied and recursively sanitized across dictionaries,
  lists, and tuples before any provider client is loaded.
- Credential URL redaction now covers schemes such as PostgreSQL, Redis,
  MongoDB, and AMQP while preserving the non-secret host and path context.
- Common GitLab, Hugging Face, PyPI, Stripe, and webhook token shapes are
  redacted.
- JWT-shaped bearer material is redacted even when it is not preceded by an
  `Authorization` header.
- Original prompts remain unchanged so retries and local teaching state do not
  receive destructive edits.

## Provider-Boundary Verification

The router regression intercepts the exact `messages` argument passed to
`litellm.acompletion`. A structured message containing a home path, API key,
and PostgreSQL password reaches that boundary only with redaction markers. The
database host and course path remain available for teaching context.

- Privacy and provider-boundary tests: `28 passed`.
- Lifecycle, sandbox, public-source, and privacy regression set: `51 passed`.
- Full source suite: `802 passed`.
- Public-source credential scan: passed after test credentials were assembled
  from non-secret fragments rather than tracked as complete token shapes.

## Delivery Boundary

This is source Build 991. The currently installed Build 987 predates this
change; the next QA package must include this commit before the package-level
privacy claim is refreshed.
