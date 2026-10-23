"""255 step 4: an inert floor announces itself.

The defect these arms stand on is measured, not imagined: `worth` carried a
floor of 0.8 from 2026-10-13 to 2026-10-22 and cleared it 0 times in 598
decisions, so the decision engine changed nothing the robot did for nine days
and no surface said so. The fault is an ABSENCE of effect, which no ordinary
counter catches, so each arm below drives the absence rather than the presence.
"""
from __future__ import annotations

import ast
import inspect
import pathlib

import pytest
from brain.decision import inert as m
from brain.decision import questions as q

from brain import row_keys as rk


class FakeStore:
    """`append`'s PRODUCTION signature, keyword `writer` included.

    256's incident: a two-positional double let the `tool_call` row never be
    written once in production with the TypeError swallowed by fail-open. So
    this asserts the signature it is standing in for.
    """

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def append(self, table: str, value: dict, *, writer: str) -> None:
        assert table == "ledger"
        assert writer
        self.rows.append(dict(value))


class Answer:
    """A `client.Decision` stand-in with the three members `consume` reads."""

    def __init__(self, kind: str, top_p: float) -> None:
        self.kind = kind
        self.chosen = "yes"
        self.probs = {"yes": top_p}
        self.top_p = top_p

    def clears(self, min_p: float) -> bool:
        return self.top_p >= float(min_p)


@pytest.fixture(autouse=True)
def _watch():
    """The singleton is swapped and restored by THIS file's fixture.

    `questions.consume` feeds a module-level watch on purpose (a repair that
    removes the chance to forget beats a rule that records we must not), and
    the price of that is exactly this fixture.
    """
    before = m.WATCH
    m.WATCH = m.FloorWatch()
    yield m.WATCH
    m.WATCH = before


# ------------------------------------------------- the store double is honest

def test_THE_STORE_DOUBLE_CARRIES_THE_PRODUCTION_APPEND_SIGNATURE():
    sig = inspect.signature(FakeStore.append)
    assert sig.parameters["writer"].kind is inspect.Parameter.KEYWORD_ONLY


# ------------------------------------------------------- fed from consume only

def test_CONSUME_IS_THE_ONE_FEEDER_AND_IT_COUNTS_BOTH_OUTCOMES(_watch):
    q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
    q.consume(Answer(q.DISMISSAL.kind, 0.90), min_p=0.55)
    w = _watch.kinds[q.DISMISSAL.kind]
    assert (w.asked, w.cleared, w.since_cleared) == (2, 1, 0)
    assert w.max_top_p == 0.90
    assert w.floor == 0.55


def test_A_CLEAR_RESETS_THE_SPELL_SO_THE_COUNT_IS_SINCE_NOT_TOTAL(_watch):
    for _ in range(5):
        q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
    assert _watch.kinds[q.DISMISSAL.kind].since_cleared == 5
    q.consume(Answer(q.DISMISSAL.kind, 0.90), min_p=0.55)
    assert _watch.kinds[q.DISMISSAL.kind].since_cleared == 0
    assert _watch.state(q.DISMISSAL.kind) == m.STATE_LIVE


# ------------------------------------- THE LINE DRIVEN AT N AND AT N MINUS ONE

def test_THE_INERT_LINE_IS_DRIVEN_AT_N_AND_AT_N_MINUS_ONE(_watch):
    """The brief's own arm. One decision short is `asking`, not a fault."""
    _watch.inert_after = 8
    for _ in range(7):
        q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
    assert _watch.state(q.DISMISSAL.kind) == m.STATE_ASKING
    assert _watch.describe()["inert"] == []
    assert _watch.drain_newly_inert() == []

    q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
    assert _watch.state(q.DISMISSAL.kind) == m.STATE_INERT
    assert _watch.describe()["inert"] == [q.DISMISSAL.kind]
    assert _watch.drain_newly_inert() == [q.DISMISSAL.kind]


def test_THE_ROW_IS_WRITTEN_ONCE_PER_SPELL_AND_NOT_ONCE_PER_DECISION(_watch):
    _watch.inert_after = 2
    store = FakeStore()
    for _ in range(6):
        q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
        m.inert_rows(store, writer="t", event=rk.FLOOR_INERT_EVENT,
                     source=rk.DECISION_SOURCE, at=1.0)
    assert len(store.rows) == 1, "six decisions, one crossing, one row"
    payload = store.rows[0]["json"]
    assert payload[rk.DECISION_EVENT_KEY] == rk.FLOOR_INERT_EVENT
    assert set(payload) == set(rk.FLOOR_INERT_ROW_KEYS)
    assert payload["kind"] == q.DISMISSAL.kind
    assert payload["floor"] == 0.55
    assert payload["max_top_p"] == 0.40
    assert payload["inert_after"] == 2


def test_A_SECOND_SPELL_IS_NOT_RECORDED_BECAUSE_A_CLEARED_FLOOR_IS_NOT_INERT(_watch):
    """`cleared == 0` is part of the crossing test, deliberately.

    A floor that has EVER cleared is not an unreachable floor; it is a quiet
    one, and the row's meaning is "nobody knows this floor is dead".
    """
    _watch.inert_after = 2
    q.consume(Answer(q.DISMISSAL.kind, 0.90), min_p=0.55)
    for _ in range(9):
        q.consume(Answer(q.DISMISSAL.kind, 0.40), min_p=0.55)
    assert _watch.drain_newly_inert() == []
    assert _watch.state(q.DISMISSAL.kind) == m.STATE_LIVE


# ------------------------------------ BY DESIGN IS NOT THE SAME AS BY ACCIDENT

def test_A_FLAT_DISTRIBUTION_READS_NOT_USABLE_AND_CARRIES_ITS_REASON(_watch):
    """The brief's flat-distribution arm, over the question it was measured on.

    `worth`'s held-out twenty admitted 0 of 10 positives at its f*, so there is
    no floor to choose and `NOT_USABLE` says so. The page must carry that
    reason rather than a state a reader would read as a fault.

    **THE FIGURES ARE THE LIVE POPULATION'S AND THAT IS NOT A DETAIL.** This
    arm first used 0.3571-0.8430 and went RED on `cleared == 0`, because
    0.8430 clears a floor of 0.8. That range is the HELD-OUT TWENTY's;
    `questions.py` had it labelled as the live range over 598 decisions, two
    populations in one sentence. The live range is 0.3534-0.7088, which is
    what "never cleared in 598 decisions" is a statement about, and the
    comment is corrected. Keeping the live figures here is what makes this arm
    a check on that premise rather than on a number someone typed.
    """
    _watch.inert_after = 2
    for p in (0.3534, 0.4036, 0.7088):
        q.consume(Answer(q.WORTH.kind, p), min_p=0.8)
    entry = _watch.describe()["questions"][q.WORTH.kind]
    assert entry["state"] == m.STATE_NOT_USABLE
    assert entry["by_design"] == q.NOT_USABLE[q.WORTH.kind]
    assert entry["max_top_p"] == 0.7088
    assert entry["cleared"] == 0, "the live population never cleared 0.8"


def test_A_BY_DESIGN_QUESTION_NEVER_QUEUES_A_ROW_NOR_JOINS_THE_ALARM(_watch):
    """Found by driving the watch by hand before this file existed.

    The page said `not_usable` and the queue said inert, so a count on
    `social.floor_inert` would have meant "some question is quiet" instead of
    "a floor is quiet and nobody knows".
    """
    _watch.inert_after = 2
    store = FakeStore()
    for kind in (q.WORTH.kind, q.RESPONSE.kind, q.ADDRESSED.kind):
        for _ in range(4):
            _watch.observe(kind, top_p=0.4, cleared=False, floor=0.8)
    m.inert_rows(store, writer="t", event=rk.FLOOR_INERT_EVENT,
                 source=rk.DECISION_SOURCE, at=1.0)
    assert store.rows == []
    assert _watch.describe()["inert"] == []
    for kind in (q.WORTH.kind, q.RESPONSE.kind, q.ADDRESSED.kind):
        assert kind in q.NOT_USABLE


# --------------------------------------------- ABSENT IS NOT ZERO, AGAIN

def test_A_QUESTION_NOBODY_ASKED_HAS_NO_MAXIMUM_AND_NOT_A_ZERO(_watch):
    """0.0 would read as a service answering with no confidence."""
    entry = _watch.describe()["questions"][q.DISMISSAL.kind]
    assert entry["state"] == m.STATE_NEVER_ASKED
    assert entry["max_top_p"] is None
    assert entry["asked"] == 0
    #: The floor still shows, from the declaration, so a reader can see what
    #: WOULD be enforced on the first decision.
    assert entry["floor"] == q.DEFAULT_MIN_P[q.DISMISSAL.kind]


def test_EVERY_QUESTION_IS_ON_THE_PAGE_AND_EVERY_FLOOR_IS_PINNED(_watch):
    """A new question cannot ship unpublished or unpinned."""
    page = _watch.describe()["questions"]
    assert set(page) == {x.kind for x in q.ALL_QUESTIONS}
    for question in q.ALL_QUESTIONS:
        assert question.kind in q.DEFAULT_MIN_P


# ------------------------------------------------- the counter costs nothing

def test_THE_WATCH_NEVER_RAISES_AND_NEVER_COSTS_A_DECISION(_watch):
    """A broken counter must not take a decision down with it."""
    class Hostile:
        kind = q.DISMISSAL.kind
        chosen = "yes"

        @property
        def top_p(self):
            raise RuntimeError("no")

        def clears(self, m_):
            return True

    assert q.consume(Hostile(), min_p=0.55) == "yes"


# ------------------------------- THE SURFACE, AND THE CONDITIONAL-KEY FAULT

def _social_health_returns() -> list[ast.Dict]:
    """Every `return {...}` in `App.social_health`, by AST and without import.

    Read off the file rather than by calling it, because building an `App` to
    answer "is this key always published" would test the fixture's wiring
    instead of the method's shape -- and the fault being pinned is a key that
    appears on SOME branches.
    """
    import brain

    src = (pathlib.Path(brain.__file__).parent / "app.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "social_health":
            return [n.value for n in ast.walk(node)
                    if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
    raise AssertionError("App.social_health was not found; this arm is blind")


def test_THE_DECISION_BLOCK_IS_PUBLISHED_ON_EVERY_BRANCH_OF_SOCIAL_HEALTH():
    """**228's conditional-key fault, pinned for 255's block.**

    The floors are enforced by the turn gate and the deciders, NOT by the
    moment task, so "has this floor ever cleared" has to be answerable on a
    box where `BRAIN_SOCIAL_MOMENT=0`. A key present only when the moment is
    up leaves a reader unable to tell "no answer" from "not published", which
    is the fault `addressing` was moved outside the early return to avoid.
    """
    returns = _social_health_returns()
    assert len(returns) >= 3, "the three branches: no task, describe, error"
    for dct in returns:
        keys = {k.value for k in dct.keys if isinstance(k, ast.Constant)}
        assert "decision" in keys, (
            "a /health.social branch without the decision block: a reader "
            "cannot tell 'no answer' from 'not published'")
        assert "addressing" in keys, "228's block must stay on every branch too"


# ------------------------------------------------------------- the knob reads

def test_THE_THRESHOLD_KNOB_HAS_A_READER_AND_IS_THE_ALLOWLIST_FORM():
    """A declared knob with no reader is the `tierb_kv_usage` fault.

    Unset keeps the measured default; a value sets it; an unparseable one and
    one below the floor keep the default rather than installing a number
    nobody chose. The last two also warn, because a threshold that silently
    reverted would hide exactly what this module exists to surface.
    """
    assert m.env_inert_after({}) == m.INERT_AFTER
    assert m.env_inert_after({m.KNOB_INERT_AFTER: ""}) == m.INERT_AFTER
    assert m.env_inert_after({m.KNOB_INERT_AFTER: "12"}) == 12
    assert m.env_inert_after({m.KNOB_INERT_AFTER: "1"}) == 1
    assert m.env_inert_after({m.KNOB_INERT_AFTER: "nonsense"}) == m.INERT_AFTER
    assert m.env_inert_after({m.KNOB_INERT_AFTER: "0"}) == m.INERT_AFTER
    assert m.env_inert_after({m.KNOB_INERT_AFTER: "-5"}) == m.INERT_AFTER


def test_A_RESET_RETURNS_TO_THE_ENVIRONMENTS_VALUE_NOT_THE_CONSTANT(monkeypatch):
    """Otherwise a fixture disagrees with the process it is standing in for."""
    monkeypatch.setenv(m.KNOB_INERT_AFTER, "5")
    w = m.FloorWatch(inert_after=m.env_inert_after())
    assert w.inert_after == 5
    w.inert_after = 99
    w.reset()
    assert w.inert_after == 5
