import json
import sqlite3

from conftest import add_karr_card, git
from man_at_arms.providers import Context, karr, kanban, jsonfile


def test_karr_reads_cards_from_refs(karr_repo):
    [res] = karr.KarrProvider().read({"hubs": [{"name": "hub", "path": str(karr_repo)}]}, Context())
    assert res.name == "hub" and res.error is None
    by_id = {c["id"]: c for c in res.cards}
    assert set(by_id) == {"k1", "k2", "k3", "k4"}
    c = by_id["k1"]
    assert (c["column"], c["priority"], c["tags"], c["assignee"]) == ("in-progress", "high", ["a", "b"], "agent-x")
    assert c["claimedAt"] == "2026-12-20T10:00:00Z" and c["body"] == "body text"
    assert by_id["k2"]["blocked"] == "waiting"


def test_karr_unreadable_card_is_counted_not_fatal(karr_repo):
    add_karr_card(karr_repo, 9, "not: [yaml")
    [res] = karr.KarrProvider().read({"hubs": [{"path": str(karr_repo)}]}, Context())
    assert len(res.cards) == 4 and "1 card" in res.error and res.name == "hub"


def test_karr_optional_absent_is_silent_required_is_error(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    git(plain, "init", "-q")
    entry = {"hubs": [{"path": str(plain), "optional": True}, {"path": str(tmp_path / "nope"), "optional": True}]}
    assert karr.KarrProvider().read(entry, Context()) == []
    [res] = karr.KarrProvider().read({"hubs": [{"path": str(plain)}]}, Context())
    assert res.cards == [] and "no refs/karr" in res.error


def test_karr_scan_finds_checkouts_with_karr_refs(karr_repo, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    names = [r.name for r in karr.KarrProvider().read({"scan": [str(tmp_path)]}, Context())]
    assert names == ["hub"]


def test_karr_default_is_cwd_and_env_scan(karr_repo, tmp_path, monkeypatch):
    monkeypatch.chdir(karr_repo)
    assert [r.name for r in karr.KarrProvider().read({}, Context())] == ["hub"]
    monkeypatch.chdir(tmp_path)
    assert karr.KarrProvider().read({}, Context()) == []
    monkeypatch.setenv("MAN_AT_ARMS_SCAN", str(tmp_path))
    assert [r.name for r in karr.KarrProvider().read({}, Context())] == ["hub"]


def make_kanban(path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tasks (id TEXT, title TEXT, body TEXT, assignee TEXT, status TEXT, priority TEXT, tenant TEXT,"
               " claim_lock TEXT, created_at INT, started_at INT, completed_at INT, last_failure_error TEXT)")
    db.executemany("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("t1", "Run", "b", "bot", "running", "high", "ten", None, 1000, 2000, None, None),
        ("t2", "Stuck", "", None, "blocked", None, None, None, 1000, None, None, "boom"),
        ("t3", "Gone", "", None, "archived", None, None, None, 1000, None, None, None),
    ])
    db.commit()
    db.close()


def test_kanban_maps_status_and_skips_archived(tmp_path):
    make_kanban(tmp_path / "k.db")
    [res] = kanban.KanbanProvider().read({"db": str(tmp_path / "k.db")}, Context())
    by_id = {c["id"]: c for c in res.cards}
    assert set(by_id) == {"t1", "t2"} and res.name == "hermes"
    assert by_id["t1"]["column"] == "in-progress" and by_id["t1"]["assignee"] == "bot" and by_id["t1"]["tags"] == ["ten"]
    assert by_id["t2"]["column"] == "todo" and by_id["t2"]["blocked"] == "boom"


def test_kanban_db_is_opened_read_only(tmp_path):
    make_kanban(tmp_path / "k.db")
    before = (tmp_path / "k.db").read_bytes()
    kanban.KanbanProvider().read({"db": str(tmp_path / "k.db")}, Context())
    assert (tmp_path / "k.db").read_bytes() == before


def test_kanban_default_path_uses_hermes_home(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    make_kanban(home / "kanban.db")
    [res] = kanban.KanbanProvider().read({}, Context(hermes_home=str(home)))
    assert len(res.cards) == 2


def test_jsonfile(tmp_path):
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"cards": [{"id": 7, "title": "T", "column": "review", "assignee": "me", "tags": "x,y"}, {"nope": 1}]}))
    [res] = jsonfile.JsonFileProvider().read({"path": str(f), "name": "mine"}, Context())
    assert res.name == "mine" and res.cards[0]["id"] == "7" and res.cards[0]["tags"] == ["x", "y"]
    assert "1 card" in res.error


def test_karr_parallel_reads_lose_no_card(karr_repo):
    from concurrent.futures import ThreadPoolExecutor
    for n in range(10, 60):
        add_karr_card(karr_repo, n, f"id: {n}\ntitle: T{n}\nstatus: todo\ntags: [x, y]")
    entry = {"hubs": [{"name": f"h{i}", "path": str(karr_repo)} for i in range(1)]}
    karr._cache.clear()
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(lambda i: karr.read_repo(f"r{i}", str(karr_repo)), range(8)))
    assert all(len(cards) == 54 and bad == 0 for cards, bad in out)


def test_karr_cache_follows_the_refs(karr_repo):
    karr._cache.clear()
    first = karr.read_repo("hub", str(karr_repo))
    assert karr.read_repo("hub", str(karr_repo))[0][0] is first[0][0]  # same card objects: from memory
    add_karr_card(karr_repo, 20, "id: 20\ntitle: New\nstatus: todo")
    assert len(karr.read_repo("hub", str(karr_repo))[0]) == len(first[0]) + 1


def test_karr_optional_silent_with_other_language_and_without_git(tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    plain.mkdir()
    entry = {"hubs": [{"path": str(plain), "optional": True}]}
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    assert karr.KarrProvider().read(entry, Context()) == []
    monkeypatch.setenv("PATH", str(tmp_path / "nogit"))
    assert karr.KarrProvider().read(entry, Context()) == []


def test_karr_non_blob_ref_does_not_shift_the_others(karr_repo):
    tree = git(karr_repo, "mktree", stdin="")
    commit = git(karr_repo, "commit-tree", tree, "-m", "empty")  # tree has no `data`: spec unresolved
    git(karr_repo, "update-ref", "refs/karr/tasks/2/data", commit)
    karr._cache.clear()
    cards, bad = karr.read_repo("hub", str(karr_repo))
    assert {c["id"] for c in cards} == {"k1", "k3", "k4"} and bad == 1


def test_karr_bad_config_types_give_readable_errors(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        karr.hub_list({"hubs": "x"})
    with pytest.raises(ValueError):
        karr.hub_list({"hubs": [{"name": "nopath"}]})
    assert [h["path"] for h in karr.hub_list({"hubs": ["/srv/ops"]})] == ["/srv/ops"]
    assert karr.hub_list({"scan": str(tmp_path / "none")}) == []  # a string is one folder, not characters


def test_kanban_integer_priority(tmp_path):
    db = sqlite3.connect(tmp_path / "k.db")
    db.execute("CREATE TABLE tasks (id TEXT, title TEXT, body TEXT, assignee TEXT, status TEXT, priority INTEGER, tenant TEXT,"
               " claim_lock TEXT, created_at INT, started_at INT, completed_at INT, last_failure_error TEXT)")
    db.execute("INSERT INTO tasks VALUES ('a','A','',NULL,'ready',5,NULL,NULL,1,NULL,NULL,NULL)")
    db.commit(); db.close()
    [res] = kanban.KanbanProvider().read({"db": str(tmp_path / "k.db")}, Context())
    assert res.cards[0]["priority"] == "high"


def test_karr_without_git_needs_no_file_name_in_the_error(tmp_path, monkeypatch):
    def no_git(*args, **kwargs):  # Windows: CreateProcess' FileNotFoundError does not say which file
        raise FileNotFoundError(2, "The system cannot find the file specified")

    monkeypatch.setattr(karr.subprocess, "run", no_git)
    monkeypatch.setattr(karr.shutil, "which", lambda name: None)
    assert karr.KarrProvider().read({"hubs": [{"path": str(tmp_path), "optional": True}]}, Context()) == []
    [res] = karr.KarrProvider().read({"hubs": [{"path": str(tmp_path)}]}, Context())
    assert res.cards == [] and "git not found" in res.error


def test_karr_fixture_writes_lf_and_utf8(karr_repo):
    add_karr_card(karr_repo, 30, "id: 30\ntitle: Gr\u00fc\u00dfe \u2013 \u65e5\u672c\nstatus: todo", "line one\nline two")
    assert git(karr_repo, "ls-tree", "--name-only", "refs/karr/tasks/30/data") == "data"
    karr._cache.clear()
    cards, bad = karr.read_repo("hub", str(karr_repo))
    card = next(c for c in cards if c["id"] == "k30")
    assert bad == 0 and card["title"] == "Gr\u00fc\u00dfe \u2013 \u65e5\u672c" and card["body"] == "line one\nline two"
