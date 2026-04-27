---
type: prompt
status: active
updated: 2026-04-10
tags: [realism, fidelity, calibration, optimization, profiling]
depends-on: [prompt-2-observation-latency, prompt-3-actuator-noise, prompt-5-sim2real-metrics]
---

# Prompt 7 — Fidelity-Aware Realism Cost Calibration

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/physics/thread.py` (fidelity system at
> lines 428-471), `src/robot_grasp/optimization/core/defaults.py`
> (fidelity profiles at 354-377), `src/robot_grasp/ui/runtime/shared/defaults.py`
> (fidelity functions at 259-273),
> `src/robot_grasp/optimization/core/sim2real_metrics.py` (from Prompt 5).

## Objective

Annotate each fidelity profile with quantitative realism cost data —
documenting exactly what sim-to-real degradation each speed trade-off
introduces. This lets users and the optimization engine make informed
decisions about fidelity/speed trade-offs.

## Background

The four fidelity profiles currently differ only in noise mode and debug
dict behavior. With the new realism features (Prompts 1-6), each profile
should define its behavior across all realism dimensions:

| Dimension | faithful | balanced | throughput | optimization |
|-----------|----------|----------|------------|-------------|
| Sensor noise | Full (4) | Full (4) | Full (4) | Lite (white) |
| Actuator noise | Full (4) | Full (4) | White+drift | Lite (white) |
| Obs. latency | Full | Full | Cap 2ms | Off |
| Domain rand. | Full | Full | 50% intensity | Off |
| Thermal model | Full | Full | Young only | Off (T=22°C) |
| Object perturb. | Full | Full | Pos+friction | Off |
| Debug dict | On | On | On | Off |

This prompt creates the infrastructure to document, enforce, and measure
these differences.

## What to Implement

### 1. Fidelity Profile Specification

Add to `src/robot_grasp/ui/runtime/shared/defaults.py`:

```python
@dataclass(frozen=True)
class FidelityProfileSpec:
    """Complete specification of realism behavior for a fidelity profile."""

    name: str
    sensor_noise_mode: str             # "full" | "lite" | "off"
    actuator_noise_mode: str           # "full" | "reduced" | "lite" | "off"
    observation_delay_mode: str        # "full" | "capped" | "off"
    observation_delay_cap_ms: float    # max delay in capped mode
    domain_randomization_mode: str     # "full" | "reduced" | "off"
    domain_randomization_intensity_cap: float  # max intensity in reduced mode
    thermal_mode: str                  # "full" | "simplified" | "off"
    object_perturbation_mode: str      # "full" | "reduced" | "off"
    debug_dict_enabled: bool

    @property
    def realism_features_active(self) -> int:
        """Count of active realism features (max 6)."""

    @property
    def realism_fraction(self) -> float:
        """Fraction of realism features active (0.0 to 1.0)."""


FIDELITY_PROFILE_SPECS: dict[str, FidelityProfileSpec] = {
    "faithful": FidelityProfileSpec(
        name="faithful",
        sensor_noise_mode="full",
        actuator_noise_mode="full",
        observation_delay_mode="full",
        observation_delay_cap_ms=20.0,
        domain_randomization_mode="full",
        domain_randomization_intensity_cap=1.0,
        thermal_mode="full",
        object_perturbation_mode="full",
        debug_dict_enabled=True,
    ),
    "balanced": FidelityProfileSpec(
        name="balanced",
        sensor_noise_mode="full",
        actuator_noise_mode="full",
        observation_delay_mode="full",
        observation_delay_cap_ms=20.0,
        domain_randomization_mode="full",
        domain_randomization_intensity_cap=1.0,
        thermal_mode="full",
        object_perturbation_mode="full",
        debug_dict_enabled=True,
    ),
    "throughput": FidelityProfileSpec(
        name="throughput",
        sensor_noise_mode="full",
        actuator_noise_mode="reduced",
        observation_delay_mode="capped",
        observation_delay_cap_ms=2.0,
        domain_randomization_mode="reduced",
        domain_randomization_intensity_cap=0.5,
        thermal_mode="simplified",
        object_perturbation_mode="reduced",
        debug_dict_enabled=True,
    ),
    "optimization": FidelityProfileSpec(
        name="optimization",
        sensor_noise_mode="lite",
        actuator_noise_mode="lite",
        observation_delay_mode="off",
        observation_delay_cap_ms=0.0,
        domain_randomization_mode="off",
        domain_randomization_intensity_cap=0.0,
        thermal_mode="off",
        object_perturbation_mode="off",
        debug_dict_enabled=False,
    ),
}
```

### 2. Fidelity Sync in Physics Thread

Extend `_sync_fidelity_flags()` in `physics/thread.py` to read the
profile spec and configure all realism subsystems:

```python
def _sync_fidelity_flags(self):
    profile = self._effective_fidelity_profile()
    spec = FIDELITY_PROFILE_SPECS.get(profile, FIDELITY_PROFILE_SPECS["faithful"])

    # Existing
    self._noise_mode = "lite" if spec.sensor_noise_mode == "lite" else "full"
    self._enable_debug_dict = spec.debug_dict_enabled

    # New actuator noise
    self._actuator_noise_mode = spec.actuator_noise_mode

    # Observation delay
    if spec.observation_delay_mode == "off":
        self._observation_delay_enabled = False
    elif spec.observation_delay_mode == "capped":
        # Cap the user-set delay to spec maximum
        self._obs_delay_cap_ms = spec.observation_delay_cap_ms

    # Domain randomization
    if spec.domain_randomization_mode == "off":
        self._domain_randomization_enabled = False
    elif spec.domain_randomization_mode == "reduced":
        self._dr_intensity_cap = spec.domain_randomization_intensity_cap

    # Thermal
    self._thermal_mode = spec.thermal_mode

    # Object perturbation
    self._object_perturbation_mode = spec.object_perturbation_mode
```

### 3. Realism Cost Report

```python
def compute_fidelity_realism_cost(
    faithful_fitness: float,
    profile_fitness: float,
    faithful_transfer_confidence: float,
    profile_transfer_confidence: float,
) -> dict[str, float]:
    """Quantify the realism cost of a fidelity profile vs faithful.

    Returns:
        fitness_retention: profile_fitness / faithful_fitness
        transfer_confidence_loss: faithful_tc - profile_tc
        realism_cost_pct: 100 * (1 - fitness_retention)
    """
```

### 4. Fidelity Comparison Utility

```python
def compare_fidelity_profiles(
    candidate_config: dict,
    evaluate_fn: Callable,
    profiles: Sequence[str] = ("faithful", "balanced", "throughput", "optimization"),
) -> dict[str, dict[str, float]]:
    """Run a candidate under each fidelity profile and report realism costs.

    Returns dict keyed by profile name containing {
        fitness, transfer_confidence, fitness_retention, realism_cost_pct,
        wall_time_s
    }.
    """
```

### 5. Telemetry Integration

Add to the debug dict when fidelity is not "optimization":
```python
debug_info["fidelity"] = {
    "profile": spec.name,
    "realism_fraction": spec.realism_fraction,
    "features_active": spec.realism_features_active,
    "sensor_noise_mode": spec.sensor_noise_mode,
    "actuator_noise_mode": spec.actuator_noise_mode,
    "obs_delay_mode": spec.observation_delay_mode,
    "thermal_mode": spec.thermal_mode,
}
```

## Tests

Add tests to `src/tests/test_realism_regression.py` (shared with Prompt 8):

1. **Profile specs completeness**: all 4 profiles defined
2. **faithful is maximal**: realism_fraction == 1.0
3. **optimization is minimal**: all modes are "off" or "lite"
4. **Spec serialization**: FidelityProfileSpec round-trips
5. **Sync integration**: profile change updates all flags
6. **Cost computation**: faithful vs self → cost = 0

## Verification

```bash
python -m pytest src/tests/test_realism_regression.py -q
python -m pytest src/tests -q
```

## Checkpoint Summary Format

When done, report:
- [ ] `FidelityProfileSpec` dataclass with all realism dimensions
- [ ] `FIDELITY_PROFILE_SPECS` dict for all 4 profiles
- [ ] Extended `_sync_fidelity_flags()` configures all subsystems
- [ ] `compute_fidelity_realism_cost()` quantifies trade-offs
- [ ] `compare_fidelity_profiles()` utility for comparative runs
- [ ] Telemetry integration with fidelity metadata
- [ ] All tests green, total test count
