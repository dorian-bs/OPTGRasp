"""Regression tests for analysis-ready optimization result exports."""

from robot_grasp.optimization.core.result_export import (
    build_comparison_row,
    build_fitness_component_summary,
    build_scenario_details,
    enrich_candidate_rows,
    fitness_weights_from_config,
)


def _candidate_row() -> dict:
    return {
        "candidate": {
            "family": "P1",
            "sensor_group": ["tip0", "tip1"],
            "scenario_id": "manual_hold",
            "controller_type": "PID",
            "noise_quality_preset": "high",
            "pid_kp": 12.5,
            "pid_ki": 0.2,
            "pid_kd": 0.03,
            "controller_sampling_rate_hz": 120.0,
            "young": 125000.0,
            "damping": 0.08,
            "poisson": 0.44,
        },
        "fitness": -1.345,
        "metrics": {
            "mean_abs_error": 0.5,
            "mean_overshoot": 0.25,
            "smoothness_penalty": 0.1,
            "effort_penalty": 0.2,
            "manufacturing_cost_usd": 35.0,
            "manufacturing_cost_normalized": 0.35,
        },
        "generation": 4,
    }


def test_enrich_candidate_rows_adds_weighted_fitness_terms():
    weights = fitness_weights_from_config(
        {
            "tracking_weight": 2.0,
            "overshoot_weight": 1.5,
            "smoothness_weight": 0.5,
            "effort_weight": 0.25,
            "cost_weight": 3.0,
            "warmup_skip_s": 0.1,
        }
    )

    enriched = enrich_candidate_rows([_candidate_row()], weights)

    components = enriched[0]["fitness_components"]
    assert components["quality_factors"]["mean_abs_error"] == 0.5
    assert components["weights"]["tracking"] == 2.0
    assert components["weighted_penalties"]["tracking"] == 1.0
    assert round(components["weighted_penalties"]["cost"], 6) == 1.05
    assert round(components["score_from_components"], 6) == -2.525


def test_fitness_summary_and_comparison_row_are_excel_ready():
    weights = fitness_weights_from_config({"tracking_weight": 2.0, "cost_weight": 3.0})
    enriched = enrich_candidate_rows([_candidate_row()], weights)
    summary = build_fitness_component_summary(enriched, weights)
    search_space = {
        "sensor_groups": [["tip0", "tip1"]],
        "sensor_families": ["P1", "N1"],
        "scenarios": ["manual_hold", "grip_pulses"],
        "controller": {
            "types": ["PID"],
            "optimized_genes": ["pid_kp", "pid_ki"],
            "ranges": {"controller_input_filter_method": ["lpf"]},
        },
        "materials": {
            "mode": "continuous",
            "range_scope": "specific",
            "presets": ["balanced"],
            "object_presets": ["soft", "balanced"],
        },
        "sensing": {"noise_quality_presets": ["medium", "high"]},
    }
    evaluation_settings = {
        "xml_file": "pincer/two_finger/scene.xml",
        "active_profile": "default_config.json",
        "target_force_n": 1.2,
        "grasped_object": {
            "shape": "cube",
            "size_preset": "medium",
            "mass_kg": 0.01,
            "mesh": "",
            "material_preset": "soft",
        },
    }

    row = build_comparison_row(
        best_candidate_row=enriched[0],
        search_space=search_space,
        evaluation_settings=evaluation_settings,
        fitness_weights=weights,
        generation_count=4,
        elapsed_seconds=12.5,
    )

    assert summary["top_candidates"]["quality_factor_stats"]["mean_abs_error"]["mean"] == 0.5
    assert row["selected_sensor_families"] == "P1|N1"
    assert row["selected_sensor_groups"] == "tip0+tip1"
    assert row["selected_scenarios"] == "manual_hold|grip_pulses"
    assert row["object_shape"] == "cube"
    assert row["best_pid_kp"] == 12.5
    assert row["fitness_weight_tracking"] == 2.0
    assert row["quality_mean_abs_error"] == 0.5


def test_scenario_details_include_serialized_definition_and_summaries():
    details = build_scenario_details(["manual_hold"])

    assert details[0]["requested_scenario_id"] == "manual_hold"
    assert details[0]["scenario_id"] == "manual_hold"
    assert details[0]["duration_s"] >= 0.0
    assert "keyframes" in details[0]
    assert "target_force_summary" in details[0]