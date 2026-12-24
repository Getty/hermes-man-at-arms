import importlib.util
import json
import sys

import pytest

from conftest import git
from man_at_arms import board, config
from man_at_arms.providers import Provider, Result, register, REGISTRY


def write_cfg(tmp_path, monkeypatch, cfg):
    f = tmp_path / "cfg.json"
    f.write_text(json.dumps(cfg))
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(f))


def test_config_defaults_are_karr_and_kanban():
    cfg, err = config.load()
    assert err is None and [s["kind"] for s in cfg["sources"]] == ["karr", "kanban"]


def test_broken_config_is_reported_and_defaults_stay(tmp_path, monkeypatch):
    f = tmp_path / "bad.json"
    f.write_text("{nope")
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(f))
    cfg, err = config.load()
    assert "bad.json" in err and len(cfg["sources"]) == 2
    out = board.collect()
    assert out["sources"][0]["kind"] == "config" and not out["sources"][0]["ok"]


def test_missing_explicit_config_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(tmp_path / "x.json"))
    assert "not found" in config.load()[1]


def test_default_home_file(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "man-at-arms.json").write_text('{"done_limit": 1, "sources": [{"kind": "jsonfile", "path": "a.json"}]}')
    cfg, _ = config.load()
    assert cfg["done_limit"] == 1 and cfg["sources"][0]["kind"] == "jsonfile"


def test_collect_default_with_cwd_hub(karr_repo, monkeypatch):
    monkeypatch.chdir(karr_repo)
    out = board.collect()
    assert [s["name"] for s in out["sources"]] == ["hub"]  # kanban.db absent: silent
    assert out["sources"][0]["counts"]["archived"] == 1
    ids = [c["id"] for c in out["cards"]]
    assert "k4" not in ids and ids[0] == "k1"  # high priority first
    assert out["columns"][:5] == ["backlog", "todo", "in-progress", "review", "done"]


def test_done_limit(karr_repo, tmp_path, monkeypatch):
    for n in (5, 6):
        from conftest import add_karr_card
        add_karr_card(karr_repo, n, f"id: {n}\ntitle: D{n}\nstatus: done\nupdated: 2026-12-1{n}T00:00:00Z")
    write_cfg(tmp_path, monkeypatch, {"done_limit": 1, "sources": [{"kind": "karr", "hubs": [{"path": str(karr_repo)}]}]})
    out = board.collect()
    done = [c["id"] for c in out["cards"] if c["column"] == "done"]
    assert done == ["k6"] and out["sources"][0]["counts"]["done"] == 3


def test_unknown_kind_and_failing_source_do_not_stop_others(karr_repo, tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"sources": [
        {"kind": "github", "name": "gh"},
        {"kind": "karr", "name": "x", "hubs": [{"path": str(karr_repo)}]},
        {"kind": "jsonfile", "name": "j", "path": str(tmp_path / "missing.json")}]})
    out = board.collect()
    by_name = {s["name"]: s for s in out["sources"]}
    assert not by_name["gh"]["ok"] and "unknown source kind" in by_name["gh"]["error"]
    assert by_name["hub"]["ok"] and not by_name["j"]["ok"]
    assert out["cards"]


def test_a_new_provider_registers_by_kind(tmp_path, monkeypatch):
    class Fake(Provider):
        kind = "fake"

        def read(self, entry, ctx):
            return [Result("fk", "fake", [board.model.card(source="fk", kind="fake", id="f1", title="T", column="todo")])]

    register(Fake())
    try:
        write_cfg(tmp_path, monkeypatch, {"sources": [{"kind": "fake"}]})
        assert [c["id"] for c in board.collect()["cards"]] == ["f1"]
    finally:
        del REGISTRY["fake"]


def test_plugin_api_loads_as_lone_module(karr_repo, monkeypatch):
    """Hermes imports plugin_api.py without a package; it must reach the board code from its own folder."""
    path = config.Path(__file__).resolve().parents[2] / "man_at_arms" / "dashboard" / "plugin_api.py"
    spec = importlib.util.spec_from_file_location("lone_plugin_api", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.chdir(karr_repo)
    assert mod._board().collect()["sources"][0]["name"] == "hub"
    if mod.router is not None:
        assert any(r.path == "/boards" for r in mod.router.routes)


def test_config_wrong_types_are_reported(tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"sources": {"kind": "karr"}})
    cfg, err = config.load()
    assert "list" in err and len(cfg["sources"]) == 2
    write_cfg(tmp_path, monkeypatch, {"sources": ["/srv/ops", {"kind": "kanban"}]})
    cfg, err = config.load()
    assert "kind" in err and [s["kind"] for s in cfg["sources"]] == ["kanban"]


@pytest.mark.parametrize("given, title, wrong", [
    (None, "Man At Arms", False), ("", "Man At Arms", False), ("  ", "Man At Arms", False), (" My  board ", "My board", False),
    ("Wörkshop", "Wörkshop", False), (7, "Man At Arms", True), (["a"], "Man At Arms", True), ("x" * 41, "x" * 40, True)])
def test_page_title(tmp_path, monkeypatch, given, title, wrong):
    write_cfg(tmp_path, monkeypatch, {"sources": [{"kind": "kanban", "optional": True}],
                                      **({} if given is None else {"page_title": given})})
    out = board.collect()
    assert out["title"] == title
    assert any("page_title" in (s["error"] or "") for s in out["sources"]) == wrong
