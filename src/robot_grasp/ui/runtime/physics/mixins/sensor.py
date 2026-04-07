"""Runtime module for robot_grasp.ui.runtime.physics.mixins.sensor.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.robotics.sensing.utils.obs_scalar`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import math

import numpy as np
import mujoco

from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.utils import (
    obs_scalar,
)
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class PhysicsThreadSensorMixin:
    """Process sensor readings and manage sensor model state within the physics loop."""
    def _sensor_noise_timing(self):
        """Return effective sampling dt and scaling factors for noise processes."""

        nominal_dt = float(max(1e-6, getattr(self, "_sensor_noise_nominal_dt_s", 1.0 / max(1e-3, getattr(self, "control_rate", 50.0)))))
        sample_dt = float(getattr(self, "_sensor_noise_sample_dt_s", nominal_dt))
        dt_eff = float(max(0.25 * nominal_dt, min(4.0 * nominal_dt, sample_dt)))
        dt_ratio = float(dt_eff / nominal_dt)
        return {
            "dt_eff": dt_eff,
            "dt_nominal": nominal_dt,
            "dt_ratio": dt_ratio,
            "sqrt_dt_ratio": float(math.sqrt(max(1e-9, dt_ratio))),
        }

    def _channel_uses_surrogate_family(self, channel):
        ch = str(channel or "")
        if not ch:
            return False
        cached = getattr(self, "_surrogate_channels", None)
        if cached is not None:
            return ch in cached
        cfg = dict(getattr(self, "active_sensor_config", {}) or {}).get(ch, {})
        family = sensor_defaults.infer_sensor_family(str(dict(cfg or {}).get("model", "ideal") or "ideal"))
        return family in sensor_defaults.SURROGATE_SENSOR_FAMILIES

    @staticmethod
    def _surrogate_force_from_noisy_reading(clean_reading, noisy_reading, ideal_force):
        """Approximate force from noisy scalar when no explicit inverse exists.

        Some surrogate models expose a forward map (force -> signal scalar) but keep
        infer_force reading-invariant. In that case, use a local ratio around the
        current clean reading so aggregate/peak curves remain measurement-driven.
        """
        try:
            clean = float(clean_reading)
            noisy = float(noisy_reading)
            ideal = float(ideal_force)
        except (TypeError, ValueError):
            return None

        # If clean reading is close to zero, scaling is ill-conditioned.
        if abs(clean) <= 1e-9:
            return float(ideal)

        ratio = float(noisy / clean)
        # Keep ratio bounded to avoid rare impulse outliers dominating control.
        ratio = float(max(-3.0, min(3.0, ratio)))
        return float(ideal * ratio)

    def _sensor_noise_component_config(self):
        with self.state.lock:
            master_enabled = bool(getattr(self.state, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False)))
            out = {}
            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                enabled = bool(getattr(self.state, f"sensor_noise_{key}_enabled", False))
                try:
                    scale = float(getattr(self.state, f"sensor_noise_{key}_scale", 0.0))
                except (TypeError, ValueError):
                    scale = 0.0
                scale = float(max(ui_defaults.SENSOR_NOISE_SCALE_MIN, min(ui_defaults.SENSOR_NOISE_SCALE_MAX, scale)))
                out[key] = {"enabled": bool(master_enabled and enabled), "scale": scale}
        return out

    def _apply_sensor_measurement_noise(self, channel, scalar_value, components=None, timing=None):
        if components is None:
            components = self._sensor_noise_component_config()
        value = float(scalar_value)
        if (not isinstance(components, dict)) or (not any(bool(v.get("enabled", False)) for v in components.values())):
            return value

        if timing is None:
            timing = self._sensor_noise_timing()
        dt_ratio = float(timing["dt_ratio"])
        sqrt_dt_ratio = float(timing["sqrt_dt_ratio"])

        channel_key = str(channel or "")
        mag = max(1.0, abs(value))
        rng = getattr(self, "_noise_rng", None)
        if rng is None:
            return value

        out = float(value)

        white_cfg = components.get("white", {})
        if bool(white_cfg.get("enabled", False)):
            sigma = float(white_cfg.get("scale", 0.0) * 0.03 * mag * sqrt_dt_ratio)
            if sigma > 0.0:
                out = float(out + rng.normal(0.0, sigma))

        pink_cfg = components.get("pink", {})
        if bool(pink_cfg.get("enabled", False)):
            sigma = float(pink_cfg.get("scale", 0.0) * 0.03 * mag)
            if sigma > 0.0:
                prev = float(getattr(self, "_sensor_noise_states", {}).get(channel_key, 0.0))
                nominal_decay = 0.98
                decay = float(max(0.0, min(0.999999, nominal_decay ** dt_ratio)))
                denom = max(1e-9, 1.0 - (nominal_decay ** 2))
                innovation_scale = float(math.sqrt(max(1e-9, (1.0 - (decay ** 2)) / denom)))
                nxt = (decay * prev) + float(rng.normal(0.0, sigma * 0.2 * innovation_scale))
                self._sensor_noise_states[channel_key] = float(nxt)
                out = float(out + nxt)

        quant_cfg = components.get("quantization", {})
        if bool(quant_cfg.get("enabled", False)):
            q_scale = float(quant_cfg.get("scale", 0.0))
            if q_scale > 0.0:
                noisy = float(out + rng.normal(0.0, (q_scale * 0.03 * mag * 0.6 * sqrt_dt_ratio)))
                step = max(1e-6, float(q_scale * 0.01 * mag))
                out = float(np.round(noisy / step) * step)

        impulse_cfg = components.get("impulse", {})
        if bool(impulse_cfg.get("enabled", False)):
            i_scale = float(impulse_cfg.get("scale", 0.0))
            if i_scale > 0.0:
                sigma = float(i_scale * 0.03 * mag * sqrt_dt_ratio)
                p_nominal = min(0.03, 0.002 + (0.02 * i_scale))
                p_impulse = float(1.0 - ((1.0 - p_nominal) ** dt_ratio))
                p_impulse = float(max(0.0, min(1.0, p_impulse)))
                if float(rng.uniform(0.0, 1.0)) < p_impulse:
                    sign = -1.0 if float(rng.uniform(0.0, 1.0)) < 0.5 else 1.0
                    out = float(out + (sign * 3.0 * sigma))
                else:
                    out = float(out + rng.normal(0.0, sigma * 0.35))

        return float(out)

    def _apply_sensor_noise_lite(self, channel, scalar_value, components=None, timing=None):
        """Single white-noise component for optimization — skips pink/quant/impulse."""

        value = float(scalar_value)
        if components is None:
            components = self._sensor_noise_component_config()
        if (not isinstance(components, dict)) or (not any(bool(v.get("enabled", False)) for v in components.values())):
            return value

        white_cfg = components.get("white", {})
        if not bool(white_cfg.get("enabled", False)):
            return value

        rng = getattr(self, "_noise_rng", None)
        if rng is None:
            return value

        if timing is None:
            timing = self._sensor_noise_timing()
        sqrt_dt_ratio = float(timing["sqrt_dt_ratio"])

        mag = max(1.0, abs(value))
        sigma = float(white_cfg.get("scale", 0.0) * 0.03 * mag * sqrt_dt_ratio)
        if sigma <= 0.0:
            return value
        return float(value + rng.normal(0.0, sigma))

    @staticmethod
    def _sensor_cfg_tip_radius_m(sensor_cfg):
        if not isinstance(sensor_cfg, dict):
            return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)

        # Prefer explicit scalar fields when present.
        for radius_key in ("tip_radius_m", "tip_radius"):
            if radius_key in sensor_cfg:
                try:
                    r = float(sensor_cfg.get(radius_key))
                    if r > 0.0:
                        return r
                except (TypeError, ValueError):
                    pass
        for diameter_key in ("tip_diameter_m", "tip_diameter"):
            if diameter_key in sensor_cfg:
                try:
                    d = float(sensor_cfg.get(diameter_key))
                    if d > 0.0:
                        return 0.5 * d
                except (TypeError, ValueError):
                    pass

        # Fall back to optional nested tip XML parameter fields.
        tip_xml = sensor_cfg.get("tip_xml", {}) if isinstance(sensor_cfg, dict) else {}
        params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
        if isinstance(params, dict):
            for radius_key in ("tip_radius_m", "tip_radius"):
                if radius_key in params:
                    try:
                        r = float(params.get(radius_key))
                        if r > 0.0:
                            return r
                    except (TypeError, ValueError):
                        pass
            for diameter_key in ("tip_diameter_m", "tip_diameter"):
                if diameter_key in params:
                    try:
                        d = float(params.get(diameter_key))
                        if d > 0.0:
                            return 0.5 * d
                    except (TypeError, ValueError):
                        pass

        return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)

    def _nominal_force_location_geom_radius_m(self):
        active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
        tactile_candidates = [
            str(ch)
            for ch in list(getattr(self.sensor_layout, "tactile_channels", []) or [])
            if self._is_complex_force_location_channel(ch)
        ]
        radii = []
        for ch in tactile_candidates:
            cfg = active_cfg.get(str(ch), {}) if isinstance(active_cfg, dict) else {}
            radii.append(float(self._sensor_cfg_tip_radius_m(cfg)))
        if radii:
            return float(sum(radii) / len(radii))
        return 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)

    @staticmethod
    def _sensor_cfg_tip_length_m(sensor_cfg):
        if not isinstance(sensor_cfg, dict):
            return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

        for length_key in ("tip_length_m", "tip_length"):
            if length_key in sensor_cfg:
                try:
                    l = float(sensor_cfg.get(length_key))
                    if l > 0.0:
                        return l
                except (TypeError, ValueError):
                    pass

        tip_xml = sensor_cfg.get("tip_xml", {}) if isinstance(sensor_cfg, dict) else {}
        params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
        if isinstance(params, dict):
            for length_key in ("tip_length_m", "tip_length"):
                if length_key in params:
                    try:
                        l = float(params.get(length_key))
                        if l > 0.0:
                            return l
                    except (TypeError, ValueError):
                        pass

        return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

    @classmethod
    def _sensor_cfg_projection_length_m(cls, sensor_cfg):
        if not isinstance(sensor_cfg, dict):
            return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

        tip_xml = sensor_cfg.get("tip_xml", {}) if isinstance(sensor_cfg, dict) else {}
        params = tip_xml.get("params", {}) if isinstance(tip_xml, dict) else {}
        if isinstance(params, dict):
            try:
                tip_center_z = float(params.get("tip_center_z"))
                touch_site_z = float(params.get("touch_site_z"))
                return max(0.0, 2.0 * abs(tip_center_z - touch_site_z))
            except (TypeError, ValueError):
                pass

        return float(cls._sensor_cfg_tip_length_m(sensor_cfg))

    def _nominal_force_location_geom_length_m(self):
        active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
        tactile_candidates = [
            str(ch)
            for ch in list(getattr(self.sensor_layout, "tactile_channels", []) or [])
            if self._is_complex_force_location_channel(ch)
        ]
        lengths = []
        for ch in tactile_candidates:
            cfg = active_cfg.get(str(ch), {}) if isinstance(active_cfg, dict) else {}
            lengths.append(float(self._sensor_cfg_projection_length_m(cfg)))
        if lengths:
            return float(sum(lengths) / len(lengths))
        return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

    def _is_complex_force_location_channel(self, channel):
        ch = str(channel or "")
        if not ch:
            return False
        cached = getattr(self, "_complex_channels", None)
        if cached is not None:
            return ch in cached
        active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
        cfg = active_cfg.get(ch, {}) if isinstance(active_cfg, dict) else {}
        family = sensor_defaults.infer_sensor_family(str(cfg.get("model", "ideal") or "ideal"))
        if family in sensor_defaults.SURROGATE_SENSOR_FAMILIES:
            return True
        processor = getattr(getattr(self, "env", None), "sensor_processors", {}).get(ch)
        if processor is None:
            return False
        try:
            sig = np.asarray(processor.signal_vector(), dtype=np.float64).reshape(-1)
            if sig.size > 1:
                return True
        except Exception:
            pass
        return False

    def _build_channel_classification_cache(self):
        """Pre-compute surrogate and complex channel sets for the current scenario."""
        surrogate_set = set()
        complex_set = set()
        active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
        for ch_key, cfg in active_cfg.items():
            ch = str(ch_key)
            model_name = str(dict(cfg or {}).get("model", "ideal") or "ideal")
            family = sensor_defaults.infer_sensor_family(model_name)
            if family in sensor_defaults.SURROGATE_SENSOR_FAMILIES:
                surrogate_set.add(ch)
                complex_set.add(ch)
                continue
            processor = getattr(getattr(self, "env", None), "sensor_processors", {}).get(ch)
            if processor is not None:
                try:
                    sig = np.asarray(processor.signal_vector(), dtype=np.float64).reshape(-1)
                    if sig.size > 1:
                        complex_set.add(ch)
                except Exception:
                    pass
        self._surrogate_channels = frozenset(surrogate_set)
        self._complex_channels = frozenset(complex_set)

    @staticmethod
    def _weighted_xy(contact_xy_by_channel, weight_map):
        if (not isinstance(contact_xy_by_channel, dict)) or (not isinstance(weight_map, dict)):
            return None

        weighted_sum = np.zeros(2, dtype=np.float64)
        total_weight = 0.0
        for channel, xy in contact_xy_by_channel.items():
            if channel not in weight_map:
                continue
            try:
                w = max(0.0, float(weight_map.get(channel, 0.0)))
            except (TypeError, ValueError):
                w = 0.0
            if w <= 0.0:
                continue

            try:
                xy_arr = np.asarray(xy, dtype=np.float64).reshape(-1)
            except (TypeError, ValueError):
                continue
            if xy_arr.size < 2:
                continue

            weighted_sum += w * np.array([float(xy_arr[0]), float(xy_arr[1])], dtype=np.float64)
            total_weight += w

        if total_weight <= 1e-9:
            return None
        out = weighted_sum / total_weight
        return float(out[0]), float(out[1])

    def _active_tactile_channels(self, obs):
        configured = [
            str(ch) for ch in getattr(self.sensor_layout, "tactile_channels", [])
            if str(ch) in obs
        ]
        if configured:
            return configured

        fallback = sorted([
            str(k) for k in obs.keys()
            if ("tactile" in str(k).lower()) or ("touch" in str(k).lower())
        ])
        return fallback

    def _tactile_force_from_adc(self, channel, adc_value):
        channel = str(channel)
        adc_value = float(adc_value)

        if channel in self.env.sensor_processors:
            force_value = float(self.env.sensor_processors[channel].infer_force(adc_value))
        else:
            force_value = adc_value

        channel_sign = float(self.sensor_force_signs.get(channel, self.tactile_force_sign))
        return float(channel_sign * force_value)

    def _raw_sensor_scalar(self, sensor_name):
        if self.env is None or self.env.model is None or self.env.data is None:
            return None

        sensor_name = str(sensor_name or "")
        if not sensor_name:
            return None

        try:
            sensor_id = mujoco.mj_name2id(self.env.model, mujoco.mjtObj.mjOBJ_SENSOR, sensor_name)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return None
        if sensor_id < 0:
            return None

        try:
            adr = int(self.env.model.sensor_adr[sensor_id])
            dim = int(self.env.model.sensor_dim[sensor_id])
        except (AttributeError, TypeError, ValueError, IndexError):
            return None
        if dim <= 0:
            return None

        try:
            raw = np.array(self.env.data.sensordata[adr:adr + dim], dtype=np.float64).flatten()
        except (AttributeError, TypeError, ValueError, IndexError):
            return None
        if raw.size == 0:
            return None
        if raw.size >= 3:
            axis = int(np.argmax(np.abs(raw)))
            return float(raw[axis])
        return float(raw[0])

    def _ideal_tactile_force(self, channel, obs=None):
        if isinstance(obs, dict):
            modeled_force_map = obs.get("__ideal_forces__")
            if isinstance(modeled_force_map, dict) and channel in modeled_force_map:
                try:
                    raw_force = float(modeled_force_map.get(channel))
                except (TypeError, ValueError):
                    raw_force = None
                if raw_force is not None:
                    channel_sign = float(self.sensor_force_signs.get(channel, self.tactile_force_sign))
                    return float(channel_sign * raw_force)

        raw_force = self._raw_sensor_scalar(channel)
        if raw_force is None:
            return None
        channel_sign = float(self.sensor_force_signs.get(channel, self.tactile_force_sign))
        return float(channel_sign * float(raw_force))

    @staticmethod
    def _aggregate_tactile_force(force_values):
        if not force_values:
            return 0.0

        values = np.array([max(0.0, float(v)) for v in force_values], dtype=np.float64)
        return float(np.mean(values))

    def _controller_filter_force_context(self, raw, peak, x_prev=0.0):
        """Build a physically anchored force envelope for input filtering."""

        with self.state.lock:
            target_force = float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
            scenario_force = float(getattr(self.state, "scenario_max_force_n", ui_defaults.DEFAULT_SCENARIO_MAX_FORCE_N))

        target_force = float(max(0.0, target_force))
        scenario_force = float(max(0.0, scenario_force))
        command_force = float(max(target_force, scenario_force))

        anchor_force = float(max(0.25, x_prev, command_force))
        observed_force = float(max(0.0, raw, peak))
        observed_limited = float(min(observed_force, 2.0 * anchor_force))

        force_ref = float(max(anchor_force, observed_limited))
        force_cap = float(max(2.0, 1.8 * force_ref))
        innovation_scale = float(max(0.03, 0.35 * force_ref))
        zero_force_eps = float(max(1e-9, 1e-4 * force_ref))

        return {
            "force_ref": force_ref,
            "force_cap": force_cap,
            "innovation_scale": innovation_scale,
            "zero_force_eps": zero_force_eps,
        }

    def _apply_abg_force_filter(self, raw, peak):
        rate_hz = float(max(1e-3, float(getattr(self, "controller_rate_hz", 50.0))))
        nominal_dt = float(1.0 / rate_hz)
        dt_raw = float(getattr(self, "_controller_last_dt_s", nominal_dt))
        dt = float(max(0.25 * nominal_dt, min(4.0 * nominal_dt, dt_raw)))
        gain_dt = float(max(nominal_dt, dt))

        alpha = float(max(0.0, min(1.0, getattr(self, "_smart_force_alpha", 0.2))))
        beta = float(max(0.0, min(1.0, getattr(self, "_smart_force_beta", 0.10))))
        gamma = float(max(0.0, min(1.0, getattr(self, "_smart_force_gamma", 0.01))))

        initialized = bool(getattr(self, "_smart_force_filter_initialized", False))
        if not initialized:
            self._smart_force_filtered = float(raw)
            self._smart_force_velocity = 0.0
            self._smart_force_acceleration = 0.0
            self._smart_force_filter_initialized = True
            return float(raw)

        x_prev = float(getattr(self, "_smart_force_filtered", raw))
        v_prev = float(getattr(self, "_smart_force_velocity", 0.0))
        a_prev = float(getattr(self, "_smart_force_acceleration", 0.0))

        if not math.isfinite(x_prev):
            x_prev = float(raw)
        if not math.isfinite(v_prev):
            v_prev = 0.0
        if not math.isfinite(a_prev):
            a_prev = 0.0

        ctx = self._controller_filter_force_context(raw=raw, peak=peak, x_prev=x_prev)
        force_ref = float(ctx["force_ref"])
        force_cap = float(ctx["force_cap"])
        innovation_scale = float(ctx["innovation_scale"])
        zero_force_eps = float(ctx["zero_force_eps"])

        vel_cap = float(force_cap / max(1e-6, nominal_dt))
        acc_cap = float(vel_cap / max(1e-6, nominal_dt))

        x_prev = float(max(0.0, min(force_cap, x_prev)))
        v_prev = float(max(-vel_cap, min(vel_cap, v_prev)))
        a_prev = float(max(-acc_cap, min(acc_cap, a_prev)))

        # Damp momentum near zero-contact phases to avoid rebound spikes.
        if raw <= zero_force_eps:
            if x_prev <= zero_force_eps:
                self._smart_force_filtered = 0.0
                self._smart_force_velocity = 0.0
                self._smart_force_acceleration = 0.0
                self._smart_force_filter_initialized = True
                return 0.0
            v_prev *= 0.35
            a_prev *= 0.20

        x_pred = x_prev + (v_prev * dt) + (0.5 * a_prev * dt * dt)
        v_pred = v_prev + (a_prev * dt)
        x_pred = float(max(0.0, min(force_cap, x_pred)))
        v_pred = float(max(-vel_cap, min(vel_cap, v_pred)))

        residual = float(raw - x_pred)
        residual_soft = float(innovation_scale * np.tanh(residual / max(1e-9, innovation_scale)))
        innovation_ratio = float(abs(residual_soft) / max(1e-9, innovation_scale))
        innovation_gate = float(1.0 / (1.0 + innovation_ratio))

        beta_eff = float(beta * (0.30 + (0.70 * innovation_gate)))
        gamma_eff = float(gamma * (0.15 + (0.85 * innovation_gate * innovation_gate)))

        x_new = x_pred + (alpha * residual_soft)
        v_new = v_pred + ((beta_eff / max(1e-9, gain_dt)) * residual_soft)
        a_new = a_prev + ((2.0 * gamma_eff / max(1e-12, gain_dt * gain_dt)) * residual_soft)

        # Bound per-step movement in filtered force so outliers cannot inject
        # unrealistic force jumps into closed-loop control.
        step_cap = float(max(0.02, (0.08 + 0.42 * alpha) * force_ref))
        x_new = float(max(x_prev - step_cap, min(x_prev + step_cap, x_new)))

        if not math.isfinite(x_new):
            x_new = raw
        if not math.isfinite(v_new):
            v_new = 0.0
        if not math.isfinite(a_new):
            a_new = 0.0

        self._smart_force_filtered = float(max(0.0, min(force_cap, x_new)))
        self._smart_force_velocity = float(max(-vel_cap, min(vel_cap, v_new)))
        self._smart_force_acceleration = float(max(-acc_cap, min(acc_cap, a_new)))
        self._smart_force_filter_initialized = True
        return float(self._smart_force_filtered)

    def _apply_robust_lpf_force_filter(self, raw, peak):
        """Robust single-state filter with bounded innovation and slew."""

        alpha = float(max(0.0, min(1.0, getattr(self, "_smart_force_alpha", 0.2))))
        beta = float(max(0.0, min(1.0, getattr(self, "_smart_force_beta", 0.10))))
        gamma = float(max(0.0, min(1.0, getattr(self, "_smart_force_gamma", 0.01))))

        initialized = bool(getattr(self, "_smart_force_filter_initialized", False))
        if not initialized:
            self._smart_force_filtered = float(raw)
            self._smart_force_velocity = 0.0
            self._smart_force_acceleration = 0.0
            self._smart_force_filter_initialized = True
            return float(raw)

        prev = float(getattr(self, "_smart_force_filtered", raw))
        if not math.isfinite(prev):
            prev = float(raw)

        ctx = self._controller_filter_force_context(raw=raw, peak=peak, x_prev=prev)
        force_ref = float(ctx["force_ref"])
        force_cap = float(ctx["force_cap"])
        innovation_scale = float(max(0.02, (0.10 + 0.90 * beta) * force_ref))
        zero_force_eps = float(ctx["zero_force_eps"])

        innovation = float(raw - prev)
        robust_innovation = float(innovation_scale * np.tanh(innovation / max(1e-9, innovation_scale)))
        candidate = float(prev + (alpha * robust_innovation))

        # Gamma controls a hard per-step slew cap to keep optimization search
        # stable even under adversarial/noisy candidates.
        slew_cap = float(max(0.02, (0.04 + 0.96 * gamma) * force_ref))
        candidate = float(max(prev - slew_cap, min(prev + slew_cap, candidate)))
        candidate = float(max(0.0, min(force_cap, candidate)))

        if raw <= zero_force_eps and candidate <= zero_force_eps:
            candidate = 0.0

        self._smart_force_filtered = float(candidate)
        self._smart_force_velocity = 0.0
        self._smart_force_acceleration = 0.0
        self._smart_force_filter_initialized = True
        return float(self._smart_force_filtered)

    def _compute_force_observation(self, obs, include_diagnostics=True):
        tactile_adc = {}
        tactile_force = {}
        tactile_ideal_force = {}
        signal_summaries = {}
        contact_xy_by_channel = {}
        noise_components = self._sensor_noise_component_config()
        noise_timing = self._sensor_noise_timing()
        raw_signal_map = obs.get("__sensor_signals__", {}) if (include_diagnostics and isinstance(obs, dict)) else {}
        raw_contact_ctx = obs.get("__contact_context__", {}) if (include_diagnostics and isinstance(obs, dict)) else {}
        complex_channel_count = 0

        active_channels = self._active_tactile_channels(obs)
        for channel in active_channels:
            scalar = obs_scalar(obs, channel)
            if scalar is None:
                continue
            noise_mode = str(getattr(self, "_noise_mode", "full") or "full")
            if noise_mode == "lite":
                noisy_scalar = float(
                    self._apply_sensor_noise_lite(
                        channel,
                        scalar,
                        components=noise_components,
                        timing=noise_timing,
                    )
                )
            else:
                noisy_scalar = float(
                    self._apply_sensor_measurement_noise(
                        channel,
                        scalar,
                        components=noise_components,
                        timing=noise_timing,
                    )
                )
            tactile_adc[channel] = noisy_scalar
            ideal_force = self._ideal_tactile_force(channel, obs=obs)
            inferred_force = self._tactile_force_from_adc(channel, noisy_scalar)
            if self._channel_uses_surrogate_family(channel) and (ideal_force is not None):
                # Surrogate inverse can be reading-invariant; use noisy reading ratio proxy.
                surrogate_force = self._surrogate_force_from_noisy_reading(
                    clean_reading=scalar,
                    noisy_reading=noisy_scalar,
                    ideal_force=ideal_force,
                )
                tactile_force[channel] = float(inferred_force if surrogate_force is None else surrogate_force)
            else:
                tactile_force[channel] = float(inferred_force)
            if ideal_force is not None:
                tactile_ideal_force[channel] = float(ideal_force)

            if include_diagnostics and isinstance(raw_signal_map, dict) and channel in raw_signal_map:
                vec = np.asarray(raw_signal_map.get(channel), dtype=np.float64).reshape(-1)
                if vec.size > 0:
                    signal_summaries[channel] = {
                        "dim": int(vec.size),
                        "l2": float(np.linalg.norm(vec)),
                        "mean": float(np.mean(vec)),
                        "max_abs": float(np.max(np.abs(vec))),
                    }

            if include_diagnostics and isinstance(raw_contact_ctx, dict):
                ctx = raw_contact_ctx.get(channel)
                if isinstance(ctx, dict):
                    if not self._is_complex_force_location_channel(channel):
                        continue
                    complex_channel_count += 1
                    has_surface = bool(ctx.get("contact_surface_has_data", False))
                    xy = ctx.get("contact_surface_xy", None)
                    if not has_surface:
                        continue
                    if isinstance(xy, (list, tuple, np.ndarray)) and len(xy) >= 2:
                        try:
                            contact_xy_by_channel[channel] = (float(xy[0]), float(xy[1]))
                        except (TypeError, ValueError):
                            pass

        raw_smart_force = self._aggregate_tactile_force(list(tactile_force.values()))
        raw_ideal_force = self._aggregate_tactile_force(list(tactile_ideal_force.values()))
        peak_force = float(max((abs(float(v)) for v in tactile_force.values()), default=0.0))
        smart_force = self._stabilize_smart_force(raw_smart_force, peak_force)

        if include_diagnostics:
            est_xy = self._weighted_xy(contact_xy_by_channel, tactile_force)
            ideal_xy = self._weighted_xy(contact_xy_by_channel, tactile_ideal_force)
            contact_radius = 0.0
            if contact_xy_by_channel:
                radii = [
                    float(np.linalg.norm(np.asarray(xy, dtype=np.float64)))
                    for xy in contact_xy_by_channel.values()
                ]
                if radii:
                    contact_radius = float(max(radii))
            geom_radius = float(self._nominal_force_location_geom_radius_m())
            geom_length = float(self._nominal_force_location_geom_length_m())
        else:
            est_xy = (float("nan"), float("nan"))
            ideal_xy = (float("nan"), float("nan"))
            contact_radius = 0.0
            geom_radius = 0.0
            geom_length = 0.0
            complex_channel_count = 0
        return (
            float(smart_force),
            float(raw_smart_force),
            float(peak_force),
            dict(tactile_adc),
            dict(tactile_force),
            float(raw_ideal_force),
            dict(tactile_ideal_force),
            dict(signal_summaries),
            est_xy,
            ideal_xy,
            float(contact_radius),
            float(geom_radius),
            float(geom_length),
            int(complex_channel_count),
        )

    def _stabilize_smart_force(self, raw_force, peak_force):
        """Apply runtime force filtering before controller-specific micro-smoothing.

        This stage handles spike rejection and physically anchored force bounds.
        PID then applies a mild local LPF for residual jitter damping near low
        contact forces, keeping the two stages complementary rather than redundant.
        """

        raw = max(0.0, float(raw_force))
        peak = max(0.0, float(peak_force))

        if not bool(getattr(self, "_smart_force_filter_enabled", True)):
            self._smart_force_filtered = float(raw)
            self._smart_force_velocity = 0.0
            self._smart_force_acceleration = 0.0
            self._smart_force_filter_initialized = False
            self._smart_force_filter_method_active = ""
            return float(raw)

        method = str(
            ui_defaults.canonical_input_filter_method(
                getattr(self, "_smart_force_filter_method", "lpf")
            )
        )
        active_method = str(getattr(self, "_smart_force_filter_method_active", "") or "")
        if active_method != method:
            self._smart_force_filter_initialized = False
            self._smart_force_velocity = 0.0
            self._smart_force_acceleration = 0.0
            self._smart_force_filter_method_active = str(method)

        if method == "abg":
            return float(self._apply_abg_force_filter(raw, peak))
        if method == "robust_lpf":
            return float(self._apply_robust_lpf_force_filter(raw, peak))

        alpha = float(max(0.0, min(1.0, getattr(self, "_smart_force_alpha", 0.2))))
        prev = float(getattr(self, "_smart_force_filtered", raw))
        if not math.isfinite(prev):
            prev = float(raw)
        self._smart_force_filtered = float((alpha * raw) + ((1.0 - alpha) * prev))
        self._smart_force_velocity = 0.0
        self._smart_force_acceleration = 0.0
        self._smart_force_filter_initialized = True

        return float(self._smart_force_filtered)

    def _adc_zero_baseline(self, sensor_key, fallback_adc=0.0):
        if not sensor_key:
            return float(fallback_adc)
        processor = getattr(self.env, "sensor_processors", {}).get(sensor_key)
        if processor is None:
            return float(fallback_adc)
        if hasattr(processor, "zero_adc"):
            try:
                return float(getattr(processor, "zero_adc"))
            except (TypeError, ValueError):
                pass
        if hasattr(processor, "min_val"):
            try:
                return float(getattr(processor, "min_val"))
            except (TypeError, ValueError):
                pass
        return float(fallback_adc)
