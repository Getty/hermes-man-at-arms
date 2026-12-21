"""Hermes' own kanban (`kanban.db`), opened with `mode=ro`.

Entry: `{kind: kanban, name: hermes, db: <path>}`; `db` is optional: the context's Hermes home, else Hermes' own
path (`hermes_cli`), else `$HERMES_HOME/kanban.db`, else `~/.hermes/kanban.db`.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

from .. import model
from . import Context, Provider, Result, register

# Hermes kanban status -> page column; anything else keeps its own name.
COLUMN = {"triage": "backlog", "todo": "todo", "scheduled": "todo", "ready": "todo", "blocked": "todo",
          "running": "in-progress", "review": "review", "done": "done"}


def db_path(entry: dict[str, Any], ctx: Context) -> Path:
    if entry.get("db"):
        return Path(str(entry["db"])).expanduser()
    if ctx.hermes_home:
        return Path(ctx.hermes_home) / "kanban.db"
    try:
        from hermes_cli.kanban_db import kanban_db_path

        return Path(kanban_db_path())
    except Exception:
        home = os.environ.get("HERMES_HOME")
        return (Path(home) if home else Path.home() / ".hermes") / "kanban.db"


class KanbanProvider(Provider):
    kind = "kanban"

    def read(self, entry: dict[str, Any], ctx: Context) -> list[Result]:
        name = str(entry.get("name") or "hermes")
        db = db_path(entry, ctx)
        if not db.is_file():
            if entry.get("optional"):
                return []
            raise FileNotFoundError(f"{db} not found")
        conn = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT id, title, body, assignee, status, priority, tenant, claim_lock, created_at, started_at, "
                "completed_at, last_failure_error FROM tasks WHERE status != 'archived'").fetchall()
        finally:
            conn.close()
        cards = []
        for row in rows:
            stamps = [t for t in (row["created_at"], row["started_at"], row["completed_at"]) if t]
            status = model.text(row["status"])
            cards.append(model.card(
                source=name, kind=self.kind, id=row["id"], title=row["title"], column=COLUMN.get(status, status),
                status=status, priority=row["priority"] or "", tags=[model.text(row["tenant"])] if row["tenant"] else [],
                assignee=row["assignee"] or row["claim_lock"],
                blocked=(model.text(row["last_failure_error"]) or "blocked") if status == "blocked" else None,
                created=row["created_at"], updated=max(stamps) if stamps else None,
                claimed_at=row["started_at"] if status == "running" else None, body=row["body"] or ""))
        return [Result(name, self.kind, cards, None, str(db))]


register(KanbanProvider())
