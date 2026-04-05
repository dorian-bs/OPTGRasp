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
8. Separate active memory, evolving memory, and fixed memory; raw capture and provisional insight should not bypass consolidation.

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
| `30_reviews/architecture/codebase-graph-analysis.md` | How to run architecture graph analysis and interpret outputs. | Durable runbook for coupling/risk measurement. | Keep. | CLI, output schema, or metric semantics change. |
| `30_reviews/architecture/runtime-observability-contract.md` | Runtime logging and observability requirements. | Canonical runtime diagnostics contract for structured logging and event keys. | Keep. | Logging bootstrap, event schema, or runtime diagnostics policy changes. |
| `10_domains/platform/defaults-surface.md` | Catalog of defaults modules and helper APIs. | Contract-level reference for default config surfaces. | Keep. | Defaults API names, grouped sections, or helper behavior changes. |
| `10_domains/sensing/n1-equation-sheet.md` | N1 sensing equations and channel aggregation logic. | Canonical mathematical contract for N1 force/ADC behavior. | Keep. | Model equations, thresholds, or aggregation policy change. |
| `20_programs/modularization/program.md` | Ongoing modularization strategy and workstreams. | Living strategic plan for architecture cleanup. | Keep. | Priority/workstream/risk model changes. |
| `20_programs/modularization/execution-plan-2026-03-15.md` | Time-stamped execution baseline and phase plan. | Historical baseline used for comparison and audit. | Keep until superseded by a newer dated plan. | New dated execution baseline is published. |
| `20_programs/reference-memory-overhaul-pack-2026-04-05/*` | Program and prompt-pack surfaces for the three-layer memory overhaul. | Canonical maintenance campaign for active-memory capture, legacy import, and consolidation governance. | Keep while this memory architecture remains current. | Memory architecture, hook capture, or migration policy changes. |
| `30_reviews/codebase-quality/codebase-quality-review-2026-03-22.md` | System-level quality snapshot and risk ranking. | Historical quality checkpoint for longitudinal comparison. | Keep. | Never edit conclusions silently; append or create new dated review. |
| `30_reviews/ui-shared-state/dashboard-mixin-refactor-report-2026-04-02.md` | Detailed report of dashboard refactor outcomes. | Historical evidence note for maintainability interventions. | Keep. | Follow-up audit on same scope or correction with explicit note. |
| `30_reviews/architecture/reference-memory-architecture-audit-2026-04-05.md` | Dated audit of the original two-layer memory system and the need for an active capture layer. | Historical architecture evidence backing the current three-layer memory design. | Keep as immutable evidence. | Add a new dated audit instead of silently rewriting this one. |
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
| `50_memory/memory-system-index.md` | Main entry for the reference-memory layer. | Stable top-level navigation for active, evolving, and fixed memory plus domain ownership. | Keep. | Any add/remove/rename in `50_memory`. |
| `50_memory/memory-formation-model.md` | Brain-inspired memory model and consolidation rules. | Canonical explanation of how provisional understanding becomes fixed guidance. | Keep concise and cross-linked. | Memory governance model changes. |
| `50_memory/active-memory/active-memory-index.md` | Generated entry for hook capture, queues, and legacy imports. | Stable top-level navigation for the operational memory layer. | Keep generated and compact. | Hook capture or migration structure changes. |
| `50_memory/active-memory/capture-routing-contract.md` | Rules for what the hook capture layer records and what it must never do. | Canonical operational contract for active-memory routing and non-goals. | Keep. | Hook routing or consolidation boundaries change. |
| `50_memory/active-memory/capture-ledgers/*` | Generated monthly append-only capture ledgers. | Compact operational evidence for recent hook-visible work. | Keep generated and rotate by month. | Hook capture schema or retention policy changes. |
| `50_memory/active-memory/operational-queues/*` | Generated domain queues of pending consolidation work. | Working review surfaces that bridge hook capture into evolving or fixed memory. | Keep generated. | Queue schema, routing rules, or domain ownership changes. |
| `50_memory/active-memory/consolidation/*` | Promotion and demotion backlog notes. | Explicit review surfaces for moving knowledge between active, evolving, and fixed memory. | Keep concise. | Consolidation rules or review cadence change. |
| `50_memory/active-memory/legacy-repo-memory/*` | Generated import catalog for the external `/memories/repo` corpus. | Canonical in-repo representation of legacy repo-memory knowledge. | Keep generated and manifest-backed. | Legacy import manifest or target taxonomy changes. |
| `50_memory/active-memory/state/*` | Machine-readable state for capture events and legacy import mappings. | Deterministic source-of-truth files that regenerate active-memory markdown views. | Keep small and deterministic. | State schema or generator changes. |
| `50_memory/evolving-memory/evolving-memory-index.md` | Navigation for provisional memory surfaces. | Single index for current process understanding notes. | Keep concise. | Any add/remove/rename in `50_memory/evolving-memory`. |
| `50_memory/evolving-memory/cross-cutting-process-understanding.md` | Provisional whole-system process map. | Shared evolving memory for how the codebase currently works end-to-end. | Keep provisional and evidence-linked. | Architecture understanding changes materially. |
| `50_memory/evolving-memory/specialization/*-evolving-memory.md` | Domain-local evolving memory for specialist agents. | Provisional memory surfaces for per-domain process understanding and promotion candidates. | Keep compact and update when understanding moves. | Major domain-learning change or cross-domain contract shift. |
| `50_memory/fixed-memory/fixed-memory-index.md` | Navigation for consolidated memory surfaces. | Single index for stable development and storage guidance. | Keep concise. | Any add/remove/rename in `50_memory/fixed-memory`. |
| `50_memory/fixed-memory/development-and-data-storage-guidelines.md` | Cross-cutting stable rules for development and storage. | Canonical guide for what belongs in the vault, `.github`, reviews, programs, and data outputs. | Keep canonical. | Development/storage contract changes. |
| `50_memory/fixed-memory/specialization/*-fixed-memory.md` | Domain-local fixed memory for specialist agents. | Consolidated domain invariants and validation expectations. | Keep contract-bearing and compact. | Stable domain contract changes or promotion from evolving memory. |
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