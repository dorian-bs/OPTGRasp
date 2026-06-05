---
type: instruction
status: active
updated: 2026-05-25
version: 3.0
tags: [instruction, python, documentation]
description: "Concise, fully-typed Python documentation for humans and LLMs."
name: "Python Documentation Convention"
applyTo: "**/*.py"
---

# Python Documentation Convention

## Module docstring (non-`__init__` source files)

```python
"""One-line module purpose.

Role in runtime architecture:
    File-specific role in the running system.

Key collaborators:
    Only symbols actually imported or consumed.

Invariants and safety constraints:
    Domain-specific constraints and concrete failure modes.
"""
```

- Content must be file-specific.
- `__init__.py`: one-sentence minimum.
- Test files: one-line docstring identifying the tested module.

## Class docstring

One-line **imperative** summary; 1–2 sentences on purpose/lifecycle. Mixins state their host. Dataclasses: one line.

## Function/method docstring

| Symbol | Required? |
|---|---|
| Public, protected | Always |
| Private (`__name` or complex `_name` >15 lines) | Yes |
| `__init__` with >2 params | Yes |
| `test_*` | Never |

Format: Google-style, imperative ("Compute X", never "Computes" or "Execute X" or "Implement X behavior"). Omit `Args` if obvious from name+type. Omit `Returns` for `-> None`. Omit `Raises` if none. Never repeat type info from the signature.

## Type annotations

- All params and returns annotated (including `-> None`).
- Use `X | None`, never `Optional[X]`. Remove unused `Optional`/`Union` imports.
- Annotate module variables only when type is non-obvious.

## Banned patterns

- `except Exception:` in new code (top-level thread/process safety nets may, with `# safety-net: <reason>` comment).
- `print()` for diagnostics — use `log_event()`.
- Docstrings starting with "Execute", "Implement", or restating types.
- Source files >3,000 lines — decompose.

## Editing rhythm

Read target + immediate collaborators → apply → verify hook gate passes.
