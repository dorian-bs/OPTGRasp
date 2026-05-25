---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, validation, governance, tests, dead-code]
depends-on: [prompt-1-shared-state-decomposition, prompt-2-orchestration-ui-decomposition, prompt-3-physics-thread-hardening, prompt-4-optimization-engine-cleanup, prompt-5-sensor-model-factory-refactor, prompt-6-mpc-control-cleanup]
---

# Prompt 7 -- Validation Gate

> **Read first**: `shared-context.md` (this pack), then
> `CLAUDE.md` (full file -- governance rules),
> `src/tests/conftest.py` (shared fixtures),
> `src/tests/test_layer_constraints.py` (import-layer enforcement),
> `src/tests/test_agentic_markdown_governance_contract.py` (governance tests).

## Objective

Run the full test suite, validate all governance constraints are met, add missing
shared test fixtures, and perform a final dead code sweep across the codebase.

## Background

After prompts 1-6 have decomposed files, fixed thread safety, and cleaned up the
optimization engine, this prompt serves as the end-to-end validation gate. It ensures nothing was broken by the cumulative
changes, adds shared fixtures to reduce test duplication, and performs a final
sweep for any remaining governance violations.

## What to Implement

### 1. Run full test suite and fix any failures

```bash
python -m pytest src/tests -q --tb=short
```

Triage and fix any failures. The most likely failure categories are:
- **Import errors**: decomposed modules may have broken import paths. Fix by
  updating imports or adding re-exports from original locations.
- **`mock.patch` targets**: patch targets must reference the module where code
  lives. If `_run_optimization_worker` moved to `optimization_worker.py`, update
  patches from `orchestration._run_optimization_worker` to
  `optimization_worker._run_optimization_worker`.
- **Attribute access**: if SharedState attributes moved to sub-objects
  (e.g., `state.camera_azimuth` → `state.camera.azimuth`), tests must be updated.

### 2. Validate governance constraints

Run the governance test suite:
```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
python -m pytest src/tests/test_layer_constraints.py -q
```

If the governance tests enforce file-size limits, verify all files pass:
```bash
find src/robot_grasp -name "*.py" | xargs wc -l | sort -rn | head -20
```

No file should exceed 3000 lines.

### 3. Verify no bare `except Exception:` remains

```bash
grep -rn "except Exception:" src/robot_grasp/ --include="*.py" | grep -v "# run() crash handler"
```

The only allowed bare `Exception` catch is in `PhysicsThread.run()` (the
intentional crash handler from prompt-3). All others must be replaced with
specific types.

### 4. Verify no new `print()` calls were introduced

```bash
grep -rn "^\s*print(" src/robot_grasp/ --include="*.py"
```

Should return zero results. All diagnostics must use `log_event()`.

### 5. Add shared test fixtures to conftest.py

Add commonly needed fixtures:

```python
# In src/tests/conftest.py

@pytest.fixture
def minimal_xml_string() -> str:
    """Minimal valid MuJoCo XML for unit tests that need a physics model."""
    return """<mujoco>
      <worldbody>
        <body name="gripper">
          <joint name="j0" type="slide" axis="0 0 1"/>
          <geom type="box" size="0.01 0.01 0.01"/>
        </body>
      </worldbody>
      <actuator>
        <position joint="j0" name="a0"/>
      </actuator>
    </mujoco>"""
```

### 6. Dead code sweep

Search for dead code patterns introduced or exposed by the refactoring:

```bash
# Unused imports (run ruff check)
python -m ruff check src/robot_grasp/ --select F401

# Unused variables
python -m ruff check src/robot_grasp/ --select F841

# Unreachable code
python -m ruff check src/robot_grasp/ --select F811
```

Fix any findings.

### 7. Type annotation coverage check

Verify that all new dataclasses and sub-objects have full type annotations:

```bash
python -m mypy src/robot_grasp/ui/runtime/shared/camera_state.py src/robot_grasp/ui/runtime/shared/controller_state.py src/robot_grasp/ui/runtime/shared/sensor_state.py --ignore-missing-imports --strict
```

### 8. Update CLAUDE.md test count

If the test count has changed (new tests added in prompts 1-6), update the
project layout section in CLAUDE.md:

```
src/tests/         # XXX+ tests, Python 3.13
```

## Tests

This prompt IS the test — run the full suite:

```bash
python -m pytest src/tests -q
```

Expected: all tests pass, no failures, no errors.

## Verification

All commands below must succeed:

```bash
# Full test suite
python -m pytest src/tests -q

# Governance
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py src/tests/test_layer_constraints.py -q

# No file over 3000 lines
python -c "
import pathlib
for p in pathlib.Path('src/robot_grasp').rglob('*.py'):
    lines = len(p.read_text().splitlines())
    if lines > 3000:
        print(f'FAIL: {p} has {lines} lines')
        exit(1)
print('OK: all files under 3000 lines')
"

# No bare Exception catches (except PhysicsThread.run crash handler)
python -c "
import pathlib, re
violations = []
for p in pathlib.Path('src/robot_grasp').rglob('*.py'):
    for i, line in enumerate(p.read_text().splitlines(), 1):
        if re.search(r'except\s+Exception\s*:', line):
            if 'run() crash handler' not in line:
                violations.append(f'{p}:{i}: {line.strip()}')
if violations:
    print('FAIL: bare Exception catches found:')
    for v in violations: print(f'  {v}')
    exit(1)
print('OK: no bare Exception catches')
"

# No print() calls
python -c "
import pathlib, re
violations = []
for p in pathlib.Path('src/robot_grasp').rglob('*.py'):
    for i, line in enumerate(p.read_text().splitlines(), 1):
        if re.search(r'^\s*print\(', line):
            violations.append(f'{p}:{i}: {line.strip()}')
if violations:
    print('FAIL: print() calls found:')
    for v in violations: print(f'  {v}')
    exit(1)
print('OK: no print() calls')
"
```

## Checkpoint Summary

- [ ] Full test suite passes (`python -m pytest src/tests -q`)
- [ ] All governance tests pass
- [ ] No file exceeds 3000 lines
- [ ] No bare `except Exception:` (except crash handler)
- [ ] No `print()` calls in library code
- [ ] Shared conftest fixtures added (`minimal_xml_string`)
- [ ] Dead code findings from ruff fixed
- [ ] New dataclasses pass mypy strict mode
- [ ] CLAUDE.md test count updated
- [ ] All success criteria from the index file met
