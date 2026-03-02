# Manipulator Sensor Optimization

MuJoCo-based university project on tactile sensing and grasp control for a two-finger pincer manipulator.

## Project goal

- Build a simulation pipeline that links contact force, sensor response, and control performance.
- Compare force-control strategies (PID and MPC) on a lifting task.
- Validate sensor models against empirical `.mat` datasets.

## Supervisor project draft (for validation)

This section reformulates the current semester-project draft in a concise format for supervisor review.

- **Title:** Optimal Sensor Placement for Dexterous Manipulation
- **Teacher:** Josie Hughes
- **Assistant:** Andrew Wilhelm
- **Keywords:** Simulation, Optimisation, Sensors, Dexterous Robot

### Draft objective

Investigate the co-dependency between robot morphology and sensory feedback by developing a framework that optimizes information gain through sensor placement and modality selection (touch, torque, tactile arrays) on generated robot topologies. Candidate designs are evaluated through benchmark manipulation tasks to produce fitness values for design optimization, with the long-term goal of integration into an automated task-driven robot design pipeline.

### Draft methodology

1. **Simulator setup & sensor modeling**  
	Establish a rigid-body simulation setup and implement/validate models for torque, touch, and tactile sensing.
2. **Task definition**  
	Define benchmark manipulation tasks that generate informative and reproducible fitness signals.
3. **Optimization framework**  
	Implement and compare optimization strategies suitable for a high-dimensional design space.
4. **Testing & iteration**  
	Evaluate framework quality (robustness, data quality, and runtime) and iterate on bottlenecks.
5. **Final analysis**  
	Analyze final datasets and quantify effectiveness, limits, and integration potential in the larger pipeline.

### Draft expected outcomes

- A robust simulation pipeline for comparing sensor configurations on generated robot topologies.
- An optimization process that is polyvalent and efficient for relatively large parameter spaces.
- A final report detailing simulation setup, benchmark design, fitness formulation, optimization methods, and observed performance/limitations.

### Simulation environment note (current draft)

The current codebase and experiments are MuJoCo-based. If Isaac Sim is selected for the final semester workflow (e.g., for GPU-oriented parallelization), this README section can be kept as project intent while implementation details are progressively aligned.

## Quick setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run the experiments/tests

Run commands from the repository root.

### Benchmarks (control performance)

- `experiments/benchmarks/bench_lift_pos.py`  
	Baseline lift trajectory with position control only (no force feedback).  
	Output: `workspace/plots/benchmarks/pos_states_bench_lift.png`

- `experiments/benchmarks/bench_lift.py`  
	Main benchmark with tactile force feedback and PID/MPC control during pinch/lift window.  
	Can load saved controller profiles (`LOAD_SAVED_CONTROLLER`) from `src/opt_grasp/config/controller/`.  
	Output: benchmark and controller-component plots in `workspace/plots/benchmarks/`.

- `experiments/benchmarks/tuning_UI.py`  
	Interactive tuning interface (DearPyGui) to adjust gains/targets and save controller JSON profiles.  
	Intended for fast qualitative tuning before running reproducible scripted benchmarks.
	The Environment panel includes a `Scenario` selector (e.g., `manual_hold`, `bench_lift`, `bench_squeeze_hold`).

	Current UI behavior:
	- On new UI launch, runtime targets are reset to neutral (`target_force=0`, `position_target=0`, `lift_target=0`) while PID/MPC parameters are kept from the last loaded profile.
	- `Reset Env` also resets force/position runtime targets (without changing controller gains/params).
	- `Controller -> Mode & Targets` includes `Reset Targets` (force/position only) and simplified lift controls: continuous lift slider + `Lift -` / `Lift +` step buttons.
	- In basic UI mode, force vs position target widgets are shown conditionally based on control mode, and PID/MPC parameter groups are shown based on selected controller type.
	- In `manual_hold`, lift command uses a calibrated zero reference such that `Lift Height = 0` aligns tactile sites to cube-center height.

	Current MPC note:
	- For no-contact operation, positive and negative force targets use symmetric command slew limits driven by the UI `max_vel` parameter.
	- For non-positive force targets, release/open behavior is contact-aware to avoid abrupt decompression when contact force is still present.

### Interactive scenario system (UI camera simulation)

The interactive camera simulation now uses a reusable scenario registry instead of a hardcoded base action.

- Scenario definitions live in `src/opt_grasp/interactive/scenarios.py` (`SCENARIO_REGISTRY`).
- Each scenario provides time keyframes and channel values (`lift`, `left_j1`, `left_j2`, `right_j1`, `right_j2`).
- Robot-specific actuator mappings are declared separately in `ROBOT_BINDINGS` and selected by `infer_robot_binding(...)`.
- Runtime playback is handled by `ScenarioPlayer`, which samples trajectory values and applies the selected robot binding.

This separation allows combining the same scenario logic with different robot XMLs by adding a new binding instead of rewriting control code.

#### Add a new scenario

1. Add a new keyframe matrix (`Nx(1+C)`) in `src/opt_grasp/interactive/scenarios.py`.
2. Register it inside `SCENARIO_REGISTRY` with:
	- `scenario_id`
	- `channels`
	- `times` (`keyframes[:, 0]`)
	- `values` (`keyframes[:, 1:]`)
	- optional `default_camera`
3. Restart `tuning_UI.py`; it appears automatically in the `Scenario` combo.

#### Add support for another robot

1. Add a `RobotBinding` entry in `ROBOT_BINDINGS` mapping scenario channels to actuator indices for that robot.
2. Extend `infer_robot_binding(xml_rel_path, nu)` with a condition matching the new robot XML naming/layout.
3. Keep channel names stable across scenarios to maximize reuse across robots.

### Validation tests (sensor-model fidelity)

- `experiments/validation/ramp_sensor_validation.py`  
	Applies a deterministic ramp/hold force command in simulation and checks modeled ADC response.  
	Output: `workspace/plots/validations/ramp_validation_<sensor>.png`

- `experiments/validation/empirical_sensor_validation.py`  
	Replays empirical force traces from dataset and compares simulated force/ADC against recorded measurements.  
	Output: `workspace/plots/validations/empirical_validation_<sensor>.png`

- `experiments/validation/compare_reg_method.py`  
	Compares regression choices (polynomial, spline, interpolation, isotonic) for sensor modeling, including CV-based polynomial degree selection.  
	Output: interactive HTML comparison in `workspace/plots/`.

## Recommended execution order

1. Run sensor validations (`ramp` then `empirical`) to verify model quality.
2. Optionally use `tuning_UI.py` to tune and save PID/MPC profiles.
3. Run `bench_lift.py` for final controlled lifting benchmark.
4. Use `bench_lift_pos.py` as a no-feedback baseline for comparison.

## Repository structure (high-level)

- `src/opt_grasp/`: controllers, environments, sensor models, plotting, interactive UI.
- `experiments/`: runnable benchmark and validation scripts.
- `workspace/assets/`: MuJoCo XMLs and robot assets.
- `workspace/data/`: empirical sensor datasets (`.mat`).
- `workspace/plots/`: generated figures and HTML comparisons.

## Path management and reproducibility

- Runtime paths are centralized in `src/opt_grasp/config/settings.py` (`ASSETS_DIR`, `DATA_DIR`, `PLOTS_DIR`).
- Controller profiles are stored in `src/opt_grasp/config/controller/*.json` and reused by interactive + scripted runs.
- For visual MuJoCo runs, use `mjpython` when needed by local MuJoCo/OpenGL setup.