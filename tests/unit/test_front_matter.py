"""The fast path for karr front matter: `_load_yaml` defines what parses and what it gives, `_simple_yaml` reads
the plain shape karr writes and answers None for anything else."""
import random
from datetime import date, datetime, timezone

import pytest

from conftest import add_karr_card, git
from man_at_arms.providers import Context, karr

STAMP = "2026-12-20T10:00:00Z"
STAMP_VALUE = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
TIME_KEYS = ["created", "updated", "started", "completed", "claimed_at"]


def canon(value):
    """A value with its type, comparable with ==. A naive timestamp counts as UTC, as `model.iso` reads it."""
    if isinstance(value, dict):
        return ("dict", {canon(k): canon(v) for k, v in value.items()})
    if isinstance(value, list):
        return ("list", [canon(v) for v in value])
    if isinstance(value, datetime):
        aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return ("datetime", aware.astimezone(timezone.utc))
    if isinstance(value, float):
        return ("float", repr(value))  # nan
    return (type(value).__name__, value)


def outcome(raw):
    """What `front_matter` and `_card` make of one card; "raises" for a step that fails."""
    try:
        meta, body = karr.front_matter(raw)
    except Exception:
        return "raises"
    try:
        card = canon(karr._card("hub", "7", meta, body))
    except Exception:
        card = "raises"
    return canon(meta), body, card


def both(front):
    """(with the fast path, full parser only) for one front matter."""
    raw = ("---\n" + front + "\n---\nbody\n").encode("utf-8", "surrogatepass")
    fast = outcome(raw)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(karr, "_simple_yaml", lambda src: None, raising=False)
        full = outcome(raw)
    return fast, full


SCALARS = [
    # words and text
    "a", "Fix the thing", "two  spaces", "trailing   ", "it's", "say \"hi\"", "a#b", "a:b", "http://example.invalid/x",
    "a, b", "x [1]", "x {y}", "x | y", "x > y", "a - b", "50%", "me@example.invalid", "a`b`", "C:\\dir",
    "key? yes", "a!", "a & b", "a * b", "(x)", "-x", "?x", ":x", "=", "<<", "-", "?", ":",
    # booleans and nulls in every spelling
    "true", "True", "TRUE", "false", "False", "yes", "Yes", "YES", "no", "No", "NO", "on", "On", "ON", "off", "Off",
    "OFF", "y", "Y", "n", "N", "tRue", "yES", "null", "Null", "NULL", "nULL", "~", "None", "",
    # numbers
    "0", "1", "42", "-0", "-5", "+1", "007", "00", "09", "0x1f", "0X1F", "0o7", "0b101", "1_000", "1__0", "_1",
    "1_", "1:30", "12:30:00", "190:20:30.5", "1.5", "1.", ".5", "+.5", "-.5", "1e3", "1E+3", "1.0e-3", ".inf",
    "-.Inf", ".NaN", "99999999999999999999999", "1,000", "\u0661\u0662", "\uff11",
    # dates, possible and not
    "2026-12-20", "2026-13-45", "2026-02-30", STAMP, "2026-12-20 10:00:00", "2026-12-20t10:00:00z",
    "2026-12-20T10:00:00.5Z", "2026-12-20T10:00:00+01:00", "2026-12-20T10:00:00", "2026-02-30T10:00:00Z",
    "2026-12-20T25:00:00Z", "2026-12-20T10:00:61Z", "0000-01-01T00:00:00Z", "2026-1-2", "2026-1-2T3:04:05Z",
    "2026-2-3", "2026-2-03", "2024-02-29", "2026-00-10", "0000-01-01", "20261220", "2026-12-20Z",
    # quotes
    "'a'", "''", "'it''s'", "'a: b'", "'a #b'", "'true'", "'007'", "'2026-12-20'", "' padded '", "'a:'", "'- a'",
    "'[x]'", "'''", "''''", "'open", "open'", "'a' b", "'a'b", "'a' # c", "'a''", "\"a\"", "\"a\\nb\"",
    "\"a\\x41\"", "\"a\\\"b\"", "\"open", "\"a\" b",
    # YAML that karr's plain shape has no use for
    "[a, b]", "[]", "[a", "{}", "{a: 1}", "{a", "]", "}", ", a", "|", "|-", ">", ">-", "| x", "a #c", "a # c",
    "#c", "&a x", "*a", "!!str x", "!!str 1", "!x y", "!", "- a", "? a", ": a", "a: b", "a: b: c", "a:", "a :b",
    "a : b", "%x", "%", "@x", "`x`", "---", "...", "--- x", "... x", "x ---",
    # tabs, control and line-break characters, non-ASCII
    "a\tb", "\ta", "a\t", "a\x00b", "a\x07b", "a\x0bb", "a\x0cb", "a\x1bb", "a\x7fb", "a\x85b", "a\x9fb", "a\rb",
    "a\u2028b", "a\u2029b", "a\ufeffb", "\ufeffa", "a\xa0b", "a\xa0", "a\ufffeb", "a\ufffdb", "M\xfcller \xdcbung",
    "a \u2014 b", "done \U0001F600", "\u65e5\u672c",
]

SHAPES = [
    # folded values
    "title: a long title\n  that goes on",
    "title: a long title\n  that goes on\n  and on\nstatus: todo",
    "title: a long title\n      deeper\n  back",
    "title: a   \n  b   \nstatus: todo",
    "title: 'a long title\n  that goes on'",
    "title: 'it''s long\n  and it''s folded'",
    "title: 'ends here\n  '",
    "title: '\n  starts late'",
    "title: 'quote doubled across '\n  ' lines'",
    "title: 'a: b\n  c: d'",
    "title: 'a\n  # not a comment'",
    "title: 'a\nb'",
    "title: 'a\n\n  b'",
    "title: 'a\n  b' c\nstatus: todo",
    "title: a\n\n  b",
    "title: a\n  \n  b",
    "title: a\nb",
    "title: a\n  b: c",
    "title: a\n  b:",
    "title: a\n  b #c",
    "title: a\n  # c",
    "title: a\n  - b",
    "title: a\n  'b'",
    "title: a\n  [b]",
    "title: a\n  true",
    "title: a\n  ---\n  b",
    "title: a\n  ...",
    "title: a\n\tb",
    "title: a\n  b\tc",
    "title: true\n  story",
    "title: 2026\n  12",
    "title: 2026-12-20\n  later",
    # near misses of the two shapes: booleans and date-only timestamps
    "blocked:\n  true",
    "blocked: true\n  story",
    "blocked: tr\n  ue",
    "blocked: false\n  alarm",
    "blocked: 'true'",
    "tags:\n- true\n- false",
    "true: true",
    "created:\n  2026-12-20",
    "created: 2026-12-20\n  later",
    "created: 2026-12\n  -20",
    "created: 2026-2-3",
    "claimed_at: 2026-2-3",
    "created: '2026-12-20'",
    "due: 2026-12-20",
    "tags:\n- 2026-12-20",
    "title:\n  on the next line",
    "title:\n  'quoted on the next line'",
    "title:\n  key: value",
    "created: " + STAMP + "\n  more",
    "id: 1\n  2",
    # tags and other lists
    "tags:\n- a\n- b c",
    "tags:\n  - a\n  - b",
    "tags:\n    - a\n- b",
    "tags:\n- a\n  - b",
    "tags:\n- a\n  b",
    "tags:\n- 'a'\n- 'it''s'",
    "tags:\n- yes\n- on\n- 007\n- 1\n- 1.5\n- null\n- ~\n- 2026-12-20",
    "tags:\n- a: b",
    "tags:\n- a:",
    "tags:\n-a",
    "tags:\n-\n- b",
    "tags:\n- - a",
    "tags:\n- [a]",
    "tags:\n- a #c",
    "tags:\n- a\n\n- b",
    "tags:\n- a\nstatus: todo",
    "tags:\nstatus: todo",
    "tags: a, b",
    "tags: a\n- b",
    "tags:\n- a\ntags:\n- b",
    "blocked:\n- a",
    "- a\n- b",
    # keys and the mapping itself
    "",
    "\n",
    "just text",
    "title: a\n",
    "title: a\n\n",
    "\ntitle: a",
    "title: a\n\nstatus: todo",
    "title: a\ntitle: b",
    "title:a",
    "title:  a",
    "title:\ta",
    "title : a",
    " title: a",
    "  title: a\n  status: todo",
    "id: 1\n title: a",
    "id: 1\n  title: a",
    "a:\n  b: 1",
    "a:\n b: 1\n c: 2",
    "base: &b\n  x: 1\nmore:\n  <<: *b",
    "a: &a x\nb: *a",
    "<<: {a: 1}",
    "<<: x",
    "=: x",
    "'title': a",
    "\"title\": a",
    "my title: a",
    "? title\n: a",
    "1: a",
    "true: a",
    "yes: a",
    "on: a",
    "y: a",
    "null: a",
    "~: a",
    "2026-12-20: a",
    "007: a",
    "a-b_c.d: e",
    "-a: b",
    "- a: b",
    "#title: a",
    "# comment\ntitle: a",
    "title: a # comment",
    "%YAML 1.2\ntitle: a",
    "title: a\n--- \nstatus: b",
    "title: a\n...",
    "title: a\n...\nstatus: b",
    "title: a\n--- b",
    "title: a\n\t",
    "title: a\n  ",
    "title: a\x85status: b",
    "title: a\u2028status: b",
    "title: a\rstatus: b",
    "\ufefftitle: a",
    "t\xeftle: a",
]


@pytest.mark.parametrize("front", SHAPES, ids=ascii)
def test_shapes_give_what_the_full_parser_gives(front):
    fast, full = both(front)
    assert fast == full


@pytest.mark.parametrize("key", ["title", "id", "priority", "status", "claimed_at", "created", "blocked"])
def test_scalars_give_what_the_full_parser_gives(key):
    differ = {}
    for scalar in SCALARS:
        fast, full = both(f"id: 7\n{key}: {scalar}" if key != "id" else f"id: {scalar}")
        if fast != full:
            differ[scalar] = (fast, full)
    assert not differ, f"{len(differ)} differ under `{key}`: {list(differ)!a}"


def test_tag_items_give_what_the_full_parser_gives():
    differ = [s for s in SCALARS if len(set(map(repr, both(f"tags:\n- {s}\n- z")))) != 1]
    assert not differ, f"{len(differ)} differ as tag items: {differ!a}"


def random_front(rng):
    keys = ["id", "title", "status", "priority", "tags", "claimed_by", "blocked", *TIME_KEYS, "x-y", "on", "1"]
    plain = ["a", "Fix it", "todo", "high", "7", "agent-x", STAMP, "'a b'", "'it''s'", "true", "false"]
    odd = [s for s in SCALARS if s]

    def scalar():
        return rng.choice(plain if rng.random() < 0.8 else odd)

    lines = []
    for _ in range(rng.randint(1, 5)):
        key = rng.choice(keys)
        kind = rng.random()
        if key == "tags" and kind < 0.7:
            lines.append("tags:")
            indent = rng.choice(["", "", "", "  "])
            lines += [f"{indent}- {scalar()}" for _ in range(rng.randint(0, 3))]
        elif key in TIME_KEYS and kind < 0.5:
            lines.append(f"{key}: {rng.choice([STAMP, '2026-12-20'])}")
        else:
            lines.append(f"{key}:{rng.choice([' ', ' ', ' ', ' ', '  ', ''])}{scalar()}")
            while rng.random() < 0.25:  # a fold
                if rng.random() < 0.08:
                    lines.append("")
                lines.append(rng.choice(["  ", "  ", "  ", "    ", " ", ""]) + scalar())
    if rng.random() < 0.1:
        lines.append("")
    return "\n".join(lines)


def test_random_front_matter_gives_what_the_full_parser_gives():
    rng = random.Random(20261223)
    differ, taken = [], 0
    for _ in range(500):
        front = random_front(rng)
        fast, full = both(front)
        if fast != full:
            differ.append(front)
        taken += karr._simple_yaml(front + "\n") is not None
    assert not differ, f"{len(differ)} differ, shortest: {sorted(differ, key=len)[:5]!a}"
    assert taken >= 50, f"only {taken} of 500 went the fast way, so little was compared"


USUAL = [
    ("id: 12", {"id": 12}),
    ("id: 0", {"id": 0}),
    ("title: Fix the thing", {"title": "Fix the thing"}),
    ("status: in-progress\npriority: high\nclaimed_by: agent-x",
     {"status": "in-progress", "priority": "high", "claimed_by": "agent-x"}),
    ("title: 'Fix: the thing #2'", {"title": "Fix: the thing #2"}),
    ("title: 'it''s done'", {"title": "it's done"}),
    ("title: a long title\n  that goes on\n  and on", {"title": "a long title that goes on and on"}),
    ("title: 'Fix: a long title\n  that it''s folded'\nstatus: todo",
     {"title": "Fix: a long title that it's folded", "status": "todo"}),
    *[(f"{key}: {STAMP}", {key: STAMP_VALUE}) for key in TIME_KEYS],
    *[(f"{key}: 2026-12-20", {key: date(2026, 12, 20)}) for key in TIME_KEYS],
    ("blocked: true", {"blocked": True}),
    ("blocked: false", {"blocked": False}),
    ("id: 3\nblocked: true\nstatus: todo", {"id": 3, "blocked": True, "status": "todo"}),
    ("tags:\n- ui\n- needs review\nid: 3", {"tags": ["ui", "needs review"], "id": 3}),
    ("id: 3\ntags:\n- ui", {"id": 3, "tags": ["ui"]}),
    ("id: 3\ntitle: x\n", {"id": 3, "title": "x"}),
]


def forbid_full_parser(monkeypatch):
    def forbidden(src):
        raise AssertionError(f"full parser asked for {src!a}")

    monkeypatch.setattr(karr, "_load_yaml", forbidden)


@pytest.mark.parametrize("front, expected", USUAL, ids=[ascii(front) for front, _ in USUAL])
def test_the_usual_shape_needs_no_full_parser(monkeypatch, front, expected):
    forbid_full_parser(monkeypatch)
    meta, body = karr.front_matter(("---\n" + front + "\n---\nbody\n").encode())
    assert canon(meta) == canon(expected) and body == "body"


def test_a_board_of_the_usual_shape_needs_no_full_parser(tmp_path, monkeypatch):
    repo = tmp_path / "usual"
    repo.mkdir()
    git(repo, "init", "-q")
    add_karr_card(repo, 1, "id: 1\ntitle: 'Sort the shelf: by colour,\n  then by size'\nstatus: in-progress\n"
                           f"priority: high\nblocked: true\ncreated: {STAMP}\nupdated: {STAMP}\nstarted: {STAMP}\ntags:\n- shelf\n"
                           f"- paint\nclaimed_by: agent-x\nclaimed_at: {STAMP}\nclass: standard")
    add_karr_card(repo, 2, f"id: 2\ntitle: Water the plants\n  on the sill\nstatus: done\nblocked: false\n"
                           "created: 2026-12-20\ncompleted: 2026-12-21")
    forbid_full_parser(monkeypatch)
    karr._cache.clear()
    cards, bad = karr.read_repo("hub", str(repo))
    assert bad == 0
    by_id = {c["id"]: c for c in cards}
    assert by_id["k1"]["title"] == "Sort the shelf: by colour, then by size"
    assert by_id["k1"]["tags"] == ["shelf", "paint"] and by_id["k1"]["claimedAt"] == STAMP
    assert by_id["k2"]["title"] == "Water the plants on the sill" and by_id["k2"]["column"] == "done"
    assert by_id["k1"]["blocked"] and not by_id["k2"]["blocked"] and by_id["k2"]["created"] == "2026-12-20"


UNUSUAL = [
    'title: "a\\nb"', "title: [a, b]", "title: {a: 1}", "title: |\n  a", "title: >\n  a", "title: a # comment",
    "# comment\ntitle: a", "title: &a x", "title: a\nother: *a", "title: !!str 1", "<<: {a: 1}",
    "title:\n  nested: a", "title: a: b", "title: a:", "title: 'open", "title: 'a' b", "title: a\ntitle: b",
    "title:\ta", "title: a\n...", "title: a\n  b: c", "- a\n- b", "tags:\n- a: b", "title: %a", "title: @a",
    "title: `a`",
    # booleans and dates outside the two shapes the fast path reads
    "blocked: True", "blocked: TRUE", "blocked: False", "blocked: FALSE", "blocked: yes", "blocked: no",
    "blocked: on", "blocked: off", *[f"{key}: 2026-02-30" for key in TIME_KEYS], "created: 2026-13-01",
    "title: 2026-12-20",
]


@pytest.mark.parametrize("front", UNUSUAL, ids=ascii)
def test_an_unusual_shape_goes_to_the_full_parser(monkeypatch, front):
    assert karr._simple_yaml(front + "\n") is None
    asked = []

    def full(src):
        asked.append(src)
        return {"title": "from the full parser"}

    monkeypatch.setattr(karr, "_load_yaml", full)
    meta, _ = karr.front_matter(("---\n" + front + "\n---\nbody\n").encode())
    assert meta == {"title": "from the full parser"} and len(asked) == 1 and asked[0].rstrip("\n") == front


def test_unreadable_cards_stay_counted_and_not_fatal(karr_repo):
    broken = ["title: a: b", "title: a:", "title: 'open", "title: 'a' b", "title: a\n  b: c", "id: 1\n title: a"]
    for number, front in enumerate(broken, start=20):
        add_karr_card(karr_repo, number, front)
    [res] = karr.KarrProvider().read({"hubs": [{"path": str(karr_repo)}]}, Context())
    assert len(res.cards) == 4 and res.error == f"{len(broken)} card(s) could not be read"
