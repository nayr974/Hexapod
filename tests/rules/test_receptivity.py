"""TASK 141 commit 2: the receptivity posteriors, their nightly fold, and the draw.

**EVERY FIXTURE HERE IS BUILT BY CALLING THE WRITER.** The outcome rows come from
`Answerer.initiate`/`answer` and `Answerer.score`, the person's record from
`people.new_record`, the roster mapping from a real `entities` row. A hand-written
dict shaped like an outcome row would share this reader's invented spelling with its
own mutant and pass for the wrong reason -- the fault that published eleven
convincing wrong shapes in task 112.

Three of these tests reproduce a defect that was LIVE on both boxes until this
commit, each named at its assertion: `Bid.score` had no production caller at all, so
no `social.outcome` row was ever written outside the tests; `initiate` registered
nothing pending, so the INITIATED posterior could not have had a row however long
the robot ran; and `_welcome_params` ignored `who`, so every person read the shared
prior for ever.
"""

from __future__ import annotations

import pytest
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.store import Store

from mind import faculties, people, receptivity

BASE_WALL = 1_760_000_000.0


class _Relay:
    def __init__(self) -> None:
        self.policies: list = []

    def set_policy(self, policy, *, now=None) -> bool:
        self.policies.append(policy)
        return True


class _Hub:
    def __init__(self, clients: int = 1) -> None:
        self.clients = clients
        self.frames: list = []

    def broadcast_robot(self, session_id, frame):
        self.frames.append(frame)
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


def enrol(store, *, key: str = "id:Ryan", label: str = "Ryan",
          record: str | None = "ryan") -> None:
    """A named person: the `entities` row IS the mapping, the record is the slug.

    `record=None` enrols the roster key WITHOUT a person record, which is the case
    `write_counts` must refuse rather than mint.
    """
    store.set("entities", key, {"kind": "person", "label": label}, writer="test")
    state = people.load(store) or people.empty_state()
    if record is not None:
        state["people"][record] = people.new_record(label, date="2026-10-05")
    store.set("state", people.STATE, {"json": state}, writer=people.WRITER)


def build(store, *, clock, clients: int = 1):
    relay = _Relay()
    hub = _Hub(clients)
    wall = lambda: BASE_WALL + clock() - 1000.0  # noqa: E731
    m = moment_mod.Moment(store, relay=relay, clock=clock, wall=wall)
    answerer = bid_mod.Answerer(store, m, hub=hub, relay=relay, session_id="reachy",
                                clock=clock, wall=wall)
    return m, answerer, hub, relay


def opening(kind: str, *, who: str | None = "id:Ryan"):
    return scene_mod.opening_row(kind=kind, strength=1.0, detector="test",
                                 window_s=5.0, who=who,
                                 ts="2026-10-05T14:00:00.000Z")


def drive(store, *, verdict_attentive: bool, n: int, rung: int = rows.RUNG_COMPOSED,
          who: str = "id:Ryan"):
    """`n` initiations, each scored on the LEVEL, through the real writers."""
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=[who])
    for _ in range(n):
        now[0] += 100.0
        assert answerer.initiate(rung=rung, who=who, why="test") is not None
        now[0] += rows.OUTCOME_WINDOW_S + 1.0
        written = answerer.score(attentive={who: verdict_attentive})
        assert len(written) == 1
    return answerer, answerer.outcomes


# ------------------------------------------------- the two vocabularies' seam


def test_the_kinds_and_verdicts_are_spelled_THE_SAME_in_both_packages(store):
    """A DELIBERATE DUPLICATE, held equal here, because `mind` cannot import `brain`.

    `brain/row_keys.py` and `perception/row_keys.py` are the same pair held the same
    way: a key spelled in two packages is honest only while something asserts it, and
    task 141 deleted `RUNG_MAX_BUILT` for being exactly that shape unasserted. Asserted
    EQUAL in both directions, so a rename on either side goes red.
    """
    assert rows.POSTERIOR_ANSWERED == receptivity.KIND_ANSWERED == "answered"
    assert rows.POSTERIOR_INITIATED == receptivity.KIND_INITIATED == "initiated"
    assert rows.POSTERIORS == receptivity.KINDS == ("answered", "initiated")
    assert rows.OUTCOME_POSITIVE == receptivity.POSITIVE
    assert rows.OUTCOME_NEUTRAL == receptivity.NEUTRAL
    assert rows.OUTCOME_NEGATIVE == receptivity.NEGATIVE
    assert rows.OUTCOME_VERDICTS == receptivity.VERDICTS
    assert rows.SOURCE == receptivity.SOCIAL_SOURCE
    assert rows.OUTCOME == receptivity.OUTCOME_EVENT


def test_a_roster_key_resolves_through_ENTITIES_and_never_by_stripping_a_PREFIX(store):
    """**THE DISCRIMINATING FIXTURE IS A LABEL THAT IS NOT THE KEY'S SUFFIX.**

    `id:Ryan` labelled "Ryan Rondeau" resolves to the record `ryan rondeau`, where
    `key.split(":", 1)[1].lower()` gives `ryan` and `slug(key)` gives `id ryan`. The
    tidy case (`id:Ryan` labelled "Ryan") is where a wrong resolver and a right one
    AGREE, which is why it is not the only fixture: the untidy row is the one that
    tells them apart (task 112 group 5).
    """
    enrol(store, key="id:Ryan", label="Ryan Rondeau", record="ryan rondeau")
    assert receptivity.record_key(store, "id:Ryan") == "ryan rondeau"
    assert people.record_key_for(store, "id:Ryan") == "ryan rondeau"


def test_no_identity_no_record_and_no_posterior(store):
    """An `anon:` or `tr:` key is a tracker's guess and may be two people tomorrow."""
    assert receptivity.identified("id:Ryan") is True
    for key in ("anon:ab12", "tr:7", "", None, 7):
        assert receptivity.identified(key) is False
        assert receptivity.record_key(store, key) is None
        assert receptivity.posterior(store, key, receptivity.KIND_INITIATED) == (
            receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA)


def test_a_key_with_no_entities_row_and_a_row_with_no_label_resolve_to_NOTHING(store):
    """A nameless row has no name, so its key's own slug is NOT a name."""
    assert receptivity.record_key(store, "id:Nobody") is None
    store.set("entities", "id:Blank", {"kind": "person"}, writer="test")
    assert receptivity.record_key(store, "id:Blank") is None


def test_the_posteriors_REFUSE_TO_MINT_a_person_record(store):
    """`people` mints records; minting one here would put a person in the roster by
    the side door, and the wipe that takes a person must take what the robot learned
    about them."""
    enrol(store, record=None)          # the roster key exists, the record does not
    counts = receptivity.empty()
    receptivity.update(counts[receptivity.KIND_INITIATED],
                       verdict=receptivity.NEGATIVE)
    assert receptivity.write_counts(store, "id:Ryan", counts) is False
    assert (people.load(store) or {}).get("people") == {}


# ------------------------------------------------------------- the arithmetic


def test_NEUTRAL_CHANGES_NOTHING_not_even_the_row_count(store):
    """design 3.4 scores three outcomes and only two are evidence: a neutral is the
    robot acting and the person carrying on, which says nothing about whether they
    minded. Counting it as a loss would teach the robot to go quiet in front of
    somebody who simply did not react."""
    counts = receptivity.empty()[receptivity.KIND_ANSWERED]
    receptivity.update(counts, verdict=receptivity.POSITIVE, context="rung0")
    before = {k: (dict(v) if isinstance(v, dict) else v) for k, v in counts.items()}
    receptivity.update(counts, verdict=receptivity.NEUTRAL, context="rung0")
    assert counts["wins"] == before["wins"] and counts["losses"] == before["losses"]
    assert counts["rows"] == before["rows"] == 1
    assert counts["cells"]["rung0"] == before["cells"]["rung0"]


def test_the_PRIOR_IS_ADDED_and_never_replaced(store):
    """A person with two negatives reads 4/6, not 0/2 -- which is what makes this a
    posterior rather than a frequency. At 30 rows the prior still counts."""
    enrol(store)
    _answerer, n = drive(store, verdict_attentive=False, n=receptivity.PER_PERSON_ROWS)
    assert n == receptivity.PER_PERSON_ROWS
    receptivity.fold(store, now=BASE_WALL)
    alpha, beta = receptivity.posterior(store, "id:Ryan",
                                        receptivity.KIND_INITIATED)
    assert (alpha, beta) == (receptivity.PRIOR_ALPHA,
                             receptivity.PRIOR_BETA + float(n))
    assert receptivity.mean(store, "id:Ryan", receptivity.KIND_INITIATED) < 0.2


def test_the_THRESHOLD_is_the_point_where_the_evidence_beats_the_prior(store):
    """Below `PER_PERSON_ROWS` the shared prior answers -- a stranger therefore sits
    on exactly the prior a stranger should (RYAN-DECISIONS 26.3). The reason is the
    shape of Beta: at 30 rows the posterior's standard deviation is about half the
    prior's, so the evidence is worth more than what it displaces.
    """
    prior_sd = receptivity.sd(receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA)
    at_30 = receptivity.sd(receptivity.PRIOR_ALPHA + 15.0,
                           receptivity.PRIOR_BETA + 15.0)
    assert at_30 < prior_sd / 1.8

    enrol(store)
    drive(store, verdict_attentive=False, n=receptivity.PER_PERSON_ROWS - 1)
    receptivity.fold(store, now=BASE_WALL)
    assert receptivity.posterior(store, "id:Ryan", receptivity.KIND_INITIATED) == (
        receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA), "29 rows is still a stranger"


def test_a_CONTEXT_CELL_needs_PER_PERSON_ROWS_OF_ITS_OWN(store):
    """A person with thirty outcomes spread over two rungs reads their POOLED
    posterior, never a cell of fifteen: a cell below the threshold is thinner than
    what it would displace, which is the same argument one level down.
    """
    enrol(store)
    half = receptivity.PER_PERSON_ROWS // 2
    drive(store, verdict_attentive=False, n=half, rung=rows.RUNG_COMPOSED)
    drive(store, verdict_attentive=False, n=receptivity.PER_PERSON_ROWS - half,
          rung=rows.RUNG_EMOTION)
    receptivity.fold(store, now=BASE_WALL)
    pooled = receptivity.posterior(store, "id:Ryan", receptivity.KIND_INITIATED)
    assert pooled == (receptivity.PRIOR_ALPHA,
                      receptivity.PRIOR_BETA + float(receptivity.PER_PERSON_ROWS))
    #: Each cell holds half the rows, so each falls back to the pooled figure.
    for rung in (rows.RUNG_COMPOSED, rows.RUNG_EMOTION):
        assert receptivity.posterior(store, "id:Ryan", receptivity.KIND_INITIATED,
                                     context=f"rung{rung}") == pooled

    #: Now give ONE cell thirty of its own: the cell answers and the pooled does not.
    drive(store, verdict_attentive=True, n=receptivity.PER_PERSON_ROWS,
          rung=rows.RUNG_COMPOSED)
    receptivity.fold(store, now=BASE_WALL)
    cell = receptivity.posterior(store, "id:Ryan", receptivity.KIND_INITIATED,
                                 context=f"rung{rows.RUNG_COMPOSED}")
    assert cell == (receptivity.PRIOR_ALPHA + float(receptivity.PER_PERSON_ROWS),
                    receptivity.PRIOR_BETA + float(half))
    assert cell != receptivity.posterior(store, "id:Ryan",
                                         receptivity.KIND_INITIATED)


def test_an_UNKNOWN_posterior_kind_is_refused_rather_than_pooled(store):
    with pytest.raises(ValueError):
        receptivity.posterior(store, "id:Ryan", "pooled")


# ----------------------------------------------------------------- the fold


def test_THE_INITIATE_PATH_IS_SCORED_AT_ALL(store):
    """**REPRODUCES A DEFECT THAT WAS LIVE ON BOTH BOXES.** Before this commit
    `initiate` wrote its act row and registered NOTHING on the pending list, so "does
    he mind being approached" -- the one question the initiate path exists to learn
    the answer to -- had no evidence by construction, and `outcome_row` stamped the
    literal ANSWERED on every row it did write. Reverse-apply either half and this
    goes red.
    """
    enrol(store)
    answerer, n = drive(store, verdict_attentive=False, n=3)
    assert n == 3
    found = store.query("ledger", where={"source": rows.SOURCE,
                                         "event": rows.OUTCOME}, order="id asc")
    assert len(found) == 3
    for stored in found:
        row = stored["json"]
        assert row["posterior"] == rows.POSTERIOR_INITIATED
        assert row["verdict"] == rows.OUTCOME_NEGATIVE
        assert set(row) == rows.OUTCOME_KEYS


def test_AN_ANSWER_AND_AN_INITIATION_NEVER_POOL(store):
    """design 3.4 and HRI 8's one refused inference: a person who answers the robot
    warmly must not teach it to interrupt him."""
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    assert answerer.score(attentive={"id:Ryan": True})[0]["posterior"] \
        == rows.POSTERIOR_ANSWERED
    now[0] += 100.0
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="test")
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    assert answerer.score(attentive={"id:Ryan": False})[0]["posterior"] \
        == rows.POSTERIOR_INITIATED
    receptivity.fold(store, now=BASE_WALL)
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_ANSWERED]["wins"] == 1.0
    assert counts[receptivity.KIND_ANSWERED]["losses"] == 0.0
    assert counts[receptivity.KIND_INITIATED]["wins"] == 0.0
    assert counts[receptivity.KIND_INITIATED]["losses"] == 1.0


def test_the_fold_is_IDEMPOTENT_because_its_cursor_is_a_ROW_ID(store):
    """`update` ADDS, and the nightly window catches up after a day the brain was
    down, so a fold that re-read a night it had already read would count it twice. A
    row id is in nobody's clock, which a `ts` window would not be (139.3's crossing).
    """
    enrol(store)
    drive(store, verdict_attentive=False, n=5)
    first = receptivity.fold(store, now=BASE_WALL)
    assert first["ok"] and first["folded"] == 5 and first["written"] == 1
    again = receptivity.fold(store, now=BASE_WALL)
    assert again["folded"] == 0 and again["written"] == 0
    assert again["cursor"] == first["cursor"]
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_INITIATED]["rows"] == 5

    #: And it picks up where it left off rather than from the beginning.
    drive(store, verdict_attentive=True, n=2)
    third = receptivity.fold(store, now=BASE_WALL)
    assert third["folded"] == 2 and third["cursor"] > first["cursor"]
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_INITIATED]["rows"] == 7
    assert counts[receptivity.KIND_INITIATED]["wins"] == 2.0


def test_the_cursor_MOVES_PAST_rows_no_posterior_took(store):
    """A row with no identity behind it will not grow one, and leaving the cursor
    behind it would make every later night re-read it for ever."""
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    #: An untargeted act (no `who`) and a neutral one: neither is evidence.
    answerer.initiate(rung=rows.RUNG_COMPOSED, who=None, why="test")
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    assert answerer.score(attentive={"id:Ryan": True})[0]["who"] is None
    now[0] += 100.0
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="test")
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    assert answerer.score(attentive={})[0]["verdict"] == rows.OUTCOME_NEUTRAL

    out = receptivity.fold(store, now=BASE_WALL)
    assert out["folded"] == 0
    assert out["unidentified"] == 1 and out["neutral"] == 1
    assert out["cursor"] > 0
    assert receptivity.fold(store, now=BASE_WALL)["cursor"] == out["cursor"]


def test_a_row_whose_posterior_kind_is_unreadable_is_COUNTED_never_guessed(store):
    """A row from before the posterior was a parameter, or a writer that has not been
    taught the kinds. Filing it under either posterior would teach the wrong one."""
    enrol(store)
    store.append("ledger", {"source": rows.SOURCE, "json": {
        "event": rows.OUTCOME, "ts": "2026-10-05T14:00:00.000Z", "act": "a",
        "kind": rows.ACT_GLANCE, "rung": 0, "who": "id:Ryan",
        "verdict": rows.OUTCOME_NEGATIVE, "posterior": "pooled",
        "window_s": 4.0, "level": False}}, writer="test")
    out = receptivity.fold(store, now=BASE_WALL)
    assert out["unknown_kind"] == 1 and out["folded"] == 0
    assert receptivity._counts_for(store, "id:Ryan") == {}


# -------------------------------------------------------------- the discount


def test_the_DISCOUNT_shrinks_the_counts_and_not_the_PRIOR(store):
    """Yesterday's evidence counts for 0.9 of itself, so a person who has changed is
    not argued with by a month of old rows. Applied to the COUNTS and never to the
    prior, which is what keeps a long-quiet posterior drifting back toward Beta(4, 4)
    rather than toward nothing -- the mean rises toward 0.5, it does not fall.
    """
    counts = receptivity.empty()
    for _ in range(40):
        receptivity.update(counts[receptivity.KIND_INITIATED],
                           verdict=receptivity.NEGATIVE, context="rung2")
    alpha0 = receptivity.PRIOR_ALPHA
    beta0 = receptivity.PRIOR_BETA + 40.0
    mean0 = alpha0 / (alpha0 + beta0)

    counts = receptivity.discount(counts)
    got = counts[receptivity.KIND_INITIATED]
    assert got["losses"] == pytest.approx(36.0)
    assert got["rows"] == pytest.approx(36.0)
    assert got["cells"]["rung2"]["losses"] == pytest.approx(36.0)
    mean1 = receptivity.PRIOR_ALPHA / (receptivity.PRIOR_ALPHA
                                       + receptivity.PRIOR_BETA + 36.0)
    assert mean1 > mean0, "the discount drifts back toward the prior"

    #: `rows` is discounted too, so a posterior nobody feeds falls back below the
    #: threshold and the shared prior answers again: thirty outcomes from a month ago
    #: are not thirty outcomes about today.
    for _ in range(12):
        counts = receptivity.discount(counts)
    assert counts[receptivity.KIND_INITIATED]["rows"] < receptivity.PER_PERSON_ROWS


def test_the_NIGHTLY_DISCOUNTS_FIRST_AND_FOLDS_SECOND(store):
    """**THE ORDER IS THE OPPOSITE OF THE OBVIOUS ONE.** The day's own outcomes count
    at full weight; folding before discounting would shrink them on the night they
    arrived. Driven through the faculty's own entry point.
    """
    enrol(store)
    drive(store, verdict_attentive=False, n=10)
    first = receptivity.nightly(store, None, "2026-10-05")
    assert first["discounted"] == 0, "nothing to discount on the first night"
    assert first["folded"] == 10
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_INITIATED]["losses"] == pytest.approx(10.0), \
        "tonight's rows are NOT discounted tonight"

    drive(store, verdict_attentive=False, n=10)
    second = receptivity.nightly(store, None, "2026-10-06")
    assert second["discounted"] == 1 and second["folded"] == 10
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_INITIATED]["losses"] == pytest.approx(
        10.0 * receptivity.NIGHTLY_DISCOUNT + 10.0)


def test_the_nightly_outcome_is_JSON_SERIALISABLE(store):
    """`Faculty.run`'s whole contract: the return crosses a process boundary and
    lands in the `jobs` row's detail and in `/health.nightly`, so no objects, no
    datetimes, no sets."""
    import json

    enrol(store)
    drive(store, verdict_attentive=True, n=2)
    out = receptivity.nightly(store, None, "2026-10-05")
    assert json.loads(json.dumps(out)) == out


# ---------------------------------------------------- the faculty's wiring


def test_THE_FACULTY_IS_ACTUALLY_REGISTERED_by_assemble(store):
    """**BOTH HALVES OR IT IS NOT A REGISTRATION.** `faculties.assemble` calls
    `register_faculties` by `getattr` and records "no register_faculties()" in
    `skipped()` for a module that spells it any other way -- it does not raise. A
    singular hook name, or a module missing from `ENGINE_MODULES`, is a faculty that
    silently never runs, which is the unwired-entry-point shape this phase has found
    seven times.
    """
    assert "receptivity" in faculties.ENGINE_MODULES
    assert faculties.ORDER["receptivity"] == 97
    registry = {f.name: f for f in faculties.assemble()}
    assert "receptivity" not in faculties.skipped()
    got = registry["receptivity"]
    assert got.run is receptivity.nightly
    assert got.order == 97 and got.tier == "a" and got.deps == ()
    #: Beside `rhythm_fold`, the other deterministic fold, and after `people` (50),
    #: which is what mints the records this writes into.
    assert faculties.ORDER["people"] < got.order < faculties.ORDER["rhythm_fold"]


# ---------------------------------------------------------- what the gate draws


def test_THE_GATES_WELCOME_DRAW_READS_THIS_PERSONS_INITIATED_POSTERIOR(store):
    """**REPRODUCES COMMIT 1's STATE:** `_welcome_params` was `del who, rung; return
    PRIOR_ALPHA, PRIOR_BETA`, so every person read the shared prior for ever and the
    draw could not learn anything. Reverse-apply it and this goes red.

    With `rng=None` the draw is the MEAN rather than a sample, which is why this can
    assert a number: a seeded `Random` is a fixture of the whole call sequence.
    """
    enrol(store)
    drive(store, verdict_attentive=False, n=receptivity.PER_PERSON_ROWS)
    receptivity.fold(store, now=BASE_WALL)
    m, _answerer, _hub, _relay = build(store, clock=lambda: 1000.0)
    gate = moment_mod.Gate(store, m, clock=lambda: 1000.0, wall=lambda: BASE_WALL)
    alpha, beta = gate._welcome_params("id:Ryan", rows.RUNG_COMPOSED)
    assert (alpha, beta) == (receptivity.PRIOR_ALPHA,
                             receptivity.PRIOR_BETA
                             + float(receptivity.PER_PERSON_ROWS))
    assert gate._welcome_for("id:Ryan", rows.RUNG_COMPOSED, "ep1") == pytest.approx(
        alpha / (alpha + beta))
    #: A stranger, and the untargeted want, sit on the shared prior.
    for who in ("anon:ffff", None):
        assert gate._welcome_params(who, rows.RUNG_COMPOSED) == (
            receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA)


def test_the_gate_reads_INITIATED_and_NEVER_the_answered_posterior(store):
    """The one inference design 3.4 refuses: a person who answers the robot warmly
    must not teach it to interrupt him. The discriminating fixture is a person whose
    two posteriors DISAGREE -- thirty warm answers and nothing initiated.
    """
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    for _ in range(receptivity.PER_PERSON_ROWS):
        now[0] += rows.ACT_COOLDOWN_S + 1.0
        assert answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
        now[0] += rows.OUTCOME_WINDOW_S + 1.0
        assert len(answerer.score(attentive={"id:Ryan": True})) == 1
    receptivity.fold(store, now=BASE_WALL)
    answered = receptivity.posterior(store, "id:Ryan", receptivity.KIND_ANSWERED)
    assert answered == (receptivity.PRIOR_ALPHA
                        + float(receptivity.PER_PERSON_ROWS),
                        receptivity.PRIOR_BETA)
    gate = moment_mod.Gate(store, m, clock=lambda: now[0], wall=lambda: BASE_WALL)
    assert gate._welcome_params("id:Ryan", rows.RUNG_COMPOSED) == (
        receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA), \
        "thirty warm ANSWERS must not make the robot bolder about INITIATING"


# ------------------------------------------------- what the answerer reads


def test_a_LOW_ANSWERED_POSTERIOR_MAKES_THE_ANSWER_PLAINER_AND_NEVER_REFUSES_IT(store):
    """design section 4: the robot is reciprocal from day one. What the posterior
    buys is the SIZE of the answer -- rung 1 falling back to the bare glance of rung 0
    -- never a refusal. A refusal would also starve the posterior that produced it: a
    person never answered writes no outcome rows, so the counts would freeze at the
    reading that caused the silence.
    """
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    #: Thirty answers, every one of which the person walked away from.
    for _ in range(receptivity.PER_PERSON_ROWS):
        now[0] += rows.ACT_COOLDOWN_S + 1.0
        assert answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
        now[0] += rows.OUTCOME_WINDOW_S + 1.0
        assert len(answerer.score(attentive={"id:Ryan": False})) == 1
    receptivity.fold(store, now=BASE_WALL)
    welcome = receptivity.mean(store, "id:Ryan", rows.POSTERIOR_ANSWERED)
    assert welcome < rows.WELCOME_PLAIN_BELOW, welcome

    now[0] += rows.ACT_COOLDOWN_S + 1.0
    before = answerer.plainer
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    assert row is not None, "an answer is never refused"
    assert row["rung"] == rows.RUNG_GLANCE, "rung 1 became rung 0"
    assert answerer.plainer == before + 1
    assert answerer.describe()["plainer"] == answerer.plainer


def test_the_demotion_is_SKIPPED_where_rung_0_would_be_INVISIBLE(store):
    """`rung_for` declines a glance at somebody the head is already following,
    because the person cannot see it. Demoting into that case would turn a plainer
    answer into NO answer, which is the refusal the rule exists not to make.
    """
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    counts = receptivity.empty()
    for _ in range(receptivity.PER_PERSON_ROWS):
        receptivity.update(counts[receptivity.KIND_ANSWERED],
                           verdict=receptivity.NEGATIVE, context="rung1")
    assert receptivity.write_counts(store, "id:Ryan", counts) is True
    m._policy_kind = "follow"
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    assert row is not None and row["rung"] == rows.RUNG_EMOTION
    assert answerer.plainer == 0


def test_at_the_SHARED_PRIOR_the_answer_is_unchanged(store):
    """Which is what makes this safe to land on an armed robot, and why a stranger is
    answered fully: the prior's mean is 0.5, well above the threshold."""
    enrol(store)
    assert receptivity.PRIOR_ALPHA / (receptivity.PRIOR_ALPHA
                                      + receptivity.PRIOR_BETA) \
        > rows.WELCOME_PLAIN_BELOW
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    row = answerer.answer(opening(rows.OPENING_ATTENTIVE), episode_s=3.0)
    assert row["rung"] == rows.RUNG_EMOTION and answerer.plainer == 0


def test_the_plain_threshold_takes_a_SETTLED_PATTERN_not_a_bad_evening(store):
    """0.40 is a two-thirds majority of negatives over the threshold's own 30 rows:
    10 wins/20 losses reads 0.368 and fires, 12/18 reads 0.421 and does not. Pinned,
    because a threshold nothing asserts is a number somebody will round."""
    def mean_for(wins: float, losses: float) -> float:
        return ((receptivity.PRIOR_ALPHA + wins)
                / (receptivity.PRIOR_ALPHA + wins + receptivity.PRIOR_BETA + losses))

    assert mean_for(10.0, 20.0) == pytest.approx(0.3684, abs=5e-4)
    assert mean_for(12.0, 18.0) == pytest.approx(0.4211, abs=5e-4)
    assert mean_for(10.0, 20.0) < rows.WELCOME_PLAIN_BELOW <= mean_for(12.0, 18.0)
    assert mean_for(15.0, 15.0) > rows.WELCOME_PLAIN_BELOW, "a 50/50 person is not plain"


# -------------------------------------------------------- the tick's own call


def test_THE_TICK_SCORES_AT_ALL_and_after_the_acts(store):
    """**REPRODUCES THE DEFECT THAT FED BOTH POSTERIORS NOTHING.** `Bid.score` had NO
    production caller anywhere in `brain/`: the acts went onto `_pending` and the
    window closed on a list nobody read, so `social.outcome` had never been written
    outside the tests however long the robot ran. Found only while wiring the
    posterior that reads those rows.

    AND AFTER THE ACTS, so an act performed this tick is never scored in the same
    tick it was made: its window has not closed, and scoring it then would read the
    level at the instant of the act, which is the EDGE this design deliberately does
    not score (plan C2's mutant).
    """
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    task = moment_mod.MomentTask(store, m, answerer=answerer,
                                 clock=lambda: now[0])
    store.set("state", rows.SCENE_STATE, {"json": {
        "people": [{"who": "id:Ryan", "attentive": True}],
        "conversation": {"speaking": False}}}, writer="test")
    #: An opening the answer path will take on the next tick.
    store.append("ledger", {"source": rows.SOURCE,
                            "json": opening(rows.OPENING_ATTENTIVE)},
                 writer="test")
    task.tick()
    assert task.answered == 1
    assert task.scored == 0, "the window has not closed; the edge is not the level"

    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    task.tick()
    assert task.scored == 1
    assert task.describe()["scored"] == 1
    found = store.query("ledger", where={"source": rows.SOURCE,
                                         "event": rows.OUTCOME}, order="id asc")
    assert len(found) == 1
    assert found[0]["json"]["verdict"] == rows.OUTCOME_POSITIVE


def test_a_person_the_scene_does_not_carry_reads_NEUTRAL_and_not_a_loss(store):
    """Reading "gone" as "did not like it" would teach the robot that answering
    drives people away -- the same reason `verdict_for(None)` is neutral."""
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    task = moment_mod.MomentTask(store, m, answerer=answerer, clock=lambda: now[0])
    store.set("state", rows.SCENE_STATE, {"json": {
        "people": [{"who": "id:Ryan", "attentive": True}],
        "conversation": {"speaking": False}}}, writer="test")
    store.append("ledger", {"source": rows.SOURCE,
                            "json": opening(rows.OPENING_ATTENTIVE)},
                 writer="test")
    task.tick()
    #: The person leaves: the scene no longer carries them at all.
    store.set("state", rows.SCENE_STATE, {"json": {
        "people": [], "conversation": {"speaking": False}}}, writer="test")
    now[0] += rows.OUTCOME_WINDOW_S + 1.0
    task.tick()
    found = store.query("ledger", where={"source": rows.SOURCE,
                                         "event": rows.OUTCOME}, order="id asc")
    assert len(found) == 1
    assert found[0]["json"]["verdict"] == rows.OUTCOME_NEUTRAL
    receptivity.fold(store, now=BASE_WALL)
    assert receptivity._counts_for(store, "id:Ryan") == {}


# ----------------------------------------------- the wipe, and the clock


def test_THE_WIPE_THAT_TAKES_A_PERSON_TAKES_WHAT_THE_ROBOT_LEARNED(store):
    """A record of how somebody receives the robot is as much theirs as their name,
    which is why the counts live at `mind.people.people.<key>.receptivity` and not in
    a row of this module's own. `forget` pops the whole record, so they go with it --
    and nothing is kept afterwards either, because `write_counts` refuses to mint.
    """
    enrol(store)
    drive(store, verdict_attentive=False, n=5)
    receptivity.fold(store, now=BASE_WALL)
    assert receptivity._counts_for(store, "id:Ryan")[
        receptivity.KIND_INITIATED]["rows"] == 5

    assert people.forget(store, "Ryan") is True
    state = people.load(store)
    assert "ryan" not in (state.get("people") or {})
    assert "ryan" in (state.get("forgotten") or [])
    assert receptivity._counts_for(store, "id:Ryan") == {}
    assert receptivity.posterior(store, "id:Ryan", receptivity.KIND_INITIATED) == (
        receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA)

    #: And a later night cannot put them back: the tombstone is enforced by the
    #: record's absence, which is the one refusal rather than a second rule.
    drive(store, verdict_attentive=False, n=5)
    out = receptivity.fold(store, now=BASE_WALL)
    assert out["written"] == 0
    assert receptivity._counts_for(store, "id:Ryan") == {}


def test_NOTHING_HERE_READS_A_STAMP_AGAINST_A_WINDOW(store):
    """The brief asks for the discount under the clock shift, and the honest answer is
    that the module is clock-insulated BY CONSTRUCTION: the discount is a multiply per
    night, not a half-life against a stamp, and the fold's cursor is a ROW ID. So the
    same rows fold to the same counts with the wall 400 days on, which is what
    `make test-clock` would otherwise have to discover (and could not, since there is
    no literal stamp in the module to walk past).

    This is the test that would go red if somebody later gave the discount a
    half-life or the fold a `ts` window -- 139.3's clock-domain crossing, which is
    exactly the shape that is green offline and absent in the field.
    """
    import pathlib
    import re

    source = pathlib.Path(receptivity.__file__).read_text()
    assert "time.monotonic" not in source
    #: `time.time()` appears once, in `nightly`, and only to stamp the cursor row.
    assert len(re.findall(r"time\.time\(\)", source)) == 1

    enrol(store)
    drive(store, verdict_attentive=False, n=5)
    far = BASE_WALL + 400.0 * 86400.0
    out = receptivity.fold(store, now=far)
    assert out["folded"] == 5
    counts = receptivity._counts_for(store, "id:Ryan")
    assert counts[receptivity.KIND_INITIATED]["losses"] == 5.0
    assert receptivity.discount({"initiated": {"wins": 0.0, "losses": 10.0,
                                               "rows": 10, "cells": {}},
                                 "answered": {"wins": 0.0, "losses": 0.0,
                                              "rows": 0, "cells": {}}}
                                )["initiated"]["losses"] == pytest.approx(9.0)


def test_THE_FOLD_READS_OUTCOMES_AND_NOT_ACTS_OR_INITIATE_ROWS(store):
    """The brief names `social.act` and `social.initiate` too; this reads neither, and
    the reason is what they carry. An ACT row says the robot did something and holds
    no verdict, so folding it would count the robot's own activity as evidence about
    the person -- `update`'s reason for ignoring a neutral, one row type up. A
    `social.initiate` row says the GATE WAS ASKED and what it decided; a refusal is
    the robot's decision, not the person's response, and learning from it would be a
    posterior that confirms itself.
    """
    enrol(store)
    now = [1000.0]
    m, answerer, _hub, _relay = build(store, clock=lambda: now[0])
    m.tick(present=["id:Ryan"])
    answerer.initiate(rung=rows.RUNG_COMPOSED, who="id:Ryan", why="test")
    acts = store.query("ledger", where={"source": rows.SOURCE,
                                        "event": rows.ACT}, order="id asc")
    assert len(acts) == 1, "the act row exists"
    store.append("ledger", {"source": rows.SOURCE, "json": moment_mod.initiate_row(
        ts="2026-10-05T14:00:00.000Z", occasion="opening", opening=None,
        who="id:Ryan", skipped_answered=0, drained={"curiosity": 1}, decided=0,
        refused={"cost": 1}, held=0, drained_total={"curiosity": 1})},
                 writer="test")
    out = receptivity.fold(store, now=BASE_WALL)
    assert out["folded"] == 0, "an act with no verdict is not evidence"
    #: **AND `unknown_kind` IS 0, WHICH IS THE DISCRIMINATING ASSERTION.** A fold
    #: that dropped the `event` filter and scanned the whole `social` source would
    #: also report `folded: 0` -- it would meet these two rows, find no `posterior`
    #: on either and count them as unknown kinds. Only the pair tells a reader that
    #: queries the outcomes from one that reads everything and discards it.
    assert out["unknown_kind"] == 0, "the fold queried the outcomes, not the source"
    assert receptivity._counts_for(store, "id:Ryan") == {}
