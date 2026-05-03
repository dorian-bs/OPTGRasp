---
type: doc
status: active
updated: 2026-05-03
tags: [design, optimization, gpu, jax, mjx]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | [Module Map](module-map.md) | [Control](control-system.md) | [Sensors](sensor-modeling.md) | [UI](ui-subsystem.md) | [Optimization](optimization-engine.md) | **GPU Acceleration**

# GPU Acceleration

Optional JAX/MJX acceleration path for optimization workflows.

## What This Surface Is

The GPU implementation lives under `robot_grasp/optimization/gpu/` and exists
to accelerate batch evaluation work, not to replace the default CPU runtime.

Current modules:

- `availability.py` - lazy JAX/MJX/GPU probing and device metadata.
- `batching.py` - candidate batching helpers for accelerated evaluation.
- `contact_jax.py` - contact-side JAX helpers.
- `pid_jax.py` and `mpc_jax.py` - controller-side JAX implementations.
- `sensors_jax.py` - sensor-side JAX implementation hooks.
- `evaluator.py` - GPU batch evaluator surface.

The default reference behavior remains the CPU path documented in
[Optimization Engine](optimization-engine.md).

## Availability Contract

The availability probes are intentionally conservative:

1. `is_mjx_available()` returns true only when `jax`, `jaxopt`, and
   `mujoco.mjx` can all be imported.
2. `is_gpu_available()` additionally requires at least one JAX GPU device.
3. Both checks cache their result after the first probe.
4. Probe failures never raise; they degrade to `False`.
5. `gpu_device_info()` returns a version and device summary when the stack is
   available, otherwise an empty dict.

This keeps optional acceleration from becoming a hard dependency for normal UI,
headless optimization, or test workflows.

## Operational Status

The GPU path is intentionally quarantined.

- `CLAUDE.md` explicitly forbids edits under `optimization/gpu/` without
  direct instruction.
- Known CPU/GPU parity issues still exist.
- Availability checks are lazy so environments without JAX or MJX do not fail
  at import time.
- UI surfaces may use the availability probes to enable or disable GPU-related
  controls.

Treat the CPU path as canonical until a workflow explicitly requires GPU
validation.

## Known CPU and GPU Parity Gaps

The GPU backend is currently useful as a coarse acceleration surface, not as an
authoritative physics or control reference. Documented gaps include:

1. Force-intent phases are simplified; the GPU path does not model the full
   `PRECONTACT -> TRACK -> RELEASE` state machine used on CPU.
2. Scenario replay is simplified; GPU evaluation does not yet match the CPU
   time-varying keyframe replay path.
3. Several fitness metrics are incomplete on GPU and may report zeros where the
   CPU evaluator computes real values.
4. MPC constraints are simplified relative to the CPU controller path.
5. Candidate application is incomplete; the CPU path applies more controller,
   filter, material, and runtime parameters than the current GPU backend.

Until parity is closed, treat GPU output as a pre-filter and validate any
interesting candidates on the CPU path before drawing conclusions.

## When To Use It

GPU acceleration is most relevant when all of the following are true:

- You are evaluating many candidates or scenarios in a batch.
- The CPU path has already been validated for the same workflow.
- You need throughput, not new behavior.
- You are prepared to compare GPU outputs against the CPU reference path.

It is not the first tool to reach for when debugging controller logic,
sensor-model realism, SharedState behavior, or UI integration.

## Validation Expectations

Before relying on GPU output, check the following:

1. CPU and GPU runs agree on controller type handling, sensor routing, and
   fitness ordering for the same candidate set.
2. Any mismatch is treated as a parity defect first, not as a performance
   tuning problem.
3. Optimization regressions are reproduced on the CPU path before changing the
   JAX implementation.
4. Winning candidates discovered on GPU are rerun on CPU before they are kept
   as optimization results or used as new defaults.

Use the standard optimization-domain tests and any focused parity checks tied
to the current investigation.

## See Also

- [Optimization Engine](optimization-engine.md) for the default headless flow.
- [Parameter Ranges](../reference/parameter-ranges.md) for optimization and
  profiling parameters.
- [Troubleshooting](../reference/troubleshooting.md) for runtime failure modes.
- [gpu-cpu-parity prompt pack](../prompt-packs/archival/gpu-cpu-parity-2026-04-09/gpu-cpu-parity-prompt-pack-2026-04-09.md)
   for the historical remediation plan.
- [Optimisation Audit 2026-04-27](../reports/optimization-audit-2026-04-27.md)
  for recent optimization subsystem analysis.