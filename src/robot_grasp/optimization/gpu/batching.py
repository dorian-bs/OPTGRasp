"""Prepare batched MJX data and extract metrics for GPU optimization evaluation.

Role in runtime architecture:
    Convert CPU-side MuJoCo models and candidate parameters into JAX
    arrays suitable for vmapped simulation.  Provide metric extraction
    helpers that read force sensor values from batched ``mjx.Data``.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator.GpuBatchEvaluator`` (caller)
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv`` (model compilation)
    - ``robot_grasp.robotics.sensing.calibration`` (material → solref/solimp)
Invariants and safety constraints:
    - Material parameter injection modifies CPU model copies only —
      the original cached model is never mutated.
    - Batch dimension is always axis 0 in returned arrays.
"""

from __future__ import annotations

import logging
from typing import Any

import mujoco
import numpy as np

from robot_grasp.config.runtime_logging import log_event

logger = logging.getLogger(__name__)

__all__ = [
    "compile_model_from_xml",
    "prepare_batched_mjx_data",
    "resolve_touch_sensor_address",
    "resolve_ctrl_index",
    "resolve_sensor_family",
    "load_a2_weights_jax",
    "resolve_site_id",
]


def compile_model_from_xml(xml_path: str) -> mujoco.MjModel:
    """Compile a MuJoCo model from an XML file path.

    Args:
        xml_path: Filesystem path to the MuJoCo XML scene.

    Returns:
        Compiled ``MjModel`` instance.
    """
    return mujoco.MjModel.from_xml_path(str(xml_path))


def resolve_touch_sensor_address(
    model: mujoco.MjModel,
    sensor_names: list[str],
) -> list[tuple[int, int]]:
    """Find the sensordata address and dimension for each named touch sensor.

    Args:
        model: Compiled MuJoCo model.
        sensor_names: List of sensor names to resolve.

    Returns:
        List of ``(address, dimension)`` tuples.  Returns empty list
        entries for sensors not found (logged as warnings).
    """
    result: list[tuple[int, int]] = []
    for name in sensor_names:
        sid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, name)
        if sid < 0:
            log_event(logger, logging.WARNING, "sensor_not_found",
                      f"Touch sensor '{name}' not found in model")
            result.append((0, 0))
            continue
        adr = model.sensor_adr[sid]
        dim = model.sensor_dim[sid]
        result.append((int(adr), int(dim)))
    return result


def resolve_ctrl_index(model: mujoco.MjModel, actuator_name: str | None = None) -> int:
    """Find the control index for the grip actuator.

    Args:
        model: Compiled MuJoCo model.
        actuator_name: Optional actuator name.  When ``None``, returns 0
            (first actuator).

    Returns:
        Integer index into ``data.ctrl``.
    """
    if actuator_name is None:
        return 0
    aid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_ACTUATOR, actuator_name)
    return max(0, int(aid))


def prepare_batched_mjx_data(
    model: mujoco.MjModel,
    batch_size: int,
) -> tuple[Any, Any]:
    """Transfer model to GPU and create a batch of initial MJX data states.

    Args:
        model: Compiled CPU-side MuJoCo model.
        batch_size: Number of parallel environments.

    Returns:
        Tuple of ``(mjx_model, batched_mjx_data)`` where the data has
        batch dimension 0 across all leaf arrays.
    """
    import jax
    import jax.numpy as jnp
    from mujoco import mjx

    mjx_model = mjx.put_model(model)

    # Create single initial state
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    mjx_data_single = mjx.put_data(model, data)

    # Replicate across batch dimension
    batched_data = jax.tree.map(
        lambda x: jnp.broadcast_to(x[None], (batch_size,) + x.shape).copy(),
        mjx_data_single,
    )
    return mjx_model, batched_data


def apply_candidate_ctrl_params(
    candidate: dict[str, Any],
) -> dict[str, float]:
    """Extract controller-relevant numeric parameters from a candidate dict.

    Args:
        candidate: Optimization candidate dictionary.

    Returns:
        Dict of controller parameters with defaults filled in.
    """
    from robot_grasp.robotics.control import defaults as ctrl_defaults

    return {
        "controller_type": str(candidate.get("controller_type", "PID")),
        "pid_kp": float(candidate.get("pid_kp", ctrl_defaults.DEFAULT_PID_KP)),
        "pid_ki": float(candidate.get("pid_ki", ctrl_defaults.DEFAULT_PID_KI)),
        "pid_kd": float(candidate.get("pid_kd", ctrl_defaults.DEFAULT_PID_KD)),
        "mpc_q": float(candidate.get("mpc_q", ctrl_defaults.DEFAULT_MPC_Q)),
        "mpc_r": float(candidate.get("mpc_r", ctrl_defaults.DEFAULT_MPC_R)),
        "mpc_lf": float(candidate.get("mpc_lf", ctrl_defaults.DEFAULT_MPC_LF)),
        "mpc_ld": float(candidate.get("mpc_ld", ctrl_defaults.DEFAULT_MPC_LD)),
        "mpc_horizon": int(candidate.get("mpc_horizon", ctrl_defaults.DEFAULT_MPC_HORIZON)),
        "target_force": float(candidate.get("target_force", 1.5)),
        "output_limit": float(candidate.get("output_limit", ctrl_defaults.DEFAULT_OUT_LIMIT)),
        "max_velocity": float(candidate.get("max_velocity", ctrl_defaults.DEFAULT_MAX_VEL)),
    }


def resolve_sensor_family(sensor_config: dict[str, Any] | None) -> str:
    """Determine sensor family name from a sensor configuration dict.

    Args:
        sensor_config: Sensor config dict with a ``model`` key, or None.

    Returns:
        Uppercase family string: "IDEAL", "P1", "N1", or "A2".
    """
    if not isinstance(sensor_config, dict):
        return "IDEAL"
    raw = str(sensor_config.get("model", "ideal")).strip().upper()
    if raw in ("P1", "N1", "A2"):
        return raw
    return "IDEAL"


def load_a2_weights_jax(
    artifact_path: str | None,
) -> tuple[list[Any], list[Any]]:
    """Load A2 surrogate MLP weights from NPZ and convert to JAX arrays.

    Args:
        artifact_path: Path to ``.npz`` weight file, or None.

    Returns:
        Tuple of (weights_list, biases_list) as JAX arrays.
        Returns empty lists when artifact is unavailable.
    """
    import jax.numpy as jnp

    if artifact_path is None:
        return [], []

    from pathlib import Path
    path = Path(artifact_path)
    if not path.exists():
        log_event(logger, logging.WARNING, "a2_artifact_missing",
                  f"A2 artifact not found: {artifact_path}")
        return [], []

    try:
        payload = np.load(str(path))
    except (OSError, ValueError) as exc:
        log_event(logger, logging.WARNING, "a2_artifact_load_failed", str(exc))
        return [], []

    weights: list[Any] = []
    biases: list[Any] = []
    idx = 0
    while True:
        w_key = f"weights_{idx}"
        b_key = f"biases_{idx}"
        if w_key not in payload or b_key not in payload:
            break
        w = np.asarray(payload[w_key], dtype=np.float32)
        b = np.asarray(payload[b_key], dtype=np.float32).reshape(-1)
        if w.ndim != 2 or b.ndim != 1 or w.shape[1] != b.shape[0]:
            break
        weights.append(jnp.array(w))
        biases.append(jnp.array(b))
        idx += 1

    if weights and weights[0].shape[0] != 3:
        log_event(logger, logging.WARNING, "a2_artifact_bad_input_dim",
                  f"Expected input dim 3, got {weights[0].shape[0]}")
        return [], []

    return weights, biases


def resolve_site_id(
    model: mujoco.MjModel,
    site_name: str | None,
) -> int:
    """Find the site ID for contact context extraction.

    Args:
        model: Compiled MuJoCo model.
        site_name: Site name to look up, or None for index 0.

    Returns:
        Integer site ID (0 if not found or None).
    """
    if site_name is None:
        return 0
    sid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, site_name)
    return max(0, int(sid))


def extract_batch_force_metrics(
    sensordata_batch: Any,
    sensor_adr: int,
    sensor_dim: int,
) -> Any:
    """Extract force sensor readings from batched sensordata.

    Args:
        sensordata_batch: JAX array of shape ``(batch, n_sensordata)``.
        sensor_adr: Start address in sensordata.
        sensor_dim: Number of elements for this sensor.

    Returns:
        JAX array of shape ``(batch,)`` with the scalar force reading
        (sum of absolute values when ``sensor_dim > 1``).
    """
    import jax.numpy as jnp

    raw = sensordata_batch[:, sensor_adr: sensor_adr + sensor_dim]
    if sensor_dim == 1:
        return raw[:, 0]
    return jnp.sum(jnp.abs(raw), axis=1)
