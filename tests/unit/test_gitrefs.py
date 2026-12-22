"""An unchanged hub costs no git process; a changed one exactly one. Each layout answers like git does."""
import os
import shutil
import subprocess
import threading

import pytest

from conftest import add_karr_card, git
from man_at_arms.providers import karr
from man_at_arms.providers.karr import KarrProvider, read_repo
from man_at_arms.providers import Context


@pytest.fixture
def calls(monkeypatch):
    seen = []
    real = karr._git

    def spy(repo, args, stdin=None):
        seen.append(args[0])
        return real(repo, args, stdin)

    monkeypatch.setattr(karr, "_git", spy)
    karr._cache.clear()
    return seen


def titles(path):
    found = read_repo("hub", str(path))
    return None if found is None else sorted(c["title"] for c in found[0])


def test_first_read_one_call_unchanged_none_changed_one(karr_repo, calls):
    assert len(titles(karr_repo)) == 4
    assert calls == ["cat-file"]
    del calls[:]
    assert len(titles(karr_repo)) == 4 and calls == []
    add_karr_card(karr_repo, 5, "id: 5\ntitle: Fifth\nstatus: todo")
    assert "Fifth" in titles(karr_repo) and calls == ["cat-file"]


def test_packed_refs_and_a_loose_ref_over_them(karr_repo, calls):
    git(karr_repo, "pack-refs", "--all", "--prune")
    assert not list((karr_repo / ".git" / "refs" / "karr").rglob("data"))
    assert titles(karr_repo) == ["First", "Gone", "Old", "Second"] and calls == ["cat-file"]
    del calls[:]
    assert len(titles(karr_repo)) == 4 and calls == []
    add_karr_card(karr_repo, 1, "id: 1\ntitle: Newer\nstatus: todo")  # loose, packed line still there
    assert titles(karr_repo) == ["Gone", "Newer", "Old", "Second"] and calls == ["cat-file"]
    git(karr_repo, "update-ref", "-d", "refs/karr/tasks/1/data")
    assert titles(karr_repo) == ["Gone", "Old", "Second"]
    assert "for-each-ref" not in calls


def test_linked_worktree_reads_the_common_refs(karr_repo, tmp_path, calls):
    git(karr_repo, "commit", "-q", "--allow-empty", "-m", "c")
    wt = tmp_path / "wt"
    git(karr_repo, "worktree", "add", "-q", "--detach", str(wt))
    assert (wt / ".git").is_file()
    assert len(titles(wt)) == 4 and calls == ["cat-file"]
    git(karr_repo, "pack-refs", "--all", "--prune")
    assert len(titles(wt)) == 4 and calls == ["cat-file"]


def test_bare_repository(tmp_path, calls):
    repo = tmp_path / "bare.git"
    git(tmp_path, "init", "-q", "--bare", str(repo))
    add_karr_card(repo, 1, "id: 1\ntitle: Bare\nstatus: todo")
    assert titles(repo) == ["Bare"] and calls == ["cat-file"]


def test_separate_git_dir_and_a_folder_below_the_checkout(tmp_path, karr_repo, calls):
    sep = tmp_path / "sep"
    git(tmp_path, "init", "-q", "--separate-git-dir", str(tmp_path / "sep.git"), str(sep))
    add_karr_card(sep, 1, "id: 1\ntitle: Sep\nstatus: todo")
    (karr_repo / "sub" / "deeper").mkdir(parents=True)
    assert titles(sep) == ["Sep"]
    assert len(titles(karr_repo / "sub" / "deeper")) == 4
    assert calls == ["cat-file", "cat-file"]


def test_repository_without_karr_refs_needs_no_git(tmp_path, calls):
    repo = tmp_path / "empty"
    git(tmp_path, "init", "-q", str(repo))
    assert titles(repo) is None and calls == []


def test_plain_folder_needs_no_git_and_keeps_the_message(tmp_path, calls):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert KarrProvider().read({"hubs": [{"path": str(plain), "optional": True}]}, Context()) == []
    [res] = KarrProvider().read({"hubs": [{"path": str(plain)}]}, Context())
    assert "not a git repository" in res.error and calls == []


def test_reftable_falls_back_to_git(tmp_path, calls):
    repo = tmp_path / "rt"
    try:
        git(tmp_path, "init", "-q", "--ref-format=reftable", str(repo))
    except subprocess.CalledProcessError:
        pytest.skip("this git has no reftable")
    add_karr_card(repo, 1, "id: 1\ntitle: Table\nstatus: todo")
    assert titles(repo) == ["Table"] and calls == ["for-each-ref", "cat-file"]
    del calls[:]
    assert titles(repo) == ["Table"] and calls == ["for-each-ref"]


@pytest.mark.parametrize("damage", ["broken loose ref", "symbolic ref", "odd packed-refs line", "odd .git file"])
def test_anything_unexpected_falls_back_to_git(karr_repo, tmp_path, calls, damage):
    gitdir = karr_repo / ".git"
    if damage == "broken loose ref":
        (gitdir / "refs" / "karr" / "tasks" / "1" / "data").write_text("")
    elif damage == "symbolic ref":
        git(karr_repo, "symbolic-ref", "refs/karr/tasks/9/data", "refs/karr/tasks/1/data")
    elif damage == "odd packed-refs line":
        (gitdir / "packed-refs").write_text("garbage\n")
    else:
        shutil.move(gitdir, tmp_path / "moved.git")
        gitdir.write_text("something else\n")
    try:
        titles(karr_repo)
    except RuntimeError:
        pass  # git's own complaint, as before
    assert calls[0] == "for-each-ref"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs here")
@pytest.mark.parametrize("name", ["HEAD", "config", "packed-refs", "commondir", "refs/karr/tasks/1/data"])
def test_only_regular_files_are_read(karr_repo, name):
    """Opening a FIFO blocks until somebody writes: such a file is git's to deal with."""
    from man_at_arms import gitrefs

    file = karr_repo / ".git" / name
    file.unlink(missing_ok=True)
    os.mkfifo(file)
    got = []
    reader = threading.Thread(target=lambda: got.append(gitrefs.read(karr_repo)), daemon=True)
    reader.start()
    reader.join(5)
    blocked = reader.is_alive()
    if blocked:  # let the stuck reader go
        os.close(os.open(file, os.O_WRONLY | os.O_NONBLOCK))
        reader.join(5)
    assert not blocked and got == [None]


def test_a_folder_named_head_is_no_bare_repository(tmp_path):
    from man_at_arms import gitrefs

    plain = tmp_path / "plain"
    (plain / "HEAD").mkdir(parents=True)
    assert gitrefs.read(plain) is gitrefs.NOT_A_REPOSITORY


def test_refs_from_files_are_the_refs_git_lists(karr_repo):
    from man_at_arms import gitrefs

    for n in (10, 11, 2):
        add_karr_card(karr_repo, n, f"id: {n}\ntitle: T{n}\nstatus: todo")
    git(karr_repo, "pack-refs", "--all", "--prune")
    add_karr_card(karr_repo, 11, "id: 11\ntitle: again\nstatus: done")
    add_karr_card(karr_repo, 12, "id: 12\ntitle: T12\nstatus: todo")
    want = git(karr_repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/karr/tasks/").splitlines()
    assert sorted(gitrefs.read(karr_repo)) == sorted(tuple(line.split(" ", 1)) for line in want)
