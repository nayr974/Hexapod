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

import asyncio
import datetime as _dt
import inspect
import pathlib
import re
from zoneinfo import ZoneInfo

import pytest
from brain.decision import questions as q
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

#: TASK 306: the fixture's session is the PRODUCTION DEFAULT, read off
#: `MindConfig` rather than spelled, so the loop-driven arms below run on their
#: own default config (CLAUDE.md: "a caller is driven with its default config";
#: "a pipeline-selecting default is a fixture set from the LIVE value") and the
#: scan's new session filter is exercised with the value the live brain passes.
SESSION = MindConfig().session_id
#: A bench session, excluded by the session FILTER and never by name. Spelled
#: unlike any real one on either box, so an arm that passed because the name
#: was recognised would be visible.
BENCH_SESSION = "bench306-not-the-robot"
#: What the voice gateway reports for a turn it finished speaking. Spelled here
#: rather than imported from `mind.taste` at module scope so that this file
#: still COLLECTS against the pre-306 code and every arm below is seen to fail
#: on its own assertion instead of on one collection error. Both values are
#: asserted equal to production's in
#: `test_THE_PREDICATE_IS_THE_CONJUNCTION_and_is_pinned_as_code`, and `VOICED`
#: is one of `Store.SPEECH_OUTCOMES` (migration 0009's four).
VOICED = "spoken"
SPOKEN_MS = 1_200


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: gx10-2 has no brain store and must never have a file
    #: by that name, so the test DB is named for the task.
    with Store.open(tmp_path / "taste300.db") as handle:
        yield handle


def seed_turn(
    store,
    text: str = LINE,
    *,
    session_id: str = SESSION,
    outcome: str | None = VOICED,
    spoken_ms: int | None = SPOKEN_MS,
) -> int:
    """A turn the robot VOICED, by default. TASK 306.

    `turns.ts` is written by the STORE, not the caller, so no stamp is passed
    and no date is spelled: every date assertion below reads the row back
    (CLAUDE.md: "A test derives its day from the row it seeds").

    The voicing is applied BY CALLING THE PRODUCTION WRITER,
    `Store.set_speech_outcome` -- the one the voice gateway calls at
    `audio.end`/`audio.cancelled` -- and never by inserting the columns
    directly (CLAUDE.md: "A reader's fixture is BUILT BY CALLING THE WRITER").
    `outcome=None` leaves `speech_outcome` NULL by NOT calling it at all, which
    is exactly how the live store gets its 2,067 NULLs: migration 0009's "NULL
    on every turn that never reached the gateway".
    """
    turn_id = store.append(
        "turns",
        {"session_id": session_id, "role": "assistant", "text": text},
        writer="test",
    )
    if outcome is not None:
        store.set_speech_outcome(
            turn_id, outcome=outcome, spoken_ms=spoken_ms, chunks=3, writer="test"
        )
    return turn_id


def turn_day(store, turn_id: int) -> str:
    row, = store.query("turns", where={"id": turn_id})
    return str(row["ts"])[:10]


#: The default target the one-word answers below carry. It is in `LINE` and is
#: the room object every arm seeds, so an arm written before 314 keeps meaning
#: what it meant: a verdict about a thing that is HERE goes to `note`.
TARGET = "blue mug"


class FakeEngine:
    """TASK 314: a stubbed engine, scripted one reply per call.

    The producer this stands in for is `gateway.complete_json` under
    `taste_verdict.VERDICT_SCHEMA`, whose answer is a PARSED OBJECT and not a
    `Decision` -- the verdict ask is a generated `{verdict, target}` from 314,
    so there is no `probs` and no floor (see `questions.DEFAULT_MIN_P`).

    **THE STUB IS HELD TO THE PRODUCTION SCHEMA** rather than free to answer
    anything, which is CLAUDE.md's "every stub of a writer's type builds from
    the real class" for a reply that has no class: every scripted verdict is
    asserted to be one of `VERDICT_SCHEMA`'s own enum before it is handed
    back, so a test cannot pass by scripting a word the engine could not say.
    A scripted `None` is the engine not answering at all -- timeout, speech
    hold, bad JSON, no gateway -- which is the fourth state.
    """

    #: The enum READ OFF the production schema, never a second list.
    OPTIONS = tuple(tv.VERDICT_SCHEMA["properties"][tv.ANSWER_KEY]["enum"])

    def __init__(self, answers) -> None:
        self.answers = list(answers)
        self.states: list[str] = []

    def __call__(self, state: str):
        self.states.append(state)
        answer = self.answers.pop(0) if self.answers else None
        if answer is None:
            raise TimeoutError("the engine did not answer")
        chosen, target = answer if isinstance(answer, tuple) else (answer, TARGET)
        assert chosen in self.OPTIONS, f"{chosen!r} is not an option of the question"
        return {tv.ANSWER_KEY: chosen, tv.TARGET_KEY: target}


def classifier(*answers) -> tv.VerdictClassifier:
    """A classifier over a stubbed engine. An answer is a verdict word (the
    target defaults to `TARGET`), a `(verdict, target)` pair, or None."""
    return tv.VerdictClassifier(FakeEngine(answers))


def gateway_stub(engine) -> object:
    """A stand-in for the one thing `MindLoop` now needs: `complete_json`.

    `MindLoop._verdict_classifier` builds `taste_verdict.gateway_ask` over
    this, so the loop-driven arms below exercise the REAL bridge --
    `run_coroutine_threadsafe` onto the loop from the miner's worker thread --
    and not a short-circuit around it.
    """

    class _Gateway:
        def __init__(self) -> None:
            self.requests: list[object] = []
            self.last: object = None

        async def complete_json(self, req):
            #: BRIEF 946: the exchange's sign and the origin's shown sign,
            #: answered as the line's own verdict (these arms test the line).
            sign = "disliking" if self.last == q.VERDICT_DISLIKES else "liking"
            if req.schema_name == tv.SIGN_SCHEMA_NAME:
                return {tv.SIGN_KEY: sign}
            if req.schema_name != q.VERDICT.kind:
                #: BRIEF 930: the origin judgement the loop asks before it
                #: writes a liking: `own`, citing the robot's own earlier
                #: line shown (its arms here are about the verdict, not the
                #: origin, which `test_930_a_taste_is_its_own` drives).
                own = re.findall(r"^\[(E\d+)\] \((own_line|taste|opinion)\) ",
                                 req.messages[-1]["content"], re.M)
                return {"target_is": "thing", "own_ground_found": "yes",  # BRIEF 945
                        "shown_sign": sign,
                        "origin": "own", "cites": [{"row": t, "kind": k} for t, k in own[:1]],
                        "why": "it said so before"}
            self.requests.append(req)
            state = req.messages[-1]["content"]
            got = engine(state)
            self.last = got.get(tv.ANSWER_KEY) if isinstance(got, dict) else None
            return got

    return _Gateway()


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

    summary = taste.tick(store, NOW, session_id=SESSION)  # the pre-fix call, classify defaulted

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

    summary = taste.tick(store, NOW, session_id=SESSION, classify=classifier(q.VERDICT_LIKES),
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
    taste.tick(store, NOW, session_id=SESSION,
               classify=classifier(q.VERDICT_LIKES), objects=["blue mug"])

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
        store, NOW, session_id=SESSION,
        classify=classifier((q.VERDICT_LIKES, "blue mug"),
                            (q.VERDICT_DISLIKES, "loud fan")),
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

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier(answer), objects=["blue mug"])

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

    taste.tick(store, NOW, session_id=SESSION, classify=classifier(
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

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier(None), objects=["blue mug"])

    assert summary["minted"] == 0 and summary["scanned"] == 0
    assert taste.read_cursor(store) == 0, "the cursor must not advance past it"
    assert charges(store) == {} and opinions(store) == {}
    assert store.query("ledger", where={"source": "taste"}) == []

    #: And the SAME turns are read again when the service is back, including
    #: the second one the stopped scan never reached.
    again = taste.tick(store, NOW, session_id=SESSION, classify=classifier(
        (q.VERDICT_LIKES, "blue mug"), (q.VERDICT_LIKES, "red lamp")),
        objects=["blue mug", "red lamp"])
    assert again["minted"] == 2
    assert taste.read_cursor(store) == second


def test_A_FAILURE_PART_WAY_THROUGH_KEEPS_WHAT_IT_HAD(store):
    """The first line is classified and minted, the second gets no answer. The
    cursor stops at the FIRST, so nothing is lost and nothing is re-minted."""
    first = seed_turn(store, "I love the blue mug")
    seed_turn(store, "and the red lamp")

    summary = taste.tick(store, NOW, session_id=SESSION, classify=classifier(q.VERDICT_LIKES, None),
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

    summary = taste.tick(store, NOW, session_id=SESSION, classify=always_raises)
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

    summary = taste.tick(store, NOW, session_id=SESSION, classify=classifier(q.VERDICT_LIKES),
                         objects=["blue mug"], primed=["blue mug"])

    assert summary["minted"] == 0 and summary["dropped"] == 1
    assert charges(store) == {} and opinions(store) == {}


# ------------------------------- TASK 306: the scan reads only what was voiced


#: The five rows brief 306 step 3 names, and what distinguishes each from the
#: one row that must be mined. Seeded in this order, so the VOICED row has the
#: HIGHEST id and the cursor's advance past all five is observable: the cursor
#: is the largest id the scan processed, and a row the predicate excludes is
#: never processed, so an excluded row above the voiced one would stay above
#: the cursor forever (harmlessly -- the WHERE excludes it on every later tick
#: too -- but it would make this assertion false, which is why the order is
#: stated rather than left to chance).
FIVE_ROWS = (
    #: label, kwargs for `seed_turn`, why it is NOT a voiced verdict
    ("cut", {"outcome": "cut", "spoken_ms": 900},
     "audio was produced and the utterance did not finish: 141 such rows live"),
    ("zero_ms", {"outcome": VOICED, "spoken_ms": 0},
     "the outcome says spoken but no audio was produced: the live store's 1 row"),
    ("bench", {"session_id": BENCH_SESSION},
     "voiced, but not in the robot's own conversation"),
    ("null_outcome", {"outcome": None},
     "never reached the voice gateway: voicing CANNOT BE DETERMINED"),
    ("voiced", {}, "the only voiced verdict of the five"),
)


@pytest.fixture()
def five_rows(store):
    """The five rows, returned as {label: turn_id}. Every one is
    `role='assistant'` and carries the same verdict-bearing LINE, so the only
    thing that separates them is what the gateway recorded about the audio and
    which session they are in -- which is the point: on the pre-306 scan all
    five are indistinguishable and all five get classified."""
    ids = {}
    for label, kwargs, _why in FIVE_ROWS:
        ids[label] = seed_turn(store, **kwargs)
    assert sorted(ids.values()) == list(ids.values()), "ids ascend in seed order"
    assert ids["voiced"] == max(ids.values()), "the voiced row is the newest"
    return ids


def test_THE_PREDICATE_IS_THE_CONJUNCTION_and_is_pinned_as_code(store):
    """BRIEF 306 STEP 1. The scan's `where`, asserted EQUAL rather than
    described, so a later edit that drops a clause reds here and not in
    production (CLAUDE.md: "a literal where a designed quantity belongs is
    pinned by a test asserting the unreachable set EQUAL").

    Results 300 section 12.1 measured the two halves disagreeing on 382 live
    rows, so neither half alone is the predicate.
    """
    assert taste.VOICED_OUTCOME == VOICED
    assert taste.VOICED_MIN_SPOKEN_MS == 0
    assert VOICED in Store.SPEECH_OUTCOMES

    assert taste.voiced_where(17, "a-session") == {
        "role": "assistant",
        "session_id": "a-session",
        "speech_outcome": "spoken",
        "spoken_ms": {">": 0},
        "id": {">": 17},
    }

    #: The grammar is the store client's own, not a new one: every operator
    #: used here is in its `_OPS`, and the predicate is driven THROUGH the
    #: real client below rather than only compared as a dict.
    from brain.store.store import _OPS

    assert ">" in _OPS
    assert store.query("turns", where=taste.voiced_where(0, SESSION)) == []


def test_THE_SCAN_MINES_THE_VOICED_ROW_AND_NO_OTHER(store, five_rows):
    """BRIEF 306 STEP 3, THE WHOLE ARM. The knob's classifier stubbed to
    answer `likes` for EVERY line it is shown, so anything the scan hands it
    mints: the count of charges is therefore a count of what the scan READ.

    ON THE PRE-306 CODE THIS MINTS FIVE AND ASKS FIVE TIMES (seen to fail:
    results 306 section 4). The classifier is given exactly one answer, so a
    second call would also raise `IndexError`-shaped behaviour through the
    fake -- but the count assertions below are what discriminate.
    """
    client = FakeEngine([q.VERDICT_LIKES])
    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=tv.VerdictClassifier(client),
                         objects=["blue mug"])

    #: One line reached the classifier, and it was the voiced row's.
    assert len(client.states) == 1, "the scan showed the service one line"
    assert summary["scanned"] == 1 and summary["minted"] == 1
    assert summary["dropped"] == 0 and summary["opinions"] == 1

    #: Exactly one charge, and its evidence names the voiced turn.
    assert set(charges(store)) == {"blue mug"}
    assert charges(store)["blue mug"]["evidence"] == [five_rows["voiced"]]

    #: The shadow ledger is the other place the population is countable: one
    #: row per line the scan processed, so four excluded rows means four
    #: absent rows and not four rows marked dropped.
    shadow = [r["json"] for r in store.query("ledger", where={"source": "taste"},
                                             order="id asc")
              if r["json"]["event"] == "verdict_shadow"]
    assert [r["id"] for r in shadow] == [five_rows["voiced"]]

    #: And the opinion is pinned to that same turn (300 step 4's walk). The
    #: turn id reaches the opinion as `ref=` and `becoming.opinion_add` files
    #: it in the row's `evidence` list -- read where the WRITER puts it, not
    #: where the argument is named.
    opinion, = opinions(store).values()
    assert opinion["evidence"] == [five_rows["voiced"]]
    assert opinion["source"] == "verdict" and opinion["subject"] == "reachy"


def test_THE_CURSOR_ADVANCES_PAST_ALL_FIVE(store, five_rows):
    """BRIEF 306 STEP 3's cursor clause: rule 125's semantics UNCHANGED.

    The cursor is still "the last turn id the scan processed", and the scan
    still never advances it past a line it failed to classify. What 306
    changes is which rows it is offered -- so the cursor lands on the voiced
    row, which is the newest of the five, and a second tick finds nothing
    rather than re-reading the four.
    """
    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier(q.VERDICT_LIKES), objects=["blue mug"])

    assert summary["cursor"] == five_rows["voiced"] == max(five_rows.values())
    assert taste.read_cursor(store) == five_rows["voiced"]

    #: Idempotent: nothing left to read, and nothing minted twice.
    again = taste.tick(store, NOW, session_id=SESSION,
                       classify=classifier(q.VERDICT_LIKES), objects=["blue mug"])
    assert again["scanned"] == 0 and again["minted"] == 0
    assert again["cursor"] == five_rows["voiced"]
    assert charges(store)["blue mug"]["n"] == 1, "the voiced row was mined once"


@pytest.mark.parametrize(
    ("label", "why"),
    [(label, why) for label, _kwargs, why in FIVE_ROWS if label != "voiced"],
)
def test_EACH_EXCLUDED_ROW_IS_EXCLUDED_ON_ITS_OWN(store, label, why):
    """One arm per excluded row, each ALONE in the store, so a pass cannot be
    the voiced row masking it. Every row here is `role='assistant'` and carries
    the same verdict-bearing line, which is what the pre-306 scan selected on.
    """
    _label, kwargs, _why = next(r for r in FIVE_ROWS if r[0] == label)
    turn_id = seed_turn(store, **kwargs)

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier(q.VERDICT_LIKES), objects=["blue mug"])

    assert summary["scanned"] == 0, f"{label} was read: {why}"
    assert summary["minted"] == 0 and summary["classified"] is False
    assert charges(store) == {} and opinions(store) == {}
    #: The row IS in the store and IS an assistant turn -- the arm would be
    #: vacuous if the seed had failed, so the population is shown non-empty.
    row, = store.query("turns", where={"id": turn_id})
    assert row["role"] == "assistant" and row["text"] == LINE


def test_THE_UNDETERMINED_ROW_IS_A_THIRD_STATE_THE_SCHEMA_CAN_SEE(store, five_rows):
    """Brief 306's caution, answered in the data rather than in prose: "a line
    that was voiced, a line that was not, and a line whose voicing cannot be
    determined are not two cases".

    `speech_outcome` NULL is migration 0009's "every turn that never reached
    the gateway" -- 2,067 live rows -- and the schema DOES tell it apart from
    `cut`. The scan excludes both, and this arm pins that as a CHOICE: the
    three states are distinguishable in the rows after the tick, so a later
    reader can count "not voiced" separately from "unknown" without a new
    column.
    """
    outcomes = {
        label: store.query("turns", where={"id": turn_id})[0]["speech_outcome"]
        for label, turn_id in five_rows.items()
    }
    assert outcomes["voiced"] == "spoken"
    assert outcomes["cut"] == "cut"
    assert outcomes["null_outcome"] is None
    assert outcomes["zero_ms"] == "spoken", "its disqualifier is spoken_ms, not the outcome"

    #: Three distinct readings, not two: `cut` and NULL are different values,
    #: and `None is not "cut"` is the whole point of the sentence above.
    assert len({"spoken", outcomes["cut"], str(outcomes["null_outcome"])}) == 3


def test_SPOKEN_TEXT_READS_THE_TEXT_COLUMN_AND_NOTHING_ELSE(store):
    """BRIEF 306 STEP 2. `spoken_text` on a row with no `meta` key -- which is
    EVERY row a store query yields -- behaves as it does on today's store.

    The row is taken from the real store through the real `query`, so the dict
    shape is production's and not a hand-built one; `bench/306/schema_probe.py`
    establishes on this box that `turns` has fifteen columns, none named
    `meta`, and that the client raises `ColumnError` on the name.
    """
    turn_id = seed_turn(store, "[EMOTION:happy] I love this teapot [LOOK:left]")
    row, = store.query("turns", where={"id": turn_id})

    assert "meta" not in row
    assert taste.spoken_text(row) == "I love this teapot"

    #: A `meta` key CANNOT arrive from the store, but if some future caller
    #: hands one in it is ignored rather than preferred: the function reads
    #: `text`, and the removed branches are not hiding behind a `.get`.
    assert taste.spoken_text({"text": "I love this teapot",
                              "meta": {"spoken": "SOMETHING ELSE ENTIRELY"}}) \
        == "I love this teapot"
    assert taste.spoken_text({"text": "I love this teapot",
                              "meta": {"was_silent": True}}) == "I love this teapot"

    #: And the parser itself is unchanged: the strip and the floor still hold.
    assert taste.spoken_text({"text": "[EMOTION:happy] hi"}) is None
    assert taste.spoken_text({"text": ""}) is None
    assert taste.spoken_text({}) is None


def test_THE_SESSION_ID_IS_REQUIRED_AND_NOT_SPELLED_IN_MIND(store):
    """BRIEF 306 STEP 1's wiring, pinned. `mind/` owns no session id: `tick`
    requires one, so a caller that forgets it fails loudly instead of
    inheriting a default that would restore the wide scan.

    The wiring itself is `MindLoop._taste_tick` passing
    `self.config.session_id`; this arm pins the two halves that make it the
    only wiring -- the argument has NO default, and the live default value
    comes from `MindConfig`, not from a literal in this package.
    """
    signature = inspect.signature(taste.tick)
    param = signature.parameters["session_id"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is inspect.Parameter.empty, "a default would be a second owner"

    with pytest.raises(TypeError):
        taste.tick(store, NOW)  # type: ignore[call-arg]

    #: Not a literal in `mind/`: the only spelling of the live session on this
    #: path is the brain's own config default.
    assert SESSION == MindConfig().session_id

    #: BY AST, NOT BY GREP, and over PARAMETER DEFAULTS rather than over the
    #: text "reachy" -- which in `mind/` is also the opinion SUBJECT
    #: (`becoming.OPINION_SUBJECTS`) and part of the pre-port filename
    #: `reachy_common.py` in a dozen citations. A text search conflates all
    #: three and would red on prose (CLAUDE.md: "`LIKE '%arm%'` over state
    #: keys is a crossing"; "a name is searched in every spelling").
    import ast

    source = pathlib.Path(taste.__file__).read_text(encoding="utf-8")
    defaulted = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        args = node.args
        #: `strict=True` on both: the defaults slice is cut to the same length
        #: by construction, and Python guarantees `kw_defaults` is as long as
        #: `kwonlyargs` (None where there is no default).
        pairs = list(zip(args.args[len(args.args) - len(args.defaults):],
                         args.defaults, strict=True))
        pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)
                  if d is not None]
        for arg, default in pairs:
            if arg.arg == "session_id" and isinstance(default, ast.Constant):
                defaulted.append(f"{node.name}(session_id={default.value!r})")
    assert defaulted == [], (
        f"`mind/taste.py` defaults a session id, which is a second owner of the "
        f"live session and silently restores the wide scan: {defaulted}")


def test_THE_LOOP_PASSES_ITS_OWN_CONFIGURED_SESSION(store, five_rows):
    """The wiring driven through the PRODUCTION entry point, on a config whose
    session is NOT the default -- so an arm that passed because both sides
    happened to say "reachy" would fail here.

    `MindLoop.tick_taste` is what `jobs.yaml` fires; the five rows are seeded
    in the default session, and a loop configured for a different session must
    mine NONE of them.
    """
    client = FakeEngine([q.VERDICT_LIKES])
    elsewhere = MindLoop(
        store=store, gateway=gateway_stub(client),
        config=MindConfig(enabled=True, taste_verdicts=True,
                          session_id="some-other-session"),
        clock=lambda: NOW)

    summary = asyncio.run(elsewhere.tick_taste())

    assert summary["scanned"] == 0 and summary["minted"] == 0
    assert client.states == [], "no line was shown to the service"
    assert charges(store) == {}

    #: The same loop on the session the rows ARE in mines exactly the one.
    #: `objects` is the LOOP's own read of `state.room_now` (rule 123), so the
    #: candidate has to be in the room or the verdict is dropped by
    #: `accept_verdict` and the arm would pass for the wrong reason.
    store.set("state", "room_now",
              {"json": {"objects": [{"key": "mug", "label": "blue mug"}]}},
              writer="test")
    client2 = FakeEngine([q.VERDICT_LIKES])
    here = MindLoop(
        store=store, gateway=gateway_stub(client2),
        config=MindConfig(enabled=True, taste_verdicts=True, session_id=SESSION),
        clock=lambda: NOW)

    summary2 = asyncio.run(here.tick_taste())

    assert summary2["scanned"] == 1 and summary2["minted"] == 1
    assert set(charges(store)) == {"blue mug"}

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


def test_THE_TARGET_IS_THE_ENGINES_OWN_PHRASE_AND_NOT_THE_CANDIDATE_LIST():
    """TASK 314, and `resolve_target` is GONE rather than unused.

    Results 306 part 8 measured the constrained resolver at 3 of 20 over lines
    screened FOR a verdict, so the target is now asked for and taken as given:
    a phrase that is on no list is a target, and the only thing done to it is
    a strip and a cut.
    """
    assert not hasattr(tv, "resolve_target"), (
        "the constrained resolver must not survive as dead code: a reader who "
        "finds it will believe the target is still constrained")
    off_list = "being the one who knows something's wrong"
    assert tv.verdict_of(q.VERDICT_LIKES, off_list).target == off_list
    #: Stripped and cut, so a row key stays a subject and not a sentence.
    assert tv.verdict_of(q.VERDICT_DISLIKES, "  the dark  ").target == "the dark"
    assert len(tv.verdict_of(q.VERDICT_LIKES, "x" * 500).target) == tv.TARGET_CHARS
    #: An empty phrase is None and not "", so `accept_verdict`'s first clause
    #: reads the same for "no target" however the engine spelled it.
    assert tv.verdict_of(q.VERDICT_LIKES, "").target is None
    assert tv.verdict_of(q.VERDICT_LIKES, None).target is None
    #: A declining answer carries no target at all, even when the engine sent
    #: one: a target with polarity 0 would read as a verdict that was dropped
    #: for its polarity rather than one that was never made.
    assert tv.verdict_of(q.VERDICT_UNCLEAR, "the dark").target is None
    assert tv.verdict_of(q.VERDICT_NEITHER, "the dark").target is None


def test_THE_SCHEMA_AND_THE_SYSTEM_PROMPT_SPELL_THE_QUESTION_ONCE():
    """253's shape under 314's consumer: the engine's enum IS
    `VERDICT.options`, and the system prompt IS the question's instructions
    plus the target ask -- so a sixth option or a reworded question cannot be
    half-applied."""
    assert tv.VERDICT_SCHEMA["properties"][tv.ANSWER_KEY]["enum"] == list(
        q.VERDICT.options)
    assert tv.VERDICT_SCHEMA["required"] == [tv.ANSWER_KEY, tv.TARGET_KEY]
    assert tv.VERDICT_SCHEMA["additionalProperties"] is False
    assert tv.SYSTEM.startswith(q.VERDICT.instructions)
    assert tv.TARGET_ASK in tv.SYSTEM
    #: The wording no longer asks for one of a list -- the clause whose removal
    #: is 314's design change.
    assert "one of those things" not in q.VERDICT.instructions
    assert "does not have to be on any list" in q.VERDICT.instructions
    #: Tier A, and `taste_verdict`'s docstring carries the measurement that
    #: put it there against `mind/`'s Tier B convention. Pinned so a change
    #: back to "b" is a decision somebody makes and not a drift.
    assert tv.TIER == "a"


def test_THE_STATE_CARRIES_THE_LINE_AND_THE_CANDIDATES_AS_A_SPELLING_HINT():
    """`build_state` is its own function so this can be a byte comparison, the
    way `client.request_body` is. TASK 314: the list is announced as
    SPELLINGS, which is what demotes it from a vocabulary to a hint."""
    state = tv.build_state("I love it", ["blue mug", "fan"])
    assert state == (
        "The robot said out loud: I love it\n"
        "Spellings for things in the room and subjects the robot has had "
        "feelings about: blue mug, fan")
    assert tv.build_state("hi", []).endswith("(none)")
    #: Capped, so one pathological taste store cannot push the prompt's hint
    #: past the line it is a hint about.
    many = [f"thing{n}" for n in range(80)]
    assert tv.build_state("hi", many).count(",") == tv.STATE_CANDIDATES_MAX - 1


def test_THE_CLASSIFIERS_COUNTERS_DISCRIMINATE(store):
    """Four numbers, not one. `asked=3, answered=0` and `asked=3, answered=3,
    neither=3` are the same "nothing minted" and completely different faults.
    """
    shim = classifier(q.VERDICT_LIKES, q.VERDICT_UNCLEAR, None)
    assert shim(LINE, ["blue mug"]).target == TARGET
    assert shim("another line", ["blue mug"]).answer == q.VERDICT_UNCLEAR
    with pytest.raises(tv.VerdictUnavailable):
        shim("a third line", ["blue mug"])

    counters = shim.counters()
    assert counters["asked"] == 3
    assert counters["answered"] == 2
    assert counters["unavailable"] == 1
    assert counters["by_answer"] == {q.VERDICT_LIKES: 1, q.VERDICT_UNCLEAR: 1}
    #: TASK 314: `malformed` replaces 300's `not_consumed`, and it is the
    #: counter a floor cannot be read from: a generated answer has no `top_p`.
    assert counters["malformed"] == 0
    assert "min_p" not in counters, (
        "a floor that cannot be spent must not be reported as one")

    #: An answer the schema could not have produced is an ANSWER -- the cursor
    #: advances -- and it is `unclear`, not `neither`.
    rogue = tv.VerdictClassifier(lambda state: {tv.ANSWER_KEY: "sideways",
                                                tv.TARGET_KEY: "the dark"})
    assert rogue(LINE, []).answer == q.VERDICT_UNCLEAR
    assert rogue.counters()["malformed"] == 1
    assert rogue.counters()["answered"] == 1

    #: A reply that is not an object at all is the FOURTH state, not an answer.
    nothing = tv.VerdictClassifier(lambda state: None)
    with pytest.raises(tv.VerdictUnavailable):
        nothing(LINE, [])
    assert nothing.counters()["unavailable"] == 1


# ----------------------------------------------------- step 3: the job


def test_THE_JOB_IS_PRESENT_UNDER_THE_KNOB_AND_ABSENT_WITHOUT_IT(store):
    """BRIEF 300 STEP 5's fourth arm, both ways round. Before 300 the job was
    unconditional and ran a dry run 68 times a day."""
    from brain.mind_loop import loop as loop_mod

    assert TASTE_JOB not in {spec.name for spec in loop_mod.JOB_SPECS}

    off = MindLoop(store=store, gateway=None, config=MindConfig(enabled=True))
    #: 318: THE SUBJECT IS THE TASTE JOB, so the assertion names it. This read
    #: `== []` while `knob_jobs` had one default-off entry per knob; 318's
    #: `mind_activities` defaults ON (RYAN-DECISIONS 26 answer 4), so an empty
    #: list is no longer the way to say "the taste job is absent" -- and an
    #: arm that tested the LENGTH of somebody else's list would red on every
    #: future knob whose default is on.
    assert TASTE_JOB not in [spec.name for spec in off.knob_jobs()]
    assert off._verdict_classifier(asyncio.new_event_loop()) is None

    on = MindLoop(store=store, gateway=gateway_stub(FakeEngine([])),
                  config=MindConfig(enabled=True, taste_verdicts=True))
    specs = {spec.name: spec for spec in on.knob_jobs()}
    assert TASTE_JOB in specs
    spec = specs[TASTE_JOB]
    assert spec.cron == loop_mod.TASTE_CRON == "*/15 6-22 * * *"
    assert spec.misfire == "skip" and spec.wall_cap_s == 60
    assert TASTE_JOB in on.handlers()


@pytest.mark.asyncio
async def test_THE_KNOBS_LIVENESS_IS_THE_CONSTRUCTOR_IT_GATES(store, caplog):
    """CLAUDE.md: "a knob's liveness is the constructor it gates ... named in
    the child's log". Before 300 this knob was parsed and consulted nowhere.

    TASK 314: driven on a RUNNING loop, because the constructor now takes the
    loop its ask hands coroutines back to.
    """
    import logging

    loop = asyncio.get_running_loop()
    on = MindLoop(store=store, gateway=gateway_stub(FakeEngine([])),
                  config=MindConfig(enabled=True, taste_verdicts=True))
    with caplog.at_level(logging.INFO, logger="brain.mind_loop"):
        built = on._verdict_classifier(loop)
    assert isinstance(built, tv.VerdictClassifier)
    assert on._verdict_classifier(loop) is built, "built once, not per tick"
    assert any("BRAIN_MIND_TASTE_VERDICTS" in r.getMessage()
               for r in caplog.records)
    #: The log line names the dependency the knob now has, so a reader of the
    #: child's boot can tell WHICH engine answers.
    assert any("model gateway" in r.getMessage() for r in caplog.records)

    #: THE KNOB ON WITH NO GATEWAY IS ITS OWN STATE and says so at WARNING:
    #: "armed" and "answering" are different readings (158).
    caplog.clear()
    lonely = MindLoop(store=store, gateway=None,
                      config=MindConfig(enabled=True, taste_verdicts=True))
    with caplog.at_level(logging.WARNING, logger="brain.mind_loop"):
        assert lonely._verdict_classifier(loop) is None
    assert any("no model gateway" in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_THE_TICK_READS_THE_ROOMS_OBJECTS_AND_WRITES_ONE_COUNTABLE_ROW(store):
    """Rule 123's `objects` comes from `state.room_now`, read through
    `turn/gates.read_room`; and brief 300 step 1's "writes one countable row".
    """
    #: BRIEF 930: an earlier line of its own about the mug (never voiced, so
    #: never scanned), which the origin judgement cites to write the liking.
    seed_turn(store, "the blue mug is the one I like best", outcome=None)
    seed_turn(store)
    store.set("state", "room_now",
              {"json": {"objects": [{"key": "mug", "label": "blue mug"}]}},
              writer="test")
    client = FakeEngine([q.VERDICT_LIKES])
    gateway = gateway_stub(client)
    loop = MindLoop(store=store, gateway=gateway,
                    config=MindConfig(enabled=True, taste_verdicts=True),
                    clock=lambda: NOW)

    summary = await loop.tick_taste()

    assert summary["objects"] == 1 and summary["minted"] == 1
    assert "blue mug" in client.states[0], "the room's label reached the state"
    #: TASK 314: the production REQUEST, through the production bridge --
    #: the mind's tier, the question's own schema name, and the json schema.
    request, = gateway.requests
    assert request.tier == tv.TIER and request.schema == tv.VERDICT_SCHEMA
    assert request.schema_name == q.VERDICT.kind
    assert request.messages[0]["content"] == tv.SYSTEM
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
    countable. TASK 314: the missing dependency is the GATEWAY."""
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


# ------------------------- TASK 314: an off-room target reaches the concepts


def test_AN_OFF_LIST_TARGET_IS_ACCEPTED_AND_REACHES_THE_CONCEPT_STORE(store):
    """BRIEF 314's unit arm, with a stubbed engine and no engine of any kind.

    The line voices a verdict about the robot's own condition, which is what
    results 306 part 8 measured the robot's verdicts to be about: the target
    is on NO list -- not in the room, not a label the taste store holds -- and
    before 314 `accept_verdict` dropped it on exactly that ground.

    **THE MUTATION THAT REDS THIS ARM** (driven, not asserted): in
    `taste.tick`, routing the minted verdict to `note` instead of
    `note_concept` -- the branch under `if in_room:` taken unconditionally --
    leaves `targets` holding a bare topic row and the three assertions on the
    `concept.` row below fail. Restoring 300's `return target in {slug(c) for
    c in candidates}` at the end of `accept_verdict` reds it one line earlier,
    at `minted == 1`.
    """
    turn_id = seed_turn(store, "I hate being the one who knows something's wrong")
    phrase = "being the one who knows something's wrong"

    summary = taste.tick(
        store, NOW, session_id=SESSION,
        classify=classifier((q.VERDICT_DISLIKES, phrase)),
        #: The room holds something ELSE, so the arm cannot pass by an empty
        #: room matching an empty discriminator: the target is off THIS list.
        objects=["blue mug"])

    assert summary["minted"] == 1 and summary["dropped"] == 0
    assert summary["concepts"] == 1, "it went to the concept store"

    rows = charges(store)
    key = taste.CONCEPT_PREFIX + taste.slug(phrase)
    assert key in rows, f"no concept row for the phrase: {sorted(rows)}"
    #: And NOT as a topic row beside it: one subject, one row.
    assert taste.slug(phrase) not in rows
    concept = rows[key]
    assert concept["kind"] == "concept"
    assert concept["label"] == phrase, "the robot's own words, not the slug"
    #: Rule 124's magnitude, unchanged by 314, carried as the concept's felt.
    receipt, = concept["receipts"]
    assert receipt["felt"] == pytest.approx(-taste.VERDICT_MAG)
    assert receipt["moment_id"] == turn_id
    #: Rule 116: a concept's confidence counts NIGHTS, and this is night one,
    #: so the self does not assert it yet. The arm pins the store it reached,
    #: not a feeling it has not earned.
    assert concept["nights"] == [turn_day(store, turn_id)]
    assert concept["conf"] == pytest.approx(taste.K_CONCEPT)
    assert taste.resolve_concept(taste.load(store), phrase) == 0.0

    #: The opinion is still minted and still pinned to the moment.
    assert summary["opinions"] == 1
    assert opinions(store)[taste.slug(phrase)]["evidence"] == [turn_id]

    #: And the shadow row says which half of 5.3 moved.
    shadow, = [r for r in store.query("ledger", where={"source": "taste"})
               if r["json"]["event"] == "verdict_shadow"]
    assert shadow["json"]["concept"] is True
    assert shadow["json"]["target"] == phrase


def test_A_ROOM_OBJECT_STILL_GOES_THROUGH_NOTE_AND_NOT_THE_CONCEPTS(store):
    """The room-object case UNCHANGED, which is the half of 314 that is a
    promise not to break anything: the same tick, the same classifier, a
    target that IS in the room."""
    seed_turn(store, "I love the blue mug")

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier((q.VERDICT_LIKES, "blue mug")),
                         objects=["blue mug"])

    assert summary["minted"] == 1 and summary["concepts"] == 0
    rows = charges(store)
    assert set(rows) == {"blue mug"}
    assert rows["blue mug"]["kind"] == "topic" and rows["blue mug"]["src"] == "verdict"
    assert not any(k.startswith(taste.CONCEPT_PREFIX) for k in rows)
    shadow, = [r for r in store.query("ledger", where={"source": "taste"})
               if r["json"]["event"] == "verdict_shadow"]
    assert shadow["json"]["concept"] is False


def test_A_TASTE_LABEL_THAT_IS_NOT_IN_THE_ROOM_IS_A_CONCEPT(store):
    """The discriminator is `objects` and NOT `candidates`, and this is the
    arm that tells them apart: `verdict_candidates` offers the room PLUS every
    non-person taste label (rule 123), so a label from a night the pen was on
    the desk is in the candidate list while the pen is nowhere in frame. A
    target is a thing that is HERE or it is a concept."""
    seed_turn(store, "I still love that pen")

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier((q.VERDICT_LIKES, "pen")),
                         objects=[])

    assert summary["minted"] == 1 and summary["concepts"] == 1
    assert taste.CONCEPT_PREFIX + "pen" in charges(store)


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

    This file uses a REAL `Store`, so the double under test is the engine --
    and the same rule applies to it: from 314 the production producer is
    `ModelGateway.complete_json`, and `gateway_stub`'s is asserted against it
    rather than eyeballed. A stub that took the request positionally in a
    different order, or that was not a coroutine, would be awaited by
    `gateway_ask` and fail inside a thread.
    """
    import asyncio as _asyncio

    from brain.gateway.gateway import ModelGateway

    real = inspect.signature(Store.append)
    assert list(real.parameters) == ["self", "table", "value", "writer"]
    assert real.parameters["writer"].kind is inspect.Parameter.KEYWORD_ONLY

    stub = type(gateway_stub(FakeEngine([]))).complete_json
    fake = inspect.signature(stub)
    true = inspect.signature(ModelGateway.complete_json)
    assert list(fake.parameters) == list(true.parameters)
    assert _asyncio.iscoroutinefunction(stub)
    assert _asyncio.iscoroutinefunction(ModelGateway.complete_json)


# ------------------------------- TASK 339: a pronoun is not a taste


def test_339_A_PRONOUN_TARGET_IS_DECLINED_AND_THE_ROW_SAYS_WHICH_NOTHING(store):
    """TASK 339, on Ryan's report of his own Self lines: "'that' and 'it' seem
    like things that shouldn't have made it there".

    The engine answers `likes` with the PRONOUN the robot used, which 314
    accepted, minted under the concept prefix and rendered. It is refused
    here, and THE REFUSAL GETS ITS OWN WORD ON THE SHADOW ROW: `answer=""`,
    `answer="neither"` and `answer="declined_pronoun"` are three different
    nothings, the same distinction 335 had to publish an `enabled` flag for
    and 338 a `growth_sources` trio. `polarity` cannot carry it -- the engine
    answered `likes`, so the row's polarity is 1 and only `answer` separates
    "the robot voiced no verdict" from "it voiced one about a word that names
    nothing".
    """
    seed_turn(store, "I love that, it is the best one here")

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier((q.VERDICT_LIKES, "that")),
                         objects=[TARGET])

    assert summary["minted"] == 0 and summary["dropped"] == 1
    assert summary["concepts"] == 0 and summary["opinions"] == 0
    assert charges(store) == {}, "nothing under the concept prefix either"
    assert opinions(store) == {}
    shadow, = store.query("ledger", where={"source": "taste"})
    assert shadow["json"]["answer"] == taste.DECLINED_PRONOUN
    assert shadow["json"]["answer"] != q.VERDICT_LIKES
    assert taste.DECLINED_PRONOUN not in q.VERDICT.options, (
        "the decline is a word of the MINER's, not a sixth option of the "
        "question: the engine can never answer it")
    #: The declined phrase itself stays on the row, so a reader sees WHICH
    #: word was declined and not only that one was.
    assert shadow["json"]["target"] == "that"
    assert shadow["json"]["minted"] is False and shadow["json"]["polarity"] == 1
    #: And the cursor still advances: a refused target is an ANSWER, not the
    #: fourth state (rule 125 stops the scan only for no answer at all).
    assert taste.read_cursor(store) == 1


def test_339_THE_SAME_ANSWER_MINTS_WHEN_THE_ENGINE_NAMES_THE_THING(store):
    """339 clause 2's point: this is a FIX and not a mute. The instruction now
    asks the engine to name the thing the pronoun stands for when the robot's
    own line says it, and such a target is kept exactly as 314 left it -- the
    concept store, the engine's own word on the row."""
    seed_turn(store, "I love that, that smell is the best thing in here")

    summary = taste.tick(store, NOW, session_id=SESSION,
                         classify=classifier((q.VERDICT_LIKES, "that smell")),
                         objects=[TARGET])

    assert summary["minted"] == 1 and summary["concepts"] == 1
    assert f"{taste.CONCEPT_PREFIX}that smell" in charges(store)
    shadow, = store.query("ledger", where={"source": "taste"})
    assert shadow["json"]["answer"] == q.VERDICT_LIKES


def test_339_THE_INSTRUCTION_ASKS_FOR_THE_THING_THE_PRONOUN_STANDS_FOR():
    """339 clause 2, PINNED. One line in the target ask, so the engine is
    asked to resolve the pronoun from the robot's own sentence before the
    miner has to refuse it -- and to answer no target when it cannot, which is
    the answer that keeps a nameless verdict out of the store at the source.
    """
    assert "pronoun" in tv.TARGET_ASK
    assert "name the thing it stands for" in tv.TARGET_ASK
    assert "I love that smell" in tv.TARGET_ASK
    assert "empty string" in tv.TARGET_ASK, (
        "the no-target answer has to be named, or a model that cannot resolve "
        "the pronoun will send the pronoun")
    #: The one place the engine reads it from is `SYSTEM`, so the ask cannot
    #: be present in the module and absent from the call.
    assert tv.TARGET_ASK in tv.SYSTEM
