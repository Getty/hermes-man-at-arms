"""man-at-arms: the agent half has nothing to register.

The plugin is a page (``desktop/plugin.js``) and its read-only backend
(``dashboard/plugin_api.py``); Hermes still wants a package with ``register``.
"""

from __future__ import annotations


def register(ctx) -> None:
    return None
