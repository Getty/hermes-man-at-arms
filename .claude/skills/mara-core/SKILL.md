---
name: mara-core
description: Use when working in hermes-man-at-arms — the Hermes Agent plugin with a tasks page (cards of configurable board sources as columns, who works on what); its layout, providers, config and traps.
---

# hermes-man-at-arms: what the code does not tell you

## Purpose

A Hermes Desktop page (sidebar entry "Man At Arms", config `page_title`) that shows cards as columns (backlog, todo,
in-progress, review, done) and who holds each card. Read only. Sources are **providers**, chosen by
config: `karr` (default when `refs/karr/tasks/*` exist), `kanban` (Hermes' `kanban.db`), `jsonfile`;
more later. Spec: `docs/architecture.md`.

## Layout

- `man_at_arms/` is the plugin folder: `plugin.yaml`, `__init__.py` (empty `register`), `model.py`
  (the card), `providers/` (one module per kind, `register()`ed in a registry), `config.py`,
  `board.py` (`collect()`), `dashboard/plugin_api.py` (thin: Hermes imports it as a lone module, so
  it loads the folder under a private name), `desktop/plugin.js` (page, uncompiled, imports only the
  SDK, `react`, `react/jsx-runtime`).
- Tests: `tests/unit` (pytest, real temp git repos with karr refs, sqlite kanban; no Hermes), `tests/desktop`
  (node, loads `plugin.js` the way Desktop's loader does against a Hermes checkout).

## Traps

- A new provider is a module in `providers/`, imported in `board.py`, with a test; its config keys are
  documented in its docstring and the README.
- `optional: true` on an entry means "absent is fine, say nothing"; a required source that fails is
  shown as that source's `error`, the others still answer.
- A card's text is content, never markup: the page renders React text only.
- A class only the plugin uses has no CSS rule (the app's Tailwind build does not see `plugin.js`):
  the page brings its own small stylesheet (`CSS`, classes `maa-…`) with theme variables only.
- Card refs are read from the files (`gitrefs.py`); anything unexpected returns None and git is asked.
  Do not add a git call to the unchanged path.
- Tabs are assigned in `board.py` only; a provider with sub-boards passes its sub-entry in `Result.entry`.
- Every `::task` directive is its own component; reads go through the shared reader in `plugin.js`.
- Desktop half and install: `hermes plugins install` copies the folder; Electron mirrors `desktop/` to
  `desktop-plugins/`. Not yet exercised on a real Hermes Desktop or on Windows.
