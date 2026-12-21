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
  "sources": [
    { "kind": "karr", "hubs": [ { "name": "ops", "path": "/srv/ops" },
                                { "path": "C:\\dev\\other", "optional": true } ],
                       "scan": ["/home/me/dev"] },
    { "kind": "kanban", "name": "hermes" },
    { "kind": "jsonfile", "name": "extra", "path": "/home/me/cards.json" }
  ]
}
```

`optional: true`: a source that is absent is left out silently; otherwise it shows as an error on the page and
the other sources still answer. `scan` includes the git checkouts below a folder that carry karr refs.
`done_limit`: how many done cards each source sends (newest first).

## Develop

    make test                # pytest (needs pytest and PyYAML or ruamel.yaml); Desktop tests need node >= 24 and a Hermes checkout
    python3 man_at_arms/dashboard/plugin_api.py    # prints the sources and counts

The backend is `GET /api/plugins/man-at-arms/boards`; the page also draws a card in a chat message from
the directive `::task{id="k14" source="ops"}`. Layout and rules for agents: `.claude/skills/mara-core`.
