---
type: review
scope: dashboard-refactor
status: snapshot
review_date: 2026-04-02
updated: 2026-04-05
tags: [ui, dashboard, refactor, quality]
---

# Dashboard Mixin Maintainability Refactor Report (2026-04-02)

Related:

- [Reference Home](../../00_home/opt-local-brain-home.md)
- [Codebase Quality Review (2026-03-22)](../codebase-quality/codebase-quality-review-2026-03-22.md)
- [Modularization Program](../../20_programs/modularization/program.md)

## Baseline Evidence Used

- `data/plots/architecture/architecture_report.md`
- `data/plots/architecture/nodes.csv`
- `docs/reference/30_reviews/codebase-quality/codebase-quality-review-2026-03-22.md`

The quality review recommended splitting large dashboard mixins, instrumenting exception paths, and introducing typed config/persistence layers.

## Function Hotspot Ranking (Before)

Ranking generated from AST branch-based function complexity (before refactor), scoped to dashboard mixins:

1. `persistence._apply_setup_recipe` complexity 95, LOC 285
2. `plotting._sync_optimization_evolution_plot_series` complexity 91, LOC 301
3. `optimization._run_optimization_worker` complexity 69, LOC 616
4. `optimization._set_optimization_param` complexity 69, LOC 395
5. `controls._update_tip_sensor_overrides` complexity 53, LOC 151
6. `plotting._update_debug_panel` complexity 44, LOC 183

## Refactor Phases (PR-Ready Split)

### Phase 1: Characterization Safeguards

Added characterization tests before heavy rewiring:

- `src/tests/test_dashboard_mixin_characterization.py`

Added helper-focused unit tests:

- `src/tests/test_dashboard_helpers.py`

### Phase 2: Extract Typed Helper Modules

Created pure-ish helper modules with type hints + docstrings:

- `src/robot_grasp/ui/dashboard/helpers/normalization.py`
- `src/robot_grasp/ui/dashboard/helpers/mapping.py`
- `src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py`
- `src/robot_grasp/ui/dashboard/helpers/bounds.py`
- `src/robot_grasp/ui/dashboard/helpers/layout_geometry.py`

### Phase 3: Rewire High-Risk Mixins

- `controls.py`
  - moved normalization/canonicalization and sensor sync mapping logic to helpers
  - moved position bound inference to helper
  - added fallback noise-component resolver for lightweight states/tests
- `persistence.py`
  - replaced payload construction with typed helper builders
  - replaced recipe piece parsing and noise/scenario/sensor normalization with helpers
  - added structured warning when invalid recipe payload is encountered
- `plotting.py`
  - moved plot-slot normalization to helper
  - moved optimization evolution label translation to helper
  - instrumented guarded DPG parent-query path with structured debug logging
- `optimization.py`
  - reduced `_set_optimization_param` complexity via shared range/int/float normalization helpers
  - removed broad exception swallowing in range branch
- `layout.py`
  - extracted responsive geometry calculation into typed helper
  - replaced silent broad catches in touched viewport/rect-size paths with structured debug logging

## Compatibility and Behavior Preservation

- DPG tags and callback entrypoints were preserved.
- Setup recipe payload schema compatibility preserved:
  - schema v1 full payload unchanged
  - schema v2 compact autosave unchanged
  - legacy sensor noise fields still mapped for backward compatibility
- Shared-state lock usage and reset/event semantics were not changed.

## Before/After Metrics

Per-file metrics are computed by comparing current working tree against `HEAD` using AST-based counts.

| File | LOC Before | LOC After | Method Count Before | Method Count After | Complexity Sum Before | Complexity Sum After | Max Function Complexity Before | Max Function Complexity After |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `src/robot_grasp/ui/dashboard/interaction/controls.py` | 1762 | 1783 | 67 | 68 | 440 | 419 | 53 | 53 |
| `src/robot_grasp/ui/dashboard/analysis/optimization.py` | 3610 | 3615 | 83 | 83 | 907 | 899 | 69 | 69 |
| `src/robot_grasp/ui/dashboard/interaction/layout.py` | 1546 | 1555 | 9 | 9 | 80 | 80 | 35 | 35 |
| `src/robot_grasp/ui/dashboard/analysis/persistence.py` | 663 | 527 | 20 | 20 | 200 | 133 | 95 | 42 |
| `src/robot_grasp/ui/dashboard/analysis/plotting.py` | 1312 | 1239 | 51 | 47 | 423 | 394 | 91 | 82 |
| `src/robot_grasp/ui/dashboard/manager.py` | 141 | 141 | 2 | 2 | 30 | 30 | 20 | 20 |

Selected hotspot function deltas:

- `persistence._build_setup_recipe_payload`: complexity `16 -> 2`, LOC `88 -> 12`
- `persistence._apply_setup_recipe`: complexity `95 -> 42`, LOC `285 -> 210`
- `plotting._normalized_plot_slot_assignments`: complexity `9 -> 2`, LOC `24 -> 10`
- `plotting._sync_optimization_evolution_plot_series`: complexity `91 -> 82`, LOC `301 -> 231`
- `controls._normalize_callback_value`: complexity `35 -> 31`, LOC `141 -> 148`
- `optimization._set_optimization_param`: complexity `69 -> 61`, LOC `395 -> 395`

## Architecture Re-Run Snapshot

Architecture graph analysis re-run output:

- command: `python run/architecture/analyze_codebase_graph.py`
- artifacts: `.artifacts/architecture/`

Summary trend:

- modules analyzed: `66 -> 72`
- inter-community edges: `87 -> 76` (lower cross-community coupling)
- modularity: `0.477 -> 0.484` (improved decomposition)

New helper modules appear as low-hotspot utility nodes (from `.artifacts/architecture/nodes.csv`):

- `robot_grasp.ui.dashboard.helpers.normalization` hotspot score `0.070588`
- `robot_grasp.ui.dashboard.helpers.mapping` hotspot score `0.023529`
- `robot_grasp.ui.dashboard.helpers.layout_geometry` hotspot score `0.011765`
- `robot_grasp.ui.dashboard.helpers.bounds` hotspot score `0.084538`
- `robot_grasp.ui.dashboard.helpers.persistence_payloads` hotspot score `0.123519`

## Validation

- full test suite: `259 passed`
- command: `python -m pytest -q src/tests`
