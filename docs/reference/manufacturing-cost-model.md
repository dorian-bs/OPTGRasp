---
type: doc
status: active
updated: 2026-05-24
tags: [reference, optimization, sensor, cost]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> **Manufacturing Cost Model** | [Parameter Ranges](parameter-ranges.md) | [Troubleshooting](troubleshooting.md) | [N1 Equations](n1-equation-sheet.md) | [Hardman 2025](paper-hardman-2025.md)

# Manufacturing Cost Model

Reference for the manufacturing-cost term used by optimization.

## Purpose

The optimization cost term uses nominal USD values to represent relative build
complexity across sensor families, tip material presets, and noise-quality
presets. The goal is not financial forecasting; the goal is to give the
optimizer a stable Pareto trade off between control quality and hardware
complexity.

The cost model lives in `robot_grasp/robotics/sensing/costs.py` and is consumed
by the optimization fitness layer.

## Total Cost Equation

For one fingertip, total manufacturing cost is:

$$
C_{total} = C_{family} + C_{material} + C_{noise}
$$

where $C_{family}$ is the sensor-family cost, $C_{material}$ is the selected
tip material preset cost when preset-based material coevolution is active, and
$C_{noise}$ is the selected noise-quality preset cost.

## Sensor Family Costs

| Family | Cost (USD) | Interpretation |
|---|---:|---|
| `ideal` | 0.0 | Analytical reference only; not buildable |
| `P1` | 12.0 | Passive elastomer pad with no electronics |
| `R1` | 18.0 | Piezoresistive FSR plus ADC |
| `H1` | 35.0 | Hall sensor, magnet, and associated electronics |
| `D1` | 60.0 | Piezoelectric film plus charge amplifier |
| `N1` | 95.0 | Pneumatic chamber plus pressure transducer |
| `A2` | 140.0 | Surrogate-driven sensing stack with sensor array and DSP |

Unknown families fall back to `200.0` USD. That fallback is intentionally
higher than any known family so misconfigured runs become visible in the cost
term instead of blending in silently.

## Tip Material Preset Costs

Material presets add a modest fabrication cost so preset-based material
coevolution can trade tactile quality against build complexity without
overwhelming the sensor-family and noise-quality costs.

| Preset | Cost (USD) | Interpretation |
|---|---:|---|
| `passive_structural` | 6.0 | Simple passive elastomer tuned for structural compliance |
| `balanced` | 10.0 | Baseline molded fingertip material |
| `force_tracking` | 18.0 | Tuned compound for stronger force-transfer fidelity |
| `soft_biomimetic` | 28.0 | Softer biomimetic stack with higher fabrication effort |
| `human_touch` | 35.0 | Highest-friction, highest-compliance premium skin profile |

## Noise Quality Presets

Lower noise costs more to manufacture. Each preset contributes both an added
cost and four scale factors for the existing noise pipeline.

| Preset | Cost (USD) | White | Pink | Quantization | Impulse | Interpretation |
|---|---:|---:|---:|---:|---:|---|
| `ideal` | 0.0 | 0.00 | 0.00 | 0.00 | 0.00 | Analytical reference only |
| `low` | 75.0 | 0.20 | 0.15 | 0.10 | 0.05 | Lab-grade sensing and shielding |
| `medium` | 25.0 | 0.60 | 0.50 | 0.40 | 0.20 | Production-tier default |
| `high` | 0.0 | 1.50 | 1.20 | 1.00 | 0.60 | Cheapest and noisiest option |

Any preset with non-zero scales implies that the runtime noise stack is active.

## Interpretation Rules

- `ideal` is a benchmark surface, not a manufacturing target.
- Material preset costs are intentionally smaller than most sensing-stack costs
  so they differentiate preset choices without drowning out sensor-family
  trade-offs.
- Lower-noise presets deliberately cost more so the optimizer can trade
  hardware quality against force-tracking quality.
- The `high` preset has zero added cost to make low-cost, high-noise solutions
  explicit instead of hidden behind a nominal fee.
- Relative ordering matters more than the exact dollar figures.

## Extension Rules

When adding a new sensor family or changing the cost model:

1. Keep family keys aligned with `SENSOR_MODEL_OPTIONS`.
2. Add a family cost entry and update this reference page in the same change.
3. Add material preset costs for new tip material profiles.
4. Preserve the high fallback for unknown families unless you are deliberately
   changing misconfiguration behavior.
5. Recheck optimization behavior when changing costs, because the Pareto front
   and best-candidate ranking can shift immediately.

## Where To Read Next

- [Optimization Engine](../design/optimization-engine.md) for the cost term in
  the broader fitness workflow.
- [Sensor Modeling](../design/sensor-modeling.md) for the families being scored.
- [Parameter Ranges](parameter-ranges.md) for optimization config defaults and
  profiling metrics.