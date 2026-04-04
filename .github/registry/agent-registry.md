---
type: registry
status: active
updated: 2026-04-04
tags: [agents, registry, governance]
---

# Agent Registry

## Active Agents

| Agent | File | Purpose |
|---|---|---|
| AOPT | `.github/agents/opt.agent.md` | Default orchestrator for mixed-scope development work and simplified dispatch. |
| Control | `.github/agents/control.agent.md` | Controller logic, force-loop behavior, output bounds, and fallback semantics. |
| Runtime | `.github/agents/runtime.agent.md` | Runtime loop, simulator stepping, reset lifecycle, and thread-safe integration behavior. |
| Sensor | `.github/agents/sensor.agent.md` | Sensor realism, calibration, saturation, and fallback-to-ideal semantics. |
| UI | `.github/agents/ui.agent.md` | Dashboard and SharedState contracts, thread boundaries, and persistence safety. |
| Optimization | `.github/agents/optimization.agent.md` | Optimization reproducibility, scenario sampling determinism, and artifact contracts. |

## Dispatch Rule

Use `AOPT` for mixed scope or unclear ownership.

Prefer specialists when scope is concentrated:

1. `Control`: controller math, bounded outputs, fallback semantics.
2. `Runtime`: loop cadence, simulator/reset contracts, runtime thread safety.
3. `Sensor`: sensor realism, calibration, saturation, fallback behavior.
4. `UI`: dashboard/shared-state safety and persistence contracts.
5. `Optimization`: search/reproducibility behavior and validation artifacts.

## Behavioral Change Rule

All agents may implement intentional behavior changes, including regressions versus previous behavior, only when those changes are explicit, directionally aligned, and validated.
