---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, validation, sweep, final]
decision: 4A
---

# Prompt 4A — Final Validation Sweep

## Prompt Text

You are executing agentic optimization batch 4A (final).

Objective:
- Run the full test suite and all governance/infrastructure tests.
- Verify all markdown links resolve.
- Verify all cross-references are intact.
- Produce a completion report.

This is a **read-only validation prompt** — do not modify any files.

Mandatory context:
- Read `prompt-packs/agentic-optimization-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.

Primary scope:
- No files to modify (validation only).

## Validation Steps

### Step 1: Full test suite

```bash
python -m pytest src/tests/ -q --tb=short
```

Expected: 430+ passed (new infrastructure tests add to count), 4 pre-existing
failures in `test_optimization_fitness_components.py`.

### Step 2: All governance and infrastructure tests

```bash
python -m pytest \
  src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py \
  src/tests/test_hook_pipeline_contract.py \
  src/tests/test_agentic_context_budget.py \
  src/tests/test_agentic_cross_surface_consistency.py -q
```

All must pass.

### Step 3: Markdown link resolution

```bash
python -c "
import re
from pathlib import Path
repo = Path('.')
broken = []
for md in list(repo.glob('.github/**/*.md')) + list(repo.glob('docs/*.md')) + [repo / 'CLAUDE.md']:
    text = md.read_text(encoding='utf-8')
    for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
        if target.startswith(('http', 'mailto', '#')): continue
        clean = target.split('#')[0]
        if not clean: continue
        resolved = (md.parent / clean).resolve() if not clean.startswith('/') else (repo / clean.lstrip('/'))
        if not resolved.exists():
            broken.append(f'{md}: {clean}')
if broken:
    for b in broken: print(f'BROKEN: {b}')
    raise SystemExit(1)
print(f'All links resolve')
"
```

### Step 4: Import smoke test

```bash
python -c "
import importlib, pkgutil, robot_grasp
failures = []
for importer, modname, ispkg in pkgutil.walk_packages(
    robot_grasp.__path__, prefix='robot_grasp.'
):
    try:
        importlib.import_module(modname)
    except Exception as e:
        failures.append(f'{modname}: {e}')
if failures:
    for f in failures: print(f'FAIL: {f}')
    raise SystemExit(1)
print('All modules import successfully')
"
```

### Step 5: Context budget verification

```bash
python -c "
from pathlib import Path
repo = Path('.')

claude_lines = len((repo / 'CLAUDE.md').read_text().splitlines())
print(f'CLAUDE.md: {claude_lines} lines (budget: 150)')

total = claude_lines
for f in (repo / '.github/agents').glob('*.agent.md'):
    lines = len(f.read_text().splitlines())
    total += lines
    print(f'  {f.name}: {lines} lines (budget: 70)')
for f in (repo / '.github/instructions').glob('*.instructions.md'):
    lines = len(f.read_text().splitlines())
    total += lines
    print(f'  {f.name}: {lines} lines')
print(f'Total always-loaded: {total} lines (budget: 800)')
"
```

## Completion Report Format

Produce a summary with:

1. **Files created** — list with line counts.
2. **Files modified** — list with before/after line counts.
3. **Test results** — full suite pass/fail, governance suite pass/fail.
4. **Budget compliance** — CLAUDE.md lines, total config lines, all under budget.
5. **Gaps addressed** — reference each gap ID (1-29) and confirm resolution.
6. **Deferred items** — any gaps intentionally not addressed and rationale.
7. **Before/after metrics**:
   - Safety hooks: 1 → 2
   - Agentic config files: 14 → 18+
   - Infrastructure test files: 5 → 7
   - Docs files: 10 → 11
   - Agent sections per file: 4 → 7
   - Test command duplication surfaces: 5 → 1

## Deliverables

1. Completion report (output to conversation, not a file).
