---
type: draft
status: working
updated: 2026-05-25
tags: [paper, outline, optimisation, co-design, tactile-sensing]
---

## Research Framing

**Goal:** Improve force-controlled robotic grasp design by optimising the coupled choices that shape closed-loop contact behavior.

**Gap:** Existing simulation co-design workflows often optimise material, control and cost while treating the tactile sensor as alrewady chosen.

**Hypothesis:** Treating tactile sensor family as a co-design variable will reveal better sensor-material-controller combinations than fixing sensors, materials, or controllers in advance.

**Contribution:** A MuJoCo-based tactile grasp simulator and optimisation pipeline that searches over sensing, material, control, filtering, noise, and cost variables.

**Demonstration:** Compare full co-design against solutions evolved with fixed sensor configurations.

## Figure And Evidence Spine

1. **Overview:** One visual summary of the co-design problem and the design variables entering the optimiser.
2. **Pipeline:** One candidate-evaluation loop, from genome to simulation to fitness update.
3. **Comparison:** Full co-design versus fixed-sensor, fixed-material, fixed-controller, and manual baselines (not sure if necessary or useful mostly because the choice of fixed configuration would be biased as I know quite well how their performance in our pipeline).
4. **Results:** Effect of different cost and tracking constraint combinations on the optimisation results for both fixed sensor and full co-design.
5. **Methods:** Show the different tools created to generate this data in an efficient and qualitative manner. (mainly UI and base graps robot)

## Abstract

1. State the problem and gap: grasp performance depends on coupled sensing, mechanics, control, and cost choices, but tactile sensing is often fixed before optimisation.
2. State the method and test: the paper introduces a simulator/optimiser that treats sensor family as a co-design variable alongside material and controller configuration and allows to explore the solution landscape under varied fitness and parameter constraints.

## Introduction

1. Start from the task-level problem: force-controlled grasping is difficult because the measured force depends on both the physical fingertip and the tactile signal path (which is related to the material choice and physical principles behind the chosen sensor).
2. Explain why simulation co-design can be useful here (mainly to explore complex and large parameter landscape), then justify using comparison between optimisation with fixed sensor versus full co-evolved solutions (maybe include results about exploration time, fixed sensor layout optimisation could take exponetially more time if large amounts of sensor combination possible).
3. State the hypothesis and contributions without over-detailing the implementation; the introduction should be focused around sensor-material-control comparison and not software implementation.

## Method

1. Define the design space at a high level: sensor family, material parameters, noise quality, controller parameters, filter choice, and objective weights.
2. Describe the evaluation loop: instantiate a candidate, run grasp scenarios in MuJoCo, process tactile signals, apply force control, and evaluate fitness.
3. Explain only the sensor, controller and material details needed to justify the search: sensor families differ in observability/cost, controllers share a force-intent interface and material possible impact on sensing performance through soft contact modelling.
4. Present the fitness function as the bridge between behavior and design choice: tracking, overshoot, smoothness, controller effort, and manufacturing cost.

## Optimisation

1. Present CMA-ES as the main search method for continuous parameters and GA for discrete ones, with the ability to either co-evolve sensor with GA or generate individual populations for each families.

## Experiments

1. Main hypothesis test: compare full co-design with fixed-sensor, fixed-material, fixed-controller, and manual baselines under matched budgets.
2. Contrained tests: vary different constraints pressure and observe whether the selected sensor, noise preset, material, or controller changes in a meaningful way. Focus attention on cost and tracking contraints
3. Robustness check: use multiple scenarios or validation scenarios so the optimiser is not specifically rewarded for one force target curve.

## Results

1. Lead with the main comparison, a compact table plus a figure showing whether full co-design find similar solution as fixed sensor evolution.
2. Show variation of material and controller across the different sensor families to expose and measure co-dependancy between sensor and the other design parameters.
3. Use the budget sweep to explain trade-offs: when cheaper sensing is selected, show how performance is lost or preserved in our specific setup.

## Discussion

1. Interpret the result around the hypothesis: tactile sensing is part of the closed-loop design because its value depends on materials, control, filtering, and cost.
2. Discuss what the ablations imply about design freedom and where fixing a domain too early can restricts the optimiser.
3. Be direct about limitations: simulation realism depends on soft material simulation, sensor modelisation, scenario complexity and coverage (grasped object, movement, hand morphology, actuators modelisation)
4. End with the path to hardware validation and sim-to-real relevance.

## Conclusion

1. Restate the contribution: a tactile grasp co-design pipeline that makes sensor family a first-class design variable.
2. Close with the practical takeaway: the best tactile sensor is not universal, but depends on the task, material, controller, noise tolerance, and budget.

## Related Work

1. Start from soft robot co-design: soft robots require body mechanics, embedded sensing, actuation, and control to be considered together \cite{rus2015design}, and multi-material evolutionary design shows why hand decomposition is weak in nonlinear material spaces \cite{cheney2014unshackling}. Lipson and Pollack can appear only as brief historical background for automated design-to-fabrication if space allows \cite{lipson2000lifeforms}; Bongard is less central because its result concerns developmental morphology for locomotion rather than tactile grasp co-design \cite{bongard2011morphological}.
2. Center the tactile gap on sensor selection: tactile surveys show that transduction mechanisms differ in bandwidth, spatial information, robustness, and integration cost \cite{dahiya2010tactile,kappassov2015tactile}. Hardman et al. is the closest conceptual reference because it compares variable-property fingertips for task-optimised sensor selection \cite{hardman2025benchmarking}, while GelSight gives a concrete example of geometry-, force-, shear-, and slip-rich tactile sensing beyond scalar force \cite{yuan2017gelsight}.
3. Use closed-loop manipulation references only where they support the argument: visuo-tactile regrasping shows that post-contact tactile feedback can improve grasp adjustment \cite{calandra2018touch}; Cutkosky and Bicchi/Kumar ground task-dependent grasp choice and contact stability \cite{cutkosky1989grasp,bicchi2000grasping}; Hogan frames the force-motion trade-off behind tracking and overshoot penalties \cite{hogan1985impedance}; Rawlings et al. supports MPC as the constrained-control reference for the optimiser's controller surface \cite{rawlings2017mpc}.
4. Keep method citations brief: Todorov et al. justifies MuJoCo as the contact-rich rollout engine for control optimisation \cite{todorov2012mujoco}, and Hansen justifies CMA-ES for noisy black-box candidate search \cite{hansen2016cma}.
5. End on the gap: prior work motivates co-design, tactile sensing, tactile feedback, contact control, and black-box optimisation, but this paper asks which tactile sensing family should be selected as part of the optimised sensor-material-controller system.