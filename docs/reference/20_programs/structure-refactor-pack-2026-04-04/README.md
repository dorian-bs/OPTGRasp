---
type: prompt-pack
status: active
updated: 2026-04-04
tags: [llm, workflow, refactor, structure, prompts]
---

# Structure Refactor Prompt Pack (2026-04-04)

This pack stores standalone prompts for the selected refactor configuration:

- 1B: direct dashboard module migration and rename
- 2A: extract SharedState persistence into dedicated modules, keep state contract stable
- 3A: split simulator pinch task internally while preserving external import path
- 4B: direct sensing module rename with immediate import rewrites
- 5A: reorganize tests after source stabilization

## Critical Policy

Do not create a directory that ends with only one Python code file.

Folder creation is allowed only when that folder contains at least three Python files after the refactor wave completes.

## How To Use

1. Open a separate context window.
2. Copy one prompt file from this pack.
3. Run only that wave.
4. Complete validations in the prompt before closing that window.

## Suggested Order

1. [prompt-1b-dashboard-direct-reorg.prompt.md](./prompt-1b-dashboard-direct-reorg.prompt.md)
2. [prompt-2a-shared-state-persistence-extract.prompt.md](./prompt-2a-shared-state-persistence-extract.prompt.md)
3. [prompt-3a-simulator-internal-split-stable-api.prompt.md](./prompt-3a-simulator-internal-split-stable-api.prompt.md)
4. [prompt-4b-sensing-direct-rename.prompt.md](./prompt-4b-sensing-direct-rename.prompt.md)
5. [prompt-5a-tests-domain-reorg.prompt.md](./prompt-5a-tests-domain-reorg.prompt.md)

## Shared Context

Read [shared-context.md](./shared-context.md) before any wave.
