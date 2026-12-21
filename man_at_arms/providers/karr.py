"""karr: the boards of local git checkouts, read straight from the object store.

A karr card is the commit `refs/karr/tasks/<n>/data`, whose tree holds one file `data`: YAML front matter
(id, status, priority, tags, claimed_by, ...) plus a text body. Read with `git for-each-ref` and one
`git cat-file --batch` per checkout; nothing is fetched, synced or written (a card moved on another
machine shows after the next `karr sync` here). No karr program, no Perl.

Entry: `{kind: karr, hubs: [{name, path, optional}], scan: [folder, ...]}`. `scan` lists the git children
of a folder that carry karr refs. Without hubs and scan the entry reads the current working directory's
checkout, plus the folders in the environment variable MAN_AT_ARMS_SCAN (os.pathsep separated).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from .. import model
from . import Context, Provider, Result, register

CARD_REF = re.compile(r"refs/karr/tasks/(\d+)/data")
GIT_TIMEOUT_S = 20
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no flashing console on Windows


def _git(repo: Path, args: list[str], stdin: bytes | None = None) -> bytes:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True,
                          timeout=GIT_TIMEOUT_S, creationflags=NO_WINDOW, env=env)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace").strip() or f"git exited {proc.returncode}")
    return proc.stdout


def _read_blobs(repo: Path, specs: list[str]) -> dict[str, bytes]:
    """`git cat-file --batch` for `<rev>:<path>` specs; a spec git cannot resolve is left out."""
    out = _git(repo, ["cat-file", "--batch"], ("\n".join(specs) + "\n").encode())
    blobs: dict[str, bytes] = {}
    pos = 0
    for spec in specs:
        nl = out.index(b"\n", pos)
        parts = out[pos:nl].decode("utf-8", "replace").split()
        pos = nl + 1
        if len(parts) == 3 and parts[1] == "blob":
            size = int(parts[2])
            blobs[spec] = out[pos:pos + size]
            pos += size + 1  # the blob and the newline after it
    return blobs


_yaml = None


def _load_yaml(src: str) -> Any:
    global _yaml
    if _yaml is None:
        try:
            from ruamel.yaml import YAML  # a Hermes core dependency

            loader = YAML(typ="safe", pure=True)
            _yaml = loader.load
        except ImportError:
            import yaml  # PyYAML, when ruamel is not there

            _yaml = yaml.safe_load
    return _yaml(src)


def front_matter(raw: bytes) -> tuple[dict[str, Any], str]:
    text = raw.decode("utf-8", "replace").lstrip("\ufeff").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise ValueError("no front matter")
    close = re.search(r"^---[ \t]*$", text[4:], re.M)
    if close is None:
        raise ValueError("front matter not closed")
    meta = _load_yaml(text[4:4 + close.start()]) or {}
    if not isinstance(meta, dict):
        raise ValueError("front matter is not a mapping")
    return meta, text[4 + close.end():].strip()


def _card(hub: str, number: str, meta: dict[str, Any], body: str) -> dict[str, Any]:
    status = model.text(meta.get("status"))
    return model.card(
        source=hub, kind="karr", id="k" + model.text(meta.get("id", number)), title=meta.get("title"),
        column=status, priority=meta.get("priority"), tags=model.tags(meta.get("tags")),
        assignee=meta.get("claimed_by") or meta.get("assignee"), blocked=meta.get("blocked") or None,
        created=meta.get("created"), updated=meta.get("updated"), claimed_at=meta.get("claimed_at"), body=body)


def read_repo(hub: str, path: str) -> tuple[list[dict[str, Any]], int] | None:
    """The cards of one checkout and the number of unreadable ones; None when it has no karr cards."""
    repo = Path(path)
    refs = _git(repo, ["for-each-ref", "--format=%(refname)", "refs/karr/tasks/"]).decode().split()
    refs = [r for r in refs if CARD_REF.fullmatch(r)]
    if not refs:
        return None
    specs = [f"{r}:data" for r in refs]
    blobs = _read_blobs(repo, specs)
    cards: list[dict[str, Any]] = []
    bad = 0
    for ref, spec in zip(refs, specs):
        try:
            meta, body = front_matter(blobs[spec])
            cards.append(_card(hub, CARD_REF.fullmatch(ref).group(1), meta, body))
        except Exception:
            bad += 1
    return cards, bad


def hub_list(entry: dict[str, Any]) -> list[dict[str, Any]]:
    hubs: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(name: str, path: str, **extra: Any) -> None:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            hubs.append({"name": name, "path": path, **extra})

    hub_entries = list(entry.get("hubs") or [])
    scan = list(entry.get("scan") or [])
    if not hub_entries and not scan:  # the default: where Hermes runs, plus the environment's folders
        hub_entries = [{"path": os.getcwd(), "optional": True}]
        scan = [p for p in os.environ.get("MAN_AT_ARMS_SCAN", "").split(os.pathsep) if p]
    for hub in hub_entries:
        path = str(hub["path"])
        add(str(hub.get("name") or Path(path).name), path, optional=bool(hub.get("optional")))
    for root in scan:
        try:
            children = sorted(Path(root).iterdir())
        except OSError:
            continue
        for child in children:
            if (child / ".git").exists():
                add(child.name, str(child), optional=True)
    return hubs


class KarrProvider(Provider):
    kind = "karr"

    def read(self, entry: dict[str, Any], ctx: Context) -> list[Result]:
        results: list[Result] = []
        for hub in hub_list(entry):
            name, path, optional = hub["name"], hub["path"], hub.get("optional")
            try:
                if not Path(path).is_dir():
                    if optional:
                        continue
                    raise FileNotFoundError(f"{path} not found")
                found = read_repo(name, path)
                if found is None:
                    if optional:
                        continue
                    raise RuntimeError("no refs/karr/tasks in this checkout")
                cards, bad = found
                results.append(Result(name, self.kind, cards, f"{bad} card(s) could not be read" if bad else None, path))
            except Exception as exc:
                if optional and "not a git repository" in str(exc):
                    continue
                results.append(Result(name, self.kind, [], model.text(exc) or exc.__class__.__name__, path))
        return results


register(KarrProvider())
