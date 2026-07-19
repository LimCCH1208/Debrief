# Multi-model teaching harness

## Goal

Every text-generation model connected to debrief must be able to produce the
same complete beginner course. Provider differences may affect tone and prompt
strategy, but never evidence accuracy, lesson completeness, exercise quality,
or the learner-facing teaching contract.

## Runtime contract

1. The product builds one evidence-backed curriculum or lesson prompt.
2. `teaching_harness` adds the shared teaching contract and resolves a prompt
   profile from the selected routing model, including models exposed by relays.
3. The selected model returns one JSON object.
4. The harness combines parse, schema, and existing beginner-teaching checks.
5. A failed result is regenerated once with a family-specific repair strategy.
6. Content is cached only after the second result passes the same checks.

## Model profiles

| Family | Permitted style difference | Structural adaptation |
| --- | --- | --- |
| DeepSeek | explicit cause-and-effect teaching | anti-truncation and closing-field check |
| Claude | restrained contextual narrative | no prose or Markdown outside JSON |
| OpenAI | action-oriented structured coaching | schema and completion checklist |
| Gemini | concrete visual analogy | preserve arrays and fixed fields |
| Generic / relay | neutral progressive teaching | conservative single-object JSON |

Teaching remains part of the course, evidence, practice, repair, and settlement
flow. No provider may introduce a virtual teacher persona, avatar dialogue, or
character portrait. A model must never mention its own provider, the prompt, or
the harness in learner-facing output.

## Verification boundary

The deterministic tests verify provider resolution, invariant prompt clauses,
schema failures, semantic failures, and repair instructions without spending
API credits. Live provider qualification is a separate release gate and should
run against user-configured credentials without storing keys in fixtures.
