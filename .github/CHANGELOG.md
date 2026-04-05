---
type: log
status: active
updated: 2026-04-05
tags: [agentic, changelog, governance]
---

# Agentic Assets Changelog

## Entry Format

## YYYY-MM-DD
- Change:
- Why:
- Impact:
- Follow-up:

## 2026-04-05
- Change: Removed the experimental reference-memory workflow, including the capture hook, pipeline, dedicated instruction surface, and agent startup dependencies on `docs/reference/50_memory/`.
- Why: The workflow added too much maintenance overhead for its current value and introduced fragile manifest-driven state that was easy to invalidate.
- Impact: Hook execution is back to the three structural quality gates, agents now rely on code-map context plus relevant `/memories/repo` notes, and the reference-memory vault subtree is no longer part of active governance.
- Follow-up: Reintroduce any future memory architecture only with an explicit rebuild path, fail-closed state handling, and a smaller maintenance surface.

- Change: Added a non-blocking reference-memory capture hook plus `run/architecture/reference_memory_pipeline.py` to project accepted edit events into generated active-memory ledgers and queues.
- Why: The original memory rollout had fixed and evolving layers but no operational ingest plane, so recent work history kept living primarily in the external repo-memory backend.
- Impact: Hook-visible work is now captured automatically into `docs/reference/50_memory/active-memory/` without auto-promoting it into durable guidance.
- Follow-up: Keep capture deterministic, low-noise, and downstream of the structural quality gates.

- Change: Added an active-memory contract and a legacy repo-memory import manifest to the reference-vault architecture.
- Why: Existing `/memories/repo` notes needed an in-repo canonical representation that did not depend on mutating the external memory store.
- Impact: The reference-memory system is now explicitly three-layer: active capture, evolving understanding, and fixed guidance.
- Follow-up: Refresh the legacy import manifest whenever the external repo-memory corpus changes materially.

- Change: Added shared reference-memory governance instruction plus a new `docs/reference/50_memory/` brain-like memory layer split into evolving and fixed memory.
- Why: Specialist agents needed a canonical way to capture provisional process understanding separately from durable development and data-storage guidance.
- Impact: Agents now have shared memory-update rules, per-domain memory notes, and a dedicated reference-vault structure for consolidation and reconsolidation.
- Follow-up: Keep specialization memory notes compact and promote only validation-backed rules into fixed memory.

- Change: Wired all specialist agents to the shared memory system and updated workflow mirrors/indexes to include the new memory layer.
- Why: The memory structure would not influence execution unless startup context and governance surfaces pointed at it directly.
- Impact: `AOPT`, `Control`, `Runtime`, `Sensor`, `UI`, and `Optimization` now share one memory contract while preserving domain ownership.
- Follow-up: Refine domain notes after a few real update cycles and split any note that becomes too broad.

## 2026-04-04
- Change: Added a dedicated architecture review domain under `docs/reference/30_reviews/architecture/` and moved architecture report notes into that folder.
- Why: Architecture reporting was split between domain and review surfaces, which reduced discoverability and made periodic review workflows less uniform.
- Impact: Architecture runbook and observability contract now live alongside other review domains, with centralized indexing in `docs/reference/30_reviews/reviews-index.md`.
- Follow-up: Keep architecture report links updated in home/program notes and add dated architecture review snapshots under the new domain.

- Change: Added manual periodic-review prompts for architecture reporting (`generate-architecture-review.prompt.md` and `generate-architecture-deep-dive-review.prompt.md`) and synced registry mirrors.
- Why: Complex architecture assessments needed reusable prompts with explicit evidence, risk-matrix, and staged-remediation contracts.
- Impact: Operators now have dedicated prompt entrypoints for standard and deep-dive architecture reviews with canonical output locations.
- Follow-up: Refine prompt requirements after one full review cycle with baseline/delta artifact comparisons.

- Change: Added canonical `.github` governance spine with top-level registry, policy, and per-surface indexes.
- Why: Agent and prompt assets were discoverable only by directory inspection, which increased drift and onboarding friction.
- Impact: `.github` now has explicit lifecycle and indexing contracts for agentic assets.
- Follow-up: Keep `.github/agentic-assets-registry.md` and sub-indexes updated whenever assets are added, renamed, or archived.

- Change: Reorganized prompts into campaign subfolders and normalized naming to kebab-case without camelCase drift.
- Why: Prompt naming and folder layout were inconsistent and one prompt was effectively orphaned.
- Impact: Prompt discovery is now campaign-oriented and phase-oriented.
- Follow-up: Archive retired prompts under campaign folders with `status: archived` and keep a migration note in this log.

- Change: Added markdown governance gate script and integrated it with post-tool quality hooks.
- Why: Python docs had enforcement, but markdown governance had no automated contract checks.
- Impact: Metadata, naming, link validity, and registry completeness are now automatically validated on markdown edits.
- Follow-up: Expand the gate only if new asset classes are introduced.

- Change: Added a specialized agent toolkit (control/runtime, sensor realism, UI/shared-state, optimization validation, and agentic governance) plus a reusable skill library.
- Why: Historical change concentration across runtime, sensing, UI/shared-state, and optimization required narrower specialist workflows than the two-agent baseline.
- Impact: Agent dispatch is now role-oriented with shared skills and campaign prompts aligned to high-churn OPT domains.
- Follow-up: Continue refining specialist prompts as new module hotspots emerge in code-map and test-churn data.

- Change: Added `post_tool_agentic_asset_integrity_gate.py` and integrated it into the post-tool hook chain.
- Why: Metadata checks alone did not validate prompt-agent linkage, campaign-folder alignment, or agent default skill/prompt references.
- Impact: Agentic asset wiring errors are now blocked automatically during edit flows.
- Follow-up: Keep linkage rules aligned with `.github/GOVERNANCE-POLICY.md` when metadata schema evolves.

- Change: Added executable dispatch prompt `.github/prompts/manual/governance/dispatch.prompt.md` to route tasks to specialist agents and focused test commands.
- Why: Fast, deterministic specialist selection was still implicit and required manual interpretation of toolkit docs.
- Impact: Users can now paste a task and receive direct agent routing plus validation command recommendations.
- Follow-up: Refine routing heuristics if future hotspots shift in code-map or test-churn reports.

- Change: Added periodic review prompt campaign under `.github/prompts/manual/periodic-reviews/` with domain-specific generators (codebase quality, runtime execution performance, control runtime safety, UI shared-state, sensor realism, optimization validation) and a cycle-planning prompt.
- Why: Review generation was ad hoc and not reusable for recurring quality checkpoints.
- Impact: Users can run repeatable review workflows with dedicated specialist-agent routing and standardized output targets.
- Follow-up: Track prompt effectiveness during upcoming review cycles and refine required evidence/checklists.

- Change: Reorganized review archive under `docs/reference/30_reviews/` into domain subfolders with a top-level index and legacy redirect note.
- Why: The previous `quality/` bucket mixed unrelated review types and reduced discoverability.
- Impact: Reviews are now grouped by domain (`codebase-quality`, `runtime-execution-performance`, `ui-shared-state`, `control-runtime-safety`, `sensor-realism`, `optimization-validation`) for periodic workflows.
- Follow-up: Keep `docs/reference/30_reviews/reviews-index.md` synchronized whenever new review domains or notes are added.

- Change: Renamed generic markdown entry files (`INDEX.md` and `README.md`) across docs and `.github` governance surfaces to descriptive canonical names.
- Why: Generic filenames created duplicate nodes in graph views and reduced readability when reviewing linked knowledge surfaces.
- Impact: Registry, mirror docs, hooks, and contract tests now resolve descriptive paths (for example `.github/agentic-assets-registry.md`, `.github/registry/agent-registry.md`, and `docs/reference/60_code-map/app-development-code-map.md`).
- Follow-up: Keep future markdown surfaces aligned to descriptive naming and update registry/mirror/test path contracts in the same change.

- Change: Simplified the active agent set to six simple roles (`OPT`, `Control`, `Runtime`, `Sensor`, `UI`, `Optimization`) and removed overly specialized governance/documentation-only agents.
- Why: Improve day-to-day usability and reduce over-specialization friction while keeping deterministic safety contracts explicit.
- Impact: Agent names are shorter, dispatch is clearer, and specialized-but-overlapping roles were consolidated under `OPT` plus manual prompt workflows.
- Follow-up: Monitor whether dispatch quality improves for mixed-scope tasks and adjust specialist boundaries only if recurring misroutes appear.

- Change: Moved agent indexes out of `.github/agents/` into `.github/registry/` and updated governance hooks/tests accordingly.
- Why: Prevent non-agent index files from showing up in agent lists while preserving deterministic indexing contracts.
- Impact: Agent discovery surfaces remain indexed without polluting runtime agent selection UI.
- Follow-up: Keep registry path references anchored to `.github/registry/agent-registry.md` in all future governance updates.

- Change: Reorganized prompts into `.github/prompts/agents/<campaign>/` and `.github/prompts/manual/<campaign>/` and added a dedicated runtime prompt campaign.
- Why: Separate agent-targeted execution prompts from operator/manual workflows and support a simpler, more explicit usage model.
- Impact: Prompt taxonomy is now usage-first, campaign validation checks enforce the new structure, and runtime has first-class triage/implement prompts.
- Follow-up: Keep prompt frontmatter `campaign` aligned to folder names and usage class (`agents` vs `manual`) for all new prompt additions.

- Change: Added explicit directional behavior-change policy across agent specs and implementation prompts to allow intentional regressions when documented and validated.
- Why: Enable deliberate behavior shifts that align with project direction without forcing implicit compatibility behavior.
- Impact: Agents can now implement justified regressions with explicit rationale, bounded risk, and focused validation requirements.
- Follow-up: Ensure reviews consistently require an intentional behavior-change record whenever prior behavior is altered.

- Change: Renamed the default orchestrator agent from `OPT` to `AOPT` and synchronized prompt frontmatter/dispatch registries to the new agent name.
- Why: Distinguish the orchestrator agent identity from the project name and keep agent routing unambiguous.
- Impact: Manual/governance prompt routing and registry dispatch now target `AOPT` while preserving the same file surface (`.github/agents/opt.agent.md`).
- Follow-up: Keep future prompts and registry updates wired to `AOPT` as the mixed-scope default.

- Change: Expanded specialist agent specs (`Control`, `Runtime`, `Sensor`, `Optimization`) with explicit startup-context loading order and subsystem mental-model/interaction contracts.
- Why: Match the improved UI-agent ergonomics so specialists start with concrete architecture context instead of generic guardrails only.
- Impact: Specialist dispatch now carries clearer module-entry surfaces and cross-module interaction expectations for safer edits.
- Follow-up: Evolve these mental-model sections when hotspot modules or control/runtime/sensor/optimization contracts shift.
