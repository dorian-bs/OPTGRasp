"""Scenario registry with JSON auto-discovery and fallback lookup.

Role in runtime architecture:
    Auto-discover all ``.json`` scenario files in ``SCENARIO_DATA_DIR`` at import
    time and expose them through a flat registry dict.  Provide safe lookup with
    alias resolution and a guaranteed ``manual_hold`` fallback.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.default_camera_for_xml`
    - `robot_grasp.robotics.robots.profiles.default_scenario_for_xml`
    - `robot_grasp.config.scenarios.models.ScenarioDefinition`
    - `robot_grasp.config.paths.SCENARIO_DATA_DIR`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
    - ``manual_hold`` is always present in the registry (inline fallback).
"""


from __future__ import annotations


import json
import logging

import numpy as np

from robot_grasp.config.paths import SCENARIO_DATA_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.config.scenarios.models import (
    SCENARIO_KIND_FORCE_TARGET,
    SCENARIO_KINDS,
    ScenarioDefinition,
)

_logger = logging.getLogger(__name__)


_REQUIRED_JSON_FIELDS = {"scenario_id", "label", "channels", "keyframes"}

_FALLBACK_MANUAL_HOLD_CHANNELS = ("lift", "left_j1", "left_j2", "right_j1", "right_j2")
_FALLBACK_MANUAL_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [5.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)


def _validate_scenario_data(data: dict) -> None:
    """Validate that raw JSON data contains all required fields and sane shapes.

    Raises ``ValueError`` for missing fields or inconsistent dimensions.
    """

    missing = _REQUIRED_JSON_FIELDS - set(data.keys())
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")

    channels = data["channels"]
    if not isinstance(channels, list) or len(channels) == 0:
        raise ValueError("'channels' must be a non-empty list of strings")

    keyframes = data["keyframes"]
    if not isinstance(keyframes, list) or len(keyframes) == 0:
        raise ValueError("'keyframes' must be a non-empty list of rows")

    n_channels = len(channels)
    expected_cols = n_channels + 1  # time column + one per channel
    for row_idx, row in enumerate(keyframes):
        if len(row) != expected_cols:
            raise ValueError(
                f"Keyframe row {row_idx} has {len(row)} columns, "
                f"expected {expected_cols} (1 time + {n_channels} channels)"
            )

    force_targets = data.get("force_targets")
    if force_targets is not None:
        if not isinstance(force_targets, list):
            raise ValueError("'force_targets' must be a list or null")
        for row_idx, row in enumerate(force_targets):
            if len(row) != 2:
                raise ValueError(
                    f"force_targets row {row_idx} has {len(row)} columns, expected 2"
                )

    kind = data.get("kind", SCENARIO_KIND_FORCE_TARGET)
    if not isinstance(kind, str) or kind not in SCENARIO_KINDS:
        raise ValueError(
            f"'kind' must be one of {sorted(SCENARIO_KINDS)}, got {kind!r}"
        )


def _load_scenario_from_json(path: str) -> ScenarioDefinition:
    """Load a single scenario definition from a JSON file on disk.

    Validates all required fields and channel/keyframe consistency before
    constructing the ``ScenarioDefinition``.
    """

    with open(path, "r") as fh:
        data = json.load(fh)

    _validate_scenario_data(data)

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
    kind = str(data.get("kind", SCENARIO_KIND_FORCE_TARGET))

    return ScenarioDefinition(
        scenario_id=data["scenario_id"],
        label=data["label"],
        channels=channels,
        times=times,
        values=values,
        target_force_times=force_times,
        target_force_values=force_values,
        default_camera=default_camera,
        kind=kind,
    )


def scenario_to_dict(scenario: ScenarioDefinition) -> dict:
    """Serialize a ``ScenarioDefinition`` to a JSON-compatible dict.

    The output format matches the JSON schema expected by
    ``_load_scenario_from_json``, enabling lossless round-trip persistence.
    """

    channels = list(scenario.channels)
    times = np.asarray(scenario.times, dtype=np.float64)
    values = np.asarray(scenario.values, dtype=np.float64)
    keyframes = np.column_stack([times, values]).tolist()

    force_targets = None
    if scenario.target_force_times is not None and scenario.target_force_values is not None:
        ft = np.column_stack([
            np.asarray(scenario.target_force_times, dtype=np.float64),
            np.asarray(scenario.target_force_values, dtype=np.float64),
        ])
        force_targets = ft.tolist()

    return {
        "scenario_id": scenario.scenario_id,
        "label": scenario.label,
        "channels": channels,
        "keyframes": keyframes,
        "force_targets": force_targets,
        "default_camera": scenario.default_camera,
        "kind": scenario.kind,
    }


def _discover_scenario_files() -> list[tuple[str, str]]:
    """Discover all ``.json`` files in ``SCENARIO_DATA_DIR``.

    Returns a list of ``(scenario_id_stem, absolute_path)`` tuples sorted by
    filename stem to ensure deterministic ordering.
    """

    if not SCENARIO_DATA_DIR.is_dir():
        log_event(_logger, logging.WARNING, "scenario_data_dir_missing", "Scenario data directory not found", path=str(SCENARIO_DATA_DIR))
        return []

    pairs = []
    for json_path in sorted(SCENARIO_DATA_DIR.glob("*.json")):
        pairs.append((json_path.stem, str(json_path)))
    return pairs


def _build_registry() -> dict[str, ScenarioDefinition]:
    """Eagerly load all scenario JSON files into a registry dict.

    Discovers every ``.json`` file in ``SCENARIO_DATA_DIR`` at import time.
    User-added JSON files are automatically included on the next import or
    restart.  Falls back to an inline ``manual_hold`` definition when no valid
    ``manual_hold.json`` can be loaded.
    """

    registry: dict[str, ScenarioDefinition] = {}
    for scenario_id, json_path in _discover_scenario_files():
        try:
            loaded = _load_scenario_from_json(json_path)
            # Use the scenario_id from the JSON payload, not the filename stem,
            # but key the registry by the payload id to avoid collisions.
            registry[loaded.scenario_id] = loaded
        except (OSError, ValueError, KeyError, TypeError):
            log_event(
                _logger,
                logging.WARNING,
                "scenario_json_load_failed",
                "Failed to load scenario JSON",
                scenario_id=scenario_id,
                path=json_path,
            )

    # Guarantee manual_hold is always present as the fallback target.
    if "manual_hold" not in registry:
        log_event(_logger, logging.WARNING, "scenario_manual_hold_fallback_activated", "Activating inline manual_hold fallback")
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


def is_position_trajectory_scenario(scenario_id: str) -> bool:
    """Return True when the scenario is an open-loop position trajectory."""

    scenario = SCENARIO_REGISTRY.get(resolve_scenario_id(scenario_id))
    if scenario is None:
        return False
    return str(scenario.kind) == "position_trajectory"




__all__ = [
    "SCENARIO_REGISTRY",
    "resolve_scenario_id",
    "get_scenario",
    "list_scenario_ids",
    "list_scenario_labels",
    "scenario_id_to_label",
    "scenario_label_to_id",
    "scenario_to_dict",
    "is_position_trajectory_scenario",
]
