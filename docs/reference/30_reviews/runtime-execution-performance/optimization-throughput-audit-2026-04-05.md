---
type: review
status: active
updated: 2026-04-05
tags: [reviews, runtime, performance, optimization, throughput, audit]
---

# Optimization Throughput Audit (2026-04-05)

## Scope

Full execution-time audit of every process involved in the optimization workflow.
Goal: identify all CPU-bound bottlenecks, quantify wasted time, and propose deep
refactoring for maximum optimization throughput while preserving sim-to-real
realism constraints.

Follows up on:

- [Runtime Execution Performance Review (2026-04-03)](./runtime-execution-performance-review-2026-04-03.md)
- [Parallel Optimization Audit (2026-04-05)](/memories/repo/parallel_optimization_audit_2026_04_05.md)
- [Parallel Optimization Runtime Metrics (2026-04-04)](/memories/repo/parallel_optimization_runtime_metrics_2026_04_04.md)

Refactoring program:

- `docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/`

## Architecture: Optimization Execution Model

### Per-Candidate Evaluation Pipeline

```
┌──────────────────────────────────────────────────────────────────────┐
│ Optimization Coordinator (_run_optimization_worker)                 │
│ ┌──────────────────────────────────────────────────────────────────┐ │
│ │ For each generation:                                            │ │
│ │  1. Submit candidates to ProcessPoolExecutor / sequential eval  │ │
│ │  2. Collect scored results                                      │ │
│ │  3. Selection + reproduction (GA elite or CMA-ES sampling)      │ │
│ └──────────────────────────────────────────────────────────────────┘ │
│                                                                      │
│ Per-candidate _evaluate_candidate:                                   │
│  ┌────────────────────────────────────────────────────┐              │
│  │ 1. _apply_candidate_to_runtime     (~1ms)         │              │
│  │ 2. _request_worker_reset           (~50-100ms)    │              │
│  │ 3. Poll loop (sleep-based):                       │              │
│  │    ├─ SharedState.lock: read sim_time, forces     │ ← overhead  │
│  │    ├─ Accumulate force_errors, overshoots, etc.   │              │
│  │    └─ time.sleep(poll_sleep_s)                    │ ← WASTE     │
│  │ 4. Fitness scoring                 (~0.1ms)       │              │
│  └────────────────────────────────────────────────────┘              │
│                                                                      │
│ Per-step physics thread (runs in parallel with poll loop):           │
│  ┌────────────────────────────────────────────────────┐              │
│  │ For sim_batches iterations:                        │              │
│  │  ├─ state.lock: optimization_running check         │ ← 13/iter  │
│  │  ├─ _sync_target_force_from_scenario               │              │
│  │  ├─ _next_control_batch_timing                     │              │
│  │  ├─ _collect_force_observation_bundle               │ ← HOT      │
│  │  │   ├─ env._get_observations()                    │              │
│  │  │   │   ├─ _build_contact_context() per sensor    │ ← O(ncon)  │
│  │  │   │   └─ sensor_processor.read()                │              │
│  │  │   ├─ _apply_sensor_measurement_noise()           │              │
│  │  │   └─ force aggregation + diagnostics            │              │
│  │  ├─ _advance_controller_with_sim_time               │ ← HOT      │
│  │  │   ├─ sync_controller_params()                   │ ← lock     │
│  │  │   └─ ctrl.update(force, dt)                     │ ← IPOPT    │
│  │  ├─ _build_action_and_offsets                       │              │
│  │  ├─ _step_env_action(action, nstep)                 │ ← mj_step │
│  │  ├─ state.lock: optimization_running check          │ ← lock    │
│  │  └─ _append_plot_and_debug (throttled)              │              │
│  │ base + optimization pacing sleep                    │              │
│  └────────────────────────────────────────────────────┘              │
└──────────────────────────────────────────────────────────────────────┘
```

### Parallelism Model

- `ProcessPoolExecutor` with N workers (configurable).
- Each worker runs a full `SharedState` + `PhysicsThread` + `_ParallelBatchWorkerSession`.
- Workers are long-lived (initialized once, reused across generations).
- Headless workers skip renderer creation and pacing sleep.
- All computation is CPU-bound (`mj_step` + IPOPT + numpy). No GPU usage.

## Findings

### CRITICAL Severity

#### C1: IPOPT Nonlinear Solver Used For Quadratic Problem

**Location:** `src/robot_grasp/robotics/control/mpc.py` L22, L186
**Cost:** ~30-60% of compute time at typical MPC controller rates

The MPC formulation has quadratic cost, linear dynamics, and box constraints — a
standard constrained QP. CasADi + IPOPT treats it as generic NLP with interior-point
method. IPOPT per-solve cost at `max_iter=100, tol=1e-3` is 0.5-2ms per call.

At 50 Hz controller rate and speed scale 8x (with stride 2), the solver runs
~200 times per wall-second. At scale 15x (stride 4), ~187 times per wall-second.
From the 2026-04-03 profiling artifact, controller_advance is the top stage at
high scale (36-47% of loop time).

The CasADi `opti` symbolic graph is also rebuilt from scratch on every
`RobustGraspMPC.__init__` call (every candidate reset + controller reinit).

**Proposals:**
- C1a: Replace IPOPT with qpOASES or OSQP via CasADi's `conic` interface. Same
  optimal solution, 10-50x faster per solve. QP solvers support native warm-start
  from shifted solution.
- C1b: Cache CasADi symbolic graph — build once, reuse across resets. Only update
  parameters (horizon, bounds) when they change.
- C1c: Cap MPC horizon during optimization to 20-30 (configurable). High horizons
  increase QP dimension without improving fitness ranking.

#### C2: Polling-Based Candidate Evaluation Wastes Wall Time

**Location:** `src/robot_grasp/ui/dashboard/analysis/optimization.py` L1545-1750
**Cost:** ~10-40% of candidate wall time in sleep

The evaluation thread polling loop:
```python
while sim_elapsed < sub_segment_duration:
    with self.state.lock:
        sim_now = float(dbg.get("sim_time_s", 0.0))
        # read metrics
    time.sleep(poll_sleep_s)  # 0.5ms to 50ms
```

Physics thread advances simulation independently. Every poll that reads stale data
(or sleeps when new data is available) is wasted time. At high speed scales,
`poll_sleep_s = max(5e-4, 0.05/scale)` but this is still a busy-wait with
arbitrary granularity.

**Proposals:**
- C2a: Replace polling with event-driven metric collection via a bounded queue
  (analogous to existing `runtime_sample_queue`). Physics thread pushes per-batch
  force/target samples; evaluation thread drains without sleeping.
- C2b: Inline fitness metric accumulation into the physics thread. The optimization
  coordinator tells the physics thread "run candidate X for Y sim-seconds" and
  reads accumulated metrics from SharedState. Eliminates all inter-thread
  communication overhead for headless workers.

#### C3: Lock Contention — 13+ Acquisitions Per Physics Loop Iteration

**Location:** scattered across `thread.py`, `control_lifecycle.py`, `sensor.py`, `loop.py`
**Cost:** ~5-15% of compute at high loop rates (500+ Hz at scale 8x)

Per-iteration lock acquisitions in the hot path:
1. `_loop_state_snapshot`: mode, reset_flag, controller_type
2. `_optimization_speed_scale`: optimization_running, speed_scale
3. `_optimization_fidelity_profile`: fidelity_profile
4. `_sync_target_force_from_scenario`: scenario state
5. `_collect_force_observation_bundle`: optimization_running, speed_scale
6. `sync_controller_params`: 20+ attribute reads
7. `_controller_snapshot`: controller data lock
8. `_control_snapshot`: target_force, control_mode, xml_control_values
9. `_step_env_action`: N/A (no lock)
10. Post-batch: `optimization_running` check
11. `_append_plot_and_debug`: debug_info write + plot data write
12. Pre-sleep: `optimization_running`, `headless_no_render`
13. `_apply_optimization_runtime_pacing`: `headless_no_render`

At 500 Hz loop rate (scale 8x), this is 6,500+ RLock acquire/release pairs per second.

**Proposals:**
- C3a: Consolidate state reads into single snapshot at loop start. Replace
  scattered `with self.state.lock:` blocks with one comprehensive read.
- C3b: For headless workers, bypass lock-protected SharedState. Workers have no
  UI thread contending — use direct attribute access or a lightweight config struct.

### HIGH Severity

#### H1: Contact Scanning is O(ncon) Per Sensor Per Step

**Location:** `src/robot_grasp/simulator/pinch_task.py` L351-524
**Cost:** ~5-20% of observation cost depending on contact complexity

`_scan_contact_metrics_for_site` iterates ALL `ncon` contacts per tactile sensor,
calling `mujoco.mj_contactForce()`, matrix multiplications, and distance
computations per contact. With 2 tactile sensors and 20 contacts = 40 force
extractions + 40 matrix ops per step.

A cache exists (`_contact_scan_cache`) keyed on `(sensor_name, site_id, ncon, sim_time)`,
but it only caches ONE entry — each sensor call invalidates the previous sensor's cache.

**Proposals:**
- H1a: Pre-filter contacts by body ID. Build body→contact index once per step
  O(ncon), then each sensor scans only its own body's contacts O(k), k << ncon.
- H1b: Skip contact context construction when raw touch reads zero (pre-contact phase).
- H1c: Cache contact results across sensors sharing the same site-body. The cache
  should hold all sensor results from the current timestep.

#### H2: XML Rebuild + Triple Parse on Every Reset

**Location:** `builder.py` L70-89, `pinch_task.py` L140-165, `env.py` L198-225
**Cost:** ~10-50ms per candidate reset (3 XML parsing passes)

On each candidate evaluation:
1. `build_active_xml`: `ET.parse(xml_path)` + sensor filter + tip injection + material
   injection + `ET.tostring` → XML string
2. `_prepare_xml_string_for_loading`: `ET.fromstring(xml_string)` for path resolution
3. `_detect_soft_touch_sensor_names`: `ET.fromstring(xml_string)` for metadata
4. `MjModel.from_xml_string(xml_string)`: MuJoCo internal parse

When only material parameters change between candidates, 90% of this work is
redundant.

**Proposals:**
- H2a: Pre-compile base XML once per optimization run. On candidate transitions,
  modify only material parameters via `model.mat_*` arrays — bypass XML entirely.
- H2b: Cache the MjModel when sensor config is unchanged. Use `mj_resetData` +
  direct parameter writes instead of full model rebuild.
- H2c: Separate static metadata extraction (soft-touch detection, path resolution)
  from per-candidate XML building. Run once at optimization start.

#### H3: Sensor Processor Rebuild on Every Reset

**Location:** `pinch_task.py` L150-180, `factory.py` L120-270
**Cost:** ~5-20ms per candidate reset

`PinchTaskEnv.__init__` calls `build_sensor_processor()` for each sensor on every
environment creation. For surrogate sensors (A2), this loads a neural network
artifact from disk.

**Proposal:**
- H3a: Cache sensor processor instances keyed on normalized config. Reuse across
  resets when config is unchanged. Pre-load surrogate artifacts at worker init.

#### H4: Full Observation Extraction Every Step (Unused Data)

**Location:** `pinch_task.py` L760+, `sensor.py` L877+
**Cost:** ~5-10% of observation stage

`_get_observations()` extracts ALL sensor data, builds contact contexts, runs
sensor processors, and computes signal vectors for every active sensor — even
though optimization fitness only needs aggregate force metrics.

`_compute_force_observation` conditionally disables diagnostics at high speed
(`include_diagnostics=False` when scale > 4x), which helps, but still runs full
sensor processor .read() and noise injection.

**Proposals:**
- H4a: Add optimization fast-path in `_get_observations()` that skips signal
  vector extraction and contact surface projection.
- H4b: Skip `_build_contact_context` for ideal sensors — they return raw touch
  value without needing contact geometry.
- H4c: When optimization is active, produce only the scalar force readings
  needed for fitness (smart_force, ideal_force, target_force, grip_cmd).

#### H5: ProcessPoolExecutor Overhead vs Threading

**Location:** `optimization.py` L4116-4296 (worker init), L4816-4857 (worker eval)
**Cost:** ~10-30% throughput loss vs theoretical from pickle + process scheduling

Per-candidate overhead: pickle serialize candidate dict (~0.1ms) + deserialize
result dict (~0.1ms) + process scheduling. Workers also each create full
SharedState + PhysicsThread stacks.

**Proposals:**
- H5a: Evaluate thread-based workers for headless mode. MuJoCo's `mj_step`
  releases the GIL. If the physics loop spends >80% time in C code, threads
  avoid all pickle/process overhead.
- H5b: Batch multiple candidates per worker submission to amortize overhead.

### MEDIUM Severity

#### M1: sync_controller_params() Rebuilds Config Dict Every Step

**Location:** `control_lifecycle.py` L120-250
**Cost:** ~2-5% of loop time

Reads 20+ attributes from SharedState under lock, constructs dict, pushes params
into controller. The `_optimization_control_cfg_cache` helps when controller type
hasn't changed, but still acquires the lock and checks cache validity every step.

**Proposal:** During optimization, controller params change only on candidate
transitions. Make the cache unconditional when `optimization_running=True` and
invalidate explicitly on `_apply_candidate_to_runtime`.

#### M2: Sensor Noise System Overhead

**Location:** `sensor.py` `_apply_sensor_measurement_noise`
**Cost:** ~2-5% per observation

Applies 4 noise components (white, pink, quantization, impulse) with dt-scaling
per sensor channel per step. For optimization fitness scoring, statistical noise
properties matter more than per-component fidelity.

**Proposal:** Add a "noise-lite" mode: single pre-mixed white noise with equivalent
variance. Preserves stochastic behavior at 4x less compute.

#### M3: Debug Payload Construction on Publish Steps

**Location:** `loop.py` `_append_plot_and_debug`
**Cost:** ~1-3% of loop time

Builds ~30-key debug dict on every publish step. Even with stride-throttled
publishing, dict construction and SharedState write are nontrivial.

**Proposal:** Lazy dict construction. During optimization, produce only the 5
fields the evaluation thread reads: sim_time_s, smart_force, ideal_force,
target_force, grip_cmd.

#### M4: Fidelity Profile Not Aggressive Enough

**Location:** `thread.py` `_optimization_controller_stride`
**Cost:** architectural — limits throughput ceiling

"throughput" profile uses stride = `scale/4`. At scale 8x, stride=2 (25 Hz MPC).
For optimization fitness ranking, 10 Hz MPC is equivalent since the fitness is
based on steady-state tracking quality.

**Proposal:** Add "optimization" fidelity profile with stride = `scale/2` (min 1)
and MPC horizon cap at 20.

#### M5: Warmup Period Runs Full Pipeline For Discarded Data

**Location:** `thread.py` L155: `post_reset_warmup_s = 0.08`; `optimization.py` warmup ratio
**Cost:** ~5-20% of candidate wall time

Both the physics warmup (zeroed forces for ~6 control cycles) and the optimization
warmup ratio run the full sensor+controller+telemetry pipeline for data that is
discarded from fitness scoring.

**Proposal:** Use fast-forward warmup: advance MuJoCo with `mj_step(nstep=warmup_steps)`
without running observation/controller/telemetry pipelines. Re-enable full pipeline
after warmup completes.

### LOW Severity

#### L1: No GPU Acceleration (MuJoCo MJX)

All physics computation is CPU-only mj_step. MuJoCo MJX could batch thousands of
parallel environments on a single GPU for 10-100x throughput improvement.
Deferred as architectural change requiring JAX-compatible controller.

#### L2: Single-XML Sequential Processing

`run_headless_optimization_batch` processes XMLs sequentially. Multiple XMLs
could execute in parallel.

#### L3: CMA-ES Covariance Update in Python

The CMA-ES next-population sampling uses NumPy. Negligible vs simulation cost.

## Quantified Impact Summary

| ID | Severity | Est. Speedup | Realism Impact | Complexity |
|---|---|---|---|---|
| C1a | CRITICAL | 10-50x per MPC step | None | Medium |
| C1b | CRITICAL | 2-5x init cost | None | Low |
| C1c | CRITICAL | 2-5x MPC cost | Low (ranking preserved) | Low |
| C2a/b | CRITICAL | 2-5x eval throughput | None | High |
| C3a | CRITICAL | 1.1-1.3x loop rate | None | Low |
| C3b | CRITICAL | 1.1-1.2x worker loop | None | Medium |
| H1a/b/c | HIGH | 1.1-1.5x obs cost | None | Low |
| H2a/b/c | HIGH | 1.05-1.2x per reset | None | Medium |
| H3a | HIGH | 1.05-1.1x per reset | None | Low |
| H4a/b/c | HIGH | 1.05-1.1x obs cost | None | Low |
| H5a/b | HIGH | 1.1-1.3x parallel | None | Medium |
| M1 | MEDIUM | 1.02-1.05x loop | None | Low |
| M2 | MEDIUM | 1.02-1.05x obs | Low (equivalent noise) | Low |
| M3 | MEDIUM | 1.01-1.03x publish | None | Low |
| M4 | MEDIUM | architectural | Low (explicit profile) | Low |
| M5 | MEDIUM | 1.05-1.2x candidate | None if stable | Medium |

## Recommended Phased Execution

**Phase 1 — Quick Wins (no behavior change):**
C3a/b, H1a/b/c, H3a, H4a/b, M1 — batch lock reads, pre-filter contacts, cache
processors, fast-path observations.
Expected: ~1.3-1.8x overall speedup.

**Phase 2 — Solver Replacement:**
C1a/b/c — IPOPT → QP solver, symbolic caching, horizon cap.
Expected: ~3-10x speedup for MPC workloads.

**Phase 3 — Evaluation Architecture:**
C2a/b — event-driven or inline fitness accumulation.
Expected: ~2-4x additional candidate throughput.

**Phase 4 — Environment Caching:**
H2a/b/c — XML caching, model parameter mutation, metadata extraction split.
Expected: ~1.2x from eliminated reset overhead.

**Phase 5 — Fidelity + Warmup:**
M4, M5 — optimization fidelity profile, fast-forward warmup.
Expected: ~1.2-1.5x from reduced wasted compute.

**Phase 6 — Validation + Profiling:**
End-to-end profiling comparison, regression tests, documentation updates.

## Realism Safeguards

All proposals preserve:
1. Force-control output bounding and fallback semantics.
2. Sensor measurement noise characteristics (statistically equivalent).
3. Controller cadence and phase detection behavior.
4. Scenario synchronization and deterministic reset lifecycle.
5. Fitness scoring and ranking order (same optimal candidate, faster evaluation).

Proposals with minor realism tradeoff (user-selectable):
- C1c: MPC horizon cap — acceptable because optimization uses fitness ranking.
- M2: noise-lite mode — single-component noise with equivalent variance.
- M4: aggressive stride — explicitly selected via fidelity profile.
- M5: fast-forward warmup — must validate physics stability before metric collection.

## Profiling Validation Method

Before/after comparison using:
```bash
python run/architecture/profile_runtime_pipeline.py \
  --controller-type MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scales 1,2,4,8,12,15 \
  --warmup-wall-s 0.8 \
  --sample-wall-s 2.2 \
  --poll-s 0.05
```

Plus parallel profiling:
```bash
python run/architecture/profile_parallel_optimization.py \
  --workers 1,2,4,6,8,10,12 \
  --generations 3 \
  --population 12
```
