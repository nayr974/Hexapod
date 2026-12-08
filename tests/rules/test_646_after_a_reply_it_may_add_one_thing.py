"""Brief 646: after a reply it may add one thing.

Decision 246, his words: "maybe a complimentary or alternative system is to
have the robot think to quickly itself after replying to see if it wants to
add something to what it just said as a followup". The spec is
`docs/architecture/late-context-design-draft.md`, section 6, on 645's holding
place (section 0: a memory result is never folded; it is held, and is there
for this check).

At the reply's last token one Tier B check reads his turn, the reply as
given and the holding place's unused results, and answers none, correction,
addition or question. A yes is an agenda item of origin `afterthought`,
offered only after the reply's audio has ended, to somebody in view, awake,
in an open conversation; his onset withdraws it; it starts no check of its
own; one cooling key makes an unanswered follow-up cool the next; another
reply becoming certain stops the check.

No date literal, no sleep, no model: the gateway, the judgement, the check
and the tools are doubles ordered by events; the wall clock is read once at
the fixture and moved by hand; the store is a temp-file `Store`, whose
`append` is the production one (`*, writer: str`).
"""

from __future__ import annotations

import asyncio
import time
import types

import pytest
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn.turns import Turn

from mind import agenda, cooling

try:  #: absent on the pre-646 tree, where every arm then fails by assertion
    from brain.turn import afterthought as at_mod
except ImportError:  # pragma: no cover - the fail-first run only
    at_mod = None

from tests.rules.test_645_a_lookup_starts_early_and_folds_into_the_reply import (
    FORECAST,
    SESSION,
    Gateway,
    engine_for,
    everything_landed,
    fold_scenario,
    his_turn,
    judged,
    memory_tool,
    quick_recall,
    web_search_tool,
)

pytestmark = pytest.mark.asyncio

#: Literals, so an arm fails by assertion and not by import on the old tree.
ORIGIN = "afterthought"
OFFERED, KEPT, FOLDED, TOLD = "offered", "kept", "folded", "told"
SHOP = "Ryan said the hardware shop on Elm closes at five on weekdays."
ASKED = "When does the hardware shop on Elm close today?"


# ------------------------------------------------------------------ doubles


class Check(Gateway):
    """645's gateway double, its `complete_json` split by schema: the early
    judgement as 645 has it, the afterthought check by `check`."""

    def __init__(self, passes, judge=None, check=None) -> None:
        super().__init__(passes, judge=judge)
        self.check = check
        self.checks: list = []

    async def complete_json(self, req):
        if req.schema_name != "afterthought":
            return await super().complete_json(req)
        self.checks.append(req)
        if self.check is None:
            return {"kind": "none", "gist": "", "agenda_item": False}
        got = self.check(req)
        return (await got) if asyncio.iscoroutine(got) else got


def prompt(req) -> str:
    return str(req.messages[-1]["content"])


def contradiction(req):
    """The check as a model would answer it: the reply says six, the result
    says five -- a correction; else none."""
    text = prompt(req)
    said = text.split("The robot replied:", 1)[1].split("\n", 1)[0]
    if "closes at five" in text.split("Found for this exchange", 1)[1] and "six" in said:
        #: BRIEF 660: a correction names the reply's statement it corrects.
        return {"kind": "correction", "gist": "The shop on Elm closes at five, not six.",
                "agenda_item": False, "bears_on": said.strip().strip('"')}
    return {"kind": "none", "gist": "", "agenda_item": False}


class Hold:
    """598's hold as `wait_to_start` reads it: deferring while the reply's
    audio plays; `end` is its last audio."""

    def __init__(self, speaking: bool = False) -> None:
        self.speaking = speaking
        self.waiters: list = []
        self.waiting = asyncio.Event()

    def deferring(self) -> bool:
        return self.speaking

    def held(self) -> bool:
        return self.speaking

    def on_clear(self, callback) -> bool:
        if not self.speaking:
            return False
        self.waiters.append(callback)
        self.waiting.set()
        return True

    def end(self) -> None:
        self.speaking = False
        waiters, self.waiters = self.waiters, []
        for callback in waiters:
            callback("last audio")


async def waiting_or_done(hold, after) -> None:
    """The check is waiting on the hold, or (a defect) has finished without."""
    waiting = asyncio.ensure_future(hold.waiting.wait())
    await asyncio.wait([waiting, after.task], return_when=asyncio.FIRST_COMPLETED)
    waiting.cancel()


class Wall:
    """The wall clock: read once, then moved by hand."""

    def __init__(self) -> None:
        self.t = time.time()

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-646.db") as handle:
        yield handle


def attach(engine, store, gateway, *, hold=None, in_view=True, resting=False,
           in_conversation=True, wall=None, room=False):
    assert at_mod is not None, "brain.turn.afterthought does not exist"
    after = at_mod.Afterthought(
        store, gateway, engine.late_context, hold=lambda: hold,
        resting=lambda: resting,
        in_view=None if room else (lambda _wall: in_view),
        in_conversation=lambda: in_conversation, now=wall or Wall(),
        session_id=SESSION)
    engine.afterthought = after
    engine.exchange_done = after.exchange
    return after


def shop_rig(store, *, reply: str, check=contradiction, **kw):
    mem_calls: list = []
    gateway = Check([[TextDelta(text=reply)], [TextDelta(text="Mm.")]],
                    judge=judged(memory="hardware shop hours"), check=check)
    engine, sink = engine_for(store, gateway, [memory_tool([f"ryan · {SHOP}"], mem_calls)],
                              recall=quick_recall([]))
    engine.history_gate = lambda sid: everything_landed(engine)
    after = attach(engine, store, gateway, **kw)
    return engine, gateway, after


def items(store) -> list[dict]:
    return [r for r in agenda.load(store).get("items") or ()
            if r.get("origin") == ORIGIN]


def rows(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "gateway"})
            if isinstance(r["json"], dict) and r["json"].get("event") == ORIGIN]


def openings(store) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "social"})
            if isinstance(r["json"], dict) and r["json"].get("detector") == ORIGIN]


def the_lookup(engine):
    (lookup,) = engine.late_context.holding.every()
    return lookup


# ======================================================================
# 1. a correction, and none
# ======================================================================


async def test_a_reply_a_landed_result_contradicts_yields_a_correction_item(store):
    engine, gateway, after = shop_rig(store, reply="It closes at six today.")
    await his_turn(engine, ASKED)
    await after.drain()
    (req,) = gateway.checks
    #: Tier B, behind the voice: not ambient (the audio hold would refuse it),
    #: not on his turn's path either.
    assert req.tier == "b" and req.priority == 0
    assert "hold_exempt" not in req.tags
    #: It read his turn, the reply as given and the held memory result.
    text = prompt(req)
    assert ASKED in text and "It closes at six today." in text and SHOP in text
    (item,) = items(store)
    assert item["why"] == "correction" and item["value"] == pytest.approx(11.0)
    assert item["event_text"] == "The shop on Elm closes at five, not six."
    assert item["shelf_life_s"] == pytest.approx(agenda.SHELF_LIFE_S[ORIGIN])
    #: The decider is asked now.
    assert len(openings(store)) == 1
    assert the_lookup(engine).state == OFFERED
    assert rows(store)[-1]["outcome"] == "offered"


async def test_an_uncontradicted_reply_yields_none_and_nothing_is_offered(store):
    engine, gateway, after = shop_rig(store, reply="It closes at five today.")
    await his_turn(engine, ASKED)
    await after.drain()
    assert len(gateway.checks) == 1
    assert items(store) == [] and openings(store) == []
    #: The result stays kept, for his next turn on the subject.
    assert the_lookup(engine).state == KEPT
    assert rows(store)[-1]["outcome"] == "none"


# ======================================================================
# 2. never while the reply's audio plays, never after his onset
# ======================================================================


async def test_a_correction_is_offered_while_the_reply_plays(store):
    """BRIEF 660 (planning's ruling) replaced 646's wait for the reply's last
    audio for a CORRECTION: it is offered as soon as the check answers, so its
    words are ready before the reply ends (`test_660_a_correction_is_ready_
    before_the_reply_ends.py` holds the three speaking gates)."""
    hold = Hold(speaking=True)
    engine, gateway, after = shop_rig(store, reply="It closes at six today.", hold=hold)
    await his_turn(engine, ASKED)
    await waiting_or_done(hold, after)
    assert len(gateway.checks) == 1, "the check ran behind the voice"
    assert len(items(store)) == 1 and len(openings(store)) == 1, "offered while it speaks"
    hold.end()
    await after.drain()
    assert len(items(store)) == 1 and len(openings(store)) == 1


async def test_his_onset_before_its_first_word_withdraws_it_and_the_result_is_kept(store):
    hold = Hold(speaking=True)
    engine, _gateway, after = shop_rig(store, reply="It closes at six today.", hold=hold)
    await his_turn(engine, ASKED)
    await waiting_or_done(hold, after)
    assert after.on_onset()
    hold.end()
    await after.drain()
    #: BRIEF 660: a correction's offer (and its opening) stands from the check;
    #: his onset takes the item off the agenda and the result back to kept.
    assert items(store) == []
    assert the_lookup(engine).state == KEPT


async def test_his_onset_after_the_offer_takes_the_item_off_the_agenda(store):
    engine, _gateway, after = shop_rig(store, reply="It closes at six today.")
    await his_turn(engine, ASKED)
    await after.drain()
    assert len(items(store)) == 1 and the_lookup(engine).state == OFFERED
    assert after.on_onset()
    await after.drain()
    assert items(store) == [], "withdrawn: he has the floor"
    #: Back to kept: it rides his turn's tail if he is on the subject.
    assert the_lookup(engine).state == KEPT


# ======================================================================
# 3. nobody in view, or resting: nothing
# ======================================================================


@pytest.mark.parametrize("why", ["nobody", "resting", "closed"])
async def test_nobody_in_view_or_resting_offers_nothing(store, why):
    """BRIEF 693: "closed" is the EXCHANGE's own close -- his "not now" --
    and no longer the scene's momentary `in_conversation`."""
    kw = {"nobody": {"in_view": False}, "resting": {"resting": True},
          "closed": {}}[why]
    engine, gateway, after = shop_rig(store, reply="It closes at six today.", **kw)
    await his_turn(engine, f"Not now. {ASKED}" if why == "closed" else ASKED)
    await after.drain()
    assert gateway.checks == [], "no call is spent on a moment that cannot take it"
    assert items(store) == [] and openings(store) == []
    assert the_lookup(engine).state == KEPT


async def test_a_fresh_empty_room_is_nobody_in_view_and_blind_is_not(store):
    wall = Wall()
    engine, gateway, after = shop_rig(store, reply="It closes at six today.", room=True,
                                      wall=wall)
    store.set("state", "room_now", {"json": {"ts": wall.t, "people": [], "n_present": 0,
                                             "unknowns": 0}}, writer="perception.room")
    await his_turn(engine, ASKED)
    await after.drain()
    assert gateway.checks == [] and items(store) == []
    assert rows(store)[-1]["outcome"] == "nobody_in_view"
    #: A stale row is blind, not empty (643): the check runs.
    store.set("state", "room_now", {"json": {"ts": wall.t - 3 * 3600.0, "people": [],
                                             "n_present": 0}}, writer="perception.room")
    assert at_mod.room_in_view(store, wall.t)


# ======================================================================
# 4. what was folded or told is never offered
# ======================================================================


async def test_a_folded_result_is_not_offered_again(store):
    engine, _sink, gateway, _calls = fold_scenario(store)

    async def check(req):
        if FORECAST in prompt(req):
            return {"kind": "addition", "gist": f"{FORECAST}.", "agenda_item": False,
                    "bears_on": "the ridge trail for tomorrow's hike"}
        return {"kind": "none", "gist": "", "agenda_item": False}

    checker = Check(gateway.passes, judge=gateway.judge, check=check)
    engine.gateway = checker
    after = attach(engine, store, checker)
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    await after.drain()
    assert the_lookup(engine).state == FOLDED
    (req,) = checker.checks
    assert FORECAST not in prompt(req), "a folded result is not read again"
    assert items(store) == []


# ======================================================================
# 5. no chain
# ======================================================================


async def test_a_spoken_afterthought_starts_no_second_check(store):
    from brain.social.perform import _mark_raised
    from brain.social.submit import remark_turn

    engine, gateway, after = shop_rig(store, reply="It closes at six today.")
    await his_turn(engine, ASKED)
    await after.drain()
    (item,) = items(store)
    offered = the_lookup(engine)
    #: The decider raised it: a remark turn, its words from the words job.
    await engine.submit(remark_turn(session_id=SESSION, agenda_id=item["id"],
                                    system_context="(a follow-up)"))
    await engine.settle()
    _mark_raised(store, {"agenda_id": item["id"], "origin": ORIGIN}, at=after.now(),
                 session_id=SESSION)
    await after.drain()
    assert len(gateway.checks) == 1, "a raise is not an exchange"
    #: His next exchange settles it as told: a told result is never offered.
    await his_turn(engine, "Right, thanks.")
    await after.drain()
    assert offered.state == TOLD
    assert offered not in engine.late_context.holding.every()


# ======================================================================
# 6. an unanswered afterthought cools the next
# ======================================================================


async def test_an_unanswered_afterthought_cools_the_next(store):
    from brain.social.perform import _mark_raised

    assert at_mod is not None
    wall = Wall()
    first = agenda.Item(subject="The shop closes at five.", origin=ORIGIN,
                        value_asked=11.0, why="correction", topic_key=at_mod.topic_key(),
                        event_id="r1", event_text="The shop closes at five.")
    agenda.offer(store, first, now=wall.t)
    _mark_raised(store, {"agenda_id": first.ident(), "origin": ORIGIN}, at=wall.t,
                 session_id=SESSION)
    #: Nothing of his in the response window: it settles as unanswered.
    wall.t += cooling.WINDOW_S + 1.0
    state = agenda.load(store, now=wall.t)
    settled = cooling.settle(store, state, now=wall.t)
    assert [s["event"] for s in settled] == [cooling.EVENT_COOLED]
    agenda.sweep(state, now=wall.t)
    agenda.save(store, state)
    #: A follow-up on another subject entirely.
    second = agenda.Item(subject="Ask whether the hike is still on.", origin=ORIGIN,
                         value_asked=7.0, why="question", topic_key=at_mod.topic_key(),
                         event_id="r2", event_text="Is the hike still on?")
    agenda.offer(store, second, now=wall.t)
    state = agenda.load(store, now=wall.t)
    row = next(r for r in state["items"] if r["id"] == second.ident())
    assert agenda.cooling_factor(state, row, now=wall.t) < 1.0
    candidate = agenda.to_candidate(row, now=wall.t,
                                    cooling_mult=agenda.cooling_factor(state, row, now=wall.t))
    assert candidate.value < 7.0


# ======================================================================
# 7. another reply becoming certain stops the check
# ======================================================================


class ReplyHold:
    """598's reply hold as `RunEngine._reply_coming` raises it."""

    def __init__(self) -> None:
        self.coming: list[str] = []

    def reply_coming(self, run_id: str) -> bool:
        self.coming.append(run_id)
        return True

    def reply_over(self, run_id: str, why: str = "") -> bool:
        return True


async def test_the_check_is_aborted_when_reply_coming_rises(store):
    asked = asyncio.Event()
    stopped = asyncio.Event()

    async def check(req):
        if len(checker.checks) > 1:
            return {"kind": "none", "gist": "", "agenda_item": False}
        asked.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stopped.set()
            raise

    engine, checker, after = shop_rig(store, reply="It closes at six today.", check=check)
    checker.ambient_hold = ReplyHold()
    go = asyncio.Event()

    async def second():
        await go.wait()
        yield TextDelta(text="Sunday it is shut.")

    checker.passes[1] = second
    await his_turn(engine, ASKED)
    await asked.wait()
    #: His reply's own hold rose before the check started and stopped nothing.
    assert not stopped.is_set()
    await engine.submit(Turn(text="And on Sunday?", session_id=SESSION, via="voice"))
    #: The next reply has not written a word, let alone ended: its hold
    #: rising is what stops the check.
    await stopped.wait()
    go.set()
    await engine.settle()
    await after.drain()
    assert items(store) == []
    first_run = checker.checks[0].tags["for_run"]
    assert [r["outcome"] for r in rows(store) if r["run_id"] == first_run] == ["aborted"]
    assert checker.ambient_hold.coming[-1] != first_run


# ======================================================================
# 8. a late arrival asks once more; the appraisal goes after
# ======================================================================


async def test_a_lookup_landing_after_none_asks_the_check_once_more(store):
    go = asyncio.Event()

    async def check(req):
        if FORECAST in prompt(req):
            #: A correction (decision 260: the one kind that is live).
            return {"kind": "correction", "gist": "Rain from noon on the ridge, not sun.",
                    "agenda_item": False, "bears_on": "It's a lovely trail"}
        go.set()
        return {"kind": "none", "gist": "", "agenda_item": False}

    gateway = Check([[TextDelta(text="It's a lovely trail, steep at the top.")]],
                    judge=judged(web="ridge weather tomorrow"), check=check)
    engine, _sink = engine_for(store, gateway, [web_search_tool([], gate=go)])
    after = attach(engine, store, gateway)
    await his_turn(engine, "How is the ridge trail for tomorrow's hike?")
    await after.drain()
    first, second = gateway.checks
    assert "Still being looked up" in prompt(first) and FORECAST not in prompt(first)
    assert FORECAST in prompt(second)
    (item,) = items(store)
    assert item["why"] == "correction"
    assert the_lookup(engine).state == OFFERED


async def test_the_mood_appraisal_waits_for_the_check(store):
    from brain.mind_loop.exchange_appraisal import ExchangeAppraiser

    order: list[str] = []
    asked, release = asyncio.Event(), asyncio.Event()

    async def check(req):
        order.append("check asked")
        asked.set()
        await release.wait()
        order.append("check answered")
        return {"kind": "none", "gist": "", "agenda_item": False}

    gateway = Check([[TextDelta(text="It closes at five today.")]], check=check)
    engine, _sink = engine_for(store, gateway, [], recall=quick_recall([]))
    after = attach(engine, store, gateway)

    class Appraisal:
        async def complete_json(self, req):
            order.append("appraisal")
            return {"landed": "nothing", "strength": 0, "cause": "", "feeling": ""}

    appraiser = ExchangeAppraiser(store, Appraisal(), hold=lambda: None,
                                  session_id=SESSION, ahead=after.ahead)
    hooks = [after.exchange, appraiser.exchange]
    engine.exchange_done = lambda **ex: [h(**ex) for h in hooks]
    await his_turn(engine, ASKED)
    await asked.wait()
    release.set()
    await after.drain()
    await asyncio.gather(appraiser.task, return_exceptions=True)
    assert order == ["check asked", "check answered", "appraisal"]


# ======================================================================
# 9. how the decider prices it and how it is phrased
# ======================================================================


def _row(store, item):
    agenda.offer(store, item, now=Wall()())
    return next(r for r in agenda.load(store)["items"] if r["id"] == item.ident())


async def test_the_decider_does_not_damp_an_afterthought_by_his_turn(store):
    from brain.social import moment

    assert hasattr(moment, "continues_exchange")
    after_row = _row(store, agenda.Item(subject="Closes at five.", origin=ORIGIN,
                                        value_asked=11.0, why="correction",
                                        event_id="r1", event_text="Closes at five."))
    notice_row = _row(store, agenda.Item(subject="a red mug", origin="notice",
                                         value_asked=9.0, event_id="7",
                                         event_text="a red mug"))
    now = Wall()()
    assert moment.continues_exchange(agenda.to_candidate(after_row, now=now))
    assert not moment.continues_exchange(agenda.to_candidate(notice_row, now=now))
    gate = types.SimpleNamespace(_his_turn_damper=lambda now: moment.W_HIS_TURN,
                                 _told_silent_damper=lambda now: 0.0)
    damped = moment.Gate._dampers(gate, now=0.0, muted=False, unmuted_at=None,
                                  speaking=False)
    spared = moment.Gate._dampers(gate, now=0.0, muted=False, unmuted_at=None,
                                  speaking=False, his_turn=False)
    assert damped == (moment.W_HIS_TURN, "his_turn") and spared == (0.0, "")


async def test_the_words_job_is_handed_a_continuation_not_an_opening(store):
    from brain.social import moment

    row = _row(store, agenda.Item(subject="Closes at five.", origin=ORIGIN,
                                  value_asked=11.0, why="correction", event_id="r1",
                                  event_text="The shop on Elm closes at five, not six."))
    words = moment._want_subject(agenda.to_candidate(row, now=Wall()()))
    assert "The shop on Elm closes at five, not six." in words
    assert "continuation" in words and "never a new opening" in words
    assert "never his words" in words and "never mention looking anything up" in words
    #: Planning's ruling: a correction may say it was wrong ("actually, ...")
    #: without speaking of the search.
    assert "actually" in words and "say plainly that it was wrong" in words
    assert "saying you were wrong is fine" in words


async def test_the_follow_ups_frame_carries_his_turn_and_the_reply_as_spoken(store):
    """The bench's follow-ups ("Hi Ryan", a tag alone, "no line of mine just
    now to add to"): the words job was handed the gist and nothing of the
    exchange it continues, under a frame that says it speaks first. The frame
    the decider's words call is built from carries his turn and the reply as
    spoken (its tags stripped)."""
    from brain.social import moment
    from brain.social.l4 import words_frame

    engine, _gateway, after = shop_rig(
        store, reply="[EMOTION:thinking] It closes at six today.")
    await his_turn(engine, ASKED)
    await after.drain()
    (row,) = items(store)
    candidate = agenda.to_candidate(row, now=after.now())
    subject = moment._want_subject(candidate)
    frame = words_frame(subject=subject, origin=ORIGIN, why=row["why"])
    assert ASKED in frame, "his turn"
    assert "It closes at six today." in frame and "[EMOTION" not in frame, "the reply as spoken"
    assert "The shop on Elm closes at five, not six." in frame


# ======================================================================
# 10. the afterthought's own words frame and directive
# ======================================================================

#: Every OTHER remark's frame and directive, byte for byte: as they stood
#: before 646 (c5bf67e7), RE-PINNED AT 728, which rewrote them in the first
#: person as the telling frame (`test_728_it_tells_what_it_has.py`), and
#: WORDS_FRAME re-pinned at 897 (a), which asks for the choice on a line of its own.
PINNED = {
    "WORDS_FRAME": "54a4f50576e0eb8bbd597a7ac79c8cc4c0809c04bee5c5bb109077f6d24160ee",
    "WANT_FRAME": "a37016b37695e80ab46a24c96c8acf433a70d78d404c61590dd783637a0d5fa1",
    "NO_WANT_FRAME": "a761c878034379db9e883ec1a6f972a12901ea0dc6acd32476540dd35ee05203",
    "DIRECTIVE": "0c1464919c9503e3baedc691357a8a2eb3b79499dba35cfa519433a7e7e0aba1",
}
OPENER = ("speak first, unprompted", "nothing was said to you", "choosing to speak first",
          "nobody said anything to me")


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def test_every_other_remarks_frame_and_directive_are_byte_identical():
    from brain.social import l4, submit

    assert {k: _sha(getattr(l4 if k != "DIRECTIVE" else submit, k)) for k in PINNED} == PINNED
    for origin in ("notice", "curiosity", "intention", ""):
        frame = l4.words_frame(subject="the red mug", origin=origin, why="gate")
        assert frame.startswith(l4.WORDS_FRAME) and "the red mug" in frame
    turn = submit.remark_turn(session_id=SESSION, system_context="x")
    assert turn.text == submit.DIRECTIVE and turn.directives == (submit.DIRECTIVE,)


async def test_an_afterthoughts_frame_never_says_it_speaks_first(store):
    from brain.social import l4, moment, submit

    engine, _gateway, after = shop_rig(store, reply="It closes at six today.")
    await his_turn(engine, ASKED)
    await after.drain()
    (row,) = items(store)
    subject = moment._want_subject(agenda.to_candidate(row, now=after.now()))
    frame = l4.words_frame(subject=subject, origin=ORIGIN, why=row["why"])
    #: Read with fallbacks so the pre-fix tree fails on the words, not a name.
    directive = getattr(l4, "directive_for", lambda _origin: submit.DIRECTIVE)(ORIGIN)
    try:
        turn = submit.remark_turn(session_id=SESSION, system_context=frame,
                                  directive=directive)
    except TypeError:
        turn = submit.remark_turn(session_id=SESSION, system_context=frame)
    for text in (frame, turn.text, *turn.directives):
        for phrase in OPENER:
            assert phrase not in text, (phrase, text)
    assert "You have just finished answering him" in frame
    assert "continues that answer" in frame
    for rule in ("no greeting", "no farewell", "no emotion tag alone", "not a new subject",
                 "say plainly what was wrong", "never mention a lookup"):
        assert rule in frame, rule
    assert "It closes at six today." in frame and ASKED in frame
    assert directive != submit.DIRECTIVE and "continue" in directive


# ======================================================================
# 11. the mechanical drop after the words call (run 3's own follow-ups)
# ======================================================================

#: Run 3 (`bench/646/arms-own.jsonl`), verbatim: the replies and what the
#: words job wrote after them.
R3_REPLY_1 = ("Let me check what's happening in Sidney this weekend. The Santa Claus "
              "Parade looks like the big one.")
R3_REPLY_3 = ("[EMOTION:curious] The fireware story. The bioware story. "
              "[EMOTION:thinking] I've got the fireware one. Bioware's new to me. Which "
              "one do you want told?")
R3_REPLY_4 = ("[EMOTION:curious] I've got Terra Incognita held back for you, but that's "
              "not really \"any.\" Want me to look at what's fresh in your library, or "
              "play something I'd pick?")
R3_REPLY_5 = "Ryan, I'm not sure what you mean by six words. What are you referring to?"
R3_REPLY_11 = ("[EMOTION:thinking] The gull with the sore ankle? That was just a seagull "
               "with a thorn in its foot, I think. [EMOTION:curious] What kind was it, gall?")
R3_FOLLOW = {
    1: "[EMOTION:curious]",
    3: ("The fireware story. The bioware story. I've got the fireware one. Bioware's "
        "new to me. Which one do you want told?"),
    4: ("Oh, and NPR just dropped their list of the 124 best songs of 2024. Could be a "
        "decent place to dig for something new."),
    5: "Hey Ryan.",
    6: "",
    11: "Actually, gall. I said gull and that was wrong, that bird was a gull with a sore ankle.",
}


def _reason(text: str, reply: str) -> str:
    assert at_mod is not None and hasattr(at_mod, "drop_reason"), "no drop rule"
    return at_mod.drop_reason(text, reply)


async def test_run_3s_empty_tag_greeting_and_repeat_follow_ups_are_dropped():
    assert _reason(R3_FOLLOW[1], R3_REPLY_1) == "tag_alone"
    assert _reason(R3_FOLLOW[5], R3_REPLY_5) == "greeting"
    assert _reason(R3_FOLLOW[3], R3_REPLY_3) == "repeat"
    assert _reason(R3_FOLLOW[6], R3_REPLY_1) == "empty"
    assert _reason("Goodnight, Ryan.", R3_REPLY_1) == "farewell"


async def test_run_3s_real_continuations_are_spoken():
    assert _reason(R3_FOLLOW[4], R3_REPLY_4) == ""
    assert _reason(R3_FOLLOW[11], R3_REPLY_11) == ""


def _follow_up_rig(store, follow_up: str):
    from brain.social import l4
    from brain.turn.gates import RemarkHold

    gateway = Check([[TextDelta(text=R3_REPLY_3)], [TextDelta(text=follow_up)]],
                    judge=judged(memory="the stories"),
                    check=lambda req: {"kind": "correction",
                                       "gist": "Bioware is the new one, not fireware.",
                                       "agenda_item": False,
                                       "bears_on": "I've got the fireware one"})
    engine, sink = engine_for(store, gateway, [memory_tool([f"ryan · {SHOP}"], [])],
                              recall=quick_recall([]))
    engine.history_gate = lambda sid: everything_landed(engine)
    engine.remark_silence = lambda: RemarkHold(speak=l4.speakable)
    after = attach(engine, store, gateway)
    return engine, sink, after


async def _speak_follow_up(engine, store, after):
    from brain.social import l4
    from brain.social.submit import remark_turn

    await his_turn(engine, "The fireware story. The bioware story.")
    await after.drain()
    (row,) = items(store)
    before = len(engine.broadcast.of("assistant_delta"))
    directive = getattr(l4, "directive_for", lambda _o: None)(ORIGIN)
    kw = {"directive": directive} if directive else {}
    run_id, _adm = await engine.submit(remark_turn(session_id=SESSION, agenda_id=row["id"],
                                                   system_context="(follow-up)", **kw))
    await engine.settle()
    await after.drain()
    said = "".join(f["text"] for f in engine.broadcast.of("assistant_delta")[before:])
    return run_id, said


@pytest.mark.parametrize("n", [1, 3, 5, 6])
async def test_a_dropped_follow_up_never_reaches_the_speaker_and_is_not_retried(store, n):
    engine, _sink, after = _follow_up_rig(store, R3_FOLLOW[n])
    run_id, said = await _speak_follow_up(engine, store, after)
    assert said.strip() == "", "nothing of it reached the speaker"
    if n != 6:
        drops = [r["json"] for r in store.query("ledger", where={"source": "gateway"})
                 if isinstance(r["json"], dict)
                 and r["json"].get("event") == "afterthought.dropped"]
        assert [d["run_id"] for d in drops] == [run_id]
        assert drops[0]["reason"] == {1: "tag_alone", 3: "repeat", 5: "greeting"}[n]
        assert items(store) == [], "never retried: its item left the agenda"


async def test_a_real_continuation_is_spoken(store):
    engine, _sink, after = _follow_up_rig(store, R3_FOLLOW[4])
    _run_id, said = await _speak_follow_up(engine, store, after)
    assert "NPR just dropped their list" in said


# ======================================================================
# 12. decision 260: only a correction is spoken
# ======================================================================


#: BRIEF 660, his word on the ten ("turn on additions"): an addition is live
#: now (`test_660_the_follow_ups_that_are_not_corrections_get_better.py`); a
#: question is still recorded and never spoken.
@pytest.mark.parametrize("kind", ["question"])
async def test_an_addition_or_question_is_recorded_and_never_spoken(store, kind):
    gist = {"addition": "It also opens at nine on Sundays.",
            "question": "Do you need it before Sunday?"}[kind]
    engine, gateway, after = shop_rig(
        store, reply="It closes at five today.",
        check=lambda req: {"kind": kind, "gist": gist, "agenda_item": False,
                           "bears_on": "the hardware shop on Elm"})
    await his_turn(engine, ASKED)
    await after.drain()
    assert len(gateway.checks) == 1, "still judged"
    assert items(store) == [] and openings(store) == [], "never offered, never spoken"
    (row,) = rows(store)
    assert row["outcome"] == "not_live" and row["kind"] == kind
    assert row["text"] == gist, "its words are on the row"
    assert row["would_drop"] == ""
    #: The result stays kept for his next turn.
    assert the_lookup(engine).state == KEPT


async def test_a_not_live_kind_records_what_the_drop_would_have_done(store):
    engine, _gateway, after = shop_rig(
        store, reply="It closes at five today.",
        check=lambda req: {"kind": "question", "gist": "It closes at five today.",
                           "agenda_item": False, "bears_on": "the hardware shop on Elm"})
    await his_turn(engine, ASKED)
    await after.drain()
    (row,) = rows(store)
    assert row["outcome"] == "not_live" and row["would_drop"] == "repeat"
