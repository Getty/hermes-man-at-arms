import json

import pytest

from conftest import add_karr_card, git
from man_at_arms import board, config


def write_cfg(tmp_path, monkeypatch, cfg):
    f = tmp_path / "cfg.json"
    f.write_text(json.dumps(cfg))
    monkeypatch.setenv("MAN_AT_ARMS_CONFIG", str(f))


def jsonfile(tmp_path, name, *cards):
    f = tmp_path / f"{name}.json"
    f.write_text(json.dumps([{"column": "todo", **c} for c in cards]))
    return {"kind": "jsonfile", "name": name, "path": str(f)}


def tabs_of(out):
    return {c["id"]: c["tabs"] for c in out["cards"]}


def config_error(out):
    return next((s["error"] for s in out["sources"] if s["kind"] == "config"), None)


TABS = [{"name": "Hermes", "color": "accent", "tags": ["hermes"], "title": ["hermes"]},
        {"name": "Homelab", "color": "#7a5"}, {"name": "Other"}]


def test_source_tab_name_or_list(tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "sources": [
        {**jsonfile(tmp_path, "a", {"id": "a"}), "tab": "Homelab"},
        {**jsonfile(tmp_path, "b", {"id": "b"}), "tab": ["Other", "Hermes"]},
        jsonfile(tmp_path, "c", {"id": "c"})]})
    out = board.collect()
    assert tabs_of(out) == {"a": ["Homelab"], "b": ["Hermes", "Other"], "c": []}  # config order
    assert [t["name"] for t in out["tabs"]] == ["Hermes", "Homelab", "Other"]
    assert config_error(out) is None


def test_hub_tab_replaces_the_entry_tab_and_scan_finds_inherit_it(karr_repo, tmp_path, monkeypatch):
    others = {}
    for name in ("own", "found"):
        repo = tmp_path / "scan" / name
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
        add_karr_card(repo, 1, f"id: 1\ntitle: {name}\nstatus: todo")
        others[name] = repo
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "sources": [{"kind": "karr", "tab": "Homelab",
        "hubs": [{"path": str(karr_repo)}, {"path": str(others["own"]), "tab": ["Hermes", "Other"]}],
        "scan": [str(tmp_path / "scan")]}]})
    out = board.collect()
    got = {c["source"]: c["tabs"] for c in out["cards"]}
    assert got == {"hub": ["Homelab"], "own": ["Hermes", "Other"], "found": ["Homelab"]}


def test_tag_and_title_rules_ignore_case_and_add_to_source_tabs(tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "sources": [{**jsonfile(
        tmp_path, "a", {"id": "tag", "tags": ["HERMES"]}, {"id": "part-tag", "tags": ["hermes-agent"]},
        {"id": "title", "title": "Fix the Hermes page"}), "tab": "Homelab"}]})
    assert tabs_of(board.collect()) == {"tag": ["Hermes", "Homelab"], "part-tag": ["Homelab"],
                                        "title": ["Hermes", "Homelab"]}


def test_default_tab_takes_only_cards_without_a_tab(tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "default_tab": "Other", "sources": [
        jsonfile(tmp_path, "a", {"id": "none"}, {"id": "ruled", "tags": ["hermes"]})]})
    assert tabs_of(board.collect()) == {"none": ["Other"], "ruled": ["Hermes"]}


@pytest.mark.parametrize("change, needle", [
    ({"sources_tab": "Nope"}, "Nope"),
    ({"sources_tab": 5}, "tab"),
    ({"hub_tab": ["Hermes", "Nowhere"]}, "Nowhere"),
    ({"default_tab": "Nope"}, "Nope"),
    ({"default_tab": ["Other"]}, "default_tab"),
    ({"extra_tab": {"name": "hermes"}}, "twice"),
    ({"extra_tab": {"name": "all"}}, "All"),
    ({"extra_tab": {"name": 7}}, "name"),
    ({"extra_tab": "Perl"}, "object"),
    ({"extra_tab": {"name": "Perl", "tags": "perl"}}, "tags"),
    ({"extra_tab": {"name": "Perl", "title": [1]}}, "title"),
    ({"extra_tab": {"name": "Perl", "color": "url(x)"}}, "color"),
    ({"tabs": {"name": "Perl"}}, "tabs"),
    ({"poll_seconds": "often"}, "poll_seconds"),
    ({"poll_seconds": True}, "poll_seconds"),
])
def test_config_mistakes_are_shown_and_no_card_is_lost(tmp_path, monkeypatch, change, needle):
    entry = jsonfile(tmp_path, "a", {"id": "a"})
    cfg = {"tabs": list(TABS), "sources": [entry]}
    if "sources_tab" in change:
        entry["tab"] = change["sources_tab"]
    if "hub_tab" in change:
        cfg["sources"].append({"kind": "karr", "hubs": [{"path": str(tmp_path / "x"), "optional": True,
                                                         "tab": change["hub_tab"]}]})
    if "extra_tab" in change:
        cfg["tabs"].append(change["extra_tab"])
    cfg.update({k: v for k, v in change.items() if k in ("default_tab", "tabs", "poll_seconds")})
    write_cfg(tmp_path, monkeypatch, cfg)
    out = board.collect()
    assert needle in config_error(out)
    assert [c["id"] for c in out["cards"]] == ["a"]


@pytest.mark.parametrize("color, css", [
    ("accent", "var(--ui-accent)"), ("green", "var(--ui-green)"), ("gray", "var(--ui-text-tertiary)"),
    ("--ui-purple", "var(--ui-purple)"), ("#7a5", "#7a5"), ("#AABBCCDD", "#AABBCCDD"),
    ("rgb(10, 20, 30)", "rgb(10, 20, 30)"), ("hsl(120deg 50% 40% / 0.5)", "hsl(120deg 50% 40% / 0.5)"),
])
def test_colors_that_are_taken(tmp_path, monkeypatch, color, css):
    write_cfg(tmp_path, monkeypatch, {"tabs": [{"name": "A", "color": color}]})
    cfg, err = config.load()
    assert err is None and cfg["tabs"][0]["color"] == css


@pytest.mark.parametrize("color", [
    "#12", "#ggg", "tomato", "var(--ui-red)", "--other", "--ui-", "--ui-red)", "rgb(1,2)",
    "rgb(var(--x),1,2)", "red; background: url(x)", "#fff\n", 3,
    "rgb(10deg,1,2)", "rgb(1,2deg,3)", "hsl(1,2deg,3%)", "hsl(1%,2%,3%)", "rgb(1 2 3 / 4deg)",
])
def test_colors_that_are_refused(tmp_path, monkeypatch, color):
    write_cfg(tmp_path, monkeypatch, {"tabs": [{"name": "A", "color": color}]})
    cfg, err = config.load()
    assert "color" in err and cfg["tabs"] == [{"name": "A", "color": None, "tags": [], "title": []}]


def test_without_tabs_the_answer_has_none(tmp_path, monkeypatch):
    write_cfg(tmp_path, monkeypatch, {"sources": [jsonfile(tmp_path, "a", {"id": "a"})]})
    out = board.collect()
    assert out["tabs"] == [] and "tabs" not in out["cards"][0] and config_error(out) is None


def test_an_empty_default_tab_is_as_if_unset(tmp_path, monkeypatch):
    # the Desktop settings form saves "" for a string setting left empty
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "default_tab": "", "sources": [jsonfile(tmp_path, "a", {"id": "a"})]})
    out = board.collect()
    assert config_error(out) is None and tabs_of(out) == {"a": []}


@pytest.mark.parametrize("given, seconds", [(None, 60), (120, 120), (1, 15), (0, 15), (-5, 15), (10 ** 9, 86400),
                                            (float("inf"), 60), pytest.param(10 ** 400, 86400, id="huge")])
def test_poll_seconds(tmp_path, monkeypatch, given, seconds):
    write_cfg(tmp_path, monkeypatch, {} if given is None else {"poll_seconds": given})
    assert board.collect()["pollSeconds"] == seconds


def test_the_cached_cards_stay_as_the_provider_made_them(karr_repo, tmp_path, monkeypatch):
    from man_at_arms.providers import karr

    karr._cache.clear()
    write_cfg(tmp_path, monkeypatch, {"tabs": TABS, "default_tab": "Other", "sources": [
        {"kind": "karr", "hubs": [{"path": str(karr_repo)}]}]})
    assert all(c["tabs"] == ["Other"] for c in board.collect()["cards"])
    assert all("tabs" not in c for c in karr.read_repo("hub", str(karr_repo))[0])
