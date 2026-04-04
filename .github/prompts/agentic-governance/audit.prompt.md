---
type: prompt
status: active
updated: 2026-04-04
version: 1.0
tags: [prompt, governance, agents, hooks, audit]
name: "Audit Agentic Governance"
description: "Audit the `.github` agentic stack for metadata drift, registry inconsistencies, weak contracts, and missing specialist coverage."
argument-hint: "Audit scope and strictness level."
agent: "Agentic Governance Architect"
campaign: "agentic-governance"
phase: "audit"
---

Audit the OPT agentic governance stack.

Input:

{{input}}

Execution requirements:

1. Review agents, prompts, instructions, skills, hooks, and workflows.
2. Report defects by severity with concrete file paths.
3. Identify coverage gaps against high-churn OPT domains.
4. Propose an implementation roadmap with registry sync requirements.

Output format:

1. Findings (severity-ordered).
2. Coverage gaps.
3. Recommended changes.
4. Validation plan.
