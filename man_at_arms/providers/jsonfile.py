"""jsonfile: cards from a JSON file, the simplest way to add a source (and the model for new providers).

Entry: `{kind: jsonfile, name: ..., path: <file>}`. The file is a list of cards, or `{"cards": [...]}`. A
card needs `id`, `title`, `column` (backlog, todo, in-progress, review, done or any name); `priority`,
`tags`, `assignee`, `blocked`, `created`, `updated`, `claimedAt`, `body` are optional.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import model
from . import Context, Provider, Result, register


class JsonFileProvider(Provider):
    kind = "jsonfile"

    def read(self, entry: dict[str, Any], ctx: Context) -> list[Result]:
        if not entry.get("path"):
            raise ValueError("a jsonfile source needs a `path`")
        path = Path(str(entry["path"])).expanduser()
        name = str(entry.get("name") or path.stem)
        if not path.is_file():
            if entry.get("optional"):
                return []
            raise FileNotFoundError(f"{path} not found")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        items = data.get("cards") if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("expected a list of cards or {\"cards\": [...]}")
        cards, bad = [], 0
        for item in items:
            try:
                cards.append(model.card(
                    source=name, kind=self.kind, id=item["id"], title=item.get("title"), column=item["column"],
                    status=item.get("status"), priority=item.get("priority") or "", tags=model.tags(item.get("tags")),
                    assignee=item.get("assignee"), blocked=item.get("blocked"), created=item.get("created"),
                    updated=item.get("updated"), claimed_at=item.get("claimedAt"), body=item.get("body") or ""))
            except Exception:
                bad += 1
        return [Result(name, self.kind, cards, f"{bad} card(s) could not be read" if bad else None, str(path))]


register(JsonFileProvider())
