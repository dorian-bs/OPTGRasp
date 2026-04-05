---
type: reference
status: active
updated: 2026-04-05
tags: [llm, agents, prompts, governance]
---

# Agentic Assets Registry Mirror

This note mirrors the authoritative `.github` agentic surfaces inside the reference vault so humans and LLMs can inspect governance from a single Obsidian context.

## Canonical Source

- `.github/agentic-assets-registry.md`

## Agent Specs

- Default orchestrator agent name: `AOPT` (file path remains `.github/agents/opt.agent.md`).
- `.github/agents/opt.agent.md`
- `.github/agents/control.agent.md`
- `.github/agents/runtime.agent.md`
- `.github/agents/sensor.agent.md`
- `.github/agents/ui.agent.md`
- `.github/agents/optimization.agent.md`
- `.github/registry/agent-registry.md`
- `.github/registry/agent-surface.md`

## Prompt Specs

- `.github/prompts/agents/control/triage.prompt.md`
- `.github/prompts/agents/control/implement.prompt.md`
- `.github/prompts/agents/runtime/triage.prompt.md`
- `.github/prompts/agents/runtime/implement.prompt.md`
- `.github/prompts/agents/sensor/plan.prompt.md`
- `.github/prompts/agents/sensor/implement.prompt.md`
- `.github/prompts/agents/ui/review.prompt.md`
- `.github/prompts/agents/ui/implement.prompt.md`
- `.github/prompts/agents/optimization/plan.prompt.md`
- `.github/prompts/agents/optimization/implement.prompt.md`
- `.github/prompts/manual/governance/audit.prompt.md`
- `.github/prompts/manual/governance/implement.prompt.md`
- `.github/prompts/manual/governance/dispatch.prompt.md`
- `.github/prompts/manual/periodic-reviews/plan-review-cycle.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-architecture-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-architecture-deep-dive-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-codebase-quality-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-runtime-execution-performance-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-control-runtime-safety-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-ui-shared-state-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-sensor-realism-review.prompt.md`
- `.github/prompts/manual/periodic-reviews/generate-optimization-validation-review.prompt.md`
- `.github/prompts/manual/python-documentation/start.prompt.md`
- `.github/prompts/manual/python-documentation/resume.prompt.md`
- `.github/prompts/manual/python-documentation/python-documentation-prompt-flow.md`
- `.github/prompts/manual/sensor-controller-overhaul/plan.prompt.md`
- `.github/prompts/manual/sensor-controller-overhaul/sensor-controller-overhaul-prompt-set.md`
- `.github/prompts/prompt-registry.md`

## Instruction Specs

- `.github/instructions/agentic-toolkit-governance.instructions.md`
- `.github/instructions/python-documentation-convention.instructions.md`
- `.github/instructions/reference-memory-governance.instructions.md`
- `.github/instructions/instruction-registry.md`

## Skill Specs

- `.github/skills/intent-guardrail-resolver.skill.md`
- `.github/skills/focused-validation-router.skill.md`
- `.github/skills/runtime-log-contract-check.skill.md`
- `.github/skills/sim-realism-risk-triage.skill.md`
- `.github/skills/agentic-registry-sync.skill.md`
- `.github/skills/skill-registry.md`
- `.github/skills/skill-surface.md`

## Gate Scripts

- `.github/hooks/scripts/post_tool_markdown_governance_gate.py`
- `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py`
- `.github/hooks/scripts/post_tool_python_doc_gate.py`
- `.github/hooks/scripts/post_tool_reference_memory_capture.py`

## Governance Notes

- `.github/opt-agentic-governance.md`
- `.github/GOVERNANCE-POLICY.md`
- `.github/CHANGELOG.md`
