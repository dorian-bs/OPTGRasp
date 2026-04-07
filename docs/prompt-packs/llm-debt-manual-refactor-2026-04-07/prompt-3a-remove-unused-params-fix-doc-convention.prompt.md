---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, cleanup, doc-convention, unused-params]
decision: 3A
---

# Prompt 3A — Remove Unused Function Parameters + Fix Doc Convention Test

## Prompt Text

You are executing LLM debt refactor batch 3A.

**Dependency: Requires all other prompts to be completed first** (this prompt
registers new files in the doc convention queue and does final cleanup).

Objective:
- Remove unused parameters from sensing functions that were added speculatively
  and never used.
- Fix the `test_queue_covers_all_python_files` failure by registering the new
  files created by the automated fix program and by this prompt pack.
- Final sweep for any remaining dead imports or stale references.

Mandatory context:
- Read `docs/prompt-packs/llm-debt-manual-refactor-2026-04-07/shared-context.md` first.
- Read `src/tests/test_python_documentation_convention_contract.py` around line 57.
- Read `docs/reference/40_llm-workflow/python-documentation-overhaul-queue.md`
  (or its new location if moved by the docs refactor).
- Read `src/robot_grasp/robotics/sensing/factory.py` to identify unused params.
- Read `src/robot_grasp/robotics/sensing/utils.py` to identify unused params.

Primary scope:
- `src/robot_grasp/robotics/sensing/factory.py` (MODIFY)
- `src/robot_grasp/robotics/sensing/utils.py` (MODIFY)
- Doc convention queue file (MODIFY — location may have changed)
- `src/tests/_test_helpers.py` (verify registered)
- `src/tests/_controller_shared_tests.py` (verify registered)
- `run/architecture/_profiler_utils.py` (verify registered)
- `.github/hooks/scripts/_hook_common.py` (verify registered)

## Problem Analysis

### Unused function parameters

The audit identified several function parameters that are accepted but never
read inside the function body. These were added speculatively by LLM agents
"in case they're needed later":

Common suspects (verify by reading each function body):
- `data_dir` parameter on some factory helpers
- `xml_rel_path` parameter on some sensing utils
- `fallback_index` parameter on some sensor routing functions
- `total` parameter on some progress helpers

### Doc convention queue

The test `test_queue_covers_all_python_files` (line 57 of
`test_python_documentation_convention_contract.py`) asserts that every `.py`
file in the repo has an entry in a documentation overhaul queue file.

New files that need to be registered:
- `run/architecture/_profiler_utils.py`
- `.github/hooks/scripts/_hook_common.py`
- `fix_llm_debt.py` (in repo root)
- `src/tests/_test_helpers.py` (if created by prompt 2B)
- `src/tests/_controller_shared_tests.py` (if created by prompt 2B)

**Important**: The docs structure was recently reorganized. First locate where
the queue file lives now (check `test_python_documentation_convention_contract.py`
for the `QUEUE_PATH` constant) before editing.

## Implementation Plan

### Step 1: Audit unused parameters

For each function in `factory.py` and `utils.py`:
1. Read the function signature.
2. Grep the function body for each parameter name.
3. If a parameter is never used in the body, remove it from the signature.
4. Grep for all callers and remove the corresponding argument at call sites.

**Be conservative:** Only remove parameters that are truly unused in the body.
Do not remove parameters that are passed through to other functions.

### Step 2: Update doc convention queue

1. Read `test_python_documentation_convention_contract.py` to find the current
   `QUEUE_PATH` value.
2. Open that file and add entries for all new files created by the automated
   fix program and by this prompt pack.
3. Follow the existing format (numbered entries with bracketed status tag).

### Step 3: Final sweep

Run a full import check across the codebase to catch any remaining broken
imports from the automated fixes or from prompts 1A-2B:

```bash
python -c "
import importlib, pkgutil, robot_grasp
for importer, modname, ispkg in pkgutil.walk_packages(
    robot_grasp.__path__, prefix='robot_grasp.'
):
    try:
        importlib.import_module(modname)
    except Exception as e:
        print(f'FAIL: {modname}: {e}')
"
```

## Validation

```bash
# Doc convention test
python -m pytest src/tests/test_python_documentation_convention_contract.py -q

# Full test suite
python -m pytest src/tests/ -q --tb=short

# Import smoke
python -c "from robot_grasp.robotics.sensing.factory import build_sensor_processor"
python -c "from robot_grasp.robotics.sensing.utils import available_sensor_names_from_xml"
```

## Deliverables

1. `src/robot_grasp/robotics/sensing/factory.py` — unused params removed
2. `src/robot_grasp/robotics/sensing/utils.py` — unused params removed
3. Doc convention queue file — new files registered
4. Verification that all tests pass

## Checkpoint Summary Format

Report:
- Parameters removed (function name + param name).
- Files registered in doc queue (list).
- Final test results (pass/fail counts).
- Any remaining failures and whether they are pre-existing.
