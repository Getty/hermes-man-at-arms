# man-at-arms: Aufbau

- Aufbau: Provider-Schnittstelle (`providers/__init__.py`: `kind`, `read(entry, ctx) -> [Result]`),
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
- Seite (`desktop/plugin.js`): Hermes' Tailwind-Build sieht die Datei nicht, deshalb bringt sie ein kleines Stylesheet mit
  (`CSS`, Klassen `maa-…`, nur Theme-Variablen); sonst SDK-Bausteine. Einzige Farbe von außen ist die Tab-Farbe aus der
  Config, als Punkt. Die Breite der Seite selbst (Container-Query) entscheidet: Spalten nebeneinander, sonst untereinander
  mit Kacheln im Raster.
- Reihenfolge in einer Spalte (nur Anzeige, die Antwort des Backends bleibt): blockiert, dringend, wartet auf Review, Rest.
  Als wartend gilt jede Karte der Spalte `review`, auch mit Claim: Der Claim sagt nicht, ob schon jemand prüft.
- `data-page-surface` am Wurzelelement holt Hermes' eigene Seitengrößen für Überschrift und Bedienelemente. Das ist kein
  dokumentierter Plugin-Vertrag: bei einem neuen Hermes-Stand prüfen.
- Tab-Leiste aus eigenen Knöpfen statt SDK `Tabs`: `TabsList` hat eine feste Höhe für eine Zeile, viele Tabs müssen aber
  umbrechen können. Rollen und Tasten folgen dem WAI-ARIA-Muster.
