"""The card every provider produces and the helpers they share. Standard library only."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

COLUMNS = ["backlog", "todo", "in-progress", "review", "done"]
BODY_LIMIT = 2000
PRIORITY_RANK = {"critical": 0, "urgent": 0, "high": 1, "medium": 2, "normal": 2, "low": 3}
HIDDEN_COLUMNS = {"archived"}  # counted, never shown


def iso(value: Any) -> str | None:
    """A timestamp (datetime, epoch seconds or text) as `2026-12-21T03:09:50Z`, or None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value)


def text(value: Any) -> str:
    return " ".join(str(value).split()) if value is not None else ""


def tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [text(t) for t in value if text(t)]
    return [t.strip() for t in str(value).split(",") if t.strip()]


def priority_name(value: Any) -> str:
    """Hermes' kanban priority is an integer (higher first); karr's is a word. Integers become words."""
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().lstrip("-").isdigit()):
        n = int(value)
        return "critical" if n >= 10 else "high" if n >= 5 else "medium" if n >= 1 else ""
    return text(value)


def card(*, source: str, kind: str, id: str, title: str, column: str, status: str | None = None,
         priority: str = "", tags: list[str] | None = None, assignee: str | None = None,
         blocked: str | None = None, created: Any = None, updated: Any = None, claimed_at: Any = None,
         body: str = "") -> dict[str, Any]:
    """One card in the shape the page reads."""
    return {
        "source": source, "kind": kind, "id": text(id), "title": text(title) or "(no title)",
        "column": text(column), "status": text(status if status is not None else column),
        "priority": priority_name(priority), "tags": tags or [], "assignee": text(assignee) or None,
        "blocked": text(blocked) or None, "created": iso(created), "updated": iso(updated),
        "claimedAt": iso(claimed_at), "body": (body or "")[:BODY_LIMIT],
    }
