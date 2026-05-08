---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, refactor, parametrize]
decision: 1C
---

# Prompt 1C — Parametrize Data-Driven Tests

## Prompt Text

You are executing test suite refactor batch 1C.

**Objective:**
- Convert test methods with inline `for` loops or repeated `assertEqual` calls into `@pytest.mark.parametrize` decorators
- Improve test granularity — each parameter set becomes its own test case with a readable test ID
- Target: 8-12 methods → 20-30 parametrized cases

**Mandatory context** — read these before editing:
1. `shared-context.md` (this pack's shared reference)
2. `src/tests/test_optimization_parallel_worker_runtime.py` (full file)
3. `src/tests/test_defaults_modules.py` (full file)
4. `src/tests/test_optimization_evolution_moving_average.py` (full file)
5. `src/tests/test_sensor_presets.py` (full file, focus `test_shared_model_name_helpers`)

**Primary scope:**
- `src/tests/test_optimization_parallel_worker_runtime.py` (MODIFY)
- `src/tests/test_defaults_modules.py` (MODIFY)
- `src/tests/test_optimization_evolution_moving_average.py` (MODIFY)
- `src/tests/test_sensor_presets.py` (MODIFY)

## Problem Analysis

### Candidate 1: `test_batch_sizing_ceil_covers_all_candidates`

`test_optimization_parallel_worker_runtime.py` line 101:
```python
for pop_size, workers in [(7, 3), (10, 4), (6, 6), (11, 5), (1, 1), (10, 3)]:
    batch_size = max(1, workers)
    # ... assertions ...
```

This is a classic parametrize candidate — 6 cases tested in a loop. If one fails, the rest are skipped. With parametrize, each case is independent.

### Candidate 2: `test_segment_wall_timeout_finite_positive`

Same file, line 140:
```python
edge_cases = [
    (0.5, 0.25), (0.5, 15.0), (60.0, 0.25),
    (60.0, 15.0), (1e-3, 1.0), (30.0, 1.0),
]
for duration, speed in edge_cases:
    # ... assertions ...
```

### Candidate 3: `test_shared_model_name_helpers`

`test_sensor_presets.py` — 10+ inline `assertEqual` calls testing `sensor_model_stem()`:
```python
self.assertEqual(sensor_defaults.sensor_model_stem("sensor_N1.mat"), "N1")
self.assertEqual(sensor_defaults.sensor_model_stem("models/sensor_A2.npz"), "A2")
# ... etc ...
```

### Candidate 4: Window clamping tests

`test_optimization_evolution_moving_average.py` — `test_rolling_average_window_is_clamped_to_one` tests both `window=0` and `window=-5` in a single method. Should be parametrized.

### Candidate 5: Controller type tests in `test_defaults_modules.py`

Multiple test methods checking the same assertion across different controller types (PID, MPC). Could be parametrized by controller type.

## Implementation Plan

### Step 1: Add `import pytest` to each file

Ensure `import pytest` is present at the top of each file to support `@pytest.mark.parametrize`.

### Step 2: Convert `test_batch_sizing_ceil_covers_all_candidates`

```python
@pytest.mark.parametrize("pop_size,workers", [
    (7, 3), (10, 4), (6, 6), (11, 5), (1, 1), (10, 3),
])
def test_batch_sizing_ceil_covers_all_candidates(self, pop_size, workers):
    """Validate ceiling division ensures all candidates are batched."""
    batch_size = max(1, workers)
    total_batches = int(max(1, math.ceil(pop_size / batch_size)))
    covered = 0
    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        stop = start + batch_size
        batch_len = len(list(range(pop_size))[start:stop])
        covered += batch_len
    self.assertEqual(covered, pop_size)
```

### Step 3: Convert `test_segment_wall_timeout_finite_positive`

```python
@pytest.mark.parametrize("duration,speed", [
    (0.5, 0.25), (0.5, 15.0), (60.0, 0.25),
    (60.0, 15.0), (1e-3, 1.0), (30.0, 1.0),
])
def test_segment_wall_timeout_finite_positive(self, duration, speed):
    """Validate timeout computation produces finite positive values."""
    session = _ParallelBatchWorkerSession(_DummyWorkerState(), {})
    timeout = session._optimization_segment_wall_timeout_s(duration, speed)
    self.assertGreater(timeout, 0.0)
    self.assertTrue(math.isfinite(timeout))
```

### Step 4: Convert `test_shared_model_name_helpers`

```python
@pytest.mark.parametrize("input_name,expected_stem", [
    ("sensor_N1.mat", "N1"),
    ("models/sensor_A2.npz", "A2"),
    # ... all other pairs from the original test ...
])
def test_sensor_model_stem(self, input_name, expected_stem):
    """Validate sensor_model_stem extracts correct stem from path."""
    self.assertEqual(sensor_defaults.sensor_model_stem(input_name), expected_stem)
```

Keep other assertions in the original method that don't follow this pattern.

### Step 5: Convert window clamping test

```python
@pytest.mark.parametrize("window", [0, -5])
def test_rolling_average_window_is_clamped_to_one(self, window):
    """Validate window values <= 0 are clamped to 1."""
    # ... assertion unchanged ...
```

### Step 6: Convert controller type tests in `test_defaults_modules.py`

Only parametrize where the test body is truly identical across types. If the assertion varies, keep as separate methods.

**Important**: Do NOT change the test class from `unittest.TestCase`. `@pytest.mark.parametrize` works with unittest classes when run through pytest.

## Validation

```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py \
  src/tests/test_defaults_modules.py \
  src/tests/test_optimization_evolution_moving_average.py \
  src/tests/test_sensor_presets.py -v --tb=short
```

Verify that the total test count **increases** (each parametrized case is its own test).

## Deliverables

1. `src/tests/test_optimization_parallel_worker_runtime.py` — 2-3 methods parametrized
2. `src/tests/test_defaults_modules.py` — 1-2 methods parametrized
3. `src/tests/test_optimization_evolution_moving_average.py` — 1 method parametrized
4. `src/tests/test_sensor_presets.py` — 1 method split into parametrized cases

## Checkpoint Summary Format

Report:
- Methods converted: list each with original case count → parametrized case count
- Total test count change: before → after
- Test results: passed/failed count
- Any methods NOT converted and why
