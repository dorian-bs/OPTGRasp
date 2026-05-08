---
type: prompt-pack-index
status: active
updated: 2026-04-27
tags: [optimization, cmaes, ga, prompt-pack, index]
---

# Optimisation Overhaul Prompt Pack -- Index

Companion to `docs/reports/optimization-audit-2026-04-27.md`. Read
`shared-context.md` before any prompt.

| # | Prompt | One-line goal |
|---|---|---|
| 1 | `prompt-1-cmaes-math-test-suite.prompt.md` | Lock the CMA-ES math with regression tests (PSD, isotropy, mean update). |
| 2 | `prompt-2-real-ga-lambda-mu.prompt.md` | Replace `ga` elite-only path with a faithful (μ, λ)-GA. |
| 3 | `prompt-3-pareto-front-cost-vs-error.prompt.md` | Track a non-dominated archive for cost vs. control error. |
| 4 | `prompt-4-engine-decomposition.prompt.md` | Decompose `cmaes_next_population` and `mutate_candidate`. |
| 5 | `prompt-5-categorical-cma-encoding.prompt.md` | Bring categoricals into the CMA-ES vector via probability simplex. |
| 6 | `prompt-6-mixed-integer-relaxation.prompt.md` | Proper MI-CMA-ES instead of round-on-decode for integer genes. |
| 7 | `prompt-7-cost-model-extension.prompt.md` | Extend the cost model: actuator + controller-compute + BOM exporter. |
| 8 | `prompt-8-validation-regression.prompt.md` | End-to-end validation harness for optimisation runs. |

## Recommended order

1. **Prompt 1** (math tests) -- always first. Locks behaviour before any refactor.
2. **Prompt 4** (decomposition) -- only after prompt 1's tests are green.
3. **Prompts 5 and 6** (categorical encoding, mixed-integer) -- they share the
   genome-encoding code; landing them together keeps the diff coherent.
4. **Prompt 2** (real GA) -- independent track.
5. **Prompts 3 and 7** (Pareto + cost extension) -- depend on the cost work
   already in tree.
6. **Prompt 8** (validation harness) -- last, once everything else stabilises.
