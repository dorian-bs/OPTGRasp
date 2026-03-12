"""Sensor and force-processing mixin for the UI physics runtime."""

import numpy as np
import mujoco

from robot_grasp.config.paths import DATA_DIR
from robot_grasp.robotics.sensing.utils import (
    available_sensor_names_from_xml,
    obs_scalar,
    sensor_force_bounds,
    sensor_measurement_bounds,
    torque_scalar,
)


class PhysicsThreadSensorMixin:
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

        values = np.array([float(v) for v in force_values], dtype=np.float64)
        if values.size == 1:
            return float(values[0])

        if values.size >= 3:
            # Multi-finger grasp balancing: avoid letting one/two highly-loaded
            # fingers satisfy the global force target too early.
            mean_f = float(np.mean(values))
            q25_f = float(np.percentile(values, 25.0))
            return float((0.65 * q25_f) + (0.35 * mean_f))

        avg_f = float(np.mean(values))
        max_f = float(np.max(values))
        min_f = float(np.min(values))
        imbalance = abs(max_f - min_f)
        blend = float(np.clip(imbalance / 1.2, 0.0, 1.0))
        return float((blend * max_f) + ((1.0 - blend) * avg_f))

    def _compute_force_observation(self, obs):
        tactile_adc = {}
        tactile_force = {}
        tactile_ideal_force = {}
        signal_summaries = {}
        raw_signal_map = obs.get("__sensor_signals__", {}) if isinstance(obs, dict) else {}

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

        raw_smart_force = self._aggregate_tactile_force(list(tactile_force.values()))
        raw_ideal_force = self._aggregate_tactile_force(list(tactile_ideal_force.values()))
        peak_force = float(max((abs(float(v)) for v in tactile_force.values()), default=0.0))
        smart_force = self._stabilize_smart_force(raw_smart_force, peak_force)
        return (
            float(smart_force),
            float(raw_smart_force),
            float(peak_force),
            dict(tactile_adc),
            dict(tactile_force),
            float(raw_ideal_force),
            dict(tactile_ideal_force),
            dict(signal_summaries),
        )

    def _stabilize_smart_force(self, raw_force, peak_force):
        raw = max(0.0, float(raw_force))
        peak = max(0.0, float(peak_force))

        if self._smart_force_contact:
            if peak < self._smart_force_contact_off:
                self._smart_force_contact = False
        else:
            if peak > self._smart_force_contact_on:
                self._smart_force_contact = True

        alpha = self._smart_force_alpha_contact if self._smart_force_contact else self._smart_force_alpha_free
        self._smart_force_filtered = (alpha * raw) + ((1.0 - alpha) * float(self._smart_force_filtered))

        if (not self._smart_force_contact) and (abs(self._smart_force_filtered) < self._smart_force_deadband):
            self._smart_force_filtered = 0.0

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
