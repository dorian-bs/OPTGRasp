"""Manufacturing cost metadata for tactile sensor families and noise presets.

Role in runtime architecture:
    Single source of truth for the per-sensor and per-noise-preset bill-of-
    materials cost figures consumed by the optimisation manufacturing-cost
    fitness term.  Costs are expressed in nominal USD; only relative
    magnitudes matter to the optimiser.
Key collaborators:
    - ``robot_grasp.optimization.core.fitness`` (consumes total cost)
    - ``robot_grasp.optimization.core.defaults`` (re-exports preset names)
Invariants and safety constraints:
    - Pure data: no functions with side effects.
    - Keys MUST stay in sync with ``SENSOR_MODEL_OPTIONS`` in
      ``robot_grasp.robotics.sensing.constants``.
"""

from __future__ import annotations

from robot_grasp.robotics.sensing.calibration import canonical_tip_material_profile
from robot_grasp.robotics.sensing.constants import (
    SENSOR_MODEL_OPTIONS,
    TIP_MATERIAL_PROFILE_BALANCED,
    TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH,
    TIP_MATERIAL_PROFILE_OPTIONS,
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
)


# ---------------------------------------------------------------------------
# Sensor family manufacturing cost (USD per fingertip).  The figures encode
# relative complexity; tweak with care so the optimiser sees a sensible
# Pareto front against the control-quality fitness terms.
# ---------------------------------------------------------------------------

SENSOR_FAMILY_COST_USD: dict[str, float] = {
    "ideal": 0.0,    # analytical reference, not buildable
    "P1":    12.0,   # passive elastomer pad, no electronics
    "R1":    18.0,   # piezoresistive FSR + ADC
    "H1":    35.0,   # Hall sensor + magnet, electronics
    "D1":    60.0,   # piezoelectric PVDF film + charge amplifier
    "N1":    95.0,   # pneumatic chamber + pressure transducer
    "A2":   140.0,   # MLP surrogate -> sensor array + DSP
}

# Default for unknown families (e.g. a newly introduced model).  The value
# is intentionally above the most expensive known family so a misconfigured
# run will be flagged by an unusually high manufacturing-cost penalty.
UNKNOWN_SENSOR_FAMILY_COST_USD: float = 200.0


# ---------------------------------------------------------------------------
# Tip material profile cost.  These are modest relative adders for the
# material/fabrication choice itself, separate from sensing electronics.
# ---------------------------------------------------------------------------

TIP_MATERIAL_PROFILE_COST_USD: dict[str, float] = {
    TIP_MATERIAL_PROFILE_BALANCED: 10.0,
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL: 6.0,
    TIP_MATERIAL_PROFILE_FORCE_TRACKING: 18.0,
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC: 28.0,
    TIP_MATERIAL_PROFILE_HUMAN_TOUCH: 35.0,
}


# ---------------------------------------------------------------------------
# Noise quality presets.  Lower noise costs more money to manufacture; the
# scales feed the existing 4-component sensor noise pipeline (white, pink,
# quantization, impulse).  Master enable is implied: any preset that selects
# non-zero scales activates the noise master switch on the physics thread.
# ---------------------------------------------------------------------------

NOISE_QUALITY_PRESETS: dict[str, dict[str, float]] = {
    # Analytical reference: zero noise, not buildable.  Mirrors the "ideal"
    # sensor family convention (cost 0, used for benchmark/testing only).
    "ideal": {
        "cost_usd": 0.0,
        "white": 0.0,
        "pink": 0.0,
        "quantization": 0.0,
        "impulse": 0.0,
    },
    # Lab-grade transducer + premium ADC + EMI shielding.
    "low": {
        "cost_usd": 75.0,
        "white": 0.20,
        "pink": 0.15,
        "quantization": 0.10,
        "impulse": 0.05,
    },
    # Production tier: sensible quantization, mild 1/f drift, occasional
    # impulse spike.
    "medium": {
        "cost_usd": 25.0,
        "white": 0.60,
        "pink": 0.50,
        "quantization": 0.40,
        "impulse": 0.20,
    },
    # Bottom-of-the-bin sensors: noisy, lossy, cheap.  Sets cost to zero so
    # the term is maximised when the optimiser favours quality.
    "high": {
        "cost_usd": 0.0,
        "white": 1.50,
        "pink": 1.20,
        "quantization": 1.00,
        "impulse": 0.60,
    },
}

NOISE_QUALITY_PRESET_OPTIONS: tuple[str, ...] = ("ideal", "low", "medium", "high")
DEFAULT_NOISE_QUALITY_PRESET: str = "medium"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sensor_family_cost(family_name: str | None) -> float:
    """Return the manufacturing cost (USD) for a sensor family token.

    Unknown families fall back to ``UNKNOWN_SENSOR_FAMILY_COST_USD``.  The
    lookup is case-insensitive on the canonical-cased keys above; the
    canonical sensor family tokens are the same casing as
    ``SENSOR_MODEL_OPTIONS``.
    """

    token = str(family_name or "").strip()
    if not token:
        return float(SENSOR_FAMILY_COST_USD.get("ideal", 0.0))
    if token in SENSOR_FAMILY_COST_USD:
        return float(SENSOR_FAMILY_COST_USD[token])
    upper = token.upper()
    if upper in SENSOR_FAMILY_COST_USD:
        return float(SENSOR_FAMILY_COST_USD[upper])
    lower = token.lower()
    if lower in SENSOR_FAMILY_COST_USD:
        return float(SENSOR_FAMILY_COST_USD[lower])
    return float(UNKNOWN_SENSOR_FAMILY_COST_USD)


def canonical_noise_quality_preset(preset_name: str | None) -> str:
    """Return canonical noise-preset token, defaulting to ``medium``."""

    token = str(preset_name or "").strip().lower()
    if token in NOISE_QUALITY_PRESETS:
        return token
    return DEFAULT_NOISE_QUALITY_PRESET


def noise_quality_preset_cost(preset_name: str | None) -> float:
    """Return manufacturing cost (USD) of the named noise preset."""

    canonical = canonical_noise_quality_preset(preset_name)
    return float(NOISE_QUALITY_PRESETS[canonical].get("cost_usd", 0.0))


def tip_material_profile_cost(profile_name: str | None) -> float:
    """Return manufacturing cost (USD) of a tip material profile."""

    if profile_name is None or not str(profile_name).strip():
        return 0.0
    canonical = canonical_tip_material_profile(profile_name)
    return float(TIP_MATERIAL_PROFILE_COST_USD.get(canonical, 0.0))


def noise_quality_preset_scales(preset_name: str | None) -> dict[str, float]:
    """Return the four noise component scales for the named preset."""

    canonical = canonical_noise_quality_preset(preset_name)
    spec = NOISE_QUALITY_PRESETS[canonical]
    return {
        "white": float(spec.get("white", 0.0)),
        "pink": float(spec.get("pink", 0.0)),
        "quantization": float(spec.get("quantization", 0.0)),
        "impulse": float(spec.get("impulse", 0.0)),
    }


def manufacturing_cost(
    family_name: str | None,
    noise_preset: str | None,
    tip_material_profile: str | None = None,
) -> float:
    """Total manufacturing cost for family, noise quality, and material preset."""

    return float(
        sensor_family_cost(family_name)
        + noise_quality_preset_cost(noise_preset)
        + tip_material_profile_cost(tip_material_profile)
    )


# Re-export sensor model option list so callers don't need a second import.
SENSOR_FAMILY_TOKENS: tuple[str, ...] = tuple(SENSOR_MODEL_OPTIONS)
TIP_MATERIAL_PROFILE_TOKENS: tuple[str, ...] = tuple(TIP_MATERIAL_PROFILE_OPTIONS)
