"""GPU-accelerated batch evaluation for optimization via MuJoCo MJX.

Role in runtime architecture:
    Provide an optional GPU backend for CMA-ES candidate evaluation using
    JAX-based batched physics stepping.  Falls back gracefully when JAX,
    MJX, or a GPU device is unavailable.
Key collaborators:
    - ``robot_grasp.optimization.gpu.evaluator.GpuBatchEvaluator``
    - ``robot_grasp.optimization.gpu.availability``
Invariants and safety constraints:
    - All JAX imports are deferred — this package is importable without JAX.
"""

from robot_grasp.optimization.gpu.availability import (
    gpu_device_info,
    is_gpu_available,
    is_mjx_available,
)

__all__ = [
    "is_mjx_available",
    "is_gpu_available",
    "gpu_device_info",
]
