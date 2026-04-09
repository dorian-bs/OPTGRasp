---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, testing, validation, equivalence]
depends-on: [prompt-1, prompt-2, prompt-3, prompt-4, prompt-5]
---

# Prompt 6 — End-to-End Validation Tests

> **Read first**: `shared-context.md` and all prior prompts in this pack.
> Also read `src/tests/test_gpu_batch_evaluator.py` (existing tests).

## Objective

Create comprehensive validation tests that prove GPU–CPU behavioral
equivalence for the complete optimization evaluation pipeline.

## Test Strategy

Since GPU tests require JAX installed, all tests should use
`@pytest.mark.skipif(not _jax_available(), reason="JAX not installed")`
decorator (already defined in the test file).

## Test Files

### 1. `src/tests/test_gpu_force_intent.py` (~150 lines)

Test the JAX force intent policy against CPU reference.

```python
class TestForceIntentPhaseSelection:
    """Verify phase selection matches CPU ForceIntentPolicy."""

    def test_precontact_below_threshold(self):
        """Force below 0.05N → PRECONTACT."""

    def test_track_above_threshold(self):
        """Force above 0.05N with positive target → TRACK."""

    def test_release_zero_target(self):
        """Target ≤ 0.01N → RELEASE."""

    def test_release_negative_target(self):
        """Target < -1e-6 → RELEASE."""

    def test_boundary_values(self):
        """Exact threshold values → correct phase."""


class TestReleaseContactState:
    """Verify debounced contact detection."""

    def test_enter_contact(self):
        """Force rising above 0.12 for 3 steps → in_contact=True."""

    def test_exit_contact(self):
        """Force dropping below 0.08 for 3 steps → in_contact=False."""

    def test_noise_rejection(self):
        """Force oscillating around threshold → no spurious transitions."""

    def test_noise_floor_subtraction(self):
        """Forces below 0.04 → measured=0 after floor subtraction."""

    def test_cpu_equivalence_sequence(self):
        """Run identical force sequence through CPU and JAX, compare states."""


class TestPrecontactCommand:
    """Verify precontact ramp output."""

    def test_tanh_mapping(self):
        """target=1.0 → expected tanh output."""

    def test_low_force_floor(self):
        """target=0.05 → floor at 30% of limit."""

    def test_rate_limiting(self):
        """Large step → output change limited by velocity."""

    def test_cpu_equivalence(self):
        """Sequence of targets → outputs match CPU within 1e-4."""


class TestReleaseCommand:
    """Verify release opening behavior."""

    def test_contact_velocity_limiting(self):
        """In contact → slower velocity (0.35x)."""

    def test_hold_nonnegative(self):
        """In contact with negative target → output stays ≥ 0."""

    def test_release_open_ratio_curve(self):
        """Exponential force-to-opening mapping matches CPU."""

    def test_cpu_equivalence(self):
        """Full release sequence → outputs match CPU."""


class TestEnforceTrackingBounds:
    """Verify output nonneg enforcement."""

    def test_positive_target_clamps_nonneg(self):
        """target=1.0, output=-0.1 → clamp to 0.0."""

    def test_negative_target_allows_negative(self):
        """target=-1.0, output=-0.5 → no clamp."""
```

### 2. `src/tests/test_gpu_scenario_replay.py` (~100 lines)

```python
class TestTrajectoryInterpolation:
    """Verify scenario trajectory pre-computation."""

    def test_constant_target(self):
        """Scenario with no force targets → constant array."""

    def test_interpolation_accuracy(self):
        """Known keyframes → verify interpolated values."""

    def test_step_alignment(self):
        """total_steps=500, dt=0.002 → 1.0s, values at correct times."""

    def test_extrapolation_hold(self):
        """Times beyond scenario → hold last value."""


class TestMultiScenarioEvaluation:
    """Verify multi-scenario metric aggregation."""

    def test_two_scenarios_concatenated(self):
        """Metrics from two scenarios → combined before fitness."""

    def test_scenario_pool_dedup(self):
        """Duplicate scenario IDs → evaluate once."""
```

### 3. Update `src/tests/test_gpu_batch_evaluator.py` (+100 lines)

```python
class TestFitnessMetricCompleteness:
    """Verify all 7 CPU fitness metrics are computed."""

    def test_all_metric_keys_present(self):
        """Result dict contains all expected metric keys."""

    def test_ideal_input_gap_computation(self):
        """Known sensor distortion → correct gap value."""

    def test_noise_quality_computation(self):
        """Known error sequence → correct consecutive diff mean."""

    def test_std_error_computation(self):
        """Known error sequence → correct standard deviation."""

    def test_controller_compute_ms_zero(self):
        """GPU always returns 0.0 for compute time."""

    def test_fitness_uses_all_weights(self):
        """Non-zero weights for all 7 terms → fitness changes."""


class TestMPCConstraintParity:
    """Verify MPC constraint improvements."""

    def test_dt_scaled_observer_gain(self):
        """Known dt/nominal_dt → gain matches CPU formula."""

    def test_antislip_penalty_effective(self):
        """Force below minimum → penalty increases cost."""

    def test_cumulative_output_bounded(self):
        """dU sequence respects output_limit budget."""


class TestInputFilterJax:
    """Verify controller input filtering."""

    def test_lpf_matches_cpu(self):
        """LPF with alpha=0.2 → sequence matches CPU."""

    def test_abg_matches_cpu(self):
        """ABG with typical params → sequence matches CPU."""
```

### 4. Integration Smoke Test (Optional, in test_gpu_batch_evaluator.py)

```python
class TestGpuCpuEquivalence:
    """End-to-end equivalence test (requires JAX)."""

    @pytest.mark.slow
    def test_pid_ideal_fixed_target(self):
        """PID+IDEAL sensor, fixed 1.5N target.
        Run same candidate through CPU worker mock and GPU evaluator.
        Verify fitness within 10% tolerance (float32 vs float64)."""

    @pytest.mark.slow
    def test_mpc_n1_scenario(self):
        """MPC+N1 sensor, squeeze_hold scenario.
        Compare GPU vs CPU fitness within 15% tolerance."""
```

**Note**: These integration tests require actual MuJoCo + JAX + GPU and
should be marked `@pytest.mark.slow`. They won't run in normal CI but
serve as regression tests for GPU parity.

## Verification Checkpoints

After each prompt implementation, run:

```bash
# Focused tests
python -m pytest src/tests/test_gpu_force_intent.py -q
python -m pytest src/tests/test_gpu_scenario_replay.py -q
python -m pytest src/tests/test_gpu_batch_evaluator.py -q

# Full suite — must stay green
python -m pytest src/tests -q
```

## Success Criteria

1. All new tests pass
2. Full suite (862+ tests) stays green
3. GPU evaluator returns all 7 fitness metric keys
4. Force intent phases produce correct outputs within 1e-4 of CPU
5. Scenario trajectories are correctly interpolated
6. MPC observer gains are DT-scaled
7. No source file exceeds 1,000 lines
