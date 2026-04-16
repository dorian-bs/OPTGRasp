---
type: shared-context
status: active
updated: 2026-04-07
tags: [documentation, docstrings, type-annotations, conventions, shared]
---

# Shared Context — Documentation Overhaul

Every prompt in this pack MUST read this file first.

## Mandatory Pre-reads

Before making any changes, read these files:
1. `CLAUDE.md` — project invariants and behavioral directives
2. This file — complete documentation convention specification

## Golden Rule

**Documentation changes only.** Do not modify any runtime logic, control flow,
imports (except `from __future__ import annotations` where needed), or test assertions.
If you discover a bug while documenting, note it in your checkpoint summary but
do not fix it.

## Documentation Convention Specification

### A. Module Docstrings

Every non-`__init__` source file must start with a module docstring containing
exactly three sections with these exact headings:

```python
"""One-line module purpose summary.

Role in runtime architecture:
    Describe what this module does in the context of the running system.
    Be specific to THIS file — no boilerplate shared across files.

Key collaborators:
    List the actual imports/consumers this module interacts with.
    Only list symbols that are truly imported or consumed. Verify accuracy.

Invariants and safety constraints:
    List constraints specific to this module's domain.
    Reference concrete failure modes, not generic platitudes.
"""
```

Rules:
- The one-line summary before the sections is new (previously absent in many files).
- Content must be **file-specific**. Do not copy the same text across files.
- "Key collaborators" must be **accurate** — only list symbols actually imported or used.
- When refreshing an existing module docstring, keep any accurate content and only
  fix inaccuracies, add the one-line summary, and replace boilerplate sections.

For `__init__.py` files:
- Must have at minimum a one-sentence docstring stating the package purpose.
- The three-section format is recommended for non-trivial `__init__.py` files
  (those with re-exports or logic), but not required for empty ones.

### B. Class Docstrings

Every class gets a docstring. Format depends on class type:

**Regular classes (including mixins)**:
```python
class MyClass:
    """One-line imperative summary of what this class represents.

    Extended description (1-2 sentences) covering purpose and lifecycle.
    For mixins: state which host class this mixin is composed into.

    Thread safety:
        State thread-safety guarantees if the class touches shared state.
        Omit this section for pure-logic classes with no shared state.
    """
```

**Dataclasses / NamedTuples**:
```python
@dataclass
class Config:
    """One-line summary of what this data structure represents."""
    field_a: str
    field_b: int
```

Rules:
- One-line summary is imperative mood: "Track X", "Store Y", "Provide Z".
- NEVER use "Implement X behavior" — this is the #1 pattern being eliminated.
- For mixin classes: state the host they compose into and what subsystem they own.

### C. Function/Method Docstrings

**Who needs a docstring**:
- All public functions/methods: REQUIRED
- All protected methods (`_single_underscore`): REQUIRED
- Private methods: REQUIRED only when > 15 lines or contain non-obvious logic
- Dunder methods (`__init__`, `__repr__`, etc.): `__init__` REQUIRED if it has > 2 parameters; other dunders optional

**Format** (Google-style):
```python
def compute_force(measurement: float, dt: float) -> float:
    """Compute the corrective force output from a sensor measurement.

    Args:
        measurement: Raw force reading in Newtons.
        dt: Time delta since last sample in seconds.

    Returns:
        Bounded force command in Newtons, clamped to [0, max_force].

    Raises:
        ValueError: If dt is non-positive.
    """
```

Rules:
- One-line summary is **imperative mood**: "Compute X", "Return Y", "Build Z",
  "Parse X from Y". Never "Computes", "Returns", "Executes", "Execute X".
- Omit `Args` when all parameters are obvious from name + type hint.
  Example: `def clear_cache() -> None:` needs no Args.
- Omit `Returns` for `-> None` functions.
- Omit `Raises` when no exceptions are explicitly raised.
- Never duplicate type information in the docstring — types live in the signature.
- For methods that override a base class: a one-liner suffices if the base docstring
  is comprehensive. State what this override changes, not the full contract.

**Calibrating docstring depth to method complexity:**

| Method size | Docstring depth |
|-------------|-----------------|
| 1-5 lines, obvious | One-line summary only |
| 6-20 lines | Summary + Args if non-obvious |
| 20+ lines or complex algorithm | Summary + Args + Returns + inline comments |
| DPG callback (widget wiring) | Summary stating which widget/event triggers it |

### D. Type Annotations

**Function signatures**: Every parameter (except `self`/`cls`) and return type annotated.

```python
# CORRECT
def build_xml(path: str, sensors: Iterable[str]) -> str: ...
def reset(self) -> None: ...
def configure(self, *, scenario_id: str, nu: int) -> None: ...

# WRONG — missing return type
def build_xml(path: str, sensors: Iterable[str]): ...
# WRONG — missing param types
def reset(self): ...
```

**Style**: Use modern union syntax everywhere:
```python
# CORRECT
x: float | None = None
result: str | int

# WRONG — legacy style
x: Optional[float] = None
result: Union[str, int]
```

When converting `Optional[X]` to `X | None`, also remove the `Optional` import
if it becomes unused. Similarly remove `Union` imports.

**Module-level variables**: Annotate when the type is not obvious from assignment:
```python
# Annotate — type not obvious
_cache: dict[str, ET.Element] = {}
_RESERVED: frozenset[str] = frozenset({"a", "b"})

# Skip — type is obvious
MAX_SIZE = 128
DEFAULT_NAME = "untitled"
```

**`from __future__ import annotations`**: Only add to files that need it for
forward references. Do not add it globally — it changes runtime behavior of
annotations and can break code that introspects them.

### E. Inline Comments

- Do NOT add or remove inline comments as part of this overhaul unless a comment
  is factually stale/wrong after your docstring additions.
- Do NOT add section divider comments (`# --- Section ---`) unless the file
  has > 200 lines and no existing organizational structure.
- Preserve all existing physics/domain comments — they are high-value.

### F. Test Files

- Add a one-line module docstring to every test file:
  ```python
  """Tests for robot_grasp.config.xml.builder."""
  ```
- Do NOT add docstrings to individual test functions.
- Do NOT add type annotations to test functions.
- Do NOT modify test assertions or logic.

### G. Run Scripts

- Add a module docstring with a one-line summary and "Usage:" section:
  ```python
  """Profile unified architecture performance.

  Usage:
      python run/architecture/profilers/profile_unified.py [--flag]
  """
  ```
- Do NOT modify script logic.

## Anti-patterns to Avoid

| Anti-pattern | Correct Alternative |
|-------------|-------------------|
| `"""Execute read."""` | `"""Read raw sensor data and return processed force estimate."""` |
| `"""Implement UIControlsMixin behavior."""` | `"""Manage dashboard control widget callbacks and state synchronization."""` |
| `"""Execute clip range."""` | `"""Clip value to [low, high] bounds."""` |
| Copying collaborators from another file | Verify actual imports before listing |
| Adding `Optional[X]` | Use `X \| None` |
| Docstring repeats type: `param (str): The name` | `param: The name` (type is in signature) |
| `"""This function does X."""` | `"""Do X."""` (imperative, no "This function") |
| Adding Args for `def clear() -> None` | Skip Args — no parameters |

## Validation Commands

After completing each prompt, run the relevant test subset to ensure no regressions:

```bash
# Full suite (run after Phase 3+)
python -m pytest src/tests -q

# Quick smoke test (run after any Phase 1/2 prompt)
python -m pytest src/tests -x -q --timeout=30
```

**Pre-existing failures**: 4 known failures in `test_optimization_fitness_components.py`.
These must remain unchanged — do not fix or modify them.

## Checkpoint Summary Format

After completing your prompt, produce a summary with:
1. **Files modified**: List with line-count deltas
2. **Placeholders replaced**: Count of "Execute X" / "Implement X behavior" docstrings replaced
3. **Type annotations added**: Count of function signatures that gained annotations
4. **Module docstrings refreshed**: Count of module docstrings rewritten or augmented
5. **Test results**: Output of validation command
6. **Bugs noticed** (do not fix): List any bugs discovered while reading code
7. **Deviations from plan**: Any files skipped or changes deferred
