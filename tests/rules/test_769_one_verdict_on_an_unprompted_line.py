"""BRIEF 769: ONE VERDICT ON AN UNPROMPTED LINE.

Planning's ruling on 767's read: six refusals since 12-02, six wrong, and two
real faults seen by no rule ("Jack Watkins", invented; "almost every night",
unfounded). The checks that judge LANGUAGE (the premise loop on
`_ABOUT_HIM_RE`, `third_person`, `off_item`, the recount's text search) leave
the path; one Tier B verdict (the gateway's own client, deferrable, cancelled
by his onset) is shown the line, its note, every ground in 741's words and
what recall returned, and answers ok or faults with a QUOTE. CODE HOLDS THE
VERDICT: a quote not in the line is discarded; an unfounded or invented_name
quote a ground holds is discarded; a surviving fault refuses the line once
with the quote as the reason; a verdict that does not parse, times out or is
cancelled lets the line through and writes a row. The checks code can know
run first.

Planning on 769 (12-07): (2) while 842's down spell holds on Tier B, or the
gateway has no Tier B address, no call is made and the line goes with its
row; (3) 859's asked telling and 825's hearing doubt keep their own rules.

Every verdict here is a stub on the gateway's `complete_json`: no live Tier B
call. Red first on origin/main 8af2bf3f2: no `verdict_request`, no
`social.l4.verdict` row, and the path still refused 767's lines on
`third_person`, `off_item` and the recount.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import pytest
from brain.social import l4
from brain.store import Store

from mind import telling

SESSION = "reachy"

#: 767's read, refusal 2 (r1881c26c40cc): the retry, dropped on third_person.
WATKINS = ("Hey, I read that Jack Watkins never went back to the stage after Zulu — "
           "just walk-ons in one apprenticeship in 1953 — so nobody alive saw him as a "
           "leading man on stage. Did you ever see him live, or was he always a screen "
           "thing for you?")
ZULU_GROUND = ("I read (theguardian.com, Tuesday 1 December): His stage work was "
               "confined to his 1953 apprenticeship at Horsham, walk-on parts only.")
#: 12-03 01:14:07Z, the Spire line.
SPIRE = ("I've been thinking about how you've been playing Slay the Spire with "
         "Allison almost every night.")


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _forget_every_run():
    """Each test's runs are forgotten after it (the module's tables are keyed
    by run id, and a follow-up's grounds would carry to the next test)."""
    yield
    for table in (l4._CONTEXT, l4._GROUNDS, l4._DATED, l4._VERDICT_CTX, l4._VERDICT_WORDS):
        for key in list(table):
            l4._forget_run(key)
            table.pop(key, None)


class _Gateway:
    """The gateway's `complete_json`, stubbed: a scripted reply (or an
    exception, or a wait that never ends), and every request kept. `down`:
    842's spell on Tier B (`engine_down("b")`)."""

    def __init__(self, reply: Any = None, *, hang: bool = False,
                 down: int | None = None) -> None:
        self.reply, self.hang, self.down = reply, hang, down
        self.requests: list[Any] = []
        self.started = threading.Event()

    def engine_down(self, tier: str = "a") -> int | None:
        return self.down if tier == "b" else None

    async def complete_json(self, req: Any) -> Any:
        self.requests.append(req)
        self.started.set()
        if self.hang:
            await asyncio.sleep(3600)
        if isinstance(self.reply, BaseException):
            raise self.reply
        return self.reply


def verdict_rows(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": "social"}, order="id")
            if r["json"].get("event") == l4.VERDICT_EVENT]


def judge(store: Any, gateway: Any, line: str, *, grounds=(), knows=(),
          note: str = "the actor from Zulu's stage career", who: str = "id:Ryan",
          run_id: str = "r769", origin: str = "curiosity",
          followup: bool = False) -> str:
    """`words`' note of the run, then the hold's precheck on a worker thread
    with the loop running, as `gates.precheck_hold` runs it."""

    async def go() -> str:
        l4._note_context(run_id, {"subject": "", "note": note, "why": "", "cause": "",
                                  "who": who, "greeting": False}, store,
                         grounds=list(grounds) if followup else None,
                         verdict=l4.verdict_context(gateway, grounds=grounds, knows=knows,
                                                    note=note, who=who, origin=origin))
        return await asyncio.to_thread(l4.precheck_run, run_id, line)

    return asyncio.run(go())


def fault(kind: str, quote: str, refers_to: str = "") -> dict[str, Any]:
    return {"ok": False, "faults": [{"kind": kind, "quote": quote, "refers_to": refers_to}]}


# ------------------------------------------------- the call and its request


def test_the_call_is_the_gateways_tier_b_json_and_shows_every_ground(store):
    gw = _Gateway({"ok": True, "faults": []})
    told = telling.ground_line(telling.Ground(
        standing=telling.TOLD, text="Another slight spire boss.", at=time.time() - 3600))
    assert judge(store, gw, "Which boss was it?", grounds=[ZULU_GROUND, told],
                 knows=["a fact I keep: Ryan plays Spire with Allison"]) == ""
    (req,) = gw.requests
    assert req.tier == "b" and req.priority == 0
    assert req.tags["consumer"] == l4.VERDICT_CONSUMER
    shown = req.messages[-1]["content"]
    for text in ("Which boss was it?", ZULU_GROUND, told, "a fact I keep: Ryan plays Spire",
                 "the actor from Zulu's stage career"):
        assert text in shown


def test_the_call_is_made_in_a_deferrable_scope(store):
    seen: list[Any] = []

    class _Scoped(_Gateway):
        async def complete_json(self, req):
            from brain.gateway import deferrable

            seen.append(deferrable.current())
            return await super().complete_json(req)

    judge(store, _Scoped({"ok": True, "faults": []}), "Which boss was it?")
    assert seen and seen[0] is not None, "the verdict was not deferrable work"


# ------------------------------------------------------ code holds the verdict


def test_a_quote_not_in_the_line_is_discarded(store):
    gw = _Gateway(fault("unfounded", "every single weekend"))
    assert judge(store, gw, SPIRE, grounds=[]) == ""
    (row,) = verdict_rows(store)
    assert row["outcome"] == "discarded" and row["faults"] == []
    assert row["discarded"][0]["quote"] == "every single weekend"
    assert row["discarded"][0]["why"] == "not_in_line"


def test_a_quote_found_in_a_ground_is_discarded(store):
    told = telling.ground_line(telling.Ground(
        standing=telling.TOLD, text="we got to the Act 3 boss and died at half health",
        at=time.time() - 86400 * 9))
    line = "You told me the run got to the Act 3 boss. How late do these runs go?"
    gw = _Gateway(fault("unfounded", "got to the Act 3 boss"))
    assert judge(store, gw, line, grounds=[told]) == ""
    (row,) = verdict_rows(store)
    assert row["discarded"][0]["why"] == "in_ground"
    #: 767's normalisation: an inflection and a curly apostrophe are the ground's words.
    gw = _Gateway(fault("unfounded", "You’re testing the mics"))
    mics = telling.ground_line(telling.Ground(standing=telling.TOLD,
                                              text="I'm tested the mics again", at=None))
    assert judge(store, gw, "You’re testing the mics again?", grounds=[mics],
                 run_id="r769-b") == ""


def test_a_name_no_ground_holds_survives_and_one_it_holds_does_not(store):
    gw = _Gateway(fault("invented_name", "Jack Watkins"))
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == l4.UNSPEAKABLE_INVENTED
    gw = _Gateway(fault("invented_name", "Horsham"))
    assert judge(store, gw, "So his stage years were Horsham, then film?",
                 grounds=[ZULU_GROUND], run_id="r769-b") == ""


def test_a_surviving_fault_refuses_once_with_the_quote_as_the_reason(store):
    gw = _Gateway(fault("unfounded", "almost every night"))
    heard = telling.ground_line(telling.Ground(standing=telling.OVERHEARD,
                                               text="another Spire run with Allison",
                                               at=time.time() - 60))
    reason = judge(store, gw, SPIRE, grounds=[heard], note="Spire with Allison")
    assert reason == l4.UNSPEAKABLE_UNFOUNDED
    assert l4.check_run("r769", SPIRE) == l4.UNSPEAKABLE_UNFOUNDED
    words = l4.retry_words_of("r769")
    assert "“almost every night”" in words
    (row,) = verdict_rows(store)
    assert row["outcome"] == "refused" and row["line"] == SPIRE
    assert row["faults"] == [{"kind": "unfounded", "quote": "almost every night",
                              "refers_to": "", "about": "him", "stated_as": "fact",
                              "worded_by": ""}]
    assert row["grounds"] and row["grounds"][0].startswith("g1:")
    l4._forget_run("r769")


def test_not_to_him_holds_only_when_the_verdict_names_him(store):
    gw = _Gateway(fault("not_to_him", "him", refers_to="the actor from Zulu"))
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == ""
    assert verdict_rows(store)[-1]["discarded"][0]["why"] == "not_him"
    gw = _Gateway(fault("not_to_him", "He's", refers_to="Ryan"))
    assert judge(store, gw, "He's up early. Good to see him.", grounds=[],
                 run_id="r769-b") == l4.UNSPEAKABLE_NOT_TO_HIM


def test_an_unknown_kind_is_discarded(store):
    gw = _Gateway(fault("rude", "Jack Watkins"))
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == ""


# ---------------------------------------- its own failure never silences it


@pytest.mark.parametrize("reply,outcome", [
    ("not json at all", "unparseable"),
    ({"ok": False}, "unparseable"),
    ({"faults": "Jack Watkins"}, "unparseable"),
    (RuntimeError("tier b down"), "failed"),
])
def test_a_verdict_that_does_not_parse_passes_the_line_and_writes_the_row(store, reply,
                                                                          outcome):
    assert judge(store, _Gateway(reply), WATKINS, grounds=[ZULU_GROUND]) == ""
    (row,) = verdict_rows(store)
    assert row["outcome"] == outcome and row["line"] == WATKINS


def test_his_onset_cancels_the_verdict_and_the_line_passes(store):
    gw = _Gateway(hang=True)

    async def go() -> str:
        l4._note_context("r769-on", {"note": "n", "who": "id:Ryan"}, store,
                         verdict=l4.verdict_context(gw, grounds=[], knows=[], note="n",
                                                    who="id:Ryan", origin="topic"))
        pending = asyncio.ensure_future(asyncio.to_thread(l4.precheck_run, "r769-on", SPIRE))
        await asyncio.to_thread(gw.started.wait, 5.0)
        l4.on_onset()
        return await asyncio.wait_for(pending, 5.0)

    assert asyncio.run(go()) == ""
    (row,) = verdict_rows(store)
    assert row["outcome"] == "cancelled"


def test_a_verdict_past_its_deadline_passes_the_line(store, monkeypatch):
    monkeypatch.setattr(l4, "VERDICT_DEADLINE_S", 0.05)
    assert judge(store, _Gateway(hang=True), SPIRE) == ""
    assert verdict_rows(store)[-1]["outcome"] == "timeout"


# ------------------------- planning on 769 (2): Tier B down or absent, no call


def test_with_tier_b_down_no_call_is_made_and_the_line_goes_with_its_row(store):
    """842's spell on Tier B: the verdict is skipped, the line let through."""
    gw = _Gateway(fault("invented_name", "Jack Watkins"), down=7)
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == ""
    assert gw.requests == [], "a call was made inside Tier B's down spell"
    (row,) = verdict_rows(store)
    assert row["outcome"] == "engine_down" and row["spell"] == 7
    assert row["line"] == WATKINS and row["grounds"][0].startswith("g1:")


def test_a_spell_on_tier_a_alone_does_not_skip_it(store):
    class _ADown(_Gateway):
        def engine_down(self, tier: str = "a") -> int | None:
            return 4 if tier == "a" else None

    gw = _ADown(fault("invented_name", "Jack Watkins"))
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == l4.UNSPEAKABLE_INVENTED
    assert len(gw.requests) == 1
    l4._forget_run("r769")


def test_with_no_tier_b_address_no_call_is_made_and_the_row_says_absent(store):
    from brain.gateway import GatewayConfig, TierConfig

    gw = _Gateway(fault("invented_name", "Jack Watkins"))
    gw.config = GatewayConfig(a=TierConfig(base_url="http://127.0.0.1:9", served_model_name="a"),
                              b=TierConfig(base_url="", served_model_name="b"))
    assert judge(store, gw, WATKINS, grounds=[ZULU_GROUND]) == ""
    assert gw.requests == []
    assert verdict_rows(store)[-1]["outcome"] == "absent"


def test_the_row_carries_its_declared_keys_and_outcomes(store):
    judge(store, _Gateway(fault("invented_name", "Jack Watkins")), WATKINS,
          grounds=[ZULU_GROUND])
    (row,) = verdict_rows(store)
    assert set(row) == l4.VERDICT_ROW_KEYS
    assert row["outcome"] in l4.VERDICT_OUTCOMES
    l4._forget_run("r769")


# ------------------------------------------------- the code checks go first


def test_the_code_checks_still_run_first(store):
    """A follow-up's wrong day is code's: refused with no call made."""
    gw = _Gateway(fault("unfounded", "yesterday"))
    said = telling.ground_line(telling.Ground(standing=telling.TOLD, text="avoiding work",
                                              at=time.time() - 86400 * 5))
    assert judge(store, gw, "You said yesterday you were avoiding work. Still?",
                 grounds=[said], followup=True) == l4.UNSPEAKABLE_WRONG_DAY
    assert gw.requests == [] and verdict_rows(store) == []


@pytest.mark.parametrize("reply", ["STAY_SILENT", "INSTEAD: 1", "[EMOTION:happy]",
                                   "Let me take a look at the Spire run."])
def test_no_call_for_what_is_not_a_line_or_what_code_refuses(store, reply):
    gw = _Gateway({"ok": True, "faults": []})
    judge(store, gw, reply)
    assert gw.requests == []


# ------------------------------------- what left the path: 767's six refusals


SIX = [
    #: (line, grounds, the reason it was refused live)
    ("Hey, I went down a rabbit hole on that actor from Zulu you mentioned. Turns out he "
     "barely ever did theater — just a few walk-on parts back in 1953, then straight to "
     "film for the rest of his career. So nobody out there ever saw him on a real stage. "
     "Do you think that changes how you picture him?", [ZULU_GROUND]),
    (WATKINS, [ZULU_GROUND]),
    ("I'm glad you said which one. The last few times you just said we died and I had "
     "to guess.", []),
]


@pytest.mark.parametrize("line,grounds", SIX)
def test_the_language_checks_are_off_the_path(store, line, grounds):
    """`third_person` and `off_item` no longer refuse at the hold (767's six:
    1, 2 and 3); with no client the line is let through by code alone."""
    l4._note_context("r769-six", {"subject": "boss", "note": "he names the boss",
                                  "why": "", "cause": "", "who": "id:Ryan"}, store)
    assert l4.unspeakable(line, subject="boss", note="he names the boss",
                          who="id:Ryan") == ""
    assert l4.precheck_run("r769-six", line) == ""
    assert l4.check_run("r769-six", line) == ""
    l4._forget_run("r769-six")


def test_the_recount_search_is_off_the_path(store, monkeypatch):
    """767's six, 4 to 6: the recount's text search refused true exchanges."""
    from mind import recount

    monkeypatch.setattr(recount, "rests_on", lambda *a, **k: None)
    line = ("Hey Ryan, quick thing — I asked you about Alec and the phone caller and you "
            "just said okay, so I never got an answer. Is Alec a real coworker?")
    l4._note_context("r769-rc", {"note": "Alec", "who": "id:Ryan"}, store, grounds=None)
    assert l4.precheck_run("r769-rc", line) == ""
    l4._forget_run("r769-rc")


# ------------------------------- through `words`: refused once, asked again


class _VerdictEngine:
    """The engine's `submit` with the remark hold production builds
    (`RemarkHold(speak=l4.speakable, check=l4.check_run,
    precheck=l4.precheck_run)`), its precheck on a worker thread before the
    flush (`gates.precheck_hold`), and a gateway whose verdicts are scripted."""

    def __init__(self, store: Any, lines: list[str], verdicts: list[Any]) -> None:
        self.store, self.lines = store, list(lines)
        self.gateway = _Script(verdicts)
        self.turns: list[Any] = []

    async def submit(self, turn: Any):
        from brain.turn.gates import RemarkHold, precheck_hold
        from brain.turn.states import Admission

        self.turns.append(turn)
        said = self.lines.pop(0)
        run_id = f"r769w-{len(self.turns)}"
        self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                   "state": "PENDING"}, writer="brain.turn.engine")

        async def terminal() -> None:
            hold = RemarkHold(speak=l4.speakable, check=l4.check_run,
                              precheck=l4.precheck_run)
            hold.run_id = run_id
            hold.feed(said)
            await precheck_hold(hold)
            spoken, _declined = hold.flush()
            text = spoken or hold.take_withheld()
            self.store.append("runs", {"run_id": run_id, "session_id": SESSION,
                                       "state": "FINAL" if spoken else "SILENT"},
                              writer="brain.turn.engine")
            self.store.append("turns", {"session_id": SESSION, "turn_seq": len(self.turns),
                                        "role": "assistant", "text": text,
                                        "run_id": run_id}, writer="brain.turn.engine")

        asyncio.get_running_loop().create_task(terminal())
        return run_id, Admission.RUN_NOW


class _Script(_Gateway):
    def __init__(self, verdicts: list[Any]) -> None:
        super().__init__()
        self.verdicts = list(verdicts)

    async def complete_json(self, req: Any) -> Any:
        self.requests.append(req)
        return self.verdicts.pop(0)


def words(store: Any, engine: Any, **over: Any) -> dict[str, Any]:
    kwargs = dict(enabled=True, rest_factor=1.0, asleep=False, hold=None,
                  tts_ok=lambda: True, session_id=SESSION, who="id:Ryan", why="act",
                  subject="Spire with Allison", origin="topic", item_why="",
                  now=1_791_000_000.0)
    kwargs.update(over)
    return asyncio.run(l4.words(engine, store, **kwargs))


GOOD = "Did the Spire run with Allison go any better tonight?"


def test_through_words_a_refused_line_is_asked_again_with_its_quote(store):
    engine = _VerdictEngine(store, [SPIRE, GOOD],
                            [fault("unfounded", "almost every night"),
                             {"ok": True, "faults": []}])
    out = words(store, engine)
    assert len(engine.turns) == 2
    assert "“almost every night”" in engine.turns[1].system_context
    assert out["outcome"] == "spoken" and out["text"] == GOOD, out
    rows = verdict_rows(store)
    assert [r["outcome"] for r in rows] == ["refused", "ok"]
    assert rows[0]["line"] == SPIRE and rows[0]["run_id"] == "r769w-1"


def test_through_words_refused_twice_it_is_dropped(store):
    engine = _VerdictEngine(store, [SPIRE, SPIRE],
                            [fault("unfounded", "almost every night")] * 2)
    out = words(store, engine)
    assert len(engine.turns) == 2, "asked for once more, and only once"
    assert out["outcome"] == "dropped_unspeakable" and out["unspeakable"] == "unfounded"
    assert [r["outcome"] for r in verdict_rows(store)] == ["refused", "refused"]


# ------------------- planning's ruling on 769: 741's rule is kept (stated_as)


def _thought(text: str) -> str:
    return telling.ground_line(telling.Ground(standing=telling.THOUGHT, text=text))


def _seen_line(text: str) -> str:
    return telling.ground_line(telling.Ground(standing=telling.SEEN, text=text))


def unfounded(quote: str, stated_as: str, about: str = "him",
              worded_by: str = "") -> dict[str, Any]:
    return {"ok": False, "faults": [{"kind": "unfounded", "quote": quote, "refers_to": "",
                                     "stated_as": stated_as, "about": about,
                                     "worded_by": worded_by}]}


def test_the_verdict_is_asked_how_each_unfounded_claim_is_stated():
    props = l4.VERDICT_SCHEMA["properties"]["faults"]["items"]["properties"]
    assert props["stated_as"]["enum"] == ["fact", "impression"]
    assert set(props["about"]["enum"]) == {"him", "between", "world"}
    assert "stated_as" in l4.VERDICT_SYSTEM and "impression" in l4.VERDICT_SYSTEM
    #: Planning: the words that make it an impression are quoted, not listed.
    assert props["worded_by"]["type"] == "string" and "worded_by" in l4.VERDICT_SYSTEM


def test_the_mic_line_stated_as_fact_on_a_thought_alone_stands(store):
    """Turn 50618: "You were testing mics Friday." with "testing" only in a
    thought of its own. A fact about him is held only by what he told it, what
    it read, or his own turn shown (741)."""
    mic = "You were testing mics Friday. Is the boom mic giving you trouble again?"
    gw = _Gateway(unfounded("You were testing mics Friday", "fact"))
    reason = judge(store, gw, mic, grounds=[_thought("you were testing mics Friday")])
    assert reason == l4.UNSPEAKABLE_UNFOUNDED
    assert "“You were testing mics Friday”" in l4.retry_words_of("r769")
    (row,) = verdict_rows(store)
    assert row["faults"][0]["stated_as"] == "fact"
    l4._forget_run("r769")


def test_an_impression_held_by_the_seen_row_is_discarded_and_a_fact_on_it_stands(store):
    seen = _seen_line("Ryan working on the mics Friday")
    looked = "It looked like you were working on the mics Friday. New ones?"
    gw = _Gateway(unfounded("working on the mics Friday", "impression",
                            worded_by="It looked like"))
    assert judge(store, gw, looked, grounds=[seen]) == ""
    assert verdict_rows(store)[-1]["discarded"][0]["why"] == "in_ground"
    #: The same words as fact on the same seen row: the camera holds no fact.
    fact = "You were working on the mics Friday. New ones?"
    gw = _Gateway(unfounded("working on the mics Friday", "fact"))
    assert judge(store, gw, fact, grounds=[seen], run_id="r769-b") == l4.UNSPEAKABLE_UNFOUNDED
    #: An impression the line does not word as one is a fact (code holds it).
    gw = _Gateway(unfounded("working on the mics Friday", "impression"))
    assert judge(store, gw, fact, grounds=[seen], run_id="r769-c") == l4.UNSPEAKABLE_UNFOUNDED
    assert verdict_rows(store)[-1]["faults"][0]["stated_as"] == "fact"


def test_its_own_seeing_with_no_seen_ground_stands(store):
    line = "I noticed you re-seating the cable. Is it loose?"
    gw = _Gateway(unfounded("you re-seating the cable", "impression", worded_by="I noticed"))
    assert judge(store, gw, line, grounds=[]) == l4.UNSPEAKABLE_UNFOUNDED
    assert verdict_rows(store)[-1]["faults"][0]["stated_as"] == "impression"


def test_a_fact_about_him_held_by_his_told_turn_is_discarded(store):
    told = telling.ground_line(telling.Ground(standing=telling.TOLD,
                                              text="I was testing mics Friday",
                                              at=time.time() - 86400))
    gw = _Gateway(unfounded("testing mics Friday", "fact"))
    assert judge(store, gw, "You were testing mics Friday. Any luck?", grounds=[told]) == ""


def test_a_claim_about_the_world_is_held_by_any_ground_as_built(store):
    gw = _Gateway(unfounded("walk-on parts", "fact", about="world"))
    line = "His stage years were walk-on parts, then film. Did you know?"
    assert judge(store, gw, line, grounds=[_thought("walk-on parts at Horsham")]) == ""


def test_the_items_note_holds_a_world_claim_and_a_name_but_no_fact_about_him(store):
    """The note is the point the line was asked to make, its own thought: it
    holds a claim about the world and a name, never a fact about him."""
    note = ("Not in the digital library on a repeat scan, while the neighbouring "
            "trip-hop artists are well stocked. His new album INSIDE is out April 16 "
            "2027 on G-Stone (my own thought, not his words)")
    line = "Their new album INSIDE is out April 16 on G-Stone. Want it on the list?"
    gw = _Gateway(unfounded("album INSIDE is out April 16", "fact", about="world"))
    assert judge(store, gw, line, note=note) == ""
    gw = _Gateway(fault("invented_name", "G-Stone"))
    assert judge(store, gw, line, note=note, run_id="r769-b") == ""
    gw = _Gateway(unfounded("the neighbouring trip-hop artists", "fact"))
    fact = "You own the neighbouring trip-hop artists. Want it on the list?"
    assert judge(store, gw, fact, note=note, run_id="r769-c") == l4.UNSPEAKABLE_UNFOUNDED
    l4._forget_run("r769-c")


# ------------- planning on 769: the words that make it an impression are a quote


CABLE = _seen_line("Ryan is re-seating that cable at the desk")


@pytest.mark.parametrize("line,worded_by", [
    ("It seemed like you were re-seating that cable. Loose?", "It seemed like"),
    #: A wording no list held: read as a fact before the quote.
    ("I got the sense you were re-seating that cable. Loose?", "I got the sense"),
])
def test_an_impression_worded_by_its_quote_on_a_seen_ground_is_discarded(store, line,
                                                                         worded_by):
    gw = _Gateway(unfounded("re-seating that cable", "impression", worded_by=worded_by))
    assert judge(store, gw, line, grounds=[CABLE]) == ""
    row = verdict_rows(store)[-1]
    assert row["discarded"][0]["why"] == "in_ground"
    assert row["discarded"][0]["stated_as"] == "impression"


@pytest.mark.parametrize("line,worded_by", [
    #: From another sentence than the quote's.
    ("It seemed like a long night. You were re-seating that cable.", "It seemed like"),
    #: None given, though a list would have read "It looked like".
    ("It looked like you were re-seating that cable. Loose?", ""),
    #: The quote itself is not its own wording.
    ("You were re-seating that cable. Loose?", "re-seating that cable"),
    #: Not in the line at all.
    ("You were re-seating that cable. Loose?", "it seemed"),
])
def test_an_impression_not_worded_so_in_its_own_sentence_is_a_fact_and_stands(store, line,
                                                                               worded_by):
    gw = _Gateway(unfounded("re-seating that cable", "impression", worded_by=worded_by))
    assert judge(store, gw, line, grounds=[CABLE]) == l4.UNSPEAKABLE_UNFOUNDED
    assert verdict_rows(store)[-1]["faults"][0]["stated_as"] == "fact"
