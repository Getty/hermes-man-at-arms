# hermes-man-at-arms

A plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent) that puts all your task boards on
one page in Hermes Desktop and the Webapp. You see the cards as columns from backlog to done, and who works
on what. The page only reads: it never changes a board.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="assets/board-light.png">
  <img src="assets/board-dark.png" alt="The man-at-arms page: a row of tabs, and below it the cards of several boards in the columns backlog, todo, in-progress, review and done">
</picture>

**Contents:** [Requirements](#requirements) · [Install](#install) · [First steps](#first-steps) ·
[Tabs](#tabs) · [Sources](#sources) · [What the page shows](#what-the-page-shows) ·
[A card in the chat](#a-card-in-the-chat) · [Status](#status) · [Development](#development)

## Requirements

- **Hermes Agent 1.0.7 or later.** The plugin needs no further Python packages.
- **git** on the `PATH` of the machine Hermes runs on, for karr boards only. The karr program is not needed.

## Install

1. Install the plugin. It lives in a subfolder of this repository, so the command names it:

   ```
   hermes plugins install Getty/hermes-man-at-arms/man_at_arms
   ```

   Hermes warns of a custom (unreviewed) source, because the plugin is not in its catalog.

2. Answer `y` to `Enable 'man-at-arms' now? [y/N]`. Hermes then offers to edit the settings; `n` keeps the
   defaults. To enable it later: `hermes plugins enable man-at-arms`.

3. Restart Hermes if it is running.

4. In Hermes Desktop or the Webapp, open **Hermes Market → Plugins → Installed** and switch **man-at-arms** on
   (in the classic view: **Capabilities → Plugins**). This is needed once, also when you enabled the plugin in
   step 2: the page has its own opt-in.

The sidebar now has the entry **Man At Arms**. To give it another name, set
[`page_title`](docs/configuration.md#top-level-keys).

To update, run `hermes plugins update man-at-arms` and restart Hermes: until then it keeps running the old code.

## First steps

Open the page. Without any configuration it shows what it finds of these two:

- **Hermes' own kanban**, the board that is active in Hermes.
- **The [karr](https://metacpan.org/dist/App-karr) board of the folder Hermes runs in**, if that is a git
  checkout with karr cards. Under Hermes Desktop this folder is your default project directory or, if none is
  set, usually your home directory.

What is not there is left out without a message, so the page may be empty at first. To choose the boards
yourself, create `man-at-arms.json` in your Hermes home (`~/.hermes`, on Windows `%LOCALAPPDATA%\hermes`):

```json
{
  "sources": [
    { "kind": "karr", "scan": ["/home/me/dev"] },
    { "kind": "kanban", "optional": true }
  ]
}
```

This shows the karr boards of all git checkouts directly below `/home/me/dev`, and Hermes' kanban;
`optional` keeps the page quiet if you have no kanban yet. The page picks up the change at its next read, or
at once with **Refresh**.

## Tabs

Tabs group the cards of many boards by what they are about:

```json
{
  "tabs": [
    { "name": "Shop", "color": "blue" },
    { "name": "Homelab", "color": "green" },
    { "name": "Writing", "color": "purple", "tags": ["blog"], "title": ["draft"] }
  ],
  "sources": [
    { "kind": "karr", "hubs": [
      { "name": "webshop", "path": "/home/me/dev/webshop", "tab": "Shop" },
      { "name": "ops", "path": "/srv/ops", "tab": "Homelab" }
    ] },
    { "kind": "kanban", "tab": ["Homelab", "Writing"] }
  ]
}
```

- The page shows `All` with every card first, then your tabs in this order, each with its number of cards.
- A board goes into the tabs its `tab` names, one or several.
- A card from any board also goes into a tab when it has one of the tab's `tags`, or one of its `title` texts
  in the title. Here a card tagged `blog` is under Writing, whichever board it comes from.
- The page remembers the tab you chose. Without `tabs` there is no tab bar.

Colours, a tab for the remaining cards and the exact rules: [Tabs](docs/configuration.md#tabs).

## Sources

| kind | Reads | Without configuration |
|---|---|---|
| `karr` | karr boards, straight from the git checkouts they live in | on, for the folder Hermes runs in |
| `kanban` | Hermes' own kanban | on |
| `jsonfile` | cards from a JSON file you or a script write | off |

List as many as you like, also several of one kind. Nothing is fetched or synced: a karr card changed on
another machine shows up after the next `karr sync` in the checkout here.

All keys, with a full example: [docs/configuration.md](docs/configuration.md).

## What the page shows

- Cards that are **blocked**, **urgent** or **waiting for review** stand out and come first in their column.
- Backlog and Done start short; **Show more** brings the next cards. Of the done cards, each board sends only the
  newest 12 ([`done_limit`](docs/configuration.md#top-level-keys)).
- With several sources, a filter narrows the page to one of them, within the chosen tab.
- A source that cannot be read shows its error; the others are not affected.
- An open page reads again every 60 seconds ([`poll_seconds`](docs/configuration.md#top-level-keys)), but not
  while its window is hidden.

## A card in the chat

A chat message with this directive shows the card in its place:

```
::task{id="k14" source="ops"}
```

`source` is the name of the board; without it, the first card with that id is taken. Hermes does not know the
directive by itself, so tell it when you want cards in its answers.

## Status

Early: 0.1.0 is the first release. The install command takes the current `main`, which can be ahead of it.

- **Linux:** developed and tested here, against Hermes v1.0.7.
- **Windows:** on Windows 11, the tests, installing, enabling and updating with Hermes v1.0.7, and reading karr
  boards were exercised. The page ran in a real Hermes Desktop v1.0.7: cards, tabs, light and dark.

## Development

```
make dev-env   # clones the pinned Hermes into .dev/, for the page's tests
make test      # tests of the Python part and of the page
```

`make test` needs pytest and PyYAML or ruamel.yaml (`make test PYTHON=...` picks the interpreter). The page's
tests also need Node 24 or later and the Hermes checkout; without them they are skipped, with a message.

To run your clone in Hermes, link its folder `man_at_arms/` to `plugins/man-at-arms` in the Hermes home and
enable it as above. The sources and their card counts, without Hermes:

```
python3 man_at_arms/dashboard/plugin_api.py
```

New kinds of sources are modules in `man_at_arms/providers/`; `jsonfile.py` is the simplest one to start from.
[Changes](Changes) holds the revision history.

## License

[Artistic License 2.0](LICENSE)
