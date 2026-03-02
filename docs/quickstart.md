# Quickstart

## Environment Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

If MuJoCo viewer/OpenGL is unstable on your machine, run interactive scripts with `mjpython`.

## Primary Commands

Run from repository root.

### Interactive tuner

```bash
python experiments/benchmarks/tuning_ui.py
```

### Benchmarks

```bash
python experiments/benchmarks/bench_lift.py
python experiments/benchmarks/bench_lift_pos.py
```

### Validations

```bash
python experiments/validation/ramp_sensor_validation.py
python experiments/validation/empirical_sensor_validation.py
python experiments/validation/compare_reg_method.py
```

## Quality Gates

### Local sanity

```bash
bash scripts/check_sanity.sh
```

### Focused tests

```bash
python -m unittest discover -s tests -p 'test_*.py' -v
```

CI (`.github/workflows/sanity.yml`) runs equivalent compile checks and focused tests.

## Output Locations

- Plot outputs: `workspace/plots/`
- Sensor model input data: `workspace/data/sensors/`
- Controller profiles: `src/opt_grasp/config/controller/*.json`