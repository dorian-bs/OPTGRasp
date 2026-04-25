---
type: prompt
status: active
updated: 2026-04-25
version: 2.0
tags: [prompt, review]
name: "Domain Review Generator"
description: "Generate a dated, severity-ranked review for one OPT domain."
---

Generate a review for OPT domain **{{domain}}**.

Input: {{input}}

Steps:
1. Load docs and sources for `{{domain}}` from `CLAUDE.md > Key Paths` and the AOPT agent's domain map.
2. Run the matching command set from `CLAUDE.md > Test Commands`.
3. Apply domain checks: bounded outputs, fallback semantics, lock safety, sampling determinism, schema stability — whichever apply.
4. Reject any recommendation that weakens realism, determinism, or thread safety.

Output to `docs/reports/{{domain}}-review-YYYY-MM-DD.md`:
1. Scope, date, commands run.
2. Findings by severity (Critical/High/Medium/Low) with affected modules.
3. Remediation roadmap: P0 (block merge), P1 (next sprint), P2 (backlog).
4. Validation outcomes and follow-up actions.
