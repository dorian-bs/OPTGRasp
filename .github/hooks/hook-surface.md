---
type: reference
status: active
updated: 2026-04-05
tags: [hooks, quality-gates, governance]
---

# Hook Surface

`.github/hooks/python-documentation-quality.json` runs post-tool quality gates.

## Active Post-Tool Gates

- `.github/hooks/scripts/post_tool_markdown_governance_gate.py`
- `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py`
- `.github/hooks/scripts/post_tool_python_doc_gate.py`
- `.github/hooks/scripts/post_tool_reference_memory_capture.py`

## Coverage

- Markdown governance: frontmatter, naming, registry indexing, relative-link validity.
- Agentic linkage integrity: prompt-agent wiring, campaign-folder alignment, agent default skill/prompt references.
- Python documentation: docstring contracts and targeted runtime/UI tests for touched paths.
  For package `__init__.py` files, a non-empty module docstring is required, but section headers are optional.
- Reference memory capture: refreshes active-memory ledgers, queues, consolidation backlogs, and legacy import catalogs after accepted edit events.

## Manual Validation

```bash
python .github/hooks/scripts/post_tool_markdown_governance_gate.py < payload.json
python .github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py < payload.json
python .github/hooks/scripts/post_tool_python_doc_gate.py < payload.json
python .github/hooks/scripts/post_tool_reference_memory_capture.py < payload.json
```
