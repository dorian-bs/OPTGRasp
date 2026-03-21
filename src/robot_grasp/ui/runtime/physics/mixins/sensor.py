"""Sensor and force-processing mixin for the UI physics runtime."""

import numpy as np
import mujoco

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.utils import (
    available_sensor_names_from_xml,
    obs_scalar,
    sensor_force_bounds,
    sensor_measurement_bounds,
    torque_scalar,
)


class PhysicsThreadSensorMixin:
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
            return float(np.mean(np.asarray(radii, dtype=np.float64)))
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
            return float(np.mean(np.asarray(lengths, dtype=np.float64)))
        return float(sensor_defaults.DEFAULT_TIP_LENGTH_M)

    def _is_complex_force_location_channel(self, channel):
        ch = str(channel or "")
        if not ch:
            return False

        active_cfg = dict(getattr(self, "active_sensor_config", {}) or {})
        cfg = active_cfg.get(ch, {}) if isinstance(active_cfg, dict) else {}
        family = sensor_defaults.infer_sensor_family(str(cfg.get("model", "ideal") or "ideal"))
        if family in set(sensor_defaults.SURROGATE_SENSOR_FAMILIES):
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

    @staticmethod
    def _available_sensor_names_from_xml(xml_path):
        return available_sensor_names_from_xml(xml_path)

    @staticmethod
    def _torque_scalar(obs, key):
        return torque_scalar(obs, key)

    @staticmethod
    def _obs_scalar(obs, key):
        return obs_scalar(obs, key)

    @staticmethod
    def _sensor_measurement_bounds(active_config):
        return sensor_measurement_bounds(active_config, DATA_DIR)

    @staticmethod
    def _sensor_force_bounds(active_config):
        return sensor_force_bounds(active_config, DATA_DIR)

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

    def _compute_force_observation(self, obs):
        tactile_adc = {}
        tactile_force = {}
        tactile_ideal_force = {}
        signal_summaries = {}
        contact_xy_by_channel = {}
        raw_signal_map = obs.get("__sensor_signals__", {}) if isinstance(obs, dict) else {}
        raw_contact_ctx = obs.get("__contact_context__", {}) if isinstance(obs, dict) else {}
        complex_channel_count = 0

        for channel in self._active_tactile_channels(obs):
            scalar = self._obs_scalar(obs, channel)
            if scalar is None:
                continue
            tactile_adc[channel] = float(scalar)
            tactile_force[channel] = self._tactile_force_from_adc(channel, scalar)
            ideal_force = self._ideal_tactile_force(channel, obs=obs)
            if ideal_force is not None:
                tactile_ideal_force[channel] = float(ideal_force)

            if isinstance(raw_signal_map, dict) and channel in raw_signal_map:
                vec = np.asarray(raw_signal_map.get(channel), dtype=np.float64).reshape(-1)
                if vec.size > 0:
                    signal_summaries[channel] = {
                        "dim": int(vec.size),
                        "l2": float(np.linalg.norm(vec)),
                        "mean": float(np.mean(vec)),
                        "max_abs": float(np.max(np.abs(vec))),
                    }

            if isinstance(raw_contact_ctx, dict):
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
        raw = max(0.0, float(raw_force))
        _ = peak_force

        if not bool(getattr(self, "_smart_force_filter_enabled", True)):
            self._smart_force_filtered = float(raw)
            return float(raw)

        alpha = float(np.clip(getattr(self, "_smart_force_alpha", 0.2), 0.0, 1.0))
        self._smart_force_filtered = (alpha * raw) + ((1.0 - alpha) * float(self._smart_force_filtered))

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
