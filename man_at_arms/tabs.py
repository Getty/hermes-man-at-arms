"""Tabs: the page's groups of cards. Parsed from the config and assigned here, for every provider alike.

Config: `tabs: [{name, color, tags, title}]`, `default_tab`, and `tab` (a name or a list) on a source entry or on
one of its sub-entries (a karr hub), which then replaces the entry's. A card is in the tabs of its source and in
every tab whose rule matches (`tags`: a whole tag, `title`: a part of the title; neither minds case). The page
adds the tab `All` itself. Names are compared without case. Mistakes are collected as texts, never raised.
"""
from __future__ import annotations

import re
from typing import Any

ALL = "All"
NAMED_COLORS = {name: f"--ui-{name}" for name in
                ("accent", "red", "orange", "yellow", "green", "cyan", "blue", "purple", "warm")}
NAMED_COLORS["gray"] = "--ui-text-tertiary"
_VARIABLE = re.compile(r"--ui-[a-z0-9]+(?:-[a-z0-9]+)*")
_HEX = re.compile(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
_PART = rf"{_NUMBER}%?"
_REST = rf"(?:(?: *, *{_PART}){{2,3}}|(?: +{_PART}){{2}}(?: */ *{_PART})?) *\)"
# only a hue, the first value of hsl, is an angle
_FUNCTION = re.compile(rf"(?:rgba?\( *{_PART}|hsla?\( *{_NUMBER}(?:deg)?){_REST}", re.ASCII)


def css_color(value: Any) -> str | None:
    """The CSS colour for a configured `color`, None when it is none of the accepted forms."""
    if not isinstance(value, str):
        return None
    if value in NAMED_COLORS:
        return f"var({NAMED_COLORS[value]})"
    if _VARIABLE.fullmatch(value):
        return f"var({value})"
    return value if _HEX.fullmatch(value) or _FUNCTION.fullmatch(value) else None


def _rule(tab: dict[str, Any], key: str, errors: list[str]) -> list[str]:
    value = tab.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        errors.append(f"tab {tab['name']!r}: `{key}` must be a list of texts")
        return []
    return [v.strip().casefold() for v in value]


def parse(value: Any, errors: list[str]) -> list[dict[str, Any]]:
    """The usable tabs of the `tabs` key; what is wrong goes to `errors`, the rest stays."""
    if value is None:
        return []
    if not isinstance(value, list):
        errors.append("`tabs` must be a list of tabs")
        return []
    tabs: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            errors.append(f"a tab must be an object with a `name`: {item!r}")
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"a tab needs a text as `name`: {item!r}")
            continue
        name = name.strip()
        if name.casefold() == ALL.casefold():
            errors.append(f"a tab cannot be called {ALL!r}: the page has that one already")
            continue
        if any(t["name"].casefold() == name.casefold() for t in tabs):
            errors.append(f"tab {name!r} is configured twice")
            continue
        item = {**item, "name": name}
        color = css_color(item.get("color"))
        if item.get("color") is not None and color is None:
            errors.append(f"tab {name!r}: unknown `color` {item['color']!r} (a name of {', '.join(NAMED_COLORS)}, "
                          "a --ui- variable, #hex, rgb() or hsl())")
        tabs.append({"name": name, "color": color, "tags": _rule(item, "tags", errors),
                     "title": _rule(item, "title", errors)})
    return tabs


def resolve(value: Any, tabs: list[dict[str, Any]], where: str, errors: list[str]) -> list[str]:
    """The configured tab names a `tab` / `default_tab` value stands for."""
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    known = {t["name"].casefold(): t["name"] for t in tabs}
    found: list[str] = []
    for item in items:
        if not isinstance(item, str):
            errors.append(f"{where} must be a tab name or a list of names: {value!r}")
        elif item.strip().casefold() in known:
            found.append(known[item.strip().casefold()])
        else:
            errors.append(f"{where} names the unknown tab {item!r}")
    return found


def check_sources(sources: list[dict[str, Any]], tabs: list[dict[str, Any]], errors: list[str]) -> None:
    """Every `tab` of an entry and of the objects in its lists (hubs), whether that board is there or not."""
    for entry in sources:
        subs = [s for v in entry.values() if isinstance(v, list) for s in v if isinstance(s, dict)]
        for part in [entry, *subs]:
            resolve(part.get("tab"), tabs, f"`tab` of a {entry.get('kind')} source", errors)


def of_card(card: dict[str, Any], source_tabs: list[str], tabs: list[dict[str, Any]],
            default: str | None) -> list[str]:
    """The card's tabs, in config order; `default` only for a card that would have none."""
    title = card["title"].casefold()
    tags = {t.casefold() for t in card["tags"]}
    names = [t["name"] for t in tabs
             if t["name"] in source_tabs or tags.intersection(t["tags"]) or any(p in title for p in t["title"])]
    return names or ([default] if default else [])
