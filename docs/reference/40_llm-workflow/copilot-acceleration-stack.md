---
type: setup
tool: copilot-ecosystem
status: active
updated: 2026-04-02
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

## Suggested Minimal VS Code Settings

Apply in workspace settings:

{
  "[python]": {
    "editor.formatOnSave": true,
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.codeActionsOnSave": {
      "source.fixAll": "explicit",
      "source.organizeImports": "explicit"
    }
  },
  "python.testing.pytestEnabled": true,
  "python.testing.unittestEnabled": false
}

## Workflow Pairing

- Superpowers: process discipline and skill-triggered methodology.
- Copilot Pro: implementation speed and code intelligence.
- Obsidian brain: durable project memory and better prompt context.

Together, this gives a tighter loop from intent -> implementation -> validation -> documentation.
