# Remote model privacy gate audit

Date: 2026-07-19

## Scope

Reviewed every production `LLMConfig` / `LLMRouter` construction site and every
model-backed course, grading, project-naming, knowledge-debt, summary, and code
replay request path.

## Finding

All product requests already converge on `LLMRouter.ask_with_messages`, but two
fail-open compatibility paths remained:

- omitting `data_endpoint` skipped the endpoint-bound consent check;
- a mapping without either consent field was treated as previously consented.

The packaged UI supplied both fields, so this was not the normal click path. It
was still a reusable backend boundary that future constructors or source-mode
callers could bypass accidentally.

## Fix

- Every model request now requires a non-empty validated data endpoint before
  LiteLLM is loaded.
- Consent must match the exact provider and endpoint at the current consent
  schema version.
- Missing consent fields now fail closed.
- The live provider-neutral smoke and local relay integration use the same
  explicit endpoint-bound consent contract as the UI.
- Message redaction remains mandatory after consent and before provider loading.

## Evidence

- Focused privacy, router, model-picker, relay, snapshot, and config tests:
  `55 passed`.
- Full repository suite after upgrading legacy test doubles to represent a real
  consented route: `761 passed`.
- Production construction audit: the main window and live-model smoke are the
  only direct router constructors under `src/`; both provide the data endpoint
  and consent fields.

## Residual boundary

Automatic redaction reduces accidental disclosure but cannot identify every
business-specific secret. The user must still trust the selected official
provider or relay operator, and changing the endpoint requires new consent.
