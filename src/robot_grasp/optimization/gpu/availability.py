"""Lazy detection of JAX, MJX, and GPU hardware availability.

Role in runtime architecture:
    Gate GPU-accelerated optimization paths at runtime without hard
    dependencies on JAX or MuJoCo MJX.  All probe functions cache their
    result after the first call so repeated checks are free.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator.GpuBatchEvaluator`` (consumer)
    - ``robot_grasp.ui.dashboard.interaction.layout`` (UI checkbox enablement)
Invariants and safety constraints:
    - Never import JAX or MJX at module level — all imports are deferred.
    - Probe functions never raise; they return False on any failure.
"""

from __future__ import annotations

import contextlib
import io
import logging
from typing import Any

from robot_grasp.config.runtime_logging import log_event

logger = logging.getLogger(__name__)

__all__ = [
    "is_mjx_available",
    "is_gpu_available",
    "gpu_device_info",
]

_mjx_available: bool | None = None
_gpu_available: bool | None = None


def is_mjx_available() -> bool:
    """Return True when both JAX and mujoco.mjx can be imported."""
    global _mjx_available
    if _mjx_available is not None:
        return _mjx_available
    try:
        import jax  # noqa: F401
        import jaxopt  # noqa: F401
        # mujoco.mjx.warp.__init__ uses bare print() for optional warp
        # imports — suppress that noise so it doesn't pollute app output.
        with contextlib.redirect_stdout(io.StringIO()):
            from mujoco import mjx  # noqa: F401

        _mjx_available = True
    except ImportError:
        _mjx_available = False
    return _mjx_available


def is_gpu_available() -> bool:
    """Return True when JAX detects at least one GPU device."""
    global _gpu_available
    if _gpu_available is not None:
        return _gpu_available
    if not is_mjx_available():
        _gpu_available = False
        return False
    try:
        import jax

        devices = jax.devices("gpu")
        _gpu_available = len(devices) > 0
    except (RuntimeError, ImportError):
        _gpu_available = False
    return _gpu_available


def gpu_device_info() -> dict[str, Any]:
    """Return a summary dict of JAX/MJX versions and GPU device name.

    Returns an empty dict when the GPU stack is not available.
    """
    if not is_gpu_available():
        return {}
    try:
        import jax
        import jaxopt
        from mujoco import mjx

        devices = jax.devices("gpu")
        device = devices[0] if devices else None
        return {
            "jax_version": str(jax.__version__),
            "jaxopt_version": str(jaxopt.__version__),
            "mjx_available": True,
            "gpu_device": str(device) if device else "none",
            "gpu_count": len(devices),
        }
    except (ImportError, RuntimeError, AttributeError) as exc:
        log_event(logger, logging.DEBUG, "gpu_device_info_failed", str(exc))
        return {}


def reset_availability_cache() -> None:
    """Clear cached probe results.  Useful for testing."""
    global _mjx_available, _gpu_available
    _mjx_available = None
    _gpu_available = None
