---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, reviews, periodic, architecture, modularity]
name: "Generate Architecture Review"
description: "Generate a dated architecture review with graph and code-map evidence under docs/reference/30_reviews/architecture."
argument-hint: "Review date, analysis roots, baseline artifact paths, and desired depth (standard/deep)."
agent: "AOPT"
campaign: "periodic-reviews"
phase: "architecture-review"
---

Generate an architecture review for OPT.

Input:

{{input}}

Execution requirements:

1. Run or load architecture analysis artifacts (`nodes.csv`, `edges.csv`, `analysis_payload.json`, and `architecture_report.md`) and cite the exact artifact set used.
2. Use `docs/reference/60_code-map/app-development-code-map.md` and `docs/reference/60_code-map/module-intent-registry.json` to ground hotspot and dependency-risk interpretation.
3. Report dependency cycles, hotspot concentration, orchestration bottlenecks, and boundary-leak risks with severity-ranked findings.
4. Keep recommendations aligned with realism-first and deterministic runtime contracts; avoid convenience-driven shortcuts that weaken control/sensor/runtime safety boundaries.
5. Produce a new report file at:
   - `docs/reference/30_reviews/architecture/architecture-review-YYYY-MM-DD.md`
6. Update index surfaces when needed:
   - `docs/reference/30_reviews/architecture/architecture-reviews.md`
   - `docs/reference/30_reviews/reviews-index.md`

Output format:

1. Scope and methodology.
2. Artifact baseline and command log.
3. Findings by severity.
4. Risk matrix (realism, determinism, maintainability).
5. Prioritized remediation roadmap (P0, P1, P2).
6. Validation and follow-up checks.