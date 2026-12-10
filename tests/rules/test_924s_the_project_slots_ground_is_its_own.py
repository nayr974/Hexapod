"""BRIEF 924 (slot): the project slot's ground is its own, and its answer is kept.

Decision 385 ("Self-fulfillment. Creative pieces, learning, researching
something it's personally interested in"); personality.md 6.1.

The live read of 12-10 08:51Z: the slot was shown 6 interests, 1 taste, 5
open questions and 6 findings, the questions mostly "To ask him about X" and
the newest findings about his job; the pass minted "Clarify notification
system architecture decisions" of kind project citing only his turns, and its
`last_pass` kept no answer because a goal was minted. Here:

(a) the slot's ground leaves out what is held FOR him (a question routed to
    him, a finding he gave or one about a person) and shows its own research
    findings, its open questions about the world and its interests ranked by
    its own engagement with them, the same selection in the nightly pass and
    the idle mind's propose;
(b) the pass row records the slot's value whatever it is (an offer, empty,
    absent), on a pass that minted too;
(c) a `kind: project` in `new` citing only his turns stays an ordinary goal
    and the row says so (not a refusal).

Each test is red on its own assertion on the pre-924 code.
EVERY DAY IS DERIVED FROM A SEEDED ROW (CLAUDE.md, TESTS).
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch
from mind.nightly import Digest as Context

from mind import curiosity, goals, interests, pages, reach_out
from tests.rules import pages_harness as H

TZ = DEFAULT_TZ
SESSION = H.SESSION
SLOT = "project"
HEAD = "For the project slot"
ASK_HIM = "To ask him about Tide pools: when he last went down to the beach"
HIS_JOB = "He builds the notification system for his team at work"
OWN_FINDING = "They sting passing plankton with their tentacles"


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "slot-924.db") as handle:
        yield handle


class Gateway:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.messages: list[list[dict]] = []

    def complete_json(self, messages, schema, *, schema_name="response", max_tokens=None,
                      deadline_s=None, consumer="nightly"):
        self.messages.append(list(messages))
        return self.replies.pop(0) if self.replies else {"new": [], "update": []}


def _turn(store: Any, text: str) -> tuple[int, float]:
    ident = H.his_turn(store, text)
    row = store.query("turns", where={"id": ident}, limit=1)[0]
    return ident, float(epoch(row.get("ts")) or H.wall(store))


def _day(at: float) -> _dt.date:
    return _dt.date.fromisoformat(reach_out.robot_day(at, TZ))


def _night(store: Any, gateway: Gateway, day: _dt.date) -> dict:
    return goals.nightly(store, Context(target_date=day, data={"day_summary": "a day"},
                                        gateway=gateway, session_id=SESSION), day)


def _slot(user: str) -> list[str]:
    lines = user.splitlines()
    head = next(i for i, line in enumerate(lines) if line.startswith(HEAD))
    return lines[head:]


def _pass_rows(store: Any) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": goals.LEDGER_SOURCE},
                                           order="id")
            if (r.get("json") or {}).get("event") == goals.PASS_EVENT]


def _interest(store: Any, subject: str, at: float, *, times: int = 1) -> dict:
    state = interests.load(store)
    for n in range(times):
        interests.touch(state, subject, source=interests.SOURCE_TOPIC, ref=f"t{n + 1}",
                        now=at)
    interests.assign_ids(state)
    interests.save(store, state, now=at)
    entry = interests.find(interests.load(store), subject)
    page = pages.empty_page(entry[interests.ID_FIELD], name=subject)
    pages.save_page(store, page, now=at)
    return page


def _file(store: Any, pid: str, at: float, *members: tuple[str, str, str],
          name: str = "", kind: str = "subject", to_him: bool = False) -> dict:
    """A page carrying `members` as `(ref, kind, standing)`, as the live
    store holds them (`slot_diag_924`); `to_him` adds the kept link 175 of
    the live store's 354 pages carry to his page (`source` shared)."""
    page = pages.load_page(store, pid) or pages.empty_page(pid, name=name or pid, kind=kind)
    for ref, mkind, standing in members:
        assert pages.file(store, page, ref, kind=mkind, via=pages.VIA_KEY,
                          standing=standing, now=at), (pid, ref)
    if to_him:
        page["links"] = [{"to": pages.PRIMARY, "name": "Ryan", "source": "shared",
                          "why": "the same row is filed under both", "refs": ["fact.x"],
                          "strength": 2.0, "at": page.get("at")}]
    pages.save_page(store, page, now=at)
    return page


def _found(n: int, tag: str) -> list[tuple[str, str, str]]:
    return [(f"tool_calls:{tag}{i}", pages.K_READ, pages.FOUND) for i in range(n)]


# ------------------------------------------------------- (a) its own ground


def test_the_slot_leaves_out_his_question_and_his_job_and_shows_its_own_finding(store):
    turn, at = _turn(store, "the weather was grey all day")
    _interest(store, "Tide pools", at)
    # A question held FOR him: a page's gap routed to him.
    assert curiosity.add(store, ASK_HIM, now=at, resolve_via="asked", origin="page")["key"]
    # A finding about his job: a page question about him that he answered.
    his = curiosity.add(store, "About Ryan: what does his team build at work?", now=at,
                        about="Ryan", resolve_via="search", origin="page")["key"]
    curiosity.resolve(store, his, HIS_JOB, now=at, via="asked", source=f"turn:{turn}",
                      tell=False)
    # One of its own research findings: looked up on the web.
    own = curiosity.add(store, "How do sea anemones catch their food?", now=at)["key"]
    curiosity.resolve(store, own, OWN_FINDING, now=at, via="search",
                      source="https://example.org/anemones", tell=False)
    _file(store, "sea-anemones", at, (own, pages.K_CURIOSITY, pages.FOUND),
          *_found(1, "anemone"))
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    slot = "\n".join(_slot(gateway.messages[0][1]["content"]))
    assert "To ask him about" not in slot, slot
    assert HIS_JOB not in slot, slot
    assert OWN_FINDING in slot, slot


def test_the_idle_slot_ranks_its_interests_by_its_own_engagement_as_the_night_does(store):
    turn, at = _turn(store, "the weather was grey all day")
    # The stronger interest by charge, never researched.
    _interest(store, "Mountain bikes", at, times=3)
    # The weaker by charge, with its own research kept on its page.
    owls = _interest(store, "Barn owls", at)
    for n in range(3):
        assert pages.file(store, owls, f"tool_calls:{900 + n}", kind=pages.K_READ,
                          via=pages.VIA_KEY, standing=pages.FOUND, now=at)
    pages.save_page(store, owls, now=at)
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    night = _slot(gateway.messages[0][1]["content"])
    pass_ = goals.prepare_propose(store, at, want=f"t:{turn}", session=SESSION, tz=TZ)
    assert pass_ is not None
    idle = _slot(pass_.user)
    mine = idle[idle.index("My interests:") + 1:idle.index("My tastes:")]
    # Planning's definition: only an interest it WORKED; the stronger charge
    # of one it never worked shows nothing.
    assert ["Barn owls" in line for line in mine] == [True], idle
    assert idle == night, (idle, night)


# ---------------------------------------------------- (b) the answer is kept


def test_an_empty_slot_is_recorded_as_empty_on_a_pass_that_minted_a_goal(store):
    turn, at = _turn(store, "I want to fix the squeaky hinge on the back door")
    out = _night(store, Gateway({"new": [{
        "title": "Find out what quiets a squeaky door hinge", "kind": "practice",
        "cites": [f"t{turn}"], "about": "world",
        "next_step": "Look up what quiets a squeaky hinge"}], "update": [], SLOT: []}),
        _day(at))
    assert out["minted"] == 1, out
    last = goals.load(store)["last_pass"]
    assert (last.get("project_slot") or {}).get("value") == "empty", last
    rows = _pass_rows(store)
    assert rows[-1]["project_slot"]["value"] == "empty", rows[-1]


# ------------------------------------------- (c) his errand stays ordinary


def test_a_new_project_citing_only_his_turns_is_an_ordinary_goal_and_the_row_says_so(store):
    turn, at = _turn(store, "we need to sort out the notification system architecture")
    title = "Clarify notification system architecture decisions"
    _night(store, Gateway({"new": [{
        "title": title, "kind": "project", "cites": [f"t{turn}"], "about": "him",
        "next_step": "Recall what he said about the notification system"}],
        "update": [], SLOT: []}), _day(at))
    made = [g for g in goals.load(store)["goals"] if g.get("title") == title]
    assert len(made) == 1, goals.load(store)["goals"]
    row = _pass_rows(store)[-1]
    kept = row.get("project_ordinary") or []
    assert [k.get("goal") for k in kept] == [made[0]["id"]], row
    assert kept[0]["why"] == "own_grown", kept
    assert not any(r.get("goals") for r in store.query(
        "ledger", where={"source": goals.LEDGER_SOURCE})
        if (r.get("json") or {}).get("event") == goals.REFUSED_EVENT)


# ------------------------------------- the live read of 12-10 (slot_diag_924)


def test_a_worked_interest_whose_page_shares_a_row_with_his_is_still_its_ground(store):
    """Live fault (1): 175 of 354 pages keep a link to his page (a fact filed
    under both), so "linked to him" left all six interests out."""
    turn, at = _turn(store, "the weather was grey all day")
    _interest(store, "Barn owls", at)
    _file(store, "barn-owls", at, *_found(4, "owl"), to_him=True)
    _interest(store, "Allison's spreadsheet", at)
    _file(store, "allison-s-spreadsheet", at, (f"turn:{turn}", "turn", "told"),
          ("fact.allison.sheet", "fact", "told"), to_him=True)
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    slot = _slot(gateway.messages[0][1]["content"])
    mine = slot[slot.index("My interests:") + 1:slot.index("My tastes:")]
    assert len(mine) == 1 and "Barn owls" in mine[0], slot


def test_a_camera_noticing_is_not_an_open_question_of_its_own(store):
    """Live fault (2): "a yellow cable he just picked up", origin
    `subconscious`, its triggers the scene's classes and verbs, citing a
    perception row, `about` empty, passed as a question about the world."""
    _turn_id, at = _turn(store, "the weather was grey all day")
    seen = curiosity.add(store, "a yellow cable he just picked up", now=at, ephemeral=True,
                         origin="subconscious", triggers={"verbs": [], "classes": ["cable"]},
                         cites=[{"table": "ledger", "id": 7}])["key"]
    world = curiosity.add(store, "How long can a barn owl hold a mouse in its beak?",
                          now=at, resolve_via="search", origin="page")["key"]
    _file(store, "barn-owl-hunting", at, (seen, pages.K_CURIOSITY, pages.THOUGHT),
          (world, pages.K_CURIOSITY, pages.THOUGHT), *_found(2, "hunt"))
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    slot = "\n".join(_slot(gateway.messages[0][1]["content"]))
    assert "a yellow cable he just picked up" not in slot, slot
    assert "How long can a barn owl hold a mouse" in slot, slot


def test_a_page_question_about_his_work_or_his_people_is_not_its_own(store):
    """Live fault (3): "About AI access and limitations: ..." and "About
    Alec/Alex: ...", origin `page`, route `search`, `about` empty: on a
    subject page holding his rows, or on no page at all."""
    turn, at = _turn(store, "the token limits at work are killing me")
    work = curiosity.add(store, "About AI access and limitations: Where did the "
                         "'ran out of tokens' claim originate?", now=at,
                         resolve_via="search", origin="page")["key"]
    _file(store, "ai-access-and-limitations", at, (work, pages.K_CURIOSITY, pages.THOUGHT),
          (f"turn:{turn}", "turn", "told"), *_found(1, "ai"))
    curiosity.add(store, "About Alec/Alex: Is the 'take over' worry a genuine concern?",
                  now=at, resolve_via="search", origin="page")
    owl = curiosity.add(store, "About American Barn Owl: What diet details were listed "
                        "in the overview?", now=at, resolve_via="search",
                        origin="page")["key"]
    _file(store, "american-barn-owl", at, (owl, pages.K_CURIOSITY, pages.THOUGHT),
          *_found(2, "abo"))
    gateway = Gateway({"new": [], "update": [], SLOT: []})
    _night(store, gateway, _day(at))
    slot = "\n".join(_slot(gateway.messages[0][1]["content"]))
    assert "AI access and limitations" not in slot, slot
    assert "Alec/Alex" not in slot, slot
    assert "About American Barn Owl" in slot, slot


# --------------------------------------------------------------- the rider


def test_no_structured_call_sends_a_presence_penalty():
    """Rider (binding): a JSON call never carries THINKING's presence
    penalty (live 1.5), nor one the console sets on a group."""
    from brain.gateway.gateway import _body
    from brain.gateway.types import JsonRequest, TierConfig
    from brain.turn import sampling

    tier = TierConfig(base_url="http://127.0.0.1:9000", served_model_name="tier-x")
    sampling.install_groups({"judging": {"presence_penalty": 1.2},
                             "thinking": {"presence_penalty": 1.5}})
    try:
        for work in sampling.GROUPS:
            req = JsonRequest(tier="b", priority=1, deadline_s=1.0, schema={"type": "object"},
                              messages=[{"role": "user", "content": "x"}],
                              **sampling.request_kwargs(work))
            body = _body(tier, req, stream=False)
            assert not body.get("presence_penalty"), (work, body.get("presence_penalty"))
    finally:
        sampling.install_groups({})
