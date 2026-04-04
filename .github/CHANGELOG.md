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
