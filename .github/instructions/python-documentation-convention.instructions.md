---
type: instruction
status: active
updated: 2026-04-07
version: 2.0
tags: [instruction, python, documentation, conventions, type-annotations]
description: "Enforces concise, connected, fully-typed Python documentation for humans and LLMs."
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
- Ensure every symbol's purpose, contract, and types are immediately discoverable.

## Module Docstrings

Every non-`__init__` source file must start with a module docstring:

```python
"""One-line module purpose summary.

Role in runtime architecture:
    What this module does in the running system (file-specific, not boilerplate).

Key collaborators:
    Only symbols actually imported or consumed — verify accuracy.

Invariants and safety constraints:
    Constraints specific to this module's domain. Reference concrete failure modes.
"""
```

- Content must be **file-specific** — never copy identical text across files.
- "Key collaborators" must list only **actually imported/used symbols**. Verify before writing.
- `__init__.py`: one-sentence minimum docstring; three-section format recommended for non-trivial inits.
- Test files: one-line module docstring identifying the tested module (`"""Tests for robot_grasp.config.xml.builder."""`).

## Class Docstrings

Every class gets a docstring:

```python
class MyClass:
    """One-line imperative summary of what this class represents.

    Extended description (1-2 sentences) covering purpose and lifecycle.
    For mixins: state which host class this mixin is composed into.

    Thread safety:
        State thread-safety guarantees if the class touches shared state.
    """
```

- **NEVER** use "Implement X behavior" — this pattern is banned.
- Dataclasses/NamedTuples: one-line summary only (fields are self-documenting).
- Mixins: state the host they compose into and what subsystem they own.

## Function/Method Docstrings

### Who Needs a Docstring

| Symbol type | Required? |
|-------------|-----------|
| Public functions/methods | Always |
| Protected methods (`_name`) | Always |
| Private methods (`__name` or complex `_name`) | When >15 lines or non-obvious |
| `__init__` | When >2 parameters |
| Test functions (`test_*`) | Never |

### Format (Google-style)

```python
def compute_force(measurement: float, dt: float) -> float:
    """Compute corrective force output from sensor measurement.

    Args:
        measurement: Raw force reading in Newtons.
        dt: Time delta since last sample in seconds.

    Returns:
        Bounded force command in Newtons, clamped to [0, max_force].

    Raises:
        ValueError: If dt is non-positive.
    """
```

### Rules

- One-line summary is **imperative mood**: "Compute X", "Return Y", "Build Z" — **never** "Computes", "Returns", "Executes", "Execute X", or "This function does X".
- Omit `Args` when all parameters are obvious from name + type hint.
- Omit `Returns` for `-> None` functions.
- Omit `Raises` when no exceptions are explicitly raised.
- **Never duplicate type information in the docstring** — types live in the signature.

### Depth Calibration

| Method size/type | Docstring depth |
|-----------------|----------------|
| 1-5 lines, obvious | One-line summary |
| 6-20 lines | Summary + Args if non-obvious |
| 20+ lines or complex algorithm | Summary + Args + Returns + inline comments |
| DPG callback (widget wiring) | "Handle [widget] [event]." one-liner |

## Type Annotations

### Mandatory Coverage

Every function/method signature must have:
- All parameters annotated (except `self`/`cls`)
- Return type annotated (including `-> None`)

### Style

Use modern union syntax everywhere (Python 3.10+):
```python
# Correct
x: float | None = None

# Banned
x: Optional[float] = None
```

When converting `Optional[X]` to `X | None`, remove unused `Optional`/`Union` imports.

### Module Variables

Annotate when type is not obvious from assignment:
```python
_cache: dict[str, ET.Element] = {}  # annotate — type not obvious
MAX_SIZE = 128                       # skip — type is obvious
```

## Inline Comments

- Use only for non-obvious control flow, math, or invariants.
- Explain **why**, not what.
- Preserve existing physics/domain comments — they are high-value.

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

## Exception Handling

- `except Exception:` is banned in new code. Catch the narrowest applicable types.
- Acceptable: `except (ValueError, TypeError, KeyError):`, `except OSError:`, etc.
- Top-level safety nets in thread/process entry points MAY use `except Exception:` with a
  `# safety-net: <reason>` comment explaining why the broad catch is necessary.
- When tightening existing broad catches, verify all failure paths are still handled.

## File Size Discipline

- No single source file should exceed 1,000 lines. If it does, decompose into sub-mixins,
  helper modules, or separate concerns.
- When decomposing, update all `mock.patch()` targets in tests to reference the new module.

## Editing Rhythm

1. Read the target file and immediate collaborators.
2. Apply the convention with minimal noise.
3. Ensure all new/modified functions have type annotations and docstrings.
4. Verify no "Execute X" or "Implement X behavior" patterns introduced.
5. Validate with doc checks and targeted tests.
6. The hook pipeline validates docs via both PreToolUse (safety) and PostToolUse (conventions) gates.
