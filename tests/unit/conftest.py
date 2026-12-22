import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def git(repo, *args, stdin=None):
    """Run git for a fixture. Bytes in and out: in text mode Windows turns the LF on stdin into CRLF, which
    `mktree` takes as part of the file name."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k == "GIT_EXEC_PATH"}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t")
    proc = subprocess.run(["git", "-C", str(repo), *args], input=None if stdin is None else stdin.encode("utf-8"),
                          check=True, capture_output=True, env=env)
    return proc.stdout.decode("utf-8").strip()


def add_karr_card(repo, number, front, body="body text"):
    """Write one karr card the way karr stores it: commit `refs/karr/tasks/<n>/data` with one file `data`."""
    data = "---\n" + front.strip() + "\n---\n" + body + "\n"
    blob = git(repo, "hash-object", "-w", "--stdin", stdin=data)
    tree = git(repo, "mktree", stdin=f"100644 blob {blob}\tdata\n")
    commit = git(repo, "commit-tree", tree, "-m", f"card {number}")
    git(repo, "update-ref", f"refs/karr/tasks/{number}/data", commit)


@pytest.fixture
def karr_repo(tmp_path):
    repo = tmp_path / "hub"
    repo.mkdir()
    git(repo, "init", "-q")
    add_karr_card(repo, 1, "id: 1\ntitle: First\nstatus: in-progress\npriority: high\ntags: [a, b]\nclaimed_by: agent-x\nclaimed_at: 2026-12-20T10:00:00Z")
    add_karr_card(repo, 2, "id: 2\ntitle: Second\nstatus: todo\npriority: low\nblocked: waiting")
    add_karr_card(repo, 3, "id: 3\ntitle: Old\nstatus: done\nupdated: 2026-12-01T00:00:00Z")
    add_karr_card(repo, 4, "id: 4\ntitle: Gone\nstatus: archived")
    return repo


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    for var in ("MAN_AT_ARMS_CONFIG", "MAN_AT_ARMS_SCAN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    # an empty user home: the machine's global git config reaches neither the fixtures nor the provider's git
    for var in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(tmp_path / "userhome"))
    (tmp_path / "userhome").mkdir()
