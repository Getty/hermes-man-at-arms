# man-at-arms: Aufbau

- Karte k40 im Hub agent-developer; Vorlage war der Prototyp `aufgaben` (hubs.json, ein Modul).
- Neu gegenüber dem Prototyp: Provider-Schnittstelle (`providers/__init__.py`: `kind`, `read(entry, ctx) -> [Result]`),
  Registry, Config (`config.py`), Zusammenbau (`board.py`), `plugin_api.py` nur noch dünner Router.
- Config-Reihenfolge: `MAN_AT_ARMS_CONFIG` > `<HERMES_HOME>/man-at-arms.json` > Hermes-`config.yaml`
  (`plugins.entries.man-at-arms.settings`) > Defaults (karr + kanban, beide optional).
- Offen: weitere Provider (GitHub/Forgejo-Issues), ein Config-Schlüssel `providers: [modul]` für fremde
  Provider, Installationsweg der Desktop-Hälfte auf echtem Hermes Desktop/Windows prüfen, Schreiben (Karte bewegen) bewusst nicht.
