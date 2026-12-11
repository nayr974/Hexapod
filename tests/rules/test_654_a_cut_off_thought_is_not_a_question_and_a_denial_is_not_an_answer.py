"""BRIEF 654: a cut-off thought is not a question, and a denial is not an answer.

Built from gx10-1's rows (read 2026-11-26, read-only):

* inner-life pass r574dbf1f152d, output turn 35341 (2026-11-20T01:20:53Z,
  `completion_tokens` 512 = the engine's `max_tokens`), ended inside
  `WONDER Whether the recall tool's`; that half line was minted as
  `curiosity.whether-the-recall-tool-s` and raised to him at 22:41:59Z;
* goal-step pass rae0dca9a640a (04:52:30Z) stepped "clarify 'hard manager'
  role" and wrote one DETAIL tagged to another curiosity
  (`when-a-line-he-says-is-a-direct-quote...`), filed as the goal's finding 1;
* his reply at 22:42:26Z, "I don't know what you're talking about.", resolved
  the curiosity as answered at 22:46:52Z and stored a told fact as his words;
  the topic item stayed on the agenda;
* `invited.item_text` marked only `fact.*` rows with decision 214's mark.

Real `Store` under tmp_path, the real `RunEngine` and `ContextAssembler`; no
model is called. Every instant derives from the box's clock or a seeded row.
"""

from __future__ import annotations

import asyncio
import random
import time

import pytest
from brain.context import invited
from brain.gateway import TextDelta, UsageDelta
from brain.mind_loop import cut_lines, deliver, route_effects
from brain.mind_loop import inner_life as il
from brain.mind_loop import subconscious as sc
from brain.social import moment as moment_mod
from brain.social import perform
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, RunEngine
from brain.turn import engine as engine_mod
from mind.candidates import Candidate
from mind.common import epoch

from mind import agenda, cooling, curiosity, goals, people
from tests.rules.test_465_an_inner_life_pass_thinks_it_does_not_answer import assembler
from tests.rules.test_social_perform import _SubmitEngine

SESSION = "reachy"
IV = deliver.PROPOSER_SESSION
BOUND = 512
#: Turn 35341's closing lines, verbatim (its DETAIL source shortened).
CUT_OUTPUT = (
    "FEEL focused 0.5\n"
    #: BRIEF 957: the NOTE line now ends with what it rests on.
    "NOTE spent the quiet on whether anchors or retrieval is what raises my score "
    "[rests: guess]\n"
    "WONDER Whether the recall tool's")
CUT_KEY = "curiosity.whether-the-recall-tool-s"
CUT_QUESTION = "Whether the recall tool's"
DETAIL_ON_IT = ("The recall tool returns two different things and only one of them is "
                "me: moments and days are my own written lines, a fact is a record "
                "written on others' authority.")
HIS_DENIAL = "I don't know what you're talking about."
RAISE_LINE = ("[EMOTION:thinking] Ryan, that thing about remembering -- the part where "
              "pulling a memory out makes it easier to get back later. I can't find the "
              "source I thought I had for it.")
GOAL = "clarify 'hard manager' role"
QUOTE_Q = ("When a line he says is a direct quote from a book, is he testing whether "
           "I catch it or just reading aloud?")
SHERLOCK = ("\"The proof was in three long slips\" is Holmes in \"The Adventure of the "
            "Three Students\", spoken by the tutor about his rummaged papers.")
SHERLOCK_URL = "https://www.arthur-conan-doyle.com/wiki/The_Adventure_of_the_Three_Students"


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-654.db") as s:
        yield s


class _Gateway:
    """One scripted reply, with the usage the engine reads its tokens from.
    BRIEF 657: a reply at its bound is given one closing step, and `then` is
    that step's reply, here cut at its own bound in turn."""

    def __init__(self, reply: str, completion_tokens: int,
                 then: tuple[str, int] = ("", 0)) -> None:
        self.replies = [(reply, completion_tokens), then]

    def stream_turn(self, req):
        return self._run(*(self.replies.pop(0) if self.replies else ("", 0)))

    async def _run(self, reply: str, made: int):
        yield TextDelta(text=reply)
        yield UsageDelta(prompt_tokens=10, cached_tokens=0, completion_tokens=made)

    async def aclose(self) -> None:
        pass


def _mind(store, reply: str, completion_tokens: int, then: tuple[str, int] = ("", 0)):
    from brain.mind_loop.loop import MindConfig, MindLoop

    asm = assembler(store)
    asm.align(lambda t: int(round(len(t.split()) / 0.75)))
    engine = RunEngine(store=store, gateway=_Gateway(reply, completion_tokens, then),
                       assembler=asm, broadcast=lambda s, f: None,
                       clock=ManualClock(1000.0), merge_window_s=0.0, max_tokens=BOUND)
    #: BRIEF 657: the pass's own bound, held at 654's figure here
    engine.max_pass_tokens = BOUND
    return MindLoop(store=store, gateway=None, engine=engine,
                    config=MindConfig(enabled=True, inner_life=True), clock=time.time)


def _row(store, key: str):
    got = store.get("state", key)
    return got["json"] if got else None


def _ledger(store, event: str) -> list[dict]:
    rows = [r["json"] for r in store.query("ledger", order="id asc")]
    return [r for r in rows if isinstance(r, dict) and r.get("event") == event]


def _facts(store) -> list[tuple[str, dict]]:
    return [(r["key"], r["json"]) for r in store.query("state")
            if str(r.get("key") or "").startswith("fact.")]


# ------------------------------------------------------------ (1) the cut


@pytest.mark.asyncio
async def test_a_cut_off_wonder_mints_nothing(store):
    #: BRIEF 657: the pass at its bound is given its closing step, and the
    #: step is cut inside the same half line: that line still mints nothing
    cut_again = (CUT_OUTPUT.rpartition("\n")[2], engine_mod.PASS_CLOSING_TOKENS)
    got = await il.InnerLife(_mind(store, CUT_OUTPUT, BOUND, cut_again)).mull("act")
    #: the half line is never a question
    assert _row(store, CUT_KEY) is None
    assert got["effects"]["WONDER"] == 0
    assert got["effects"]["drops"][deliver.CUT_DROP] == 1
    #: the lines the output closed are kept
    assert got["effects"]["NOTE"] == 1


@pytest.mark.asyncio
async def test_the_same_line_under_the_bound_is_a_question(store):
    """The control: the rule is the bound, not the words. BRIEF 697c (2): a
    WONDER mints by its line to him, so the control carries one."""
    line = "Does the recall tool keep your days apart?"
    await il.InnerLife(_mind(store, f"{CUT_OUTPUT} | {line} [rests: guess]",
                             BOUND - 100)).mull("act")
    from brain.tools.memory import curiosity_key

    row = _row(store, curiosity_key(line))
    #: BRIEF 957: a wonder resting on its guess keeps its thought marked.
    assert row["question"] == line and row["thought"] == f"(my guess) {CUT_QUESTION}"


def _seed_cut_run(store, *, run_id: str = "r574dbf1f152d") -> float:
    """The pass's run rows and its output turn, as gx10-1 holds them."""
    for state in ("PENDING", "STREAMING"):
        store.append("runs", {"run_id": run_id, "session_id": IV, "state": state},
                     writer="brain.turn")
    store.append("turns", {"session_id": IV, "role": "assistant", "run_id": run_id,
                           "text": "Let me look.\n\n" + CUT_OUTPUT}, writer="brain.turn")
    store.append("runs", {"run_id": run_id, "session_id": IV, "state": "FINAL",
                          "completion_tokens": BOUND}, writer="brain.turn")
    start = epoch(store.query("runs", where={"run_id": run_id}, order="id asc",
                              limit=1)[0]["ts"])
    #: what the pre-654 pass minted from that line, at the pass's instant
    assert route_effects.note_curiosity(store, CUT_QUESTION, now=start,
                                        why="inner_life", rests_on="guess") == CUT_KEY
    return start


def test_the_sweep_retracts_the_record_a_cut_line_minted_once(store):
    start = _seed_cut_run(store)
    seen = cut_lines.would_retract(store, bound=BOUND)
    assert seen["retract"] == [CUT_KEY]
    out = cut_lines.sweep(store, bound=BOUND, now=start + 10.0)
    assert out["retracted"] == [CUT_KEY]
    row = _row(store, CUT_KEY)
    (retraction,) = store.query("ledger", where={"event": cut_lines.EVENT}, limit=5)
    assert row["retracted_by"] == retraction["id"]
    assert row["status"] != "open"
    #: never deleted, and once only
    assert cut_lines.sweep(store, bound=BOUND, now=start + 20.0)["retracted"] == [CUT_KEY]
    assert len(_ledger(store, cut_lines.EVENT)) == 1


# ------------------------------------------------------------ (2) the tag


def _goal(store, at: float) -> dict:
    state = goals.load(store)
    goal = goals.mint(state, title=GOAL, now=at,
                      next_step="Look up who he meant by the hard manager online.")
    assert goal is not None
    goals.save(store, state, now=at)
    return goal


@pytest.mark.asyncio
async def test_a_detail_tagged_elsewhere_is_not_filed_on_the_stepped_goal(store):
    at = time.time()
    other = route_effects.note_curiosity(store, QUOTE_Q, now=at - 600.0, why="inner_life",
                                         rests_on="guess")
    goal = _goal(store, at - 300.0)
    reply = f"DETAIL {other} | {SHERLOCK} | {SHERLOCK_URL}\nTHOUGHT The quote is Holmes."
    loop = _mind(store, reply, 40)
    got = await il.InnerLife(loop).mull(f"goal {goal['id']}",
                                        topic=f"{GOAL} -- for this step of it: look it up")
    (found,) = got["found"]
    assert found["filed"] == other
    out = goals.record_lookup(store, goal["id"], got, now=at)
    #: not the goal's finding, and nothing offered as what the goal found
    assert out["advanced"] is False
    assert not (goals.find(goals.load(store), goal["id"]).get(goals.FINDINGS_FIELD) or [])
    #: filed where its own tag says
    assert any(SHERLOCK in str(d.get("text")) for d in _row(store, other)["details"])


def test_a_detail_tagged_to_the_goal_is_its_finding(store):
    at = time.time()
    goal = _goal(store, at - 300.0)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-654", "found": [
        {"kind": "DETAIL", "key": GOAL, "text": SHERLOCK, "source": SHERLOCK_URL,
         "filed": "", "filed_question": ""}]}, now=at)
    assert out["advanced"] is True


def test_a_detail_naming_nothing_live_is_filed_nowhere(store):
    at = time.time()
    goal = _goal(store, at - 300.0)
    out = goals.record_lookup(store, goal["id"], {"run_id": "r-654", "found": [
        {"kind": "DETAIL", "key": "BC conservation officer complaints", "text": SHERLOCK,
         "source": SHERLOCK_URL, "filed": "", "filed_question": ""}]}, now=at)
    assert out["advanced"] is False


# ------------------------------------------------------------ (3) the denial


def _raised_question(store) -> tuple[str, agenda.Item, float]:
    raised = time.time() - 27.0
    key = route_effects.note_curiosity(store, CUT_QUESTION, now=raised - 600.0,
                                       why="inner_life", rests_on="guess")
    row = _row(store, key)
    row["details"] = [{"text": DETAIL_ON_IT, "source": "recall_memory", "ts": raised - 300}]
    store.set("state", key, {"json": row}, writer="test")
    item = agenda.Item(subject=key, origin="topic", best_moment=agenda.MOMENT_ANY,
                       why="topic", store_key=key, family=key,
                       topic_key=cooling.topic_key(CUT_QUESTION))
    state = agenda.load(store, now=raised)
    agenda.add(state, item, now=raised)
    assert agenda.save(store, state)
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": RAISE_LINE,
                           "speech_outcome": "spoken"},  # BRIEF 715 (6): heard
                 writer="test")
    assert perform._mark_raised(store, {"agenda_id": item.ident(), "origin": "topic"},
                                at=raised, session_id=SESSION)
    return key, item, raised


def _his(store, text: str = HIS_DENIAL) -> dict:
    turn_id = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": text}, writer="test")
    return store.query("turns", where={"id": turn_id}, limit=1)[0]


def test_his_denial_answers_nothing_stores_no_fact_closes_the_record_and_cools_it(store):
    key, item, raised = _raised_question(store)
    turn = _his(store)
    #: the pre-654 take-up of the spoken raise, as `last_bid` wrote it at
    #: 22:42:31Z, does not stand against the rebuff
    agenda.take_up(store, item.ident(), at=epoch(turn["ts"]))

    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)

    row = _row(store, key)
    assert not curiosity.answered_by_him(row)
    assert curiosity.declined_by_him(row)
    assert row["answer"] == "" and row["status"] == "resolved"
    assert row[curiosity.NOT_HIS_FIELD] == f"turn:{turn['id']}"
    #: decision 214: nothing he did not say as a fact is kept as his
    assert _facts(store) == []
    #: its family cools as on a rebuff, and the raise is logged as not his
    fam = agenda.family_row(agenda.load(store), key)
    assert fam["state"] == agenda.FAMILY_COOLING, fam
    assert _ledger(store, cooling.EVENT_NOT_HIS)
    #: never raised again: the item is gone and the question is not minted anew
    assert not [r for r in agenda.load(store)["items"] if r.get("store_key") == key]
    assert curiosity.answered(store, "Whether the recall tool returns my own lines") == key
    assert route_effects.note_curiosity(
        store, "Whether the recall tool returns my own written lines", now=time.time(),
        why="inner_life", rests_on="guess") is None


def test_a_real_answer_still_resolves_as_his(store):
    """The control: an answer is still an answer."""
    key, _item, raised = _raised_question(store)
    _his(store, "It searches the moments first, then the facts.")
    agenda.collect(store, now=raised + cooling.WINDOW_S + 1.0)
    assert curiosity.answered_by_him(_row(store, key))
    #: BRIEF 715 (6): the raise (11-26's, about remembering) never put the
    #: recall-tool question to him, so his answer is no fact he told it.
    assert len(_facts(store)) == 0


def test_the_judgement_of_an_exchange_answers_nothing_on_a_denial(store):
    from brain.mind_loop import curiosity_answers as ca

    key, _item, _raised = _raised_question(store)
    turn = _his(store)
    judge = ca.AnswerJudge(store, gateway=None)
    pool = [(key, _row(store, key), 1.0)]
    ex = ca.Exchange(heard=HIS_DENIAL, said="", who="", run_id="r", session_id=SESSION,
                     turn_id=int(turn["id"]))
    out = judge.apply(ex, int(turn["id"]), HIS_DENIAL, pool, {"answered": [1], "settled": []})
    assert out["closed"] == []
    assert curiosity.is_open(_row(store, key))
    assert _facts(store) == []


def test_nothing_the_subconscious_notices_in_that_exchange_arms_a_want_on_it(store):
    key, _item, _raised = _raised_question(store)
    turn = _his(store)

    class _Mind:
        def __init__(self) -> None:
            self.store = store
            self.gateway = None
            self.config = None
            self.camera_config = None

        def now(self) -> float:
            return time.time()

    fac = sc.Subconscious(_Mind(), onset=lambda: (False, 1), speaking=lambda: False,
                          frame=None, room_text=lambda _now: "")
    event = sc.classify_turn(turn, now=time.time())
    wonder = sc.Thought("Does the recall tool return my own written lines or facts?",
                        sc.KIND_WONDER, 7)
    filed = fac.filed_by_not_his(wonder, [event])
    assert filed.kind == sc.KIND_NOTHING and filed.filed == sc.FILED_NOT_HIS
    #: a thought on another subject in the same exchange is its own
    other = sc.Thought("The lamp by the window has gone warmer tonight.", sc.KIND_NOTICE, 6)
    assert fac.filed_by_not_his(other, [event]).kind == sc.KIND_NOTICE


def test_the_sweep_withdraws_the_one_fact_a_denial_stored(store, monkeypatch):
    #: what the route before 715 (6) wrote, whatever the raise said
    from mind import recount

    monkeypatch.setattr(recount, "asked_in_heard_turn", lambda *_a, **_k: 1)
    key, _item, _raised = _raised_question(store)
    turn = _his(store)
    #: what 22:46:52Z wrote: resolved as his answer, a told fact as his words
    curiosity.resolve(store, key, HIS_DENIAL, now=time.time(), via="asked",
                      source=f"turn:{turn['id']}")
    ((fact, body),) = _facts(store)
    assert body["fact"] == f'Asked "{CUT_QUESTION}", he said: "{HIS_DENIAL}"'
    assert cut_lines.told_key(_row(store, key)) == fact

    out = cut_lines.sweep(store, bound=BOUND, now=time.time())

    assert out["denials"] == [{"key": key, "fact": fact}]
    assert curiosity.declined_by_him(_row(store, key))
    assert _row(store, fact)["status"] == people.FACT_RETRACTED
    assert _ledger(store, "fact.retracted")


# ------------------------------------------------------------ (4) the agenda


def test_a_resolved_records_agenda_item_is_gone_at_the_next_read(store):
    key, item, raised = _raised_question(store)
    assert [r for r in agenda.load(store)["items"] if r.get("store_key") == key]
    curiosity.resolve(store, key, "", now=raised + 5.0, via="search", source="https://x.example")
    assert not [r for r in agenda.load(store)["items"] if r.get("store_key") == key]
    assert _ledger(store, agenda.EVENT_SOURCE_CLOSED)


# ------------------------------------------------------------ the 214 mark


def test_an_inferred_line_in_a_raise_carries_its_mark(store):
    key, item, raised = _raised_question(store)
    now = [1000.0]
    wall = lambda: raised + now[0] - 1000.0  # noqa: E731
    m = moment_mod.Moment(store, rest=None, clock=lambda: now[0], wall=wall)
    gate = moment_mod.Gate(store, m, clock=lambda: now[0], wall=wall, rng=random.Random(7))
    decision = gate.decide(Candidate(source="agenda", target="id:Ryan", value=40.0,
                                     lowest_rung=social_rows.RUNG_WORDS, why="agenda"),
                           episode="e1", present=["id:Ryan"], muted=False)
    assert decision["act"] is True
    decision = {**decision, "store_key": key, "subject": key, "origin": "topic",
                "agenda_id": item.ident()}
    engine = _SubmitEngine(store, "I wondered about the recall tool myself.")
    asyncio.run(perform.perform(decision, store=store, engine=engine, speech_enabled=True,
                                tts_ok=lambda: True, session_id=SESSION, opening="op1",
                                now=raised + 1.0))
    (turn,) = engine.turns
    assert people.THOUGHT_MARK in str(turn.system_context), turn.system_context
    #: and in the invited section's item
    text, mark = invited.item_text(store, {"store_key": key, "subject": key})
    assert CUT_QUESTION in text and mark == people.THOUGHT_MARK
