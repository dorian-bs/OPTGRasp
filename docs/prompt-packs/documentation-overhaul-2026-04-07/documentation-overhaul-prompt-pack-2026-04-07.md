---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [documentation, docstrings, type-annotations, conventions, overhaul]
scope: source-documentation
---

# Documentation Overhaul — Prompt Pack 2026-04-07

## Goal

Replace the inconsistent, partially auto-generated documentation across the entire
`src/robot_grasp/` codebase with a single, unified annotation standard. Every public
and protected symbol gets a meaningful docstring. Every function signature gets full
type annotations. Module docstrings get refreshed with file-specific content. Auto-generated
"Execute X" placeholders are eliminated.

**Product intent**: Transform the codebase from ~60% meaningful docstring coverage and ~45%
type annotation coverage into a fully annotated codebase where every symbol's purpose,
contract, and types are immediately discoverable — enabling faster onboarding, safer
refactoring, and better IDE support.

## Full Audit Report

### 1. Codebase Scope

| Metric | Count |
|--------|-------|
| Source files (`src/robot_grasp/`) | 88 |
| Total source lines | ~30,279 |
| Test files (`src/tests/`) | 46 |
| Run scripts (`run/`) | 19 |
| Packages (subdirectories) | 15 |

### 2. What Works (Keep As-Is)

- **Module docstring presence**: 86/88 source files have module-level docstrings (98%).
- **Three-section compliance**: 84/88 files include "Role in runtime architecture:", "Key collaborators:", "Invariants and safety constraints:" (95%).
- **Zero TODO/FIXME/HACK/XXX**: No stale markers anywhere in the source tree.
- **Protocol files**: `ui/dashboard/protocols.py` and `ui/runtime/physics/protocols.py` are exemplary — full attribute annotations, categorized documentation.
- **Best-in-class files**: `config/runtime_logging.py`, `robotics/control/base.py`, `robotics/robots/profiles.py`, `optimization/core/engine.py`, `optimization/core/fitness.py` — all have complete docstrings, full type annotations, meaningful inline comments.
- **Helper modules**: All 6 `dashboard/helpers/` modules have full docstrings and type annotations.

### 3. Critical Documentation Deficiencies

#### 3.1 — "Execute X" / "Implement X behavior" Placeholder Docstrings

**Count**: ~50+ instances across the codebase.

| File | Placeholder Count | Example |
|------|:-:|---------|
| `optimization/core/evolution.py` | 11 | `"Execute clip range."`, `"Execute sample uniform."` |
| `optimization/variables/registry.py` | 5 | `"Execute controller gene items."` |
| `robotics/sensing/models.py` | 12 | `"Execute read."`, `"Execute infer force."` (3 classes × 4 methods) |
| `robotics/sensing/presets.py` | 3 | `"Execute sensor preset for model."` |
| `robotics/sensing/factory.py` | 4 | `"Execute infer sensor family."` |
| `robotics/sensing/utils.py` | 2 | `"Execute list sensor model options."` |
| Dashboard mixins (7 files) | 8+ | `"Implement UIOptimizationMixin behavior."`, `"Execute build."` |
| Physics mixins (6 files) | 6+ | `"Implement PhysicsThreadBootstrapMixin behavior."` |

**Severity**: HIGH — these docstrings are worse than absent because they occupy the slot
where meaningful documentation should be, giving a false sense of completeness.

#### 3.2 — Dashboard Mixin Documentation Desert

| File | Lines | Methods | Methods with Docstrings | Coverage |
|------|------:|--------:|:---:|:---:|
| `dashboard/analysis/optimization.py` | 4,152 | ~106 | ~12 | 11% |
| `dashboard/interaction/controls.py` | 1,802 | ~67 | 0 | 0% |
| `dashboard/analysis/plotting.py` | 1,696 | many | <5 | <5% |
| `dashboard/interaction/layout.py` | 1,762 | ~9 | 1 | 11% |
| `dashboard/interaction/runtime.py` | 916 | many | few | <15% |
| `dashboard/analysis/persistence.py` | 539 | many | few | <15% |
| `dashboard/interaction/camera.py` | 180 | several | 0 | 0% |

Combined: **~11,000 lines, ~250+ methods, <5% docstring coverage, 0% type annotation coverage.**

#### 3.3 — Type Annotation Gaps

Files with **zero** type annotations on any function:
- `optimization/core/evolution.py` (308 lines)
- `optimization/headless_runner.py` (297 lines)
- `optimization/fitness_accumulator.py` (46 lines)
- `optimization/core/defaults.py` (139 lines)
- `optimization/variables/registry.py` (106 lines)
- `robotics/sensing/utils.py` (142 lines)
- `robotics/sensing/geometry.py` (108 lines)
- All 7 dashboard mixin files (~11,000 lines combined)
- All 6 physics mixin files (~3,000 lines combined)

Files with **partial** annotation coverage (some functions typed, others not):
- `config/xml/parser.py` (5 of 8 functions unannotated)
- `config/scenarios/runtime.py` (missing `-> None` on `configure()`)
- `config/xml/builder.py` (missing return type on `_iter_target_object_geoms`)
- `robotics/control/force_intent.py` (6+ public methods missing return types)
- `robotics/control/mpc.py` (several private helpers untyped)
- `robotics/sensing/models.py` (`read()`, `infer_force()` missing return types)
- `simulator/pinch_task.py` (public API untyped, private helpers typed)

#### 3.4 — Module Docstring Quality Issues

- **Boilerplate "Role in runtime architecture"**: ~8 files share the identical generic text "Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths" instead of file-specific descriptions.
- **Inaccurate Key collaborators**: `config/scenarios/models.py` lists `ROOT_DIR` and `log_event` as collaborators but imports neither.
- **Two `__init__.py` files non-compliant**: `dashboard/analysis/__init__.py` and `dashboard/interaction/__init__.py` have one-line docstrings missing the three required sections.

#### 3.5 — Type Annotation Style Inconsistency

Two styles coexist:
- Modern: `X | None` (used in `runtime_logging.py`, `xml_injection.py`, newer files)
- Legacy: `Optional[X]` (used in `scenarios/models.py`, `scenarios/runtime.py`, older files)

#### 3.6 — Test File Documentation

- 46 test files, of which ~10 have module-level docstrings describing their scope.
- Test functions almost never have docstrings.
- Test files are exempt from the three-section module docstring per CLAUDE.md, but would benefit from at minimum a one-line module docstring stating what subsystem they cover.

### 4. Proposed New Conventions

The following conventions supersede the current ad-hoc patterns. See shared-context.md
for the complete specification.

#### 4.1 — Module Docstring Standard (Revised)

Every non-`__init__` source file must have a module docstring with exactly three sections.
Content must be **file-specific** — no copy-pasted boilerplate. `__init__.py` files should
have at minimum a one-sentence purpose statement; the three-section format is recommended
but not required.

#### 4.2 — Class Docstring Standard (NEW)

Every class must have a docstring starting with a one-line imperative summary
(not "Implement X behavior"), followed by:
- **Purpose**: What the class represents or does (1-2 sentences).
- **Lifecycle**: When instances are created/destroyed (if relevant).
- **Thread safety**: Whether the class is thread-safe and under what conditions.

Dataclasses and NamedTuples get a one-line summary only (fields are self-documenting).

#### 4.3 — Function/Method Docstring Standard (Revised)

Every public and protected function/method must have a meaningful docstring.
Private (`_single_underscore`) functions need docstrings only when > 15 lines or
contain non-obvious logic.

Format (Google-style, adapted):
```python
def function_name(param: Type) -> ReturnType:
    """One-line imperative summary (no period).

    Extended description if needed (1-2 sentences max).

    Args:
        param: Description. No type in docstring (types live in signature).

    Returns:
        Description of return value. Omit section for -> None.

    Raises:
        ValueError: When X happens. Only document explicitly raised exceptions.
    """
```

Rules:
- One-line summary is imperative mood: "Compute X", "Return Y", "Build Z" — never
  "Computes", "Returns", "Executes", or "Implement X behavior".
- Omit Args section when all parameters are obvious from name + type hint.
- Omit Returns section for `-> None`.
- Never duplicate type information in the docstring — types live in the signature.

#### 4.4 — Type Annotation Standard (NEW)

Every function/method signature must have:
- All parameters annotated (except `self`/`cls`)
- Return type annotated (including `-> None`)

Style: Use modern union syntax `X | None` everywhere (Python 3.10+). Add
`from __future__ import annotations` to files that don't already have it only if
needed for forward references.

Module-level constants: Annotate when the type is not obvious from the assignment
(e.g., `_XML_CACHE: dict[str, str] = {}`), skip when obvious (e.g., `MAX_SIZE = 128`).

#### 4.5 — Inline Comment Standard (Preserved)

No change to current practice — the codebase has generally good inline comments.
The only directive: when adding type annotations and docstrings, do not remove
existing valuable inline comments.

#### 4.6 — Test File Standard (NEW)

- Every test file gets a one-line module docstring: `"""Tests for <module path>."""`
- Test functions do NOT need docstrings (the test name is the documentation).
- Parametrize marks should have IDs that serve as documentation.

## Execution Order

```
Phase 1 (parallel):
  ├── 1A: config/ + simulator/ module docstrings, docstrings, type annotations
  ├── 1B: robotics/control/ + robotics/robots/ docstrings and type annotations
  ├── 1C: robotics/sensing/ docstrings and type annotations
  └── 1D: optimization/ docstrings and type annotations

Phase 2 (parallel, depends on Phase 1):
  ├── 2A: ui/dashboard/analysis/ mixin docstrings and type annotations
  ├── 2B: ui/dashboard/interaction/ mixin docstrings and type annotations
  └── 2C: ui/runtime/ + ui/dashboard/helpers/ + manager docstrings and type annotations

Phase 3 (parallel, depends on Phase 2):
  ├── 3A: test files + run scripts module docstrings
  └── 3B: cross-codebase consistency sweep (style, stale refs, __init__.py compliance)

Phase 4 (sequential, depends on Phase 3):
  └── 4A: final validation + CLAUDE.md convention update
```

| Order | Prompt | Parallel Group | Title | Key Deliverable |
|:---:|--------|:---:|-------|-----------------|
| 1 | [prompt-1a](prompt-1a-config-simulator-annotations.prompt.md) | A | Config + Simulator annotations | 13 files fully annotated |
| 1 | [prompt-1b](prompt-1b-control-robots-annotations.prompt.md) | A | Control + Robots annotations | 14 files fully annotated |
| 1 | [prompt-1c](prompt-1c-sensing-annotations.prompt.md) | A | Sensing annotations | 12 files fully annotated |
| 1 | [prompt-1d](prompt-1d-optimization-annotations.prompt.md) | A | Optimization annotations | 10 files fully annotated |
| 2 | [prompt-2a](prompt-2a-dashboard-analysis-annotations.prompt.md) | B | Dashboard analysis mixin annotations | 3 large mixin files annotated |
| 2 | [prompt-2b](prompt-2b-dashboard-interaction-annotations.prompt.md) | B | Dashboard interaction mixin annotations | 4 mixin files annotated |
| 2 | [prompt-2c](prompt-2c-ui-runtime-annotations.prompt.md) | B | UI runtime + helpers annotations | 18 files annotated |
| 3 | [prompt-3a](prompt-3a-test-run-module-docstrings.prompt.md) | C | Test + run script docstrings | 65 files get module docstrings |
| 3 | [prompt-3b](prompt-3b-consistency-sweep.prompt.md) | C | Cross-codebase consistency sweep | Style unified, stale refs fixed |
| 4 | [prompt-4a](prompt-4a-final-validation.prompt.md) | D | Final validation + convention update | Full test suite green, CLAUDE.md updated |

## Optimal Agent Execution Plan

```bash
# Phase 1 — four parallel agents
claude --prompt prompt-1a-config-simulator-annotations.prompt.md &
claude --prompt prompt-1b-control-robots-annotations.prompt.md &
claude --prompt prompt-1c-sensing-annotations.prompt.md &
claude --prompt prompt-1d-optimization-annotations.prompt.md &
wait

# Phase 2 — three parallel agents
claude --prompt prompt-2a-dashboard-analysis-annotations.prompt.md &
claude --prompt prompt-2b-dashboard-interaction-annotations.prompt.md &
claude --prompt prompt-2c-ui-runtime-annotations.prompt.md &
wait

# Phase 3 — two parallel agents
claude --prompt prompt-3a-test-run-module-docstrings.prompt.md &
claude --prompt prompt-3b-consistency-sweep.prompt.md &
wait

# Phase 4 — single agent
claude --prompt prompt-4a-final-validation.prompt.md
```

## Shared Context

See [shared-context.md](shared-context.md) for the complete documentation convention
specification that all prompts reference.

## Key Modules Touched

| Module | Files | Change Type |
|--------|:---:|-------------|
| `config/` | 10 | MODIFY — add/fix docstrings, type annotations |
| `robotics/control/` | 8 | MODIFY — fix return types, add missing docstrings |
| `robotics/sensing/` | 12 | MAJOR MODIFY — replace ~35 placeholder docstrings, add type annotations |
| `robotics/robots/` | 4 | MINOR MODIFY — small annotation gaps |
| `simulator/` | 3 | MODIFY — complete `__init__` docstring, add type annotations |
| `optimization/` | 10 | MAJOR MODIFY — replace ~16 placeholders, add all type annotations |
| `ui/dashboard/analysis/` | 4 | MAJOR MODIFY — add docstrings to ~250 methods |
| `ui/dashboard/interaction/` | 5 | MAJOR MODIFY — add docstrings to ~100+ methods |
| `ui/dashboard/helpers/` | 6 | MINOR MODIFY — small gaps only |
| `ui/runtime/` | 14 | MODERATE MODIFY — mixin docstrings, type annotations |
| `tests/` | 46 | MINOR MODIFY — add module docstrings only |
| `run/` | 19 | MINOR MODIFY — add module docstrings only |

## Dependencies

No new external dependencies required. All changes are documentation-only (docstrings,
type annotations, inline comments). No behavioral changes.

## Intentional Behavior Changes

None. This is a pure documentation overhaul. No logic, imports, or runtime behavior
is modified. The only structural change is adding `from __future__ import annotations`
to files that use forward references.

## Validation Strategy

After each prompt, run the relevant test subset. After the final prompt:

```bash
# Full test suite — must pass with same results as before
python -m pytest src/tests -q

# Type check (informational, not blocking)
# pyright or mypy can be run for coverage metrics but is not gating
```

**Pre-existing failures**: 4 known failures in `test_optimization_fitness_components.py`
are unrelated to this work and should remain unchanged.

## Success Criteria

1. Every source file in `src/robot_grasp/` has a module docstring with three file-specific sections
2. Zero "Execute X" or "Implement X behavior" placeholder docstrings remain
3. Every public/protected function/method has a meaningful docstring
4. Every function/method signature has full type annotations (params + return)
5. Modern `X | None` syntax used consistently (no `Optional[X]`)
6. All `__init__.py` files have at minimum a one-sentence purpose docstring
7. All test files have a module docstring identifying their scope
8. Full test suite passes with same results as before the overhaul
9. CLAUDE.md Python Conventions section updated with the new standard
