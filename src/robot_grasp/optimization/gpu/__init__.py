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

LIMITATIONS (GPU/CPU parity gaps — do NOT treat GPU output as authoritative):
    The GPU backend currently diverges from the CPU evaluator in several
    realism-critical ways.  See ``docs/prompt-packs/gpu-cpu-parity-2026-04-09/``
    for the full catalogue and remediation prompts.  Known gaps:

    1. Force-intent state machine — GPU runs raw tracking only; the
       PRECONTACT → TRACK → RELEASE phases used by ``ForceIntentPolicy`` on
       CPU are not modelled.
    2. Scenario trajectory replay — GPU uses a fixed target force; CPU
       interpolates time-varying keyframes via ``np.interp``.
    3. Fitness metrics — ``mean_abs_ideal_input_gap``, ``std_abs_error``, and
       ``mean_abs_consecutive_diff`` are hard-coded to 0.0 in the GPU path.
    4. MPC constraints — GPU uses a simplified box-constrained QP; CPU adds
       anti-slip minimum force, cumulative bounds, soft contact mode, and
       DT-scaled observer gains.
    5. Candidate parameter application — GPU reads PID/MPC gains only; CPU
       additionally applies controller_type, input filters, sampling_rate_hz,
       material properties, and force-intent tuning.

    A dedicated parity pass will close these gaps.  Until then, treat GPU
    fitness as a coarse pre-filter and validate winners on CPU.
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
