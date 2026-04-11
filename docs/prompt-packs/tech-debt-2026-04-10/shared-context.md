---
type: prompt-pack-context
status: active
updated: 2026-04-10
tags: [tech-debt, refactor, governance, thread-safety, decomposition]
---

# Tech Debt Prompt Pack -- Shared Context

## Purpose

This shared context provides the complete technical debt inventory for the
manipulator-sensor-optimization project, prioritized by severity and grouped by
module. All prompts in this pack must read this file before starting.

## Gap Inventory

The audit identified **62 concrete issues** across 7 major areas. The table
below summarizes the top-level gaps; per-prompt sections detail the specific
items.

> **Note**: GPU/JAX parity issues are known but **excluded from this pack** —
> they will be addressed in a dedicated pass when the user explicitly requests it.
> Do not modify any files under `optimization/gpu/`.

| # | Gap | Severity | Affected Modules | Prompt |
|---|-----|----------|------------------|--------|
| G1 | SharedState god object (1943 lines, ~120 attrs, 8 domains) | Critical | `ui/runtime/shared/state.py` | 1 |
| G2 | SharedState thread-safety: lockless writes, broad lock scopes | Critical | `ui/runtime/shared/state.py` | 1 |
| G3 | 18+ duplicated try/float/clamp validation blocks | High | `ui/runtime/shared/state.py` | 1 |
| G4 | 5-way constant indirection chain | High | `shared/constants.py`, `shared/defaults.py`, `control/defaults.py`, `optimization/defaults.py` | 1 |
| G5 | `orchestration.py` at 2988 lines (2.99x governance limit) | Critical | `ui/dashboard/analysis/orchestration.py` | 2 |
| G6 | `_run_optimization_worker` is 1193 lines with 12 responsibilities | Critical | `ui/dashboard/analysis/orchestration.py` | 2 |
| G7 | `_build_dashboard_window` is 1501 lines in a single method | Critical | `ui/dashboard/interaction/layout.py` | 2 |
| G8 | `controls.py` at 1898 lines (1.90x governance limit) | High | `ui/dashboard/interaction/controls.py` | 2 |
| G9 | Triple-duplicated scored-result processing | High | `ui/dashboard/analysis/orchestration.py` | 2 |
| G10 | 6x duplicated MPC/PID filter parameter switching | High | `controls.py`, `orchestration.py` | 2 |
| G11 | No top-level exception handler in `PhysicsThread.run()` | Critical | `ui/runtime/physics/thread.py` | 3 |
| G12 | SharedState `render_h/w` read without lock in hot path | Critical | `ui/runtime/physics/mixins/loop.py` | 3 |
| G13 | `_eval_sim_start` / `_eval_done_event` accessed without lock | Critical | `ui/runtime/physics/thread.py` | 3 |
| G14 | `_append_plot_and_debug` is 501 lines with two copy-pasted paths | High | `ui/runtime/physics/mixins/loop.py` | 3 |
| G15 | 14-element positional tuple return from `_compute_force_observation` | High | `ui/runtime/physics/mixins/sensor.py` | 3 |
| G16 | 30-50 lock acquisitions per tick (excessive contention) | High | `ui/runtime/physics/thread.py` | 3 |
| G17 | 5 bare `except Exception:` catches violating CLAUDE.md | Medium | Multiple physics mixins | 3 |
| G18 | No mixin attribute protocol; implicit ~90-attribute contract | Medium | All physics mixins | 3 |
| G19 | Dead code: `_sensor_noise_brown`, `adc_bounds`/`force_bounds` stubs | Medium | `thread.py`, `env.py` | 3 |
| G20 | `_wait_for_xml_selection` never checks `_stop_event` | Medium | `loop.py` | 3 |
| G21 | `np.mean` on potentially empty `force_errors` → silent NaN | Critical | `optimization/core/fitness.py` | 4 |
| G22 | `bool(material_cfg.get("enabled"...))` evaluated 26 times | High | `engine.py`, `evolution.py` | 4 |
| G23 | `cmaes_next_population` is 144 lines mixing 10+ concerns | High | `optimization/core/engine.py` | 4 |
| G24 | Gene vector/spec dimension mismatch silently truncated | High | `optimization/core/evolution.py` | 4 |
| G25 | Fitness weight sum can be zero → all candidates indistinguishable | Medium | `optimization/core/fitness.py` | 4 |
| G26 | GA and CMA mutation probabilities independently hardcoded | Medium | `optimization/core/engine.py` | 4 |
| G27 | Redundant `clip_candidate` calls (double-clipping) | Medium | `engine.py`, `evolution.py` | 4 |
| G28 | Per-individual lock acquisition bottleneck | Medium | `optimization/core/evolution.py` | 4 |
| G29 | 4 duplicated `_clip_*` methods across sensor families | High | `robotics/sensing/models.py` | 5 |
| G30 | 246-line if-elif factory chain; should be registry-based | High | `robotics/sensing/factory.py` | 5 |
| G31 | Fragile `SensorProcessorCache._make_key` (str coercion) | Medium | `robotics/sensing/factory.py` | 5 |
| G32 | Undocumented material interpolation magic numbers | Medium | `shared/defaults.py` | 5 |
| G33 | Compiled QP cache key omits `k0`/`k1` → stale solver reuse | Critical | `robotics/control/mpc.py` | 6 |
| G34 | `RobustGraspMPC.update()` is 185 lines mixing 10+ concerns | High | `robotics/control/mpc.py` | 6 |
| G35 | Bare `Exception` catches in `_init_compiled_qp` and `_rebuild_solver` | High | `robotics/control/mpc.py` | 6 |
| G36 | MPC `1e9` as infinity proxy (unsafe for QP solvers) | Medium | `robotics/control/mpc.py` | 6 |
| G37 | `_normalized_log_weight` fragile epsilon ladder | Medium | `robotics/control/mpc.py` | 6 |
| G38 | PinchTaskEnv at 950 lines with 6+ concerns, compat shims | High | `simulator/pinch_task.py` | 6 |

## Architectural Constraints (from CLAUDE.md)

The following invariants MUST be preserved by every prompt in this pack:

1. **No realism reduction** in sensing/control for speed gains
2. **Force-control outputs bounded** with explicit fallback behavior
3. **SharedState lock-safe** — all cross-thread mutations under `self.lock`
4. **Deterministic reset lifecycle** — scenario synchronization, env reset
5. **XML path/string loading** behavior stays consistent
6. **Layered imports**: `config → robotics → simulator → optimization → ui` (enforced by `test_layer_constraints.py`)
7. **File size limit**: no source file past 1000 lines
8. **Exception handling**: catch narrowest applicable types, never bare `Exception`
9. **Structured logging**: use `log_event()`, never `print()`
10. **Type annotations**: all parameters and return types annotated

## Dependency Order Between Prompts

```
prompt-1 (SharedState)
  ↓
prompt-2 (orchestration/UI) ←── depends on prompt-1 (SharedState sub-objects)
  ↓
prompt-3 (physics thread) ←── depends on prompt-1 (snapshot pattern)
  ↓
prompt-4 (optimization engine) ←── independent, can run after prompt-1
  ↓
prompt-5 (sensor models) ←── independent, can run after prompt-1
  ↓
prompt-6 (MPC/control) ←── independent, can run after prompt-1
  ↓
prompt-7 (validation gate) ←── depends on ALL prior prompts
```

## Key Reference Files

Before implementing any prompt, read:

| File | Why |
|------|-----|
| `CLAUDE.md` | Invariants and governance rules |
| `src/robot_grasp/ui/runtime/shared/state.py` | Central state object (most prompts touch this) |
| `src/tests/test_layer_constraints.py` | Import-layer enforcement tests |
| `src/tests/conftest.py` | Shared fixtures |
| `docs/design/runtime-architecture.md` | Dual-thread model reference |

## File-Level Change Map

| Action | File | Prompt | Est. Lines |
|--------|------|--------|------------|
| MODIFY | `src/robot_grasp/ui/runtime/shared/state.py` | 1 | -800 (decompose) |
| CREATE | `src/robot_grasp/ui/runtime/shared/camera_state.py` | 1 | ~60 |
| CREATE | `src/robot_grasp/ui/runtime/shared/controller_state.py` | 1 | ~120 |
| CREATE | `src/robot_grasp/ui/runtime/shared/sensor_state.py` | 1 | ~80 |
| CREATE | `src/robot_grasp/ui/runtime/shared/optimization_state.py` | 1 | ~100 |
| CREATE | `src/robot_grasp/ui/runtime/shared/plot_state.py` | 1 | ~80 |
| CREATE | `src/robot_grasp/ui/runtime/shared/validation.py` | 1 | ~50 |
| MODIFY | `src/robot_grasp/ui/runtime/shared/constants.py` | 1 | -60 |
| MODIFY | `src/robot_grasp/ui/runtime/shared/defaults.py` | 1 | -40 |
| MODIFY | `src/robot_grasp/ui/dashboard/analysis/orchestration.py` | 2 | -1800 (decompose) |
| CREATE | `src/robot_grasp/ui/dashboard/analysis/optimization_worker.py` | 2 | ~600 |
| CREATE | `src/robot_grasp/ui/dashboard/analysis/candidate_evaluation.py` | 2 | ~300 |
| CREATE | `src/robot_grasp/ui/dashboard/analysis/optimization_baseline.py` | 2 | ~150 |
| MODIFY | `src/robot_grasp/ui/dashboard/interaction/layout.py` | 2 | -1000 (decompose) |
| CREATE | `src/robot_grasp/ui/dashboard/interaction/tabs/` | 2 | ~1000 |
| MODIFY | `src/robot_grasp/ui/dashboard/interaction/controls.py` | 2 | -500 |
| MODIFY | `src/robot_grasp/ui/runtime/physics/thread.py` | 3 | -100 |
| MODIFY | `src/robot_grasp/ui/runtime/physics/mixins/loop.py` | 3 | -200 |
| MODIFY | `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` | 3 | ~+30 |
| MODIFY | `src/robot_grasp/ui/runtime/physics/mixins/env.py` | 3 | ~-20 |
| MODIFY | `src/robot_grasp/optimization/core/engine.py` | 4 | ~-60 |
| MODIFY | `src/robot_grasp/optimization/core/evolution.py` | 4 | ~+30 |
| MODIFY | `src/robot_grasp/optimization/core/fitness.py` | 4 | ~+15 |
| MODIFY | `src/robot_grasp/robotics/sensing/models.py` | 5 | ~-80 |
| MODIFY | `src/robot_grasp/robotics/sensing/factory.py` | 5 | ~-100 |
| MODIFY | `src/robot_grasp/robotics/control/mpc.py` | 6 | ~-50 |
| MODIFY | `src/robot_grasp/simulator/pinch_task.py` | 6 | ~-100 |
| CREATE | `src/tests/test_shared_state_sub_objects.py` | 1 | ~200 |
| MODIFY | `src/tests/conftest.py` | 7 | ~+60 |

## Validation Commands

All prompts use the canonical test commands from `CLAUDE.md`. The final
validation gate (prompt 8) runs the full suite:

```bash
python -m pytest src/tests -q
```

Individual prompts specify focused test commands for their scope.

## Design Principles for This Pack

1. **Decompose, don't rewrite** — extract code into new modules verbatim first, then clean up. This keeps diffs reviewable and reduces merge risk.
2. **One concern per file** — each extracted module should own exactly one responsibility cluster.
3. **Preserve the public API** — callers of `SharedState`, `PinchTaskEnv`, sensor models, etc. must not need changes beyond import paths (re-export from original module where needed during transition).
4. **Test-first for thread safety** — write the thread-safety test before fixing the race condition.
5. **Constants flow downward** — authoritative defaults live in domain modules (`control/defaults.py`, `sensing/defaults.py`); UI layers import, never re-define.
