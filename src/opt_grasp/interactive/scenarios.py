from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np


@dataclass(frozen=True)
class ScenarioDefinition:
    scenario_id: str
    label: str
    channels: Sequence[str]
    times: np.ndarray
    values: np.ndarray
    default_camera: Optional[Dict[str, object]] = None


@dataclass(frozen=True)
class RobotBinding:
    binding_id: str
    channel_to_index: Dict[str, int]


_CHANNELS_5D = ("lift", "left_j1", "left_j2", "right_j1", "right_j2")

_MANUAL_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        [5.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_BENCH_LIFT_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, -0.035, 0.0, 0.0, 0.0, 0.0],
        [1.5, -0.035, 0.0, 0.0, 0.0, 0.0],
        [2.5, -0.035, -0.25, -0.25, 0.25, 0.25],
        [3.0, -0.035, -0.25, -0.25, 0.25, 0.25],
        [4.5, 0.10, -0.25, -0.25, 0.25, 0.25],
        [5.0, 0.10, -0.25, -0.25, 0.25, 0.25],
        [6.0, -0.035, -0.25, -0.25, 0.25, 0.25],
        [6.5, -0.035, -0.25, -0.25, 0.25, 0.25],
        [7.0, -0.035, 0.0, 0.0, 0.0, 0.0],
        [7.5, -0.035, 0.0, 0.0, 0.0, 0.0],
        [8.5, 0.00, 0.0, 0.0, 0.0, 0.0],
    ],
    dtype=np.float64,
)

_BENCH_SQUEEZE_HOLD_KEYFRAMES = np.array(
    [
        [0.0, 0.00, 0.0, 0.0, 0.0, 0.0],
        [1.0, -0.035, 0.0, 0.0, 0.0, 0.0],
        [2.2, -0.035, -0.25, -0.25, 0.25, 0.25],
        [5.8, -0.035, -0.25, -0.25, 0.25, 0.25],
        [7.0, -0.035, 0.0, 0.0, 0.0, 0.0],
        [8.0, 0.00, 0.0, 0.0, 0.0, 0.0],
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
    "bench_lift": ScenarioDefinition(
        scenario_id="bench_lift",
        label="Bench Lift",
        channels=_CHANNELS_5D,
        times=_BENCH_LIFT_KEYFRAMES[:, 0],
        values=_BENCH_LIFT_KEYFRAMES[:, 1:],
        default_camera={
            "azimuth": -90.0,
            "elevation": -22.0,
            "distance": 0.58,
            "lookat": [0.0, 0.03, 0.14],
        },
    ),
    "bench_squeeze_hold": ScenarioDefinition(
        scenario_id="bench_squeeze_hold",
        label="Bench Squeeze Hold",
        channels=_CHANNELS_5D,
        times=_BENCH_SQUEEZE_HOLD_KEYFRAMES[:, 0],
        values=_BENCH_SQUEEZE_HOLD_KEYFRAMES[:, 1:],
        default_camera={
            "azimuth": -90.0,
            "elevation": -18.0,
            "distance": 0.52,
            "lookat": [0.0, 0.02, 0.11],
        },
    ),
}


ROBOT_BINDINGS: Dict[str, RobotBinding] = {
    "pincer_5d": RobotBinding(
        binding_id="pincer_5d",
        channel_to_index={
            "lift": 0,
            "left_j1": 1,
            "left_j2": 2,
            "right_j1": 3,
            "right_j2": 4,
        },
    )
}


def get_scenario(scenario_id: str) -> ScenarioDefinition:
    return SCENARIO_REGISTRY.get(scenario_id, SCENARIO_REGISTRY["manual_hold"])


def list_scenario_ids() -> List[str]:
    return list(SCENARIO_REGISTRY.keys())


def list_scenario_labels() -> List[str]:
    return [SCENARIO_REGISTRY[s_id].label for s_id in list_scenario_ids()]


def scenario_id_to_label(scenario_id: str) -> str:
    return get_scenario(scenario_id).label


def scenario_label_to_id(label: str) -> str:
    for s_id, scenario in SCENARIO_REGISTRY.items():
        if scenario.label == label:
            return s_id
    return "manual_hold"


def default_scenario_for_xml(xml_rel_path: str) -> str:
    xml_lower = str(xml_rel_path or "").lower()
    if "lifting" in xml_lower:
        return "bench_lift"
    return "manual_hold"


def infer_robot_binding(xml_rel_path: str, nu: int) -> Optional[RobotBinding]:
    xml_lower = str(xml_rel_path or "").lower()
    if "pincer" in xml_lower and nu >= 5:
        return ROBOT_BINDINGS["pincer_5d"]
    if nu >= 5:
        return RobotBinding(
            binding_id="generic_5d",
            channel_to_index={
                "lift": 0,
                "left_j1": 1,
                "left_j2": 2,
                "right_j1": 3,
                "right_j2": 4,
            },
        )
    return None


class ScenarioPlayer:
    def __init__(self):
        self.scenario_id = "manual_hold"
        self.scenario: ScenarioDefinition = SCENARIO_REGISTRY["manual_hold"]
        self.binding: Optional[RobotBinding] = None
        self.nu: int = 0

    def configure(self, scenario_id: str, xml_rel_path: str, nu: int):
        self.scenario_id = scenario_id if scenario_id in SCENARIO_REGISTRY else "manual_hold"
        self.scenario = SCENARIO_REGISTRY[self.scenario_id]
        self.binding = infer_robot_binding(xml_rel_path=xml_rel_path, nu=nu)
        self.nu = int(nu)

    def sample(self, t: float) -> np.ndarray:
        action = np.zeros(max(0, self.nu), dtype=np.float64)
        if self.binding is None or self.nu <= 0:
            return action

        for col_idx, channel in enumerate(self.scenario.channels):
            if channel not in self.binding.channel_to_index:
                continue
            act_idx = int(self.binding.channel_to_index[channel])
            if act_idx < 0 or act_idx >= self.nu:
                continue
            action[act_idx] = float(np.interp(t, self.scenario.times, self.scenario.values[:, col_idx]))

        return action
