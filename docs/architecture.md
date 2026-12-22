# man-at-arms: Aufbau

- Karte k40 im Hub agent-developer; Vorlage war der Prototyp `aufgaben` (hubs.json, ein Modul).
- Neu gegenüber dem Prototyp: Provider-Schnittstelle (`providers/__init__.py`: `kind`, `read(entry, ctx) -> [Result]`),
  Registry, Config (`config.py`), Zusammenbau (`board.py`), `plugin_api.py` nur noch dünner Router.
- Config-Reihenfolge: `MAN_AT_ARMS_CONFIG` > `<HERMES_HOME>/man-at-arms.json` > Hermes-`config.yaml`
  (`plugins.entries.man-at-arms.settings`) > Defaults (karr + kanban, beide optional).
- Offen: weitere Provider (GitHub/Forgejo-Issues), ein Config-Schlüssel `providers: [modul]` für fremde
  Provider, Installationsweg der Desktop-Hälfte auf echtem Hermes Desktop/Windows prüfen, Schreiben (Karte bewegen) bewusst nicht.
- Tabs (`tabs.py`): Zuordnung allein in der Assembly (`board.py`). Ein Provider reicht nur den Untereintrag, aus dem
  ein Board stammt (`Result.entry`, bei karr der Hub), durch; `tab` liest er nicht. Karten mit Tabs sind Kopien, der
  Cache bleibt unverändert.
- git sparsam (`gitrefs.py`): die Karten-Refs kommen aus den Dateien (lose vor `packed-refs`, `.git`-Datei,
  `commondir`, bare). Unveränderter Hub: kein git-Prozess; geänderter: ein `cat-file --batch`. Alles Unerwartete
  (reftable, symbolischer oder kaputter Ref, fremdes Layout) geht an `git for-each-ref`.
- Die Seite liest über einen gemeinsamen Leser: ein laufender Abruf wird geteilt, die `::task`-Direktiven eines
  Transcripts nehmen eine bis 15 s alte Antwort.
