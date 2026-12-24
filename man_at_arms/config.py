"""Where the sources come from.

Order: the file named by MAN_AT_ARMS_CONFIG, else `<HERMES_HOME>/man-at-arms.json`, else Hermes' own
`plugins.entries.man-at-arms.settings` (plugin.yaml `config_schema`), else the defaults. Keys: `sources`
(list of entries, each with `kind`), `done_limit`, `poll_seconds`, `page_title`, `tabs` and `default_tab` (tabs.py). No sources: the default entries `karr` and `kanban`
(karr is dropped silently when no karr refs are found; kanban when there is no kanban.db).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

from . import tabs

PLUGIN_ID = "man-at-arms"
DEFAULT_SOURCES: list[dict[str, Any]] = [
    {"kind": "karr", "optional": True},
    {"kind": "kanban", "optional": True},
]
DEFAULT_PAGE_TITLE = "Man At Arms"
MAX_PAGE_TITLE = 40  # it stands in the sidebar
DEFAULT_DONE_LIMIT = 12
DEFAULT_POLL_SECONDS = 60
MIN_POLL_SECONDS = 15
MAX_POLL_SECONDS = 86400  # a browser timer overflows after about 24 days and then fires at once


def hermes_home() -> Path:
    try:
        from hermes_constants import get_hermes_home  # Windows: %LOCALAPPDATA%\\hermes, profiles

        return Path(get_hermes_home())
    except Exception:
        home = os.environ.get("HERMES_HOME")
        return Path(home) if home else Path.home() / ".hermes"


def _from_hermes() -> dict[str, Any]:
    try:
        from hermes_cli.config import load_config_readonly

        cfg = load_config_readonly()
        return dict(((cfg.get("plugins") or {}).get("entries") or {}).get(PLUGIN_ID, {}).get("settings") or {})
    except Exception:
        return {}


def _poll_seconds(value: Any, errors: list[str]) -> int:
    if value is None:
        return DEFAULT_POLL_SECONDS
    if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
        errors.append(f"`poll_seconds` must be a number: {value!r}")
        return DEFAULT_POLL_SECONDS
    return int(min(max(value, MIN_POLL_SECONDS), MAX_POLL_SECONDS))


def _page_title(value: Any, errors: list[str]) -> str:
    if value is not None and not isinstance(value, str):
        errors.append(f"`page_title` must be a text: {value!r}")
        return DEFAULT_PAGE_TITLE
    title = " ".join((value or "").split())  # empty: what the Desktop settings form saves for an emptied string
    if len(title) > MAX_PAGE_TITLE:
        errors.append(f"`page_title` is longer than {MAX_PAGE_TITLE} characters: {title!r}")
        title = title[:MAX_PAGE_TITLE].rstrip()
    return title or DEFAULT_PAGE_TITLE


def load() -> tuple[dict[str, Any], str | None]:
    """(config with every key filled in, error text of what is wrong in it or None)."""
    explicit = os.environ.get("MAN_AT_ARMS_CONFIG")
    file = Path(explicit) if explicit else hermes_home() / "man-at-arms.json"
    raw: dict[str, Any] = {}
    error = None
    if file.is_file():
        try:
            raw = json.loads(file.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                raise ValueError("expected an object")
        except Exception as exc:  # a broken file must not hide the page
            raw, error = {}, f"{file.name}: {exc}"
    elif explicit:
        error = f"{file}: not found"
    if not raw and error is None:
        raw = _from_hermes()
    if not isinstance(raw, dict):
        raw = {}
    sources = raw.get("sources")
    if sources is not None and not isinstance(sources, list):
        error = error or "`sources` must be a list of entries"
        sources = None
    if not sources:
        sources = DEFAULT_SOURCES
    bad = [s for s in sources if not isinstance(s, dict) or not s.get("kind")]
    if bad:
        error = error or f"every source needs a `kind`: {bad[0]!r}"
        sources = [s for s in sources if s not in bad] or DEFAULT_SOURCES
    try:
        done_limit = int(raw.get("done_limit", DEFAULT_DONE_LIMIT))
    except (TypeError, ValueError, OverflowError):  # OverflowError: 1e999 is read as infinity
        done_limit = DEFAULT_DONE_LIMIT
    errors = [error] if error else []
    poll_seconds = _poll_seconds(raw.get("poll_seconds"), errors)
    page_title = _page_title(raw.get("page_title"), errors)
    tab_list = tabs.parse(raw.get("tabs"), errors)
    default = raw.get("default_tab")
    if default == "":  # what the Desktop settings form saves for a string left empty
        default = None
    if default is not None and not isinstance(default, str):
        errors.append(f"`default_tab` must be a tab name: {default!r}")
        default = None
    default_tab = next(iter(tabs.resolve(default, tab_list, "`default_tab`", errors)), None)
    tabs.check_sources(sources, tab_list, errors)
    cfg = {"sources": sources, "done_limit": done_limit, "poll_seconds": poll_seconds,
           "page_title": page_title, "tabs": tab_list, "default_tab": default_tab}
    return cfg, "; ".join(dict.fromkeys(errors)) or None
