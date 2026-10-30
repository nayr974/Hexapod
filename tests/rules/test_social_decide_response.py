"""TASK 158 D2: the response class, consumed at the outcome writer.

Brief 158 step 6 and step 8's knob-off arm. Every outcome row here is written by
`Answerer.score` -- the real writer, with a real pending act put on it by
`Answerer.initiate` -- because the claim under test is that ONE FIELD of that
row changes and nothing else does. A hand-built outcome row could not fail that
way.

**THE UTTERANCE IS READ FROM `turns`, AND THE READ IS SHOWN A ROW IT MUST
FIND.** A reader that returns `""` because the window is empty and one that
returns `""` because it is pointed at the wrong session, role or stamp format
are the same value; `first_utterance_in_window` returns the count it looked at
beside the answer, and the tests drive the found case, the outside-the-window
case and the nothing-there case separately.
"""

from __future__ import annotations

import json
import time

import pytest
from brain.decision import client as dc
from brain.decision import questions as dq
from brain.row_keys import HIS_TURN_SOURCES
from brain.social import bid as bid_mod
from brain.social import decide as decide_mod
from brain.social import moment as moment_mod
from brain.social import rows as social_rows
from brain.store import Store
from mind.route import TOLD_SILENT_RE

_HIS = HIS_TURN_SOURCES[0]
SESSION = "reachy"
BASE_WALL = 1_791_000_000.0
ENGAGED_WORDS = "yes, the tap has been dripping since Tuesday"
BRUSH_WORDS = "be quiet"


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Opener:
    def __init__(self, payload=None, raises=None):
        self.payload, self.raises, self.bodies = payload, raises, []

    def open(self, req, timeout=None):
        self.bodies.append(req.data)
        if self.raises is not None:
            raise self.raises
        return _Resp(self.payload)


#: TASK 171: the double is GONE and this is the REAL `RestScalar`, sunk to a
#: depth (`tests/conftest.py`, `rest_scalar_at`). Eleven files carried a
#: `class _Rest` with a bare `depth`; `RestScalar.asleep` arrived in 171, no
#: double had it, and three tests named for refusing an act while resting
#: went green over a `Moment` that read `asleep` as False.
def _Rest(depth: float = 0.0):  # noqa: N802 - the double's name, kept so the
    #: call sites do not all move in the same commit as the behaviour change.
    from tests.conftest import rest_scalar_at

    return rest_scalar_at(depth)


class _Relay:
    def set_policy(self, policy, *, now=None):
        return True


class _Hub:
    """`broadcast_robot` -> (queued, dropped), as the answer suite's double does.

    A queued count above zero is REQUIRED for the act to go pending at all
    (`initiate` only registers a DELIVERED act for its outcome), so without this
    there is no window to close and D2 could never be reached.
    """

    def __init__(self, clients: int = 1) -> None:
        self.clients = clients

    def broadcast_robot(self, session_id, frame):
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


def _moment(store, *, now):
    """THE REAL `Moment`, not a stub of what `Answerer` happens to read off it.

    The first version of this file hand-wrote a three-method double and died on
    `rest_factor` -- the stub-of-a-writer's-type fault (task 112 C.13), caught
    here by an AttributeError and in the field by whatever reads next. The real
    object cannot drift from itself.
    """
    return moment_mod.Moment(store, relay=_Relay(), rest=_Rest(0.0),
                             clock=lambda: now[0], wall=time.time)


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def _env(**kw):
    def get(name, default=""):
        return kw.get(name, default)
    return get


class _Immediate(dc.DecisionClient):
    """A client whose SYNC entry answers at once instead of deferring.

    **TASK 166 MOVED THE CALL OFF THE EVENT LOOP**, so the real
    `decide_nowait` submits to a worker and returns the fallback, and the
    answer is collected on a later tick (`Answerer.score` holds the act;
    `rows.DEFER_MAX_ASKS` bounds it). That cadence is the CLIENT's behaviour
    and belongs to the client's own tests
    (`tests/rules/test_decision_off_the_loop.py`, which drives a real socket
    including the production-collects arm through `score`).

    Every test in THIS file is about the DECIDER -- the floor, the row, the
    phrase flag, what the state carries -- and routing each of them through a
    tick would hide that logic behind a scheduling detail without asserting
    anything new about it. So the sync entry here delegates to the blocking
    primitive, which is exactly what it used to be, and the deferral is tested
    where it lives.
    """

    def decide_nowait(self, state, question, *, key):  # noqa: ARG002
        return self.decide(state, question)


def _client(*, probs=None, raises=None):
    opener = _Opener(payload={"answers": {"response": {"probabilities": probs}}},
                     raises=raises)
    return _Immediate("http://x:8020", "k", opener=opener), opener


def _decider(store, *, client, on=True, min_p=""):
    env = {decide_mod.KNOB_RESPONSE: "1" if on else "0"}
    if min_p != "":
        env[decide_mod.KNOB_RESPONSE_MIN_P] = min_p
    return decide_mod.ResponseDecider(client=client, get=_env(**env), store=store)


def _said(store, text, *, role="user", session=SESSION, source=_HIS):
    """A turn in the store, written as the turn writer writes one.

    **IT NOW CARRIES `source`, AND IT ALWAYS SHOULD HAVE** (task 220). This
    helper's own first line claims the row is written as the turn writer
    writes one, and the writer sets `source` from the TRIGGER
    (`engine._turn_source`): a person's voice turn is `voice` and the robot's
    own impulse is `social`, `presence` or one of the proposer's two. Every
    row this file wrote carried NULL, which is neither -- so when
    `first_utterance_in_window` learned to read HIS turns only, fourteen arms
    went red for the fixture's reason and not the code's. `_HIS` is
    `row_keys.HIS_TURN_SOURCES[0]`, read and not typed.

    **`turns.ts` IS WRITTEN BY THE STORE AND THE CALLER MAY NOT PASS ONE**
    (`ColumnError: turns.ts is written by the store, not the caller`), which is
    why nothing here invents a stamp. It also fixes the clock DOMAIN of every
    fixture in this file: the act's `ts` comes from the answerer's `wall` and the
    turn's from the store's own clock, and `first_utterance_in_window` ages one
    against the other -- so `wall` below is REAL TIME, as it is in production
    (`Answerer`'s default is `time.time`). A monotonic-ish fixture clock here
    would have put the act's stamp decades from the turn's and every window
    would have read empty, green and meaningless (the two-clock-domain fault).
    """
    store.append("turns", {"session_id": session, "turn_seq": 1, "role": role,
                           "text": text,
                           #: An assistant row carries none in production.
                           "source": source if role == "user" else None},
                 writer="brain.turn.engine")


def _answerer(store, *, now, offset=0.0):
    """`offset` moves the ACT's stamp, which is the only way to leave the window."""
    return bid_mod.Answerer(store, _moment(store, now=now), hub=_Hub(1),
                            relay=_Relay(), session_id=SESSION,
                            clock=lambda: now[0],
                            wall=lambda: time.time() + offset)


def _scored(store, *, decider, said=None, attentive=True, now=None, offset=0.0,
            role="user", session=SESSION):
    """One real act, then the person's words, then the window closes, then `score`.

    **THE UTTERANCE IS WRITTEN AFTER THE ACT, which is both the true order and
    the only non-racy one.** The first version of this file wrote the turn first
    and the window is `[act_ts, act_ts + OUTCOME_WINDOW_S]`, so it passed only
    when the two writes landed in the same millisecond -- three arms of one
    parametrize disagreeing was the symptom. A response precedes nothing.
    """
    now = now or [1000.0]
    answerer = _answerer(store, now=now, offset=offset)
    act = answerer.initiate(rung=social_rows.RUNG_COMPOSED, who="id:Ryan",
                            why="curiosity")
    assert act is not None, "the act must be pending for its window to close"
    if said is not None:
        _said(store, said, role=role, session=session)
    now[0] += social_rows.OUTCOME_WINDOW_S + 1.0
    written = answerer.score(attentive={"id:Ryan": attentive}, decider=decider)
    assert len(written) == 1, written
    return written[0], answerer


def _decision_rows(store):
    return [r["json"] for r in store.query(
        "ledger", where={"source": "social"}, order="id")
        if r["json"].get("event") == "social.decision"]


# ------------------------------------------------------------ step 8: knob off


def test_THE_KNOB_OFF_IS_THE_SAME_OUTCOME_ROW_AS_NO_DECIDER_AT_ALL(tmp_path):
    """Both arms on their own store, and the rows compared field by field."""
    rows_out = []
    for name, knob in (("off", False), ("none", None)):
        store = Store.open(tmp_path / f"{name}.db")
        if knob is None:
            decider = None
        else:
            client, _opener = _client(probs={"engaged": 0.0, "brush_off": 1.0,
                                             "unrelated": 0.0})
            decider = _decider(store, client=client, on=knob)
        row, _answerer = _scored(store, said=BRUSH_WORDS, decider=decider)
        rows_out.append((store, row))

    (store_off, off), (store_none, none) = rows_out
    #: A 1.0 `brush_off` was on the wire and the verdict is still the attentive
    #: level's `positive`. That is the whole assertion.
    assert off["verdict"] == none["verdict"] == social_rows.OUTCOME_POSITIVE
    assert set(off) == set(none)
    for key in sorted(set(off) - {"ts"}):
        assert off[key] == none[key], key
    assert _decision_rows(store_off) == []
    assert _decision_rows(store_none) == []


# ----------------------------------------------------------- step 6: consumed


@pytest.mark.parametrize(("chosen", "verdict"), [
    (dq.RESPONSE_ENGAGED, social_rows.OUTCOME_POSITIVE),
    (dq.RESPONSE_BRUSH_OFF, social_rows.OUTCOME_NEGATIVE),
    (dq.RESPONSE_UNRELATED, social_rows.OUTCOME_NEUTRAL),
])
def test_A_CONSUMED_ANSWER_REPLACES_THE_VERDICT_AND_NOTHING_ELSE(store, chosen,
                                                                 verdict):
    """All three options, each through the real writer, against a POSITIVE live class.

    The live class is `positive` on every arm (the person is still attentive), so
    two of the three arms are a verdict the live path would never have written --
    which is what makes them a test of consumption rather than of agreement.
    """
    probs = {opt: (0.9 if opt == chosen else 0.05) for opt in dq.RESPONSE.options}
    client, opener = _client(probs=probs)
    decider = _decider(store, client=client)

    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=decider, attentive=True)

    assert row["verdict"] == verdict
    #: AND NOTHING ELSE MOVED: the level, the window and the posterior are the
    #: writer's own, read off the same row.
    assert row["level"] is True
    assert row["window_s"] == social_rows.OUTCOME_WINDOW_S
    assert set(row) == social_rows.OUTCOME_KEYS
    #: The verdict is in the writer's vocabulary, which is the thing the first
    #: version of `RESPONSE_TO_VERDICT` got wrong (`none`, which raises).
    assert row["verdict"] in social_rows.OUTCOME_VERDICTS

    d = _decision_rows(store)[0]
    assert d["kind"] == "response" and d["chosen"] == chosen
    assert d["consumed"] is True
    assert d["live_answer"] == social_rows.OUTCOME_POSITIVE
    assert len(opener.bodies) == 1
    assert decider.consumed == 1


def test_EVERY_VALUE_OF_THE_MAPPING_IS_A_VERDICT_THE_WRITER_ACCEPTS():
    """The pin. `outcome_row` RAISES on anything else, inside a caller that falls back.

    `none` was in this table and would have raised on every consumed
    `unrelated`, on a path whose `except` turns the raise into the live class --
    so the engine's answer would have been discarded silently and no fallback
    counter would have moved either. Two vocabularies, one assertion.
    """
    assert set(dq.RESPONSE_TO_VERDICT) == set(dq.RESPONSE.options)
    for option, verdict in dq.RESPONSE_TO_VERDICT.items():
        assert verdict in social_rows.OUTCOME_VERDICTS, option
    #: And it round-trips through the writer, not only through the constant.
    for verdict in dq.RESPONSE_TO_VERDICT.values():
        bid_mod.outcome_row(ts="2026-10-13T09:00:00.000Z", act="curiosity",
                            kind=social_rows.ACT_COMPOSED, rung=2,
                            who="id:Ryan",
                            verdict=verdict, level=True,
                            window_s=social_rows.OUTCOME_WINDOW_S,
                            posterior="initiated",
                            #: BRIEF 326 made these two required, for
                            #: `posterior`'s own reason (a default would let a
                            #: new caller mislabel a row silently).
                            window_from=social_rows.OUTCOME_FROM_ACT,
                            verdict_by=social_rows.OUTCOME_BY_LEVEL)


def test_BELOW_THE_FLOOR_THE_WRITERS_CLASS_STANDS_AND_BOTH_ARE_ON_THE_ROW(store):
    client, _opener = _client(probs={"engaged": 0.1, "brush_off": 0.6,
                                     "unrelated": 0.3})
    decider = _decider(store, client=client)

    row, _answerer = _scored(store, said=BRUSH_WORDS, decider=decider, attentive=True)

    assert row["verdict"] == social_rows.OUTCOME_POSITIVE
    d = _decision_rows(store)[0]
    assert d["chosen"] == dq.RESPONSE_BRUSH_OFF and d["consumed"] is False
    assert d["live_answer"] == social_rows.OUTCOME_POSITIVE
    assert d["min_p"] == 0.8
    assert decider.asked == 1 and decider.consumed == 0


def test_THE_FLOOR_COMES_FROM_THE_ENV_AND_AN_UNREADABLE_ONE_IS_THE_DEFAULT(store):
    client, _opener = _client(probs={"engaged": 1.0, "brush_off": 0.0,
                                     "unrelated": 0.0})
    assert _decider(store, client=client, min_p="0.55").min_p() == 0.55
    for bad in ("", "nope", "-0.1", "2"):
        assert _decider(store, client=client,
                        min_p=bad).min_p() == pytest.approx(0.8), bad


# -------------------------------------------------------- the sibling flag


def test_THE_PHRASE_LIST_IS_A_SIBLING_FLAG_AND_DECIDES_NOTHING(store):
    """The regex and the engine on the SAME utterance, disagreeing, both recorded.

    `TOLD_SILENT_RE` has never classified a response: it is applied by the mind
    loop to stamp one global `told_silent_at` the GATE reads as a damper, and
    `bid.verdict_for` reads the attentive level alone. Here the two verdicts on
    one utterance sit on one row for the first time -- and the engine's
    `engaged` wins, because the flag is a sibling and not a vote.
    """
    assert TOLD_SILENT_RE.search(BRUSH_WORDS), "the fixture must hit the phrase list"
    client, _opener = _client(probs={"engaged": 0.95, "brush_off": 0.03,
                                     "unrelated": 0.02})

    row, _answerer = _scored(store, said=BRUSH_WORDS, decider=_decider(store, client=client))

    d = _decision_rows(store)[0]
    assert d["regex_hit"] is True
    assert d["chosen"] == dq.RESPONSE_ENGAGED and d["consumed"] is True
    assert row["verdict"] == social_rows.OUTCOME_POSITIVE


def test_THE_FLAG_IS_FALSE_ON_AN_UTTERANCE_THE_PHRASE_LIST_DOES_NOT_MATCH(store):
    client, _opener = _client(probs={"engaged": 0.9, "brush_off": 0.05,
                                     "unrelated": 0.05})
    _row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=_decider(store, client=client))
    assert _decision_rows(store)[0]["regex_hit"] is False


def test_THE_FLAG_IS_NONE_ON_A_KIND_THAT_WAS_NEVER_ASKED(store):
    """Three states and not two: a `worth` row's flag is None, never False."""
    from brain.decision import rows as drows

    row = drows.decision_row(kind="worth", options=dq.WORTH.options, probs=None,
                             chosen=None, live_answer=None, consumed=False,
                             min_p=0.8, ts=BASE_WALL, fallback=True,
                             fallback_reason=dc.REASON_TIMEOUT)
    assert row["regex_hit"] is None


# ------------------------------------------------- the read and its denominator


def _stamp_of(store, text):
    """The store's OWN stamp for a turn it wrote. Never one this file invents."""
    for row in store.query("turns", where={"session_id": SESSION}, order="id"):
        if row.get("text") == text:
            return str(row["ts"])
    raise AssertionError(f"no turn carrying {text!r}")


def test_THE_UTTERANCE_READ_FINDS_A_ROW_IT_MUST_FIND_AND_SAYS_HOW_MANY_IT_SAW(store):
    """Driven against the found case first, which is what makes its zero readable."""
    _said(store, ENGAGED_WORDS)
    at = _stamp_of(store, ENGAGED_WORDS)
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts=at, window_s=4.0)
    assert text == ENGAGED_WORDS and seen == 1

    #: A bound in the far past finds nothing in the window and STILL reports the
    #: row it looked at, so "blind" and "quiet" are different readings.
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts="2020-01-01T00:00:00.000Z",
        window_s=4.0)
    assert text == "" and seen == 1

    #: And an UNPARSEABLE bound is not a window that matches everything.
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts="not a stamp", window_s=4.0)
    assert text == "" and seen == 1


def test_THE_FIRST_UTTERANCE_IS_THE_EARLIEST_IN_THE_WINDOW_NOT_THE_NEWEST(store):
    """Two turns a stamp apart -- or on the SAME stamp, which is why id breaks the tie.

    The read is newest-first (it must be, to bound a long session), so without
    the id tie-break this returns "second thing" whenever the two writes land in
    one millisecond, which on this box they routinely do.
    """
    _said(store, "first thing")
    _said(store, "second thing")
    at = _stamp_of(store, "first thing")
    text, seen = decide_mod.first_utterance_in_window(
        store, session_id=SESSION, after_ts=at, window_s=4.0)
    assert text == "first thing" and seen == 2


def test_A_TURN_OUTSIDE_THE_WINDOW_IS_NOT_THE_RESPONSE(store):
    """The window is the outcome window and the bound is applied in Python."""
    client, opener = _client(probs={"engaged": 0.0, "brush_off": 1.0,
                                    "unrelated": 0.0})
    decider = _decider(store, client=client)

    #: THE ACT IS STAMPED A MINUTE AGO, so the turn written just now is well
    #: past `OUTCOME_WINDOW_S` after it. Moving the act is the only lever: the
    #: store writes `turns.ts` itself.
    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=decider, attentive=True,
                             offset=-60.0)

    assert row["verdict"] == social_rows.OUTCOME_POSITIVE
    assert opener.bodies == [], "nothing was asked about a turn outside the window"
    assert _decision_rows(store) == []
    assert decider.no_utterance == 1 and decider.asked == 0


def test_A_BLIND_READ_WRITES_NO_ROW_AND_IS_COUNTED_APART(store):
    """No turns at all: there is no sample, so a fallback row would be a lie."""
    client, opener = _client(probs={"engaged": 1.0, "brush_off": 0.0,
                                    "unrelated": 0.0})
    decider = _decider(store, client=client)

    row, _answerer = _scored(store, decider=decider, attentive=False)

    assert row["verdict"] == social_rows.OUTCOME_NEGATIVE
    assert opener.bodies == [] and _decision_rows(store) == []
    assert decider.blind_reads == 1 and decider.no_utterance == 0


def test_ANOTHER_SESSIONS_TURN_IS_NOT_HIS(store):
    """The bench-session rule at the one field that decides the population."""
    client, opener = _client(probs={"engaged": 0.0, "brush_off": 1.0,
                                    "unrelated": 0.0})
    decider = _decider(store, client=client)
    row, _answerer = _scored(store, said=BRUSH_WORDS, session="bench-158",
                             decider=decider, attentive=True)
    assert row["verdict"] == social_rows.OUTCOME_POSITIVE
    assert opener.bodies == []
    assert decider.blind_reads == 1, "the read saw no turn of HIS, not one of anyone's"


def test_THE_ROBOTS_OWN_REPLY_IS_NOT_THE_PERSONS_RESPONSE(store):
    client, opener = _client(probs={"engaged": 1.0, "brush_off": 0.0,
                                    "unrelated": 0.0})
    decider = _decider(store, client=client)
    _row, _answerer = _scored(store, said="I was wondering about the tap",
                              role="assistant", decider=decider)
    assert opener.bodies == [] and decider.blind_reads == 1


# ------------------------------------------------------ the counted fail-open


@pytest.mark.parametrize(("raises", "reason"), [
    (TimeoutError(), dc.REASON_TIMEOUT),
    (OSError("no route"), dc.REASON_CONNECT),
])
def test_EVERY_FAILURE_IS_THE_WRITERS_CLASS_AND_A_FALLBACK_ROW(store, raises,
                                                               reason):
    client, _opener = _client(raises=raises)
    decider = _decider(store, client=client)

    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=decider, attentive=True)

    assert row["verdict"] == social_rows.OUTCOME_POSITIVE
    d = _decision_rows(store)[0]
    assert d["fallback"] is True and d["fallback_reason"] == reason
    assert d["consumed"] is False and d["chosen"] is None
    #: The flag is still on the row: the phrase list looked whatever the engine did.
    assert d["regex_hit"] is False
    assert decider.fallbacks.get(reason) == 1


def test_THE_KNOB_ON_WITH_NO_CLIENT_IS_A_ROW_AND_NOT_A_SILENT_PASS_THROUGH(store):
    decider = _decider(store, client=None)
    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=decider, attentive=True)
    assert row["verdict"] == social_rows.OUTCOME_POSITIVE
    d = _decision_rows(store)[0]
    assert d["fallback"] is True
    assert d["fallback_reason"] == dc.REASON_NOT_CONFIGURED
    assert d["state_chars"] > 0


def test_A_DECIDER_THAT_RAISES_LEAVES_THE_WRITERS_CLASS_UNTOUCHED(store):
    """`score` writes its row whatever the second decider does."""
    class _Bad:
        def verdict(self, *a, **kw):
            raise RuntimeError("boom")

    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=_Bad(), attentive=False)
    assert row["verdict"] == social_rows.OUTCOME_NEGATIVE
    assert set(row) == social_rows.OUTCOME_KEYS


# ----------------------------------------------------------------- the state


def test_THE_STATE_CARRIES_THE_ACT_AND_HIS_WORDS_AND_THE_ROW_CARRIES_NEITHER(store):
    """The one state that carries his speech. It reaches the engine and no row."""
    client, opener = _client(probs={"engaged": 0.9, "brush_off": 0.05,
                                   "unrelated": 0.05})
    row, _answerer = _scored(store, said=ENGAGED_WORDS, decider=_decider(store, client=client))

    state = json.loads(opener.bodies[0].decode())["state"]
    assert ENGAGED_WORDS in state
    assert social_rows.ACT_COMPOSED in state
    assert f"rung {social_rows.RUNG_COMPOSED}" in state

    #: AND NOWHERE ELSE. Every row this act wrote, serialised and searched.
    for found in store.query("ledger", where={"source": social_rows.SOURCE},
                             order="id"):
        assert ENGAGED_WORDS not in json.dumps(found["json"])
    assert _decision_rows(store)[0]["state_chars"] == len(state)
    assert row["verdict"] == social_rows.OUTCOME_POSITIVE


def test_response_state_PRINTS_BOTH_FIELDS_EVEN_WHEN_THE_KIND_IS_UNKNOWN():
    text = decide_mod.response_state(kind="", rung=0, utterance="mm")
    assert len(text.splitlines()) == 2
    assert decide_mod.UNKNOWN in text and "mm" in text
