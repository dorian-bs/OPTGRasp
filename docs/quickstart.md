# Quickstart

**Navigation:** [Index](README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [Docs Maintenance](docs_maintenance.md)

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

## Check Decision Scheme

Use this flow to choose the minimum checks before a commit.

```mermaid
flowchart TD
	A[Edited code] --> B{What changed?}
	B -->|Imports, paths, refactor| C[Run: bash scripts/check_sanity.sh]
	B -->|Camera/scenario/profile mapping| D[Run focused tests]
	B -->|Controller config save/load| D
	B -->|Large change| E[Run both sanity + focused tests]
	D --> F[python -m unittest discover -s tests -p 'test_*.py' -v]
	C --> G[Commit / open PR]
	F --> G
	E --> G
```

## Output Locations

- Plot outputs: `workspace/plots/`
- Sensor model input data: `workspace/data/sensors/`
- Controller profiles: `src/opt_grasp/config/controller/*.json`