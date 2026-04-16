"""Micro-profiler for MPC update() hot path.

Instruments each sub-operation inside update() and _solve_compiled() to find
where wall time is spent. Runs a single worker in optimization mode.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

_SCRIPT_DIR = Path(__file__).resolve().parent
_ARCH_DIR = _SCRIPT_DIR.parent
_ROOT_DIR = _ARCH_DIR.parent.parent
sys.path.insert(0, str(_ROOT_DIR / "src"))
sys.path.insert(0, str(_ARCH_DIR / "_internal"))

ITERATIONS = 2000
HORIZON = 10


def main() -> int:
    from robot_grasp.robotics.control.mpc import RobustGraspMPC

    ctrl = RobustGraspMPC(horizon=HORIZON)
    ctrl.configure_for_optimization(True)

    # Simulate realistic state
    ctrl.F_est = 1.2
    ctrl.d_est = 0.01
    ctrl.last_output = 0.3
    ctrl.last_dU = 0.02
    ctrl.was_releasing = False

    dt = 0.02  # 50Hz
    current_force = 1.3
    z_accel = 0.0
    target_force = np.linspace(1.5, 1.8, HORIZON).tolist()

    # Warm-up (compile + first solves)
    for _ in range(50):
        ctrl.update(current_force, dt, z_accel, target_force)
        current_force += np.random.normal(0, 0.01)
        current_force = max(0, current_force)

    # ======================================================================
    # Profile full update()
    # ======================================================================
    t0 = time.perf_counter()
    for _ in range(ITERATIONS):
        ctrl.update(current_force, dt, z_accel, target_force)
    t_full = (time.perf_counter() - t0) / ITERATIONS
    print(f"Full update():              {t_full*1e6:8.1f} us")

    # ======================================================================
    # Profile sub-operations by monkey-patching with timers
    # ======================================================================
    # We'll time each section of the hot path individually

    # 1. Intent policy + phase detection overhead
    timings: dict[str, list[float]] = {k: [] for k in [
        "normalize_dt", "sync_intent", "normalize_target", "detect_contact",
        "update_observer_gains", "select_phase", "update_observer",
        "slip_calc", "horizon_fill", "err_scale", "qr_cache",
        "param_pack", "qp_data_fn", "warm_start", "clamp_x0", "conic_solve",
        "extract_solution", "output_bound",
    ]}

    for _ in range(ITERATIONS):
        # --- normalize dt ---
        t = time.perf_counter()
        dt_eff = ctrl._normalized_dt(dt)
        timings["normalize_dt"].append(time.perf_counter() - t)

        # --- sync intent ---
        t = time.perf_counter()
        ctrl._sync_intent_policy()
        timings["sync_intent"].append(time.perf_counter() - t)

        # --- normalize target ---
        t = time.perf_counter()
        target_force_seq = ctrl.intent_policy.normalize_target_sequence(target_force, ctrl.N)
        timings["normalize_target"].append(time.perf_counter() - t)

        # --- detect contact ---
        t = time.perf_counter()
        ctrl.contact_mode = ctrl._detect_contact_mode(current_force, dt)
        timings["detect_contact"].append(time.perf_counter() - t)

        # --- update observer gains ---
        t = time.perf_counter()
        ctrl._update_observer_gains_for_mode(ctrl.contact_mode)
        timings["update_observer_gains"].append(time.perf_counter() - t)

        # --- select phase ---
        t = time.perf_counter()
        from robot_grasp.robotics.control.force_intent import ForceControlPhase
        target_f0 = float(target_force_seq[0])
        phase = ctrl.intent_policy.select_phase(current_force, target_f0)
        timings["select_phase"].append(time.perf_counter() - t)

        # --- update observer ---
        t = time.perf_counter()
        ctrl._update_observer(current_force, dt_eff)
        timings["update_observer"].append(time.perf_counter() - t)

        # --- slip calculation ---
        t = time.perf_counter()
        safe_mu = max(ctrl.mu, 1e-6)
        calculated_slip = (ctrl.m * (9.81 + z_accel)) / (2.0 * safe_mu)
        f_min_slip = min(calculated_slip, 4.0)
        base_f_req = f_min_slip * ctrl.safety_margin
        timings["slip_calc"].append(time.perf_counter() - t)

        # --- horizon fill ---
        t = time.perf_counter()
        f_ref_horizon = ctrl._f_ref_buf
        f_req_horizon = ctrl._f_req_buf
        low_force_threshold = float(ctrl.intent_policy.config.low_force_target_threshold)
        targets_n = target_force_seq[:ctrl.N]
        low_mask = targets_n < low_force_threshold
        f_ref_horizon[:] = np.where(low_mask, targets_n, np.maximum(targets_n, base_f_req))
        f_req_horizon[:] = np.where(low_mask, 0.0, base_f_req)
        timings["horizon_fill"].append(time.perf_counter() - t)

        # --- error scale ---
        t = time.perf_counter()
        max_du_val = float(max(0.0, ctrl.max_velocity))
        force_context = float(max(
            abs(current_force), abs(ctrl.F_est), abs(base_f_req),
            float(np.max(np.abs(f_ref_horizon))),
        ))
        force_err_scale = float(max(0.05, force_context))
        du_err_scale = float(max(1e-4, max_du_val))
        timings["err_scale"].append(time.perf_counter() - t)

        # --- Q/R cache ---
        t = time.perf_counter()
        from robot_grasp.robotics.control import defaults as control_defaults
        q_val = float(max(control_defaults.MPC_Q_MIN, min(control_defaults.MPC_Q_MAX, float(ctrl.Q))))
        r_val = float(max(control_defaults.MPC_R_MIN, min(control_defaults.MPC_R_MAX, float(ctrl.R))))
        qr_key = (q_val, r_val)
        if ctrl._cached_qr_key == qr_key and ctrl._cached_qr_val is not None:
            q_solver, r_solver = ctrl._cached_qr_val
        else:
            q_solver = ctrl._normalized_log_weight(q_val, control_defaults.MPC_Q_MIN, control_defaults.MPC_Q_MAX, weight_min=0.1, weight_max=30.0)
            r_solver = ctrl._normalized_log_weight(r_val, control_defaults.MPC_R_MIN, control_defaults.MPC_R_MAX, weight_min=0.02, weight_max=120.0)
            ctrl._cached_qr_key = qr_key
            ctrl._cached_qr_val = (q_solver, r_solver)
        timings["qr_cache"].append(time.perf_counter() - t)

        # Now profile _solve_compiled internals:
        N = ctrl.N
        p = ctrl._compiled_param_buf

        # --- param pack ---
        t = time.perf_counter()
        p[0] = float(ctrl.F_est)
        p[1] = float(ctrl.d_est)
        p[2: 2 + N] = f_ref_horizon
        p[2 + N] = float(ctrl.last_output)
        p[3 + N] = max_du_val
        p[4 + N] = dt_eff
        p[5 + N: 5 + 2 * N] = f_req_horizon
        p[5 + 2 * N] = q_solver
        p[6 + 2 * N] = r_solver
        p[7 + 2 * N] = force_err_scale
        p[8 + 2 * N] = du_err_scale
        timings["param_pack"].append(time.perf_counter() - t)

        # --- qp_data_fn ---
        t = time.perf_counter()
        qp_data = ctrl._compiled_qp(p=p)
        timings["qp_data_fn"].append(time.perf_counter() - t)

        H = qp_data["H"]
        g_vec = qp_data["g"]
        A = qp_data["A"]
        lba = qp_data["lba"]
        uba = qp_data["uba"]
        lbx = qp_data["lbx"]
        ubx = qp_data["ubx"]

        # --- warm start ---
        t = time.perf_counter()
        x0 = ctrl._compiled_x0
        prev_du = x0[:N].copy()
        if N > 1:
            x0[:N - 1] = prev_du[1:]
            x0[N - 1] = prev_du[-1]
        prev_f = x0[N:].copy()
        x0[N] = float(ctrl.F_est)
        if N >= 2:
            x0[N + 1: 2 * N] = prev_f[2: N + 1]
        x0[2 * N] = prev_f[N] if prev_f.shape[0] > N else float(ctrl.F_est)
        timings["warm_start"].append(time.perf_counter() - t)

        # --- clamp x0 ---
        t = time.perf_counter()
        np.clip(x0[:N], -max_du_val, max_du_val, out=x0[:N])
        timings["clamp_x0"].append(time.perf_counter() - t)

        # --- conic solve ---
        t = time.perf_counter()
        if ctrl._cold_start:
            ctrl._compiled_lam_a0[:] = 0.0
            ctrl._compiled_lam_x0[:] = 0.0
        sol = ctrl._conic_solver(
            h=H, g=g_vec, a=A, lba=lba, uba=uba, lbx=lbx, ubx=ubx,
            x0=x0, lam_a0=ctrl._compiled_lam_a0, lam_x0=ctrl._compiled_lam_x0,
        )
        timings["conic_solve"].append(time.perf_counter() - t)

        # --- extract solution ---
        t = time.perf_counter()
        ctrl._compiled_x0[:] = sol["x"].elements()
        ctrl._compiled_lam_a0[:] = sol["lam_a"].elements()
        ctrl._compiled_lam_x0[:] = sol["lam_x"].elements()
        ctrl._cold_start = False
        timings["extract_solution"].append(time.perf_counter() - t)

        # --- output bounding ---
        t = time.perf_counter()
        optimal_du = float(ctrl._compiled_x0[0])
        prev_output = float(ctrl.last_output)
        raw_output = prev_output + float(optimal_du) * dt_eff
        bounded_output = max(-ctrl.output_limit, min(ctrl.output_limit, raw_output))
        bounded_output = ctrl.intent_policy.enforce_tracking_output_bounds(bounded_output, target_f0)
        ctrl.last_output = bounded_output
        timings["output_bound"].append(time.perf_counter() - t)

    # Print results
    total_us = sum(np.mean(v) for v in timings.values()) * 1e6
    print(f"\n{'Operation':<24} {'Mean(us)':>10} {'Std(us)':>10} {'Share%':>8}")
    print("-" * 56)
    sorted_ops = sorted(timings.items(), key=lambda kv: np.mean(kv[1]), reverse=True)
    for name, vals in sorted_ops:
        mean_us = np.mean(vals) * 1e6
        std_us = np.std(vals) * 1e6
        share = 100.0 * mean_us / total_us if total_us > 0 else 0
        print(f"{name:<24} {mean_us:>10.2f} {std_us:>10.2f} {share:>7.1f}%")
    print(f"{'--- SUM ---':<24} {total_us:>10.1f}")
    print(f"{'--- full update() ---':<24} {t_full*1e6:>10.1f}")

    # Group into categories
    qp_time = (np.mean(timings["qp_data_fn"]) + np.mean(timings["conic_solve"])) * 1e6
    overhead_time = total_us - qp_time
    print(f"\nQP core (qp_data + conic):  {qp_time:.1f} us ({100*qp_time/total_us:.0f}%)")
    print(f"Python overhead:            {overhead_time:.1f} us ({100*overhead_time/total_us:.0f}%)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
