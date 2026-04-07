---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, profiler, deduplication]
decision: 1C
---

# Prompt 1C — Wire Profile Scripts to Shared `_profiler_utils.py`

## Prompt Text

You are executing LLM debt refactor batch 1C.

Objective:
- Wire all 4 profile scripts to use the existing shared
  `run/architecture/_profiler_utils.py` module instead of their duplicated
  inline helper functions.
- Delete the duplicated functions from each script after wiring.

Mandatory context:
- Read `docs/reference/20_programs/llm-debt-manual-refactor-pack-2026-04-07/shared-context.md` first.
- Read `run/architecture/_profiler_utils.py` fully.
- Read each profile script, focusing on their duplicated helper functions.

Primary scope:
- `run/architecture/profile_unified.py` (MODIFY)
- `run/architecture/profile_mpc_rate_horizon_speed.py` (MODIFY)
- `run/architecture/profile_max_timescale.py` (MODIFY)
- `run/architecture/profile_parallel_optimization.py` (MODIFY)
- `run/architecture/_profiler_utils.py` (MODIFY if gaps found)

## Problem Analysis

`_profiler_utils.py` already exists and provides:
- `safe_mean`, `safe_float`, `safe_p95`
- `aggregate_dict_means`
- `parse_csv_floats`, `parse_csv_ints`
- `wait_for_runtime`, `request_reset_and_wait`
- `discover_xmls`

**None of the four profile scripts import it.** Each defines its own copies of
these same functions. This is ~150-250 lines of duplicated code per script.

## Implementation Plan

### For each profile script:

1. **Read the script** and identify all locally defined utility functions that
   have equivalents in `_profiler_utils.py`.

2. **Add an import** at the top:
   ```python
   from _profiler_utils import (
       safe_mean, safe_float, safe_p95,
       aggregate_dict_means,
       parse_csv_floats, parse_csv_ints,
       wait_for_runtime, request_reset_and_wait,
       discover_xmls,
   )
   ```

3. **Delete the duplicated local definitions.** This removes ~20-40 lines per
   function per script.

4. **Check for signature differences.** If a local function has a different
   signature than the shared version, either:
   - Update `_profiler_utils.py` to accept optional parameters, OR
   - Keep a thin local wrapper that calls the shared version.

5. **Run the script with `--help`** to verify imports resolve:
   ```bash
   python run/architecture/profile_unified.py --help
   ```

### Gap check

If any profile script has a utility function that is NOT yet in
`_profiler_utils.py`, add it to the shared module rather than leaving it
duplicated.

## Validation

```bash
# Verify all scripts can be imported
python -c "import importlib, sys; sys.path.insert(0, 'run/architecture'); importlib.import_module('profile_unified')"
python -c "import importlib, sys; sys.path.insert(0, 'run/architecture'); importlib.import_module('profile_mpc_rate_horizon_speed')"
python -c "import importlib, sys; sys.path.insert(0, 'run/architecture'); importlib.import_module('profile_max_timescale')"
python -c "import importlib, sys; sys.path.insert(0, 'run/architecture'); importlib.import_module('profile_parallel_optimization')"
```

```bash
# Verify _profiler_utils itself is clean
python -c "import importlib, sys; sys.path.insert(0, 'run/architecture'); m = importlib.import_module('_profiler_utils'); print(dir(m))"
```

## Deliverables

1. `run/architecture/profile_unified.py` — imports shared utils, local dupes deleted
2. `run/architecture/profile_mpc_rate_horizon_speed.py` — same
3. `run/architecture/profile_max_timescale.py` — same
4. `run/architecture/profile_parallel_optimization.py` — same
5. `run/architecture/_profiler_utils.py` — any gap functions added

## Checkpoint Summary Format

Report:
- Per-script: functions removed, lines saved.
- Any signature mismatches encountered and how resolved.
- Import verification results.
