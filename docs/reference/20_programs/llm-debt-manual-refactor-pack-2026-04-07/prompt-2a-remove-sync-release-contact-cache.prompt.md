---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, controllers, force-intent, legacy]
decision: 2A
---

# Prompt 2A — Extract Shared Force-Intent Init + Remove `_sync_release_contact_cache`

## Prompt Text

You are executing LLM debt refactor batch 2A.

**Dependency: Requires prompt 1A to be completed first** (force-intent attribute initialization
is simplified before this prompt removes the legacy cache layer).

Objective:
- Remove the `_sync_release_contact_cache` method from both PID and MPC
  controllers — it exists only to mirror canonical state into "legacy scalar
  attributes" that are only read by tests, not production code.
- Update tests to read from the canonical source instead of legacy attributes.
- Remove legacy attributes (`_release_contact_state` dict, shadow scalars) from
  both controllers.

Mandatory context:
- Read `docs/reference/20_programs/llm-debt-manual-refactor-pack-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/robotics/control/pid.py` fully.
- Read `src/robot_grasp/robotics/control/mpc.py` lines 90-140 and 220-250.
- Read `src/tests/test_mpc_controller.py` — search for `_release_contact_state`,
  `release_contact_hold_count`, `release_contact_confirmed`.
- Read `src/tests/test_pid_controller.py` — same search.

Primary scope:
- `src/robot_grasp/robotics/control/pid.py` (MODIFY)
- `src/robot_grasp/robotics/control/mpc.py` (MODIFY)
- `src/tests/test_mpc_controller.py` (MODIFY)
- `src/tests/test_pid_controller.py` (MODIFY)

## Problem Analysis

### What `_sync_release_contact_cache` does

Both PID and MPC define an identical method:

```python
def _sync_release_contact_cache(self):
    """Mirror release-contact state dict into legacy scalar attributes."""
    self.release_contact_confirmed = self._release_contact_state.get("confirmed", False)
    self.release_contact_hold_count = self._release_contact_state.get("hold_count", 0)
    # ... etc
```

The `_release_contact_state` dict is the canonical source. The method copies
its values to top-level attributes so that old tests can assert on them
(e.g., `self.assertEqual(mpc.release_contact_confirmed, True)`).

**No production code reads the shadow attributes.** Only tests do.

### What to do

1. Delete `_sync_release_contact_cache` from both controllers.
2. Delete all call sites (in `__init__` and in the update method).
3. Delete the shadow attribute initializations.
4. Update tests to read from `controller._release_contact_state["confirmed"]`
   instead of `controller.release_contact_confirmed`.

## Implementation Plan

### Step 1: Identify all shadow attributes

Grep for attributes set by `_sync_release_contact_cache` in both controllers.
Common ones: `release_contact_confirmed`, `release_contact_hold_count`,
`release_contact_force_at_start`, `release_contact_position_at_start`.

### Step 2: Remove from PID

1. Delete `_sync_release_contact_cache` method definition.
2. Remove all `self._sync_release_contact_cache()` calls.
3. Remove shadow attribute initializations from `__init__`.

### Step 3: Remove from MPC

Same as Step 2.

### Step 4: Update tests

For each test that accesses a shadow attribute:
- Replace `controller.release_contact_confirmed` with
  `controller._release_contact_state["confirmed"]`
- Or better: if the test is checking internal state that is not part of the
  public API, consider whether the test should be checking observable behavior
  instead. Flag these for review but update them for now.

### Step 5: Verify

Confirm no remaining references to the shadow attributes outside of test
assertions.

## Validation

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
```

## Deliverables

1. `src/robot_grasp/robotics/control/pid.py` — cache removed
2. `src/robot_grasp/robotics/control/mpc.py` — cache removed
3. `src/tests/test_mpc_controller.py` — updated assertions
4. `src/tests/test_pid_controller.py` — updated assertions

## Checkpoint Summary Format

Report:
- Shadow attributes removed (list names).
- Test assertions updated (count).
- Any tests that were testing purely internal state (flag for future cleanup).
