---
type: instruction
status: active
updated: 2026-04-07
version: 1.1
tags: [instruction, python, documentation, conventions]
description: "Use when editing Python in OPT to enforce concise, connected, low-redundancy documentation for humans and LLMs."
name: "Python Documentation Convention"
applyTo: "**/*.py"
---

# Python Documentation Convention

Apply this convention on every Python edit unless there is a strong reason not to.

## Goals

- Maximize local information density.
- Keep local redundancy low.
- Keep cross-file navigability high.
- Preserve realism, determinism, and explicit safety contracts in runtime-sensitive code.

## Canonical Structure

1. Module docstring:
   - State module purpose and runtime role.
   - List key collaborators (imports and call-path neighbors).
   - Record invariants that must not be violated.
2. Class docstring:
   - Define responsibility boundary.
   - Describe lifecycle or state model.
   - Declare side effects and thread-safety assumptions when relevant.
3. Function and method docstring:
   - Start with one-line intent summary.
   - Add Args, Returns, Raises only when they add signal.
   - Note units, bounds, fallback semantics, and side effects for control or sensing code.
4. Inline comments:
   - Use only for non-obvious control flow, math, or invariants.
   - Explain why, not what.

## Local Redundancy Rules

- Document each concept once in its narrowest canonical scope.
- If repeated context is needed for navigability, use a short pointer to the canonical explanation.
- Keep wording compact and specific.

## Cross-File Connectivity Rules

- Mention exact collaborating symbols when behavior crosses module boundaries.
- Keep names consistent with the true runtime call path.
- Make it easy to jump from high-level entrypoints to low-level handlers.

## Runtime-Critical Guardrails

- Keep bounded outputs and fallback semantics explicit.
- Keep SharedState access lock-safe.
- Do not hide behavior changes behind compatibility shims.
- Preserve deterministic scenario and reset behavior.

## Editing Rhythm

1. Read the target file and immediate collaborators.
2. Apply the convention with minimal noise.
3. Add or tighten cross-references.
4. Validate with doc checks and targeted tests.
5. Emit a compact checkpoint summary for continuation.
6. The hook pipeline validates docs via both PreToolUse (safety) and PostToolUse (conventions) gates.
