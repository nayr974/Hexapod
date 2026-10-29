"""TASK 300: the robot's voiced verdicts become its tastes and its opinions.

`docs/architecture/personality.md` 5.3 ("fed by its own voiced verdicts";
"opinions are discrete verdicts pinned to the moment that earned them"),
mind-affect rules 122 to 125, and brief 300 steps 1, 3, 4 and 5.

**THE DEFECT THIS LANDING CLOSES, REPRODUCED ON THE PRE-FIX CODE FIRST.**
`taste.tick`'s `classify` argument has been None since task 14, nothing
scheduled the miner behind its own knob, and `becoming.opinion_add` had no
caller outside `tests/`. So a verdict-bearing turn sitting in the store with
`BRAIN_MIND_TASTE_VERDICTS=1` produced zero charges and zero opinions, 44
nights running (results 263). The first arm below is that call, unchanged.

**THE THIRD STATE IS THE POINT OF HALF THIS FILE.** A classifier that cannot
answer is not a classifier answering no. Four states are kept apart and each
has an arm: an answer that mints, an answer that declines, an answer of
`unclear`, and NO ANSWER AT ALL -- which is the only one that stops the scan.
"""

from __future__ import annotations

import datetime as _dt
import inspect
from zoneinfo import ZoneInfo

import pytest
from brain.decision import questions as q
from brain.decision.client import Decision
from brain.mind_loop import taste_verdict as tv
from brain.mind_loop.loop import TASTE_JOB, MindConfig, MindLoop
from brain.store import Store

from brain import row_keys as bk
from mind import becoming, taste

TZ = ZoneInfo("America/Vancouver")
#: Derived from the row each arm seeds, never from `date.today()` and never a
#: literal the calendar can overtake (CLAUDE.md: "A DATE LITERAL IN A TEST IS
#: A FUSE"). The day is this stamp's own, read back out of it.
NOW = _dt.datetime(2026, 9, 7, 12, tzinfo=TZ).timestamp()

LINE = "I really love the blue mug on this desk, it is the best one"


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: gx10-2 has no brain store and must never have a file
    #: by that name, so the test DB is named for the task.
    with Store.open(tmp_path / "taste300.db") as handle:
        yield handle


def seed_turn(store, text: str = LINE) -> int:
    """`turns.ts` is written by the STORE, not the caller, so no stamp is
    passed and no date is spelled: every date assertion below reads the row
    back (CLAUDE.md: "A test derives its day from the row it seeds")."""
    return store.append(
        "turns",
        {"session_id": "s", "role": "assistant", "text": text},
        writer="test",
    )


def turn_day(store, turn_id: int) -> str:
    row, = store.query("turns", where={"id": turn_id})
    return str(row["ts"])[:10]


class FakeDecisionClient:
    """A decision client with a scripted answer per call.

    Built from the REAL `Decision` type rather than a stand-in namespace, so
    `consume` and the inert watch run their own arithmetic over it (CLAUDE.md:
    "Every stub of a writer's type builds from the real class").
    """

    def __init__(self, answers) -> None:
        self.answers = list(answers)
        self.states: list[str] = []
        self.kinds: list[str] = []

    def decide(self, state: str, question) -> Decision | None:
        self.states.append(state)
        self.kinds.append(question.kind)
        chosen = self.answers.pop(0) if self.answers else None
        if chosen is None:
            #: The client's OWN failure answer. Every reason -- timeout, 401,
            #: malformed, no client -- arrives here as exactly this.
            return None
        probs = {option: 0.0 for option in question.options}
        probs[chosen] = 1.0
        return Decision(kind=question.kind, chosen=chosen, probs=probs,
                        latency_ms=7, state_chars=len(state))


def classifier(*answers) -> tv.VerdictClassifier:
    return tv.VerdictClassifier(FakeDecisionClient(answers))


def charges(store) -> dict:
    return dict(taste.load(store).get("targets") or {})


def opinions(store) -> dict:
    return dict(becoming.opinions_load(store).get("opinions") or {})


# ------------------------------------------------- step 5a: the pre-fix defect


def test_THE_PRE_FIX_CALL_MINTS_NOTHING_from_a_verdict_bearing_turn(store):
    """BRIEF 300 STEP 5, FIRST ARM. The knob on, a verdict in the store, and
    the miner as task 14 left it: `taste_engine.tick(self.store, self.now())`,
    byte for byte the pre-300 body of `MindLoop.tick_taste`.

    Zero charges, zero opinions, and -- the part that made it survive 44
    nights -- a SUCCESSFUL summary and a cursor that never moved, so the
    scheduler's `jobs` row read healthy the whole time.
    """
    seed_turn(store)

    summary = taste.tick(store, NOW)  # the pre-fix call, classify defaulted

    assert summary["scanned"] == 0 and summary["minted"] == 0
    assert summary["classified"] is False
    assert summary["opinions"] == 0
    assert charges(store) == {}
    assert opinions(store) == {}
    assert taste.read_cursor(store) == 0
    assert store.query("ledger", where={"source": "taste"}) == []


def test_THE_SAME_TURN_MINTS_A_CHARGE_AND_AN_OPINION_with_the_classifier(store):
    """And the fix, on the same store and the same line: one charge, one
    opinion, and the SAME TURN ID on both so a reader can walk between them
    (5.3: "pinned to the moment that earned them")."""
    turn_id = seed_turn(store)

    summary = taste.tick(store, NOW, classify=classifier(q.VERDICT_LIKES),
                         objects=["blue mug"])

    assert summary["minted"] == 1 and summary["opinions"] == 1
    row = charges(store)["blue mug"]
    assert row["charge"] > 0 and row["src"] == "verdict"
    assert row["evidence"] == [turn_id]

    opinion = opinions(store)["blue mug"]
    assert opinion["stance"] == pytest.approx(taste.VERDICT_MAG)
    assert opinion["subject"] == "reachy" and opinion["kind"] == "opinion"
    assert opinion["source"] == "verdict"
    assert opinion["evidence"] == [turn_id], "the two rows must share the turn id"
    assert opinion["summary"] == LINE[:taste.OPINION_SUMMARY_CHARS]
    #: The TURN's date, taken off the row this test seeded -- not today's.
    day = turn_day(store, turn_id)
    assert opinion["formed_at"] == day and opinion["last_seen"] == day


def test_THE_OPINIONS_ROW_IS_WRITTEN_BY_BECOMING_and_not_by_the_miner(store):
    """`state.mind.opinions` has one owner. Two writers on one key makes the
    `writer` column -- which is what answers "who wrote this row" for every
    later census -- unanswerable."""
    seed_turn(store)
    taste.tick(store, NOW, classify=classifier(q.VERDICT_LIKES), objects=["blue mug"])

    row = store.get("state", "mind.opinions")
    assert row is not None
    assert row["writer"] == becoming.WRITER == "mind.becoming"
    assert store.get("state", "mind.taste")["writer"] == taste.WRITER


# --------------------------------------------- step 4: the nightly promotes


def test_NIGHTLY_OPINIONS_PROMOTES_TWO_MINTED_OPINIONS(store):
    """BRIEF 300 STEP 4's last clause, driven through the real nightly over a
    state this landing's own code built -- "A reader's fixture is BUILT BY
    CALLING THE WRITER"."""
    first = seed_turn(store, "I love the blue mug")
    seed_turn(store, "I really dislike the loud fan in here")

    summary = taste.tick(
        store, NOW, classify=classifier(q.VERDICT_LIKES, q.VERDICT_DISLIKES),
        objects=["blue mug", "loud fan"])
    assert summary["opinions"] == 2

    out = becoming.nightly_opinions(
        store, None, _dt.date.fromisoformat(turn_day(store, first)),
        tz="America/Vancouver")

    assert sorted(out["promoted"]) == ["blue mug", "loud fan"]
    assert out["active"] == 2 and out["archived"] == []
    #: The promotion's own effect: the taste rows now carry `opinion` as their
    #: highest-confidence source, which is the ratchet rule 108 describes.
    assert charges(store)["blue mug"]["src"] == "opinion"
    assert charges(store)["loud fan"]["charge"] < 0


# ------------------------------------- step 5b: the three states and the fourth


@pytest.mark.parametrize("answer", [
    q.VERDICT_NEITHER, q.VERDICT_NOT_SINCERE, q.VERDICT_UNCLEAR,
])
def test_AN_ANSWER_THAT_DECLINES_ADVANCES_THE_CURSOR_and_mints_nothing(store, answer):
    """Three different answers, one effect on the store and THREE different
    rows. The cursor moves because the line WAS classified."""
    turn_id = seed_turn(store)

    summary = taste.tick(store, NOW, classify=classifier(answer), objects=["blue mug"])

    assert summary["minted"] == 0 and summary["dropped"] == 1
    assert summary["opinions"] == 0 and summary["classified"] is True
    assert taste.read_cursor(store) == turn_id, "an answer advances the cursor"
    assert charges(store) == {} and opinions(store) == {}
    shadow, = store.query("ledger", where={"source": "taste"})
    assert shadow["json"]["answer"] == answer, (
        "the engine's own word must reach the row: `unclear` read back as "
        "`neither` is the collapse this field exists to prevent")


def test_THE_THREE_DECLINING_ANSWERS_ARE_DISTINGUISHABLE_IN_THE_ROWS(store):
    """The arm above proves each one round-trips; this one proves the SET is
    three and not one. A `polarity == 0` census cannot tell them apart, which
    is why the census is on `answer`."""
    for text in ("line one here", "line two here", "line three here"):
        seed_turn(store, text)

    taste.tick(store, NOW, classify=classifier(
        q.VERDICT_NEITHER, q.VERDICT_NOT_SINCERE, q.VERDICT_UNCLEAR))

    rows = store.query("ledger", where={"source": "taste"}, order="id asc")
    assert [r["json"]["polarity"] for r in rows] == [0, 0, 0]
    assert [r["json"]["answer"] for r in rows] == [
        q.VERDICT_NEITHER, q.VERDICT_NOT_SINCERE, q.VERDICT_UNCLEAR]
    assert [r["json"]["sincere"] for r in rows] == [True, False, True], (
        "`unclear` is UNKNOWN, not insincere")


def test_NO_ANSWER_STOPS_THE_SCAN_AND_LEAVES_THE_CURSOR(store):
    """RULE 125, and the fourth state. A service that does not answer is not
    an option of the question: it raises `VerdictUnavailable`, `tick` breaks,
    and the turn is read again next time rather than skipped for ever."""
    seed_turn(store, "I love the blue mug")
    second = seed_turn(store, "and I love the red lamp too")

    summary = taste.tick(store, NOW, classify=classifier(None), objects=["blue mug"])

    assert summary["minted"] == 0 and summary["scanned"] == 0
    assert taste.read_cursor(store) == 0, "the cursor must not advance past it"
    assert charges(store) == {} and opinions(store) == {}
    assert store.query("ledger", where={"source": "taste"}) == []

    #: And the SAME turns are read again when the service is back, including
    #: the second one the stopped scan never reached.
    again = taste.tick(store, NOW, classify=classifier(
        q.VERDICT_LIKES, q.VERDICT_LIKES), objects=["blue mug", "red lamp"])
    assert again["minted"] == 2
    assert taste.read_cursor(store) == second


def test_A_FAILURE_PART_WAY_THROUGH_KEEPS_WHAT_IT_HAD(store):
    """The first line is classified and minted, the second gets no answer. The
    cursor stops at the FIRST, so nothing is lost and nothing is re-minted."""
    first = seed_turn(store, "I love the blue mug")
    seed_turn(store, "and the red lamp")

    summary = taste.tick(store, NOW, classify=classifier(q.VERDICT_LIKES, None),
                         objects=["blue mug", "red lamp"])

    assert summary["minted"] == 1 and summary["opinions"] == 1
    assert taste.read_cursor(store) == first
    assert set(charges(store)) == {"blue mug"}


def test_THE_CLASSIFIER_NEVER_RAISES_INTO_THE_LOOP(store):
    """Brief 300 step 1: "never raises into the loop". `tick` returns a
    summary over a classifier that raises on every call."""
    seed_turn(store)

    def always_raises(text, candidates):
        raise RuntimeError("the service exploded")

    summary = taste.tick(store, NOW, classify=always_raises)
    assert summary["scanned"] == 0 and summary["cursor"] == 0


# ------------------------------------------------- step 5c: the primed guard


def test_THE_PRIMED_SET_DROPS_A_VERDICT(store):
    """Rule 124's self-prime guard (S2, "no echo loop"): a target the self
    already said out loud is not minted from, even on a clean `likes`.

    **THE ARGUMENT HAS NO PRODUCTION SOURCE IN THIS LANDING** and results 300
    section 5 records that: the miner is a batch over historical turns, so
    "already said out loud THIS TICK" has no referent at the call site. The
    rule is exercised here and listed untested in production.
    """
    seed_turn(store)

    summary = taste.tick(store, NOW, classify=classifier(q.VERDICT_LIKES),
                         objects=["blue mug"], primed=["blue mug"])

    assert summary["minted"] == 0 and summary["dropped"] == 1
    assert charges(store) == {} and opinions(store) == {}


# --------------------------------------------------- step 1: the question


def test_THE_QUESTION_IS_DECLARED_ONCE_with_a_kind_the_rows_know():
    """253's shape: one declaration in `ALL_QUESTIONS`, the kind mirrored into
    both `row_keys` modules, and the acting set as DATA."""
    assert q.VERDICT in q.ALL_QUESTIONS
    assert q.VERDICT.kind == bk.DECISION_KIND_VERDICT
    assert q.VERDICT.kind in bk.DECISION_KINDS
    assert q.VERDICT.kind in q.DEFAULT_MIN_P
    #: Five options, inside the engine's own 2-to-6 bound, and every one of
    #: them distinct from the others in what it does.
    assert len(q.VERDICT.options) == 5
    assert q.VERDICT_MINTING == {q.VERDICT_LIKES, q.VERDICT_DISLIKES}
    assert q.VERDICT_MINTING <= set(q.VERDICT.options)
    assert q.VERDICT_CANNOT_TELL == {q.VERDICT_UNCLEAR}
    assert q.VERDICT_CANNOT_TELL.isdisjoint(q.VERDICT_MINTING)
    #: The floor is NOT a chosen value: 255's rule is that a floor comes from
    #: a measured distribution, and this question has none yet. 0.0 is the
    #: value that spends nothing and says so.
    assert q.DEFAULT_MIN_P[q.VERDICT.kind] == 0.0
    assert q.VERDICT.kind not in q.NOT_USABLE, "it HAS a consumer"


def test_THE_TARGET_IS_CONSTRAINED_TO_THE_CANDIDATE_LIST():
    """Rule 123. The service cannot answer this half -- `Question` admits 2 to
    6 options and the candidate list is up to 40 -- so it is resolved here,
    and `accept_verdict` re-checks it on the way in either way."""
    assert tv.resolve_target("I love the blue mug", ["blue mug", "fan"]) == "blue mug"
    #: Longest match wins, so a candidate that is a substring of another does
    #: not steal it.
    assert tv.resolve_target("the blue mug is great", ["mug", "blue mug"]) == "blue mug"
    #: Nothing in the line is nothing resolved -- never the first candidate.
    assert tv.resolve_target("what a day", ["blue mug", "fan"]) is None
    assert tv.resolve_target("", ["blue mug"]) is None
    #: A declining answer resolves no target at all, even when the line names
    #: one: a target with polarity 0 would read as a verdict that was dropped
    #: for its polarity rather than one that was never made.
    assert tv.verdict_of(q.VERDICT_UNCLEAR, LINE, ["blue mug"]).target is None
    assert tv.verdict_of(q.VERDICT_LIKES, LINE, ["blue mug"]).target == "blue mug"


def test_THE_STATE_CARRIES_THE_LINE_AND_THE_CANDIDATES():
    """`build_state` is its own function so this can be a byte comparison, the
    way `client.request_body` is."""
    state = tv.build_state("I love it", ["blue mug", "fan"])
    assert state == (
        "The robot said out loud: I love it\n"
        "Things in the room and subjects the robot has had feelings about: "
        "blue mug, fan")
    assert tv.build_state("hi", []).endswith("(none)")
    #: Capped, so one pathological taste store cannot push the state over
    #: `DECISION_MAX_STATE_CHARS` and turn every call into `state_too_long`.
    many = [f"thing{n}" for n in range(80)]
    assert tv.build_state("hi", many).count(",") == tv.STATE_CANDIDATES_MAX - 1


def test_THE_CLASSIFIERS_COUNTERS_DISCRIMINATE(store):
    """Four numbers, not one. `asked=3, answered=0` and `asked=3, answered=3,
    neither=3` are the same "nothing minted" and completely different faults.
    """
    shim = classifier(q.VERDICT_LIKES, q.VERDICT_UNCLEAR, None)
    assert shim(LINE, ["blue mug"]).target == "blue mug"
    assert shim("another line", ["blue mug"]).answer == q.VERDICT_UNCLEAR
    with pytest.raises(tv.VerdictUnavailable):
        shim("a third line", ["blue mug"])

    counters = shim.counters()
    assert counters["asked"] == 3
    assert counters["answered"] == 2
    assert counters["unavailable"] == 1
    assert counters["by_answer"] == {q.VERDICT_LIKES: 1, q.VERDICT_UNCLEAR: 1}
    assert counters["min_p"] == 0.0


# ----------------------------------------------------- step 3: the job


def test_THE_JOB_IS_PRESENT_UNDER_THE_KNOB_AND_ABSENT_WITHOUT_IT(store):
    """BRIEF 300 STEP 5's fourth arm, both ways round. Before 300 the job was
    unconditional and ran a dry run 68 times a day."""
    from brain.mind_loop import loop as loop_mod

    assert TASTE_JOB not in {spec.name for spec in loop_mod.JOB_SPECS}

    off = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True))
    assert [spec.name for spec in off.knob_jobs()] == []
    assert off._verdict_classifier() is None

    on = MindLoop(store=store, gateway=None,
                  config=MindConfig(enabled=True, taste_verdicts=True),
                  decision_client=lambda: FakeDecisionClient([]))
    specs = {spec.name: spec for spec in on.knob_jobs()}
    assert TASTE_JOB in specs
    spec = specs[TASTE_JOB]
    assert spec.cron == loop_mod.TASTE_CRON == "*/15 6-22 * * *"
    assert spec.misfire == "skip" and spec.wall_cap_s == 60
    assert TASTE_JOB in on.handlers()


def test_THE_KNOBS_LIVENESS_IS_THE_CONSTRUCTOR_IT_GATES(store, caplog):
    """CLAUDE.md: "a knob's liveness is the constructor it gates ... named in
    the child's log". Before 300 this knob was parsed and consulted nowhere.
    """
    import logging

    on = MindLoop(store=store, gateway=None,
                  config=MindConfig(enabled=True, taste_verdicts=True),
                  decision_client=lambda: FakeDecisionClient([]))
    with caplog.at_level(logging.INFO, logger="brain.mind_loop"):
        built = on._verdict_classifier()
    assert isinstance(built, tv.VerdictClassifier)
    assert on._verdict_classifier() is built, "built once, not per tick"
    assert any("BRAIN_MIND_TASTE_VERDICTS" in r.getMessage()
               for r in caplog.records)

    #: THE KNOB ON WITH NO CLIENT IS ITS OWN STATE and says so at WARNING:
    #: "armed" and "answering" are different readings (158).
    caplog.clear()
    lonely = MindLoop(store=store, gateway=None,
                      config=MindConfig(enabled=True, taste_verdicts=True))
    with caplog.at_level(logging.WARNING, logger="brain.mind_loop"):
        assert lonely._verdict_classifier() is None
    assert any("no decision client" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_THE_TICK_READS_THE_ROOMS_OBJECTS_AND_WRITES_ONE_COUNTABLE_ROW(store):
    """Rule 123's `objects` comes from `state.room_now`, read through
    `turn/gates.read_room`; and brief 300 step 1's "writes one countable row".
    """
    seed_turn(store)
    store.set("state", "room_now",
              {"json": {"objects": [{"key": "mug", "label": "blue mug"}]}},
              writer="test")
    client = FakeDecisionClient([q.VERDICT_LIKES])
    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW, decision_client=lambda: client)

    summary = await loop.tick_taste()

    assert summary["objects"] == 1 and summary["minted"] == 1
    assert "blue mug" in client.states[0], "the room's label reached the state"
    assert client.kinds == [q.VERDICT.kind]
    assert set(charges(store)) == {"blue mug"}

    rows = store.query("ledger", where={"source": "taste"}, order="id asc")
    countable = [r for r in rows if r["json"]["event"] == "verdict_classifier"]
    assert len(countable) == 1
    payload = countable[0]["json"]
    assert payload["client"] is True and payload["asked"] == 1
    assert payload["minted"] == 1 and payload["opinions"] == 1
    assert payload["objects"] == 1


@pytest.mark.asyncio
async def test_THE_KNOB_ON_WITH_NO_CLIENT_STILL_WRITES_THE_ROW(store):
    """The case that otherwise looks exactly like a tick that found nothing.
    `client: false` is the discriminator and the row is the only place it is
    countable."""
    seed_turn(store)
    loop = MindLoop(store=store, gateway=None,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW)

    summary = await loop.tick_taste()

    assert summary["minted"] == 0 and summary["classified"] is False
    row, = [r for r in store.query("ledger", where={"source": "taste"})
            if r["json"]["event"] == "verdict_classifier"]
    assert row["json"]["client"] is False
    assert "asked" not in row["json"], "there was no classifier to count"


@pytest.mark.asyncio
async def test_THE_KNOB_OFF_WRITES_NO_ROW_AT_ALL(store):
    """And with the knob off nothing is registered, so nothing fires -- but
    the handler is driven here anyway, because a handler reachable by any
    other route must still be inert."""
    seed_turn(store)
    loop = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True),
                    clock=lambda: NOW)

    await loop.tick_taste()

    assert store.query("ledger", where={"source": "taste"}) == []


def test_OBJECTS_IN_ROOM_IS_TOTAL_OVER_WHAT_THE_ROW_CAN_HOLD():
    """An absent row, an absent key and a malformed entry are all the empty
    list: the miner then runs on the taste store's own labels, which is a
    smaller candidate set and never a wrong one."""
    assert tv.objects_in_room(None) == []
    assert tv.objects_in_room({}) == []
    assert tv.objects_in_room({"objects": None}) == []
    assert tv.objects_in_room({"objects": [{"label": "mug"}, {"key": "fan"},
                                           "lamp", {}, ""]}) == ["mug", "fan", "lamp"]


# -------------------------------------- step 5e: the double's own signature


def test_THE_STORE_DOUBLES_APPEND_CARRIES_THE_PRODUCTION_SIGNATURE():
    """CLAUDE.md, after 256: a two-positional double let the `tool_call` row
    never be written once in production, the TypeError swallowed by fail-open.

    This file uses a REAL `Store`, so the double under test is the decision
    client -- and the same rule applies to it: its `decide` is asserted
    against `DecisionClient.decide` rather than eyeballed.
    """
    from brain.decision.client import DecisionClient

    real = inspect.signature(Store.append)
    assert list(real.parameters) == ["self", "table", "value", "writer"]
    assert real.parameters["writer"].kind is inspect.Parameter.KEYWORD_ONLY

    fake = inspect.signature(FakeDecisionClient.decide)
    true = inspect.signature(DecisionClient.decide)
    assert list(fake.parameters) == list(true.parameters)
    assert fake.return_annotation == true.return_annotation
