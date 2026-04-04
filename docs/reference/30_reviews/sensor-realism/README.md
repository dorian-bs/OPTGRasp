---
type: review-index
status: active
updated: 2026-04-04
tags: [reviews, sensors, realism, sim2real]
---

# Sensor Realism Reviews

Periodic reviews for sensor-family realism, fallback behavior, calibration assumptions, and benchmark alignment.

## Naming

- `sensor-realism-review-YYYY-MM-DD.md`

## Typical Validation Bundle

```bash
python -m pytest \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_channel_bounds.py \
  src/tests/test_sensor_sign_inference.py -q
```
