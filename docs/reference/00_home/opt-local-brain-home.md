---
type: moc
status: active
updated: 2026-04-05
tags: [moc, knowledge-system, llm]
---

# OPT Local Brain Home

This vault is structured for high-signal LLM execution: minimal files, explicit ownership, and decision logs that make future refactors faster.

## Start Here

- [Vault Structure Contract](./VAULT-STRUCTURE.md)
- [Vault Change Log](./VAULT-CHANGELOG.md)
- [Reference Dataview Dashboard](./dataview-dashboard.md)
- [Simulator Usage Docs](../../simulator-usage/simulator-usage-docs.md)
- [LLM Development Workflow](./llm-development-system.md)
- [LLM Workflow Index](../40_llm-workflow/llm-workflow-index.md)
- [Agentic Development Operating System](../40_llm-workflow/agentic-development-operating-system.md)
- [Agentic Assets Registry Mirror](../40_llm-workflow/agentic-assets-registry.md)
- [Superpowers Setup for Codex](../40_llm-workflow/superpowers-codex-setup.md)
- [Copilot Acceleration Stack](../40_llm-workflow/copilot-acceleration-stack.md)
- [Obsidian Code Map Automation](../40_llm-workflow/obsidian-code-map-automation.md)
- [Compact Refactor Campaign](../40_llm-workflow/compact-profile/campaign-compact-refactor.md)
- [Compact Refactor Wave Prompts](../40_llm-workflow/compact-profile/wave-prompts.md)
- [Generated Code Relationship Map](../60_code-map/app-development-code-map.md)

## Domain References

- [Domain References](../10_domains/domains-index.md)
- [Configuration and Scenario Setup](../10_domains/platform/configuration-scenario-setup.md)
- [Defaults Surface](../10_domains/platform/defaults-surface.md)
- [Robot Profiles and Actuator Mapping](../10_domains/platform/robot-profiles-actuator-mapping.md)
- [Simulator Environment](../10_domains/platform/simulator-environment.md)
- [Sensor Families and Calibration Pipeline](../10_domains/sensing/sensor-families-calibration-pipeline.md)
- [N1 Equation Sheet](../10_domains/sensing/n1-equation-sheet.md)
- [Control Architecture and Force Intent](../10_domains/control/control-architecture-force-intent.md)
- [Physics Loop Determinism](../10_domains/runtime/physics-loop-determinism.md)
- [Shared State and Persistence](../10_domains/runtime/shared-state-persistence.md)
- [Optimization Orchestration](../10_domains/runtime/optimization-orchestration.md)
- [Codebase Graph Analysis](../30_reviews/architecture/codebase-graph-analysis.md)
- [Runtime Observability Contract](../30_reviews/architecture/runtime-observability-contract.md)

## Programs and Reviews

- [Modularization Program](../20_programs/modularization/program.md)
- [Modularization Execution Plan (2026-03-15)](../20_programs/modularization/execution-plan-2026-03-15.md)
- [Reviews Index](../30_reviews/reviews-index.md)
- [Architecture Reviews](../30_reviews/architecture/architecture-reviews.md)
- [Codebase Quality Review (2026-03-22)](../30_reviews/codebase-quality/codebase-quality-review-2026-03-22.md)
- [Dashboard Mixin Refactor Report (2026-04-02)](../30_reviews/ui-shared-state/dashboard-mixin-refactor-report-2026-04-02.md)

## Core Rules For This Brain

1. One note per durable concept or decision.
2. Prefer linking notes over duplicating content.
3. Keep implementation history in dated review notes and the vault changelog.
4. Keep active plans in program notes.
5. Keep workflow guidance in canonical notes or dated reviews, not scattered scratch files.
6. Prefer deleting obsolete workflow scaffolding over keeping competing systems alive.
7. Keep durable navigation surfaces small and explicit.
8. Keep LLM prompt/process recipes in 40_llm-workflow.
9. Allow strong simplification decisions; request user approval only for major behavior-contract changes.

## Suggested Obsidian Views

- Graph filtered by tag: llm or modularization
- Backlinks pane always visible
- Daily note to collect transient debugging context
