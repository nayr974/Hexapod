"""BRIEF 633: a lively exchange shows in how it replies.

Four readers of 632's `engagement`, none with a copy of its arithmetic:

(1) THE REPLY IS TOLD: the self block's mood line (629's) gains one clause in
    three states (he is keeping it short / ordinary: nothing / lively), in the
    live tail; the sealed head is byte-equal across the three. Planning's
    rider 1: in the LIVELY state only, the tail's "On my mind, on what he just
    said" is offered as something this reply may go on to, the reply may end
    with one sentence of its own, and an item taken up inside the reply is
    marked raised.
(3) THE MOOD HEARS IT: a lively run lifts 627's fast layer; one miss is
    nothing, a run of them sours it.
(4) THE BODY ATTENDS: at raised engagement the asides come less often and are
    shorter; at baseline as today.

Part (2) is not built: it reads 619's vectors, and 619 has not landed.

DOUBLES ONLY: real `Store`s under tmp_path, a word-count token counter, a
scripted gateway. Bench sessions are `bench-633-*`.
"""

from __future__ import annotations

import json
import pathlib
import shutil
import time
from typing import Any

import pytest
from brain.context import blocks
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.gateway import TextDelta
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from brain.turn.turns import Turn
from mind.common import write_state

from mind import agenda, curiosity, engagement, mood
from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
SESSION = "bench-633"
WHO = "Ryan"
BLOCK = 1600
KETTLE_Q = "Why does the kettle click twice before it boils?"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-633.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return len(text.split())


#: The test's OWN soul (687's way): the prefix it compares never carries the
#: tree's `prompts/SOUL.md`, so an edit to the soul cannot move either side.
FIXTURE_SOUL = "# Soul\n\nA fixture soul, owned by brief 633's test.\n"


def fixture_prompts(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "prompts"
    shutil.copytree(REPO / "prompts", root)
    (root / "SOUL.md").write_text(FIXTURE_SOUL, "utf-8")
    return root


def assembler(store: Any, prompts: pathlib.Path) -> ContextAssembler:
    asm = ContextAssembler(prompts, count_tokens=stub_tokens, block=BLOCK,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=history_mod.HistorySource(store, tail=True),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def talk(now: float, kind: str) -> dict[str, Any]:
    """An engagement row in one of the three states, built by 632's own moves."""
    st = engagement.fresh()
    t = now - 40.0
    lines = ["I was listening to Miles Davis earlier", "Yes, the trumpet on So What",
             "Coltrane plays on that record too", "And Bill Evans on piano"]
    n = {"lively": 4, "ordinary": 1, "brief": 1}[kind]
    for i in range(n):
        engagement.take_turn(st, who=WHO, text=lines[i], families=(), at=t, run_id=f"h{i}")
        engagement.take_robot_line(st, text="Kind of Blue is a great one.", at=t + 1.0,
                                   spoken_ms=1500, outcome="spoken", volunteered=False,
                                   run_id=f"h{i}")
        t += 8.0
    if kind == "brief":
        engagement.take_robot_line(st, text="Did you see the game last night?", at=t,
                                   spoken_ms=1500, outcome="spoken", volunteered=True,
                                   run_id="v1")
        engagement.take_turn(st, who=WHO, text="Yes. Sure, whatever.", families=(),
                             at=t + 4.0, run_id="h9")
    assert engagement.talk_state(st, now) == kind, (kind, st["people"])
    return st


def put_talk(store: Any, state: dict[str, Any]) -> None:
    write_state(store, engagement.STATE, state, writer=engagement.WRITER)


def calm_mood(now: float) -> dict[str, Any]:
    state = mood.fresh_state(now, alone=False)
    state["valence"] = state["slow_valence"] = mood.BASE_V
    state["arousal"] = state["slow_arousal"] = 0.45
    mood.derive(state, now)
    state["updated_at"] = now
    return state


def _bytes(messages) -> str:
    return json.dumps(messages, sort_keys=True, ensure_ascii=False)


# ======================================================== (1) the reply is told


def test_the_three_states_come_from_the_level_and_its_direction():
    now = time.time()
    for kind in engagement.TALK_STATES:
        talk(now, kind)
    #: Baseline with no one is ordinary; a brief spell passes with its half-life.
    assert engagement.talk_state(None, now) == engagement.TALK_ORDINARY
    brief = talk(now, "brief")
    assert engagement.talk_state(brief, now + engagement.HALF_LIFE_S + 60.0) == \
        engagement.TALK_ORDINARY


def test_the_clause_differs_in_the_three_states_and_states_only_the_fact():
    """Planning's ruling on the hold: the tail says the fact, in the mood
    line's own voice; what a lively talk allows is sealed beside its rule."""
    clauses = {k: engagement.TALK_CLAUSES[k] for k in engagement.TALK_STATES}
    assert clauses["ordinary"] == ""
    assert clauses["lively"] == "the talk is lively"
    assert clauses["brief"] and clauses["brief"] != clauses["lively"]
    for text in clauses.values():
        low = text.lower()
        #: No instruction, and nothing that reads as a label or a quote.
        assert not any(w in low for w in ("may", "can", "should", "fits", "so ", "reply"))
        assert ":" not in text and '"' not in text


#: The sealed exceptions, each in the same sentence as the rule it relaxes
#: (reworded by 709: the exception is exactly one further sentence).
AGENTS_RULE = ("one plain sentence with a subject and a verb, then stop: that is the "
               "whole reply. When your mood line says the talk is lively, the reply may "
               "go on by exactly one sentence that moves the talk forward, and then it "
               "stops; nothing else is added.")
MIND_RULE = ("I bring one of these in only where it bears on his turn, or, when my "
             "mood line says the talk is lively, in exactly one sentence after "
             "answering, where it touches what he just said, and nothing after it.")


def test_each_rule_carries_its_lively_exception_in_the_same_sentence():
    agents = (REPO / "prompts" / "AGENTS.md").read_text("utf-8")
    assert AGENTS_RULE in agents
    assert MIND_RULE in blocks.ON_MY_MIND_INSTRUCTION
    assert blocks.ON_MY_MIND_INSTRUCTION.startswith("This is background, not something to say")
    #: The exceptions name the fact the tail states, word for word.
    assert engagement.TALK_CLAUSES["lively"] in AGENTS_RULE
    assert engagement.TALK_CLAUSES["lively"] in MIND_RULE


def test_the_clause_rides_the_live_self_block_and_the_sealed_head_is_byte_equal(
        store, tmp_path):
    """THE COST, DERIVED AND NOT PINNED (687's way): the sealed head is built in
    each of the three states on the test's own prompt set; the three must be
    byte-equal, and the live build of each carries its own clause in the tail
    and nowhere in the system message."""
    now = time.time()
    asm = assembler(store, fixture_prompts(tmp_path))
    write_state(store, mood.STATE, calm_mood(now), writer=mood.WRITER)
    sealed, live = {}, {}
    for kind in engagement.TALK_STATES:
        put_talk(store, talk(now, kind))
        sealed[kind] = _bytes(asm.build("", session_id=SESSION, sealed_only=True).messages)
        live[kind] = asm.build("what are you up to", speaker=WHO, session_id=SESSION, now=now)
    assert FIXTURE_SOUL.strip().splitlines()[-1] in sealed["ordinary"]
    assert sealed["brief"] == sealed["ordinary"] == sealed["lively"], (
        "the sealed head moved with the state of the talk")
    assert live["brief"].messages[0] == live["ordinary"].messages[0] == \
        live["lively"].messages[0], "the clause reached the system message"
    for kind in ("brief", "lively"):
        clause = engagement.TALK_CLAUSES[kind]
        tail = live[kind].messages[-1]["content"]
        mood_line = next(line for line in tail.splitlines() if line.startswith("Mood:"))
        assert clause in mood_line, (kind, mood_line)
        #: The fact's words are in the sealed exceptions by design; the line
        #: that states it is not.
        assert mood_line not in sealed[kind]
        assert live[kind].talk == kind
    tails = {k: v.messages[-1]["content"] for k, v in live.items()}
    assert engagement.TALK_CLAUSES["lively"] not in tails["ordinary"]
    assert engagement.TALK_CLAUSES["brief"] not in tails["ordinary"]
    #: The exception is in the head, ONCE, the same bytes in every state;
    #: the tail carries the fact and no instruction.
    assert AGENTS_RULE in sealed["ordinary"]
    for kind in engagement.TALK_STATES:
        assert AGENTS_RULE not in tails[kind]
        assert blocks.ON_MY_MIND_INSTRUCTION not in tails[kind]


def test_with_no_mood_line_the_fact_is_a_sentence_and_never_a_label(store, tmp_path):
    now = time.time()
    put_talk(store, talk(now, "lively"))
    asm = assembler(store, fixture_prompts(tmp_path))
    tail = asm.build("what are you up to", speaker=WHO, session_id=SESSION,
                     now=now).messages[-1]["content"]
    lines = tail.splitlines()
    assert "The talk is lively." in lines, tail
    #: No `Label: text` line above his `Ryan: ...`: that shape read as a
    #: transcript and the reply copied his line back.
    self_block = tail[tail.index("## Self (live)"):].split("\n\n")[0].splitlines()[1:]
    assert self_block and not any(":" in line.split(" ")[0] for line in self_block), self_block


def test_the_inner_lifes_pass_is_not_told_the_talk():
    from brain.context.self_block import compose

    now = time.time()
    state = {engagement.STATE: talk(now, "lively"), mood.STATE: calm_mood(now)}
    spoken = compose(state, now=now)
    inner = compose(state, now=now, inner=True)
    assert any(engagement.TALK_CLAUSES["lively"] in line for line in spoken)
    assert not any(engagement.TALK_CLAUSES["lively"] in line for line in inner)


GUITAR_KEY = "curiosity.which-guitar-strings-he-likes-best"
GUITAR_Q = "Which guitar strings does he like best?"
GUITAR_TURN = "I put new guitar strings on this morning"


def test_only_a_lively_talk_counts_what_is_on_its_mind_as_offered(store, tmp_path):
    now = time.time()
    asm = assembler(store, fixture_prompts(tmp_path))
    asm.on_my_mind_held = ((GUITAR_KEY, GUITAR_Q),)
    asm.on_my_mind_carried = (("curiosity.why-the-kettle-clicks", KETTLE_Q),)
    built = {}
    for kind in engagement.TALK_STATES:
        put_talk(store, talk(now, kind))
        built[kind] = asm.build(GUITAR_TURN, speaker=WHO, session_id=SESSION, now=now)
    for kind, ctx in built.items():
        tail = ctx.messages[-1]["content"]
        assert blocks.ON_MY_MIND_ON_TURN_HEADER in tail, kind
        #: The section is the same in every state: what a lively talk allows
        #: is sealed ("Background as above").
        assert blocks.ON_MY_MIND_ON_TURN_INSTRUCTION in tail, kind
        if kind == "lively":
            assert ctx.offered == ((GUITAR_KEY, GUITAR_Q),
                                   ("curiosity.why-the-kettle-clicks", KETTLE_Q))
        else:
            assert ctx.offered == (), kind


class ScriptedGateway:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.requests: list = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run(self.replies.pop(0) if self.replies else "Okay.")

    async def _run(self, reply):
        yield TextDelta(text=reply)

    async def aclose(self) -> None:
        pass


def _raised(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": agenda.LEDGER_SOURCE},
                                           order="id")
            if isinstance(r["json"], dict) and r["json"].get("event") == agenda.EVENT_RAISED]


async def _one_reply(store, tmp_path, kind: str) -> tuple[str, list[dict[str, Any]]]:
    now = time.time()
    key = curiosity.add(store, KETTLE_Q, now=now - 900)["key"]
    agenda.offer(store, agenda.Item(subject=KETTLE_Q, origin="curiosity", store_key=key),
                 now=now - 800)
    put_talk(store, talk(now, kind))
    asm = assembler(store, fixture_prompts(tmp_path))
    asm.on_my_mind_carried = ((key, KETTLE_Q),)
    gw = ScriptedGateway("Same here, and it reminds me: why does the kettle click "
                         "twice before it boils?")
    engine = RunEngine(store=store, gateway=gw, assembler=asm, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0)
    await engine.submit(Turn(text="I made tea and it was lovely", session_id=SESSION,
                             speaker=WHO, via="voice"))
    await engine.settle()
    return key, _raised(store)


@pytest.mark.asyncio
async def test_an_item_taken_up_inside_a_lively_reply_is_marked_raised(store, tmp_path):
    key, raised = await _one_reply(store, tmp_path, "lively")
    assert [r.get("origin") for r in raised] == [agenda.TAKEN_UP_ORIGIN], raised
    ident = next(str(r["id"]) for r in agenda.load(store)["items"]
                 if r.get("store_key") == key)
    assert agenda.raised_at(agenda.load(store), ident) is not None


@pytest.mark.asyncio
async def test_the_same_reply_in_an_ordinary_talk_raises_nothing(store, tmp_path):
    _key, raised = await _one_reply(store, tmp_path, "ordinary")
    assert raised == []


def test_a_question_with_no_agenda_item_is_spent_as_asked(store):
    from brain.social.perform import taken_up_raise

    now = time.time()
    key = curiosity.add(store, KETTLE_Q, now=now - 900)["key"]
    assert taken_up_raise(store, key, KETTLE_Q, at=now) is True
    assert _raised(store) == []
    assert taken_up_raise(store, "preoccupation.something", "x", at=now) is False


# ========================================================= (3) the mood hears it


def _fast(state: dict[str, Any]) -> float:
    return float(state.get("fast_valence") or 0.0)


def _misses(n: int, t0: float) -> list[dict[str, Any]]:
    st = engagement.fresh()
    st["current"] = WHO
    return [engagement.miss(st, WHO, now=t0 + i * 90.0, why="volunteered") for i in range(n)]


def test_one_miss_is_nothing_and_a_run_of_them_sours_it(store):
    now = time.time()
    t0 = now - 600.0
    write_state(store, mood.STATE, calm_mood(t0 - 1.0), writer=mood.WRITER)
    one = _misses(1, t0)
    assert engagement.feel(store, one, now=now) == 1
    after_one = store.get("state", mood.STATE)["json"]
    #: Under a twentieth of the scale: the line's word does not move.
    assert -mood.FEEL_V_STEP / 2 < _fast(after_one) < 0.0
    assert mood.feel_words(mood.BASE_V + _fast(after_one), 0.45) == \
        mood.feel_words(mood.BASE_V, 0.45)

    write_state(store, mood.STATE, calm_mood(t0 - 1.0), writer=mood.WRITER)
    run = _misses(4, t0)
    assert engagement.feel(store, run, now=now) == 4
    after_run = store.get("state", mood.STATE)["json"]
    assert _fast(after_run) <= -mood.FEEL_V_STEP, after_run["fast_valence"]
    assert engagement.MISS_CAUSE in json.dumps(after_run["traces"])


def test_a_sustained_lively_exchange_lifts_it(store):
    now = time.time()
    write_state(store, mood.STATE, calm_mood(now - 120.0), writer=mood.WRITER)
    st = engagement.fresh()
    t = now - 100.0
    moves = []
    for i in range(5):
        moves.append(engagement.take_turn(st, who=WHO, text=f"Miles Davis record {i}",
                                          families=(), at=t, run_id=f"h{i}"))
        engagement.take_robot_line(st, text="Yes, that one.", at=t + 1.0, spoken_ms=1200,
                                   outcome="spoken", volunteered=False, run_id=f"h{i}")
        t += 8.0
    pushes = engagement.mood_pushes(moves)
    #: The first exchanges are not yet lively; the later ones lift it.
    assert 0 < len(pushes) < len(moves)
    engagement.feel(store, moves, now=now)
    assert _fast(store.get("state", mood.STATE)["json"]) > 0.0


def test_the_fold_feeds_the_mood(store, monkeypatch):
    seen = []
    monkeypatch.setattr(engagement, "feel", lambda s, moves, now: seen.append(list(moves)))
    st = engagement.fresh()
    st["cursor"] = 1
    st["current"] = WHO
    st["pending"] = {"who": WHO, "deadline": 10.0, "why": "volunteered"}
    engagement.fold(store, st, now=100.0, session=SESSION)
    assert seen and seen[0][0]["move"] == engagement.MISS


# ========================================================= (4) the body attends


def test_the_gaze_holds_on_him_longer_at_raised_engagement_and_as_today_at_baseline():
    f = 0.8
    base = moment_mod.glance_aside_period_s(f=f, robot_speaking=False)
    assert moment_mod.glance_aside_period_s(f=f, robot_speaking=False, engagement=0.0) == base
    assert base == rows.GLANCE_ASIDE_HIGH_S
    raised = moment_mod.glance_aside_period_s(f=f, robot_speaking=False, engagement=0.9)
    assert raised[0] > base[0] and raised[1] > base[1]
    assert moment_mod.glance_aside_dwell_s(engagement=0.0) == rows.GLANCE_ASIDE_DWELL_S
    short = moment_mod.glance_aside_dwell_s(engagement=0.9)
    assert short[1] < rows.GLANCE_ASIDE_DWELL_S[1] and short[0] < rows.GLANCE_ASIDE_DWELL_S[0]


def _driven(level: float) -> tuple[int, float]:
    """The live wiring's two seams (`app._aside_band`, `app._aside_dwell`) at
    `level`, driven through 226's driver for ten minutes of his face: how
    many asides, and the longest dwell away from him."""
    from tests.rules import test_gaze_aside as ga

    d = ga.driver(band=lambda factor: moment_mod.glance_aside_period_s(
        f=0.8, robot_speaking=False, rest_factor=factor, engagement=level),
        dwell=lambda: moment_mod.glance_aside_dwell_s(engagement=level))
    dwells: list[float] = []
    t = 0.0
    while t < 600.0:
        before = d.counts.asides
        d.tick(t)
        if d.counts.asides != before:
            dwells.append(d._aside_until - t)
        d.on_frame(ga.face(), t)
        t += 0.1
    return d.counts.asides, max(dwells)


def test_the_driven_head_looks_away_less_often_and_comes_back_sooner():
    base_n, base_dwell = _driven(0.0)
    raised_n, raised_dwell = _driven(0.9)
    assert base_n > raised_n > 0, (base_n, raised_n)
    assert raised_dwell < base_dwell
    assert raised_dwell <= rows.GLANCE_ASIDE_DWELL_S[1] * engagement.aside_dwell_factor(0.9)


def test_the_right_antenna_is_not_driven_harder():
    src = (REPO / "mind" / "src" / "mind" / "engagement.py").read_text("utf-8")
    assert "antenna" not in src.split("GAZE_CUT = ")[1].split("\n\n\ndef ")[0].lower()
