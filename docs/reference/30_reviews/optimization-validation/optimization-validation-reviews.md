---
type: review-index
status: active
updated: 2026-04-04
tags: [reviews, optimization, validation]
---

# Optimization Validation Reviews

Periodic reviews for optimization reproducibility, result quality, and artifact/report contract integrity.

## Naming

- `optimization-validation-review-YYYY-MM-DD.md`

## Typical Validation Bundle

```bash
python -m pytest \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_evolution_plot_data.py -q
```
