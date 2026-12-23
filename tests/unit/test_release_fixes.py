"""A karr and a kanban block reason, text that UTF-8 cannot carry, an infinite `done_limit`, the read-only database URI."""
import json
import sqlite3
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from conftest import add_karr_card, git
from man_at_arms import board, config
from man_at_arms.providers import Context, kanban

LONE = "\ud83d"  # half of a surrogate pair: valid as a JSON escape, not encodable
FIXED = "\ufffd"


def write_cfg(tmp_path, monkeypatch, cfg):
    f = tmp_path / "cfg.json"
    f.write_text(json.dumps(cfg))  # ASCII: a surrogate is written as its escape
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(f))


def jsonfile(tmp_path, name, *cards):
    f = tmp_path / f"{name}.json"
    f.write_text(json.dumps([{"column": "todo", **c} for c in cards]))
    return {"kind": "jsonfile", "name": name, "path": str(f)}


def answer():
    """What `GET /boards` sends: it has to survive the encoding to UTF-8."""
    return json.loads(json.dumps(board.collect(), ensure_ascii=False).encode("utf-8"))


# karr writes its keys sorted: `block_reason` comes before `blocked`
@pytest.mark.parametrize("front, expected", [
    pytest.param("block_reason: 'waiting for: the API key'\nblocked: true", "waiting for: the API key", id="quoted"),
    pytest.param("block_reason: waiting for the API key\nblocked: true", "waiting for the API key", id="plain"),
    pytest.param("blocked: true", "blocked", id="no-reason"),
    pytest.param("block_reason: ''\nblocked: true", "blocked", id="empty-reason"),
    pytest.param("blocked: waiting for review", "waiting for review", id="legacy-text"),
    pytest.param("block_reason: old reason\nblocked: false", None, id="false-with-stale-reason"),
    pytest.param("block_reason: old reason", None, id="absent-with-stale-reason"),
])
def test_karr_blocked_is_the_block_reason(tmp_path, monkeypatch, front, expected):
    repo = tmp_path / "hub"
    repo.mkdir()
    git(repo, "init", "-q")
    add_karr_card(repo, 1, f"{front}\nid: 1\nstatus: todo\ntitle: Card")
    write_cfg(tmp_path, monkeypatch, {"sources": [{"kind": "karr", "hubs": [{"path": str(repo)}]}]})
    assert [c["blocked"] for c in board.collect()["cards"]] == [expected]


def test_lone_surrogate_in_a_card_leaves_the_answer_encodable(tmp_path, monkeypatch):
    broken = f"x{LONE}"
    write_cfg(tmp_path, monkeypatch, {"sources": [
        jsonfile(tmp_path, "a", {"id": "bad", "title": broken, "body": broken, "assignee": broken,
                                 "blocked": broken, "tags": [broken]},
                 {"id": "good", "title": "Fine \U0001f600"}),
        jsonfile(tmp_path, "b", {"id": "other", "title": "Other"})]})
    out = answer()
    cards = {c["id"]: c for c in out["cards"]}
    assert set(cards) == {"bad", "good", "other"}
    assert [(s["name"], s["ok"]) for s in out["sources"]] == [("a", True), ("b", True)]
    bad = cards["bad"]
    assert [bad["title"], bad["body"], bad["assignee"], bad["blocked"], *bad["tags"]] == [f"x{FIXED}"] * 5
    assert cards["good"]["title"] == "Fine \U0001f600"  # a whole pair stays


def test_lone_surrogate_in_a_tab_name_keeps_the_tab_and_its_cards(tmp_path, monkeypatch):
    name, default = f"Work{LONE}", f"Rest{LONE}"
    write_cfg(tmp_path, monkeypatch, {"tabs": [{"name": name}, {"name": default}], "default_tab": default,
                                      "sources": [{**jsonfile(tmp_path, "a", {"id": "a"}), "tab": name},
                                                  jsonfile(tmp_path, "b", {"id": "b"})]})
    out = answer()
    assert [t["name"] for t in out["tabs"]] == [f"Work{FIXED}", f"Rest{FIXED}"]
    assert {c["id"]: c["tabs"] for c in out["cards"]} == {"a": [f"Work{FIXED}"], "b": [f"Rest{FIXED}"]}
    assert all(s["kind"] != "config" for s in out["sources"])


@pytest.mark.parametrize("number", ["1e999", "-1e999"])
def test_infinite_done_limit_gives_the_default(tmp_path, monkeypatch, number):
    f = tmp_path / "cfg.json"
    f.write_text('{"done_limit": %s}' % number)  # literal text: json.dumps would write `Infinity`
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(f))
    cfg, _ = config.load()
    assert cfg["done_limit"] == config.DEFAULT_DONE_LIMIT


# Hermes v1.0.7 (`kanban_db.py`): `block_task` puts the reason only into a `blocked` event; the failure breaker
# parks a card with `last_failure_error` and a `gave_up` event.
def kanban_db(path, status="blocked", error=None, events=()):
    """One task `t`; `events` are (kind, payload) from old to new: a dict is sent as JSON, a str as it is.
    `events=None`: no `task_events` table. All events share one second: their order is the `id`."""
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tasks (id TEXT, title TEXT, body TEXT, assignee TEXT, status TEXT, priority TEXT, tenant TEXT,"
               " claim_lock TEXT, created_at INT, started_at INT, completed_at INT, last_failure_error TEXT)")
    db.execute("INSERT INTO tasks VALUES ('t','Stuck','',NULL,?,NULL,NULL,NULL,1000,NULL,NULL,?)", (status, error))
    if events is not None:
        db.execute("CREATE TABLE task_events (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL,"
                   " run_id INTEGER, kind TEXT NOT NULL, payload TEXT, created_at INTEGER NOT NULL)")
        db.executemany("INSERT INTO task_events (task_id, kind, payload, created_at) VALUES ('t', ?, ?, 2000)",
                       [(kind, json.dumps(p) if isinstance(p, dict) else p) for kind, p in events])
    db.commit()
    db.close()


def asked(reason):
    return "blocked", {"reason": reason, "kind": "needs_input"}


GAVE_UP = "gave_up", {"failures": 2, "error": "boom"}
# Hermes v1.0.7 `create_task` writes this for a task created as blocked: a marker, not a reason
CREATED_BLOCKED = "blocked", {"reason": "initial_status", "status": "blocked", "actor": "user"}


@pytest.mark.parametrize("error, events, expected", [
    pytest.param(None, [asked("need the API key")], "need the API key", id="reason-without-error"),
    pytest.param("old crash", [asked("need the API key")], "need the API key", id="reason-over-old-error"),
    pytest.param(None, [asked("first"), ("unblocked", None), asked("second")], "second", id="newest-reason"),
    pytest.param("boom", [GAVE_UP, asked("need the API key")], "need the API key", id="reason-after-breaker"),
    pytest.param("boom", [asked("old question"), ("unblocked", None), GAVE_UP], "boom", id="breaker-after-reason"),
    pytest.param(None, [asked("old question"), GAVE_UP], "blocked", id="breaker-after-reason-without-error"),
    # blocked again without an event of its own: the answered question does not come back
    pytest.param("boom", [asked("old question"), ("unblocked", None)], "boom", id="unblocked-after-reason"),
    pytest.param(None, [asked("old question"), ("unblocked", None)], "blocked",
                 id="unblocked-after-reason-without-error"),
    pytest.param("old crash", [asked("older"), asked(None)], "old crash", id="null-reason"),
    pytest.param("old crash", [asked("")], "old crash", id="empty-reason"),
    pytest.param(None, [asked(None)], "blocked", id="null-reason-without-error"),
    pytest.param("old crash", [("blocked", "{not json")], "old crash", id="broken-json"),
    pytest.param("old crash", [("blocked", None)], "old crash", id="no-payload"),
    pytest.param("old crash", [("blocked", "[1]")], "old crash", id="payload-not-an-object"),
    pytest.param(None, [CREATED_BLOCKED], "blocked", id="created-blocked"),
    pytest.param("boom", [CREATED_BLOCKED], "boom", id="created-blocked-with-error"),
    pytest.param("old crash", None, "old crash", id="no-events-table"),
    pytest.param(None, None, "blocked", id="no-events-table-without-error"),
])
def test_kanban_blocked_is_the_block_reason(tmp_path, error, events, expected):
    kanban_db(tmp_path / "k.db", error=error, events=events)
    [res] = kanban.KanbanProvider().read({"db": str(tmp_path / "k.db")}, Context())
    assert res.error is None
    assert [c["blocked"] for c in res.cards] == [expected]


def test_kanban_unblocked_task_keeps_no_old_reason(tmp_path):
    kanban_db(tmp_path / "k.db", status="ready", events=[asked("old question"), ("unblocked", None)])
    [res] = kanban.KanbanProvider().read({"db": str(tmp_path / "k.db")}, Context())
    assert [c["blocked"] for c in res.cards] == [None]


# pure paths: the Windows forms are checked on every platform. SQLite takes no host in a URI, so a UNC path goes
# into the path part, after an empty authority.
@pytest.mark.parametrize("path, uri", [
    pytest.param(PureWindowsPath(r"\\srv\share\my home\kanban.db"), "file:////srv/share/my%20home/kanban.db?mode=ro",
                 id="windows-unc"),
    pytest.param(PureWindowsPath(r"C:\my home\kanban.db"), "file:///C:/my%20home/kanban.db?mode=ro", id="windows-drive"),
    pytest.param(PurePosixPath("/my home/kanban.db"), "file:///my%20home/kanban.db?mode=ro", id="posix"),
])
def test_kanban_read_only_uri(path, uri):
    assert kanban.ro_uri(path) == uri
