---
type: draft
status: working
updated: 2026-05-24
tags: [paper, optimization, co-design, tactile-sensing]
---

# Research Framing

- **Goal**
  - Enable better robotic systems through automated, optimized robot design.
  - Use simulation to explore robot co-design across sensing, control, materials, and cost.

- **Problem**
  - Robot design is difficult because performance depends on several coupled domains.
  - Mechanical properties, sensor choice, controller behavior, and task constraints affect each other.
  - Existing co-design research has limited focus on sensor selection as an optimization variable.

- **Hypothesis**
  - Co-designing sensors together with other robot design domains will produce better-performing designs.
  - Fixing the sensor, material, or controller in advance may restrict the optimizer and reduce final performance.

- **Contribution**
  - An optimization pipeline for tactile robotic grasp design.
  - The pipeline searches across sensor families, control parameters, material properties, and cost constraints.
  - It supports mixed design spaces with both discrete choices and continuous parameters.
  - Optimization methods include CMA-ES and genetic algorithms for difficult multi-domain design problems.

- **Proof / Evaluation**
  - Compare full co-design against baselines where the sensor is pre-selected.
  - Repeat with other fixed choices, such as pre-selected material or controller settings.
  - Measure how fixing design domains affects fitness scores and selected solutions.
  - Run optimization under different budget limits.
  - Test whether lower budgets reduce performance and shift selected sensors, materials, or controllers.
  - Compare optimized designs against manual designs as an additional baseline.

- **Next Experiments**
  - Generate results across multiple budget levels.
  - Check whether lower budgets lead to worse fitness scores.
  - Analyze whether different materials, sensors, or controllers are selected as budget changes.
  - Add sensor-specific noise profiles.
  - Add actuator backlash if more differentiation is needed.
  - Add compatibility limits between sensors, materials, and mechanical designs where realistic.

- **Expected Result**
  - Fully co-designed robots should outperform designs where sensors or materials are fixed before optimization.
  - Budget constraints should reveal meaningful trade-offs between cost, sensing quality, control behavior, and material choice.
