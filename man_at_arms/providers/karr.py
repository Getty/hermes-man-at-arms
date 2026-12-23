"""karr: the boards of local git checkouts, read straight from the object store.

A karr card is the commit `refs/karr/tasks/<n>/data`, whose tree holds one file `data`: YAML front matter
(id, status, priority, tags, claimed_by, ...) plus a text body. The refs are read from the files (gitrefs.py),
so an unchanged checkout starts no git process and a changed one exactly one, `git cat-file --batch`; `git
for-each-ref` only where the files cannot be trusted. Nothing is fetched, synced or written (a card moved on
another machine shows after the next `karr sync` here). No karr program, no Perl.

Entry: `{kind: karr, hubs: [{name, path, optional}], scan: [folder, ...]}`. `scan` lists the git children
of a folder that carry karr refs. Without hubs and scan the entry reads the current working directory's
checkout, plus the folders in the environment variable MAN_AT_ARMS_SCAN (os.pathsep separated).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .. import gitrefs, model
from . import Context, Provider, Result, register

CARD_REF = re.compile(r"refs/karr/tasks/(\d+)/data")
GIT_TIMEOUT_S = 20
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no flashing console on Windows


class GitMissing(RuntimeError):
    pass


def _git(repo: Path, args: list[str], stdin: bytes | None = None) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in ("GIT_EXEC_PATH",)}
    # LC_ALL=C: git's messages are compared as text below, whatever the user's language
    env.update({"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "LANGUAGE": "C"})
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True,
                              timeout=GIT_TIMEOUT_S, creationflags=NO_WINDOW, env=env)
    except FileNotFoundError as exc:  # no git program; on Windows the error does not name the file
        raise GitMissing("git not found on PATH") from exc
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
        if len(parts) == 3:  # `<oid> <type> <size>`; any type has its content and a newline after it
            size = int(parts[2])
            if parts[1] == "blob":
                blobs[spec] = out[pos:pos + size]
            pos += size + 1
    return blobs


_yaml = None
_yaml_lock = threading.Lock()  # ruamel's loader keeps state: one parse at a time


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
    with _yaml_lock:
        return _yaml(src)


# The fast path. ruamel's pure parser needs several milliseconds a card, which is most of the first read of a
# large board; karr writes nearly every card in one plain shape. `_simple_yaml` reads that shape only, and only
# where YAML 1.1 and 1.2 agree; for all else it returns None and the full parser, `_load_yaml`, decides.
_ODD_TEXT = re.compile(  # a character outside printable text (tab, NEL, U+2028, BOM, ...) or a trailing space
    "[^\n -~\u00a0-\u2027\u202a-\ud7ff\ue000-\ufefe\uff00-\ufffd\U00010000-\U0010ffff]| (?:\n|\\Z)")
_FOLD = re.compile(r"\n  (?=[^ \n])")
_KEY = re.compile(r"([a-z_]{1,40}):(?: (.+))?")
_INT = re.compile(r"0|[1-9][0-9]{0,17}")
_TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z")
_DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_QUOTED = re.compile(r"'((?:[^']|'')*)'")
_PLAIN = re.compile("[A-Za-z_/(\u00a1-\U0010ffff].*")
_NOT_PLAIN = re.compile(r": | #|:\Z")
_WORD = re.compile(r"null|true|false|yes|no|on|off|y|n", re.I)  # not text in at least one YAML version
_BOOLS = {"true": True, "false": False}  # the spelling both versions share
_LISTS = {"tags", "depends_on"}
_TIMES = {"created", "updated", "started", "completed", "claimed_at"}


def _scalar(value: str, key: str) -> Any:
    """An int, a text, a bool, a timestamp or a date; ValueError for anything else. A list item has no `key`."""
    if _PLAIN.fullmatch(value) and not _NOT_PLAIN.search(value) and not _WORD.fullmatch(value):
        return value
    if _INT.fullmatch(value):
        return int(value)
    if key and value in _BOOLS:
        return _BOOLS[value]
    if key in _TIMES and (m := _TIME.fullmatch(value)):
        return datetime(*map(int, m.groups()), tzinfo=timezone.utc)  # ValueError for an impossible date
    if key in _TIMES and (m := _DATE.fullmatch(value)):
        return date(*map(int, m.groups()))
    if m := _QUOTED.fullmatch(value):
        return m.group(1).replace("''", "'")
    raise ValueError("not a simple value")


def _simple_yaml(src: str) -> dict[str, Any] | None:
    """Front matter in the plain shape karr writes, or None: ask the full parser."""
    if _ODD_TEXT.search(src):
        return None
    meta: dict[str, Any] = {}
    key = ""
    try:
        for line in _FOLD.sub(" ", src).rstrip("\n").split("\n"):
            if line.startswith("- ") and key in _LISTS and (meta[key] is None or isinstance(meta[key], list)):
                meta[key] = [*(meta[key] or []), _scalar(line[2:], "")]
                continue
            m = _KEY.fullmatch(line)
            if m is None or m.group(1) in meta or _WORD.fullmatch(m.group(1)):
                return None
            key, value = m.groups()
            meta[key] = None if value is None else _scalar(value, key)
    except ValueError:
        return None
    return meta


def front_matter(raw: bytes) -> tuple[dict[str, Any], str]:
    text = raw.decode("utf-8", "replace").lstrip("\ufeff").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise ValueError("no front matter")
    close = re.search(r"^---[ \t]*$", text[4:], re.M)
    if close is None:
        raise ValueError("front matter not closed")
    src = text[4:4 + close.start()]
    meta = _simple_yaml(src)
    if meta is None:
        meta = _load_yaml(src) or {}
    if not isinstance(meta, dict):
        raise ValueError("front matter is not a mapping")
    return meta, text[4 + close.end():].strip()


def _card(hub: str, number: str, meta: dict[str, Any], body: str) -> dict[str, Any]:
    status = model.text(meta.get("status"))
    blocked = meta.get("blocked") or None
    if blocked is True:  # karr keeps the reason in a key of its own; older cards have it in `blocked`
        blocked = model.text(meta.get("block_reason")) or "blocked"
    return model.card(
        source=hub, kind="karr", id="k" + model.text(meta.get("id", number)), title=meta.get("title"),
        column=status, priority=meta.get("priority"), tags=model.tags(meta.get("tags")),
        assignee=meta.get("claimed_by") or meta.get("assignee"), blocked=blocked,
        created=meta.get("created"), updated=meta.get("updated"), claimed_at=meta.get("claimed_at"), body=body)


_cache: dict[tuple[str, str], tuple[tuple, tuple[list[dict[str, Any]], int]]] = {}  # (hub, path) -> (refs, result)


def _refs(repo: Path) -> list[tuple[str, str]]:
    """(oid, refname) of the card refs, sorted."""
    # without a git program the files are not looked at: the caller shall hear that git is missing
    pairs = gitrefs.read(repo) if shutil.which("git") else None
    if pairs is gitrefs.NOT_A_REPOSITORY:
        raise RuntimeError("fatal: not a git repository (or any of the parent directories): .git")
    if pairs is None:
        out = _git(repo, ["for-each-ref", "--format=%(objectname) %(refname)", "refs/karr/tasks/"]).decode()
        pairs = [tuple(line.split(" ", 1)) for line in out.splitlines() if " " in line]
    return sorted((oid, ref) for oid, ref in pairs if CARD_REF.fullmatch(ref))


def read_repo(hub: str, path: str) -> tuple[list[dict[str, Any]], int] | None:
    """The cards of one checkout and the number of unreadable ones; None when it has no karr cards.

    The parse is the slow part: a checkout whose refs (name and commit) did not change since the last
    read answers from memory."""
    repo = Path(path)
    pairs = _refs(repo)
    if not pairs:
        return None
    key = (hub, os.path.normcase(os.path.abspath(path)))
    hit = _cache.get(key)
    if hit and hit[0] == tuple(pairs):
        return hit[1]
    refs = [r for _, r in pairs]
    specs = [f"{oid}:data" for oid, _ in pairs]  # by commit: the cached cards are those of these refs
    blobs = _read_blobs(repo, specs)
    cards: list[dict[str, Any]] = []
    bad = 0
    for ref, spec in zip(refs, specs):
        try:
            meta, body = front_matter(blobs[spec])
            cards.append(_card(hub, CARD_REF.fullmatch(ref).group(1), meta, body))
        except Exception:
            bad += 1
    _cache[key] = (tuple(pairs), (cards, bad))
    return cards, bad


def hub_list(entry: dict[str, Any]) -> list[dict[str, Any]]:
    hubs: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(name: str, path: str, **extra: Any) -> None:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            hubs.append({"name": name, "path": path, **extra})

    hub_entries = entry.get("hubs") or []
    scan = entry.get("scan") or []
    if isinstance(scan, str):
        scan = [scan]
    if not isinstance(hub_entries, list) or not isinstance(scan, list):
        raise ValueError("`hubs` and `scan` must be lists")
    hub_entries = [{"path": h} if isinstance(h, str) else h for h in hub_entries]
    for h in hub_entries:
        if not isinstance(h, dict) or not h.get("path"):
            raise ValueError(f"a hub needs a `path`: {h!r}")
    if not hub_entries and not scan:  # the default: where Hermes runs, plus the environment's folders
        hub_entries = [{"path": os.getcwd(), "optional": True}]
        scan = [p for p in os.environ.get("MAN_AT_ARMS_SCAN", "").split(os.pathsep) if p]
    for hub in hub_entries:
        path = os.path.expanduser(str(hub["path"]))
        add(str(hub.get("name") or Path(path).name), path, optional=bool(hub.get("optional")), entry=hub)
    for root in scan:
        try:
            children = sorted(Path(os.path.expanduser(str(root))).iterdir())
        except OSError:
            continue
        for child in children:
            if (child / ".git").exists():
                add(child.name, str(child), optional=True)
    return hubs


class KarrProvider(Provider):
    kind = "karr"

    def read(self, entry: dict[str, Any], ctx: Context) -> list[Result]:
        hubs = hub_list(entry)
        with ThreadPoolExecutor(max_workers=8) as pool:
            return [r for r in pool.map(self._one, hubs) if r is not None]

    def _one(self, hub: dict[str, Any]) -> Result | None:
        name, path, optional = hub["name"], hub["path"], hub.get("optional")
        try:
            if not Path(path).is_dir():
                if optional:
                    return None
                raise FileNotFoundError(f"{path} not found")
            found = read_repo(name, path)
            if found is None:
                if optional:
                    return None
                raise RuntimeError("no refs/karr/tasks in this checkout")
            cards, bad = found
            return Result(name, self.kind, cards, f"{bad} card(s) could not be read" if bad else None, path,
                          hub.get("entry"))
        except Exception as exc:
            if optional and (isinstance(exc, GitMissing) or "not a git repository" in str(exc)):
                return None
            return Result(name, self.kind, [], model.text(exc) or exc.__class__.__name__, path)


register(KarrProvider())
