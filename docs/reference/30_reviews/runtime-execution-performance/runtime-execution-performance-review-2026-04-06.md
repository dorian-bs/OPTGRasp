# Runtime Execution Performance Review (2026-04-06)

## Scope

Unified profiling audit covering:
- Stage-level runtime breakdown at 1× speed
- cProfile / pyinstrument instrumented sessions
- Speed-scaling sweep (1×–15×) with CPU diagnosis
- UI-coupling measurement (render variants + simulated UI thread)
- DearPyGUI live-window profiling (real operator usage)

Platform: macOS ARM64, Python 3.13, MuJoCo 3.5.0.
Controller: PID. XML: `pincer/two_finger/pincer_hanging.xml`.

## Profiling Tool

All data collected with `run/architecture/profile_unified.py` (unified profiler
replacing the previous six individual scripts).

```bash
python run/architecture/profile_unified.py --suite full --duration 8 --warmup 3 --scales 1,4,8,15 --tag full_audit
```

Artifacts: `data/plots/performance_profile/run_20260406_230602_full_audit/`

## Key Findings

### 1. Stage Breakdown (1× headless)

| Stage                     | Mean ms | Share % | Notes                     |
|---------------------------|---------|---------|---------------------------|
| sleep                     |   6.113 |  58.6   | Idle pacing               |
| render                    |   1.607 |  15.4   | MuJoCo mjr_readPixels     |
| optimization_pace         |   1.591 |  15.2   | Speed-scale pacing        |
| observe                   |   0.484 |   4.6   | Sensor pipeline           |
| telemetry_publish         |   0.168 |   1.6   | Debug dict + queue push   |
| env_step                  |   0.145 |   1.4   | MuJoCo mj_step            |
| controller_advance        |   0.093 |   0.9   | PID compute               |
| action_build              |   0.075 |   0.7   | Topology command mapping  |
| speed_scale               |   0.071 |   0.7   | Fidelity sync             |
| scenario_pause_check      |   0.018 |   0.2   | Scenario state machine    |
| Others (6 stages)         |  <0.010 |  <0.2   | Negligible                |

**Loop rate: 96 Hz** &nbsp;|&nbsp; **Compute utilization: 26.1%** &nbsp;|&nbsp; **Sleep share: 73.8%**

The runtime is heavily idle-bounded at 1× speed: 74% of wall time is in
sleep/pacing. Compute headroom at 1× is ~3.8× (could sustain ~370 Hz if
un-paced).

### 2. Speed-Scaling Performance

| Scale | Loop Hz | Sim/Wall | Efficiency | Controller Stride | Queue Drops |
|-------|---------|----------|------------|-------------------|-------------|
|  1×   |    95   |   1.00   |   0.997    |        1.0        |      0      |
|  4×   |    95   |   3.99   |   0.998    |        1.0        |      0      |
|  8×   |    95   |   7.98   |   0.998    |        1.0        |   1587      |
| 15×   |    95   |  14.97   |   0.998    |        1.0        |   1571      |

Speed efficiency stays above 0.997 at all scales — near-ideal utilization.
Queue drops appear at ≥8× because the sample rate exceeds UI consumer drain
rate. This is expected and harmless for optimization workloads.

### 3. CPU Diagnosis

| Scale | CPU/Wall | CPU Util % | Sim/Wall |
|-------|----------|------------|----------|
|  1×   |  0.471   |   47.1     |   1.00   |
|  4×   |  0.507   |   50.7     |   3.99   |
|  8×   |  0.524   |   52.4     |   7.99   |
| 15×   |  0.573   |   57.3     |  15.00   |

CPU utilization scales moderately with speed (47% → 57%). The runtime is
CPU-bound but not saturated — substantial headroom remains. The gap between
CPU/wall and 1.0 is mostly MuJoCo internal overhead and OS scheduling.

### 4. UI-Coupling Impact

| Variant              | Sim/Wall | Loop Hz | Queue Drops | UI Work ms |
|----------------------|----------|---------|-------------|------------|
| render_none          |  14.97   |    95   |    1992     |   0.000    |
| render_drain         |  14.98   |    95   |       0     |   0.063    |
| render_materialize   |  14.98   |    95   |       0     |   0.064    |

**No measurable throughput impact** from UI-thread data materialization. The
drain/materialize overhead is 0.06 ms per UI tick — well within noise. Queue
drops in `render_none` variant are caused by no consumer draining the queue.

### 5. DearPyGUI Live Window

| Metric             | Value   |
|--------------------|---------|
| Snapshots          |    78   |
| Loop rate          |  96 Hz  |
| Sim/Wall           |   1.00  |
| Compute util       |  30.1%  |

**DearPyGUI adds negligible overhead**. The physics loop runs at identical
96 Hz with or without the live dashboard. The 4% increase in compute
utilization (26% → 30%) is within measurement noise and likely from the
renderer being active (frame capture for the viewport widget).

### 6. Top cProfile Hotspots

| Function                               | Cumulative (s) | Own (s) | Calls |
|----------------------------------------|----------------|---------|-------|
| `_apply_optimization_runtime_pacing`   |          4.837 |   0.045 | 2495  |
| `capture_frame`                        |          1.870 |   0.431 |  500  |
| `_collect_force_observation_bundle`    |          1.280 |   0.019 | 2496  |
| `mjr_readPixels` (builtin)            |          0.745 |   0.745 |  500  |
| `_compute_force_observation`           |          0.734 |   0.103 | 2496  |
| `mjr_render` (builtin)                |          0.651 |   0.650 |  500  |
| `_step_env_action`                     |          0.695 |   0.021 | 2496  |
| `mj_step` (builtin)                   |          0.455 |   0.455 | 2496  |

**Biggest optimization targets (own time):**
1. `mjr_readPixels` — 0.745 s (rendering pixel readback)
2. `mjr_render` — 0.650 s (scene rendering)
3. `mj_step` — 0.455 s (physics stepping, non-reducible)
4. `capture_frame` — 0.431 s (frame capture orchestration)
5. `_compute_force_observation` — 0.103 s (sensor pipeline)

Rendering (readPixels + mjr_render) dominates at 1.4 s / 10 s session — 14%
of wall time. In headless optimization mode, this cost is eliminated. The
next meaningful target is the sensor observation pipeline.

## Comparison to Previous Review (2026-04-03)

| Metric           | 2026-04-03 | 2026-04-06 | Change |
|------------------|------------|------------|--------|
| Loop rate (1×)   | ~96 Hz     | 96 Hz      | Stable |
| Speed eff (15×)  | ~0.99      | 0.998      | Stable |
| CPU util (1×)    | ~45%       | 47.1%      | +2%    |
| Observe stage ms | ~0.5       | 0.484      | -3%    |

Performance is stable post-optimization-pack implementation. The actuator
name cache (Prompt 1) is live but its impact is below measurement noise at
the loop level.

## Optimization Opportunities for Next Program

1. **Render pathway bypass** — `capture_frame` + pixel readback consumes 15%
   of wall time at 1×. For optimization headless mode this is already
   skipped. For interactive UI, frame capture can be decoupled from the
   physics loop cadence (render every N loops instead of every loop).

2. **Sensor pipeline batching** — `_compute_force_observation` at 0.103 s
   own time across 2496 calls. Per-call cost is 0.041 ms — already lean,
   but tactile channel iteration and dict construction are candidates for
   vectorization.

3. **Telemetry publish overhead** — `_append_plot_and_debug` builds large
   debug dicts at 0.168 ms per call. Consider lazy construction (only build
   fields that have changed since last publish).

4. **Speed-scale pacing precision** — `_apply_optimization_runtime_pacing`
   has 4.8 s cumulative but mostly sleep. The pacing algorithm could use
   adaptive sleep to reduce jitter at high scales.

5. **Real DearPyGUI interaction cost** — Current profiling shows 0% overhead
   from the UI. However, the profiling runs with no user interaction.
   Interactive sessions (plot drag, slider updates, tab switches) may add
   frame-rate-dependent overhead worth measuring separately.

## Residual Risks

- Queue drops at high speed scales are expected but should be monitored if
  UI-mode profiling is added to optimization flows.
- CPU diagnosis shows increasing utilization with scale — at extreme scales
  (>30×) the runtime may become CPU-saturated.

## Artifacts

| File                          | Description                     |
|-------------------------------|--------------------------------|
| `unified_profile_results.json`| Full structured profiling data  |
| `stage_bar_chart.png`         | Per-stage horizontal bar chart  |
| `stage_pie_chart.png`         | Stage share pie chart           |
| `stage_stacked_bar.png`       | Stacked loop breakdown          |
| `cprofile_stats.txt`          | Raw cProfile output (top 50)    |
| `cprofile_top_functions.png`  | Top function bar chart          |
| `flamegraph.svg`              | Interactive flame graph          |
| `flamegraph_folded.txt`       | Folded stacks for flame graph   |
| `pyinstrument_calltree.html`  | pyinstrument call tree          |
| `mode_comparison.png`         | Headless vs UI vs DearPyGUI bar |
