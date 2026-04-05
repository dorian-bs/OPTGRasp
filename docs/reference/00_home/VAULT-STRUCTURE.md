---
type: contract
scope: reference-vault
status: active
updated: 2026-04-05
tags: [obsidian, structure, llm, governance]
---

# Reference Vault Structure Contract

This file is the canonical map of what each vault file does and what it is intended to do long term.
If a file does not satisfy its intended function, update or delete it.

## Operating Principles

1. Minimize file count, maximize signal density.
2. Keep one canonical note per durable concept.
3. Prefer deletion over compatibility scaffolding in docs.
4. Allow strong refactor decisions in code and docs.
5. Ask user approval only for major behavior-contract changes.
6. Keep simulator usage docs in `docs/simulator-usage` and app-development vault in `docs/reference`.
7. Mirror `.github` agentic assets in `40_llm-workflow` so Obsidian navigation stays complete.
8. Keep workflow guidance explicit and delete obsolete experimental layers instead of preserving competing systems.

## File Registry

| File | Current Function | Intended Function | Keep Rule | Update Trigger |
|---|---|---|---|---|
| `.obsidian/app.json` | Vault-level Obsidian behavior defaults. | Stable editing/linking defaults that reduce friction for note creation and backlink safety. | Keep minimal keys only. | Vault UX policy changes (new note folder, link behavior, attachment path). |
| `.obsidian/core-plugins.json` | Core plugin enablement list. | Minimal core plugin contract for navigation/search/backlinks. | Keep only actively used plugins. | Team changes core plugin expectations. |
| `.obsidian/community-plugins.json` | Community plugin allowlist. | Reproducible plugin baseline for LLM-friendly workflows. | Keep only high-signal plugins used in workflow docs. | Tooling stack recommendation changes. |
| `00_home/opt-local-brain-home.md` | Main entry MOC for the vault. | Stable top-level navigation with no duplicated content. | Keep. | Any add/remove/rename in reference tree. |
| `00_home/dataview-dashboard.md` | Compact Dataview query dashboard for fast vault navigation. | Single dashboard surface for listing notes by type/status and finding metadata gaps. | Keep concise and query-only. | Metadata conventions, folder layout, or Dataview usage changes. |
| `00_home/llm-development-system.md` | Defines how LLM sessions should run in this repo. | Execution policy note: strong decisions allowed, large behavior changes require user sign-off. | Keep. | Workflow policy or prompting loop changes. |
| `00_home/VAULT-STRUCTURE.md` | File-function registry. | Single source of truth for vault architecture and per-file purpose. | Keep. | Any structural change in `docs/reference`. |
| `00_home/VAULT-CHANGELOG.md` | Audit log of documentation structure updates. | Dense chronological ledger for LLM handoffs and rollback reasoning. | Keep. | Any meaningful doc contract/structure change. |
| `10_domains/domains-index.md` | Domain-reference index and note convention. | Canonical entry point for subsystem reference notes and their shared structure contract. | Keep concise. | Add/remove/rename in `10_domains` or change in note convention. |
| `30_reviews/architecture/codebase-graph-analysis.md` | How to run architecture graph analysis and interpret outputs. | Durable runbook for coupling/risk measurement. | Keep. | CLI, output schema, or metric semantics change. |
| `30_reviews/architecture/runtime-observability-contract.md` | Runtime logging and observability requirements. | Canonical runtime diagnostics contract for structured logging and event keys. | Keep. | Logging bootstrap, event schema, or runtime diagnostics policy changes. |
| `10_domains/platform/configuration-scenario-setup.md` | Platform note for paths, scenarios, and XML setup contracts. | Canonical reference for deterministic configuration and scenario-selection behavior. | Keep. | Path contracts, scenario registry, or XML setup semantics change. |
| `10_domains/platform/defaults-surface.md` | Catalog of defaults modules and helper APIs. | Contract-level reference for default config surfaces. | Keep. | Defaults API names, grouped sections, or helper behavior changes. |
| `10_domains/platform/robot-profiles-actuator-mapping.md` | Platform note for profile detection, plugins, and actuator inference. | Canonical onboarding reference for robot morphology routing and actuator mapping. | Keep. | Profile tokens, plugin routing, or topology inference semantics change. |
| `10_domains/platform/simulator-environment.md` | Platform note for environment construction and reset contracts. | Canonical reference for how XML, sensor config, and MuJoCo environment creation fit together. | Keep. | Environment bootstrap, reset sequencing, or XML loading behavior changes. |
| `10_domains/sensing/sensor-families-calibration-pipeline.md` | Sensing-domain map across families, runtime routing, and calibration artifacts. | Canonical broad reference for family selection and sensing-layer ownership boundaries. | Keep. | Family routing, calibration contract, or tip-XML alignment semantics change. |
| `10_domains/sensing/n1-equation-sheet.md` | N1 sensing equations and channel aggregation logic. | Canonical mathematical contract for N1 force/ADC behavior. | Keep. | Model equations, thresholds, or aggregation policy change. |
| `10_domains/control/control-architecture-force-intent.md` | Control-domain map across force-intent, PID, MPC, and topology distribution. | Canonical reference for runtime control architecture and bounded force-command behavior. | Keep. | Force-intent policy, controller cadence, or output-bound semantics change. |
| `10_domains/runtime/physics-loop-determinism.md` | Runtime note for the physics-thread loop and cadence contract. | Canonical reference for deterministic loop execution, telemetry cadence, and runtime metrics. | Keep. | Physics-loop stage order, cadence semantics, or telemetry transport changes. |
| `10_domains/runtime/shared-state-persistence.md` | Runtime note for cross-thread state and persistence ownership. | Canonical reference for `SharedState` boundaries, schema versioning, and queue semantics. | Keep. | Shared-state schema, lock discipline, or persistence ownership changes. |
| `10_domains/runtime/optimization-orchestration.md` | Runtime note for headless optimization and profiling orchestration. | Canonical reference for optimization reuse of runtime behavior and progress/result contracts. | Keep. | Headless workflow, progress schema, or optimization orchestration semantics change. |
| `20_programs/modularization/program.md` | Ongoing modularization strategy and workstreams. | Living strategic plan for architecture cleanup. | Keep. | Priority/workstream/risk model changes. |
| `20_programs/modularization/execution-plan-2026-03-15.md` | Time-stamped execution baseline and phase plan. | Historical baseline used for comparison and audit. | Keep until superseded by a newer dated plan. | New dated execution baseline is published. |
| `30_reviews/codebase-quality/codebase-quality-review-2026-03-22.md` | System-level quality snapshot and risk ranking. | Historical quality checkpoint for longitudinal comparison. | Keep. | Never edit conclusions silently; append or create new dated review. |
| `30_reviews/ui-shared-state/dashboard-mixin-refactor-report-2026-04-02.md` | Detailed report of dashboard refactor outcomes. | Historical evidence note for maintainability interventions. | Keep. | Follow-up audit on same scope or correction with explicit note. |
| `40_llm-workflow/superpowers-codex-setup.md` | Setup guide for Codex Superpowers stack. | Minimal reproducible setup for agent capability parity. | Keep. | Tooling paths, install method, or config keys change. |
| `40_llm-workflow/llm-workflow-index.md` | LLM workflow navigation index. | Single entry point for workflow notes, automation, and campaign links. | Keep. | Add/remove/rename in `40_llm-workflow`. |
| `40_llm-workflow/agentic-assets-registry.md` | In-vault mirror of `.github` agentic assets. | Bridge note so Obsidian users can inspect external governance surfaces. | Keep. | `.github` agent/prompt/instruction/hook structure changes. |
| `40_llm-workflow/copilot-acceleration-stack.md` | VS Code + Copilot productivity stack. | Curated high-impact extension and settings reference. | Keep. | Toolchain recommendations or required settings change. |
| `40_llm-workflow/copilot-acceleration-stack-agent-guide.md` | Agent execution patterns for the acceleration stack. | Canonical agent-facing usage layer for tooling guidance. | Keep. | Tool usage patterns or quality loop changes. |
| `40_llm-workflow/agentic-development-operating-system.md` | Repository-level high-reliability agent loop and guardrails. | Canonical operating system for autonomous LLM execution in this repo. | Keep. | Workflow loop, realism guardrails, or quality gates change. |
| `40_llm-workflow/specialized-agentic-toolkit.md` | Canonical specialist-agent/skill/prompt toolkit architecture and dispatch guidance. | Durable execution map for role-based agentic development in OPT. | Keep. | Specialist surfaces, dispatch rules, or governance linkage contracts change. |
| `40_llm-workflow/agentic-pipeline-audit-2026-04-04.md` | Time-stamped audit of agentic pipeline flaws and redesign rationale. | Historical evidence note for governance/toolkit evolution decisions. | Keep. | Add follow-up audit notes rather than silently rewriting conclusions. |
| `40_llm-workflow/obsidian-code-map-automation.md` | Regeneration workflow for code relationship notes. | Canonical automation guide for Obsidian dependency mapping. | Keep. | Generation command/output conventions change. |
| `40_llm-workflow/python-documentation-convention.md` | Canonical Python documentation convention for repository edits. | Source-of-truth policy note backing instruction and hook enforcement. | Keep. | Documentation convention or enforcement policy changes. |
| `40_llm-workflow/python-documentation-overhaul-queue.md` | Dependency-aware file queue for Python documentation overhaul. | Historical and operational queue artifact for overhaul batches. | Keep while convention campaign remains relevant. | Queue generation logic or campaign lifecycle changes. |
| `40_llm-workflow/compact-profile/campaign-compact-refactor.md` | Contract and safety invariants for compact-profile campaign. | Strategic campaign charter with ledger and go/no-go rules. | Keep. | Campaign goals, invariants, or acceptance rules change. |
| `40_llm-workflow/compact-profile/wave-prompts.md` | Canonical prompts for waves A-E in one file. | Single compact prompt source to avoid cross-file drift. | Keep. | Wave scope/rules/verification changes. |
| `60_code-map/app-development-code-map.md` | Generated hotspot/index entry for module relationship notes. | Main navigation page for Obsidian architecture graph exploration. | Keep generated. | Run `src/scripts/generate_obsidian_map.sh`. |
| `60_code-map/module-intent-registry.json` | Machine-readable module intent map with namespace defaults and overrides. | Canonical intent contract used by exporter and LLM tooling to explain module purpose. | Keep. | New modules, changed intent contracts, or guardrail updates. |
| `60_code-map/modules/*` | Generated one-note-per-module relationship pages. | Dense module map with imports and dependents for LLM exploration. | Keep generated. | Run `src/scripts/generate_obsidian_map.sh`. |
| `90_templates/template-development-note.md` | Reusable note template for change logging. | Lightweight template for consistent review/program updates. | Keep. | Team logging fields evolve. |

## Explicit Non-Goals

- Do not preserve obsolete prompt files once a canonical merged file exists.
- Do not duplicate the same policy text across multiple notes.
- Do not keep compatibility-only docs if they increase maintenance cost.

## Deletion Policy

Delete a reference note when all are true:

1. Its function is fully covered by another canonical file.
2. It carries no unique historical evidence worth retaining.
3. Inbound links are migrated.
4. `00_home/opt-local-brain-home.md` and this registry are updated in the same change.