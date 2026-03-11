"""Sensor preset library and topology-aware auto-selection helpers."""

from __future__ import annotations

import copy
from typing import Dict, Iterable, Mapping

from robot_grasp.robotics.robots.profiles import infer_sensor_layout, resolve_robot_profile
from robot_grasp.robotics.sensing.factory import infer_sensor_family, infer_is_ac_model


_GENERIC_MODEL = "N1_normal"


_ELECTRICAL_PRESETS: Dict[str, Dict[str, object]] = {
    "A1_electrical_surface": {
        "processor": "electrical_capacitive",
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "noise": {
            "gaussian_std": 5.0,
            "flicker_std": 2.1,
            "drift_std_per_s": 0.20,
            "outlier_prob_per_s": 0.012,
            "outlier_std": 11.0,
        },
        "deformation": {
            "stiffness_n_per_m": 1450.0,
            "max_deflection_m": 0.014,
            "loading_tau_s": 0.050,
            "unloading_tau_s": 0.110,
            "hysteresis_ratio": 0.34,
        },
        "geometry": {
            "model": "A1_surface_ring8",
        },
        "electrical": {
            "circuit": "capacitive_ac",
            "excitation_v": 3.3,
            "adc_gain": 980.0,
            "adc_offset": 240.0,
            "drive_frequency_hz": 95000.0,
            "demod_resistance_ohm": 22000.0,
            "dielectric_gap_m": 70e-6,
            "electrode_area_m2": 14e-6,
            "epsilon_r": 3.2,
            "parasitic_cap_f": 45e-12,
            "mechanical_deflection_per_newton_m": 1.8e-6,
        },
    },
    "F1_electrical_bridge": {
        "processor": "electrical_piezoresistive",
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "noise": {
            "gaussian_std": 2.6,
            "flicker_std": 1.0,
            "drift_std_per_s": 0.05,
            "outlier_prob_per_s": 0.006,
            "outlier_std": 6.0,
        },
        "deformation": {
            "stiffness_n_per_m": 6100.0,
            "max_deflection_m": 0.008,
            "loading_tau_s": 0.020,
            "unloading_tau_s": 0.040,
            "hysteresis_ratio": 0.12,
        },
        "geometry": {
            "model": "F1_triax_3site",
        },
        "electrical": {
            "circuit": "piezoresistive_bridge",
            "excitation_v": 3.3,
            "adc_gain": 1750.0,
            "adc_offset": 160.0,
            "resistance_ohm": 3500.0,
            "gauge_factor": 2.4,
            "strain_per_newton": 0.00032,
        },
    },
    "R1_electrical_quadrant": {
        "processor": "electrical_piezoresistive",
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "noise": {
            "gaussian_std": 3.1,
            "flicker_std": 1.2,
            "drift_std_per_s": 0.08,
            "outlier_prob_per_s": 0.01,
            "outlier_std": 8.0,
        },
        "deformation": {
            "stiffness_n_per_m": 2800.0,
            "max_deflection_m": 0.011,
            "loading_tau_s": 0.030,
            "unloading_tau_s": 0.060,
            "hysteresis_ratio": 0.20,
        },
        "geometry": {
            "model": "R1_quadrant_4site",
        },
        "electrical": {
            "circuit": "piezoresistive_bridge",
            "excitation_v": 3.3,
            "adc_gain": 1400.0,
            "adc_offset": 190.0,
            "resistance_ohm": 2800.0,
            "gauge_factor": 2.0,
            "strain_per_newton": 0.00042,
        },
    },
}


_FAMILY_PRESETS: Dict[str, Dict[str, object]] = {
    "N1": {
        "processor": "auto",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 1600.0,
            "max_deflection_m": 0.014,
            "loading_tau_s": 0.035,
            "unloading_tau_s": 0.060,
            "hysteresis_ratio": 0.22,
        },
        "noise": {
            "gaussian_std": 4.5,
            "flicker_std": 1.8,
            "drift_std_per_s": 0.18,
            "outlier_prob_per_s": 0.02,
            "outlier_std": 12.0,
        },
    },
    "Z1": {
        "processor": "auto",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 4200.0,
            "max_deflection_m": 0.010,
            "loading_tau_s": 0.030,
            "unloading_tau_s": 0.055,
            "hysteresis_ratio": 0.18,
        },
        "noise": {
            "gaussian_std": 3.0,
            "flicker_std": 1.2,
            "drift_std_per_s": 0.08,
            "outlier_prob_per_s": 0.01,
            "outlier_std": 8.0,
        },
    },
    "B1": {
        "processor": "auto",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 3600.0,
            "max_deflection_m": 0.010,
            "loading_tau_s": 0.028,
            "unloading_tau_s": 0.055,
            "hysteresis_ratio": 0.20,
            "temperature_coeff_per_c": -0.003,
        },
        "noise": {
            "gaussian_std": 3.2,
            "flicker_std": 1.4,
            "drift_std_per_s": 0.15,
            "outlier_prob_per_s": 0.015,
            "outlier_std": 9.0,
        },
    },
    "H1": {
        "processor": "auto",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": False,
        "enable_noise": True,
        "noise": {
            "gaussian_std": 2.0,
            "flicker_std": 1.0,
            "drift_std_per_s": 0.10,
            "outlier_prob_per_s": 0.008,
            "outlier_std": 6.5,
        },
    },
    "Q1": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 3000.0,
            "max_deflection_m": 0.011,
            "loading_tau_s": 0.030,
            "unloading_tau_s": 0.060,
            "hysteresis_ratio": 0.20,
            "strain_signal_gain": 3.0,
            "rate_signal_gain": 0.9,
        },
        "noise": {
            "gaussian_std": 3.5,
            "flicker_std": 1.6,
            "drift_std_per_s": 0.16,
            "outlier_prob_per_s": 0.02,
            "outlier_std": 10.0,
        },
        "ac": {
            "demod_gain": 0.9,
            "strain_gain": 28.0,
            "strain_quadratic_gain": 8.0,
            "rate_gain": 1.2,
            "temperature_gain": 1.4,
            "human_touch_gain": 9.0,
            "cross_talk_ratio": 0.03,
            "channel_variability": 0.02,
            "line_noise_amplitude": 0.4,
        },
    },
    "A1": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 1300.0,
            "max_deflection_m": 0.015,
            "loading_tau_s": 0.055,
            "unloading_tau_s": 0.120,
            "hysteresis_ratio": 0.36,
            "strain_signal_gain": 6.5,
            "rate_signal_gain": 1.4,
            "hysteresis_signal_gain": 1.2,
        },
        "noise": {
            "gaussian_std": 6.0,
            "flicker_std": 2.6,
            "drift_std_per_s": 0.25,
            "outlier_prob_per_s": 0.025,
            "outlier_std": 14.0,
        },
        "ac": {
            "demod_gain": 1.1,
            "strain_gain": 42.0,
            "strain_quadratic_gain": 15.0,
            "rate_gain": 2.4,
            "temperature_gain": 2.6,
            "human_touch_gain": 26.0,
            "cross_talk_ratio": 0.08,
            "channel_variability": 0.05,
            "line_noise_amplitude": 0.7,
        },
    },
    "A2": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 1700.0,
            "max_deflection_m": 0.013,
            "loading_tau_s": 0.045,
            "unloading_tau_s": 0.090,
            "hysteresis_ratio": 0.30,
            "strain_signal_gain": 5.2,
            "rate_signal_gain": 1.1,
            "hysteresis_signal_gain": 0.9,
        },
        "noise": {
            "gaussian_std": 4.8,
            "flicker_std": 2.1,
            "drift_std_per_s": 0.20,
            "outlier_prob_per_s": 0.022,
            "outlier_std": 12.0,
        },
        "ac": {
            "demod_gain": 1.05,
            "strain_gain": 36.0,
            "strain_quadratic_gain": 12.0,
            "rate_gain": 2.0,
            "temperature_gain": 2.2,
            "human_touch_gain": 24.0,
            "cross_talk_ratio": 0.07,
            "channel_variability": 0.05,
            "line_noise_amplitude": 0.65,
        },
    },
    "F1": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 6500.0,
            "max_deflection_m": 0.008,
            "loading_tau_s": 0.022,
            "unloading_tau_s": 0.040,
            "hysteresis_ratio": 0.12,
            "strain_signal_gain": 2.0,
            "rate_signal_gain": 0.6,
        },
        "noise": {
            "gaussian_std": 2.4,
            "flicker_std": 1.0,
            "drift_std_per_s": 0.06,
            "outlier_prob_per_s": 0.01,
            "outlier_std": 6.5,
        },
        "ac": {
            "demod_gain": 1.0,
            "strain_gain": 14.0,
            "strain_quadratic_gain": 5.0,
            "rate_gain": 1.2,
            "temperature_gain": 1.2,
            "human_touch_gain": 18.0,
            "cross_talk_ratio": 0.05,
            "channel_variability": 0.04,
            "line_noise_amplitude": 0.45,
        },
    },
    "F2": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 2600.0,
            "max_deflection_m": 0.011,
            "loading_tau_s": 0.030,
            "unloading_tau_s": 0.060,
            "hysteresis_ratio": 0.18,
            "strain_signal_gain": 3.4,
            "rate_signal_gain": 0.9,
        },
        "noise": {
            "gaussian_std": 3.3,
            "flicker_std": 1.4,
            "drift_std_per_s": 0.10,
            "outlier_prob_per_s": 0.014,
            "outlier_std": 8.5,
        },
        "ac": {
            "demod_gain": 1.0,
            "strain_gain": 24.0,
            "strain_quadratic_gain": 8.0,
            "rate_gain": 1.5,
            "temperature_gain": 1.4,
            "human_touch_gain": 20.0,
            "cross_talk_ratio": 0.06,
            "channel_variability": 0.04,
            "line_noise_amplitude": 0.5,
        },
    },
    "G1": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 1800.0,
            "max_deflection_m": 0.013,
            "loading_tau_s": 0.040,
            "unloading_tau_s": 0.075,
            "hysteresis_ratio": 0.24,
            "strain_signal_gain": 4.8,
            "rate_signal_gain": 1.0,
            "hysteresis_signal_gain": 0.8,
        },
        "noise": {
            "gaussian_std": 4.0,
            "flicker_std": 1.7,
            "drift_std_per_s": 0.13,
            "outlier_prob_per_s": 0.015,
            "outlier_std": 10.0,
        },
        "ac": {
            "demod_gain": 1.05,
            "strain_gain": 33.0,
            "strain_quadratic_gain": 11.0,
            "rate_gain": 1.9,
            "temperature_gain": 2.0,
            "human_touch_gain": 25.0,
            "cross_talk_ratio": 0.07,
            "channel_variability": 0.05,
            "line_noise_amplitude": 0.6,
        },
    },
    "R1": {
        "processor": "ac",
        "method": "isotonic",
        "clean_data": True,
        "poly_degree": 3,
        "enable_physics": True,
        "enable_deformation": True,
        "enable_noise": True,
        "deformation": {
            "stiffness_n_per_m": 3000.0,
            "max_deflection_m": 0.011,
            "loading_tau_s": 0.032,
            "unloading_tau_s": 0.060,
            "hysteresis_ratio": 0.22,
            "strain_signal_gain": 3.2,
            "rate_signal_gain": 0.8,
        },
        "noise": {
            "gaussian_std": 3.6,
            "flicker_std": 1.5,
            "drift_std_per_s": 0.11,
            "outlier_prob_per_s": 0.013,
            "outlier_std": 9.0,
        },
        "ac": {
            "demod_gain": 1.0,
            "strain_gain": 22.0,
            "strain_quadratic_gain": 8.5,
            "rate_gain": 1.5,
            "temperature_gain": 1.6,
            "human_touch_gain": 5.0,
            "cross_talk_ratio": 0.05,
            "channel_variability": 0.04,
            "line_noise_amplitude": 0.5,
        },
    },
}


_PROFILE_ROLE_TO_MODEL: Dict[str, Dict[str, str]] = {
    "pincer": {
        "left": "N1_normal",
        "right": "N1_normal",
        "single": "N1_normal",
        "default": "N1_normal",
    },
    "pincer_hanging": {
        "left": "N1_normal",
        "right": "N1_normal",
        "single": "N1_normal",
        "default": "N1_normal",
    },
    "pincer_three_finger": {
        "left": "N1_normal",
        "middle": "N1_normal",
        "right": "N1_normal",
        "single": "N1_normal",
        "default": "N1_normal",
    },
    "pincer_four_finger_cube": {
        "left": "N1_normal",
        "front": "N1_normal",
        "right": "N1_normal",
        "back": "N1_normal",
        "single": "N1_normal",
        "default": "N1_normal",
    },
    "robotiq_2f85": {
        "left": "N1_normal",
        "right": "N1_normal",
        "single": "N1_normal",
        "default": "N1_normal",
    },
}


def _sensor_role(sensor_name: str, fallback_index: int = 0, total: int = 1) -> str:
    lname = str(sensor_name or "").lower()

    if ("left" in lname) or ("_l" in lname) or lname.startswith("l_") or ("finger_1" in lname) or ("f1" in lname):
        return "left"
    if ("right" in lname) or ("_r" in lname) or lname.startswith("r_") or ("finger_2" in lname) or ("f2" in lname):
        return "right"
    if "front" in lname:
        return "front"
    if "back" in lname:
        return "back"
    if "middle" in lname or "center" in lname:
        return "middle"

    if total <= 1:
        return "single"
    if fallback_index == 0:
        return "left"
    if fallback_index == total - 1:
        return "right"
    return "middle"


def _model_for_sensor_role(profile_id: str, role: str) -> str:
    table = _PROFILE_ROLE_TO_MODEL.get(str(profile_id), _PROFILE_ROLE_TO_MODEL.get("pincer", {}))
    if role in table:
        return str(table[role])
    return str(table.get("default", _GENERIC_MODEL))


def sensor_preset_for_model(model_name: str, sensor_name: str = "") -> Dict[str, object]:
    """Return a ready-to-use preset dictionary for a concrete model id."""

    model = str(model_name or "").strip() or _GENERIC_MODEL
    if model in _ELECTRICAL_PRESETS:
        preset = copy.deepcopy(_ELECTRICAL_PRESETS[model])
        preset["model"] = model
        preset.setdefault("channel", 0)
        if sensor_name:
            preset["sensor_name"] = str(sensor_name)
        return preset

    family = infer_sensor_family(model)
    preset = copy.deepcopy(_FAMILY_PRESETS.get(family, _FAMILY_PRESETS.get("N1", {})))

    preset["model"] = model
    preset.setdefault("channel", 0)
    preset.setdefault("processor", "ac" if infer_is_ac_model(model) else "auto")
    preset.setdefault("method", "isotonic")
    preset.setdefault("clean_data", True)
    preset.setdefault("poly_degree", 3)
    preset.setdefault("enable_physics", True)
    preset.setdefault("enable_deformation", True)
    preset.setdefault("enable_noise", True)

    if not infer_is_ac_model(model):
        preset.pop("ac", None)

    lname = str(model).lower()
    if lname.endswith("_temp"):
        preset.setdefault("noise", {})
        preset["noise"]["drift_std_per_s"] = float(max(0.2, float(preset["noise"].get("drift_std_per_s", 0.2))))
    if lname.endswith("_human"):
        preset.setdefault("noise", {})
        preset["noise"]["outlier_prob_per_s"] = float(max(0.03, float(preset["noise"].get("outlier_prob_per_s", 0.03))))

    if sensor_name:
        preset["sensor_name"] = str(sensor_name)

    return preset


def recommended_model_for_sensor(xml_rel_path: str, sensor_name: str, fallback_index: int = 0, total: int = 1) -> str:
    """Return recommended model id for one tactile sensor channel in an XML profile."""

    profile = resolve_robot_profile(xml_rel_path)
    profile_id = str(profile.profile_id) if profile is not None else ""
    role = _sensor_role(sensor_name, fallback_index=fallback_index, total=total)
    return _model_for_sensor_role(profile_id, role)


def auto_sensor_overrides_for_xml(
    xml_rel_path: str,
    available_sensors: Iterable[str],
    tactile_tokens: Iterable[str] | None = None,
) -> Dict[str, Dict[str, object]]:
    """Build profile/topology-aware tactile sensor overrides for a given XML."""

    sensors = [str(s) for s in available_sensors if str(s)]
    layout = infer_sensor_layout(xml_rel_path, sensors)
    tactile = list(layout.tactile_channels)

    if tactile_tokens:
        tokens = [str(t).lower() for t in tactile_tokens if str(t)]
        tactile = [
            s for s in tactile
            if any(tok in str(s).lower() for tok in tokens)
        ]

    tactile = sorted(tactile)
    overrides: Dict[str, Dict[str, object]] = {}

    total = len(tactile)
    for idx, sensor_name in enumerate(tactile):
        model_name = recommended_model_for_sensor(
            xml_rel_path=xml_rel_path,
            sensor_name=sensor_name,
            fallback_index=idx,
            total=max(1, total),
        )
        cfg = sensor_preset_for_model(model_name, sensor_name=sensor_name)
        cfg["channel"] = int(cfg.get("channel", 0))
        overrides[str(sensor_name)] = cfg

    return overrides
