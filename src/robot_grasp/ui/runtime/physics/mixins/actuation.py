"""Runtime module for robot_grasp.ui.runtime.physics.mixins.actuation.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.robotics.control.inference.topology.BilateralTopology`
    - `robot_grasp.robotics.control.inference.topology.MultiActuatorTopology`
    - `robot_grasp.robotics.control.inference.topology.SingleActuatorTopology`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import numpy as np
import mujoco

from robot_grasp.robotics.control.inference.topology import (
    BilateralTopology,
    MultiActuatorTopology,
    SingleActuatorTopology,
)
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def normalize_pair(a, b):
    """Execute normalize pair."""
    s = abs(a) + abs(b)
    if s <= 1e-9:
        return 0.5, 0.5
    return a / s, b / s


def distribute_side_command(cmd, actuator_indices, actuator_dirs, prox_w=None, dist_w=None):
    """Execute distribute side command."""
    offsets = {}
    if not actuator_indices:
        return offsets

    n = len(actuator_indices)
    dirs = list(actuator_dirs) if isinstance(actuator_dirs, (list, tuple)) else [float(actuator_dirs)] * n
    if len(dirs) < n:
        dirs = dirs + [float(dirs[-1] if dirs else 1.0)] * (n - len(dirs))

    if prox_w is None or dist_w is None:
        weights = [1.0] * n
    else:
        if n == 1:
            weights = [1.0]
        else:
            residual = float(dist_w)
            tail = n - 1
            per_tail = residual / max(1, tail)
            weights = [float(prox_w)] + [float(per_tail)] * tail

    for idx, direction, weight in zip(actuator_indices, dirs, weights):
        offsets[int(idx)] = float(cmd) * float(direction) * float(weight)
    return offsets


class PhysicsThreadActuationMixin:
    """Implement PhysicsThreadActuationMixin behavior."""
    def _plugin_gripper_tokens(self):
        plugin = getattr(self, "control_plugin", None)
        tokens = tuple(getattr(plugin, "gripper_actuator_tokens", tuple()) or tuple())
        if tokens:
            return tuple(str(tok).lower() for tok in tokens if str(tok))
        return ("finger", "grip", "claw", "j1", "j2", "prox", "dist")

    def _plugin_tactile_tokens(self):
        plugin = getattr(self, "control_plugin", None)
        tokens = tuple(getattr(plugin, "tactile_sensor_tokens", tuple()) or tuple())
        if tokens:
            return tuple(str(tok).lower() for tok in tokens if str(tok))
        return ("tactile", "touch", "fingertip")

    def _detect_actuator_layout(self):
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []
        self.actuator_name_to_idx = {}
        self.actuator_ctrl_bounds = {}

        if self.env is None or self.env.model is None:
            return

        try:
            nu = int(self.env.model.nu)
            for idx in range(nu):
                name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                lname = str(name or "").lower()
                if name:
                    self.actuator_name_to_idx[str(name)] = int(idx)
                try:
                    ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
                    self.actuator_ctrl_bounds[int(idx)] = (float(ctrlrange[0]), float(ctrlrange[1]))
                except (AttributeError, TypeError, ValueError, IndexError):
                    self.actuator_ctrl_bounds[int(idx)] = (-np.inf, np.inf)
                if self.lift_actuator_idx is None and "lift" in lname:
                    self.lift_actuator_idx = idx

            if nu < 5:
                gripper_tokens = self._plugin_gripper_tokens()
                for idx in range(nu):
                    name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                    lname = str(name or "").lower()
                    if any(tok in lname for tok in gripper_tokens):
                        self.gripper_actuator_idx = idx
                        break
                if self.gripper_actuator_idx is None and nu == 1:
                    self.gripper_actuator_idx = 0
        except (AttributeError, TypeError, ValueError, RuntimeError):
            self.lift_actuator_idx = None
            self.gripper_actuator_idx = None
            self.additional_gripper_indices = []
            self.additional_gripper_dirs = []

    def _infer_additional_gripper_dir(self, actuator_name: str) -> float:
        name = str(actuator_name or "").lower()

        if isinstance(self.gripper_topology, BilateralTopology):
            left_dirs = list(getattr(self.gripper_topology, "left_dirs", []) or [])
            right_dirs = list(getattr(self.gripper_topology, "right_dirs", []) or [])
            left_sign = float(left_dirs[0]) if left_dirs else -1.0
            right_sign = float(right_dirs[0]) if right_dirs else 1.0

            if ("left" in name) or name.startswith("l_"):
                return left_sign
            if ("right" in name) or name.startswith("r_"):
                return right_sign

            if left_sign * right_sign < 0.0:
                return -abs(left_sign)
            return left_sign

        return -1.0

    def _refresh_additional_gripper_actuators(self):
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []

        if self.env is None or self.env.model is None:
            return

        try:
            nu = int(self.env.model.nu)
        except (AttributeError, TypeError, ValueError):
            return

        assigned = set()
        if isinstance(self.gripper_topology, BilateralTopology):
            assigned.update(int(i) for i in self.gripper_topology.left_indices)
            assigned.update(int(i) for i in self.gripper_topology.right_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            assigned.update(int(i) for i in self.gripper_topology.actuator_indices)

        gripper_tokens = self._plugin_gripper_tokens()
        for idx in range(nu):
            idx = int(idx)
            if self.lift_actuator_idx is not None and idx == int(self.lift_actuator_idx):
                continue
            if idx in assigned:
                continue

            name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
            lname = str(name or "").lower()
            if not lname:
                continue
            if not any(tok in lname for tok in gripper_tokens):
                continue

            self.additional_gripper_indices.append(idx)
            self.additional_gripper_dirs.append(float(self._infer_additional_gripper_dir(lname)))

    def _refresh_lift_control_bounds(self):
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf

        if self.env is None or self.env.model is None or self.lift_actuator_idx is None:
            return

        try:
            idx = int(self.lift_actuator_idx)
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            self.lift_ctrl_min = float(ctrlrange[0])
            self.lift_ctrl_max = float(ctrlrange[1])
        except (AttributeError, TypeError, ValueError, IndexError):
            self.lift_ctrl_min = -np.inf
            self.lift_ctrl_max = np.inf

    def _init_lift_command_state(self):
        self.lift_cmd_vel = 0.0
        if self.env is None or self.env.data is None or self.lift_actuator_idx is None:
            self.lift_cmd_state = None
            return

        try:
            idx = int(self.lift_actuator_idx)
            curr = float(self.env.data.ctrl[idx])
        except (AttributeError, TypeError, ValueError, IndexError):
            curr = 0.0

        self.lift_cmd_state = float(np.clip(curr, self.lift_ctrl_min, self.lift_ctrl_max))

    def _step_lift_command(self, desired, dt):
        if dt <= 0.0:
            dt = 1.0 / max(self.control_rate, 1e-6)

        desired = float(np.clip(desired, self.lift_ctrl_min, self.lift_ctrl_max))

        if self.lift_cmd_state is None:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        curr = float(self.lift_cmd_state)
        err = desired - curr
        if abs(err) < 1e-6:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        v_target = float(np.clip(err / dt, -self.lift_max_vel, self.lift_max_vel))
        max_dv = float(max(1e-6, self.lift_max_acc * dt))
        v_next = float(np.clip(v_target, self.lift_cmd_vel - max_dv, self.lift_cmd_vel + max_dv))

        nxt = float(curr + v_next * dt)
        if (err > 0.0 and nxt > desired) or (err < 0.0 and nxt < desired):
            nxt = desired
            v_next = 0.0

        nxt = float(np.clip(nxt, self.lift_ctrl_min, self.lift_ctrl_max))
        self.lift_cmd_state = nxt
        self.lift_cmd_vel = v_next
        return nxt

    def _gripper_control_indices(self, clamp_to_model=True):
        if isinstance(self.gripper_topology, BilateralTopology):
            indices = list(self.gripper_topology.left_indices) + list(self.gripper_topology.right_indices)
            indices += list(self.additional_gripper_indices)
        elif isinstance(self.gripper_topology, MultiActuatorTopology):
            indices = list(self.gripper_topology.actuator_indices)
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            indices = [int(self.gripper_topology.gripper_index)]
        elif self.gripper_actuator_idx is not None:
            indices = [int(self.gripper_actuator_idx)]
        else:
            indices = []

        unique = []
        seen = set()
        for idx in indices:
            i = int(idx)
            if i in seen:
                continue
            seen.add(i)
            unique.append(i)

        if not clamp_to_model or self.env is None or self.env.model is None:
            return unique

        try:
            nu = int(self.env.model.nu)
        except (AttributeError, TypeError, ValueError):
            return unique

        return [i for i in unique if 0 <= i < nu]

    def _actuator_is_ctrl_limited(self, actuator_idx):
        if self.env is None or self.env.model is None:
            return None
        try:
            return bool(int(self.env.model.actuator_ctrllimited[int(actuator_idx)]))
        except (AttributeError, TypeError, ValueError, IndexError):
            return None

    def _effective_force_output_limit(self, base_limit, target_force):
        limit = float(max(1e-6, abs(float(base_limit))))
        target_mag = float(max(0.0, abs(float(target_force))))
        if target_mag <= limit:
            return limit

        indices = self._gripper_control_indices()
        if not indices:
            return limit

        limited_flags = []
        for idx in indices:
            is_limited = self._actuator_is_ctrl_limited(idx)
            if is_limited is None:
                return limit
            limited_flags.append(bool(is_limited))

        if any(limited_flags):
            return limit

        margin = max(0.05, 0.05 * target_mag)
        return float(max(limit, target_mag + margin))

    def _map_gripper_command_to_ctrl(self, grip_cmd, actuator_idx=None):
        idx = self.gripper_actuator_idx if actuator_idx is None else actuator_idx
        if self.env is None or self.env.model is None or idx is None:
            return float(grip_cmd)

        idx = int(idx)

        try:
            ctrl_limited = bool(int(self.env.model.actuator_ctrllimited[idx]))
        except (AttributeError, TypeError, ValueError, IndexError):
            ctrl_limited = None

        try:
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])
        except (AttributeError, TypeError, ValueError, IndexError):
            return float(grip_cmd)

        if ctrl_limited is False:
            return float(grip_cmd)

        if not np.isfinite(cmin) or not np.isfinite(cmax):
            return float(grip_cmd)

        if abs(cmax - cmin) <= 1e-12:
            if ctrl_limited is True:
                return float(cmin)
            return float(grip_cmd)

        with self.state.lock:
            out_limit = float(max(1e-6, abs(getattr(self.state, "out_limit", 0.6))))

        cmd_norm = float(np.clip(float(grip_cmd) / out_limit, -1.0, 1.0))
        mapped = cmin + (0.5 * (cmd_norm + 1.0) * (cmax - cmin))
        return float(np.clip(mapped, cmin, cmax))

    def _torque_default_bounds_from_model(self):
        if self.env is None or self.env.model is None:
            return None

        try:
            fr = np.array(self.env.model.actuator_forcerange)
            if fr.size == 0:
                return None
            max_abs = float(np.max(np.abs(fr)))
            if not np.isfinite(max_abs) or max_abs <= 0.0:
                return None
            margin = max(0.1, 0.1 * max_abs)
            return -max_abs - margin, max_abs + margin
        except (AttributeError, TypeError, ValueError):
            return None

    def _compute_lift_zero_offset(self):
        if self.env is None:
            return 0.0

        try:
            if self.lift_actuator_idx is not None and self.env.model is not None:
                idx = int(self.lift_actuator_idx)
                ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
                cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])

                if cmin <= 0.0 <= cmax:
                    return 0.0

                if (cmin >= 0.0 and cmax > 0.0) or (cmax <= 0.0 and cmin < 0.0):
                    return 0.5 * (cmin + cmax)
        except (AttributeError, TypeError, ValueError, IndexError):
            pass
        return 0.0

    @staticmethod
    def _actuator_joint_rank(name: str) -> int:
        lname = str(name or "").lower()
        if ("j1" in lname) or ("prox" in lname) or ("base" in lname):
            return 0
        if ("j2" in lname) or ("dist" in lname) or ("tip" in lname):
            return 1
        return 2

    @staticmethod
    def _multi_finger_key(name: str, idx: int) -> str:
        lname = str(name or "").lower()
        if lname.startswith("cmd_"):
            lname = lname[4:]

        for token in ("_j1", "_j2", "_prox", "_dist"):
            if token in lname:
                head = lname.split(token, 1)[0].strip("_")
                if head:
                    return head

        parts = [p for p in lname.split("_") if p]
        if parts:
            return parts[0]
        return f"act_{int(idx)}"

    @staticmethod
    def _tactile_group_key(name: str) -> str:
        lname = str(name or "").lower().strip()
        for prefix in ("tactile_", "touch_", "site_touch_"):
            if lname.startswith(prefix):
                lname = lname[len(prefix):]
                break
        for suffix in ("_tip", "_pad", "_touch"):
            if lname.endswith(suffix):
                lname = lname[: -len(suffix)]
        parts = [p for p in lname.split("_") if p]
        return parts[0] if parts else lname

    def _group_force_balance_scales(self, group_keys, balance_gain):
        keys = [str(k) for k in group_keys if str(k)]
        if not keys:
            return {}

        tactile = {
            self._tactile_group_key(k): float(v)
            for k, v in dict(self._latest_tactile_force_map or {}).items()
        }
        if not tactile:
            return {k: 1.0 for k in keys}

        group_force = {k: float(tactile.get(str(k), 0.0)) for k in keys}
        values = np.array([group_force[k] for k in keys], dtype=np.float64)
        if values.size <= 1:
            return {k: 1.0 for k in keys}

        mean_force = float(np.mean(values))
        denom = max(1e-6, abs(mean_force), float(np.max(np.abs(values))), 0.1)
        gain = float(np.clip(float(balance_gain), 0.0, 1.5))

        scales = {}
        for key in keys:
            norm_deficit = (mean_force - float(group_force[key])) / denom
            scales[str(key)] = float(np.clip(1.0 + (gain * norm_deficit), 0.65, 1.35))
        return scales

    def _multi_topology_groups(self):
        if not isinstance(self.gripper_topology, MultiActuatorTopology):
            return []

        indices = [int(i) for i in self.gripper_topology.actuator_indices]
        dirs = [float(v) for v in self.gripper_topology.actuator_dirs]
        if not indices:
            return []

        if len(dirs) < len(indices):
            last = float(dirs[-1]) if dirs else 1.0
            dirs = dirs + [last] * (len(indices) - len(dirs))
        dir_map = {int(i): float(v) for i, v in zip(indices, dirs)}

        grouped = {}
        for idx in indices:
            name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, int(idx))
            key = self._multi_finger_key(str(name or ""), int(idx))
            grouped.setdefault(key, []).append(int(idx))

        out = []
        for key in sorted(grouped.keys()):
            sorted_indices = sorted(
                grouped[key],
                key=lambda i: self._actuator_joint_rank(
                    str(mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, int(i)) or "")
                ),
            )
            sorted_dirs = [float(dir_map.get(int(i), 1.0)) for i in sorted_indices]
            out.append((str(key), sorted_indices, sorted_dirs))
        return out

    def _topology_joint_offsets(self, cmd, model_cfg):
        if isinstance(self.gripper_topology, MultiActuatorTopology):
            prox_w, dist_w = normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
            cmd = float(cmd)
            groups = self._multi_topology_groups()
            balance = self._group_force_balance_scales(
                [g[0] for g in groups],
                model_cfg.get("balance_gain", 0.0),
            )
            offsets = {}
            for group_key, group_indices, group_dirs in groups:
                group_cmd = float(cmd) * float(balance.get(str(group_key), 1.0))
                offsets.update(
                    distribute_side_command(
                        group_cmd,
                        group_indices,
                        group_dirs,
                        prox_w=prox_w,
                        dist_w=dist_w,
                    )
                )
            return offsets

        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        prox_w, dist_w = normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
        cmd = float(cmd)

        offsets = {}
        offsets.update(
            distribute_side_command(
                cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )
        offsets.update(
            distribute_side_command(
                cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )

        if self.additional_gripper_indices:
            offsets.update(
                distribute_side_command(
                    cmd,
                    self.additional_gripper_indices,
                    self.additional_gripper_dirs,
                    prox_w=prox_w,
                    dist_w=dist_w,
                )
            )

        return offsets

    def _direct_joint_offsets(self, cmd):
        if isinstance(self.gripper_topology, MultiActuatorTopology):
            offsets = {}
            for _group_key, group_indices, group_dirs in self._multi_topology_groups():
                offsets.update(
                    distribute_side_command(
                        float(cmd),
                        group_indices,
                        group_dirs,
                    )
                )
            return offsets

        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        cmd = float(cmd)

        offsets = {}
        offsets.update(
            distribute_side_command(
                cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
            )
        )
        offsets.update(
            distribute_side_command(
                cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
            )
        )

        if self.additional_gripper_indices:
            offsets.update(
                distribute_side_command(
                    cmd,
                    self.additional_gripper_indices,
                    self.additional_gripper_dirs,
                )
            )

        return offsets

    def _compute_gripper_commands(self, control_cfg, measured_force, ideal_force=None, controller_dt=None):
        target = control_cfg["target_force"]
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]
        force_command_mode = str(control_cfg.get("force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
        position_target = control_cfg["position_target"]
        if controller_dt is None:
            controller_rate_hz = float(max(1e-3, float(getattr(self, "controller_rate_hz", self.control_rate))))
            controller_dt = 1.0 / controller_rate_hz
        controller_dt = float(max(1e-6, controller_dt))

        if control_mode == "Position":
            grip_cmd = float(position_target)
            grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
            self._direct_open_loop_output = 0.0
            self._direct_open_loop_target_met = False
            self._direct_open_loop_feedback_force = 0.0
            self._effective_force_output_limit_value = 0.0
        else:
            base_limit = float(getattr(self.ctrl, "output_limit", control_cfg.get("out_limit", ui_defaults.DEFAULT_OUT_LIMIT)))
            effective_limit = self._effective_force_output_limit(base_limit, target)
            if hasattr(self.ctrl, "output_limit"):
                self.ctrl.output_limit = float(effective_limit)
            self._effective_force_output_limit_value = float(effective_limit)

            if force_command_mode == "Open-loop":
                feedback_force = measured_force if ideal_force is None else ideal_force
                feedback_force = max(0.0, float(feedback_force))
                self._direct_open_loop_feedback_force = float(feedback_force)

                intent_policy = getattr(self.ctrl, "intent_policy", None)
                if intent_policy is None or not hasattr(intent_policy, "open_loop_direct_command"):
                    self._direct_open_loop_target_met = False
                    grip_cmd = float(self.gripper_force_sign * float(target))
                else:
                    command_du, new_output, target_met = intent_policy.open_loop_direct_command(
                        last_output=float(self._direct_open_loop_output),
                        ideal_force=float(feedback_force),
                        target_f0=float(target),
                        dt=controller_dt,
                        output_limit=float(effective_limit),
                        max_velocity=float(getattr(self.ctrl, "max_velocity", ui_defaults.DEFAULT_MAX_VEL)),
                    )
                    self._direct_open_loop_output = float(new_output)
                    self._direct_open_loop_target_met = bool(target_met)
                    if hasattr(self.ctrl, "last_p"):
                        self.ctrl.last_p = float(command_du)
                    if hasattr(self.ctrl, "last_i"):
                        self.ctrl.last_i = 0.0
                    if hasattr(self.ctrl, "last_d"):
                        self.ctrl.last_d = 0.0
                    if hasattr(self.ctrl, "last_error"):
                        self.ctrl.last_error = float(max(0.0, float(target)) - feedback_force)
                    if hasattr(self.ctrl, "last_output"):
                        self.ctrl.last_output = float(new_output)
                    grip_cmd = float(self.gripper_force_sign * float(new_output))
            else:
                if ctrl_type == "PID":
                    grip_cmd = self.ctrl.update(measured_force, controller_dt, target)
                else:
                    grip_cmd = self.ctrl.update(measured_force, controller_dt, target_force=float(target))
                grip_cmd = float(self.gripper_force_sign * float(grip_cmd))
                self._direct_open_loop_output = float(grip_cmd) * float(self.gripper_force_sign)
                self._direct_open_loop_target_met = False
                self._direct_open_loop_feedback_force = 0.0
        return float(grip_cmd)

    def _neutralize_force_mode_gripper_action(self, action, control_mode):
        if control_mode != "Force":
            return
        for idx in self._gripper_control_indices(clamp_to_model=False):
            if 0 <= int(idx) < action.shape[0]:
                action[int(idx)] = 0.0

    def _apply_lift_command(self, action, control_cfg):
        if self.lift_actuator_idx is None or action.shape[0] <= int(self.lift_actuator_idx):
            return

        lift_idx = int(self.lift_actuator_idx)
        if self._active_scenario_id == ui_defaults.DEFAULT_SCENARIO_ID:
            desired_lift = float(control_cfg.get("lift_target", action[lift_idx])) + float(self.lift_zero_offset)
            action[lift_idx] = self._step_lift_command(desired_lift, 1.0 / self.control_rate)
        else:
            desired_lift = float(action[lift_idx]) + float(self.lift_zero_offset)
            action[lift_idx] = float(np.clip(desired_lift, self.lift_ctrl_min, self.lift_ctrl_max))
            self.lift_cmd_state = float(action[lift_idx])
            self.lift_cmd_vel = 0.0

    def _apply_position_mode_xml_controls(self, action, control_mode, xml_control_values):
        if control_mode != "Position" or not isinstance(xml_control_values, dict):
            return

        blocked_indices = set(self._gripper_control_indices(clamp_to_model=False))
        if self.lift_actuator_idx is not None:
            blocked_indices.add(int(self.lift_actuator_idx))

        for actuator_name, raw_value in xml_control_values.items():
            idx = self.actuator_name_to_idx.get(str(actuator_name))
            if idx is None:
                continue
            if not (0 <= int(idx) < action.shape[0]):
                continue
            if int(idx) in blocked_indices:
                continue
            lo, hi = self.actuator_ctrl_bounds.get(int(idx), (-np.inf, np.inf))
            action[int(idx)] = float(np.clip(float(raw_value), lo, hi))

    def _apply_gripper_topology_control(self, action, control_mode, grip_cmd, control_cfg):
        joint_offsets = {}
        if isinstance(self.gripper_topology, (BilateralTopology, MultiActuatorTopology)):
            if control_mode == "Position":
                joint_offsets = self._direct_joint_offsets(grip_cmd)
            else:
                joint_offsets = self._topology_joint_offsets(grip_cmd, control_cfg)
            for idx, delta in joint_offsets.items():
                if 0 <= idx < action.shape[0]:
                    action[idx] += delta
        elif isinstance(self.gripper_topology, SingleActuatorTopology):
            g_idx = int(self.gripper_topology.gripper_index)
            if 0 <= g_idx < action.shape[0]:
                action[g_idx] = self._map_gripper_command_to_ctrl(grip_cmd, actuator_idx=g_idx)
        elif self.gripper_actuator_idx is not None and action.shape[0] > int(self.gripper_actuator_idx):
            action[int(self.gripper_actuator_idx)] = self._map_gripper_command_to_ctrl(grip_cmd)
        return joint_offsets

    def _named_joint_offsets(self, joint_offsets):
        joint_offset_named = {}
        for idx, delta in joint_offsets.items():
            act_name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
            key = act_name if act_name else f"act_{idx}"
            joint_offset_named[key] = float(delta)
        return joint_offset_named
