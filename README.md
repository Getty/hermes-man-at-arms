# hermes-man-at-arms

A Hermes Agent plugin: a **man-at-arms** page in Hermes Desktop. It shows cards as columns (backlog,
todo, in-progress, review, done) and who works on each one (assignee / claim). Read only.

Where the cards come from is configurable. Each source is a **provider**:

| kind | reads | default |
|---|---|---|
| `karr` | the boards of git checkouts, straight from `refs/karr/tasks/*` (no karr program, no sync) | on, when karr refs exist |
| `kanban` | Hermes' own `kanban.db` (opened read-only) | on, when the file exists |
| `jsonfile` | cards from a JSON file | off |

More kinds (issues of GitHub or Forgejo, ...) are new modules in `man_at_arms/providers/`.

## Install

    hermes plugins install <git url of the repo>#man_at_arms   # once the repo has a remote
    # or, from a clone: link the folder man_at_arms/ into <HERMES_HOME>/plugins/man-at-arms

Enable it in `config.yaml` (`plugins.enabled: ["man-at-arms"]`) and switch the page on in Settings -> Plugins.
Hermes Desktop copies the plugin's `desktop/` half to `desktop-plugins/` itself; this was not exercised on a
real Desktop yet, nor on Windows.

## Configuration

Without any config the page reads the karr board of the folder Hermes runs in (plus the folders listed in
the environment variable `MAN_AT_ARMS_SCAN`, separated by the platform's path separator: `:` on Linux, `;` on Windows) and Hermes' kanban.

A config lives in the first of: the file named by `MAN_AT_ARMS_CONFIG`; `<HERMES_HOME>/man-at-arms.json`;
`plugins.entries.man-at-arms.settings` in Hermes' `config.yaml`.

```json
{
  "done_limit": 12,
  "poll_seconds": 120,
  "default_tab": "Other",
  "tabs": [
    { "name": "Hermes", "color": "accent", "tags": ["hermes"], "title": ["hermes"] },
    { "name": "Homelab", "color": "#7a5" },
    { "name": "Other" }
  ],
  "sources": [
    { "kind": "karr", "tab": "Homelab", "hubs": [ { "name": "ops", "path": "/srv/ops", "tab": ["Hermes", "Homelab"] },
                                { "path": "C:\\dev\\other", "optional": true } ],
                       "scan": ["/home/me/dev"] },
    { "kind": "kanban", "name": "hermes", "tab": "Hermes" },
    { "kind": "jsonfile", "name": "extra", "path": "/home/me/cards.json" }
  ]
}
```

`optional: true`: a source that is absent is left out silently; otherwise it shows as an error on the page and
the other sources still answer. `scan` includes the git checkouts below a folder that carry karr refs.
`done_limit`: how many done cards each source sends (newest first). `poll_seconds`: how often an open page reads
again (default 60, at least 15). Only an open page polls, and not while its window is hidden. A `::task` card in
a chat message reads once when it is shown, also with the page closed (cards shown together share the read).

### Tabs

With `tabs` the page has a tab bar: `All` with every card, then the tabs in this order, each with its number of
cards. The source buttons filter within the chosen tab, and the tab is remembered. Without `tabs` there is no bar.

- A card is in the tabs its source names with `tab` (a name or a list), in every kind of source. A karr hub may
  name its own `tab`, which replaces the entry's; checkouts found by `scan` get the entry's.
- A card is also in every tab whose rule matches: `tags` (a whole tag) or `title` (a part of the title), upper and
  lower case alike.
- A card with no tab is only under `All`, and in `default_tab` when that names a configured tab.
- `color` is one of `accent`, `red`, `orange`, `yellow`, `green`, `cyan`, `blue`, `purple`, `warm`, `gray` (the
  theme's colours), a theme variable `--ui-...`, or `#hex`, `rgb()`, `hsl()`.
- A mistake (an unknown tab name, a name twice, a tab called `All`, a wrong type or colour) is shown on the page;
  the cards stay.

Counts and tabs cover the cards the sources send: done cards beyond `done_limit` are in none of them.

## Develop

    make test                # pytest (needs pytest and PyYAML or ruamel.yaml); Desktop tests need node >= 24 and a Hermes checkout
    python3 man_at_arms/dashboard/plugin_api.py    # prints the sources and counts

The backend is `GET /api/plugins/man-at-arms/boards`; the page also draws a card in a chat message from
the directive `::task{id="k14" source="ops"}`. Layout and rules for agents: `.claude/skills/mara-core`.
