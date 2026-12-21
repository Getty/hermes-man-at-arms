"""Backend of the man-at-arms page: one read-only route, `GET /api/plugins/man-at-arms/boards`.

Hermes imports this file as a lone module (no package, so no relative imports). It imports the plugin
folder one level up under a private name and calls `board.collect()`; all the work (providers, config)
is there and runs without Hermes or FastAPI (tests/unit). Run directly it prints the sources:
`python plugin_api.py`.
"""
from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent.parent
_NAME = "_man_at_arms_pkg"


def _package():
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    spec = importlib.util.spec_from_file_location(
        _NAME, PACKAGE_DIR / "__init__.py", submodule_search_locations=[str(PACKAGE_DIR)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
    return module


def _board():
    _package()
    return importlib.import_module(_NAME + ".board")


try:
    from fastapi import APIRouter

    router = APIRouter()

    @router.get("/boards")
    async def get_boards():
        return await asyncio.to_thread(lambda: _board().collect())
except ImportError:  # no FastAPI: the file is still importable for the CLI below
    router = None

if __name__ == "__main__":
    result = _board().collect()
    for src in result["sources"]:
        print(f"{src['name']:28} {src['kind']:8} ok={src['ok']} total={src['total']} {src['counts']} {src['error'] or ''}")
