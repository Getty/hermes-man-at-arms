"""The karr card refs of a checkout, read from its files, so that looking for a change starts no git process.

`read()` answers only for layouts it understands and says None for everything else; the caller then asks
`git for-each-ref`, which also has the words for what is broken.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

NOT_A_REPOSITORY = object()
PREFIX = "refs/karr/tasks"
_OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


class _Unsure(Exception):
    pass


def _mode(path: Path) -> int:
    """The file type bits, 0 when there is nothing."""
    try:
        return os.stat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return 0


def _text(path: Path) -> str | None:
    """The content of a regular file, None when there is nothing. Anything else is git's to deal with: opening
    a FIFO would block for good."""
    mode = _mode(path)
    if not mode:
        return None
    if not stat.S_ISREG(mode):
        raise _Unsure
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return None


def _common_dir(gitdir: Path) -> Path | None:
    """The directory with the shared refs, or None when `gitdir` is not a git directory as git judges it."""
    head = (_text(gitdir / "HEAD") or "").strip()
    if not (head.startswith("ref: refs/") or _OID.fullmatch(head)):
        return None
    pointer = _text(gitdir / "commondir")
    common = gitdir if pointer is None else gitdir / pointer.strip()
    if stat.S_ISDIR(_mode(common / "objects")) and stat.S_ISDIR(_mode(common / "refs")):
        return common
    return None


def _find(start: Path) -> Path | object:
    """The common git directory git would use from `start`, or NOT_A_REPOSITORY."""
    folder = Path(os.path.realpath(start))
    device = os.stat(folder).st_dev
    while True:
        dot = folder / ".git"
        mode = _mode(dot)
        if mode:
            gitdir = dot
            if not stat.S_ISDIR(mode):
                content = (_text(dot) or "").strip()
                if not content.startswith("gitdir: "):
                    raise _Unsure
                gitdir = folder / content[len("gitdir: "):]
            common = _common_dir(gitdir)
            if common is None:
                raise _Unsure
            return common
        head = _mode(folder / "HEAD")
        if head and not stat.S_ISDIR(head):  # a bare repository (or a git directory itself)
            common = _common_dir(folder)
            if common is not None:
                return common
        parent = folder.parent
        if parent == folder:
            return NOT_A_REPOSITORY
        if os.stat(parent).st_dev != device:  # git stops at a file system boundary
            if os.name == "nt":  # Git for Windows does not see mounted volumes as such
                raise _Unsure
            return NOT_A_REPOSITORY
        folder = parent


def _oid(text: str) -> str:
    if not _OID.fullmatch(text):  # symbolic, broken or being written
        raise _Unsure
    return text


def _loose(common: Path) -> dict[str, str]:
    refs: dict[str, str] = {}
    try:
        numbers = os.listdir(common / PREFIX)
    except (FileNotFoundError, NotADirectoryError):
        return refs
    for number in numbers:
        file = common / PREFIX / number / "data"
        if file.is_symlink():
            raise _Unsure
        content = _text(file)
        if content is not None:  # gone meanwhile: packed, and packed-refs is read after this
            refs[f"{PREFIX}/{number}/data"] = _oid(content.strip())
    return refs


def read(path: Path) -> list[tuple[str, str]] | object | None:
    """[(oid, refname)] under refs/karr/tasks, NOT_A_REPOSITORY, or None: ask git."""
    try:
        common = _find(path)
        if common is NOT_A_REPOSITORY:
            return NOT_A_REPOSITORY
        # reftable, or any other ref storage the repository declares
        if "refstorage" in (_text(common / "config") or "").lower() or _mode(common / "reftable"):
            return None
        refs = _loose(common)  # before packed-refs: `git pack-refs` writes that first, then removes the file
        for line in (_text(common / "packed-refs") or "").splitlines():
            if line.startswith(("#", "^")):
                continue
            oid, _, name = line.partition(" ")
            _oid(oid)
            if not name:
                raise _Unsure
            if name.startswith(PREFIX + "/"):
                refs.setdefault(name, oid)
    except (OSError, ValueError, _Unsure):
        return None
    return [(oid, name) for name, oid in refs.items()]
