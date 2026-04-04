---
type: workflow
status: active
updated: 2026-04-02
tags: [obsidian, architecture, automation, llm]
---

# Obsidian Code Map Automation

Obsidian does not infer Python import/call graphs directly.
Use generated markdown links as the bridge layer.

## One-Command Regeneration

From repository root:

```bash
bash src/scripts/generate_obsidian_map.sh
```

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File src/scripts/generate_obsidian_map.ps1
```

This command:

1. Runs `run/architecture/analyze_codebase_graph.py`.
2. Resolves module intent using `docs/reference/60_code-map/module-intent-registry.json`.
3. Exports one markdown note per module with intent and guardrails.
4. Updates `docs/reference/60_code-map/app-development-code-map.md` with intent coverage.

By default, package `__init__.py` modules are excluded from generated notes to reduce graph clutter.

If you want them included for a specific run:

```bash
bash src/scripts/generate_obsidian_map.sh --include-package-inits
```

## Generated Outputs

- `docs/reference/60_code-map/app-development-code-map.md`
- `docs/reference/60_code-map/module-intent-registry.json`
- `docs/reference/60_code-map/modules/*.md`
- `.artifacts/architecture/nodes.csv`
- `.artifacts/architecture/edges.csv`

## Intent Coverage Contract

- Every generated module note must include a `Module Intent` section.
- Intent can come from:
	- module override
	- namespace pattern
	- default fallback
- `app-development-code-map.md` reports counts for each source category to expose drift.
- For critical modules, prefer explicit module overrides over namespace-only intent.

## Recommended Obsidian Usage

- Open vault root at `docs/reference` for app-development mapping.
- Keep simulator usage docs in `docs/simulator-usage` as a separate group.
- Use Graph View on `60_code-map` and backlinks for dependency navigation.
- Optionally combine with Dataview/Canvas/Excalidraw for curated maps.

## Alternative Graph Sources

If needed for specialized views, you can replace or augment the analyzer with:

- `pydeps` for import dependency graph extraction
- `pyan3` for call/class relationship exploration
- `pyreverse` (pylint) for UML-style module/class views

Keep `60_code-map` as the canonical markdown output surface regardless of source tool.
