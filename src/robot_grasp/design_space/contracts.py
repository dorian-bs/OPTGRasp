"""Design-space contracts for morphology/sensing co-design manifests.

This module defines the canonical typed schema used by optimization/evaluation
pipelines to describe candidate robot designs and validate them against
project-level constraints.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class MorphologyParameter:
    """Continuous morphology parameter bounds used by design manifests."""

    name: str
    lower: float
    upper: float
    units: str = ""


@dataclass(frozen=True)
class SensorParameter:
    """Discrete sensor configuration parameter and allowed options."""

    name: str
    options: Tuple[str, ...]
    budget_cost: float = 1.0


@dataclass(frozen=True)
class DesignConstraints:
    """Global manifest constraints applied across morphology and sensing dimensions."""

    max_sensor_channels: Optional[int] = None
    max_actuator_count: Optional[int] = None
    compatibility_rules: Tuple[str, ...] = tuple()


@dataclass(frozen=True)
class DesignSpaceContract:
    """Full design-space definition combining parameters and global constraints."""

    morphology: Tuple[MorphologyParameter, ...] = tuple()
    sensing: Tuple[SensorParameter, ...] = tuple()
    constraints: DesignConstraints = field(default_factory=DesignConstraints)


@dataclass(frozen=True)
class DesignManifest:
    """Concrete candidate design instance to evaluate against a contract."""

    design_id: str
    robot_xml: str
    morphology_values: Dict[str, float]
    sensor_choices: Dict[str, str]
    metadata: Dict[str, object] = field(default_factory=dict)


def validate_manifest(manifest: DesignManifest, contract: DesignSpaceContract) -> List[str]:
    """Validate a concrete design manifest against a design-space contract.

    Returns a list of human-readable validation errors. An empty list indicates
    the manifest is valid for the provided contract.
    """

    errors: List[str] = []

    morphology_bounds = {p.name: (float(p.lower), float(p.upper)) for p in contract.morphology}
    for name, value in manifest.morphology_values.items():
        if name not in morphology_bounds:
            errors.append(f"unknown morphology parameter: {name}")
            continue
        lo, hi = morphology_bounds[name]
        if float(value) < lo or float(value) > hi:
            errors.append(f"morphology parameter out of bounds: {name}={value} not in [{lo}, {hi}]")

    sensing_options = {p.name: set(p.options) for p in contract.sensing}
    for name, value in manifest.sensor_choices.items():
        if name not in sensing_options:
            errors.append(f"unknown sensor parameter: {name}")
            continue
        if str(value) not in sensing_options[name]:
            errors.append(f"invalid sensor option: {name}={value}")

    channel_cap = contract.constraints.max_sensor_channels
    if channel_cap is not None and len(manifest.sensor_choices) > int(channel_cap):
        errors.append(
            f"sensor channel budget exceeded: {len(manifest.sensor_choices)} > {int(channel_cap)}"
        )

    return errors


__all__ = [
    "MorphologyParameter",
    "SensorParameter",
    "DesignConstraints",
    "DesignSpaceContract",
    "DesignManifest",
    "validate_manifest",
]
