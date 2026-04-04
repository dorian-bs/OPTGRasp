---
type: github-governance
status: active
updated: 2026-04-04
tags: [agentic, governance, pipeline]
---

# OPT Agentic Governance

This folder contains executable governance assets for autonomous development:

- agents
- registry
- prompts
- instructions
- skills
- hooks
- workflows

Use this folder with repository contracts in `AGENTS.md` and `.github/copilot-instructions.md`.

## Start Here

- `.github/agentic-assets-registry.md`
- `.github/GOVERNANCE-POLICY.md`
- `.github/CHANGELOG.md`
- `.github/registry/agent-registry.md`
- `.github/prompts/prompt-registry.md`
- `.github/instructions/instruction-registry.md`
- `.github/hooks/hook-surface.md`
- `.github/workflows/workflow-surface.md`

## Design Goals

1. Deterministic asset discovery for humans and LLMs.
2. Simple, low-friction agent selection with broad but clear specialist boundaries.
3. Canonical naming and metadata contracts.
4. Explicit lifecycle states for active and archived assets.
5. Enforced quality gates for markdown and Python documentation contracts.
