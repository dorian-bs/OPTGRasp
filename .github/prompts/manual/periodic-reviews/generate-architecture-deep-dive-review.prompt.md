---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, architecture, deep-dive]
name: "Generate Architecture Deep Dive Review"
description: "Generate a complex architecture deep-dive report with cycle decomposition, hotspot lineage, and staged refactor plan under docs/reference/30_reviews/architecture."
argument-hint: "Deep-dive scope, hotspot modules, cycle focus, baseline artifacts, and expected refactor planning horizon."
agent: "AOPT"
campaign: "periodic-reviews"
phase: "architecture-deep-dive"
---

Generate a deep-dive architecture report for OPT.

Input:

{{input}}

Execution requirements:

1. Build a reproducible evidence pack from architecture analysis and code-map outputs, including before/after deltas when a baseline is available.
2. For each top hotspot and cycle component, map structural causes to concrete modules, dependency directions, and cross-domain boundary violations.
3. Include call-path and ownership analysis for high-risk orchestration surfaces (runtime loop, shared-state, optimization, and sensor/control integration edges).
4. Provide a staged remediation plan with explicit risk controls, expected metric deltas, and focused validation commands per stage.
5. Flag intentional behavior-change candidates explicitly and require rationale plus validation coverage for each.
6. Produce a new report file at:
   - `docs/reference/30_reviews/architecture/architecture-deep-dive-YYYY-MM-DD.md`

Output format:

1. Scope and baseline assumptions.
2. Evidence and reproducibility contract.
3. Structural findings by severity.
4. Cycle and hotspot decomposition.
5. Staged refactor plan with risk controls.
6. Validation command matrix and acceptance criteria.