"""BRIEF 669: asked what it remembers of him, it answers.

2026-11-28 00:20:15Z: `recall_memory(about="Ryan", depth=..., query=...)`
was refused with "I keep no page on 'Ryan'; search with query instead", and
on his next turn ("But what did you recall?") the robot recited it: "The
search came up empty on a page for you. It says it keeps no page called
Ryan". Amended on Ryan's word ("shouldn't a person have a page?"):

1. HE HAS A PAGE, a profile and not a pile. It is minted like any person's of
   standing, and its filing rule (`pages.HIS_PAGE_KINDS`) admits only rows
   about him as a person: the facts keyed to him (`fact.<him>.*`), filed by
   key, and a fact the matcher puts there as a candidate for the card writer
   to keep or not. Never a turn he spoke, a moment he was in, a day, a goal,
   a finding or a question: those stay under their subjects. It is read like
   any page; until its first card it answers from his standing facts and his
   subjects' cards. One idempotent backfill files the `fact.<him>.*` rows
   that already exist.
2. Every memory-tool `SchemaError` is an instruction about the next call,
   never a first-person sentence; an unknown page with a usable `about` is
   turned into the search the refusal used to ask for.
3. One prompt line, beside 645's: no pages, searches, queries, entries or
   "it says"; nothing found is "I don't remember", in its own words.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from brain.store import Store
from brain.tools import memory as memory_tool
from brain.turn import late_context

from mind import interests, nightly, page_cards, pages
from tests.rules import pages_harness as H

ROOT = Path(__file__).resolve().parents[2]
COFFEE = "Ryan drinks coffee, not tea"
DESK = "Ryan works from a standing desk"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "669.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _clean_registry():
    before = list(nightly.FACULTIES)
    yield
    nightly.FACULTIES[:] = before


def _subject_with_card(store, topic: str, gist: str, at: float) -> str:
    """A subject page of his life, with a card already written (the reader's
    test: the card writer's own arms are landing 3's)."""
    turn = H.his_turn(store, f"I have been thinking about {topic}")
    state = interests.load(store)
    interests.touch(state, topic, source=interests.SOURCE_THEME, ref=f"turn:{turn}", now=at)
    interests.save(store, state, now=at)
    pid = str(interests.find(interests.load(store), topic)[interests.ID_FIELD])
    page = pages.load_page(store, pid) or pages.empty_page(pid, name=topic)
    page.update(name=topic, gist=gist, card_at=pages.iso(at))
    pages.save_page(store, page, now=at)
    return pid


# ------------------------------------------------------- (1) his page


def test_his_page_is_minted_and_a_fact_keyed_to_him_files_to_it(store) -> None:
    """MUTATION: put `pid == PRIMARY` back in `mint_refusal`."""
    key = H.told_fact(store, "Ryan", COFFEE, kind="pref")

    page = pages.load_page(store, pages.PRIMARY)
    assert page is not None and page["kind"] == interests.KIND_PERSON
    assert H.refs(page, held=pages.HELD_KEPT) == {key}
    entry = interests.by_id(interests.load(store), pages.PRIMARY)
    assert entry is not None and entry[interests.KIND_FIELD] == interests.KIND_PERSON
    assert pages.lookup(store, "Ryan")["id"] == pages.PRIMARY

    at = H.wall(store)
    H.run_pages(store, at)
    assert H.refs(pages.load_page(store, pages.PRIMARY)) == {key}, "filed once"


def test_a_turn_of_his_about_another_subject_does_not_file_to_his_page(store) -> None:
    """THE FILING RULE: his page takes facts only. MUTATION: drop the
    `HIS_PAGE_KINDS` guard in `pages.file`."""
    at = H.wall(store)
    key = H.told_fact(store, "Ryan", COFFEE, kind="pref")
    turn = H.his_turn(store, "Ryan here: my Tofino trip is booked for March")
    state = interests.load(store)
    interests.touch(state, "Tofino trip", source=interests.SOURCE_THEME,
                    ref=f"turn:{turn}", now=at)
    interests.save(store, state, now=at)

    H.run_pages(store, at)

    page = pages.load_page(store, pages.PRIMARY)
    assert H.refs(page) == {key}
    assert pages.file(store, page, f"t{turn}", kind=pages.K_TURN, via=pages.VIA_MATCHED,
                      standing=pages.TOLD, now=at) is False
    assert pages.file(store, page, "l1", kind=pages.K_MOMENT, via=pages.VIA_KEY,
                      standing=pages.THOUGHT, now=at) is False
    assert not [r for r in H.events(store, pages.EV_FILED)
                if r["page"] == pages.PRIMARY and r["ref"] != key]


def test_the_writer_writes_his_card_under_the_usual_refusals(store) -> None:
    at = H.wall(store)
    H.told_fact(store, "Ryan", COFFEE, kind="pref", run_id="run-a")
    H.told_fact(store, "Ryan", DESK, kind="life", run_id="run-b")
    reply = H.card_reply(known=[("He drinks coffee, not tea", [COFFEE]),
                                ("He works standing", [DESK]),
                                ("He is a doctor", ["!r99"])],
                         gist="Ryan: drinks coffee, works standing", gist_from=(1, 2),
                         summary="Ryan drinks coffee and works at a standing desk.",
                         summary_from=(1, 2))

    out = H.night(store, at, H.Gateway(reply))

    assert pages.PRIMARY in out["written"], out
    page = pages.load_page(store, pages.PRIMARY)
    assert [k["text"] for k in page["known"]] == ["He drinks coffee, not tea",
                                                  "He works standing"]
    assert page["run"]["lines_uncited"] == 1
    assert page_cards.has_card(page)


def test_recall_about_him_is_ok_before_and_after_the_first_card(store) -> None:
    """The 2026-11-28 call, with and without depth. MUTATION: drop the
    `_recall_him` branch in `recall_memory`."""
    at = H.wall(store)
    H.told_fact(store, "Ryan", COFFEE, kind="pref", run_id="run-a")
    H.told_fact(store, "Ryan", DESK, kind="life", run_id="run-b")
    _subject_with_card(store, "his guitar", "his guitar: a sunburst Telecaster", at)

    for args in ({"about": "Ryan"}, {"about": "Ryan", "depth": "card"},
                 {"about": "Ryan", "depth": "rows", "query": "coffee"},
                 {"about": "ryan", "depth": "history"}):
        got = H.call(store, "recall_memory", args)
        assert got["ok"] is True and "error" not in got, (args, got)
        text = "\n".join(got["memories"])
        assert COFFEE in text, (args, got)
        if "query" not in args:
            assert DESK in text and "Telecaster" in text, (args, got)
    ranked = H.call(store, "recall_memory", {"about": "Ryan", "query": "coffee"})
    assert ranked["memories"][0].endswith(COFFEE), ranked

    his = H.card_reply(known=[("He drinks coffee, not tea", [COFFEE])],
                       gist="Ryan: a coffee drinker", summary="Ryan drinks coffee.")
    guitar = H.card_reply(known=[("He has been thinking about it", ["his guitar"])],
                          gist="his guitar: a sunburst Telecaster",
                          summary="He has been thinking about his guitar.")

    def reply(messages):
        rows = H.shown_rows(messages).values()
        return (his if any(COFFEE in r for r in rows) else guitar)(messages)

    H.night(store, at, H.Gateway(*[reply] * 4))
    assert page_cards.has_card(pages.load_page(store, pages.PRIMARY))

    for args in ({"about": "Ryan"}, {"about": "Ryan", "depth": "card"}):
        got = H.call(store, "recall_memory", args)
        assert got["ok"] is True and "error" not in got, (args, got)
        assert got["page"] == "Ryan"
        assert "Ryan: a coffee drinker" in got["memories"][0], got


def test_the_console_lists_his_page_with_peoples(store) -> None:
    from brain.console import pages_views

    H.told_fact(store, "Ryan", COFFEE, kind="pref")
    H.told_fact(store, "Allison", "Allison is his partner")

    listed = {p["id"]: p["kind"] for p in pages_views.pages(store)["pages"]}

    assert listed[pages.PRIMARY] == listed["allison"] == interests.KIND_PERSON


def _old_fact(store, slug: str, text: str) -> str:
    """A `fact.<him>.*` row as one written before this brief: in `state`,
    and filed to no page."""
    key = f"fact.ryan.pref.{slug}"
    store.set("state", key, {"json": {"who": "Ryan", "kind": "pref", "fact": text,
                                      "at": "2026-11-01T12:00:00Z"}},
              writer="test")
    return key


def test_the_backfill_files_his_old_facts_once(store) -> None:
    """MUTATION: drop the done-row check (the second run then logs again)."""
    keys = {_old_fact(store, "coffee", COFFEE), _old_fact(store, "desk", DESK)}
    before = H.raw_rows(store)
    at = H.wall(store)

    first = pages.backfill_primary(store, now=at)
    second = pages.backfill_primary(store, now=at + 60)

    assert first["filed"] == 2 and first["done"] is False, first
    assert second == {"ok": True, "filed": 0, "done": True}, second
    assert H.refs(pages.load_page(store, pages.PRIMARY)) == keys
    logged = [r["json"] for r in store.query("ledger", where={"source": pages.LEDGER_SOURCE})
              if (r.get("json") or {}).get("event") == pages.BACKFILL_EVENT]
    assert [r["filed"] for r in logged] == [2]
    after = H.raw_rows(store)
    for key in keys:
        assert after["state"][key] == before["state"][key], "nothing moved"
    H.unchanged({**before, "state": {k: before["state"][k] for k in keys}},
                {**after, "state": {k: after["state"][k] for k in keys}})


def test_the_backfill_makes_his_old_subject_page_his_person_page(store) -> None:
    """The live store's shape (read 2026-11-28): a `ryan` SUBJECT entry and
    page, minted 11-20 by a fact keyed under a question's subject. The
    backfill files to that entry and makes it his person page; what it held
    stays (nothing moved or deleted)."""
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, "Ryan", source=interests.SOURCE_FILED, ref="fact.ryan.x.y",
                    now=at, ident="ryan", kind=interests.KIND_SUBJECT)
    interests.save(store, state, now=at)
    page = pages.empty_page("ryan", name="Ryan")
    assert pages.file(store, page, "fact.ryan.x.y", kind=pages.K_FACT, via=pages.VIA_KEY,
                      standing=pages.TOLD, now=at)
    pages.save_page(store, page, now=at)
    key = _old_fact(store, "coffee", COFFEE)

    assert pages.backfill_primary(store, now=at)["filed"] == 1

    page = pages.load_page(store, pages.PRIMARY)
    assert page["kind"] == interests.KIND_PERSON
    assert interests.by_id(interests.load(store), "ryan")[interests.KIND_FIELD] \
        == interests.KIND_PERSON
    assert H.refs(page) == {"fact.ryan.x.y", key}


# ---------------------------------------------- (2) refusals as instructions


def test_an_unknown_page_with_a_usable_about_turns_into_a_query(store) -> None:
    H.told_fact(store, "Allison", "Allison and Ryan are planning a trip to Tofino")

    got = H.call(store, "recall_memory", {"about": "Tofino", "depth": "card"})

    assert got["ok"] is True and "error" not in got, got
    assert any("Tofino" in line for line in got["memories"]), got


FIRST_PERSON = re.compile(r"\b(?:I|I'm|I've|I'd|me|my|mine|we|our|us)\b")
NEXT_CALL = re.compile(r"\b(?:give|leave|call|recall|forget|use|name|swap|narrow)\b")


def _messages() -> list[str]:
    """Every `SchemaError` raised in the memory tools, its constant words
    with `{}` for a value."""
    tree = ast.parse((ROOT / "brain/src/brain/tools/memory.py").read_text())

    def words(node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "{}"
                           for v in node.values)
        if isinstance(node, ast.BinOp):
            left, right = words(node.left), words(node.right)
            return (left or "{}") + (right or "{}")
        return None

    out = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                and getattr(node.exc.func, "id", "") == "SchemaError" and node.exc.args):
            got = words(node.exc.args[0])
            if got is not None:
                out.append(got)
    from brain.tools.registry import UNKNOWN_ARGUMENT

    return [*out, UNKNOWN_ARGUMENT]


def test_every_memory_schema_error_is_an_instruction_about_the_next_call() -> None:
    found = _messages()
    assert len(found) >= 20, found
    for text in found:
        assert not FIRST_PERSON.search(text), text
        assert NEXT_CALL.search(text), text


@pytest.mark.parametrize("args, part", [
    ({}, "query is required"),
    ({"query": "x", "since": "2026-09-02", "until": "2026-09-01"}, "until is before since"),
    ({"query": "x", "depth": "card"}, "depth needs about"),
    ({"about": "Allison", "depth": "card", "kind": "fact"}, "leave kind out"),
])
def test_the_refusals_a_call_reads_are_the_instructions(store, args, part) -> None:
    got = H.call(store, "recall_memory", args)

    assert got["ok"] is False and part in got["error"], got
    assert not FIRST_PERSON.search(got["error"]) and NEXT_CALL.search(got["error"]), got


# ------------------------------------------------------- (3) the prompt line


def test_the_prompt_line_is_present_beside_645s() -> None:
    line = late_context.NOT_THE_MACHINERY
    for word in ("pages", "searches", "queries", "entries", '"it says"', "don't remember"):
        assert word in line, word
    #: The 669 follow-up bench (turn 0, 1 of 3 after): "never speak of it"
    #: read as "don't use it"; the reply announced a look and took none. The
    #: line says to use the tools, silently, with no line before the call.
    assert "Use your memory tools" in line and "silently" in line
    assert "no line before it" in line
    assert line in (ROOT / "prompts/TOOLS.md").read_text()
    for frame in (late_context.TAIL_FRAME, late_context.FOLD_FRAME):
        assert late_context.NOT_A_SUBJECT in frame and line in frame
    assert memory_tool  # the tool family the line speaks for
