---
type: guide
status: active
updated: 2026-04-05
tags: [usage, sensor, modeling]
---

# Sensor Modeling

Goal: keep sensor behavior empirically grounded while remaining stable in real-time UI/physics loops.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Control Modeling](./control-modeling.md) · [Optimization + Validation](./optimization-and-validation.md)

## Current Implemented Families

Runtime routing currently supports:

- `ideal` (baseline direct-force behavior)
- `P1` (passive mechanical family)
- `N1` (analytical pneumatic-style model)
- `A2` (surrogate artifact path)

Behavior contracts:

- unknown/unavailable model names safely fall back to `ideal`
- family routing is normalized and explicit in the factory layer
- sensor context includes contact XY, force proxy, and compression depth
- tip XML injection supports `IDEAL`, `P1`, `N1`, `A2`
- tactile backend is selectable (`flexcomp` or `basic_soft`)

## Model Layers

### 1) Runtime layer (implemented)

- per-sensor config normalization
- family processor construction
- channel clipping/saturation and sign handling

### 2) Morphology/XML layer (implemented)

- editable family templates in tip XML library
- family-aligned contact and material profile defaults
- per-tip parameter injection at runtime

### 3) Data/calibration layer (in progress)

- reproducible artifact packaging for modeled families
- paper-grounded calibration and validation datasets

## Family Notes

### P1

- currently passive/proxy behavior path
- relies on contact/material tuning for realism

### N1

- polynomial voltage-depth response defaults
- bounded deadzone and voltage-range controls

Equation details: [reference/10_domains/sensing/n1-equation-sheet.md](../reference/10_domains/sensing/n1-equation-sheet.md)

### A2

- uses exported NPZ artifact contract
- runtime expects selected channels + MLP weights/biases payload
- training entrypoint: `run/model_validation/train_a2_surrogate.py`

## Adding a New Family (Recommended Workflow)

1. Add family constants and canonicalization in sensing defaults.
2. Add preset support in `presets.py`.
3. Implement processor/model path in sensing models/factory.
4. Add tip template support in XML tip library/injection.
5. Add tests for routing, bounds, and fallback behavior.
6. Add calibration artifact/report contract.

## Minimum Validation Pack Per Family Update

- calibration dataset identifier and version
- coefficients/artifact hash
- fixed-seed reproducibility runs
- regression comparison plots versus baseline
- explicit pass/fail thresholds

Suggested metrics:

- fit error against measured response curves
- run-to-run variance under fixed seeds
- fallback activation rate
- runtime latency overhead

## Current Roadmap Priority

1. deepen calibration quality for P1/N1/A2
2. add next modeled families with explicit data contracts
3. keep fallback behavior explicit and documented for all new families
