"""Where the sources come from.

Order: the file named by MAN_AT_ARMS_CONFIG, else `<HERMES_HOME>/man-at-arms.json`, else Hermes' own
`plugins.entries.man-at-arms.settings` (plugin.yaml `config_schema`), else the defaults. Keys: `sources`
(list of entries, each with `kind`), `done_limit`. No sources: the default entries `karr` and `kanban`
(karr is dropped silently when no karr refs are found; kanban when there is no kanban.db).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PLUGIN_ID = "man-at-arms"
DEFAULT_SOURCES: list[dict[str, Any]] = [
    {"kind": "karr", "optional": True},
    {"kind": "kanban", "optional": True},
]
DEFAULT_DONE_LIMIT = 12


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


def load() -> tuple[dict[str, Any], str | None]:
    """(config with `sources` and `done_limit`, error text of a broken config file or None)."""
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
    except (TypeError, ValueError):
        done_limit = DEFAULT_DONE_LIMIT
    return {"sources": sources, "done_limit": done_limit}, error
