---
type: draft
status: working
updated: 2026-05-25
tags: [paper, outline, optimization, co-design, tactile-sensing]
---

## Research Framing

**Goal:** Improve force-controlled robotic grasp design by optimizing the coupled choices that shape closed-loop contact behavior.

**Gap:** Existing simulation co-design workflows often optimize morphology or control while treating the tactile sensor as already chosen.

**Hypothesis:** Treating tactile sensor family as a co-design variable will reveal better sensor-material-controller combinations than fixing sensors, materials, or controllers in advance.

**Contribution:** A MuJoCo-based tactile grasp simulator and optimization pipeline that searches over sensing, material, control, filtering, noise, and cost variables.

**Demonstration:** Compare full co-design against fixed-domain baselines and show how constraints pressure changes the selected strategy.

## Figure And Evidence Spine

1. **Overview:** One visual summary of the co-design problem and the design variables entering the optimizer.
2. **Pipeline:** One candidate-evaluation loop, from genome to simulation to fitness update.
3. **Comparison:** Full co-design versus fixed-sensor, fixed-material, fixed-controller, and manual baselines (not sure if really necessary or useful mostly because I would choose the fixed design and I'm quite biased as I know quite well how the system performs in different configurations).
4. **Results:** Cost versus tracking quality, annotated by selected sensor family and possibly controller or material.

## Abstract

1. State the problem and gap: grasp performance depends on coupled sensing, mechanics, control, and cost choices, but tactile sensing is often fixed before optimization.
2. State the method and test: the paper introduces a simulator/optimizer that treats sensor family as a co-design variable alongside material and controller configuration and evaluates whether this improves optimized designs under varied constraints.

## Introduction

1. Start from the task-level problem: force-controlled grasping is difficult because the measured force depends on both the physical fingertip and the tactile signal path which will related to the material choice and physical principles behind the chosen sensor.
2. Explain why simulation co-design is useful here (mainly to explore complex and vast parameter landscape), then sharpen the gap around tactile sensor choice being outside the optimization loop.
3. State the hypothesis and contributions without over-detailing the implementation; the introduction should be focused around sensor-material-control comparison and not software implementation.

## Related Work

1. Build the narrative from soft robot co-design to tactile sensing: soft robots require body mechanics, embedded sensing, actuation, and control to be considered together \cite{rus2015design}, while multi-material evolutionary design shows why hand decomposition is weak in nonlinear material spaces \cite{cheney2014unshackling}.
2. Center the tactile gap on sensor selection: tactile surveys show that transduction mechanisms differ in bandwidth, spatial information, robustness, and integration cost \cite{dahiya2010tactile,kappassov2015tactile}, and automated fingertip benchmarking motivates task-optimized sensor choice across materials and mechanisms \cite{hardman2025benchmarking}.
3. Use tactile manipulation examples only where they support the closed-loop claim: GelSight shows that a sensor family can expose geometry, force, shear, and slip information rather than only scalar force \cite{yuan2017gelsight}, and visuo-tactile regrasping shows that post-contact tactile feedback can improve grasp adjustment \cite{calandra2018touch}.
4. Ground the control side in grasp and interaction theory: grasp choice depends on task and geometry \cite{cutkosky1989grasp}, contact models define what stable grasping means \cite{bicchi2000grasping}, impedance control frames force-motion trade-offs \cite{hogan1985impedance}, and MPC supplies a constrained-control reference for the optimizer's controller surface \cite{rawlings2017mpc}.
5. End on the gap: these references motivate co-design, tactile feedback, and contact control, but this paper asks which tactile sensing family should be selected as part of the optimized sensor-material-controller system.

## Reference Context

1. **Keep as primary context:** Rus and Tolley justify the body-sensing-control coupling behind soft grasp simulation \cite{rus2015design}; Cheney et al. justify optimization over material-rich design spaces \cite{cheney2014unshackling}; Hardman et al. is the closest conceptual reference because it compares variable-property fingertips for task-optimized sensor selection \cite{hardman2025benchmarking}.
2. **Use for tactile sensor claims:** Dahiya et al. and Kappassov et al. support the statement that tactile sensors are mechanism-specific systems, not interchangeable force channels \cite{dahiya2010tactile,kappassov2015tactile}; Yuan et al. provides the concrete geometry-rich tactile example that motivates learned surrogate sensing \cite{yuan2017gelsight}.
3. **Use for grasp and control metrics:** Cutkosky and Bicchi/Kumar ground task-dependent grasp choice and contact stability \cite{cutkosky1989grasp,bicchi2000grasping}; Hogan grounds the force-motion trade-off behind tracking and overshoot penalties \cite{hogan1985impedance}; Rawlings et al. grounds the constrained MPC controller option \cite{rawlings2017mpc}.
4. **Use for method citations only:** Todorov et al. justifies MuJoCo as the contact-rich rollout engine for control optimization \cite{todorov2012mujoco}; Hansen justifies CMA-ES for noisy black-box candidate search \cite{hansen2016cma}.
5. **Cut or keep only as background:** Lipson and Pollack can be reduced to one historical sentence about automated design-to-fabrication if needed \cite{lipson2000lifeforms}; Bongard is less central because its main result is morphology development for locomotion rather than tactile grasp co-design \cite{bongard2011morphological}.

## Method

1. Define the design space at a high level: sensor family, material parameters, noise quality, controller parameters, filter choice, and objective weights.
2. Describe the evaluation loop: instantiate a candidate, run grasp scenarios in MuJoCo, process tactile signals, apply bounded force control, and compute fitness.
3. Explain only the sensor and controller details needed to justify the search: sensor families differ in observability/cost, and controllers share a bounded force-intent interface.
4. Present the fitness function as the bridge between behavior and design choice: tracking, overshoot, smoothness, effort, and manufacturing cost.

## Optimization

1. Present CMA-ES as the main search method for continuous parameters, with the sensor family treated explicitly rather than hidden as an experimental condition.
2. Mention per-family evolution only as needed to explain how incompatible sensing mechanisms are kept from being averaged into one distribution.
3. Keep implementation safeguards brief: bounded ranges, log scaling where useful, and strict sensor-model validation for headless optimization.

## Experiments

1. Main hypothesis test: compare full co-design with fixed-sensor, fixed-material, fixed-controller, and manual baselines under matched budgets.
2. Cost/budget test: vary cost pressure and observe whether the selected sensor, noise preset, material, or controller changes in a meaningful way.
3. Robustness check: use multiple scenarios or validation scenarios so the optimizer is not only rewarded for one trajectory.

## Results

1. Lead with the main comparison, preferably as a compact table plus a figure showing whether full co-design improves the key metrics.
2. Use the budget sweep to explain trade-offs: when cheaper sensing is selected, show what performance is lost or preserved.
3. Include force traces only if they explain a behavior that aggregate metrics cannot; otherwise let tables, error bars, and Pareto plots carry the evidence.
4. Treat current objective-sweep outputs as preliminary support for the trade-off story, not as final proof of the co-design hypothesis.

## Discussion

1. Interpret the result around the hypothesis: tactile sensing is part of the closed-loop design because its value depends on materials, control, filtering, and cost.
2. Discuss what the ablations imply about design freedom and where fixing a domain too early restricts the optimizer.
3. Be direct about limitations: simulation realism depends on contact models, sensor calibration, material ranges, and scenario coverage.
4. End with the path to hardware validation and sim-to-real relevance.

## Conclusion

1. Restate the contribution: a tactile grasp co-design pipeline that makes sensor family a first-class design variable.
2. Close with the practical takeaway: the best tactile sensor is not universal, but depends on the task, material, controller, noise tolerance, and budget.