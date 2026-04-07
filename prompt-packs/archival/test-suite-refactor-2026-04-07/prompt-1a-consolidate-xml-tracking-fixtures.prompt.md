---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, refactor, deduplication, xml, fixtures]
decision: 1A
---

# Prompt 1A — Consolidate XML Fixtures and TrackingController

## Prompt Text

You are executing test suite refactor batch 1A.

**Objective:**
- Extract 15 inline XML strings in `test_pinch_task_xml_paths.py` into shared module-level constants
- Merge 3 near-identical `_TrackingController` inner classes in `test_physics_thread_gripper_mapping.py` into one

**Mandatory context** — read these before editing:
1. `shared-context.md` (this pack's shared reference)
2. `src/tests/test_pinch_task_xml_paths.py` (full file)
3. `src/tests/test_physics_thread_gripper_mapping.py` (full file, focus lines 289-400)

**Primary scope:**
- `src/tests/test_pinch_task_xml_paths.py` (MODIFY)
- `src/tests/test_physics_thread_gripper_mapping.py` (MODIFY)

## Problem Analysis

### XML Fixture Duplication

`test_pinch_task_xml_paths.py` contains 15 inline XML strings. At least 6 share this identical structure:

```xml
<mujoco model="...">
  <worldbody>
    <body name="finger">
      <geom name="pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
  </sensor>
</mujoco>
```

Only the `model` attribute and occasional extra bodies (second finger) differ.

### TrackingController Duplication

Three inner classes at lines 289, 334, and 380 follow the same pattern:

```python
class _TrackingController:
    output_limit = 1.0
    max_velocity = 1.0
    # ... same fields ...
    def update(self, target, measured, dt):
        self.seen_limit = self.output_limit  # or seen_dt = dt
        return 0.0
```

They differ only in which attribute they capture.

## Implementation Plan

### Step 1: Extract XML constants

At module scope in `test_pinch_task_xml_paths.py`, define:

```python
_MINIMAL_SINGLE_FINGER_XML = """\
<mujoco model="test_single_finger">
  <worldbody>
    <body name="finger">
      <geom name="pad" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
  </sensor>
</mujoco>"""

_MINIMAL_DUAL_FINGER_XML = """\
<mujoco model="test_dual_finger">
  <worldbody>
    <body name="finger_left">
      <geom name="pad_left" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_left_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
    <body name="finger_right">
      <geom name="pad_right" type="box" size="0.01 0.01 0.01" pos="0 0 0.01"/>
      <site name="site_touch_right_tip" pos="0 0 0.02" size="0.003" type="sphere"/>
    </body>
  </worldbody>
  <sensor>
    <touch name="tactile_left_tip" site="site_touch_left_tip"/>
    <touch name="tactile_right_tip" site="site_touch_right_tip"/>
  </sensor>
</mujoco>"""
```

Replace each inline XML with the appropriate constant. Where a test needs a slightly different `model` attribute, use `.replace('model="test_single_finger"', 'model="custom_name"')`.

**Important**: Some XML strings have genuinely different structures (e.g., actuators, additional bodies). Only consolidate the ones that match the minimal patterns above. Keep unique XML strings inline.

### Step 2: Merge TrackingController classes

At module scope in `test_physics_thread_gripper_mapping.py`, define:

```python
class _TrackingController:
    """Controller double that records arguments passed to update()."""
    output_limit = 1.0
    max_velocity = 1.0
    last_p = 0.0
    last_i = 0.0
    last_d = 0.0
    last_error = 0.0
    last_output = 0.0

    def __init__(self):
        self.seen_limit = None
        self.seen_dt = None

    def update(self, target, measured, dt):
        self.seen_limit = self.output_limit
        self.seen_dt = dt
        return 0.0
```

Replace all 3 inner class definitions with this single module-level class. Each test reads only the attribute it cares about.

### Step 3: Verify no test semantics changed

Each test must still assert on the same values. The unified class captures both `seen_limit` and `seen_dt`, so tests that only checked one attribute remain valid.

## Validation

```bash
python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_physics_thread_gripper_mapping.py -v --tb=short
```

## Deliverables

1. `src/tests/test_pinch_task_xml_paths.py` — XML constants extracted, ~200 lines reduced
2. `src/tests/test_physics_thread_gripper_mapping.py` — single `_TrackingController`, ~60 lines reduced

## Checkpoint Summary Format

Report:
- Files modified with line count changes
- Number of XML constants extracted vs remaining inline
- Test results: passed/failed count
- Any deviations from plan
