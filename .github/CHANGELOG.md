---
type: log
status: active
updated: 2026-04-04
tags: [agentic, changelog, governance]
---

# Agentic Assets Changelog

## Entry Format

## YYYY-MM-DD
- Change:
- Why:
- Impact:
- Follow-up:

## 2026-04-04
- Change: Added canonical `.github` governance spine with top-level registry, policy, and per-surface indexes.
- Why: Agent and prompt assets were discoverable only by directory inspection, which increased drift and onboarding friction.
- Impact: `.github` now has explicit lifecycle and indexing contracts for agentic assets.
- Follow-up: Keep `.github/INDEX.md` and sub-indexes updated whenever assets are added, renamed, or archived.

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

- Change: Added executable dispatch prompt `.github/prompts/agentic-governance/dispatch.prompt.md` to route tasks to specialist agents and focused test commands.
- Why: Fast, deterministic specialist selection was still implicit and required manual interpretation of toolkit docs.
- Impact: Users can now paste a task and receive direct agent routing plus validation command recommendations.
- Follow-up: Refine routing heuristics if future hotspots shift in code-map or test-churn reports.
