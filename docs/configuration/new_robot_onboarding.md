# New Robot Onboarding

**Navigation:** [README](../../README.md) · [Configuration](../configuration/configuration.md) · [Code Reference](../reference/code_reference.md) · [Architecture](../runtime/architecture.md)

This guide explains the fastest deterministic path to support a new robot XML.

## 1) First-Load Behavior

When a new XML is loaded, OPT attempts to infer:

- robot profile
- default scenario/camera
- actuator topology + control directions
- lift bounds
- tactile/torque channel layout

Inference works best when XML naming is consistent.

## 2) Onboarding Workflow

### Step A — XML naming hygiene

Prefer explicit names in XML:

- side tokens: `left`, `right`, `_l`, `_r`
- gripper tokens: `grip`, `finger`, `claw`
- lift tokens: `lift`
- tactile tokens: `touch`, `tactile`, `fingertip`, `pad`
- torque tokens: `torque`, `tendon`, `joint_torque`

### Step B — Add robot profile

Update `src/robot_grasp/robots/profiles.py`:

1. define profile metadata
2. add XML signature tokens
3. set default scenario/camera
4. set sensor naming/layout overrides if needed

### Step C — Add control plugin (recommended)

Update `src/robot_grasp/robots/control_plugins.py` with a plugin manifest entry:

- profile/token selectors
- gripper actuator token hints
- tactile sensor token hints
- optional grasp-site/task hints

### Step D — Add XML numeric overrides (optional)

Use `<custom><numeric .../></custom>` keys to force signs/topology where inference is ambiguous.

## 3) Verification Checklist

1. Load XML in UI and inspect debug compatibility fields.
2. Verify actuator direction in both force and position control.
3. Verify tactile/torque channels populate expected plots.
4. Save/reload setup recipe and confirm persistence behavior.
5. Run `python -m pytest src/tests -q`.

## 4) Typical Failure Modes

- ambiguous naming causing generic fallback mappings
- missing sensor model `.mat` data for modeled sensor runs
- XML load/parse issues with includes or path resolution

If mapping remains unstable, tighten profile tokens and plugin selectors before adding runtime code branches.
