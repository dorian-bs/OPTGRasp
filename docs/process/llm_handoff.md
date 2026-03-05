# LLM Handoff

**Navigation:** [README](../../README.md) · [Docs Maintenance](./docs_maintenance.md) · [Code Reference](../reference/code_reference.md)

Use this template when handing off work between AI sessions/windows.

## 1) Required Handoff Block

Copy this structure:

```text
Summary:
- What was changed
- Why it was changed

Code Changes:
- Files touched
- Key symbols added/modified/removed

Behavior Impact:
- Runtime/UI/config effects
- Backward compatibility notes

Validation:
- Commands executed
- Test results

Next Steps:
- Remaining tasks
- Risks or uncertain assumptions
```

## 2) Validation Matrix

### Runtime/UI changes

```bash
bash src/scripts/check_sanity.sh
python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q
```

### Controller/config changes

```bash
python -m pytest src/tests/test_robot_profile_defaults.py src/tests/test_shared_state_controller_io.py -q
```

### Broader safety check

```bash
python -m pytest src/tests -q
```

## 3) Handoff Rules

- Always include exact file paths and symbol names.
- Distinguish script entrypoints (`run/*`) from reusable package logic (`src/robot_grasp/*`).
- If persistence/schema changes, explicitly mention migration compatibility behavior.
- Keep open questions explicit; do not hide uncertain assumptions.
