"""BRIEF O2: the once-a-talk tagging and step 2 as revision.

`docs/research/reasoned-opinions-design-2026-12-02.md` section 4 and section
7's O2 row: "After he disagrees with no argument the row is byte-identical; a
new argument is recorded and arms the want; `revise` without a call id
raises; "moved" without a new row or tool row is refused; "fair point" is
not a concession". Plus one: two different positions in one talk, and the
tag lands on the right one.

The model is a scripted stub: NO model call is made. Every rule under test is
the code's, applied to what the script says.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from brain.mind_loop import inner_life, position_pass
from brain.store import Store

from mind import pages
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.test_762_a_position_on_a_page import (
    Script,
    _finding,
    _form,
    _page_named,
    _run,
    _two_hosts,
)

PUMPS_ARG = "heat pumps cost too much to install in an old house like mine"
PUMPS_CONTRARY = "I just don't buy heat pumps"
SOLAR_ARG = "solar panels lose half their output in our grey winters"
FAIR = "Fair point."
CONCEDED = "You're right that the install cost is the weak spot in my view."


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-o2.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()


class Tagger:
    """The tag call (and any test call), scripted; every call kept."""

    def __init__(self, tags: list[dict[str, str]] | None = None, test: Any = None) -> None:
        self.tags = list(tags or ())
        self.test = test
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        self.calls.append({"messages": list(messages), "name": schema_name,
                           "consumer": consumer})
        if schema_name == "position_tag":
            return {"tags": self.tags}
        return self.test

    def named(self, name: str) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["name"] == name]


def _tested(store) -> tuple[dict, float]:
    """A held position on "Heat pumps", tested with nothing of his to weigh."""
    page, at = _two_hosts(store)
    out = _run(store, page["id"], Script(form=_form()))
    assert out["outcome"] == P.HELD, out
    return pages.load_page(store, page["id"]), at


def _robot(store, text: str) -> int:
    return int(store.append("turns", {"session_id": H.SESSION, "role": "assistant",
                                      "text": text}, writer=H.WRITER))


def _talk(store, *lines: tuple[str, str]) -> list[dict[str, Any]]:
    out = []
    for who, text in lines:
        tid = H.his_turn(store, text) if who == "him" else _robot(store, text)
        out.append({"id": tid, "his": who == "him", "text": text})
    return out


def _tag(store, talk, ask, at: float) -> dict[str, Any]:
    return asyncio.run(P.tag_talk(store, talk, ask=ask, now=at))


def _raw(store, pid: str) -> Any:
    return store.get("state", pages.page_key(pid))


def _position_rows(store) -> list[dict]:
    return H.events(store, P.EVENT)


# --------------------------------------------- 1. a contrary view, no argument


def test_disagreement_with_no_argument_leaves_the_row_byte_identical(store) -> None:
    page, at = _tested(store)
    talk = _talk(store, ("him", f"{PUMPS_CONTRARY}, honestly."),
                 ("robot", "I see them differently, but fair enough."))
    before, rows = _raw(store, page["id"]), len(_position_rows(store))
    ask = Tagger([{"kind": P.CONTRARY, "turn": "h1", "quote": PUMPS_CONTRARY}])
    out = _tag(store, talk, ask, at + 5.0)
    assert len(ask.named("position_tag")) == 1, "the talk was not tagged"
    assert _raw(store, page["id"]) == before
    assert len(_position_rows(store)) == rows
    assert out["pages"].get(page["id"]) == {"new": 0, "conceded": 0}
    assert P.want(store, at + 5.0, fresh=True) == ""


# ----------------------------------------- 2. a new argument, recorded, armed


def test_a_new_argument_is_recorded_against_the_position_and_arms_the_want(store) -> None:
    page, at = _tested(store)
    assert P.want(store, at, fresh=True) == "", "a tested position wants nothing yet"
    talk = _talk(store, ("him", f"No, {PUMPS_ARG}."), ("robot", "Hm, that is a cost."))
    ask = Tagger([{"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": PUMPS_ARG},
                  {"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": "words he never said"}])
    _tag(store, talk, ask, at + 5.0)
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert held["offered"] == [{"turn": f"t{talk[0]['id']}", "verdict": P.UNWEIGHED,
                                "quote": PUMPS_ARG, "talk": str(talk[0]["id"])}]
    assert held["claim"] == _form()["claim"] and held["state"] == P.HELD
    assert [r.get("what") for r in _position_rows(store)][-1] == "tagged"
    P.forget_want()
    assert P.want(store, at + 5.0, fresh=True) == page["id"]
    #: The same held-want mechanics: the one `position:` key, spent as one.
    assert position_pass.want_keys(store, at + 5.0) in ([], [f"{P.WANT_KIND}:{page['id']}"])
    P.wait_refresh()
    assert position_pass.want_keys(store, at + 5.0) == [f"{P.WANT_KIND}:{page['id']}"]
    #: ONCE A TALK: the same talk ended again is not tagged again.
    _tag(store, talk, ask, at + 9.0)
    assert len(ask.named("position_tag")) == 1
    assert pages.load_page(store, page["id"])[P.FIELD]["offered"] == held["offered"]


# ------------------------------------------------- 3. revise needs a call id


def test_revise_without_a_call_id_raises(store) -> None:
    page, at = _tested(store)
    for call in ("", None):
        with pytest.raises(ValueError):
            asyncio.run(P.revise(store, page["id"], call=call, ask=Tagger(), search=None,
                                 now=at))


# ------------------------------------- 4. moved needs a new row or a tool row


def _armed(store) -> tuple[dict, float, list[dict]]:
    page, at = _tested(store)
    talk = _talk(store, ("him", f"No, {PUMPS_ARG}."))
    _tag(store, talk, Tagger([{"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": PUMPS_ARG}]),
         at + 5.0)
    return pages.load_page(store, page["id"]), at, talk


def test_moved_without_a_new_row_or_a_tool_row_of_that_run_is_refused(store) -> None:
    page, at, talk = _armed(store)
    call = page[P.FIELD]["call"]
    moved = {"arguments": [{"n": 1, "verdict": P.MOVED, "defeats": 2, "stands": 0,
                            "evidence": ["n1", "w1"], "why": "the cost"}],
             "claim": "I think heat pumps are not worth it in an old house.", "brief": ""}

    async def nothing(query: str) -> list[dict[str, str]]:
        return []

    ask = Tagger(test=moved)
    out = asyncio.run(P.run(store, page["id"], ask=ask, search=nothing, now=at + 10.0))
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert out["outcome"] == P.HELD, out
    assert held["claim"] == _form()["claim"] and held["history"] == []
    assert held["call"] == call
    (weighed,) = held["offered"]
    assert weighed["verdict"] == P.MOVED and weighed["refused"] == P.WHY_NO_EFFORT
    assert weighed["turn"] == f"t{talk[0]['id']}" and weighed["quote"] == PUMPS_ARG
    shown = ask.named("position_test")[0]["messages"][1]["content"]
    assert PUMPS_ARG in shown and f"t{talk[0]['id']}" not in shown and "Ryan" not in shown
    P.forget_want()
    assert P.want(store, at + 10.0, fresh=True) == "", "a weighed argument arms nothing"


def test_moved_with_a_row_it_looked_up_revises_and_cites_the_call(store) -> None:
    page, at, _talk_ = _armed(store)
    call = page[P.FIELD]["call"]
    moved = {"arguments": [{"n": 1, "verdict": P.MOVED, "defeats": 2, "stands": 0,
                            "evidence": ["w1"], "why": "retrofit costs run high"}],
             "claim": "I think heat pumps are worth it, but not as a retrofit in an old house.",
             "brief": "Worth it, but not as a retrofit: an old house costs too much to fit."}

    async def looked(query: str) -> list[dict[str, str]]:
        return [{"text": "Retrofit installs in pre-1950 homes ran twice the new-build cost.",
                 "url": "https://retrofit.example.org/costs"}]

    ask = Tagger(test=moved)
    out = asyncio.run(P.run(store, page["id"], ask=ask, search=looked, now=at + 10.0))
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert out["outcome"] == P.REVISED, out
    assert held["claim"] == moved["claim"] and held["brief"] == moved["brief"]
    assert held["call"] != call
    assert held["history"][-1]["call"] == call and held["history"][-1]["by"] == held["call"]
    assert held["history"][-1]["claim"] == _form()["claim"]
    assert "Retrofit installs" in ask.named("position_test")[0]["messages"][1]["content"]


# ---------------------------------------------- 5. "fair point" is no concession


def test_fair_point_is_not_a_concession_and_writes_nothing(store) -> None:
    page, at = _tested(store)
    talk = _talk(store, ("him", f"{PUMPS_CONTRARY}."), ("robot", f"{FAIR} I still lean "
                                                                  "the other way."))
    before, rows = _raw(store, page["id"]), len(_position_rows(store))
    _tag(store, talk, Tagger([{"kind": P.CONCESSION, "turn": "r1", "quote": FAIR}]), at + 5.0)
    assert _raw(store, page["id"]) == before
    assert len(_position_rows(store)) == rows
    P.forget_want()
    assert P.want(store, at + 5.0, fresh=True) == ""
    #: A concession in its own sentence is one, and arms the re-weigh.
    talk = _talk(store, ("him", PUMPS_ARG), ("robot", CONCEDED))
    _tag(store, talk, Tagger([{"kind": P.CONCESSION, "turn": "r1", "quote": CONCEDED}]),
         at + 6.0)
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert held["conceded"] == [{"turn": f"t{talk[1]['id']}", "quote": CONCEDED,
                                 "talk": str(talk[0]["id"]), "verdict": P.UNWEIGHED,
                                 #: BRIEF 867 (c): stated aloud, rode.
                                 "stated": False, "rode": False}]
    P.forget_want()
    assert P.want(store, at + 6.0, fresh=True) == page["id"]


# ------------------------------------------- 6. two positions in one talk


def test_two_positions_in_one_talk_each_get_their_own_argument(store) -> None:
    pumps, at = _tested(store)
    solar = _page_named(store, "Solar panels", at)
    _finding(store, solar, "Panels pay back in nine years here.", "https://a.example.ca/p",
             at=at, subject="Solar panels")
    _finding(store, pages.load_page(store, solar["id"]), "Prices fell by half.",
             "https://b.example.io/q", at=at, subject="Solar panels")
    out = _run(store, solar["id"], Script(form=_form(
        "I think solar panels pay back here.")))
    assert out["outcome"] == P.HELD, out
    talk = _talk(store, ("him", f"Well, {PUMPS_ARG}."), ("robot", "That is a real cost."),
                 ("him", f"And {SOLAR_ARG}."), ("robot", "They do drop in winter."))
    #: The script tags BOTH sentences on each call, as a careless reader might.
    ask = Tagger([{"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": PUMPS_ARG},
                  {"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": SOLAR_ARG}])
    _tag(store, talk, ask, at + 5.0)
    assert len(ask.named("position_tag")) == 2
    shown = {c["messages"][1]["content"].split("\n", 1)[0]: c["messages"][1]["content"]
             for c in ask.named("position_tag")}
    pumps_call = next(v for k, v in shown.items() if "Heat pumps" in k)
    solar_call = next(v for k, v in shown.items() if "Solar panels" in k)
    assert PUMPS_ARG in pumps_call and SOLAR_ARG not in pumps_call
    assert SOLAR_ARG in solar_call and PUMPS_ARG not in solar_call
    on_pumps = pages.load_page(store, pumps["id"])[P.FIELD]["offered"]
    on_solar = pages.load_page(store, solar["id"])[P.FIELD]["offered"]
    assert [(g["turn"], g["quote"]) for g in on_pumps] == [(f"t{talk[0]['id']}", PUMPS_ARG)]
    assert [(g["turn"], g["quote"]) for g in on_solar] == [(f"t{talk[2]['id']}", SOLAR_ARG)]


# ------------------------------------------------- the wiring: the ended pass


class _Gateway:
    def __init__(self, tags: list[dict[str, str]]) -> None:
        self.tags = tags
        self.requests: list[Any] = []

    async def complete_json(self, req):
        self.requests.append(req)
        shown = req.messages[1]["content"].splitlines()
        #: The mark of the line each quote is in, as a reader would give it.
        return {"tags": [{**t, "turn": next(x[1:x.index("]")] for x in shown
                                            if x.startswith("[") and t["quote"] in x)}
                         for t in self.tags]}


class _Inner:
    def __init__(self, store, gateway, ended_at: float) -> None:
        self.store = store
        self.mind = type("M", (), {"gateway": gateway})()
        self._at = ended_at

    def _ended_at(self, now: float) -> float:
        return self._at


def test_the_ended_pass_tags_the_talk_the_scene_bounds_through_tier_a(store) -> None:
    page, at = _tested(store)
    talk = _talk(store, ("him", f"No, {PUMPS_ARG}."), ("robot", "Hm, that is a cost."))
    gateway = _Gateway([{"kind": P.NEW_ARGUMENT, "turn": "h1", "quote": PUMPS_ARG}])
    inner = _Inner(store, gateway, H.wall(store))
    asyncio.run(position_pass.tag_talk(inner, H.wall(store)))
    (req,) = gateway.requests
    assert req.tier == position_pass.TIER and req.schema_name == "position_tag"
    assert req.tags["consumer"] == P.CONSUMER_TAG
    held = pages.load_page(store, page["id"])[P.FIELD]
    assert held["offered"][0]["turn"] == f"t{talk[0]['id']}"
    #: The ended pass is where it runs (once a talk, after the talk ends).
    import inspect

    assert "tag_talk" in inspect.getsource(inner_life.InnerLife)
