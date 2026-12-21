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
