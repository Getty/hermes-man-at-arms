"""Board providers: one class per kind of source, found by the `kind` of a source's config entry.

A provider has `kind` and `read(entry, ctx) -> list[Result]`: one Result per board the entry stands for
(a karr entry with several hubs gives one per hub). A Result's `cards` are model cards; its `entry` is the
sub-entry the board came from (a hub), which the assembly reads for `tab` (tabs are never the provider's job). A provider that
cannot read raises; the assembly reports that as the entry's `error` and the other sources still answer.
Further kinds are added with `register(cls)` (a later config key `providers: [module, ...]` can import
such a module; not built yet).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar


@dataclass
class Result:
    name: str
    kind: str
    cards: list[dict[str, Any]]
    error: str | None = None  # partial failure: the cards are still shown
    path: str | None = None
    entry: dict[str, Any] | None = None


@dataclass
class Context:
    """What a provider may need from the host: its env stays out of the providers' signatures."""
    hermes_home: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class Provider:
    kind: ClassVar[str] = ""

    def read(self, entry: dict[str, Any], ctx: Context) -> list[Result]:  # pragma: no cover - interface
        """An optional board that is absent is left out of the list, not reported."""
        raise NotImplementedError


REGISTRY: dict[str, Provider] = {}


def register(provider: Provider) -> Provider:
    REGISTRY[provider.kind] = provider
    return provider
