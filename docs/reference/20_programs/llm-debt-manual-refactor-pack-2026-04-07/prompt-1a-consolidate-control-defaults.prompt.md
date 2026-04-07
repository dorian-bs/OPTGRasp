---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, defaults, control, dual-representation]
decision: 1A
---

# Prompt 1A — Consolidate Dual-Representation Control Defaults

## Prompt Text

You are executing LLM debt refactor batch 1A.

Objective:
- Eliminate the dual-representation pattern in `control/defaults.py` where ~75
  module-level constants are manually derived from 11 section dicts.
- Make the dicts the single canonical source and programmatically generate constants.
- Update PID and MPC controllers to stop copying 24 force-intent constants into
  instance attributes one by one.

Mandatory context:
- Read `docs/reference/20_programs/llm-debt-manual-refactor-pack-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/robotics/control/defaults.py` fully.
- Read `src/robot_grasp/robotics/control/pid.py` lines 1-120.
- Read `src/robot_grasp/robotics/control/mpc.py` lines 1-140.
- Read `src/robot_grasp/robotics/control/force_intent.py` lines 1-50 (ForceIntentPolicyConfig).

Primary scope:
- `src/robot_grasp/robotics/control/defaults.py` (MODIFY)
- `src/robot_grasp/robotics/control/pid.py` (MODIFY)
- `src/robot_grasp/robotics/control/mpc.py` (MODIFY)

## Problem Analysis

### Current state

`control/defaults.py` has 11 section dicts (e.g., `FORCE_INTENT_DEFAULTS`,
`PID_DEFAULTS`, `MPC_DEFAULTS`) plus a meta-dict `DEFAULTS_SECTIONS`. Below
these, ~75 module-level constants (`FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD`,
`DEFAULT_PID_KP`, etc.) are manually duplicated from the dicts:

```python
FORCE_INTENT_DEFAULTS = {
    "pre_contact_force_threshold": 0.15,
    ...
}
# 80 lines later...
FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD = 0.15  # duplicated!
```

Both PID and MPC controllers copy all 24 force-intent constants into instance
attributes in their `__init__`:

```python
self.pre_contact_force_threshold = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD
self.pre_contact_force_scale = control_defaults.FORCE_INTENT_PRE_CONTACT_FORCE_SCALE
# ... 22 more lines
```

### Consumers

Only 4 files import from `control/defaults`:
- `pid.py`, `mpc.py` (production)
- `test_defaults_modules.py`, `test_mpc_controller.py` (tests)

## Implementation Plan

### Step 1: Auto-generate module constants from dicts

At the bottom of `defaults.py`, replace the 100 lines of manual constant
definitions with a programmatic generator:

```python
def _derive_constants(section_name: str, prefix: str, section_dict: dict) -> dict[str, object]:
    """Generate module-level constant names from a defaults section dict."""
    out = {}
    for key, value in section_dict.items():
        const_name = f"{prefix}_{key}".upper()
        out[const_name] = value
    return out

# Generate all module constants programmatically
_GENERATED = {}
_GENERATED.update(_derive_constants("force_intent", "FORCE_INTENT", FORCE_INTENT_DEFAULTS))
_GENERATED.update(_derive_constants("pid", "DEFAULT_PID", PID_DEFAULTS))
_GENERATED.update(_derive_constants("mpc", "DEFAULT_MPC", MPC_DEFAULTS))
# ... one line per section dict

# Inject into module namespace
globals().update(_GENERATED)
```

Keep the existing constant **names** identical so all downstream consumers
continue to work without changes.

After generating, **delete all the manually written constant lines** (roughly
lines 188-288).

### Step 2: Create a force-intent config loader for controllers

Instead of PID and MPC copying 24 individual attributes, add a helper:

```python
def _apply_force_intent_defaults(controller_instance):
    """Copy all FORCE_INTENT_DEFAULTS into controller instance attributes."""
    for key, value in FORCE_INTENT_DEFAULTS.items():
        setattr(controller_instance, key, value)
```

### Step 3: Simplify PID `__init__`

Replace the 24 force-intent assignment lines with:

```python
control_defaults._apply_force_intent_defaults(self)
```

### Step 4: Simplify MPC `__init__`

Same replacement. Preserve the MPC-specific `nominal_pre_contact_velocity_scale`
shadow that PID does not have — set it after the bulk apply.

### Step 5: Update `_derive_constants` for bounds dicts

For dicts like `PID_BOUNDS` that have nested `{key: (min, max)}`, derive
`DEFAULT_PID_{KEY}_MIN` and `DEFAULT_PID_{KEY}_MAX` constants.

### Step 6: Verify constant names match

Write a small validation at the end of the file:

```python
# Compile-time check: all pre-existing constant names are still generated
_EXPECTED = {
    "FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD",
    "DEFAULT_PID_KP",
    # ... list the critical ones
}
_missing = _EXPECTED - set(_GENERATED.keys())
assert not _missing, f"Missing generated constants: {_missing}"
```

## Validation

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_defaults_modules.py -q
```

Quick import smoke test:
```bash
python -c "from robot_grasp.robotics.control import defaults as d; print(d.FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD)"
```

## Deliverables

1. `src/robot_grasp/robotics/control/defaults.py` — auto-generated constants, `_apply_force_intent_defaults` helper
2. `src/robot_grasp/robotics/control/pid.py` — simplified `__init__`
3. `src/robot_grasp/robotics/control/mpc.py` — simplified `__init__`

## Checkpoint Summary Format

Report:
- Files modified with line counts (before/after).
- Test results (pass/fail counts).
- Any deviations from the plan and why.
- Confirm all pre-existing constant names still resolve.
