---
type: prompt
status: active
updated: 2026-05-25
version: 1.0
tags: [prompt, plotting, paper, optimization]
name: "Paper Result Plot Generator"
description: "Generate a small, non-redundant set of paper-relevant plots from an OPT result folder."
---

Generate a small set of paper-relevant plots from the result folder below.

Result folder: `{{result_folder}}`

Optional paper context, if provided: `{{paper_context}}`

Optional output folder, if provided: `{{output_folder}}`

## Goal

Create a few high-signal figures that reveal the most scientifically interesting story in the data. Do not force a fixed plot list. Inspect the folder contents first, infer the available schema and metrics, then choose the smallest set of non-redundant plots that best supports the paper narrative.

## Workflow

1. Inspect the result folder before plotting:
   - List available files and subfolders.
   - Read representative JSON payloads or summaries.
   - Identify the fields actually available, such as `fitness_weights`, `comparison_row`, `best_overall`, `best_by_sensor_family`, metric histories, trajectories, selected sensor family, material preset, controller type, noise quality, cost, tracking error, overshoot, smoothness, effort, and fitness.
2. Build a compact tabular representation of the data.
   - Preserve run identifiers and objective weights.
   - Preserve selected design variables that explain the result: sensor family, noise quality, material preset, controller type, and cost.
   - Include per-family alternatives when available because they are useful for fixed-sensor baseline interpretation.
3. Select roughly 3 to 5 plots, fewer if the dataset is small.
   - Prefer plots that answer distinct questions.
   - Avoid multiple figures that show the same relationship with different styling.
   - Avoid plots that are technically correct but weak for the paper argument.
4. Save every accepted figure as both `.png` and `.pdf`.
   - Default output: `docs/overleaf-paper-draft/figures/<result-folder-name>/` unless `{{output_folder}}` is provided.
   - Also save a compact CSV summary of the plotted data.
5. Review the generated figures visually.
   - Check that figures are nonblank, labels fit, legends are readable, and annotations do not overload dense plots.
   - Regenerate with simpler encodings if the figure is cluttered.

## Plot Selection Guidance

Prefer these plot families when the data supports them, but adapt to the actual folder:

- Best-design response plots: show how selected design performance and cost change as one or more objective weights vary.
- Per-family cost-error plots: show the best candidate from each sensor family and highlight the selected best. These are useful for motivating fixed-sensor ablations.
- Selection matrix or heatmap: show selected sensor family across objective-weight grids, with compact in-cell metrics such as tracking error and cost.
- Scalable Pareto or cost-performance plots: show cost versus tracking error, fitness, or another primary metric. For larger datasets, use color, marker shape, small multiples, hulls, or faceting rather than annotating every point.
- Optimization-progress or validation plots only when histories or repeated seeds are present and they reveal convergence, robustness, or overfitting.

Avoid by default:

- Weighted-penalty decomposition plots, unless the data makes this unusually explanatory or the user explicitly asks for objective decomposition.
- Dense scatter plots with every point labeled by all objective weights. This does not scale. Label only selected, frontier, outlier, or representative points.
- Cosmetic duplicates of the same relationship.
- Plot types that require fields not present in the payload.

## Figure Style

- Use paper-oriented static figures with clean typography, readable axes, and restrained colors.
- Use a stable color mapping for categorical variables such as sensor family.
- Keep legends compact and outside the data when needed.
- Use PDF font settings suitable for LaTeX inclusion when using Matplotlib.
- Prefer short, descriptive filenames such as `selection_matrix`, `per_family_cost_error`, or `best_design_response`.

## Output Summary

End with:

1. A short explanation of the data story found in the folder.
2. The generated figure paths.
3. Which figure or figures are best suited for the main paper versus appendix/supporting material.
4. Any limitations of the data, such as too few seeds, missing trajectories, missing baselines, or insufficient repeated runs.

Do not edit the paper draft unless explicitly asked.