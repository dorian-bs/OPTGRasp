---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, pareto, multi-objective, cost]
depends-on: []
---

# Prompt 3 -- Pareto Front for Cost vs. Control Error

> **Read first:** `shared-context.md`, audit section 1.3 row 7,
> `src/robot_grasp/optimization/core/fitness.py` (`compute_fitness_score`),
> and the result-payload writer in
> `src/robot_grasp/ui/runtime/shared/persistence.py`.

## Objective

Track a non-dominated archive of evaluated candidates along the
(manufacturing_cost, mean_abs_error) plane and surface it in the result
payload. The scalar penalty stays as the optimisation driver; the archive
is purely observational so the user can pick a candidate from the Pareto
front instead of the scalar-best.

## Spec

1. **Archive data structure.** A list of dicts:
   ```python
   {"candidate": {...}, "metrics": {...}, "fitness": float,
    "cost_usd": float, "mean_abs_error": float}
   ```
   Insertion logic: a new entry dominates an existing entry iff it has
   `<=` cost AND `<=` error AND at least one strict `<`. Drop dominated
   entries; reject the new one if it is dominated by any existing entry.
2. **Plumbing.** Add an `OptimizationParetoArchive` in
   `src/robot_grasp/optimization/core/pareto.py` (new file, <200 lines).
   The orchestrator inserts after every successful evaluation.
3. **Persistence.** Extend the saved result payload with a
   `pareto_archive` field listing up to N=100 frontier points (sorted by
   cost ascending). Validate via the existing schema layer in
   `persistence.py` -- add a small schema entry.
4. **UI surface (light touch).** A new read-only table tag
   `ui_opt_pareto_table` in the analysis tab listing cost / error / a
   "load this candidate" button that pushes the candidate dict into the
   manual setup. No live plot in this prompt.
5. **No behavioural change.** Default fitness driver remains the scalar.

## Files

- `src/robot_grasp/optimization/core/pareto.py` (new).
- `src/robot_grasp/ui/dashboard/analysis/orchestration.py` -- archive
  insertion call after each evaluation.
- `src/robot_grasp/ui/runtime/shared/persistence.py` -- payload schema.
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` -- table render.
- `src/robot_grasp/ui/dashboard/interaction/layout.py` -- table widget.

## Tests

- `src/tests/test_pareto_archive.py`:
  - Domination logic correctness on synthetic 2D points.
  - Archive bounded to N entries, evicting strictly-dominated only.
  - Archive insert is O(n); flag if it becomes O(n^2) on 1000 entries.
  - Round-trip through the persistence payload preserves the archive.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_pareto_archive.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or pareto or persistence" -q
```

## Out of scope

- True multi-objective optimisation drivers (NSGA-II, MOEA/D).
- Hypervolume metric.
- Live Pareto plot in the dashboard.
