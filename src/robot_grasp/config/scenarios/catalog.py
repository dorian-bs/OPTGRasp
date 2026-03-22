"""Scenario catalog, lookup helpers, and XML-driven runtime defaults."""

from __future__ import annotations

from typing import Dict, List

import numpy as np

from robot_grasp.robotics.robots.profiles import (
    default_camera_for_xml as profile_default_camera_for_xml,
    default_scenario_for_xml as profile_default_scenario_for_xml,
)
from robot_grasp.config.scenarios.models import ScenarioDefinition


_CHANNELS_5D = ("lift", "left_j1", "left_j2", "right_j1", "right_j2")

_MANUAL_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [5.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_LIFT_CYCLE_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.5, 0.00, 0.0, 0.0, 0.0, 0.0],
        [2.5, 0.00, -0.25, -0.25, 0.25, 0.25],
        [3.0, 0.00, -0.25, -0.25, 0.25, 0.25],
        [4.5, 0.10, -0.25, -0.25, 0.25, 0.25],
        [5.0, 0.10, -0.25, -0.25, 0.25, 0.25],
        [6.0, 0.00, -0.25, -0.25, 0.25, 0.25],
        [6.5, 0.00, -0.25, -0.25, 0.25, 0.25],
        [7.0, 0.00, -0.18, -0.18, 0.18, 0.18],
        [7.4, 0.00, -0.08, -0.08, 0.08, 0.08],
        [7.5, 0.00, 0.0, 0.0, 0.0, 0.0],
        [8.5, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_SQUEEZE_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [2.2, 0.00, -0.25, -0.25, 0.25, 0.25],
        [5.8, 0.00, -0.25, -0.25, 0.25, 0.25],
        [7.0, 0.00, -0.18, -0.18, 0.18, 0.18],
        [7.4, 0.00, -0.08, -0.08, 0.08, 0.08],
        [8.0, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_GRIP_PULSES_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.6, 0.00, -0.24, -0.24, 0.24, 0.24],
        [2.6, 0.00, -0.24, -0.24, 0.24, 0.24],
        [3.2, 0.00, -0.16, -0.16, 0.16, 0.16],
        [3.5, 0.00, -0.06, -0.06, 0.06, 0.06],
        [3.8, 0.00, 0.0, 0.0, 0.0, 0.0],
        [4.4, 0.00, -0.24, -0.24, 0.24, 0.24],
        [5.4, 0.00, -0.24, -0.24, 0.24, 0.24],
        [6.0, 0.00, -0.16, -0.16, 0.16, 0.16],
        [6.3, 0.00, -0.06, -0.06, 0.06, 0.06],
        [6.6, 0.00, 0.0, 0.0, 0.0, 0.0],
        [7.3, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_LIFT_CYCLE_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [2.5, 1.0],
        [5.8, 1.0],
        [8.5, 0.0],
    ],
    dtype=np.float64,
)

_SQUEEZE_HOLD_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [2.2, 1.0],
        [5.8, 1.0],
        [8.0, 0.0],
    ],
    dtype=np.float64,
)

_GRIP_PULSES_FORCE_TARGETS = np.array(
    [
        [0.0, 0.0],
        [1.6, 1.0],
        [3.2, 0.2],
        [4.4, 1.0],
        [6.0, 0.2],
        [7.3, 0.0],
    ],
    dtype=np.float64,
)

_INTERACTION_STRESS_LONG_KEYFRAMES = np.array(
    [
        [0.00, 0.00, 0.00, 0.00, 0.00, 0.00],
        [1.20, 0.00, 0.00, 0.00, 0.00, 0.00],
        [1.60, 0.00, -0.10, -0.08, 0.07, 0.05],
        [1.90, 0.00, -0.24, -0.24, 0.24, 0.24],
        [2.40, 0.00, -0.24, -0.24, 0.24, 0.24],
        [2.55, 0.00, -0.04, -0.02, 0.02, 0.04],
        [2.80, 0.00, -0.22, -0.18, 0.20, 0.24],
        [3.20, 0.02, -0.22, -0.18, 0.20, 0.24],
        [3.45, 0.14, -0.22, -0.18, 0.20, 0.24],
        [3.65, 0.03, -0.22, -0.18, 0.20, 0.24],
        [4.00, 0.00, -0.16, -0.10, 0.12, 0.18],
        [4.30, 0.00, -0.25, -0.21, 0.18, 0.25],
        [4.90, 0.00, -0.25, -0.21, 0.18, 0.25],
        [5.20, 0.00, -0.10, -0.05, 0.06, 0.12],
        [5.45, 0.00, -0.24, -0.20, 0.22, 0.18],
        [5.70, 0.00, -0.06, -0.03, 0.05, 0.04],
        [6.00, 0.00, -0.22, -0.16, 0.19, 0.23],
        [6.50, 0.00, -0.20, -0.16, 0.19, 0.21],
        [7.00, 0.00, -0.17, -0.13, 0.15, 0.19],
        [7.50, 0.00, -0.13, -0.10, 0.11, 0.15],
        [8.00, 0.00, -0.10, -0.08, 0.08, 0.12],
        [8.20, 0.00, -0.20, -0.16, 0.20, 0.16],
        [8.45, 0.00, -0.24, -0.24, 0.24, 0.24],
        [9.10, 0.00, -0.24, -0.24, 0.24, 0.24],
        [9.30, 0.00, 0.00, 0.00, 0.00, 0.00],
        [9.80, 0.00, 0.00, 0.00, 0.00, 0.00],
        [10.10, 0.00, -0.20, -0.20, 0.20, 0.20],
        [10.40, 0.00, -0.20, -0.20, 0.20, 0.20],
        [10.55, 0.09, -0.20, -0.20, 0.20, 0.20],
        [10.75, 0.00, -0.20, -0.20, 0.20, 0.20],
        [11.10, 0.00, -0.24, -0.10, 0.10, 0.24],
        [11.50, 0.00, -0.24, -0.10, 0.10, 0.24],
        [11.70, 0.00, -0.05, -0.02, 0.02, 0.05],
        [12.10, 0.00, -0.24, -0.10, 0.10, 0.24],
        [12.50, 0.00, -0.22, -0.22, 0.22, 0.22],
        [13.00, 0.00, -0.18, -0.18, 0.18, 0.18],
        [13.40, 0.00, -0.14, -0.14, 0.14, 0.14],
        [13.80, 0.00, -0.10, -0.10, 0.10, 0.10],
        [14.10, 0.00, -0.24, -0.24, 0.24, 0.24],
        [14.60, 0.00, -0.24, -0.24, 0.24, 0.24],
        [14.80, 0.00, -0.12, -0.12, 0.12, 0.12],
        [15.20, 0.12, -0.12, -0.12, 0.12, 0.12],
        [15.45, 0.00, -0.12, -0.12, 0.12, 0.12],
        [15.80, 0.00, -0.24, -0.24, 0.24, 0.24],
        [16.40, 0.00, -0.24, -0.24, 0.24, 0.24],
        [16.60, 0.00, -0.03, -0.03, 0.03, 0.03],
        [17.20, 0.00, -0.03, -0.03, 0.03, 0.03],
        [17.60, 0.00, -0.20, -0.20, 0.20, 0.20],
        [18.10, 0.00, -0.20, -0.20, 0.20, 0.20],
        [18.40, 0.00, -0.08, -0.08, 0.08, 0.08],
        [18.80, 0.00, 0.00, 0.00, 0.00, 0.00],
        [20.00, 0.00, 0.00, 0.00, 0.00, 0.00],
    ],
    dtype=np.float64,
)

_INTERACTION_STRESS_LONG_FORCE_TARGETS = np.array(
    [
        [0.00, 0.00],
        [1.60, 0.40],
        [1.90, 1.00],
        [2.40, 1.00],
        [2.55, 0.08],
        [2.80, 0.85],
        [4.00, 0.35],
        [4.30, 1.00],
        [5.20, 0.25],
        [5.45, 0.90],
        [5.70, 0.10],
        [6.00, 0.85],
        [8.00, 0.45],
        [8.45, 1.00],
        [9.30, 0.00],
        [10.10, 0.75],
        [10.75, 0.50],
        [11.10, 0.95],
        [11.70, 0.12],
        [12.10, 0.90],
        [13.80, 0.35],
        [14.10, 1.00],
        [14.80, 0.40],
        [15.80, 0.95],
        [16.60, 0.05],
        [17.60, 0.80],
        [18.40, 0.20],
        [18.80, 0.00],
        [20.00, 0.00],
    ],
    dtype=np.float64,
)


SCENARIO_REGISTRY: Dict[str, ScenarioDefinition] = {
    "manual_hold": ScenarioDefinition(
        scenario_id="manual_hold",
        label="Manual Hold",
        channels=_CHANNELS_5D,
        times=_MANUAL_HOLD_KEYFRAMES[:, 0],
        values=_MANUAL_HOLD_KEYFRAMES[:, 1:],
    ),
    "lift_cycle": ScenarioDefinition(
        scenario_id="lift_cycle",
        label="Lift Cycle",
        channels=_CHANNELS_5D,
        times=_LIFT_CYCLE_KEYFRAMES[:, 0],
        values=_LIFT_CYCLE_KEYFRAMES[:, 1:],
        target_force_times=_LIFT_CYCLE_FORCE_TARGETS[:, 0],
        target_force_values=_LIFT_CYCLE_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -22.0,
            "distance": 0.58,
            "lookat": [0.0, 0.03, 0.14],
        },
    ),
    "squeeze_hold": ScenarioDefinition(
        scenario_id="squeeze_hold",
        label="Squeeze Hold",
        channels=_CHANNELS_5D,
        times=_SQUEEZE_HOLD_KEYFRAMES[:, 0],
        values=_SQUEEZE_HOLD_KEYFRAMES[:, 1:],
        target_force_times=_SQUEEZE_HOLD_FORCE_TARGETS[:, 0],
        target_force_values=_SQUEEZE_HOLD_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.52,
            "lookat": [0.0, 0.02, 0.11],
        },
    ),
    "grip_pulses": ScenarioDefinition(
        scenario_id="grip_pulses",
        label="Grip Pulses",
        channels=_CHANNELS_5D,
        times=_GRIP_PULSES_KEYFRAMES[:, 0],
        values=_GRIP_PULSES_KEYFRAMES[:, 1:],
        target_force_times=_GRIP_PULSES_FORCE_TARGETS[:, 0],
        target_force_values=_GRIP_PULSES_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.52,
            "lookat": [0.0, 0.02, 0.11],
        },
    ),
    "interaction_stress_long": ScenarioDefinition(
        scenario_id="interaction_stress_long",
        label="Interaction Stress Long",
        channels=_CHANNELS_5D,
        times=_INTERACTION_STRESS_LONG_KEYFRAMES[:, 0],
        values=_INTERACTION_STRESS_LONG_KEYFRAMES[:, 1:],
        target_force_times=_INTERACTION_STRESS_LONG_FORCE_TARGETS[:, 0],
        target_force_values=_INTERACTION_STRESS_LONG_FORCE_TARGETS[:, 1],
        default_camera={
            "azimuth": -86.0,
            "elevation": -22.0,
            "distance": 0.56,
            "lookat": [0.0, 0.03, 0.12],
        },
    ),
}

SCENARIO_IDS: List[str] = list(SCENARIO_REGISTRY.keys())
SCENARIO_LABELS: List[str] = [SCENARIO_REGISTRY[s_id].label for s_id in SCENARIO_IDS]
SCENARIO_LABEL_TO_ID: Dict[str, str] = {
    SCENARIO_REGISTRY[s_id].label: s_id for s_id in SCENARIO_IDS
}

LEGACY_SCENARIO_ALIASES: Dict[str, str] = {
    "bench_lift": "lift_cycle",
    "bench_lift_pos": "lift_cycle",
    "bench_squeeze_hold": "squeeze_hold",
    "squeezing": "squeeze_hold",
}


def resolve_scenario_id(scenario_id: str) -> str:
    """Resolve scenario id with legacy alias support and safe fallback."""

    raw_id = str(scenario_id or "").strip()
    normalized = LEGACY_SCENARIO_ALIASES.get(raw_id, raw_id)
    if normalized in SCENARIO_REGISTRY:
        return normalized
    return "manual_hold"


def get_scenario(scenario_id: str) -> ScenarioDefinition:
    """Return scenario definition by id with alias resolution."""

    return SCENARIO_REGISTRY[resolve_scenario_id(scenario_id)]


def list_scenario_ids() -> List[str]:
    """Return ordered list of scenario identifiers."""

    return list(SCENARIO_IDS)


def list_scenario_labels() -> List[str]:
    """Return human-readable scenario labels."""

    return list(SCENARIO_LABELS)


def scenario_id_to_label(scenario_id: str) -> str:
    """Map scenario id to UI label."""

    return get_scenario(scenario_id).label


def scenario_label_to_id(label: str) -> str:
    """Map UI label back to scenario id with fallback."""

    return SCENARIO_LABEL_TO_ID.get(str(label), "manual_hold")


def default_scenario_for_xml(xml_rel_path: str) -> str:
    """Return default scenario id for a given XML path."""

    return profile_default_scenario_for_xml(xml_rel_path)


def default_camera_for_xml(xml_rel_path: str) -> Dict[str, object]:
    """Return default camera configuration for a given XML path."""

    return profile_default_camera_for_xml(xml_rel_path)


__all__ = [
    "SCENARIO_REGISTRY",
    "resolve_scenario_id",
    "get_scenario",
    "list_scenario_ids",
    "list_scenario_labels",
    "scenario_id_to_label",
    "scenario_label_to_id",
    "default_scenario_for_xml",
    "default_camera_for_xml",
]
