"""GPU batch evaluator for CMA-ES optimization using MuJoCo MJX.

Role in runtime architecture:
    Run batched grasp simulations on GPU via MJX for optimization
    fitness evaluation.  Replace the ProcessPoolExecutor CPU path with
    a single GPU running N environments in parallel via ``jax.vmap``.
Key collaborators:
    - ``robot_grasp.optimization.gpu.batching`` (data preparation)
    - ``robot_grasp.optimization.gpu.pid_jax`` (GPU PID controller)
    - ``robot_grasp.optimization.gpu.mpc_jax`` (GPU MPC controller)
    - ``robot_grasp.optimization.core.fitness`` (fitness scoring)
    - ``robot_grasp.ui.dashboard.analysis.orchestration`` (caller)
Invariants and safety constraints:
    - Force outputs are always bounded by output_limit.
    - Result dicts match the worker contract: {candidate, fitness, metrics}.
    - GPU errors are caught and logged; caller is responsible for fallback.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np

from robot_grasp.config.runtime_logging import log_event
from robot_grasp.optimization.core.fitness import (
    candidate_manufacturing_cost,
    compute_fitness_score,
)

logger = logging.getLogger(__name__)

__all__ = ["GpuBatchEvaluator"]


class GpuBatchEvaluator:
    """Run batched grasp simulations on GPU via MJX for optimization fitness evaluation."""

    def __init__(
        self,
        xml_path: str,
        sensor_names: list[str],
        sim_duration_s: float,
        warmup_s: float,
        target_force: float,
        controller_type: str,
        controller_params: dict[str, Any],
        fitness_weights: dict[str, float],
        sim_dt: float = 0.002,
        sensor_config: dict[str, Any] | None = None,
    ) -> None:
        """Initialize GPU evaluator with model and simulation parameters.

        Args:
            xml_path: Path to MuJoCo XML scene file.
            sensor_names: Touch sensor names to extract force from.
            sim_duration_s: Total simulation time per evaluation.
            warmup_s: Initial warmup time excluded from fitness.
            target_force: Force setpoint for controller.
            controller_type: "PID" or "MPC".
            controller_params: Controller gain parameters dict.
            fitness_weights: Weight dict for ``compute_fitness_score``.
            sim_dt: MuJoCo timestep in seconds.
            sensor_config: Sensor configuration dict with ``model`` key
                (e.g. ``{"model": "N1", ...}``).  When None, ideal
                pass-through is used.
        """
        import jax
        import jax.numpy as jnp
        from mujoco import mjx

        from robot_grasp.optimization.gpu.batching import (
            compile_model_from_xml,
            load_a2_weights_jax,
            prepare_batched_mjx_data,
            resolve_ctrl_index,
            resolve_sensor_family,
            resolve_site_id,
            resolve_touch_sensor_address,
        )

        self._jax = jax
        self._jnp = jnp
        self._mjx = mjx

        self._xml_path = xml_path
        self._sim_duration_s = float(sim_duration_s)
        self._warmup_s = float(warmup_s)
        self._target_force = float(target_force)
        self._controller_type = str(controller_type).upper()
        self._controller_params = dict(controller_params)
        self._fitness_weights = dict(fitness_weights)
        self._sim_dt = float(sim_dt)

        # Compile model and resolve sensor/actuator addresses
        self._mj_model = compile_model_from_xml(xml_path)
        self._sensor_addrs = resolve_touch_sensor_address(self._mj_model, sensor_names)
        self._ctrl_idx = resolve_ctrl_index(self._mj_model)

        # Compute total steps
        self._total_steps = int(self._sim_duration_s / self._sim_dt)
        self._warmup_steps = int(self._warmup_s / self._sim_dt)
        self._eval_steps = max(1, self._total_steps - self._warmup_steps)

        # JIT-compile the step functions
        self._jit_step = jax.jit(mjx.step)
        self._vmapped_step = jax.jit(jax.vmap(mjx.step, in_axes=(None, 0)))

        # --- Sensor model setup ---
        self._sensor_family = resolve_sensor_family(sensor_config)
        self._sensor_config = dict(sensor_config) if sensor_config else {}
        self._setup_sensor_pipeline(jnp)

        # Resolve site ID for contact context extraction (N1/A2)
        site_name = sensor_names[0] if sensor_names else None
        self._site_id = resolve_site_id(self._mj_model, site_name)

        # Tip geometry for surface projection (A2)
        from robot_grasp.robotics.sensing.geometry import (
            sensor_surface_half_length_m,
            sensor_tip_radius_m,
        )
        self._tip_radius_m = float(sensor_tip_radius_m(self._sensor_config))
        self._surface_half_length_m = float(
            sensor_surface_half_length_m(self._sensor_config)
        )

        log_event(logger, logging.INFO, "gpu_evaluator_init",
                  f"GPU evaluator: {self._total_steps} steps, "
                  f"{self._warmup_steps} warmup, dt={self._sim_dt}, "
                  f"sensor={self._sensor_family}")

    def _setup_sensor_pipeline(self, jnp: Any) -> None:
        """Configure sensor step function, parameters, and initial state."""
        from robot_grasp.optimization.gpu.sensors_jax import (
            a2_init, a2_step, pack_a2_params,
            ideal_init, ideal_step, pack_ideal_params,
            n1_init, n1_step, pack_n1_params,
            p1_init, p1_step, pack_p1_params,
        )
        from robot_grasp.optimization.gpu.batching import load_a2_weights_jax

        cfg = self._sensor_config
        family = self._sensor_family

        self._a2_weights: list[Any] = []
        self._a2_biases: list[Any] = []

        if family == "P1":
            self._sensor_step_fn = p1_step
            self._sensor_init_fn = p1_init
            self._sensor_params = pack_p1_params(
                young_modulus_pa=float(cfg.get("young_modulus_pa", 3.2e4)),
                compliance_reference_pa=float(cfg.get("compliance_reference_pa", 1.4e4)),
                reference_frequency_hz=float(cfg.get("reference_frequency_hz", 500.0)),
                contact_frequency_hz=float(cfg.get("contact_frequency_hz", 500.0)),
                hysteresis_loss_fraction=float(cfg.get("hysteresis_loss_fraction", 0.12)),
                saturation_ceiling_n=float(cfg.get("saturation_ceiling_n", 20.0)),
                min_force_n=float(cfg.get("min_force_n", -1e30)),
                max_force_n=float(cfg.get("max_force_n", 1e30)),
            )
        elif family == "N1":
            self._sensor_step_fn = n1_step
            self._sensor_init_fn = n1_init
            self._sensor_params = pack_n1_params(
                stiffness_n_per_m=float(cfg.get("stiffness_n_per_m", 3000.0)),
                voltage_bias_v=float(cfg.get("voltage_bias_v", 0.0)),
                voltage_gain_v_per_m=float(cfg.get("voltage_gain_v_per_m", 3000.0)),
                voltage_quadratic_v_per_m2=float(cfg.get("voltage_quadratic_v_per_m2", 0.0)),
                min_voltage_v=float(cfg.get("min_voltage_v", 0.0)),
                max_voltage_v=float(cfg.get("max_voltage_v", 1e30)),
                depth_force_consistency_ratio=float(cfg.get("depth_force_consistency_ratio", 1.05)),
                depth_force_blend=float(cfg.get("depth_force_blend", 0.9)),
                depth_dynamics_tau_s=float(cfg.get("depth_dynamics_tau_s", 0.02)),
            )
        elif family == "A2":
            self._sensor_step_fn = a2_step
            self._sensor_init_fn = a2_init
            self._sensor_params = pack_a2_params(
                input_scale_xy_m=float(cfg.get("input_scale_xy_m", 0.01)),
                input_scale_depth_m=float(cfg.get("input_scale_depth_m", 0.004)),
                output_scale=float(cfg.get("output_scale", 1.0)),
                force_to_depth_m_per_n=float(cfg.get("force_to_depth_m_per_n", 3e-4)),
                max_force_n=float(cfg.get("max_force_n", 20.0)),
                min_scalar_output=float(cfg.get("min_scalar_output", -1e30)),
                max_scalar_output=float(cfg.get("max_scalar_output", 1e30)),
                output_dim=int(cfg.get("output_dim", 32)),
            )
            artifact = cfg.get("artifact_path", None)
            self._a2_weights, self._a2_biases = load_a2_weights_jax(artifact)
        else:
            self._sensor_step_fn = ideal_step
            self._sensor_init_fn = ideal_init
            self._sensor_params = pack_ideal_params(
                min_force_n=float(cfg.get("min_force_n", -1e30)),
                max_force_n=float(cfg.get("max_force_n", 1e30)),
            )

    def evaluate_batch(
        self,
        candidates: list[dict[str, Any]],
        scenario_pool: list[str],
    ) -> list[dict[str, Any]]:
        """Evaluate a batch of candidates in parallel on GPU.

        Args:
            candidates: List of candidate parameter dicts.
            scenario_pool: Available scenario IDs (first is used).

        Returns:
            List of result dicts with ``candidate``, ``fitness``, and
            ``metrics`` keys, matching the worker result contract.
        """
        jnp = self._jnp
        batch_size = len(candidates)
        if batch_size == 0:
            return []

        wall_start = time.perf_counter()

        try:
            results = self._run_batched_simulation(candidates, batch_size)
        except (RuntimeError, ValueError, TypeError) as exc:
            log_event(logger, logging.ERROR, "gpu_batch_failed", str(exc))
            return [
                {
                    "candidate": dict(c),
                    "fitness": float("-inf"),
                    "metrics": {"gpu_error": str(exc)},
                }
                for c in candidates
            ]

        wall_elapsed = time.perf_counter() - wall_start

        # Score each candidate using CPU fitness function
        output: list[dict[str, Any]] = []
        for i, candidate in enumerate(candidates):
            force_errors = np.asarray(results["force_errors"][i])
            overshoots = np.asarray(results["overshoots"][i])
            command_efforts = np.asarray(results["command_efforts"][i])

            fitness, metrics = compute_fitness_score(
                force_errors=force_errors.tolist(),
                ideal_input_gaps=[0.0] * len(force_errors),
                overshoots=overshoots.tolist(),
                command_efforts=command_efforts.tolist(),
                controller_compute_ms_values=[0.0],
                weights=self._fitness_weights,
                manufacturing_cost_usd=candidate_manufacturing_cost(candidate),
            )

            metrics["eval_wall_s"] = float(wall_elapsed / batch_size)
            metrics["eval_wall_per_sim_s"] = float(
                wall_elapsed / (batch_size * self._sim_duration_s)
            ) if self._sim_duration_s > 0 else 0.0
            metrics["gpu_batch_size"] = batch_size
            metrics["gpu_total_wall_s"] = float(wall_elapsed)

            scenario_id = str(candidate.get("scenario_id", ""))
            if not scenario_id and scenario_pool:
                scenario_id = str(scenario_pool[0])
            if scenario_id:
                metrics["eval_scenario_id"] = scenario_id

            row_candidate = dict(candidate)
            if scenario_id:
                row_candidate["scenario_id"] = scenario_id

            output.append({
                "candidate": row_candidate,
                "fitness": float(fitness),
                "metrics": metrics,
            })

        log_event(logger, logging.INFO, "gpu_batch_complete",
                  f"GPU batch: {batch_size} candidates in {wall_elapsed:.2f}s")
        return output

    def _run_batched_simulation(
        self,
        candidates: list[dict[str, Any]],
        batch_size: int,
    ) -> dict[str, Any]:
        """Execute the vmapped simulation loop and collect metrics.

        Returns dict with arrays of shape ``(batch, eval_steps)`` for
        force_errors, overshoots, and command_efforts.
        """
        jax = self._jax
        jnp = self._jnp
        mjx = self._mjx

        from robot_grasp.optimization.gpu.batching import (
            apply_candidate_ctrl_params,
            extract_batch_force_metrics,
            prepare_batched_mjx_data,
        )
        from robot_grasp.optimization.gpu.pid_jax import pid_init, pid_step
        from robot_grasp.optimization.gpu.mpc_jax import (
            MAX_HORIZON,
            MPCParams,
            mpc_init,
            mpc_step,
        )

        # Prepare batched GPU data
        mjx_model, batched_data = prepare_batched_mjx_data(
            self._mj_model, batch_size,
        )

        # Primary sensor address
        if self._sensor_addrs and self._sensor_addrs[0][1] > 0:
            s_adr, s_dim = self._sensor_addrs[0]
        else:
            s_adr, s_dim = 0, 1

        ctrl_idx = self._ctrl_idx

        # Build per-candidate controller parameter arrays
        ctrl_params_list = [apply_candidate_ctrl_params(c) for c in candidates]

        # Determine if we use PID or MPC based on majority controller type
        use_mpc = sum(
            1 for p in ctrl_params_list if p["controller_type"].upper() == "MPC"
        ) > batch_size // 2

        target_forces = jnp.array(
            [p["target_force"] for p in ctrl_params_list], dtype=jnp.float32,
        )
        output_limits = jnp.array(
            [p["output_limit"] for p in ctrl_params_list], dtype=jnp.float32,
        )
        max_velocities = jnp.array(
            [p["max_velocity"] for p in ctrl_params_list], dtype=jnp.float32,
        )

        dt = jnp.float32(self._sim_dt)
        total_steps = self._total_steps
        warmup_steps = self._warmup_steps
        eval_steps = self._eval_steps

        if use_mpc:
            # Build MPC parameter arrays per candidate
            mpc_params_arrays = jnp.stack([
                MPCParams(
                    horizon=p["mpc_horizon"],
                    Q=p["mpc_q"],
                    R=p["mpc_r"],
                    Lf=p["mpc_lf"],
                    Ld=p["mpc_ld"],
                    output_limit=p["output_limit"],
                    max_velocity=p["max_velocity"],
                ).as_array()
                for p in ctrl_params_list
            ])
            ctrl_states = jnp.broadcast_to(
                mpc_init()[None], (batch_size,) + mpc_init().shape,
            ).copy()
        else:
            # Build PID parameter arrays per candidate
            kps = jnp.array([p["pid_kp"] for p in ctrl_params_list], dtype=jnp.float32)
            kis = jnp.array([p["pid_ki"] for p in ctrl_params_list], dtype=jnp.float32)
            kds = jnp.array([p["pid_kd"] for p in ctrl_params_list], dtype=jnp.float32)
            ctrl_states = jnp.broadcast_to(
                pid_init()[None], (batch_size,) + pid_init().shape,
            ).copy()

        # --- Sensor state setup ---
        sensor_init_state = self._sensor_init_fn()
        sensor_states = jnp.broadcast_to(
            sensor_init_state[None], (batch_size,) + sensor_init_state.shape,
        ).copy()
        sensor_params = self._sensor_params
        sensor_family = self._sensor_family
        sensor_step_fn = self._sensor_step_fn
        a2_weights = self._a2_weights
        a2_biases = self._a2_biases
        use_sensor = sensor_family != "IDEAL" or True  # always run sensor pipeline
        needs_context = sensor_family in ("N1", "A2")

        # Contact context extraction setup for N1/A2
        site_id = self._site_id
        tip_radius = jnp.float32(self._tip_radius_m)
        half_len = jnp.float32(self._surface_half_length_m)
        stiffness_for_fallback = jnp.float32(
            float(self._sensor_config.get("stiffness_n_per_m", 3000.0))
        )

        # Metric accumulator arrays: (batch, eval_steps)
        force_errors_buf = jnp.zeros((batch_size, eval_steps))
        overshoots_buf = jnp.zeros((batch_size, eval_steps))
        efforts_buf = jnp.zeros((batch_size, eval_steps))

        # Simulation loop via jax.lax.scan for JIT compatibility
        def scan_body(carry, step_idx):
            b_data, c_states, s_states, f_errs, overshts, effrts, eval_idx = carry

            # Read ideal force from sensordata
            ideal_measured = extract_batch_force_metrics(
                b_data.sensordata, s_adr, s_dim,
            )

            # --- Sensor model pipeline ---
            if needs_context:
                from robot_grasp.optimization.gpu.contact_jax import (
                    extract_batch_context,
                )
                context_batch = extract_batch_context(
                    batched_data_contact_dist=b_data.contact.dist,
                    batched_data_contact_pos=b_data.contact.pos,
                    site_xpos_batch=b_data.site_xpos[:, site_id, :],
                    site_xmat_batch=b_data.site_xmat[:, site_id, :],
                    ideal_force_batch=ideal_measured,
                    stiffness_n_per_m=stiffness_for_fallback,
                    tip_radius_m=tip_radius,
                    surface_half_length_m=half_len,
                )
            else:
                # Dummy context for IDEAL/P1
                context_batch = jnp.zeros((batch_size, 3))

            # Apply sensor step function across batch
            if sensor_family == "A2":
                def sensor_one(ss, idf, ctx):
                    return sensor_step_fn(
                        ss, idf, dt, ctx, sensor_params,
                        a2_weights, a2_biases,
                    )
            else:
                def sensor_one(ss, idf, ctx):
                    return sensor_step_fn(ss, idf, dt, ctx, sensor_params)

            new_s_states, measured = jax.vmap(sensor_one)(
                s_states, ideal_measured, context_batch,
            )

            # Controller step (vmapped across batch)
            if use_mpc:
                def mpc_one(cs, mf, tf, pa):
                    return mpc_step(cs, mf, tf, dt, pa)
                new_cs, ctrl_out = jax.vmap(mpc_one)(
                    c_states, measured, target_forces, mpc_params_arrays,
                )
            else:
                def pid_one(cs, mf, tf, kp, ki, kd, ol, mv):
                    return pid_step(cs, mf, tf, dt, kp, ki, kd, ol, mv)
                new_cs, ctrl_out = jax.vmap(pid_one)(
                    c_states, measured, target_forces,
                    kps, kis, kds, output_limits, max_velocities,
                )

            # Apply control
            new_ctrl = b_data.ctrl.at[:, ctrl_idx].set(ctrl_out)
            b_data = b_data.replace(ctrl=new_ctrl)

            # Physics step
            b_data = self._vmapped_step(mjx_model, b_data)

            # Record metrics after warmup
            is_eval = step_idx >= warmup_steps
            error = jnp.abs(target_forces - measured)
            overshoot = jnp.maximum(jnp.abs(measured) - jnp.abs(target_forces), 0.0)
            effort = jnp.abs(ctrl_out)

            f_errs = jnp.where(
                is_eval,
                f_errs.at[:, eval_idx].set(error),
                f_errs,
            )
            overshts = jnp.where(
                is_eval,
                overshts.at[:, eval_idx].set(overshoot),
                overshts,
            )
            effrts = jnp.where(
                is_eval,
                effrts.at[:, eval_idx].set(effort),
                effrts,
            )
            eval_idx = jnp.where(is_eval, eval_idx + 1, eval_idx)

            return (b_data, new_cs, new_s_states, f_errs, overshts, effrts, eval_idx), None

        init_carry = (
            batched_data,
            ctrl_states,
            sensor_states,
            force_errors_buf,
            overshoots_buf,
            efforts_buf,
            jnp.int32(0),
        )
        step_indices = jnp.arange(total_steps)

        log_event(logger, logging.DEBUG, "gpu_jit_start",
                  f"JIT-compiling scan for {total_steps} steps x {batch_size} envs "
                  f"(sensor={sensor_family})")

        (final_data, _, _, f_errs, overshts, effrts, _), _ = jax.lax.scan(
            scan_body, init_carry, step_indices,
        )

        # Transfer results to CPU
        return {
            "force_errors": np.asarray(jax.device_get(f_errs)),
            "overshoots": np.asarray(jax.device_get(overshts)),
            "command_efforts": np.asarray(jax.device_get(effrts)),
        }
