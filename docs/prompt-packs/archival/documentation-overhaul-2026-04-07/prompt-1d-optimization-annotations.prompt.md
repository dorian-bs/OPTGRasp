---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, optimization, docstrings, type-annotations]
decision: 1D
---

# Prompt 1D — Optimization Annotations

## Prompt Text

You are executing documentation overhaul batch 1D.

Prerequisite: None (Phase 1 — can run immediately).

Objective:
- Bring all 10 files in `optimization/` to full documentation compliance.
- Replace ~16 "Execute X" placeholder docstrings with meaningful descriptions.
- Add type annotations to all function signatures (5 files currently have zero annotations).

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/optimization.md` for domain context (CMA-ES, fitness, variables).

Primary scope:
- `src/robot_grasp/optimization/__init__.py` (VERIFY)
- `src/robot_grasp/optimization/fitness_accumulator.py` (MODIFY — add `__init__` docstring, add all type annotations)
- `src/robot_grasp/optimization/headless_runner.py` (MAJOR MODIFY — add type annotations to all functions)
- `src/robot_grasp/optimization/core/__init__.py` (VERIFY)
- `src/robot_grasp/optimization/core/evolution.py` (MAJOR MODIFY — replace 11 placeholder docstrings, add all type annotations)
- `src/robot_grasp/optimization/core/defaults.py` (MODIFY — add type annotations to 5 functions)
- `src/robot_grasp/optimization/core/engine.py` (MINOR MODIFY — already good, verify)
- `src/robot_grasp/optimization/core/fitness.py` (VERIFY — already excellent)
- `src/robot_grasp/optimization/variables/__init__.py` (VERIFY)
- `src/robot_grasp/optimization/variables/registry.py` (MAJOR MODIFY — replace 5 placeholder docstrings, add type annotations)

## Detailed Task List

### optimization/core/evolution.py — HIGHEST PRIORITY
This is the single worst-documented file in the codebase. All 11 public function
docstrings are "Execute X" placeholders. Zero type annotations. 308 lines of
mathematically dense CMA-ES, normalization, and clipping code.

Replace all 11 placeholders with meaningful docstrings:

| Function | Current | Expected |
|----------|---------|----------|
| `clip_range` | "Execute clip range." | "Clip value to [low, high] bounds" |
| `sample_uniform` | "Execute sample uniform." | "Sample a uniform random value within gene bounds" |
| `normalize_to_unit` | "Execute normalize to unit." | "Normalize value from gene bounds to [0, 1] unit interval" |
| `candidate_category_value` | "Execute candidate category value." | "Extract category gene value from a candidate dict" |
| `build_optimization_evolution_spec` | "Build optimization..." | "Build the evolution spec mapping gene keys to bounds and types" |
| `record_optimization_individual_evolution` | "Execute record..." | "Record one individual's fitness into the evolution history" |
| `clip_candidate` | "Execute clip candidate." | "Clip all continuous genes in a candidate to their bounds" |
| `continuous_gene_specs` | "Execute continuous gene specs." | "Return the subset of gene specs that are continuous-valued" |
| `candidate_to_vector` | "Execute candidate to vector." | "Convert a candidate dict to a flat numpy vector for CMA-ES" |
| `vector_to_candidate` | "Execute vector to candidate." | "Convert a flat CMA-ES vector back to a candidate dict" |
| `psd_covariance` | "Execute psd covariance." | "Project covariance matrix to nearest positive semi-definite matrix" |

Add full type annotations to all 11 functions. Read each function's body to determine
correct parameter and return types.

### optimization/variables/registry.py
1. Replace `ControllerGeneSpec` docstring: "Implement ControllerGeneSpec behavior." →
   "Specification for a single optimizable controller gene with bounds and type".
2. Replace 4 function placeholder docstrings with meaningful descriptions.
3. Add type annotations to all functions.

### optimization/fitness_accumulator.py
1. Add `__init__` docstring documenting the `warmup_sim_time` parameter.
2. Add type annotations to all methods: `__init__`, `record_step`, `summary`.
3. Consider annotating `__slots__` attributes with a class-level type stub.

### optimization/headless_runner.py
1. Add type annotations to all 7 functions (currently zero annotations).
2. Add docstrings to 3 private helpers: `_sanitize_result_suffix`, `_wait_for_reset_cycle`, `_write_progress_file`.

### optimization/core/defaults.py
1. Add type annotations to all 5 canonicalization functions.
2. Add return types (likely `-> str` or `-> dict[str, ...]`).

## Validation

```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q
```

Note: 4 pre-existing failures in `test_optimization_fitness_components.py` are expected.

## Deliverables

1. 10 files with full compliance.
2. ~16 placeholder docstrings replaced.
3. All functions in all 10 files fully type-annotated.
4. `evolution.py` transformed from worst-documented to fully documented.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.
