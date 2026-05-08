---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, validation, regression, testing, integration]
depends-on: [prompt-1-domain-randomization, prompt-2-observation-latency, prompt-3-actuator-noise, prompt-4-thermal-dynamics, prompt-5-sim2real-metrics, prompt-6-object-perturbation, prompt-7-fidelity-calibration]
---

# Prompt 8 — Validation and Regression Suite

> **Read first**: `shared-context.md` (this pack), then all preceding
> prompts' checkpoint summaries, `CLAUDE.md` (test commands section).

## Objective

Create a comprehensive validation and regression test suite that
verifies all new realism features work correctly individually, compose
properly, and do not break existing behavior. This is the final prompt
in the pack — it runs after all other prompts are complete.

## What to Implement

### 1. Integration Test Suite

Create `src/tests/test_realism_regression.py` (~170 lines):

#### Test Class 1: `TestRealismSubsystemComposition`

Verify that all realism subsystems compose correctly when enabled together:

```python
class TestRealismSubsystemComposition:
    """Verify realism features compose without interference."""

    def test_all_enabled_no_crash(self):
        """Enable all realism features simultaneously and run 100 steps."""

    def test_noise_sources_independent(self):
        """Sensor noise + actuator noise produce independent perturbations.

        Verify: correlation between sensor noise delta and actuator noise
        delta is < 0.1 (uncorrelated noise sources).
        """

    def test_dr_plus_object_perturbation_compose(self):
        """Domain randomization and object perturbation multiply correctly.

        mass_final = nominal * dr_multiplier * obj_multiplier
        """

    def test_thermal_plus_sensor_noise_compose(self):
        """Temperature scaling applies before noise injection.

        At T=40°C: P1 compliance shifts, then noise is added on top.
        Verify: thermal shift is detectable through noise.
        """

    def test_latency_plus_noise_ordering(self):
        """Noise is applied before latency buffer.

        Verify: delayed reading has noise characteristics, not clean signal.
        """

    def test_fidelity_faithful_enables_all(self):
        """'faithful' profile activates all realism features."""

    def test_fidelity_optimization_disables_all(self):
        """'optimization' profile disables all new features."""
```

#### Test Class 2: `TestRealismBackwardCompatibility`

```python
class TestRealismBackwardCompatibility:
    """Verify existing behavior is preserved when new features are disabled."""

    def test_all_disabled_matches_baseline(self):
        """With all new features disabled, behavior matches pre-patch baseline.

        Run identical scenario with all realism defaults (disabled) and
        compare force trajectory to a recorded baseline within 1e-6.
        """

    def test_object_noise_scale_deprecation(self):
        """object_noise_scale still works and maps to perturbation_intensity."""

    def test_sensor_noise_unchanged_when_actuator_disabled(self):
        """Enabling actuator noise does not affect sensor noise path."""

    def test_fitness_unchanged_when_transfer_weight_zero(self):
        """transfer_weight=0 produces identical fitness to pre-patch."""

    def test_fidelity_profiles_backward_compat(self):
        """Existing fidelity profile names still resolve correctly."""
```

#### Test Class 3: `TestRealismDeterminism`

```python
class TestRealismDeterminism:
    """Verify deterministic behavior across all new features."""

    def test_dr_seed_determinism(self):
        """Same DR seed → identical parameter samples across runs."""

    def test_actuator_noise_seed_determinism(self):
        """Same actuator noise seed → identical noise sequences."""

    def test_object_perturbation_seed_determinism(self):
        """Same perturbation seed → identical perturbation samples."""

    def test_full_pipeline_seed_determinism(self):
        """Entire realism pipeline with fixed seeds → bit-exact replay.

        Enable all features with fixed seeds, run 50 steps twice,
        compare all outputs within float64 tolerance.
        """

    def test_different_seeds_diverge(self):
        """Different seeds → statistically different outputs."""
```

#### Test Class 4: `TestRealismInvariants`

```python
class TestRealismInvariants:
    """Verify that CLAUDE.md invariants hold with all new features."""

    def test_no_realism_reduction_invariant(self):
        """Verify: faithful profile never reduces a realism feature.

        Check that FidelityProfileSpec for 'faithful' has maximum
        settings for every dimension.
        """

    def test_force_output_bounded(self):
        """With all noise sources active, control output stays within limits.

        Run 200 steps with maximum actuator noise scale (3.0).
        Verify: all ctrl values within model.actuator_ctrlrange.
        """

    def test_shared_state_lock_safety(self):
        """All new SharedState fields are accessed under lock in physics thread."""

    def test_no_file_exceeds_1000_lines(self):
        """All new source files are under 1,000 lines.

        Glob for all files touched by this pack and check line counts.
        """
```

#### Test Class 5: `TestSim2RealGapEndToEnd`

```python
class TestSim2RealGapEndToEnd:
    """End-to-end sim-to-real gap metric tests."""

    def test_nominal_only_gives_perfect_confidence(self):
        """Evaluating with no perturbation → transfer_confidence = 1.0."""

    def test_heavy_perturbation_reduces_confidence(self):
        """High DR intensity → transfer_confidence < 0.8."""

    def test_gap_report_all_fields_populated(self):
        """Sim2RealGapReport has no None fields after evaluation."""

    def test_gap_metric_monotonic_with_noise(self):
        """Higher noise scale → lower noise_robustness score."""

    def test_gap_for_optimization_fidelity(self):
        """Optimization fidelity gap shows measurable cost vs faithful."""
```

### 2. Performance Regression Guard

Add to the regression suite:

```python
class TestRealismPerformance:
    """Verify new features don't introduce performance regressions."""

    @pytest.mark.slow
    def test_faithful_overhead_bounded(self):
        """Full realism adds < 30% overhead vs baseline (all disabled).

        Run 100 steps with all disabled, then all enabled.
        Wall-clock ratio must be < 1.30.
        """

    @pytest.mark.slow
    def test_optimization_overhead_minimal(self):
        """Optimization profile adds < 5% overhead vs no noise at all.

        Lite noise modes should have near-zero impact on throughput.
        """

    def test_zero_delay_no_allocation(self):
        """ObservationDelayBuffer with delay=0 allocates no ring buffer."""

    def test_disabled_features_zero_cost(self):
        """Disabled features incur no per-step computation.

        Check that the wall time with all features disabled matches
        pre-patch baseline within 2%.
        """
```

### 3. File Inventory Verification

```python
def test_all_new_files_have_docstrings():
    """Every new file from this pack has proper module docstrings.

    Required sections: Role in runtime architecture, Key collaborators,
    Invariants and safety constraints.
    """

def test_all_new_files_have_type_annotations():
    """All public functions in new files have complete type annotations."""

def test_no_print_statements():
    """No print() calls in any file touched by this pack."""
```

### 4. Cross-Reference Checklist

At the top of the test file, include a comment block that maps each
test to the prompt it validates:

```python
# Prompt 1 (Domain Rand):        TestRealismSubsystemComposition, TestRealismDeterminism
# Prompt 2 (Obs Latency):        TestRealismSubsystemComposition, TestRealismPerformance
# Prompt 3 (Actuator Noise):     TestRealismSubsystemComposition, TestRealismInvariants
# Prompt 4 (Thermal):            TestRealismSubsystemComposition.test_thermal_plus_sensor_noise
# Prompt 5 (Sim2Real Metrics):   TestSim2RealGapEndToEnd
# Prompt 6 (Object Perturb):     TestRealismSubsystemComposition, TestRealismBackwardCompat
# Prompt 7 (Fidelity Calib):     TestRealismInvariants, TestRealismPerformance
```

## Verification

Run in order:

```bash
# 1. Individual feature tests (from prompts 1-7)
python -m pytest src/tests/test_domain_randomization.py src/tests/test_observation_delay.py src/tests/test_actuator_noise.py src/tests/test_thermal_dynamics.py src/tests/test_sim2real_metrics.py src/tests/test_object_perturbation.py -q

# 2. Integration regression suite
python -m pytest src/tests/test_realism_regression.py -q

# 3. All existing tests still pass
python -m pytest src/tests -q

# 4. Slow performance tests (optional, marked)
python -m pytest src/tests/test_realism_regression.py -m slow -q
```

## Success Criteria (Full Pack)

1. **All 862+ existing tests remain green** — no behavioral regression
2. **40+ new tests across 7 new test files** — comprehensive coverage
3. **Total test count: 900+**
4. **All 6 new source files < 1,000 lines**
5. **All 8 modified files remain < 1,000 lines**
6. **No `print()` statements** in any touched file
7. **Module docstrings** follow project convention in all new files
8. **SharedState field access** under lock in all physics thread paths
9. **CLAUDE.md invariant #1** ("no realism reduction") provably maintained
10. **Transfer confidence metric** computable for any candidate config

## Checkpoint Summary Format

When done, report:
- [ ] `test_realism_regression.py` with 5 test classes, 25+ tests
- [ ] All composition tests passing
- [ ] All backward compatibility tests passing
- [ ] All determinism tests passing
- [ ] All invariant tests passing
- [ ] Performance regression guards passing
- [ ] File inventory verification passing
- [ ] Total test count across all new test files
- [ ] Total test count for full suite
- [ ] Any tests marked @pytest.mark.slow and their status
