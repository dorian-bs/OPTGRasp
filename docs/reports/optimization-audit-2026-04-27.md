---
type: report
status: active
updated: 2026-04-27
tags: [audit, optimization, cmaes, ga, report]
---

# Optimisation Subsystem Audit -- 2026-04-27

**Scope:** `src/robot_grasp/optimization/`, the CMA-ES/GA breeding paths in
`src/robot_grasp/ui/dashboard/analysis/`, the optimisation persistence schema,
and the optimisation entry point under `run/optimization/`.

**Method:** Full-file reads of every module under `optimization/`, the four
fitness/engine/evolution/registry files, the orchestration mixin in
`ui/dashboard/analysis/`, plus targeted ripgrep across the rest of the tree
for algorithm-name surface points and persistence bindings. No runtime
profiling -- this is a static audit; behavioural figures cite
`docs/reports/mpc-optimization-runtime-cost-2026-04-08.md` where relevant.

---

## 1. Audit Findings

### 1.1 What works

- **CMA-ES math is sound for what it is.** `cmaes_next_population` in
  `src/robot_grasp/optimization/core/engine.py` implements a rank-mu update
  with EMA mean/covariance, a multivariate-normal sampler, and a PSD floor
  via eigendecomposition. The implementation is deterministic for a fixed
  RNG and well-isolated from the UI thread.
- **Genome encoding is straightforward.** `continuous_gene_specs` builds an
  ordered list of (key, lo, hi, integer) tuples and `candidate_to_vector` /
  `vector_to_candidate` round-trip a candidate dict to a normalised
  `np.float64` vector in `[0, 1]^d`. Integers are rounded on decode.
- **Fitness aggregation is decoupled.** `compute_fitness_score` lives in
  `optimization/core/fitness.py` with a pure-function signature; both the
  polling and event-driven evaluation paths call it.
- **Persistence is delta-from-defaults.** Only user-overridden values are
  written, which keeps pref files diff-friendly.

### 1.2 Diagnosed gaps (addressed this session)

| # | Gap | Resolution |
|---|---|---|
| 1 | UI/code carries the verbose `cmaes_cov` / `ga_elite` tokens despite the codebase already calling them "CMA-ES" and "GA" everywhere else. | Renamed canonical tokens to `cmaes` and `ga`. Added on-load migration shim `canonical_optimization_algorithm` in `optimization/core/defaults.py`; legacy tokens coerce silently. |
| 2 | No way to express manufacturing-cost trade-offs. The optimiser will happily pick `A2` (the most expensive sensor) even when `R1` would do, because cost is invisible. | Added `manufacturing_cost` fitness term (default weight 0.0 -- opt-in). Sensor + noise costs live in `robotics/sensing/costs.py`. |
| 3 | Sensor noise is configured as four continuous scales; the optimiser cannot reason about discrete noise quality tiers. | Added 3 noise quality presets (`low` / `medium` / `high`) keyed to costs. New categorical gene `noise_quality_preset` co-evolves when enabled. |

### 1.3 Diagnosed gaps (deferred to the prompt pack)

| # | Gap | Why deferred |
|---|---|---|
| 4 | `cmaes_next_population` is ~150 lines and `mutate_candidate` ~110 lines. Both exceed the informal soft-cap and mix concerns (sampling, decoding, mutation, history recording). | Pure refactor; risk is non-trivial. See pack prompt 4. |
| 5 | No regression tests for the CMA-ES math itself. PSD invariants, isotropy under no-selection, mean-update sign, covariance-rank are all unverified. | Needs careful design of stationary-distribution probes. See pack prompt 1. |
| 6 | The "GA" path is not a textbook (μ, λ)-GA -- it is elite-selection + Bernoulli categorical mutation. The user-facing label is misleading. | A faithful (μ, λ) implementation is a behavioural change that deserves its own validation pass. See pack prompt 2. |
| 7 | No Pareto front. Cost-vs-error trade-offs collapse into a scalar penalty; users cannot inspect the dominated set. | Needs an archive data structure and a UI surface. See pack prompt 3. |
| 8 | Categoricals (sensor_group, family, controller_type, noise_quality_preset, …) sit outside the CMA-ES vector and mutate by independent Bernoulli flips. This is wasteful when the CMA covariance has learned that two categorical states correlate with very different optima in continuous space. | Properly handled by an MI-CMA-ES or simplex-encoded categorical. See pack prompts 5 and 6. |
| 9 | `mpc_horizon` is the only integer in the CMA-ES vector; rounding-on-decode biases the mean and inflates the effective covariance. | Mixed-integer relaxation. See pack prompt 6. |
| 10 | No BOM exporter -- once the optimiser settles on a candidate the user has to reverse-engineer the sensor + preset cost manually. | Cheap to add once the cost model is in place. See pack prompt 7. |

### 1.4 Static guardrails verified

- No source file under `optimization/` exceeds 1,000 lines (max: `engine.py` 660, `defaults.py` 488).
- No `except Exception:` introductions in this session's diff.
- No back-compat shims beyond the one-shot on-load algorithm-token migration (allowed because it is read-only at boundaries -- writes use the new tokens).
- No imports from `robot_grasp.ui` were added in `optimization/`.

---

## 2. How the Optimisation Works

### 2.1 The genome

A *candidate* is a Python `dict` with keyed entries for every controllable
quantity. The optimiser does not operate on the dict directly -- it operates
on an ordered, normalised `np.float64` vector built from the dict by
`candidate_to_vector(candidate, specs)` in
`optimization/core/evolution.py:295`.

The vector contains **only the continuous and integer-relaxed genes**. The
`specs` list is built by `continuous_gene_specs(...)` and depends on which
material / controller toggles the user enabled. Typical entries:

- `young`, `damping`, `poisson` (tip material, when material mode is `continuous`)
- `object_young`, `object_damping`, `object_poisson` (object material)
- Controller numerics: `pid_kp`, `pid_ki`, `pid_kd`, `mpc_q`, `mpc_r`,
  `mpc_lf`, `mpc_ld`, `mpc_horizon` (integer, rounded on decode),
  `pre_contact_velocity_scale`, `controller_sampling_rate_hz`,
  `controller_input_filter_alpha/beta/gamma`.

Each entry is normalised to `[0, 1]` using its (lo, hi) search bounds:

    u_i = clip((x_i - lo_i) / (hi_i - lo_i), 0, 1)

Decoding inverts the map and clips to bounds:

    x_i = clip(lo_i + u_i * (hi_i - lo_i), lo_i, hi_i)

For integer genes (`mpc_horizon` today, plus `controller_sampling_rate_hz`),
the decoded float is rounded and re-clipped to the integer (lo, hi).

**Categoricals are NOT in the vector.** They live alongside the continuous
genome as plain dict entries (`family`, `sensor_group`, `controller_type`,
`controller_input_filter_method`, `tip_material_profile`, and now
`noise_quality_preset`). They are mutated independently by Bernoulli flips at
probability `category_mut_prob` (default 0.4) inside `mutate_candidate`.

### 2.2 The CMA-ES update

The implementation in `cmaes_next_population` is a rank-μ
Covariance-Matrix-Adaptation step with exponential-moving-average smoothing
on both the mean and the covariance.

For population size λ at generation g with normalised genomes
`U_g = {u_1, …, u_λ}` and fitness `f_i` (higher = better):

1. **Selection.** Sort by fitness descending and keep the top
   `μ = ceil(elite_frac * λ)` elites `E_g = {u_(1), …, u_(μ)}` (default
   `elite_frac = 0.45`).
2. **Mean update.** Let `m̄_g = (1/μ) Σ u_(i)` (elite mean).
   The state's mean is smoothed with a learning rate `α_m`
   (`mean_lr`, default 0.65):

       m_{g+1} = (1 - α_m) * m_g + α_m * m̄_g

3. **Covariance update.** Let `D_g = u_(i) - m_g` for each elite. The rank-μ
   estimator is

       Ĉ_g = (1/μ) Σ_i (D_i D_i^T)

   smoothed with rate `α_c` (`cov_lr`, default 0.10):

       C_{g+1} = (1 - α_c) * C_g + α_c * Ĉ_g

4. **PSD projection.** `psd_covariance(C, floor)` symmetrises, eigendecomposes,
   and clamps eigenvalues to `floor = max(1e-12, diag_floor)`. This guarantees
   the next sample stays well-conditioned even when the elite cluster is
   rank-deficient (e.g. all elites stuck on a flat ridge).
5. **Sampling.** New offspring are drawn from `N(m_{g+1}, σ^2 C_{g+1})` where
   σ is the user-controlled `step_scale`. The implementation uses
   `np.random.multivariate_normal`, then clips each component to `[0, 1]`
   before decoding.

The condition number `κ(C) = λ_max / λ_min` is recorded each generation by
`covariance_condition_number` for diagnostics; runaway κ flags a degenerate
search ellipsoid.

### 2.3 Continuous + discrete co-optimisation today

Continuous and discrete genes are co-optimised by **independent updates** in
the same generation:

1. The continuous block goes through the rank-μ CMA-ES update above.
2. Each categorical key in `categorical_values` (built by
   `build_optimization_evolution_spec`) gets a Bernoulli mutation: with
   probability `category_mut_prob`, replace the current value with a uniform
   draw from the category list.
3. After mutation, `clip_candidate` re-canonicalises every key (sensor names,
   tip body type, material profile, noise preset, controller type,
   integer/float bounds).

This works but loses information: the CMA-ES has no way to learn that, say,
`controller_type=PID` correlates with a different optimum in `pid_kp` than
`controller_type=MPC`. The pack's prompt 5 (categorical-aware encoding) is
the principled fix.

### 2.4 Where the genome lives

- **In flight (per-evaluation):** the candidate dict is passed to
  `_evaluate_candidate` -- it never leaves the worker.
- **Across generations:** the CMA-ES state stores `mean`, `cov`, and the
  step counter on the orchestrator (UI mixin or headless runner). Categorical
  state is implicit in the elite candidates themselves -- the orchestrator
  keeps the elite dicts and re-mutates from them.
- **History (UI):** `record_optimization_individual_evolution` writes
  per-individual histories into `SharedState` deques bounded to ~500 entries.
  Both numeric (normalised value) and categorical (windowed fraction)
  histories are recorded.
- **Persistence (cross-session):** the `optimization_preferences` block in
  `data/control_profiles/.ui_optimization_preferences.json` only stores the
  *search configuration* (bounds, weights, gene set, algorithm). The genome
  itself is not persisted -- the runtime resumes by re-sampling.

### 2.5 Cost-aware fitness (new this session)

The total fitness is a weighted negative-sum penalty (higher = better):

    f = - [ w_err * mean_err
          + w_iis * mean_ideal_input_gap
          + w_os  * mean_overshoot
          + w_st  * std_err
          + w_ce  * mean_cmd_effort
          + w_cc  * mean_controller_compute_ms
          + w_nq  * mean_consecutive_diff
          + w_mc  * (cost_usd / cost_normalizer_usd) ]

The new `w_mc` (`manufacturing_cost`) defaults to **0.0**, so existing runs
are byte-identical. When the user opts in:

    cost_usd = sensor_family_cost(family) + noise_quality_preset_cost(preset)

with the tables in `robotics/sensing/costs.py`. The cost is normalised by
`DEFAULT_OPTIMIZATION_FITNESS_MANUFACTURING_COST_NORMALIZER_USD` (=100 USD)
to keep it on the same order of magnitude as the other terms before the
weight slider takes effect.

The `noise_quality_preset` gene only enters the search when
`optimization_coevolve_noise_quality_preset = True` (off by default). When
disabled, every candidate inherits the user-selected preset
(`optimization_noise_quality_preset`, default `medium`).

---

## 3. Verification

| Suite | Result |
|---|---|
| `test_optimization_algorithm_naming.py` (new, 5 tests) | PASS |
| `test_optimization_cost_term.py` (new, 7 tests) | PASS |
| `test_noise_quality_presets.py` (new, 5 tests) | PASS |
| `pytest -k "optim or cmaes or evolution or fitness"` (181 tests) | PASS |
| Governance: `test_agentic_markdown_governance_contract.py` + `test_hook_markdown_and_agentic_integrity_gates.py` (39 tests) | PASS |

---

## 4. Follow-up

The follow-up prompt pack lives at
`docs/prompt-packs/optimization-overhaul-2026-04-27/` and addresses the
deferred gaps in section 1.3.
