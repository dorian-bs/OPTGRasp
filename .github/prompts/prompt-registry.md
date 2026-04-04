---
type: registry
status: active
updated: 2026-04-04
tags: [prompts, registry, campaigns]
---

# Prompt Registry

## Agent-Specific Prompt Campaigns

### Control

- `.github/prompts/agents/control/triage.prompt.md`
- `.github/prompts/agents/control/implement.prompt.md`

### Runtime

- `.github/prompts/agents/runtime/triage.prompt.md`
- `.github/prompts/agents/runtime/implement.prompt.md`

### Sensor

- `.github/prompts/agents/sensor/plan.prompt.md`
- `.github/prompts/agents/sensor/implement.prompt.md`

### UI

- `.github/prompts/agents/ui/review.prompt.md`
- `.github/prompts/agents/ui/implement.prompt.md`

### Optimization

- `.github/prompts/agents/optimization/plan.prompt.md`
- `.github/prompts/agents/optimization/implement.prompt.md`

## Manual Prompt Campaigns

### Governance

- `.github/prompts/manual/governance/audit.prompt.md`
- `.github/prompts/manual/governance/implement.prompt.md`
- `.github/prompts/manual/governance/dispatch.prompt.md`

### Periodic Reviews

- `.github/prompts/manual/periodic-reviews/plan-review-cycle.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-architecture-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-architecture-deep-dive-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-codebase-quality-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-runtime-execution-performance-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-control-runtime-safety-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-ui-shared-state-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-sensor-realism-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-optimization-validation-review.prompt.md`

### Python Documentation

- `.github/prompts/manual/python-documentation/start.prompt.md`
- `.github/prompts/manual/python-documentation/resume.prompt.md`
- `.github/prompts/manual/python-documentation/python-documentation-prompt-flow.md`

### Sensor Controller Overhaul (Archived)

- `.github/prompts/manual/sensor-controller-overhaul/plan.prompt.md`
- `.github/prompts/manual/sensor-controller-overhaul/sensor-controller-overhaul-prompt-set.md`

## Prompt Contract

1. Prompt files are grouped by usage class and campaign.
2. Prompt frontmatter must include `campaign` and `phase`.
3. Prompt `agent` values must match active agent names.
4. Prompt `campaign` must match its campaign folder name.
5. Prompt paths must follow `.github/prompts/<usage>/<campaign>/<file>.prompt.md` where `<usage>` is `agents` or `manual`.
6. New prompts must be added here and in `.github/agentic-assets-registry.md`.
