---
type: draft
status: working
updated: 2026-05-29
tags: [paper, outline, optimisation, co-design, tactile-sensing]
---

## Research Framing

**Goal:** Improve force-controlled robotic grasp design by optimising the coupled choices that shape closed-loop contact behavior.

**Gap:** Existing simulation co-design workflows often optimise material, or control while treating the tactile sensor as already chosen.

**Hypothesis:** Treating tactile sensor family as a co-design variable will reveal sensor-material-controller combinations that are missed when the sensor, material, or controller is fixed in advance.

**Contribution:** A MuJoCo-based tactile grasp simulator and optimisation pipeline that evaluates sensor family, fingertip material, controller parameters, input filtering, noise quality, and objective weights in one shared design loop.

**Demonstration:** Compare full co-design against fixed-sensor and other restricted design spaces under matched evaluation budgets, then inspect how selected sensors, materials, controllers, and cost/noise choices change under different objective pressures.

## Paper Story

1. Force-controlled grasping is a closed-loop problem: the controller acts on force estimates shaped by both the fingertip mechanics and tactile transduction path.
2. Sensor choice is therefore not a separate hardware decision; it changes what the controller can observe, how noisy the force estimate is, and what material/contact behavior becomes useful.
3. The pipeline tests this by placing sensor family inside the optimiser rather than selecting it before optimisation.
4. The main evidence is whether full co-design finds better or different solutions than restricted searches with fixed sensors, fixed materials, or fixed controllers.
5. Secondary evidence is the structure of the solutions: which sensor families appear under cost pressure, tracking pressure, and different material/controller freedoms.

## Figure And Evidence Spine

1. **Co-design overview:** Show the closed-loop grasp system and the design variables entering the optimiser: sensor family, sensor group, material, controller, filter, noise quality, and fitness weights.
2. **Evaluation pipeline:** Genome/configuration -> MuJoCo grasp scenario -> tactile signal model -> force controller -> fitness metrics -> next generation.
3. **Search modes:** Show the two sensor-family modes: split population, where each family evolves independently, and genome mode, where family is a categorical gene.
4. **Main comparison:** Full co-design versus fixed-sensor and other restricted baselines under matched budgets.
5. **Trade-off results:** Cost/tracking weight sweeps showing how performance and selected design variables change.
6. **Solution anatomy:** A compact view of the best candidates: sensor family, material profile or material parameters, controller type/parameters, filter, noise preset, and manufacturing-cost estimate.

## Abstract

1. State the problem and gap: grasp performance depends on coupled sensing, fingertip mechanics, control, and cost choices, but tactile sensing is often fixed before optimisation.
2. State the method: this paper introduces a MuJoCo simulation and optimisation pipeline that treats tactile sensor family as a co-design variable alongside material, controller, filter, and noise-quality choices.
3. Briefly describe the pipeline: candidate designs are evaluated on force-controlled grasp scenarios, scored using tracking, overshoot, smoothness, effort, and manufacturing-cost terms, then updated through evolutionary search.
4. Mention the sensor-specific part: the search can either evolve each sensor family in a separate population for fair comparison or treat sensor family as a categorical gene in a shared population.
5. Reserve the final results sentence for later, once data is available. Do not claim a percentage improvement yet.

## Introduction

1. Start from the task: force-controlled grasping is difficult because the measured force is not only a property of the object contact; it is filtered through the fingertip material, sensor physics, noise, and controller logic.
2. Explain the co-design problem: sensor, material, filtering, and controller choices interact, so fixing one of them early can hide better combinations.
3. Motivate simulation search: the design space mixes continuous parameters such as controller gains and material properties with categorical choices such as sensor family, material preset, filter type, and noise quality.
4. State the paper question clearly: should tactile sensor family be selected before optimisation, or can it be selected as part of the closed-loop sensor-material-controller design?
5. State the contributions:
   - A tactile grasp co-design pipeline built around MuJoCo rollouts and a force-control runtime shared with the interactive simulator.
   - A sensor-family search surface covering ideal, passive, pneumatic, surrogate, piezoresistive, piezoelectric, and Hall-effect families.
   - A mixed design space spanning fingertip material, object material, PID/MPC controller parameters, input filters, noise-quality presets, and manufacturing-cost weights.
   - An experimental comparison between full co-design and restricted design spaces under matched budgets.

## Related Work

### Robot And Tactile Co-design

1. Use soft-robot co-design work to motivate why body mechanics, sensing, actuation, and control should be considered together \cite{rus2015design,cheney2014unshackling}.
2. Keep historical automated design-to-fabrication work brief; Lipson and Pollack can appear as context, while developmental morphology for locomotion should not dominate the argument \cite{lipson2000lifeforms,bongard2011morphological}.
3. Position this paper more narrowly: it is not trying to evolve an entire robot body, but to test whether tactile sensor family should be part of the fingertip/controller design loop.

### Tactile Sensor Selection

1. Use tactile surveys to show that transduction mechanisms differ in bandwidth, spatial information, robustness, integration effort, and cost \cite{dahiya2010tactile,kappassov2015tactile}.
2. Use Hardman et al. as the closest sensor-selection reference because it compares variable-property fingertips for task-optimised sensor selection \cite{hardman2025benchmarking}.
3. Use GelSight as an example of richer tactile sensing that can expose geometry, shear, and slip beyond scalar normal force \cite{yuan2017gelsight}.
4. End the subsection with the gap: prior tactile work motivates sensor diversity, but often does not place sensor family directly inside a closed-loop grasp co-design optimiser.

### Closed-loop Manipulation

1. Frame grasping as a feedback problem: tactile feedback changes post-contact adjustment and can improve regrasping or force regulation \cite{calandra2018touch}.
2. Use classic grasping references to ground task-dependent contact choice and stability \cite{cutkosky1989grasp,bicchi2000grasping}.
3. Use impedance/control references to motivate the tracking-versus-overshoot trade-off in the fitness function \cite{hogan1985impedance}.
4. Use MPC references only where needed to justify the constrained controller surface; the method itself can still compare PID and MPC through the shared force-intent interface \cite{rawlings2017mpc}.

### Optimisation Approaches For Co-design

1. Organise this subsection by method type rather than by citation list.
2. **Gradient-based optimisation:** efficient when the model is differentiable and smooth, but less suitable here because contact dynamics, categorical sensor choices, resets, and stochastic/noisy sensing make gradients difficult to rely on.
3. **Linear or constraint programming:** useful for discrete allocation and explicit constraints, but too restrictive for nonlinear contact simulation and continuous controller/material parameters unless the problem is heavily simplified.
4. **Genetic algorithms:** natural for categorical and mixed design spaces, easy to parallelise, and useful as a baseline search mode; the implementation uses elite retention and mutation for categorical choices and can keep families stratified when required.
5. **CMA-ES:** useful for noisy black-box continuous optimisation and currently the default continuous search method. In this pipeline it operates over normalized continuous genes, while categorical design variables are handled through mutation/selection or by split per-family populations \cite{hansen2016cma}.
6. Explain the final choice plainly: the simulator needs a derivative-free method because the evaluation is a black-box MuJoCo rollout with mixed continuous and categorical variables. CMA-ES is used for continuous parameters; GA-style mutation and family stratification handle categorical choices.

### Simulation And Contact-rich Evaluation

1. Use MuJoCo to justify fast, repeatable contact-rich rollouts for control evaluation \cite{todorov2012mujoco}.
2. Avoid overselling simulation realism. State that simulation enables controlled comparisons across design spaces, while hardware validation remains future work.

## Method

### System Overview

1. The runtime follows a shared loop: candidate design -> SharedState configuration -> PhysicsThread rollout -> sensor processing -> force control -> fitness accumulation.
2. The same runtime concepts support both the interactive dashboard and headless optimisation, keeping the optimisation path aligned with the simulator rather than using a simplified surrogate-only evaluator.
3. Headless optimisation uses strict sensor-model checks so missing calibration artifacts do not silently fall back to ideal sensing.

### Design Space

1. **Sensor family:** ideal, P1 passive, N1 pneumatic, A2 surrogate, R1 piezoresistive, D1 piezoelectric, and H1 Hall-effect.
2. **Sensor placement/group:** selected fingertip tactile sites can be linked or grouped as an optimisation variable.
3. **Material:** fingertip material can be searched as continuous Young's modulus, damping, and Poisson ratio, or through named material presets; object material parameters can also vary.
4. **Controller:** PID and MPC share a force-intent interface. Tunable genes include controller type, PID gains, MPC weights and horizon, controller sampling rate, and pre-contact closing scale.
5. **Input filtering:** low-pass, alpha-beta-gamma, and robust low-pass filters are available through the controller input-filter surface.
6. **Noise quality:** ideal, low, medium, and high noise presets trade signal quality against manufacturing-cost penalty.
7. **Objective weights:** tracking, overshoot, smoothness, effort, and manufacturing cost can be fixed or swept through grid search.

### Sensor Models

1. Keep this section concise: describe the sensor families only to the level needed to justify why family choice matters.
2. P1, N1, A2, R1, and D1 receive modeled compliant-contact force from the simulator; H1 receives raw MuJoCo touch force because it contains its own elastomer compression model.
3. Note the important behavioral differences: D1 is rate-sensitive and weak for static load, H1 exposes magnetic displacement behavior, N1 uses a pressure/depth relation, A2 is data-driven, and R1/P1 provide lower-cost tactile alternatives.
4. State that each non-trivial family has a forward/inverse force contract, with D1 treated as the explicit static-force exception.

### Closed-loop Control

1. The controller path is: force-intent policy -> PID or MPC -> robot topology mapping -> bounded MuJoCo control.
2. ForceIntentPolicy provides shared phase behavior for pre-contact, tracking, and release so controller comparisons are about controller design rather than mismatched task logic.
3. PID is the low-complexity baseline; MPC is the constrained-control option with contact-mode handling and bounded fallback behavior.
4. Controllers consume filtered inferred force, not raw sensor readings, which makes filter choice part of the closed-loop design.

### Optimisation Algorithm

1. Candidate dictionaries contain continuous genes, categorical genes, and fixed fields resolved from the experiment configuration.
2. Continuous genes are encoded into normalized vectors and evolved with CMA-ES by default.
3. The pipeline also exposes a GA-style search mode using elite retention plus mutation; this is useful for comparison and for categorical-heavy searches.
4. Sensor family can be handled in two modes:
   - **Split population:** each active sensor family has its own population and CMA state. The family label is fixed, so one family's evidence does not update another family's distribution.
   - **Genome gene:** all families share one population and sensor family can mutate as a categorical gene.
5. Split population is the fairest mode for answering whether one family has a better reachable design under the same budget. Genome mode is closer to a single open co-design search.
6. Early stopping and cross-validation can be used to detect stagnation and overfitting to a small scenario set.

### Fitness Function

1. Fitness is a negative weighted penalty, so higher scores are better.
2. Components:
   - **Tracking:** mean absolute force error against the target.
   - **Overshoot:** force above target, treated as a safety/quality penalty.
   - **Smoothness:** error variance and step-to-step jitter.
   - **Effort:** actuator command magnitude.
   - **Manufacturing cost:** nominal cost for sensor family, noise quality, and material preset when used.
3. The manufacturing-cost term is a relative design pressure, not a real bill of materials forecast.

### Experimental Setup

1. Describe the MuJoCo grasp task, the pincer end-effector, the grasped object, the force target profile, and the scenario set.
2. Include a simulator image showing the pincer grasping the object.
3. State the optimisation budget: population size, generations, evaluation duration, number of seeds, and whether runs are headless.
4. State which sensor families, materials, controllers, filters, and noise presets are enabled for the main experiment.
5. State how fixed baselines are chosen before presenting results, so the comparison does not look tuned after the fact.

## Experiments

### Main Comparison

1. Compare full co-design against fixed-sensor searches under matched budgets.
2. Include fixed-material and fixed-controller searches if they clarify which part of the design freedom matters most.
3. Keep the manual/current configuration as a sanity baseline rather than the main scientific comparison, unless it is defined objectively before seeing results.

### Sensor-family Search Mode Comparison

1. Compare split-population mode and genome-gene mode if budget allows.
2. Use this to separate two questions: which family performs best when each receives a fair budget, and which family is selected when the optimiser can move between families.

### Objective-pressure Sweep

1. Run cost/tracking weight combinations using the fitness-grid mechanism.
2. Treat this section as the protocol only. The interpretation of how selected sensors/materials/controllers change belongs in Results.

### Robustness Check

1. Evaluate best candidates on multiple scenarios or held-out validation scenarios.
2. Report whether candidates generalize beyond the force target or scenario used during optimisation.

## Results

1. **Main comparison:** Table of best and mean performance across full co-design, fixed-sensor, fixed-material, fixed-controller, and manual/current baselines. Include tracking error, overshoot, smoothness, effort, cost, and total fitness.
2. **Sensor-family outcomes:** Show whether full co-design selects the same families that win in split-population fixed-family runs.
3. **Objective-pressure sweep:** Present the cost/tracking grid here. Show how selected sensor family, noise preset, material, and controller change as cost pressure or tracking pressure increases.
4. **Co-dependence analysis:** Show material and controller choices conditioned on sensor family. This is the key evidence that sensor choice is coupled to the rest of the design.
5. **Robustness:** Report validation-scenario performance and any generalization gap.
6. **Optional Pareto view:** If time allows, plot manufacturing cost versus performance. Keep this optional; the paper does not depend on a full multi-objective method.

## Discussion

1. Interpret the results around the hypothesis: tactile sensing is part of the closed-loop design because its value depends on material behavior, controller choice, filtering, noise quality, and cost pressure.
2. Explain what the restricted baselines show: fixing the sensor, material, or controller early may simplify the search but can also hide useful combinations.
3. Discuss cost carefully: the cost model is a relative optimisation signal, not a claim about exact fabrication price.
4. Be direct about limitations: simulation realism depends on soft-contact modeling, sensor model calibration, scenario coverage, object variation, hand morphology, and actuator modeling.
5. State the sim-to-real path: validate selected fingertip designs and controllers on hardware, then refine sensor models and cost assumptions from physical measurements.

## Conclusion

1. Restate the contribution: a tactile grasp co-design pipeline that makes sensor family a first-class design variable rather than a fixed input.
2. Close with the practical takeaway: the best tactile sensor is not universal; it depends on the task, material, controller, noise tolerance, and budget.
3. Mention future work: hardware validation, richer tactile observables, broader object/scenario sets, and stronger multi-objective analysis if needed.