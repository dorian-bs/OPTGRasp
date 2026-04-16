"""Run MuJoCo indentation simulation replicating the experimental protocol.

Role in runtime architecture:
    Drives a MuJoCo indentation scene through a controlled position ramp
    (matching the experimental 0.2 mm steps) using the same XML injection
    pipeline and PinchTaskEnv observation pipeline as the production simulator.
Key collaborators:
    - ``robot_grasp.config.xml.builder.build_active_xml`` (tip injection)
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv`` (observation pipeline)
    - ``experimental_data.ExperimentalRun`` (target protocol to replicate)
Invariants and safety constraints:
    - Simulation timestep and settling must be deterministic.
    - Tip geometry and contact parameters match production via shared injection.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import mujoco
import mujoco.viewer
import numpy as np

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.config.xml.builder import build_active_xml
from robot_grasp.simulator.pinch_task import PinchTaskEnv

logger = logging.getLogger(__name__)

_DEFAULT_SCENE_PATH = Path(__file__).parent / "indentation_scene.xml"

# Physics steps to settle at each indentation depth before recording.
_SETTLE_STEPS = 100

# Touch sensor name matching the XML scene and injection convention.
_TOUCH_SENSOR_NAME = "tactile_left_tip"
_DEPTH_SENSOR_NAME = "indenter_depth"


@dataclass(frozen=True)
class IndentationResult:
    """Result from one simulated indentation sweep."""

    sensor_family: str
    positions_mm: np.ndarray
    forces_n: np.ndarray
    sensor_readings: np.ndarray
    times_s: np.ndarray
    dt: float


def _build_env(
    sensor_config: str | Mapping[str, Any],
    scene_xml_path: Path,
) -> tuple[PinchTaskEnv, str]:
    """Build a PinchTaskEnv with injected tip geometry via the production pipeline.

    Returns (env, family_str).
    """
    if isinstance(sensor_config, str):
        family_str = sensor_config
        full_sensor_config: dict[str, Any] = {_TOUCH_SENSOR_NAME: {"model": sensor_config}}
    else:
        family_str = str(sensor_config.get("model", "N1"))
        full_sensor_config = {_TOUCH_SENSOR_NAME: dict(sensor_config)}

    # Use the same build_active_xml pipeline as production:
    # parses XML -> filters sensors -> injects tip blocks -> returns XML string.
    active_sensors = [_TOUCH_SENSOR_NAME, _DEPTH_SENSOR_NAME]
    xml_string = build_active_xml(
        base_xml_path=str(scene_xml_path),
        active_sensors=active_sensors,
        sensor_config=full_sensor_config,
    )

    env = PinchTaskEnv(
        xml_string=xml_string,
        sensor_config=full_sensor_config,
        xml_path=str(scene_xml_path),
        sensor_saturation_limits_enabled=True,
        load_from_path=False,
    )
    return env, family_str


def _read_sensors_via_env(env: PinchTaskEnv) -> tuple[float, float]:
    """Read touch force and sensor model output through the full env observation pipeline.

    Returns (touch_force_n, sensor_reading).
    """
    obs = env._get_observations()

    # The touch sensor reading is the processed value from the sensor model.
    sensor_reading = obs.get(_TOUCH_SENSOR_NAME, 0.0)
    if isinstance(sensor_reading, np.ndarray):
        sensor_reading = float(np.mean(sensor_reading))
    else:
        sensor_reading = float(sensor_reading)

    # The ideal force is the raw MuJoCo contact force before sensor processing.
    ideal_forces = obs.get("__ideal_forces__", {})
    touch_force = float(ideal_forces.get(_TOUCH_SENSOR_NAME, 0.0))

    return touch_force, sensor_reading


def _build_position_profile_mm(
    max_depth_mm: float,
    step_mm: float = 0.2,
    include_unload: bool = True,
) -> np.ndarray:
    """Build a triangular position ramp matching the experimental protocol."""
    loading = np.arange(0.0, max_depth_mm + step_mm * 0.5, step_mm)
    if not include_unload:
        return loading
    unloading = loading[-2::-1]
    return np.concatenate([loading, unloading])


def _run_sweep(
    env: PinchTaskEnv,
    family_str: str,
    positions_mm: np.ndarray,
    settle_steps: int,
    max_force_n: float | None = None,
    visualize: bool = False,
    probe_z: float = 0.068,
) -> IndentationResult:
    """Drive the env through a position profile and record observations.

    Args:
        visualize: If True, open MuJoCo viewer and render each step in real-time.
        probe_z: World Z coordinate for the indenter body origin (meters).
            At ctrl=0 the probe bottom sits at ``probe_z - 0.008`` (half-height).
            Tune with ``--probe-z`` to place it just above the fingertip surface.
            Default 0.068 puts the probe bottom at z=0.060 (fingertip cap level).
    """
    env.reset()

    # Reposition the indenter body so the probe starts at the desired Z.
    indenter_body_id = mujoco.mj_name2id(env.model, mujoco.mjtObj.mjOBJ_BODY, "indenter")
    env.model.body_pos[indenter_body_id, 2] = probe_z
    mujoco.mj_forward(env.model, env.data)

    viewer = None
    if visualize:
        viewer = mujoco.viewer.launch_passive(env.model, env.data)
        # Point camera at the fingertip contact zone.
        viewer.cam.lookat[:] = [0.0, 0.0, 0.06]
        viewer.cam.distance = 0.12
        viewer.cam.azimuth = 135.0
        viewer.cam.elevation = -25.0

    n_points = len(positions_mm)
    recorded_forces_n = np.zeros(n_points, dtype=np.float64)
    recorded_readings = np.zeros(n_points, dtype=np.float64)
    recorded_times_s = np.zeros(n_points, dtype=np.float64)
    dt = env.model.opt.timestep

    truncated_at: int | None = None

    for idx, target_depth_mm in enumerate(positions_mm):
        target_depth_m = max(0.0, target_depth_mm / 1000.0)
        action = np.zeros(env.model.nu, dtype=np.float64)
        action[0] = target_depth_m

        # Settle at this position using step_physics for efficiency.
        env.step_physics(action=action, nstep=settle_steps)

        if viewer is not None:
            viewer.sync()
            time.sleep(0.05)

        # Read through the full observation pipeline.
        touch_force, sensor_reading = _read_sensors_via_env(env)

        recorded_forces_n[idx] = touch_force
        recorded_readings[idx] = sensor_reading
        recorded_times_s[idx] = env.data.time

        # Force limit check (loading phase only).
        if max_force_n is not None and touch_force > max_force_n and idx < n_points // 2:
            truncated_at = idx + 1
            log_event(
                logger, logging.INFO, "force_limit_reached",
                f"Force limit {max_force_n} N exceeded at {target_depth_mm} mm",
            )
            break

    if viewer is not None:
        viewer.close()

    if truncated_at is not None:
        positions_mm = positions_mm[:truncated_at]
        recorded_forces_n = recorded_forces_n[:truncated_at]
        recorded_readings = recorded_readings[:truncated_at]
        recorded_times_s = recorded_times_s[:truncated_at]

    return IndentationResult(
        sensor_family=family_str,
        positions_mm=positions_mm.copy(),
        forces_n=recorded_forces_n,
        sensor_readings=recorded_readings,
        times_s=recorded_times_s,
        dt=dt,
    )


def run_indentation(
    sensor_config: str | Mapping[str, Any],
    *,
    max_depth_mm: float = 10.0,
    step_mm: float = 0.2,
    max_force_n: float = 6.0,
    include_unload: bool = True,
    scene_xml_path: Path | None = None,
    settle_steps: int = _SETTLE_STEPS,
    visualize: bool = False,
    probe_z: float = 0.068,
) -> IndentationResult:
    """Run a simulated indentation sweep and return force-response data.

    Args:
        sensor_config: Sensor family string (e.g. "N1") or full config dict.
        max_depth_mm: Maximum indentation depth in mm.
        step_mm: Step size in mm (default 0.2, matching experimental protocol).
        max_force_n: Force limit — stop loading if exceeded (paper: 6 N normal).
        include_unload: Whether to include the unloading (retraction) phase.
        scene_xml_path: Path to MuJoCo XML scene. Defaults to bundled scene.
        settle_steps: Physics steps to settle at each position before recording.
        probe_z: Indenter body Z position in meters (tune with --probe-z).

    Returns:
        IndentationResult with position, force, and sensor reading arrays.
    """
    scene_path = scene_xml_path or _DEFAULT_SCENE_PATH
    if not scene_path.exists():
        raise FileNotFoundError(f"Scene XML not found: {scene_path}")

    env, family_str = _build_env(sensor_config, scene_path)

    log_event(
        logger, logging.INFO, "indentation_sim_start",
        f"Starting indentation sim with sensor={family_str}",
        max_depth_mm=max_depth_mm, step_mm=step_mm, max_force_n=max_force_n,
    )

    positions_mm = _build_position_profile_mm(max_depth_mm, step_mm, include_unload)
    result = _run_sweep(env, family_str, positions_mm, settle_steps, max_force_n if not include_unload else None, visualize=visualize, probe_z=probe_z)

    log_event(
        logger, logging.INFO, "indentation_sim_done",
        f"Indentation sim complete: {len(result.positions_mm)} points recorded",
    )
    return result


def run_indentation_from_experimental(
    sensor_config: str | Mapping[str, Any],
    positions_mm: np.ndarray,
    *,
    scene_xml_path: Path | None = None,
    settle_steps: int = _SETTLE_STEPS,
    visualize: bool = False,
    probe_z: float = 0.068,
) -> IndentationResult:
    """Run indentation using the exact position profile from experimental data.

    Replays the experimental position sequence through the simulation using
    the full production pipeline, ensuring point-by-point correspondence.

    Args:
        sensor_config: Sensor family or config dict.
        positions_mm: 1-D array of experimental indentation positions in mm.
        scene_xml_path: Optional scene XML override.
        settle_steps: Physics steps per position.

    Returns:
        IndentationResult with the same position array as experimental data.
    """
    scene_path = scene_xml_path or _DEFAULT_SCENE_PATH
    if not scene_path.exists():
        raise FileNotFoundError(f"Scene XML not found: {scene_path}")

    env, family_str = _build_env(sensor_config, scene_path)
    positions_mm = np.asarray(positions_mm, dtype=np.float64).ravel()

    return _run_sweep(env, family_str, positions_mm, settle_steps, visualize=visualize, probe_z=probe_z)
