---
type: setup
tool: copilot-ecosystem
status: active
updated: 2026-04-04
tags: [copilot, productivity, vscode, obsidian]
---

# Copilot Acceleration Stack

This stack is selected for compatibility with VS Code + Copilot Pro and for reducing context switching.

## Already Installed In This VS Code Environment

- GitHub Copilot
- GitHub Copilot Chat
- GitLens
- Python
- Pylance

## High-Impact Adds (Recommended)

1. Ruff (VS Code extension id: charliermarsh.ruff)
   - Fast lint + format in one engine.
   - Strong fit for Python-heavy repos with many touched files.

2. Error Lens (usernamehw.errorlens)
   - Surfaces diagnostics inline to reduce round trips to Problems panel.

3. Todo Tree (Gruntfuggly.todo-tree)
   - Builds a searchable TODO/FIXME execution queue from comments using ripgrep.

4. Obsidian community plugins inside this vault
   - Obsidian Git
   - Dataview
   - Templater
   - QuickAdd
   - Tasks

## OPT Implementation Report

Status of implementation in this repository:

| Recommendation | Status in OPT | Adaptation |
| --- | --- | --- |
| Ruff | Implemented in workspace settings | Python files use Ruff as default formatter with format-on-save and explicit fix/import actions. |
| Error Lens | Implemented in workspace settings | Inline diagnostics are scoped to warnings and errors to reduce visual noise. |
| Todo Tree | Implemented in workspace settings | Tags and globs are tuned for OPT workflows (`REALISM`, `DETERMINISM`, `CONTRACT`) and exclude generated/heavy folders. |
| VS Code extension recommendations | Implemented | `.vscode/extensions.json` now recommends core + acceleration extensions for contributors. |
| Obsidian plugin stack | Already present in reference vault | `docs/reference/.obsidian/community-plugins.json` already includes the recommended plugin set. |
| Pylance compatibility | Implemented | Removed legacy `python.languageServer: None` from `OPT.code-workspace` so language features are not disabled. |

Implemented files:

- `.vscode/settings.json`
- `.vscode/extensions.json`
- `OPT.code-workspace`
- `docs/reference/40_llm-workflow/copilot-acceleration-stack-agent-guide.md`

## Adapted Workspace Settings

Configured in `.vscode/settings.json`:

{
   "python-envs.pythonProjects": [
      {
         "path": ".",
         "envManager": "ms-python.python:venv",
         "packageManager": "ms-python.python:pip"
      }
   ],
  "[python]": {
    "editor.formatOnSave": true,
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.codeActionsOnSave": {
      "source.fixAll": "explicit",
      "source.organizeImports": "explicit"
    }
  },
   "python.testing.pytestArgs": ["src/tests", "-q"],
  "python.testing.pytestEnabled": true,
   "python.testing.unittestEnabled": false,
   "ruff.lint.run": "onSave",
   "errorLens.enabledDiagnosticLevels": ["error", "warning"],
   "todo-tree.general.tags": [
      "TODO", "FIXME", "HACK", "NOTE", "TEST", "REALISM", "DETERMINISM", "CONTRACT"
   ]
}

## Usage Here (Clear Report)

1. Ruff in OPT
    - Primary usage is editor-driven formatting/lint feedback during Python edits.
    - The setting is conservative: auto-format on save, while broad fix/import actions remain explicit.
    - Best fit in this repo: targeted edits under `src/robot_grasp` and `run` with quick hygiene before focused tests.

2. Error Lens in OPT
    - Surfaces diagnostics exactly where edits are happening, useful in long files and mixin-heavy modules.
    - Scoped to warnings/errors to avoid signal dilution.

3. Todo Tree in OPT
    - Tags are adapted to repository guardrails: `REALISM`, `DETERMINISM`, `CONTRACT` in addition to standard TODO/FIXME tags.
    - Search scope is focused on `src`, `run`, and `docs` while excluding heavy/generated locations.

4. Obsidian plugin stack in OPT
    - The reference vault already enables `obsidian-git`, `dataview`, `templater-obsidian`, `quickadd`, and `obsidian-tasks-plugin`.
    - This complements the generated code map workflow in `docs/reference/60_code-map`.

## Simple Manual Guide

1. Open the repository in VS Code and accept extension recommendations when prompted.
2. If no prompt appears, open Extensions and install recommendations from `.vscode/extensions.json`.
3. Open any Python file and save once to verify Ruff formatting runs.
4. Open the Testing panel and verify pytest discovery under `src/tests`.
5. Add a sample comment such as `# REALISM: verify contact model against empirical data` and confirm Todo Tree picks it up.
6. In Obsidian, open `docs/reference` as vault and verify community plugins are enabled.

Verification checks:

- Ruff formatter active: save a Python file and check import/order formatting.
- Error Lens active: introduce a temporary lint error and confirm inline render.
- Todo Tree active: search sidebar shows your tagged comment.
- Obsidian plugins active: Dataview blocks render in `docs/reference/00_home/dataview-dashboard.md`.

## LLM Agent Documentation

For agent-facing operating guidance and execution templates, use:

- `docs/reference/40_llm-workflow/copilot-acceleration-stack-agent-guide.md`

This guide defines preflight checks, tool usage patterns, and a minimal quality loop for autonomous agents.

## Workflow Pairing

- Superpowers: process discipline and skill-triggered methodology.
- Copilot Pro: implementation speed and code intelligence.
- Obsidian brain: durable project memory and better prompt context.

Together, this gives a tighter loop from intent -> implementation -> validation -> documentation.
