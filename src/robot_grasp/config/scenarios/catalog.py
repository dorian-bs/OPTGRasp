"""Runtime module for robot_grasp.config.scenarios.catalog.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.default_camera_for_xml`
    - `robot_grasp.robotics.robots.profiles.default_scenario_for_xml`
    - `robot_grasp.config.scenarios.models.ScenarioDefinition`
    - `robot_grasp.config.paths.SCENARIO_DATA_DIR`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations


import json

import numpy as np

from robot_grasp.config.paths import SCENARIO_DATA_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.config.scenarios.models import ScenarioDefinition


_SCENARIO_FILES = [
    "manual_hold",
    "lift_cycle",
    "squeeze_hold",
    "grip_pulses",
    "interaction_stress_long",
]

_FALLBACK_MANUAL_HOLD_CHANNELS = ("lift", "left_j1", "left_j2", "right_j1", "right_j2")
_FALLBACK_MANUAL_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [5.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)


def _load_scenario_from_json(path: str) -> ScenarioDefinition:
    """Load a single scenario definition from a JSON file on disk."""

    with open(path, "r") as fh:
        data = json.load(fh)

    keyframes = np.array(data["keyframes"], dtype=np.float64)
    channels = tuple(data["channels"])
    times = keyframes[:, 0]
    values = keyframes[:, 1:]

    force_times = None
    force_values = None
    if data.get("force_targets") is not None:
        ft = np.array(data["force_targets"], dtype=np.float64)
        force_times = ft[:, 0]
        force_values = ft[:, 1]

    default_camera = data.get("default_camera")

    return ScenarioDefinition(
        scenario_id=data["scenario_id"],
        label=data["label"],
        channels=channels,
        times=times,
        values=values,
        target_force_times=force_times,
        target_force_values=force_values,
        default_camera=default_camera,
    )


def _build_registry() -> dict[str, ScenarioDefinition]:
    """Eagerly load all scenario JSON files into a registry dict.

    Falls back to an inline manual_hold definition if JSON loading fails.
    """

    registry: dict[str, ScenarioDefinition] = {}
    for scenario_id in _SCENARIO_FILES:
        json_path = SCENARIO_DATA_DIR / f"{scenario_id}.json"
        try:
            registry[scenario_id] = _load_scenario_from_json(str(json_path))
        except Exception:
            log_event(
                "scenario_json_load_failed",
                scenario_id=scenario_id,
                path=str(json_path),
            )
            if scenario_id == "manual_hold":
                registry["manual_hold"] = ScenarioDefinition(
                    scenario_id="manual_hold",
                    label="Manual Hold",
                    channels=_FALLBACK_MANUAL_HOLD_CHANNELS,
                    times=_FALLBACK_MANUAL_HOLD_KEYFRAMES[:, 0],
                    values=_FALLBACK_MANUAL_HOLD_KEYFRAMES[:, 1:],
                )
    return registry


SCENARIO_REGISTRY: dict[str, ScenarioDefinition] = _build_registry()

SCENARIO_IDS: list[str] = list(SCENARIO_REGISTRY.keys())
SCENARIO_LABELS: list[str] = [SCENARIO_REGISTRY[s_id].label for s_id in SCENARIO_IDS]
SCENARIO_LABEL_TO_ID: dict[str, str] = {
    SCENARIO_REGISTRY[s_id].label: s_id for s_id in SCENARIO_IDS
}

def resolve_scenario_id(scenario_id: str) -> str:
    """Resolve scenario id with safe fallback to manual_hold."""

    raw_id = str(scenario_id or "").strip()
    if raw_id in SCENARIO_REGISTRY:
        return raw_id
    return "manual_hold"


def get_scenario(scenario_id: str) -> ScenarioDefinition:
    """Return scenario definition by id with alias resolution."""

    return SCENARIO_REGISTRY[resolve_scenario_id(scenario_id)]


def list_scenario_ids() -> list[str]:
    """Return ordered list of scenario identifiers."""

    return list(SCENARIO_IDS)


def list_scenario_labels() -> list[str]:
    """Return human-readable scenario labels."""

    return list(SCENARIO_LABELS)


def scenario_id_to_label(scenario_id: str) -> str:
    """Map scenario id to UI label."""

    return get_scenario(scenario_id).label


def scenario_label_to_id(label: str) -> str:
    """Map UI label back to scenario id with fallback."""

    return SCENARIO_LABEL_TO_ID.get(str(label), "manual_hold")




__all__ = [
    "SCENARIO_REGISTRY",
    "resolve_scenario_id",
    "get_scenario",
    "list_scenario_ids",
    "list_scenario_labels",
    "scenario_id_to_label",
    "scenario_label_to_id",
]
