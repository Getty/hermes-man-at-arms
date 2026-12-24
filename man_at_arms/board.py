"""Assembly: run the configured sources, trim, order. `collect()` is what `GET /boards` answers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from . import config, model, tabs
from .providers import REGISTRY, Context, Result
from .providers import jsonfile, kanban, karr  # noqa: F401  (register the built-in kinds)


def _trim(cards: list[dict[str, Any]], done_limit: int) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Counts per column of every card, then only the newest `done_limit` done ones and no archived ones."""
    counts: dict[str, int] = {}
    for card in cards:
        counts[card["column"]] = counts.get(card["column"], 0) + 1
    shown = [c for c in cards if c["column"] not in model.HIDDEN_COLUMNS and c["column"] != "done"]
    done = sorted((c for c in cards if c["column"] == "done"), key=lambda c: c["updated"] or "", reverse=True)
    return shown + done[:max(0, done_limit)], counts


def _run(entry: Any, ctx: Context) -> list[Result]:
    kind = entry.get("kind") if isinstance(entry, dict) else None
    try:
        provider = REGISTRY.get(kind)
        if provider is None:
            raise ValueError(f"unknown source kind {kind!r} (known: {', '.join(sorted(REGISTRY))})")
        return provider.read(entry, ctx)
    except Exception as exc:
        name = str((entry.get("name") if isinstance(entry, dict) else None) or kind or "source")
        return [Result(name, str(kind or "config"), [], model.text(exc) or exc.__class__.__name__)]


def _encodable(value: Any) -> Any:
    """A copy of the answer that UTF-8 can carry: a lone surrogate (JSON's "\\ud83d") becomes U+FFFD.
    A copy, because a provider may hand out the same card objects again (cache)."""
    if isinstance(value, str):
        try:
            value.encode("utf-8")
            return value
        except UnicodeEncodeError:  # by way of UTF-16, which joins the two halves of a whole pair
            return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if isinstance(value, dict):
        return {_encodable(k): _encodable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_encodable(v) for v in value]
    return value


def collect(ctx: Context | None = None) -> dict[str, Any]:
    ctx = ctx or Context()
    cfg, config_error = config.load()
    with ThreadPoolExecutor(max_workers=4) as pool:
        groups = list(pool.map(lambda e: _run(e, ctx), cfg["sources"]))
    tab_list = cfg["tabs"]
    sources: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    if config_error:
        sources.append({"name": "config", "kind": "config", "ok": False, "error": config_error,
                        "counts": {}, "total": 0})
    for entry, res in ((e, r) for e, group in zip(cfg["sources"], groups) for r in group):
        failed = not res.cards and res.error is not None
        shown, counts = _trim(res.cards, cfg["done_limit"])
        if tab_list:  # copies: a provider may hand out the same card objects again (cache)
            value = (res.entry or {}).get("tab")
            source_tabs = tabs.resolve(entry.get("tab") if value is None else value, tab_list, "tab", [])
            shown = [{**c, "tabs": tabs.of_card(c, source_tabs, tab_list, cfg["default_tab"])} for c in shown]
        cards += shown
        src = {"name": res.name, "kind": res.kind, "ok": not failed, "error": res.error, "counts": counts,
               "total": len(res.cards)}
        if res.path:
            src["path"] = res.path
        sources.append(src)
    # per column: highest priority first, within it the most recently touched
    cards.sort(key=lambda c: c["updated"] or "", reverse=True)
    cards.sort(key=lambda c: model.PRIORITY_RANK.get(c["priority"].lower(), 4))
    extra = sorted({c["column"] for c in cards} - set(model.COLUMNS))
    answer = {"generatedAt": model.iso(datetime.now(timezone.utc)), "columns": model.COLUMNS + extra,
              "sources": sources, "cards": cards, "pollSeconds": cfg["poll_seconds"],
              "title": cfg["page_title"],
              "tabs": [{"name": t["name"], "color": t["color"]} for t in tab_list]}
    return _encodable(answer)
