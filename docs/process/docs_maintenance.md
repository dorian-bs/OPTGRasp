# Documentation Maintenance

**Navigation:** [README](../../README.md) · [Code Reference](../reference/code_reference.md) · [Quickstart](../getting-started/quickstart.md)

This project uses a layered documentation model:

1. Product-level docs (`README`, `quickstart`, architecture).
2. Domain docs (control/config/onboarding).
3. Code reference docs (file/class/function roles).
4. In-code docstrings (module/class/function level).

## 1) Required Documentation per Change

### App or CLI entrypoint changed

- Update `README.md`
- Update `docs/getting-started/quickstart.md`
- Update `docs/reference/code_reference.md`

### Runtime or thread contract changed

- Update `docs/runtime/architecture.md`
- Update `docs/reference/code_reference.md`

### Control parameters/logic changed

- Update `docs/control/controllers.md`
- Update `docs/configuration/configuration.md` if persistence keys changed

### Robot/profile/scenario/config changed

- Update `docs/configuration/configuration.md`
- Update `docs/configuration/new_robot_onboarding.md` if onboarding behavior changed

## 2) In-Code Documentation Standard

### Module docstring

Each non-trivial module should answer:

- what this module owns
- what it does not own
- where it is called from

### Class docstring

Each runtime-facing class should document:

- responsibility in one sentence
- key inputs/dependencies
- side effects and thread-safety assumptions

### Function docstring

Each public function should document:

- intent (verb-first)
- arguments meaning
- return value semantics
- any runtime assumptions

## 3) Doc Quality Checklist

Before merge:

1. No stale paths/import namespaces.
2. Commands run from repository root.
3. Entrypoint model (`run/*` executable scripts) is preserved in docs.
4. Docs and code use the same names for fields/options/scenarios.
5. New APIs appear in `docs/reference/code_reference.md`.

## 4) Style Rules

- Keep sections short and task-driven.
- Prefer file paths over vague module names.
- Avoid repeating the same explanation in multiple docs.
- Use one source of truth per topic.