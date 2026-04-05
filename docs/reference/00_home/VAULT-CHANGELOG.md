---
type: log
scope: reference-vault
status: active
updated: 2026-04-05
tags: [obsidian, changelog, llm, maintenance]
---

# Reference Vault Change Log

Use this log for structural or contract-level documentation changes.
Keep entries short, factual, and decision-focused.

## Entry Format

```
## YYYY-MM-DD
- Change:
- Why:
- Impact:
- Follow-up:
```

## 2026-04-05

- Change: Added `10_domains/domains-index.md` plus new subsystem notes for configuration/scenarios, simulator environment, robot profiles, sensing families, control architecture, physics-loop determinism, shared-state persistence, and optimization orchestration; also standardized `defaults-surface.md` and `n1-equation-sheet.md` to the same domain-note shape.
- Why: The domain-reference layer was too sparse to explain the major codebase sections coherently, and the two existing notes did not yet establish a reusable convention for future notes.
- Impact: `10_domains/` now works as an intentional subsystem-reference layer between simulator usage docs and generated code-map notes, with a clear note structure for future additions.
- Follow-up: When adding or removing domain notes, update `domains-index.md`, `opt-local-brain-home.md`, and `VAULT-STRUCTURE.md` in the same change.

- Change: Clarified `00_home/dataview-dashboard.md` as an optional Obsidian navigation aid, fixed stale home backlinks, and removed the empty legacy `10_domains/architecture/` directory.
- Why: The reference layer was carrying obvious drift after the architecture-note move, which made the small domain-reference surface look less intentional and less trustworthy than it is.
- Impact: Canonical reference notes now point at the real vault home, stale architecture navigation is gone, and the dashboard no longer overstates its importance in VS Code-first workflows.
- Follow-up: Keep `10_domains/` limited to stable technical contracts and remove any future empty or migrated subtrees in the same cleanup pass.

- Change: Removed the `50_memory/` reference-memory subtree plus its dedicated maintenance program and architecture audit from active vault navigation.
- Why: The memory workflow was intentionally paused and no longer belongs in the canonical vault structure.
- Impact: Vault home and workflow indexes now route through code-map, reviews, programs, and `.github` governance without a separate in-vault memory layer.
- Follow-up: Reintroduce a memory architecture only if it has a smaller and better-defined maintenance surface.

- Change: Added `50_memory/active-memory/` plus a hook-driven capture pipeline and a manifest-backed import catalog for the legacy `/memories/repo` corpus.
- Why: The original two-layer memory system lacked an operational ingestion plane, so raw work history kept drifting into the external repo-memory backend instead of the canonical vault.
- Impact: The vault now uses a three-layer memory model: active capture, evolving understanding, and fixed guidance.
- Follow-up: Keep active-memory generated, low-noise, and explicitly downstream of structural quality gates.

- Change: Added a dated architecture audit and a maintenance program for the reference-memory overhaul.
- Why: The new memory architecture needed explicit evidence, rationale, and a reusable maintenance loop.
- Impact: Future sessions now have both the architectural rationale and a prompt pack for continued upkeep.
- Follow-up: Create new dated audits rather than rewriting the 2026-04-05 rationale note.

- Change: Added `50_memory/` with explicit `evolving-memory/` and `fixed-memory/` subtrees plus cross-cutting and per-specialist memory notes.
- Why: The reference vault needed a canonical brain-like memory layer that separates provisional process understanding from durable development and storage guidance.
- Impact: Specialist agents now have one shared memory architecture inside `docs/reference`, with a clear promotion path from evolving knowledge into fixed guidance.
- Follow-up: Keep specialization notes compact and split any note that starts mixing multiple independent concepts.

- Change: Linked the new memory layer from vault home, workflow indexes, and structure contracts.
- Why: The new memory system needed to be discoverable from the same surfaces that already drive LLM navigation and vault maintenance.
- Impact: The memory layer is now part of the vault's canonical architecture rather than an isolated folder.
- Follow-up: Update these entry surfaces whenever the memory tree gains or loses canonical notes.

## 2026-04-04

- Change: Moved architecture report notes from `10_domains/architecture/` into a dedicated review domain at `30_reviews/architecture/` and added `30_reviews/architecture/architecture-reviews.md`.
- Why: Architecture reporting needed to live with other periodic review surfaces for consistent navigation and report-generation workflows.
- Impact: Architecture runbook and observability contract are now indexed in `30_reviews/reviews-index.md` alongside other review domains.
- Follow-up: Keep backlinks and future dated architecture review notes under `30_reviews/architecture/`.

- Change: Added architecture-focused periodic review prompts (`generate-architecture-review.prompt.md` and `generate-architecture-deep-dive-review.prompt.md`) and linked them in workflow mirrors.
- Why: Complex architecture assessments needed dedicated reusable prompt surfaces with explicit evidence and remediation contracts.
- Impact: Manual review workflows now include standard and deep-dive architecture report generators with canonical output targets.
- Follow-up: Refine prompt contracts after the first baseline-to-delta architecture review cycle.

- Change: Added `40_llm-workflow/agentic-pipeline-audit-2026-04-04.md` with severity-ranked findings and evidence from code-map hotspots, git churn, and contract surfaces.
- Why: Agentic governance needed a concrete evidence baseline before restructuring assets.
- Impact: Toolkit changes now have a traceable audit record and rationale.
- Follow-up: Add new dated audit notes for future governance redesign waves instead of rewriting this one.

- Change: Added `40_llm-workflow/specialized-agentic-toolkit.md` and linked it from workflow index and vault registry.
- Why: Existing workflow notes did not provide a single canonical map of specialist agents, skills, prompts, and hook/test enforcement.
- Impact: Role-based dispatch and maintenance contracts are now explicit and easier to apply consistently.
- Follow-up: Keep toolkit note synchronized with `.github` registries and hook contracts.

- Change: Added `40_llm-workflow/agentic-development-operating-system.md` as the canonical high-reliability LLM execution contract.
- Why: Existing workflow notes were useful but not enough for deterministic autonomous execution at scale.
- Impact: Agents now have one explicit operating loop with realism guardrails, observability expectations, and quality gates.
- Follow-up: Keep quality-gate commands and guardrails synchronized with runtime architecture changes.

- Change: Added `10_domains/architecture/runtime-observability-contract.md` and implemented centralized runtime logging bootstrap in code.
- Why: Print-based diagnostics and inconsistent logger setup reduced machine-readability and post-run trace quality.
- Impact: Runtime entrypoints now emit structured events with run identifiers and consistent event keys.
- Follow-up: Expand event taxonomy when adding new runtime-critical subsystems.

- Change: Added `60_code-map/module-intent-registry.json` and integrated intent resolution into the Obsidian module-map exporter.
- Why: LLMs needed machine-readable "why this module exists" metadata for every module, not only graph edges.
- Impact: Generated module notes now include intent, guardrails, and primary tests with index-level intent coverage.
- Follow-up: Add module overrides for any new high-risk module introduced in future refactors.

- Change: Added `40_llm-workflow/llm-workflow-index.md` and `40_llm-workflow/agentic-assets-registry.md`.
- Why: LLM workflow notes lacked a canonical index and did not mirror `.github` governance assets inside the Obsidian vault.
- Impact: Workflow discovery is now centralized and `.github` assets are visible from in-vault navigation.
- Follow-up: Keep the mirror registry synchronized with `.github/agentic-assets-registry.md` on every agentic-asset structure change.

- Change: Standardized `.github` agent and instruction frontmatter with lifecycle metadata (`type`, `status`, `updated`, `tags`, `version`) and reorganized prompts into campaign folders.
- Why: Prompt and agent metadata contracts were inconsistent and one planning prompt used non-canonical naming.
- Impact: Prompt paths are now campaign-oriented (`python-documentation`, `sensor-controller-overhaul`) with explicit phases and stronger governance readability.
- Follow-up: Archive retired prompts using `status: archived` under campaign folders rather than restoring flat prompt layouts.

- Change: Added markdown governance gate coverage to `.github/hooks` and documented hook/workflow surfaces.
- Why: Markdown pipeline quality had no automated guardrails comparable to the Python documentation gate.
- Impact: Metadata, registry, naming, and link-consistency checks can now be enforced on markdown edits.
- Follow-up: Keep gate rules aligned with `.github/GOVERNANCE-POLICY.md` and vault structure contracts.

## 2026-04-02

- Change: Added canonical vault contract in `00_home/VAULT-STRUCTURE.md` with per-file current/intended function and keep rules.
- Why: Needed a single source of truth for LLM-safe future updates with minimal redundancy.
- Impact: File ownership, deletion rules, and update triggers are now explicit.
- Follow-up: Keep registry synced on every future file add/remove/rename.

- Change: Consolidated compact-profile wave prompts into one canonical file `40_llm-workflow/compact-profile/wave-prompts.md`.
- Why: Five near-duplicate prompt files increased drift risk and maintenance overhead.
- Impact: Prompt maintenance is now single-point; links migrated from index/workflow/campaign notes.
- Follow-up: Add new waves as sections in the same file unless a genuinely independent campaign starts.

- Change: Removed obsolete wave prompt files A-E after consolidation.
- Why: They became redundant once canonical merged prompts existed.
- Impact: Smaller vault surface and lower context noise for LLMs.
- Follow-up: Ensure no residual links to deleted files.

- Change: Tightened policy language to allow strong simplification decisions and user escalation only for large behavior-contract changes.
- Why: Prevent over-conservative LLM behavior and avoid complexity-preserving bias.
- Impact: Future agents are encouraged to delete/extract/simplify decisively.
- Follow-up: Revisit policy if simplification starts removing required capabilities.

- Change: Split simulator usage docs into `docs/simulator-usage` and kept app-development vault in `docs/reference`.
- Why: Needed cleaner Obsidian graph grouping between usage documentation and development knowledge.
- Impact: Usage docs and development vault now map as separate groups.
- Follow-up: Keep cross-links explicit when moving notes between these groups.

- Change: Added auto-generated Obsidian code relationship map pipeline (`run/architecture/export_obsidian_module_map.py` + `src/scripts/generate_obsidian_map.sh`).
- Why: Obsidian cannot infer Python import/call relationships natively; generated markdown links bridge that gap.
- Impact: One command now regenerates module relationship notes under `docs/reference/60_code-map`.
- Follow-up: Run map regeneration after architecture-impacting refactors.

- Change: Added canonical workflow note `40_llm-workflow/obsidian-code-map-automation.md`.
- Why: Needed a stable user-facing runbook for map regeneration and vault grouping usage.
- Impact: Map generation and Obsidian usage guidance are now centralized.
- Follow-up: Keep command and output paths synced with script updates.

- Change: Added compact Dataview dashboard note `00_home/dataview-dashboard.md`.
- Why: Needed a fast metadata-driven index for LLM navigation across reference notes.
- Impact: Active/status/missing-metadata and generated-module views are now one click away.
- Follow-up: Keep Dataview queries aligned with frontmatter conventions.

- Change: Updated code-map exporter to exclude package `__init__.py` modules by default.
- Why: Package-level nodes create visual clutter in Obsidian Graph for low signal value.
- Impact: Generated map notes now emphasize implementation modules; package notes can still be included via `--include-package-inits`.
- Follow-up: Keep this default unless package-level summaries become required again.