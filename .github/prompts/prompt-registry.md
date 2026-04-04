---
type: registry
status: active
updated: 2026-04-04
tags: [prompts, registry, campaigns]
---

# Prompt Registry

## Python Documentation Campaign

- `.github/prompts/python-documentation/start.prompt.md`
- `.github/prompts/python-documentation/resume.prompt.md`
- `.github/prompts/python-documentation/python-documentation-prompt-flow.md`

## Control Runtime Safety Campaign

- `.github/prompts/control-runtime-safety/triage.prompt.md`
- `.github/prompts/control-runtime-safety/implement.prompt.md`

## Sensor Realism Campaign

- `.github/prompts/sensor-realism/plan.prompt.md`
- `.github/prompts/sensor-realism/implement.prompt.md`

## UI Shared-State Campaign

- `.github/prompts/ui-shared-state/review.prompt.md`
- `.github/prompts/ui-shared-state/implement.prompt.md`

## Optimization Validation Campaign

- `.github/prompts/optimization-validation/plan.prompt.md`
- `.github/prompts/optimization-validation/implement.prompt.md`

## Agentic Governance Campaign

- `.github/prompts/agentic-governance/audit.prompt.md`
- `.github/prompts/agentic-governance/implement.prompt.md`
- `.github/prompts/agentic-governance/dispatch.prompt.md`

## Periodic Reviews Campaign

- `.github/prompts/periodic-reviews/plan-review-cycle.prompt.md`
- `.github/prompts/periodic-reviews/generate-codebase-quality-review.prompt.md`
- `.github/prompts/periodic-reviews/generate-runtime-execution-performance-review.prompt.md`
- `.github/prompts/periodic-reviews/generate-control-runtime-safety-review.prompt.md`
- `.github/prompts/periodic-reviews/generate-ui-shared-state-review.prompt.md`
- `.github/prompts/periodic-reviews/generate-sensor-realism-review.prompt.md`
- `.github/prompts/periodic-reviews/generate-optimization-validation-review.prompt.md`

## Sensor Controller Overhaul Campaign

- `.github/prompts/sensor-controller-overhaul/plan.prompt.md`
- `.github/prompts/sensor-controller-overhaul/sensor-controller-overhaul-prompt-set.md`

## Prompt Contract

1. Prompt files are grouped by campaign.
2. Prompt frontmatter must include `campaign` and `phase`.
3. Prompt `agent` values must match active agent names.
4. Prompt `campaign` must match its campaign folder name.
5. New prompts must be added here and in `.github/agentic-assets-registry.md`.
