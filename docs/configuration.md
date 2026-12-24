# Configuration

The [README](../README.md) has the short version. This page has every key and rule.

**Contents:** [Where the configuration lives](#where-the-configuration-lives) · [Full example](#full-example) ·
[Top-level keys](#top-level-keys) · [Sources](#sources) · [Tabs](#tabs) · [When the page reads](#when-the-page-reads) ·
[Mistakes in the configuration](#mistakes-in-the-configuration)

## Where the configuration lives

The plugin takes the first of these and does not merge them:

1. The file named by the environment variable `MAN_AT_ARMS_CONFIG`. Write the path in full; `~` is not
   expanded. If the file is missing, the page says so and shows the defaults.
2. `man-at-arms.json` in the Hermes home of the profile: `~/.hermes`, on Windows `%LOCALAPPDATA%\hermes`, or
   the folder in `HERMES_HOME`.
3. `plugins.entries.man-at-arms.settings` in Hermes' `config.yaml`. This is what
   `hermes plugins config man-at-arms` and the plugin's settings form in Hermes Desktop write.

An existing file with an empty object `{}` does not count, and the next place is asked.

With none of them, the sources are Hermes' kanban and the karr board of the folder Hermes runs in, as if you
had written this:

```json
{
  "sources": [
    { "kind": "karr" },
    { "kind": "kanban", "optional": true }
  ]
}
```

The configuration is read anew each time the page reads the boards, so an edited file needs no restart. A
changed environment variable does.

The same keys in `config.yaml`:

```yaml
plugins:
  enabled:
    - man-at-arms
  entries:
    man-at-arms:
      settings:
        poll_seconds: 120
        sources:
          - kind: karr
            scan: [/home/me/dev]
          - kind: kanban
```

Add to the `plugins:` block that is there; a second one makes the file unreadable.

## Full example

```json
{
  "page_title": "Workshop",
  "done_limit": 20,
  "poll_seconds": 120,
  "default_tab": "Other",
  "tabs": [
    { "name": "Shop", "color": "blue" },
    { "name": "Homelab", "color": "#7a5", "tags": ["homelab", "backup"] },
    { "name": "Writing", "color": "purple", "tags": ["blog"], "title": ["draft"] },
    { "name": "Other", "color": "gray" }
  ],
  "sources": [
    {
      "kind": "karr",
      "tab": "Homelab",
      "hubs": [
        { "name": "ops", "path": "/srv/ops" },
        { "name": "webshop", "path": "~/dev/webshop", "tab": ["Shop", "Homelab"] },
        { "path": "/home/me/dev/laptop-only", "optional": true }
      ],
      "scan": ["/home/me/dev"]
    },
    { "kind": "kanban", "name": "hermes" },
    { "kind": "jsonfile", "name": "articles", "path": "/home/me/articles.json", "tab": "Writing", "optional": true }
  ]
}
```

On Windows, double each backslash in JSON or write forward slashes:

```json
{
  "sources": [
    { "kind": "karr", "hubs": [{ "name": "webshop", "path": "C:\\dev\\webshop" }], "scan": ["C:/dev/tools"] }
  ]
}
```

## Top-level keys

| Key | Default | Meaning |
|---|---|---|
| `sources` | karr and kanban, see above | List of [sources](#sources). An empty list means the default. |
| `page_title` | `Man At Arms` | The name of the page: its entry in the sidebar and its heading. At most 40 characters. The sidebar takes a new name when the page is next opened, and keeps it. |
| `done_limit` | `12` | How many done cards each board sends, newest first. `0` sends none. |
| `poll_seconds` | `60` | Seconds until an open page reads again. At least 15 and at most 86400 (a day); values outside are moved to the limit. |
| `tabs` | none | List of [tabs](#tabs). Without it there is no tab bar. |
| `default_tab` | none | Name of the tab for cards that are in no other tab. |

## Sources

Each entry in `sources` has a `kind`. Entries of the same kind can appear several times. These keys work for
more than one kind:

| Key | Meaning |
|---|---|
| `name` | The name on the page, for `kanban` and `jsonfile`. For `karr` each hub has its own. Use each name once: the source filter and `::task` go by it. |
| `optional` | `true`: a board that is absent is left out silently. Otherwise it is shown as an error, and the other sources still answer. For `karr` it goes on the hub. |
| `tab` | The [tab](#tabs) or list of tabs its cards belong to. |

### karr

Reads the cards of [karr](https://metacpan.org/dist/App-karr) boards from the git refs `refs/karr/tasks/*` of
local checkouts. It needs `git` on the `PATH`, but not the karr program. It never fetches, syncs or writes: a
card changed on another machine shows after the next `karr sync` in that checkout.

| Key | Meaning |
|---|---|
| `hubs` | List of checkouts, each `{ "path": ..., "name": ..., "optional": ..., "tab": ... }`. Only `path` is required; `name` defaults to the folder's name. A plain path instead of the object works too. |
| `scan` | A folder or a list of folders. Every git checkout directly below one that has karr cards is included, under its folder's name. The rest, and a folder that does not exist, is skipped silently. |

- `~` at the start of a path is expanded.
- A checkout that is both in `hubs` and found by `scan` of the same entry appears once, as the hub. This does
  not work across entries.
- A hub that is not `optional` shows an error when its folder is missing, is not a git checkout or has no
  karr cards.

Without `hubs` and `scan`, the entry reads the folder Hermes runs in, plus the folders in the environment
variable `MAN_AT_ARMS_SCAN`. These are searched like `scan` and separated by `:` on Linux and `;` on Windows:

```
MAN_AT_ARMS_SCAN=/home/me/dev:/srv
```

The variable has no effect on an entry with `hubs` or `scan`.

### kanban

Reads Hermes' own kanban, opened read-only. Archived tasks are left out.

| Key | Meaning |
|---|---|
| `name` | Default `hermes`. |
| `db` | Path of a `kanban.db`. Default: the board that is active in Hermes. |

Hermes has more statuses than the page has columns:

| Status in Hermes | Column |
|---|---|
| `triage` | backlog |
| `todo`, `scheduled`, `ready`, `blocked` | todo |
| `running` | in-progress |
| `review` | review |
| `done` | done |

A task's tenant becomes its tag, so the `tags` of a tab can match it. Its numeric priority becomes a word: 10
and above `critical`, 5 to 9 `high`, 1 to 4 `medium`, below that none.

### jsonfile

Reads cards from a JSON file, the simplest way to add a source of your own.

| Key | Meaning |
|---|---|
| `path` | The file. Required; `~` is expanded. |
| `name` | Default: the file name without its ending. |

The file holds a list of cards, or an object with the list under `cards`:

```json
{
  "cards": [
    {
      "id": "a1",
      "title": "Draft: moving the backups",
      "column": "in-progress",
      "priority": "high",
      "tags": ["blog"],
      "assignee": "robin",
      "claimedAt": "2026-01-15T09:30:00Z",
      "updated": "2026-01-15T10:00:00Z",
      "body": "Outline is done, two sections to go."
    },
    { "id": "a2", "title": "Pick a photo", "column": "todo", "blocked": "waiting for the camera" }
  ]
}
```

| Key | Meaning |
|---|---|
| `id`, `column` | Required. A card without them is skipped, and the page says how many were. |
| `title` | Shown as `(no title)` when missing. |
| `column` | `backlog`, `todo`, `in-progress`, `review` or `done`. Any other name gets a column of its own after these; `archived` is not shown. |
| `priority` | `critical`, `urgent`, `high`, `medium`, `normal` or `low`, or a number as for `kanban`. Decides the order within a column; `critical` and `urgent` stand out as urgent. |
| `tags` | A list, or a text with commas. |
| `assignee` | Who works on the card. |
| `blocked` | The reason, as a text. |
| `created`, `updated`, `claimedAt` | Times, as ISO 8601 text or in seconds since 1970. |
| `status` | The original status, if it differs from the column. |
| `body` | The description, plain text. The page gets the first 2000 characters, as from every source. |

## Tabs

Each entry in `tabs` has these keys; only `name` is required:

| Key | Meaning |
|---|---|
| `name` | The name on the page. Each name once; `All` is taken. |
| `color` | See [Colours](#colours). |
| `tags` | List of tags. A card with one of them is in the tab. The whole tag has to match. |
| `title` | List of texts. A card with one of them anywhere in its title is in the tab. |

The page shows `All` with every card first, then the tabs in the configured order, each with its number of
cards. The source filter works within the chosen tab, and the page remembers the tab.

Which tabs a card is in:

- The tabs named by `tab` on its source, a name or a list. This works for every kind.
- For `karr`, a hub's own `tab` replaces the one of the entry. Hubs without one, and checkouts found by
  `scan`, get the entry's.
- In addition, every tab whose `tags` or `title` match, whatever the source.
- If that gives none, the `default_tab`. Without a `default_tab` the card is only under `All`.

Upper and lower case make no difference, neither in tab names nor in `tags` and `title`.

The numbers count the cards the sources send. Done cards beyond `done_limit` are in no tab, not even `All`.

### Colours

`color` takes one of these forms:

- A name from the theme, which follows light and dark: `accent`, `red`, `orange`, `yellow`, `green`, `cyan`,
  `blue`, `purple`, `warm`, `gray`.
- A variable of the Hermes theme: `--ui-...`.
- A fixed colour: `#7a5` or `#77aa55` (also with alpha), `rgb(...)`, `rgba(...)`, `hsl(...)`, `hsla(...)`.

## When the page reads

- An open page reads when you open it, on **Refresh**, and then `poll_seconds` after the last answer.
- It does not read again while its window is hidden, and nothing is read while the page is closed.
- A `::task` card in a chat message reads once when it is shown, also with the page closed. Cards shown
  together share one read, and an answer up to 15 seconds old is used again.
- A karr checkout whose cards did not change normally starts no git process, a changed one starts one.

## Mistakes in the configuration

A mistake never hides the page. It is shown there, and what is still usable applies:

- A file that is not valid JSON: the defaults apply.
- A source without `kind` is dropped. An unknown `kind` is shown as an error of that source.
- An unknown tab name, a tab configured twice or called `All`, a wrong type or an unknown colour: only that
  part is ignored, the cards stay.
- A `poll_seconds` that is not a number: the default applies.

A `done_limit` that is not a number is the exception: the default applies without a message.
