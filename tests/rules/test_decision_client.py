"""The decision engine's client, row and questions. Task 158 steps 3, 4 and 8.

**NOTHING HERE TOUCHES THE LIVE SERVICE.** Every arm drives a stub opener, so
the suite's wall time does not move with a service that may or may not be
running on the box the tests happen to be on -- the brief's own rule, and the
reason `test_model_gateway.py` carries a `live` mark for the one case that
cannot avoid it.
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error

import pytest
from brain.decision import client as dc
from brain.decision import questions as dq
from brain.decision import rows as dr

from brain import row_keys as bk

Q = dq.WORTH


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
    """A stub opener. Records the body so a test can byte-compare it."""

    def __init__(self, payload=None, raises=None):
        self.payload, self.raises, self.bodies = payload, raises, []

    def open(self, req, timeout=None):
        self.bodies.append(req.data)
        if self.raises is not None:
            raise self.raises
        return _Resp(self.payload)


def _answer(probs, kind="worth"):
    return {"answers": {kind: {"probabilities": probs}}}


def _client(**kw):
    return dc.DecisionClient("http://x:8020", "k", opener=kw.pop("opener", _Opener()), **kw)


# ---------------------------------------------------------------- the wire


def test_THE_REQUEST_BODY_IS_BYTE_COMPARED_TO_A_FIXTURE():
    """The wire shape, pinned. A server that changed what it accepted would
    otherwise be discovered by every call failing in production rather than by
    this line."""
    op = _Opener(_answer({"raise": 0.9, "hold": 0.05, "drop": 0.05}))
    _client(opener=op).decide("S", Q)
    assert json.loads(op.bodies[0]) == {
        "state": "S",
        "questions": {"worth": {
            "type": "choice",
            "instructions": Q.instructions,
            "criteria": {"raise": None, "hold": None, "drop": None},
        }},
    }


def test_THE_ADDRESS_AND_KEY_HAVE_NO_CODE_DEFAULT():
    """Task 147 B.2: a hardcoded `192.168.200.2` outlived its cable and every
    consumer carrying it called a dead host while its own health check passed.
    An address this box cannot know is one this module must not invent."""
    assert dc.DecisionClient.from_env(lambda k, d="": "") is None
    assert dc.DecisionClient.from_env(
        lambda k, d="": "http://x:8020" if k == "BRAIN_DECISION_URL" else "") is None, \
        "a url with no key must not construct: the service answers 401"
    got = dc.DecisionClient.from_env(
        lambda k, d="": {"BRAIN_DECISION_URL": "http://x:8020",
                         "BRAIN_DECISION_KEY": "k"}.get(k, ""))
    assert got is not None and got.url == "http://x:8020"
    #: AND THE DENOMINATOR, over the module's CODE and not its prose. A grep of
    #: the source matches the docstring that explains why there is no address,
    #: which is the shape where a check passes on the comment describing the
    #: thing it is checking for. Only non-docstring string CONSTANTS count.
    import ast
    import pathlib
    tree = ast.parse(pathlib.Path(dc.__file__).read_text())
    docstrings = {id(ast.get_docstring(n, clean=False))
                  for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.ClassDef,
                                    ast.FunctionDef, ast.AsyncFunctionDef))}
    literals = [n.value for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n.value) not in docstrings]
    bad = [t for t in literals if any(c.isdigit() for c in t) and t.count(".") >= 3]
    assert not bad, f"the module carries a literal address: {bad}"


@pytest.mark.parametrize("raises,reason", [
    (TimeoutError(), dc.REASON_TIMEOUT),
    (urllib.error.HTTPError("u", 500, "x", {}, None), dc.REASON_HTTP),
    (urllib.error.URLError("refused"), dc.REASON_CONNECT),
    (OSError("no route"), dc.REASON_CONNECT),
])
def test_EVERY_FAILURE_SHAPE_IS_None_AND_A_COUNTED_REASON(raises, reason):
    """A fail-open with a COUNT, task 147's rule. None is never "no opinion";
    it is "ask the old path", and the count is what makes the degradation
    visible instead of silent."""
    c = _client(opener=_Opener(raises=raises))
    assert c.decide("S", Q) is None
    assert c.fallbacks == {reason: 1}


#: A key and a state that could not be mistaken for anything else in a log
#: line. Both are what the WARNING must not carry: the key is a secret and the
#: state is his content.
LOUD_KEY = "sk-decision-NEVER-LOG-THIS"
LOUD_STATE = "the dripping kitchen tap he mentioned"
LOUD_PEER = "engine.invalid:8020"


def _loud_client(**kw):
    return dc.DecisionClient(f"http://{LOUD_PEER}", LOUD_KEY,
                             opener=kw.pop("opener", _Opener()), **kw)


@pytest.mark.parametrize("raises,reason", [
    (TimeoutError(), dc.REASON_TIMEOUT),
    #: 401, because this is the shape that motivated the line: a WRONG KEY
    #: lands in `http` and used to produce no journal output at all.
    (urllib.error.HTTPError("u", 401, "x", {}, None), dc.REASON_HTTP),
    (urllib.error.URLError("refused"), dc.REASON_CONNECT),
])
def test_EVERY_FAILURE_REASON_REACHES_THE_JOURNAL(raises, reason, caplog):
    """**A COUNTER NOBODY SCRAPES IS NOT AN INSTRUMENT ON ITS OWN.** `timeout`,
    `http` and `connect` only incremented `self.fallbacks`, so a brain started
    with the wrong `BRAIN_DECISION_KEY` answered 401 on every call and wrote
    ZERO lines anywhere a person reading the journal after a restart could see
    -- the fail-open-below-ERROR family, where the only symptom is an absence.

    The elapsed ms is on the line because it is what separates the two things
    `connect` conflates: a refusal at ~0 ms from a host that is away and burns
    the whole budget.
    """
    c = _loud_client(opener=_Opener(raises=raises))
    with caplog.at_level(logging.WARNING, logger=dc.log.name):
        assert c.decide(LOUD_STATE, Q) is None

    warnings = [r for r in caplog.records
                if r.name == dc.log.name and r.levelno >= logging.WARNING]
    assert len(warnings) == 1, \
        f"{reason}: expected exactly 1 WARNING, got {len(warnings)}: " \
        f"{[r.getMessage() for r in warnings]}"
    msg = warnings[0].getMessage()
    assert reason in msg, f"the line does not name the reason: {msg!r}"
    assert re.search(r"\d+ ms", msg), f"the line carries no elapsed ms: {msg!r}"
    assert LOUD_PEER in msg, f"the line does not name host:port: {msg!r}"


@pytest.mark.parametrize("raises", [
    TimeoutError(),
    urllib.error.HTTPError("u", 401, "x", {}, None),
    urllib.error.URLError("refused"),
    OSError("no route"),
])
def test_NO_FAILURE_LINE_CARRIES_THE_KEY_THE_STATE_OR_THE_PATH(raises, caplog):
    """The privacy half, asserted over the WHOLE capture rather than one line,
    so a second handler added later cannot leak what the first does not.

    The state is his content and never leaves this module (the module
    docstring's own rule); the key is a secret and not even its LENGTH is
    logged, which is why the word `key` must not appear at all. The request
    path is excluded too: host:port is the most an operator needs to tell a
    wrong address from a wrong key.
    """
    c = _loud_client(opener=_Opener(raises=raises))
    with caplog.at_level(logging.DEBUG, logger=dc.log.name):
        assert c.decide(LOUD_STATE, Q) is None

    text = "\n".join(r.getMessage() for r in caplog.records)
    for forbidden in (LOUD_KEY, LOUD_STATE, "Bearer", "Authorization",
                      "/v1/systemone"):
        assert forbidden not in text, f"{forbidden!r} reached a log line: {text!r}"
    assert "key" not in text.lower(), \
        f"a key, or its length, is named on a log line: {text!r}"


@pytest.mark.parametrize("payload", [
    {},
    {"answers": {}},
    {"answers": {"worth": {}}},
    #: a DIFFERENT question's options -- the server answered something else
    _answer({"yes": 0.6, "no": 0.4}),
    #: a PARTIAL vector: accepting it would make `chosen` the argmax of
    #: whatever happened to arrive
    _answer({"raise": 0.9, "hold": 0.1}),
    #: not numbers
    _answer({"raise": "0.9", "hold": 0.05, "drop": 0.05}),
    #: booleans are ints in Python and must not pass as probabilities
    _answer({"raise": True, "hold": False, "drop": False}),
    #: out of range
    _answer({"raise": 1.4, "hold": -0.2, "drop": -0.2}),
    #: does not sum to 1
    _answer({"raise": 0.3, "hold": 0.3, "drop": 0.3}),
])
def test_A_MALFORMED_ANSWER_IS_NOT_A_DECISION(payload):
    c = _client(opener=_Opener(payload))
    assert c.decide("S", Q) is None
    assert c.fallbacks == {dc.REASON_MALFORMED: 1}


def test_A_STATE_OVER_THE_b_BOUND_IS_REFUSED_HERE_AND_NEVER_SENT():
    """Over the server's `-b`/`-ub` the prefill is CHUNKED and the
    bidirectional window is cut at every boundary -- a quietly worse answer
    with no error attached. Refused by the consumer that can still fall back."""
    op = _Opener(_answer({"raise": 0.9, "hold": 0.05, "drop": 0.05}))
    c = _client(opener=op)
    assert c.decide("x" * (dc.DECISION_MAX_STATE_CHARS + 1), Q) is None
    assert c.fallbacks == {dc.REASON_TOO_LONG: 1}
    assert op.bodies == [], "the over-long state was SENT"


def test_THE_ANSWER_IS_THE_ARGMAX_AND_THE_FLOOR_IS_INCLUSIVE():
    c = _client(opener=_Opener(_answer({"raise": 0.1, "hold": 0.8, "drop": 0.1})))
    got = c.decide("S", Q)
    assert got is not None and got.chosen == "hold"
    assert got.top_p == pytest.approx(0.8)
    assert got.clears(0.8), "a floor of 0.8 must mean 0.8 is enough"
    assert not got.clears(0.80001)


# ---------------------------------------------------------------- the row


@pytest.mark.parametrize("bad", ["state", "text", "transcript", "utterance", "reply"])
def test_THE_ROW_BUILDER_REFUSES_TEXT_BY_NAME(bad):
    """**Enforced where the row is MADE, not at three call sites.** Three
    consumers each call their input something different, and `brain.log`
    carries Ryan's transcripts under a standing counts-never-lines rule."""
    with pytest.raises(ValueError, match="never text"):
        dr.decision_row(kind="worth", options=("raise",), probs=None, chosen=None,
                        live_answer=None, consumed=False, min_p=0.8, ts=1.0,
                        fallback=True, fallback_reason="timeout", **{bad: "hello"})


def test_THE_ROWS_KEYS_ARE_EXACTLY_WHAT_row_keys_DECLARES():
    """The declaration and the builder, held equal -- the surface rule that
    red'd `gatessocial` when `/health` grew a key nothing declared."""
    row = dr.decision_row(kind="worth", options=("raise", "hold", "drop"),
                          probs={"raise": 0.9, "hold": 0.05, "drop": 0.05},
                          chosen="raise", live_answer="spoke", consumed=True,
                          min_p=0.8, ts=1.0, latency_ms=110, state_chars=42,
                          run_id="r1")
    assert set(row) == set(bk.DECISION_WRITES) == set(dr.DECISION_ROW_KEYS)
    assert row[bk.DECISION_EVENT_KEY] == bk.DECISION_EVENT == "social.decision"
    assert set(dr.read_decision(row)) == set(bk.DECISION_WRITES)


def test_A_ROW_CANNOT_BE_BOTH_CONSUMED_AND_A_FALLBACK():
    with pytest.raises(ValueError):
        dr.decision_row(kind="worth", options=("raise",), probs=None, chosen="raise",
                        live_answer=None, consumed=True, min_p=0.8, ts=1.0,
                        fallback=True, fallback_reason="timeout")
    with pytest.raises(ValueError, match="nothing decided it"):
        dr.decision_row(kind="worth", options=("raise",), probs=None, chosen=None,
                        live_answer=None, consumed=True, min_p=0.8, ts=1.0)
    with pytest.raises(ValueError, match="name its reason"):
        dr.decision_row(kind="worth", options=("raise",), probs=None, chosen=None,
                        live_answer=None, consumed=False, min_p=0.8, ts=1.0,
                        fallback=True)


# ------------------------------------------------------------ the questions


def test_EVERY_QUESTION_IS_A_VALID_CLOSED_QUESTION():
    for q in dq.ALL_QUESTIONS:
        assert 2 <= len(q.options) <= 6
        assert len(set(q.options)) == len(q.options)
        assert q.kind in bk.DECISION_KINDS
    assert sorted(q.kind for q in dq.ALL_QUESTIONS) == sorted(bk.DECISION_KINDS)


def test_D1_IS_ASYMMETRIC_AND_robot_CAN_NEVER_SUPPRESS():
    """`robot` is the live path's own default, so agreeing with it must never
    change anything. Asserted as DATA rather than traced through a branch."""
    assert dq.ADDRESSED_ROBOT not in dq.ADDRESSED_SUPPRESSING
    assert dq.ADDRESSED_SUPPRESSING == {"room", "other_person", "self"}
    top = dc.Decision(kind="addressed", chosen="robot",
                      probs={"robot": 0.99, "room": 0.004,
                             "other_person": 0.003, "self": 0.003},
                      latency_ms=1, state_chars=1)
    assert dq.consume(top, min_p=0.9, allowed=dq.ADDRESSED_SUPPRESSING) is None, \
        "a near-certain `robot` must still change nothing"


def test_consume_IS_None_BELOW_THE_FLOOR_AND_FOR_NO_ANSWER():
    d = dc.Decision(kind="worth", chosen="hold",
                    probs={"raise": 0.25, "hold": 0.5, "drop": 0.25},
                    latency_ms=1, state_chars=1)
    assert dq.consume(d, min_p=0.8) is None
    assert dq.consume(None, min_p=0.8) is None
    assert dq.consume(d, min_p=0.5) == "hold"


def test_THE_KNOBS_ARE_THE_ALLOWLIST_FORM_so_a_TYPO_LEAVES_THEM_OFF():
    """CLAUDE.md, 2026-10-02: a denylist knob read a misspelling as enabled.
    Every one of these three is safer off."""
    for value in ("", "0", "no", "off", "ture", "TRUE ish", "maybe"):
        assert dq.knob_on(lambda k, d="", v=value: v, "BRAIN_DECIDE_WORTH") is False, value
    for value in ("1", "true", "TRUE", "yes", "on"):
        assert dq.knob_on(lambda k, d="", v=value: v, "BRAIN_DECIDE_WORTH") is True, value
