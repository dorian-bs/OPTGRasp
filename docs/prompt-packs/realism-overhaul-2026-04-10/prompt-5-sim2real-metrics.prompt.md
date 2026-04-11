---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, sim2real, metrics, gap-quantification, fitness]
depends-on: [prompt-1-domain-randomization, prompt-2-observation-latency, prompt-3-actuator-noise]
---

# Prompt 5 — Sim-to-Real Gap Quantification Metrics

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/optimization/core/fitness.py` (fitness scoring),
> `src/robot_grasp/optimization/core/defaults.py` (fitness weight defaults),
> `src/robot_grasp/ui/runtime/physics/thread.py` (debug/telemetry dict),
> `src/robot_grasp/ui/runtime/shared/state.py`.

## Objective

Create a quantitative sim-to-real gap measurement framework that
assigns a scalar "transfer confidence" score based on observable
properties of a simulation run. The framework measures how sensitive
the optimized behavior is to the types of perturbation that real-world
deployment introduces — without requiring real hardware data.

## Background

The project's mission is "optimize tactile grasp simulation for realistic
sim-to-real transfer," but there is currently no metric that quantifies
how transferable a given configuration actually is. The approach:

1. **Perturbation sensitivity analysis**: Run the same candidate under
   nominal conditions and then under systematic perturbations (domain
   randomization). The fitness degradation under perturbation bounds the
   expected real-world gap.

2. **Noise robustness score**: Measure how much performance degrades
   when sensor and actuator noise levels increase.

3. **Latency robustness score**: Measure fitness degradation as
   observation latency increases from 0 to realistic values.

4. **Composite transfer confidence**: Weighted combination of the above
   into a single scalar ∈ [0, 1].

## What to Implement

### 1. Sim2Real Metrics Module

Create `src/robot_grasp/optimization/core/sim2real_metrics.py` (~200 lines):

```python
@dataclass
class Sim2RealGapReport:
    """Quantitative sim-to-real transfer confidence report.

    All scores are in [0, 1] where 1.0 = fully robust (no degradation).
    """

    # Component scores
    perturbation_robustness: float    # fitness retention under DR
    noise_robustness: float           # fitness retention under noise
    latency_robustness: float         # fitness retention under delay
    parameter_sensitivity: float      # max single-param sensitivity

    # Composite
    transfer_confidence: float        # weighted combination

    # Diagnostics
    nominal_fitness: float
    perturbed_fitness_mean: float
    perturbed_fitness_std: float
    worst_perturbation: str           # which param caused most degradation
    noise_fitness_at_scale_1: float
    latency_fitness_at_5ms: float

    def as_dict(self) -> dict[str, float]:
        """Flat dict for logging and telemetry."""
```

### 2. Perturbation Robustness Score

```python
def compute_perturbation_robustness(
    nominal_fitness: float,
    perturbed_fitnesses: Sequence[float],
) -> float:
    """Score = mean(perturbed) / nominal, clamped to [0, 1].

    A score of 0.95 means the candidate retains 95% of its fitness
    under domain randomization — indicating good transfer potential.

    Args:
        nominal_fitness: Fitness at standard conditions (negative sum).
        perturbed_fitnesses: Fitnesses under DR episodes.
    """
```

Since fitness is a negative-sum penalty (higher = better, closer to 0),
the ratio must handle the sign correctly:
```python
# Both are negative; closer to 0 is better
if nominal_fitness >= 0:
    return 1.0  # perfect nominal means perfect retention
ratio = float(np.mean(perturbed_fitnesses)) / nominal_fitness
return float(max(0.0, min(1.0, ratio)))
```

### 3. Noise Robustness Score

```python
def compute_noise_robustness(
    nominal_fitness: float,
    fitness_at_noise_scales: dict[float, float],
) -> float:
    """Score based on fitness curve as noise scale increases.

    Evaluates fitness at scale={0.5, 1.0, 1.5, 2.0} and computes
    area under the retention curve normalized by the area of perfect
    retention.
    """
```

### 4. Latency Robustness Score

```python
def compute_latency_robustness(
    nominal_fitness: float,
    fitness_at_delays: dict[float, float],
) -> float:
    """Score based on fitness curve as observation delay increases.

    Evaluates fitness at delay={0, 1, 2, 5, 10} ms.
    """
```

### 5. Parameter Sensitivity Analysis

```python
def compute_parameter_sensitivity(
    nominal_fitness: float,
    single_param_perturbations: dict[str, tuple[float, float]],
) -> tuple[float, str]:
    """Find the most sensitive single parameter and score overall robustness.

    Args:
        single_param_perturbations: {param_name: (fitness_low, fitness_high)}
            where low/high are fitnesses at ±10% of the nominal value.

    Returns:
        (sensitivity_score, worst_param_name)
    """
```

### 6. Composite Transfer Confidence

```python
def compute_transfer_confidence(
    perturbation_robustness: float,
    noise_robustness: float,
    latency_robustness: float,
    parameter_sensitivity: float,
    weights: dict[str, float] | None = None,
) -> float:
    """Weighted geometric mean of component scores.

    Default weights:
        perturbation: 0.40 (most predictive of real-world gap)
        noise:        0.25 (second most predictive)
        latency:      0.20 (important for high-bandwidth control)
        sensitivity:  0.15 (indicates fragility)

    Geometric mean ensures a zero in any component drives confidence low.
    """
```

### 7. Gap Evaluation Runner

```python
class Sim2RealGapEvaluator:
    """Orchestrate gap evaluation for a candidate configuration.

    Uses the existing optimization evaluation infrastructure to run
    the candidate under multiple conditions and aggregate results.
    """

    def __init__(
        self,
        evaluate_fn: Callable,  # (config, conditions) -> fitness
        dr_config: DomainRandomizationConfig | None = None,
        noise_scales: Sequence[float] = (0.5, 1.0, 1.5, 2.0),
        delay_values_ms: Sequence[float] = (0.0, 1.0, 2.0, 5.0, 10.0),
        n_perturbation_episodes: int = 10,
    ):
        ...

    def evaluate(self, candidate_config: dict) -> Sim2RealGapReport:
        """Run full gap evaluation and return report."""
```

### 8. Fitness Integration

Add an optional `transfer_confidence` term to the fitness function:

In `fitness.py`, add a new weight:
```python
"transfer": _w(
    "optimization_fitness_transfer_weight",
    "DEFAULT_OPTIMIZATION_FITNESS_TRANSFER_WEIGHT",
    "OPTIMIZATION_FITNESS_TRANSFER_WEIGHT_MIN",
    "OPTIMIZATION_FITNESS_TRANSFER_WEIGHT_MAX",
),
```

Default weight: 0.0 (opt-in). When non-zero, the optimization will
penalize candidates with low transfer confidence, producing configurations
that are inherently more robust.

Add to `defaults.py`:
```python
DEFAULT_OPTIMIZATION_FITNESS_TRANSFER_WEIGHT = 0.0
OPTIMIZATION_FITNESS_TRANSFER_WEIGHT_MIN = 0.0
OPTIMIZATION_FITNESS_TRANSFER_WEIGHT_MAX = 2.0
```

### 9. Telemetry Integration

Add transfer confidence to the debug/telemetry dict in the physics thread:
```python
debug_info["sim2real"] = {
    "transfer_confidence": report.transfer_confidence,
    "perturbation_robustness": report.perturbation_robustness,
    "noise_robustness": report.noise_robustness,
    "latency_robustness": report.latency_robustness,
    "worst_perturbation": report.worst_perturbation,
}
```

## Fidelity Profile Behavior

| Profile | Behavior |
|---------|----------|
| faithful | Full gap evaluation available on demand |
| balanced | Full evaluation available |
| throughput | Reduced episodes (3 perturbation, fewer noise/delay points) |
| optimization | Only computed when transfer_weight > 0 |

## Performance Budget

Gap evaluation is expensive (multiple re-evaluations per candidate).
When active in optimization:
- Target: ≤ 5x wall-clock overhead for gap-aware fitness
- n_perturbation_episodes should be configurable (default 10, min 3)
- Noise/delay sweeps can be reduced to 3 points in throughput mode

## Tests

Create `src/tests/test_sim2real_metrics.py` (~130 lines):

1. **Perfect retention**: perturbed == nominal → robustness = 1.0
2. **Total degradation**: perturbed fitness = 0 → robustness near 0
3. **Monotonicity**: worse perturbation → lower robustness
4. **Composite geometric mean**: zero component → low confidence
5. **Weight normalization**: weights sum to 1.0 in composite
6. **Sensitivity analysis**: identify correct worst parameter
7. **Report serialization**: as_dict() round-trips correctly
8. **Fitness integration**: transfer_weight=0 → no fitness impact
9. **Fitness integration**: transfer_weight=0.5 → fitness penalizes low confidence

## Verification

```bash
python -m pytest src/tests/test_sim2real_metrics.py -q
python -m pytest src/tests/test_optimization_fitness_components.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `Sim2RealGapReport` dataclass with all component scores
- [ ] `compute_perturbation_robustness()` working
- [ ] `compute_noise_robustness()` with area-under-curve scoring
- [ ] `compute_latency_robustness()` with delay sweep
- [ ] `compute_parameter_sensitivity()` identifies worst param
- [ ] `compute_transfer_confidence()` geometric mean composite
- [ ] `Sim2RealGapEvaluator` orchestration class
- [ ] Fitness function integration with `transfer_weight`
- [ ] Telemetry dict integration
- [ ] All tests green, total test count
