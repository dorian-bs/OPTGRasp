---
type: prompt-pack
status: active
updated: 2026-04-04
tags: [llm, workflow, controller, refactor, prompts]
---

# Controller Overhaul Prompt Pack (2026-04-04)

This pack stores standalone prompts for a deep controller audit and overhaul in OPT.

The set is split into individual batches so each wave can be executed with clear objective boundaries and deterministic validation.

## Primary Goals

1. Audit and simplify controller behavior end-to-end.
2. Remove needless duplicated behaviors and brittle thresholds.
3. Guarantee positive force targets remain contact-seeking, including low-force ranges.
4. Improve robustness to pre-contact sensor noise without destabilizing release behavior.
5. Preserve deterministic runtime and thread-safe integration contracts.

## How To Use

1. Open a separate context window for each batch.
2. Read shared context first.
3. Copy one prompt file from this pack.
4. Execute only that prompt objective.
5. Run the validation in that prompt before closing the batch.

## Suggested Execution Order

1. [prompt-1a-controller-audit-baseline.prompt.md](./prompt-1a-controller-audit-baseline.prompt.md)
2. [prompt-2a-force-intent-policy-unification.prompt.md](./prompt-2a-force-intent-policy-unification.prompt.md)
3. [prompt-3a-low-positive-force-contact-robustness.prompt.md](./prompt-3a-low-positive-force-contact-robustness.prompt.md)
4. [prompt-4a-runtime-wiring-and-parameter-surface-cleanup.prompt.md](./prompt-4a-runtime-wiring-and-parameter-surface-cleanup.prompt.md)
5. [prompt-5a-regression-and-noise-hardening.prompt.md](./prompt-5a-regression-and-noise-hardening.prompt.md)
6. [prompt-6a-finalization-docs-validation-handoff.prompt.md](./prompt-6a-finalization-docs-validation-handoff.prompt.md)

## Shared Context

Read [shared-context.md](./shared-context.md) before any batch.
