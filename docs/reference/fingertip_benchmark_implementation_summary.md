# Fingertip Benchmark Implementation Summary (LLM Handoff)

**Navigation:** [README](../../README.md) · [Code Reference](./code_reference.md) · [Paper Summary](./fingertip_benchmark_paper_2025_summary.md)

## 1) Purpose

- This implementation provides a simulation-side benchmarking and ranking pipeline for fingertip sensor families.
- It is designed to compare families using consistent computed metrics, then emit machine-readable and visual outputs for decision making.
- It operationalizes the paper-inspired benchmark intent in code, but using available modeled sensor data (`.mat`) and sensor processors.

## 2) What It Is and Is Not

- It is: a reproducible evaluator over available family-mode sensor models (`normal`, `bent`, `straight`, optional `human`, optional `temp`).
- It is: a relative ranking tool where quality is normalized across the currently evaluated set.
- It is not: a direct hardware runner or a full physical benchmark rig controller.
- It is not: an absolute, cross-dataset calibrated score; score values depend on the compared family subset and available modes.

## 3) Entrypoint and Core Files

- CLI entrypoint: `run/validation/fingertip_benchmark.py`
- Core benchmarking logic: `src/robot_grasp/robotics/sensing/benchmarking.py`
- Sensor processor construction: `src/robot_grasp/robotics/sensing/factory.py`
- Family/model presets: `src/robot_grasp/robotics/sensing/presets.py`
- Model path discovery and loading helpers: `src/robot_grasp/robotics/sensing/utils.py`
- Interactive dashboard renderer: `src/robot_grasp/plotting/sensor_validation.py`
- Contract tests: `src/tests/test_fingertip_benchmarking.py`

## 4) Expected Data Contract

- Sensor model root: `data/sensor_models/sensor_data/`
- Model naming convention: `sensor_<FAMILY>_<MODE>.mat`
- Typical modes: `normal`, `bent`, `straight`; optional `human`, `temp`
- Required arrays inside each `.mat`: `forces`, `measurements`
- `forces`: treated as 1D Newton sequence
- `measurements`: treated as 2D matrix `[sample, channel]` after reshaping

If model files are missing, those family/mode combinations are skipped. If no valid families remain, the CLI raises an error.

## 5) Runtime Pipeline

- Discover target families from CLI `--families` or from available model files.
- For each family and benchmark mode (`normal`, `bent`, `straight`):
- Load empirical `forces` and `measurements`.
- Build a triangular force profile using the 98th percentile force limit.
- Use modeled sensor processor for non-passive families.
- Use identity fallback (`reading = force`, `inferred = force`) for passive families or malformed single-point data.
- Compute per-mode metrics: sensitivity, inference RMSE, hysteresis.
- Select anchor mode (prefer `normal`, else first available mode).
- Optionally compute human-touch delta/ratio using `<family>_human` against baseline.
- Optionally compute temperature correlation/slope using `<family>_temp` across `24 C -> 38 C` sweep.
- Estimate effective channel count from covariance effective rank entropy.
- Aggregate metrics into one `FingertipBenchmarkResult` per family.
- Normalize metrics across families in this run and compute final `quality_score`.
- Sort descending by `quality_score`.

## 6) Key Computed Metrics

- `force_sensitivity_adc_per_n`: linear slope in low-force region (capped adaptive window)
- `force_inference_rmse_n`: RMSE between inferred and commanded force profile
- `hysteresis_index`: normalized loading-unloading loop discrepancy
- `orientation_anisotropy_index`: normalized spread of mode sensitivities
- `temperature_corr` and `temperature_slope_adc_per_c`
- `human_touch_delta_adc` and `human_touch_ratio`
- `channel_count` and `effective_channel_count`
- `multimodal_index` and `robustness_index`
- `quality_score`

Quality score is a weighted sum of normalized components:

- Sensitivity term: `0.28`
- RMSE term (inverted): `0.20`
- Hysteresis term (inverted): `0.12`
- Multimodal term: `0.22`
- Robustness term: `0.18`

Multimodal index combines:

- `0.45 * abs(temperature_corr)`
- `0.35 * abs(human_touch_ratio)`
- `0.20 * (effective_channel_count / channel_count)`

Robustness index is:

- `1 / (1 + anchor_rmse + 2 * anchor_hysteresis)`

## 7) Outputs Produced

- CSV summary: `data/plots/benchmarks/fingertip_benchmark_summary.csv`
- HTML dashboard: `data/plots/benchmarks/fingertip_benchmark_dashboard.html`
- Console top-k printout: family, score, sensitivity, RMSE, multimodal index

Dashboard panels:

- Overall quality bar chart
- Sensitivity vs RMSE scatter
- Multimodal index bar chart
- Orientation response curves (`normal`/`bent`/`straight`)

## 8) CLI Usage

Run from repository root:

```bash
python run/validation/fingertip_benchmark.py
python run/validation/fingertip_benchmark.py --families N1 Z1 A1 --without-deformation
python run/validation/fingertip_benchmark.py --families G1 A2 --with-noise --channel 0 --sample-count 240
```

Main flags:

- `--families`: subset of families
- `--channel`: modeled-data channel index
- `--with-noise`: enable noise model
- `--without-deformation`: disable deformation model
- `--sample-count`: samples per ramp half-cycle

## 9) Intended Behavior from Tests

- Effective channel estimator should distinguish redundant vs diverse channels.
- Hysteresis index should detect loop-area-like offset between load and unload.
- Smoke test should run a minimal synthetic family and produce bounded score plus CSV output.

## 10) Known Limitations and Interpretation Notes

- Scores are relative to the current evaluated family set due to per-run normalization.
- Missing optional modes (`human`, `temp`) can suppress multimodal contribution.
- Passive-family identity fallback is useful for pipeline continuity but not equivalent to real sensing dynamics.
- Human-touch ratio can be unstable if baseline response is near zero.
- Results depend on presets, processor physics toggles, and model file quality.

## 11) How to Extend Safely

- Add new family `.mat` files with consistent naming and valid `forces`/`measurements` arrays.
- Tune family behavior via `sensor_preset_for_model` defaults in `presets.py`.
- Add/adjust metrics in `run_fingertip_benchmark` while preserving output schema stability.
- Keep tests updated when changing score math or data-shape assumptions.

## 12) TL;DR for Future LLM Sessions

This code ranks fingertip families by simulating force ramps through modeled sensors, extracting sensitivity/robustness/hysteresis/multimodal metrics, normalizing them across candidates, and exporting a CSV plus interactive dashboard for selection decisions.

If a prompt asks "what does the fingertip benchmark implementation do?", start from this file and the entrypoint:

- `docs/reference/fingertip_benchmark_implementation_summary.md`
- `run/validation/fingertip_benchmark.py`