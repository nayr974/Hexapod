"""BRIEF 936: the rest of route 3's memberships judged as the one-word ones were.

personality.md 7.2 (topic pages). 932 judged the members whose stored matched
words are exactly one word (`tools/catch_up_932_one_word_members.py`); 936
extends that tool (`--all-words`) to route 3's other members (`via:
matched`, `pages.MATCH_KINDS`), with the SAME judgement (`page_reads.
plan_matched`), and builds the hold-back into the plan: a `nowhere` row on a
page named for a person the robot knows, whose text names that person, is
`held_back` and stays filed. A one-word member (judged by 932) and a member
the new route filed (`page.match_judged`) are skipped. `--apply` unfiles by
row, nothing deleted, and is idempotent.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from brain.store import Store

from mind import interests, pages, people
from tests.rules import pages_harness as H
from tests.rules.test_932_what_goes_on_a_page_is_judged_by_meaning import (
    Gateway,
    _page,
    _shown,
    _tool,
)


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-936.db") as handle:
        yield handle


def _person_page(store, name: str) -> dict:
    at = H.wall(store)
    state = interests.load(store)
    interests.touch(state, name, source=interests.SOURCE_THEME, ref=f"seed:{name}", now=at,
                    kind=interests.KIND_PERSON)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), name)
    assert entry is not None, name
    page = pages.empty_page(entry[interests.ID_FIELD], name=name)
    page["kind"] = interests.KIND_PERSON
    page["summary"] = f"What I know about {name}."
    pages.save_page(store, page, now=at)
    return page


def _knows(store, name: str) -> None:
    state = people.load(store)
    state.setdefault("people", {})[name.lower()] = {"display": name, "aliases": []}
    assert people.save(store, state)


def _member(store, page: dict, text: str, words: list[str]) -> str:
    at = H.wall(store)
    ref = f"t{H.his_turn(store, text)}"
    live = pages.load_page(store, page["id"])
    assert pages.file(store, live, ref, kind=pages.K_TURN, via=pages.VIA_MATCHED,
                      standing=pages.TOLD, now=at, words=words)
    pages.save_page(store, live, now=at)
    return ref


def _parts(tool: Any) -> tuple[Any, Any]:
    """The 936 members and hold-back; before 936 the tool held only the
    one-word members and no hold-back (so these tests fail on their own
    assertions there)."""
    return (getattr(tool, "other_members", tool.one_word_members),
            getattr(tool, "hold_back", lambda got, _known: got))


def _dry(store, tool: Any, gw: Gateway) -> dict:
    members, hold = _parts(tool)
    known = tool.known_names(store) if hasattr(tool, "known_names") else None
    return hold(asyncio.run(tool.judge(store, gw, members(store))), known)


def _elsewhere(espresso: dict):
    def answer(request):
        ids = _shown(request)
        return {"pages": [{"page": espresso["id"], "words": "espresso"}]
                if espresso["id"] in ids else []}
    return answer


def test_a_two_word_member_about_another_page_is_planned_unfiled(store) -> None:
    work, espresso = _page(store, "Work"), _page(store, "Espresso")
    ref = _member(store, work, "The espresso machine at work makes a fine espresso.",
                  ["work", "machine"])
    tool = _tool()
    got = _dry(store, tool, Gateway(_elsewhere(espresso)))
    assert [(r["ref"], r["page"], r["verdict"]) for r in got["rows"]] == \
        [(ref, work["id"], "elsewhere")]
    assert [(p["ref"], p["page"]) for p in tool.drops(got)] == [(ref, work["id"])]


def test_a_nowhere_row_naming_the_person_on_their_page_is_held_back(store) -> None:
    alec = _person_page(store, "Alec")
    _knows(store, "Alec")
    named = _member(store, alec, "Alec fixed the robot's arm on Sunday.", ["alec", "fixed"])
    other = _member(store, alec, "The robot's arm is fixed now.", ["arm", "fixed"])
    tool = _tool()
    got = _dry(store, tool, Gateway(lambda req: {"pages": []}))
    verdicts = {r["ref"]: r["verdict"] for r in got["rows"]}
    assert verdicts == {named: "held_back", other: "nowhere"}
    assert [p["ref"] for p in tool.drops(got)] == [other]


def test_an_already_judged_one_word_member_is_skipped(store) -> None:
    work = _page(store, "Work")
    one = _member(store, work, "This is going to work.", ["work"])
    two = _member(store, work, "My work at the job is going well.", ["work", "job"])
    routed = _member(store, work, "Work was long and the job was hard.", ["work", "job"])
    assert pages.note_matched(store, {"key": routed, "ref": routed}, [work["id"]],
                              [work["id"]], now=H.wall(store))
    members, _hold = _parts(_tool())
    refs = [m["ref"] for m in members(store)]
    assert refs == [two] and one not in refs and routed not in refs


def test_apply_then_a_second_dry_run_has_nothing_to_do(store, tmp_path, monkeypatch) -> None:
    work, espresso = _page(store, "Work"), _page(store, "Espresso")
    ref = _member(store, work, "The espresso machine at work makes a fine espresso.",
                  ["work", "machine"])
    tool = _tool()
    gw = Gateway(_elsewhere(espresso))
    why_936 = {"why": tool.WHY_936} if hasattr(tool, "WHY_936") else {}
    plan = tool.drops(_dry(store, tool, gw), **why_936)
    assert len(plan) == 1
    first = tool.apply_drops(store, plan, now=H.wall(store))
    assert first["unfiled"] == 1 and first["on_no_page"] == [ref]
    again = tool.apply_drops(store, plan, now=H.wall(store))
    assert again["unfiled"] == 0
    assert tool.drops(_dry(store, tool, gw)) == []
    #: Nothing deleted: the turn is in the store; one `page.unfiled` row, 936's reason.
    assert store.query("turns", where={"id": int(ref[1:])})
    why = [r.get("why") for r in H.events(store, pages.EV_UNFILED) if r.get("ref") == ref]
    assert why == [getattr(tool, "WHY_936", None)]
    #: The CLI's apply refuses a plan whose size is not --expect.
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    assert tool.main(["--apply", "--plan", str(path), "--expect", "2"]) == 2
