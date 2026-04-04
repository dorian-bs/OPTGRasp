---
type: prompt
status: active
updated: 2026-04-04
version: 2.0
tags: [prompt, python, documentation, overhaul]
name: "Start Python Documentation Overhaul"
description: "Start a repository-wide Python documentation refactor with global convention setup, dependency-aware file ordering, and checkpointed execution."
argument-hint: "Scope and strictness, for example: all Python files, maximum rigor, continue until done."
agent: "Python Documentation Overhaul"
campaign: "python-documentation-overhaul"
phase: "start"
---

Start the repository-wide Python documentation overhaul from scratch.

Input:

{{input}}

Execution requirements:

1. Build and publish one canonical global documentation convention before bulk edits.
2. Generate an explicit dependency-aware processing order for all Python files.
3. Process files one by one in that order.
4. For each file, document high-level intent and low-level behavior with concise, complete, locally non-redundant docstrings and comments.
5. Add explicit cross-file symbol references to improve navigability across interacting modules.
6. Preserve deterministic and realism-critical constraints, and make any behavior change explicit with rationale and risk.
7. Enforce convention compliance and run targeted validation checks after each coherent batch.
8. Keep working in batches until stop condition is reached.

Required first batch deliverables:

1. Canonical convention definition and where it is stored.
2. Ordered file queue for treatment.
3. First edited file set.
4. Validation outcomes.
5. Compact continuation checkpoint for the next run.

Output format per batch:

1. Batch summary.
2. Files completed and why.
3. Convention decisions and enforcement status.
4. Validation results.
5. Next priority queue.
6. Compact continuation checkpoint.
