---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, refactor, performance, subprocess]
decision: 2B
---

# Prompt 2B — Hook Gate Subprocess Caching

## Prompt Text

You are executing test suite refactor batch 2B.

**Dependency note**: **Requires all Group 1 prompts (1A, 1B, 1C) to be completed first.**

**Objective:**
- Reduce subprocess overhead in `test_hook_markdown_and_agentic_integrity_gates.py`
- Cache the gate module import instead of re-loading it per test
- Share git repo initialization across tests within the same class

**Mandatory context** — read these before editing:
1. `shared-context.md` (this pack's shared reference)
2. `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` (full file)
3. `src/tests/conftest.py` (current state)

**Primary scope:**
- `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` (MODIFY)
- `src/tests/conftest.py` (MODIFY — add fixture if needed)

## Problem Analysis

### Current Performance Profile

14 tests across 4 classes, ~0.56s total. Each test:
1. Creates a fresh `tempfile.TemporaryDirectory`
2. Runs `subprocess.run(["git", "init"])` inside it
3. Writes test files to the temp repo
4. Runs the gate script as a subprocess: `subprocess.run([sys.executable, str(GATE_SCRIPT)])`

The `git init` + subprocess invocations together add ~0.04s per test.

### `_load_gate_module()` is called per test

`TestGateHelpers` calls `_load_gate_module()` in each test method, which does:
```python
spec = importlib.util.spec_from_file_location("post_tool_gate_test", GATE_SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
```

This re-executes the module each time, which is unnecessary.

## Implementation Plan

### Step 1: Cache `_load_gate_module()` result

Convert `_load_gate_module()` to use `functools.lru_cache`:

```python
@functools.lru_cache(maxsize=1)
def _load_gate_module():
    """Load and cache the gate script as a module for direct helper-function tests."""
    spec = importlib.util.spec_from_file_location("post_tool_gate_test", GATE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load post_tool_gate module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

Add `import functools` at the top.

### Step 2: Use `setUpClass` for shared git repo in test classes

For classes where tests are independent and don't interfere with each other's files:

```python
class TestPythonDocGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls._repo = Path(cls._tmpdir.name)
        init_proc = _run_command(["git", "init"], cwd=cls._repo)
        if init_proc.returncode != 0:
            raise RuntimeError(f"git init failed: {init_proc.stderr.strip()}")

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()
```

**Important caveat**: This is ONLY safe if tests within the same class do not conflict on file paths. Inspect each test — if they write to the same relative path (e.g., `"src/robot_grasp/bad.py"`), they would conflict. In that case, each test must either:
- Use a unique subdirectory within the shared repo
- Use a unique filename
- Continue using `_temporary_git_repo()` for isolation

Assess this carefully for each class. `TestMarkdownGovernance` and `TestPythonDocGate` may have file conflicts; `TestGateHelpers` does not use git repos at all.

### Step 3: Verify test isolation

After the change, run tests in random order to verify no order-dependent failures:

```bash
pip install pytest-randomly  # if not installed
python -m pytest src/tests/test_hook_markdown_and_agentic_integrity_gates.py -v --tb=short -p randomly
```

If any failures appear, revert to per-test `_temporary_git_repo()` for that class and only keep the `_load_gate_module` cache.

### Conservative fallback

If class-level git repo sharing is too risky (file path conflicts), the minimum viable improvement is:
1. Cache `_load_gate_module()` with `lru_cache`
2. Keep `_temporary_git_repo()` per-test but mark it as a known future optimization

This alone removes ~2 `exec_module` calls and is risk-free.

## Validation

```bash
# Timing comparison
python -m pytest src/tests/test_hook_markdown_and_agentic_integrity_gates.py -v --tb=short --durations=0

# Full suite verification
python -m pytest src/tests -q -m "not slow" --tb=short
```

## Deliverables

1. `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` — cached module load, potentially shared git repos
2. `src/tests/conftest.py` — fixture additions if needed

## Checkpoint Summary Format

Report:
- Files modified with line count changes
- Optimization applied: module cache / class-scoped repos / both
- Before/after timing for the 14 tests (from `--durations=0`)
- Test results: passed/failed count
- Any tests that required per-test isolation and why
