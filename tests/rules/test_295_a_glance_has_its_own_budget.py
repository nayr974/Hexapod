"""295 step 1: arm-ness is a field the WRITER sets, not a key's spelling.

Results 289's 6.1 part found the defect this file closes. `residents.is_arm`
was `body.startswith(ARM_PREFIXES)` over a key built by `curiosity_key`, which
slugifies through `common.slug` -- and `slug` joins his words on HYPHENS. So a
question of Ryan's whose first word is a faculty name supplies the hyphen
itself (`loom weaving` -> `curiosity.loom-weaving`) and has read as that
faculty's arm ever since the prefixes were introduced: in the reflective
budget, in the console's census bucket, and in `live_arms` against the
faculty's own cap. **A question of his is never an arm.**

Brief 295 step 1: every writer puts a `kind` on the row it writes, `is_arm`
and every AST-found caller read that field, and the prefix tuple survives only
as a DATED FALLBACK for rows written before the field existed. 289's three
collision cases are pinned here.

**THERE IS NO DATE LITERAL IN THIS FILE, AND THE FALLBACK IS NOT A DATE.** An
old row is identified by what it LACKS -- no `kind` key -- and never by being
older than a calendar date, so no clock the suite is shifted to can reach any
decision here. `test_the_fallback_is_structural_and_no_clock_can_move_it`
drives the point directly, and `NOW` below is a plain epoch number.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import Any

import pytest
from brain.console import domain_views
from brain.store import Store
from mind.common import iso

from mind import curiosity as curiosity_mod
from mind import loom, preoccupation, residents, reverie

REPO_ROOT = Path(__file__).resolve().parents[2]

#: A plain epoch, chosen by this file. Nothing below reads a wall clock.
NOW = 1_700_000_000.0
#: Longer than the clock gate's furthest offset (400 days), used to show the
#: fallback is invariant under the clock rather than dated by one.
FAR = 400.0 * 86400.0 * 3


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: this box must never hold a file by that name.
    with Store.open(tmp_path / "test-295.db") as handle:
        yield handle


def payload(store, key) -> dict[str, Any]:
    got = store.get("state", key)
    assert got is not None, key
    return dict(got["json"])


def status_of(store, key):
    got = store.get("state", key)
    return None if got is None else got["json"].get("status")


def open_keys(store):
    return [k for k, r in residents.read_curiosities(store)
            if r.get("status") not in ("archived", "abandoned", "resolved")]


def seed_row(store, key, **body):
    """A row written round the writers, for the FALLBACK population only."""
    store.set("state", key, {"json": body}, writer="test")


# ----------------------------------------------- the writers, called as such


def moments(store, n=3, *, text="the kettle boiled twice before he came back",
            source="felt_unnamed", at=NOW):
    return [residents.admit_moment(store, f"{text} ({i})", now=at - 60 * (n - i),
                                   source=source)
            for i in range(n)]


def write_loom_arm(store, *, at=NOW) -> str:
    """`loom.apply` -- the real pass, grounded on real beats."""
    ids = [f"m{i}" for i in moments(store, 3, at=at)]
    pass_ = loom.prepare(store, at)
    assert pass_ is not None
    out = loom.apply(store, at, {"realization": "he waits for the kettle",
                                 "beat_ids": ids, "watch_terms": ["kettle"]}, pass_)
    assert out["armed"], out
    return str(out["armed"])


def write_reverie_arm(store, *, at=NOW) -> str:
    """The same mechanism with reverie's `Spec`, which is how reverie arms."""
    ids = [f"m{i}" for i in moments(store, 3, at=at)]
    pass_ = reverie.prepare(store, at, reverie.REVERIE)
    assert pass_ is not None
    out = loom.apply(store, at, {"realization": "the quiet had a shape",
                                 "beat_ids": ids, "watch_terms": ["kettle"]}, pass_)
    assert out["armed"], out
    return str(out["armed"])


def write_preoccupation_arm(store, *, at=NOW) -> str:
    """`preoccupation.apply` -- the concern and its arm in one call."""
    ids = [f"m{i}" for i in moments(store, 3, text="the deadline is still open", at=at)]
    out = preoccupation.apply(store, at, {"concern": "the deadline is still unsettled",
                                          "beat_ids": ids, "watch_terms": ["deadline"]},
                              preoccupation.prepare(store, at))
    assert out["armed"], out
    return str(out["armed"])


def write_glance(store, why, subject, *, at=NOW) -> str:
    """`brain.social.moment.Moment._note_view`, the glance's one arm site.

    The fixture is BUILT BY CALLING THE WRITER: `_note_view` spells
    `view.<why>.<subject>` and chooses the kind off `residents.VIEW_KINDS`,
    so a test that typed either would be pinning its own spelling.
    """
    from brain.social import moment as moment_mod

    made = moment_mod.Moment.__new__(moment_mod.Moment)
    made._store = store              # noqa: SLF001
    made._view_noted = None          # noqa: SLF001
    made._wall = lambda: at          # noqa: SLF001
    made.curiosities_noted = 0
    before = set(open_keys(store))
    made._note_view(why=why, subject=subject)   # noqa: SLF001
    new = set(open_keys(store)) - before
    assert len(new) == 1, f"the writer wrote {len(new)} rows, not one"
    return new.pop()


def write_question(store, question, *, salience=0.5, at=NOW) -> str:
    """`mind.curiosity.add` -- the live path's writer for what he asks."""
    out = curiosity_mod.add(store, question, salience=salience, ephemeral=False, now=at)
    assert out["action"] == "added", out
    return str(out["key"])


#: Every writer, by the kind it must produce. The glance pair is reached
#: through `_note_view`'s own `why` values, which is the only place those two
#: words are spelled in production.
WRITERS = {
    "loom": write_loom_arm,
    "reverie": write_reverie_arm,
    "preoccupation": write_preoccupation_arm,
    "view.object": lambda s, **k: write_glance(s, "object", "lamp_base", **k),
    "view.activity": lambda s, **k: write_glance(s, "activity", "cooking", **k),
    "question": lambda s, **k: write_question(s, "where did the blue mug go", **k),
}


# --------------------------------------------------- 289's three collisions


#: **THE THREE COLLISION CASES, VERBATIM FROM RESULTS 289 s6.1.** Each is a
#: question of Ryan's whose first word is a faculty name, and each slugs onto
#: that faculty's arm prefix.
COLLISIONS = [
    ("loom weaving", "curiosity.loom-weaving"),
    ("reverie music", "curiosity.reverie-music"),
    ("preoccupation again", "curiosity.preoccupation-again"),
]


@pytest.mark.parametrize("question,key", COLLISIONS, ids=[c[0] for c in COLLISIONS])
def test_a_collision_case_is_a_question_on_its_own_row(store, question, key):
    """**RED ON THE PRE-FIX CODE.** The narrowest statement of 295 step 1.

    The key still collides -- that is a fact about `slug` and 295 does not
    change it -- and the row says `question` anyway, which is the whole move.
    """
    written = write_question(store, question)
    assert written == key, "the writer's own key still carries the prefix"
    row = payload(store, written)
    assert row[residents.KIND_FIELD] == residents.KIND_QUESTION
    assert residents.curiosity_kind(row) == (residents.KIND_QUESTION,
                                             residents.KIND_FROM_FIELD)
    assert residents.is_arm(written, row) is False, "a question of his is never an arm"


def test_the_three_collisions_stay_durable_under_a_faculty_cap(store):
    """**RED ON THE PRE-FIX CODE**, and it is the behaviour the brief names.

    `REFLECTIVE_CAP` is 10 and the three faculties fill 9 of it (results 289
    s6.1). Put the three collisions in beside a full reflective budget and,
    before 295, they were reflective rows competing for the one spare slot --
    three into one, so two of his questions were abandoned by a budget that
    is not theirs. After it they are durable, where `ACTIVE_CAP` is 8 and
    three is three, so all three live and no faculty arm moves either.
    """
    his = [write_question(store, q, salience=0.10) for q, _k in COLLISIONS]

    faculty = []
    for prefix, n in (("loom-", loom.ARM_CAP), ("reverie-", reverie.ARM_CAP),
                      ("preoccupation-", preoccupation.MAX_ALIVE)):
        for i in range(n):
            key = f"{residents.CURIOSITY_PREFIX}{prefix}{i}"
            #: Seeded with the kind its own writer sets, so this budget is
            #: full of real arms and not of fallback rows.
            seed_row(store, key, question=f"{prefix}{i}", salience=0.90,
                     status="open", ephemeral=False, last_decay_ts=NOW,
                     last_touched_ts=NOW, **{residents.KIND_FIELD: prefix.rstrip("-")})
            faculty.append(key)
    assert len(faculty) == residents.REFLECTIVE_CAP - 1

    residents.decay_curiosities(store, NOW + 1.0)

    assert [k for k, _q in zip(his, COLLISIONS, strict=True)
            if status_of(store, k) != "open"] == [], "his questions are not arms"
    assert [k for k in faculty if status_of(store, k) != "open"] == []
    assert sorted(open_keys(store)) == sorted([*his, *faculty])


def test_a_dropped_collision_is_recorded_as_a_durable_drop(store):
    """`drop_curiosity`'s ledger `budget` field reads the row now too.

    **RED ON THE PRE-FIX CODE**, where `curiosity.loom-weaving` overflowing
    the durable budget would have been written down as `reflective`.
    """
    #: BRIEF 568: the durable class has no cap, so the collision is dropped
    #: by the staleness rule (30 days untouched) rather than by an overflow;
    #: the subject -- the `budget` field read off the row -- is unchanged.
    weakest = write_question(store, "loom weaving", salience=0.10)

    residents.decay_curiosities(store, NOW + residents.DURABLE_ABANDON_S + 1.0)

    assert status_of(store, weakest) == "archived", "the stale durable row goes"
    drops = [r["json"] for r in store.query("ledger", where={"source": residents.MEMORY_SOURCE})
             if r["json"].get("event") == "curiosity.drop"]
    assert len(drops) == 1, drops
    assert drops[0]["budget"] == "durable"
    assert drops[0]["kind"] == "durable untouched 30 d"
    assert "key" not in drops[0] and "weaving" not in str(drops[0])


# ------------------------------------------------- the field, at every writer


@pytest.mark.parametrize("kind", sorted(WRITERS))
def test_every_writer_puts_its_kind_on_the_row(store, kind):
    """**RED ON THE PRE-FIX CODE** on all six. The reader's fixture is built
    by CALLING each writer, so what is asserted is the value production
    writes and not this file's idea of it."""
    key = WRITERS[kind](store)
    row = payload(store, key)
    assert row[residents.KIND_FIELD] == kind
    assert residents.curiosity_kind(row) == (kind, residents.KIND_FROM_FIELD)
    assert residents.is_arm(key, row) is (kind in residents.ARM_KINDS)


def test_the_two_brain_writers_of_his_questions_say_question(store):
    """The other two fresh-payload writers of a `curiosity.<slug>` row.

    `brain.tools.memory`'s `note_curiosity` tool and
    `brain.mind_loop.route_effects.note_curiosity` both BUILD A FRESH PAYLOAD
    (task 258's `CURIOSITY_CARRIED` exists because of it), so a kind another
    writer had set would be dropped by either of them. Both write the field
    themselves, and both write a question.
    """
    from brain.mind_loop import route_effects

    route_effects.note_curiosity(store, "loom weaving", topic=None, why="", now=NOW)
    row = payload(store, "curiosity.loom-weaving")
    assert row[residents.KIND_FIELD] == residents.KIND_QUESTION
    assert residents.is_arm("curiosity.loom-weaving", row) is False

    from brain.tools import memory as memory_mod

    assert memory_mod.KIND_QUESTION == residents.KIND_QUESTION
    assert memory_mod.KIND_FIELD == residents.KIND_FIELD
    src = inspect.getsource(memory_mod)
    assert "KIND_FIELD: KIND_QUESTION" in src, (
        "the tool's own curiosity payload sets the field")


def test_arm_curiosity_has_no_default_kind():
    """A default would be an arm class nobody chose. `kind` is required and
    keyword-only, like every other field of the arm's contract."""
    sig = inspect.signature(residents.arm_curiosity)
    param = sig.parameters["kind"]
    assert param.default is inspect.Parameter.empty
    assert param.kind is inspect.Parameter.KEYWORD_ONLY


def test_the_faculty_specs_name_their_own_kinds():
    """The loom and reverie arm sites pass `spec.name`, so the Spec's name IS
    the arm kind and there is no second table. Asserted, not hoped for."""
    assert loom.LOOM.name == residents.KIND_LOOM
    assert reverie.REVERIE.name == residents.KIND_REVERIE
    for spec in (loom.LOOM, reverie.REVERIE):
        assert spec.name in residents.CURIOSITY_KINDS, spec.name
    assert residents.KIND_PREOCCUPATION in residents.CURIOSITY_KINDS
    assert set(residents.VIEW_KINDS.values()) <= set(residents.ARM_KINDS)
    assert residents.KIND_QUESTION not in residents.ARM_KINDS


# ------------------------------------------- three states, because there are


def test_the_kind_has_three_states_and_absent_is_not_wrong():
    """A row whose `kind` is ABSENT is not a row whose `kind` is wrong, and
    neither is one the reader could not parse (results 292 s8.3's lesson).

    All three fall back to the prefix, so the reading is never worse than it
    was before 295; what differs is that the pass row can tell them apart.
    """
    assert residents.curiosity_kind({}) == (None, residents.KIND_ABSENT)
    assert residents.curiosity_kind(None) == (None, residents.KIND_ABSENT)
    assert residents.curiosity_kind({"question": "x"}) == (None, residents.KIND_ABSENT)

    for bad in ("", "glance", "LOOM", "view", 1, True, None, ["loom"]):
        assert residents.curiosity_kind({residents.KIND_FIELD: bad}) == (
            None, residents.KIND_UNREADABLE), bad

    for kind in residents.CURIOSITY_KINDS:
        assert residents.curiosity_kind({residents.KIND_FIELD: kind}) == (
            kind, residents.KIND_FROM_FIELD)

    assert set(residents.KIND_SOURCES) == {
        residents.KIND_FROM_FIELD, residents.KIND_ABSENT, residents.KIND_UNREADABLE}


@pytest.mark.parametrize("key,armed", [
    ("curiosity.loom-abcd", True),
    ("curiosity.reverie-abcd", True),
    ("curiosity.preoccupation-abcd", True),
    ("curiosity.view.object.mouse", True),
    ("curiosity.view.activity.cooking", True),
    ("curiosity.view.weather.rain", True),
    ("curiosity.where-did-the-mug-go", False),
])
def test_the_fallback_is_structural_and_no_clock_can_move_it(key, armed):
    """**THE DATED FALLBACK IS DATED IN PROSE AND STRUCTURAL IN CODE.**

    A row written before 295 is identified by having no `kind` key -- never
    by being older than a calendar date, which would be a fuse that fires the
    first time `tools/pytest_clock_shift.py` walks the suite out to +400
    days. Nothing in `curiosity_kind` or `is_arm` reads a clock at all, so
    there is no `now` to pass; the assertion below is that the same key gives
    the same answer for an absent kind, an unreadable one, and a row this
    reader was handed as an explicit `None`.

    `view.weather.` is in the list on purpose: an unknown glance family keeps
    the pre-295 reading through the `view.` prefix, which is the point of a
    fallback that is no worse than what it replaces.
    """
    for row in (None, {}, {"salience": 0.5}, {residents.KIND_FIELD: "not-a-kind"}):
        assert residents.is_arm(key, row) is armed, (key, row)


def test_the_fallback_answers_for_a_row_written_before_the_field(store):
    """The population the fallback exists for, end to end through the decay.

    A pre-295 glance row and a pre-295 question row, neither carrying a
    `kind`, land in the budgets 289 put them in -- and the pass says so,
    counting them as `absent` rather than silently treating them as known.
    """
    glance = "curiosity.view.object.mouse"
    seed_row(store, glance, question="a mouse has appeared", salience=0.90,
             status="open", ephemeral=False, last_decay_ts=NOW, last_touched_ts=NOW)
    his = write_question(store, "where did the blue mug go", salience=0.80)

    residents.decay_curiosities(store, NOW + 1.0)

    assert residents.is_arm(glance, payload(store, glance)) is True
    assert residents.is_arm(his, payload(store, his)) is False
    row = _last_decay_row(store)
    assert row["kind_source"] == {residents.KIND_FROM_FIELD: 1,
                                  residents.KIND_ABSENT: 1,
                                  residents.KIND_UNREADABLE: 0}


def _last_decay_row(store) -> dict[str, Any]:
    rows = [r["json"] for r in store.query("ledger")
            if r["json"].get("event") == curiosity_mod.DECAY_EVENT]
    assert rows, "the pass writes one row"
    return rows[-1]


def test_the_pass_counts_the_three_states_and_they_sum_to_its_denominator(store):
    """**THE INSTRUMENT THAT RETIRES THE FALLBACK.** A later brief removes it
    when `absent` has reached and held zero on the live store -- a count, not
    a date. The three are asserted against `open_before`, so a state that
    stopped being counted could not hide as a smaller total.
    """
    write_glance(store, "object", "lamp_base")
    write_question(store, "where did the blue mug go")
    seed_row(store, "curiosity.loom-old", question="an old arm", salience=0.5,
             status="open", ephemeral=False, last_decay_ts=NOW, last_touched_ts=NOW)
    seed_row(store, "curiosity.reverie-odd", question="an odd arm", salience=0.5,
             status="open", ephemeral=False, last_decay_ts=NOW, last_touched_ts=NOW,
             **{residents.KIND_FIELD: "glance"})

    residents.decay_curiosities(store, NOW + 1.0)

    row = _last_decay_row(store)
    assert row["kind_source"] == {residents.KIND_FROM_FIELD: 2,
                                  residents.KIND_ABSENT: 1,
                                  residents.KIND_UNREADABLE: 1}
    assert sum(row["kind_source"].values()) == row["open_before"] == 4
    #: And never a key: the pass row carries counts and kinds only.
    assert "lamp" not in str(row) and "mug" not in str(row)


def test_a_decayed_row_keeps_the_kind_its_writer_gave_it(store):
    """The decay rewrites every open row every 300 s (`ARM_STAMP_FIELDS` says
    so). A read-modify-write that dropped the field would turn every live row
    into a fallback row one pass after the publish, which is the shape task
    258's `CURIOSITY_CARRIED` was written for.
    """
    keys = {kind: WRITERS[kind](store) for kind in sorted(WRITERS)}
    for step in (1.0, FAR):
        residents.decay_curiosities(store, NOW + step)
        for kind, key in keys.items():
            if status_of(store, key) in ("archived", "abandoned"):
                continue
            assert payload(store, key)[residents.KIND_FIELD] == kind, (kind, step)


# ------------------------------------------------------------- the console


def test_every_console_bucket_with_a_writer_carries_a_kind_in_the_vocabulary():
    """The bridge arm, now at the FIELD's grain (289's is at the prefix's).

    `domain_views.CURIOSITY_BUCKETS` is what Ryan reads and
    `residents.CURIOSITY_KINDS` is what the writers set. Every bucket with an
    arm site must name a kind from the vocabulary, or the console is showing
    a word no row carries. The two writer-less buckets carry kinds nothing
    sets -- which is exactly the claim their served `reason` makes -- and are
    asserted to be outside it.
    """
    by_writer: dict[bool, set[str]] = {True: set(), False: set()}
    for spec in domain_views.CURIOSITY_BUCKETS:
        by_writer[spec["faculty"] is not None].add(str(spec["kind"]))

    assert by_writer[True] == set(residents.CURIOSITY_KINDS)
    assert by_writer[False] & set(residents.CURIOSITY_KINDS) == set()
    #: One spec per kind: a duplicate would make `_spec_of`'s index silently
    #: drop a bucket.
    kinds = [str(s["kind"]) for s in domain_views.CURIOSITY_BUCKETS]
    assert len(kinds) == len(set(kinds)) == len(domain_views.CURIOSITY_SPEC_BY_KIND)


def test_the_census_buckets_a_collision_by_the_field_and_not_the_key(store):
    """**RED ON THE PRE-FIX CODE**, where `curiosity.loom-weaving` was
    counted in the loom bucket of the card Ryan reads."""
    write_question(store, "loom weaving")
    write_glance(store, "object", "lamp_base")
    write_glance(store, "activity", "cooking")

    out = domain_views.mind_curiosities(store, now=NOW + 1.0)
    n = {b["bucket"]: b["n"] for b in out["buckets"]}
    assert n["plain"] == 1, "his question is his question"
    assert n["loom"] == 0
    assert (n["view.object"], n["view.activity"]) == (1, 1)


def test_the_items_card_shows_the_kind_off_the_field(store):
    """`curiosity_items` shows the kind 284 gave it, now from the same field
    the budget reads: one value, two readers, no second speller."""
    write_question(store, "loom weaving")
    write_glance(store, "object", "lamp_base")

    items = domain_views.curiosity_items(store, now=NOW + 1.0)["items"]
    by_slug = {it["slug"]: it for it in items}
    assert by_slug["loom-weaving"]["kind"] == residents.KIND_QUESTION
    assert by_slug["loom-weaving"]["bucket"] == "plain"
    assert by_slug["view.object.lamp-base"]["kind"] == "view.object"
    assert by_slug["view.object.lamp-base"]["bucket"] == "view.object"


def test_the_console_falls_back_to_the_prefix_for_a_row_with_no_kind(store):
    """A pre-295 row still buckets the way 284 bucketed it. The console's
    fallback is its own prefix table, the mind's is `ARM_PREFIXES`, and both
    are dated; the arm above holds them equal through the vocabulary.
    """
    seed_row(store, "curiosity.view.object.mouse", question="a mouse", salience=0.5,
             status="open", ephemeral=False, last_touched_ts=NOW)
    seed_row(store, "curiosity.loom-weaving", question="loom weaving", salience=0.5,
             status="open", ephemeral=False, last_touched_ts=NOW)

    out = domain_views.mind_curiosities(store, now=NOW + 1.0)
    n = {b["bucket"]: b["n"] for b in out["buckets"]}
    assert n["view.object"] == 1
    assert n["loom"] == 1, "with no field the key is all there is, as before 295"
    assert n["plain"] == 0


# ------------------------------------- step 2: a glance has its own budget


#: **THE NUMBER THE CAP IS SIZED AGAINST, AND THE NUMBER IT IS NOT.**
#: gx10-1 took the per-budget census at 289's publish on brain child
#: `3711371`, twice, 313 s apart, both samples identical below the stamp
#: (results 289 s10; raw in `bench/297/gx10-1/census289-sample1.txt` and
#: `-sample2.txt`). The one row that sizes this cap is
#:
#:     reflective | view.object. | 1
#:
#: and `view.activity.` is ABSENT from that table -- 0 open rows, where 284
#: counted 7. Brief 289's own text PREDICTED 32 as the live load, from 284's
#: count of 32 `curiosity.view.*` rows; the census found all 32 of them and
#: then found that 26 are archived, 5 resolved and 1 open. A budget counts
#: what is open, so 32 was a population and never a load.
MEASURED_OPEN_GLANCES = 1
PREDICTED_OPEN_GLANCES = 32
#: The whole glance population behind that 1, by status, as the census read
#: it. Asserted to sum to 284's 32 so the two readings are tied together here
#: rather than in prose.
CENSUS_GLANCE_ROWS = {"archived": 26, "resolved": 5, "open": 1}
SECONDS_IN_A_DAY = 86400.0


def test_the_glance_cap_is_sized_from_the_census_that_was_taken():
    """**THE MEASUREMENT SIZES IT, NOT THE PREDICTION** (brief 295 step 2,
    and the floor rule in CLAUDE.md: a floor comes from the question's
    measured distribution, never by analogy).

    Two numbers were available and they disagree by a factor of 32. The
    PREDICTED load was 32 open glances; the MEASURED load, taken twice 313 s
    apart on the brain child of 289's publish, is 1. The prediction counted a
    population and the budget counts what is open.

    The headroom above that 1 is derived rather than chosen: a glance can
    only be re-armed for a label once that label has been out of the room for
    `moment.VIEW_NEW_AFTER_S`, so a day of looking at one label produces the
    number of whole gaps that fit in a day PLUS ONE -- the first arm costs no
    gap. That is 9, and 8 is the fencepost this arm exists to refuse. It is
    recomputed from the live constant, so a change to `VIEW_NEW_AFTER_S` that
    left `GLANCE_CAP` behind is red here.
    """
    from brain.social.moment import VIEW_NEW_AFTER_S

    assert sum(CENSUS_GLANCE_ROWS.values()) == PREDICTED_OPEN_GLANCES, (
        "the predicted figure IS the whole population -- that is the error")
    assert CENSUS_GLANCE_ROWS["open"] == MEASURED_OPEN_GLANCES

    gaps = int(SECONDS_IN_A_DAY // VIEW_NEW_AFTER_S)
    assert gaps == 8, "8.168 whole gaps fit in a day at 10,578.2 s"
    assert residents.GLANCE_CAP == gaps + 1 == 9, (
        "the arms are the gaps PLUS ONE: the first arm costs no gap")

    assert residents.GLANCE_CAP > MEASURED_OPEN_GLANCES
    assert residents.GLANCE_CAP < PREDICTED_OPEN_GLANCES, (
        "a cap sized from the prediction would have been 32 or more and would "
        "have been an inert number nobody measured")


def test_the_glance_cap_is_inert_on_the_measured_population_and_says_so(store):
    """**AN INERT FLOOR ANNOUNCES ITSELF** (CLAUDE.md). At the measured load
    of 1 open glance this cap archives nothing at all, and that is the honest
    state of it on the day it lands: it exists so the glance family can never
    again be paid for by a faculty arm or by a question of his, not to trim a
    live backlog.

    The instrument that will say when it stops being inert is asserted in the
    same breath: `decay_curiosities` writes `open_by_budget` onto every
    `curiosity.decay` ledger row, so the pass at which the glance budget
    first bites is a read of that series and not a surprise.
    """
    write_glance(store, "object", "lamp_base")
    assert len(open_keys(store)) == MEASURED_OPEN_GLANCES

    residents.decay_curiosities(store, NOW + 1.0)

    assert len(open_keys(store)) == MEASURED_OPEN_GLANCES, "the cap bit"
    row_ = _last_decay_row(store)
    assert row_["over_cap"] == 0
    assert row_["open_by_budget"]["glance"] == MEASURED_OPEN_GLANCES
    assert row_["open_by_budget"] == {"ephemeral": 0, "glance": 1,
                                      "reflective": 0, "durable": 0}


def test_the_four_budgets_are_a_partition_and_the_caps_are_the_constants():
    """Four budgets, named once, each with its cap -- and `curiosity_budget`
    is total over them. A fifth budget, or a second spelling of one, is one
    red assertion here.
    """
    assert set(residents.BUDGET_NAMES) == {"ephemeral", "glance",
                                           "reflective", "durable"}
    #: BRIEF 568: the durable class is in the partition and has no cap.
    assert residents.BUDGET_CAPS == {
        residents.BUDGET_EPHEMERAL: residents.EPHEMERAL_CAP,
        residents.BUDGET_GLANCE: residents.GLANCE_CAP,
        residents.BUDGET_REFLECTIVE: residents.REFLECTIVE_CAP,
    }
    #: The two halves of the arm class partition it, both ways round, so
    #: `is_glance` can never be true of something `is_arm` is false of.
    assert set(residents.FACULTY_KINDS) | set(residents.GLANCE_KINDS) == set(
        residents.ARM_KINDS)
    assert set(residents.FACULTY_KINDS) & set(residents.GLANCE_KINDS) == set()
    assert set(residents.GLANCE_PREFIXES) <= set(residents.ARM_PREFIXES)
    assert set(residents.FACULTY_PREFIXES) | set(residents.GLANCE_PREFIXES) == set(
        residents.ARM_PREFIXES)


def test_every_writers_row_lands_in_exactly_one_budget(store):
    """The partition, driven through the WRITERS rather than over seeded
    rows: each of the six writers produces a row, every row is classified
    once, and the six fall where the design says they fall.
    """
    where = {}
    for kind, write in WRITERS.items():
        key = write(store)
        where[kind] = residents.curiosity_budget(key, payload(store, key))
    assert where == {
        "loom": "reflective", "reverie": "reflective",
        "preoccupation": "reflective",
        "view.object": "glance", "view.activity": "glance",
        "question": "durable",
    }
    #: And the pass agrees with the classifier, row for row.
    residents.decay_curiosities(store, NOW + 1.0)
    row_ = _last_decay_row(store)
    assert sum(row_["open_by_budget"].values()) == row_["open_after"]
    assert row_["open_by_budget"] == {"ephemeral": 0, "glance": 2,
                                      "reflective": 3, "durable": 1}


def test_a_glance_over_its_cap_evicts_a_glance_and_never_a_faculty_arm(store):
    """**THE RE-AIM 289's HEADROOM ARM POINTS AT.** Nine designed faculty
    arms, the three faculties' caps exactly, and two more glances than the
    glance budget holds -- the shape that before this landing cost the loom,
    the reverie and the preoccupation their places.

    The glances are given the highest salience in the store, so a budget that
    still ranked them against faculty arms would evict faculty arms. Two
    glances go and nothing else moves.
    """
    faculty = _nine_designed_arms(store)
    glances = [_glance_aged(store, f"thing-{i}", first_seen_at=NOW - 600.0 * (20 - i),
                            salience=0.95)
               for i in range(residents.GLANCE_CAP + 2)]

    residents.decay_curiosities(store, NOW + 1.0)

    assert [k for k in faculty if status_of(store, k) != "open"] == [], (
        "a faculty arm paid for a glance")
    gone = [k for k in glances if status_of(store, k) == "archived"]
    assert gone == glances[:2], "the two OLDEST glances, and only those"
    row_ = _last_decay_row(store)
    assert row_["open_by_budget"] == {"ephemeral": 0, "glance": residents.GLANCE_CAP,
                                      "reflective": len(faculty), "durable": 0}
    assert row_["archived"] == {"over_cap:glance": 2}


def test_the_oldest_glance_goes_and_its_salience_does_not_save_it(store):
    """**A GLANCE IS SHED BY AGE, NOT BY SALIENCE.** The other three budgets
    keep the most salient, which is right for a question or for a thought the
    robot keeps returning to; a glance is about novelty, so the one that has
    been open longest is the one that has most stopped being news.

    The fixture inverts the two orders: the OLDEST glance carries the HIGHEST
    salience of the ten. A budget that sorted on salience would keep it and
    shed the newest instead, so this arm distinguishes the two rules rather
    than agreeing with both.
    """
    keys = [_glance_aged(store, f"thing-{i}", first_seen_at=NOW - 600.0 * (20 - i),
                         salience=0.95 - 0.01 * i)
            for i in range(residents.GLANCE_CAP + 1)]
    ranks = [residents.curiosity_keep_rank("glance", payload(store, k), 0.95)
             for k in keys]
    assert ranks == sorted(ranks), "the fixture's ages must be strictly ordered"
    assert ranks[0] < ranks[-1]

    residents.decay_curiosities(store, NOW + 1.0)

    assert status_of(store, keys[0]) == "archived"
    assert [k for k in keys[1:] if status_of(store, k) != "open"] == []


def test_the_rank_never_reads_a_stamp_the_decay_pass_itself_bumps(store):
    """284's third finding, as an assertion on the rank. `updated_at` and
    `last_decay_ts` are written on every open row by every 300 s pass, so age
    read off either is the age of the pass. `first_seen` is the arm's own and
    `arm_curiosity` preserves it across re-arms.
    """
    key = write_glance(store, "object", "lamp_base", at=NOW - 10_000.0)
    before = residents.curiosity_keep_rank("glance", payload(store, key), 0.5)
    residents.decay_curiosities(store, NOW + 1.0)
    after = residents.curiosity_keep_rank("glance", payload(store, key), 0.5)
    assert after == before, "a decay pass moved the glance's age"
    #: And the pass DID touch the row, so the equality above is not vacuous.
    assert payload(store, key)["last_decay_ts"] == NOW + 1.0

    #: A row with no readable `first_seen` ranks oldest, so a gap is shed
    #: first and is visible, never protective.
    assert residents.curiosity_keep_rank("glance", {}, 0.99) == 0.0
    assert residents.curiosity_keep_rank("glance", None, 0.99) == 0.0
    assert residents.curiosity_keep_rank("durable", None, 0.99) == 0.99


def test_a_question_of_his_is_never_archived_for_a_glances_sake(store):
    """The brief's own words: `decay_curiosities` "archives the oldest glance
    past the cap and never a faculty arm or a question for a glance's sake."

    289's three collision cases are in the fixture, because a question whose
    slug collides with a faculty prefix is the one that used to be countable
    as something else, and the durable budget is left with one slot free so
    the arm cannot pass by the durable cap having spare room elsewhere.
    """
    his = [write_question(store, q) for q in
           ("loom weaving", "reverie about the garden", "preoccupation with time")]
    his += [write_question(store, f"where did the mug go {i}")
            for i in range(residents.ACTIVE_CAP - len(his) - 1)]
    assert len(his) == residents.ACTIVE_CAP - 1
    assert {residents.curiosity_budget(k, payload(store, k)) for k in his} == {"durable"}

    for i in range(residents.GLANCE_CAP + 3):
        _glance_aged(store, f"thing-{i}", first_seen_at=NOW - 600.0 * (20 - i),
                     salience=0.99)

    residents.decay_curiosities(store, NOW + 1.0)

    assert [k for k in his if status_of(store, k) != "open"] == []
    assert _last_decay_row(store)["archived"] == {"over_cap:glance": 3}


def test_the_reflective_budget_is_again_the_three_faculties_with_one_spare(store):
    """`REFLECTIVE_CAP` stays 10 and is again what it was designed to be when
    the reflective cap arrived ("26 arms went straight to archived"): loom 4
    + reverie 3 + preoccupation 2 in ten slots, one spare. 289 put every open
    glance into that spare slot; step 2 takes them out again without moving
    the number, which the brief requires.
    """
    designed = loom.ARM_CAP + reverie.ARM_CAP + preoccupation.MAX_ALIVE
    assert (loom.ARM_CAP, reverie.ARM_CAP, preoccupation.MAX_ALIVE) == (4, 3, 2)
    assert designed == 9
    assert residents.REFLECTIVE_CAP == 10
    assert residents.REFLECTIVE_CAP - designed == 1

    #: And no glance can be counted into it, by the field or by the fallback.
    for key, row_ in (
            (write_glance(store, "object", "lamp_base"), None),
            (write_glance(store, "activity", "cooking"), None),
    ):
        assert residents.curiosity_budget(key, payload(store, key)) == "glance"
        assert row_ is None
    assert residents.curiosity_budget("curiosity.view.object.old", {}) == "glance"


def test_a_pre_295_glance_row_falls_in_the_glance_budget_by_its_prefix(store):
    """The dated fallback answers the glance question too, so the 26 archived
    and 5 resolved `view.*` rows on the live store -- and the one open one,
    which predates the field -- do not need rewriting to be budgeted right.

    The fixture is a copy of what the WRITER produced with the `kind` key
    removed, so it is the real row shape and not an invented one.
    """
    written = write_glance(store, "object", "lamp_base")
    body = payload(store, written)
    body.pop(residents.KIND_FIELD)
    old = "curiosity.view.object.before-the-field"
    seed_row(store, old, **body)

    assert residents.curiosity_kind(payload(store, old))[1] == residents.KIND_ABSENT
    assert residents.is_glance(old, payload(store, old)) is True
    assert residents.is_arm(old, payload(store, old)) is True
    assert residents.curiosity_budget(old, payload(store, old)) == "glance"


def test_every_budget_overflow_folds_to_its_own_drop_kind():
    """`residents.drop_kind` folded the overflow sentence to a budget name
    off a hand-written tuple of three, so the fourth budget's drops fell
    through to `"other"` -- a cap nobody can see being reached, which is the
    fault task 190 exists for. It now reads `BUDGET_CAPS`.

    Driven over every budget there is, including the one that made it red,
    and over a name that is NOT a budget so the fold is seen to refuse.
    """
    for name, cap in residents.BUDGET_CAPS.items():
        assert residents.drop_kind(f"over the {name} budget ({cap})") == f"over_cap:{name}"
    assert residents.drop_kind("over the imaginary budget (3)") == "other"
    for why in residents.DROP_KINDS:
        assert residents.drop_kind(why) == why


def _nine_designed_arms(store) -> list[str]:
    """The three faculties at their own caps, built from the rows the three
    WRITERS produce: one real arm each, then copies of that row under the
    faculty's other keys. A hand-typed payload would be pinning this file's
    idea of an arm instead of the writers'.
    """
    out = []
    for kind, write, n in (("loom", write_loom_arm, loom.ARM_CAP),
                           ("reverie", write_reverie_arm, reverie.ARM_CAP),
                           ("preoccupation", write_preoccupation_arm,
                            preoccupation.MAX_ALIVE)):
        first = write(store)
        body = payload(store, first)
        assert body[residents.KIND_FIELD] == kind
        out.append(first)
        for i in range(n - 1):
            key = f"{residents.CURIOSITY_PREFIX}{kind}-copy-{i}"
            seed_row(store, key, **{**body, "salience": residents.ARM_SALIENCE,
                                    "last_decay_ts": NOW, "last_touched_ts": NOW})
            out.append(key)
    assert len(out) == loom.ARM_CAP + reverie.ARM_CAP + preoccupation.MAX_ALIVE
    assert {residents.curiosity_budget(k, payload(store, k)) for k in out} == {
        "reflective"}
    return out


def _glance_aged(store, subject, *, first_seen_at, salience) -> str:
    """A glance the WRITER wrote, aged by its own `first_seen` and given a
    salience. `last_decay_ts` is pinned at `NOW` for every row so the decay
    the pass applies is the same for all of them and the only thing that
    differs is the quantity under test.
    """
    key = write_glance(store, "object", subject, at=first_seen_at)
    body = payload(store, key)
    assert body["first_seen"] == iso(first_seen_at)
    seed_row(store, key, **{**body, "salience": salience,
                            "last_decay_ts": NOW, "last_touched_ts": NOW})
    return key


# ------------------------------------------------- the caller set, by AST


PRODUCTION_SRC = ("brain/src", "mind/src", "perception/src", "body/src")

#: The names that decide the arm class and, since step 2, the BUDGET a row
#: is counted against. A reader of any of them is a caller this brief had to
#: find. Step 2 adds four: the glance test and its fallback tuple, the one
#: owner of the budget question, and the rank the overflow sorts on -- the
#: four names a fifth budget or a second spelling of "which budget" would
#: have to touch.
WATCHED = frozenset({"is_arm", "ARM_PREFIXES", "curiosity_kind",
                     "is_glance", "GLANCE_PREFIXES", "curiosity_budget",
                     "curiosity_keep_rank"})


class _Walk(ast.NodeVisitor):
    """Every read of a watched name, with aliases resolved and every spelling
    this walk could NOT resolve kept separately.

    **A GREP WOULD MISS THREE SHAPES AND THE BRIEF NAMES THEM.** An aliased
    import (`from mind.residents import is_arm as _armed`) hides the name
    behind a local one; an attribute read (`residents.is_arm`) never matches
    a bare-name search; and a `getattr(residents, "is_arm")` hides it in a
    string. The first is resolved here by tracking `asname`, the second by
    matching `Attribute.attr`, and the third by matching a `getattr` whose
    second argument is a constant. Anything else that merely SPELLS a watched
    name as a string is recorded as UNRESOLVED and fails the census, because
    a caller list that cannot prove it is complete is a count with no
    denominator.
    """

    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.stack: list[str] = []
        self.alias: dict[str, str] = {}
        #: Local names bound to the OWNER's module in this file, so a
        #: `getattr` on one of them with a computed attribute can be flagged
        #: without flagging every `getattr` in the tree.
        self.owner_names: set[str] = {"residents"}
        self.found: dict[tuple[str, str, str], int] = {}
        self.unresolved: list[tuple[str, int, str]] = []
        self.exported: set[int] = set()
        #: THE DENOMINATOR FOR THE `getattr` CLAUSE: every other dynamic
        #: attribute read this walk looked at and ruled out. A zero
        #: unresolved list means nothing unless this number says how many
        #: calls it was taken from.
        self.dynamic = 0

    # -- scope ------------------------------------------------------------
    def _scoped(self, node: ast.AST, name: str) -> None:
        #: A DEFINITION of a watched name is recorded as `<def>`, so the
        #: census carries its own denominator: a walk that reached nothing
        #: cannot pass by matching an empty set against an empty set, and a
        #: watched name that is defined twice in production is visible.
        if name in WATCHED:
            key = (self.rel, "<def>", name)
            self.found[key] = self.found.get(key, 0) + 1
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self._scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        self._scoped(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        self._scoped(node, node.name)

    def _where(self) -> str:
        #: A module-level read is `<module>` and is NOT dropped: 289's walk
        #: required a non-empty stack, so a reader at import time would have
        #: been invisible to the census that is supposed to be its denominator.
        return self.stack[-1] if self.stack else "<module>"

    def _hit(self, name: str) -> None:
        key = (self.rel, self._where(), name)
        self.found[key] = self.found.get(key, 0) + 1

    # -- the three shapes --------------------------------------------------
    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        for alias in node.names:
            if alias.name in WATCHED and alias.asname:
                self.alias[alias.asname] = alias.name
            if alias.name == "residents":
                self.owner_names.add(alias.asname or alias.name)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        for alias in node.names:
            if alias.name.endswith("residents"):
                self.owner_names.add(alias.asname or alias.name.split(".")[0])
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        real = self.alias.get(node.id, node.id)
        if real in WATCHED and isinstance(node.ctx, ast.Load):
            self._hit(real)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        if node.attr in WATCHED:
            self._hit(node.attr)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:  # noqa: N802
        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Constant) and sub.value in WATCHED:
                    self.exported.add(id(sub))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        func = node.func
        if isinstance(func, ast.Name) and func.id == "getattr" and len(node.args) >= 2:
            obj, arg = node.args[0], node.args[1]
            if isinstance(arg, ast.Constant):
                if arg.value in WATCHED:
                    #: The object does not matter here: the STRING is the
                    #: signal, and a module handed in as a parameter is
                    #: exactly the shape a bare-name search misses.
                    self._hit(str(arg.value))
                    self.exported.add(id(arg))
                else:
                    self.dynamic += 1
            elif (isinstance(obj, ast.Name) and obj.id in self.owner_names) or (
                    isinstance(obj, ast.Attribute) and obj.attr == "residents"):
                #: A COMPUTED attribute on the owner's own module is the one
                #: shape this walk genuinely cannot resolve, so it is
                #: reported by name rather than counted as nothing.
                self.unresolved.append(
                    (self.rel, node.lineno,
                     "getattr on the owner's module with a computed name"))
            else:
                self.dynamic += 1
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:  # noqa: N802
        if (isinstance(node.value, str) and node.value in WATCHED
                and id(node) not in self.exported):
            self.unresolved.append((self.rel, node.lineno, f"string {node.value!r}"))
        self.generic_visit(node)


def _census() -> tuple[dict[tuple[str, str, str], int],
                       list[tuple[str, int, str]], int]:
    found: dict[tuple[str, str, str], int] = {}
    unresolved: list[tuple[str, int, str]] = []
    dynamic = 0
    for root in PRODUCTION_SRC:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = str(path.relative_to(REPO_ROOT))
            walk = _Walk(rel)
            tree = ast.parse(path.read_text(), filename=rel)
            #: `__all__` is scanned first: it is a module-level assignment and
            #: the generic visit would otherwise flag its strings before the
            #: assignment that explains them had been seen.
            for node in ast.walk(tree):
                walk.visit_Assign(node) if isinstance(node, ast.Assign) else None
            walk.found.clear()
            walk.unresolved.clear()
            walk.visit(tree)
            for key, n in walk.found.items():
                found[key] = found.get(key, 0) + n
            unresolved.extend(walk.unresolved)
            dynamic += walk.dynamic
    return found, unresolved, dynamic


#: Every production reader of the arm class after 295, by AST, with the branch
#: each drives and the number of reads at that site. A reader that arrives or
#: leaves without this list moving fails the census rather than inheriting the
#: class in silence.
EXPECTED_SITES = {
    ("mind/src/mind/residents.py", "<def>", "curiosity_kind"):
        "the owner of the field: the three-state read itself",
    ("mind/src/mind/residents.py", "<def>", "is_arm"):
        "the owner of the class: the membership test itself",
    ("mind/src/mind/residents.py", "<def>", "is_glance"):
        "step 2's owner of the glance half of the class",
    ("mind/src/mind/residents.py", "<def>", "curiosity_budget"):
        "step 2's ONE owner of which budget a row is counted against",
    ("mind/src/mind/residents.py", "<def>", "curiosity_keep_rank"):
        "step 2's owner of what a budget KEEPS when it is over cap",
    ("mind/src/mind/residents.py", "is_arm", "curiosity_kind"):
        "the field first",
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"):
        "the dated fallback, for a row with no readable kind",
    ("mind/src/mind/residents.py", "is_glance", "curiosity_kind"):
        "the field first, the same three states",
    ("mind/src/mind/residents.py", "is_glance", "GLANCE_PREFIXES"):
        "the dated fallback for a pre-295 `view.` row",
    ("mind/src/mind/residents.py", "<module>", "GLANCE_PREFIXES"):
        "`ARM_PREFIXES` is assembled from the two halves at import time -- a "
        "read 289's walk would not have seen at all (results 295 s11 fault 2)",
    ("mind/src/mind/residents.py", "curiosity_budget", "is_glance"):
        "the glance budget, before the reflective one",
    ("mind/src/mind/residents.py", "curiosity_budget", "is_arm"):
        "the reflective budget: an arm that is not a glance",
    ("mind/src/mind/residents.py", "drop_curiosity", "curiosity_budget"):
        "the `curiosity.drop` ledger row's `budget` field, through the owner",
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_kind"):
        "the pass row's three-state `kind_source` count",
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_budget"):
        "the partition: every open row classified once, into one of four",
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_keep_rank"):
        "the overflow order: salience for three budgets, age for the glance",
    ("mind/src/mind/curiosity.py", "candidates", "curiosity_budget"):
        "BRIEF 568: the durable class's per-tick offer to the gate, by want",
    ("brain/src/brain/console/domain_views.py", "_spec_of", "curiosity_kind"):
        "which census bucket and which item kind the console shows",
    #: BRIEF 369: a glance is not a topic, through the owner.
    ("mind/src/mind/topics.py", "is_topic", "is_glance"):
        "369: a glance is a noticing, not a topic",
    #: BRIEF 404: `## On my mind` carries no glance and no preoccupation arm
    #: as a question, and at most one loom/reverie musing.
    ("brain/src/brain/context/blocks.py", "_arm_kind", "curiosity_budget"):
        "404: a glance or a faculty arm is not carried as a question",
    ("brain/src/brain/context/blocks.py", "_arm_kind", "curiosity_kind"):
        "404: which faculty's arm, the preoccupation's skipped",
    #: BRIEF 412: the section's order is the budget class, then the key.
    ("brain/src/brain/context/blocks.py", "_curiosity_class", "curiosity_budget"):
        "412: durable, reflective, ephemeral -- a stable order, never a stamp",
    #: BRIEF 440: a question is his to answer, an arm is not.
    ("brain/src/brain/mind_loop/inner_life.py", "open_questions_block", "is_arm"):
        "440: the ended pass is shown the questions, never the arms",
    ("mind/src/mind/agenda.py", "resolve_asked", "is_arm"):
        "440: his reply closes a question, never an arm",
    #: BRIEF 443: a glance is no near-duplicate either way; its key is its label.
    ("mind/src/mind/curiosity.py", "near_open", "is_glance"):
        "443: a near-duplicate re-arms an open row, never a glance",
    #: BRIEF 449: a glance with no route of its own resolves by looking, and
    #: the asked route closes a question, never an arm (440's rule).
    ("mind/src/mind/pursuit.py", "route_of", "is_glance"):
        "449: a glance is pursued by looking",
    ("mind/src/mind/pursuit.py", "asked_rows", "is_arm"):
        "449: the asked route's item is a question, never an arm",
    #: BRIEF 541: a topic page files a question of his, never an arm.
    ("mind/src/mind/pages.py", "collect_keyed", "is_arm"):
        "541: a page files his questions, never the arms",
}

#: The per-site read COUNT, because a set alone loses a second read at one
#: site: before step 2 `decay_curiosities` read `is_arm` TWICE, once per
#: budget, and a census that folded them would have lost the durable half
#: (results 289 s9). **STEP 2 TOOK BOTH OF THOSE READS AWAY** by folding the
#: four comprehensions into one classified pass, so the count that used to be
#: 2 is now a single `curiosity_budget`; the counts are kept per site anyway,
#: because the reason they exist did not change.
EXPECTED_READS = {
    ("mind/src/mind/residents.py", "<def>", "curiosity_kind"): 1,
    ("mind/src/mind/residents.py", "<def>", "is_arm"): 1,
    ("mind/src/mind/residents.py", "<def>", "is_glance"): 1,
    ("mind/src/mind/residents.py", "<def>", "curiosity_budget"): 1,
    ("mind/src/mind/residents.py", "<def>", "curiosity_keep_rank"): 1,
    ("mind/src/mind/residents.py", "is_arm", "curiosity_kind"): 1,
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"): 1,
    ("mind/src/mind/residents.py", "is_glance", "curiosity_kind"): 1,
    ("mind/src/mind/residents.py", "is_glance", "GLANCE_PREFIXES"): 1,
    ("mind/src/mind/residents.py", "<module>", "GLANCE_PREFIXES"): 1,
    ("mind/src/mind/residents.py", "curiosity_budget", "is_glance"): 1,
    ("mind/src/mind/residents.py", "curiosity_budget", "is_arm"): 1,
    ("mind/src/mind/residents.py", "drop_curiosity", "curiosity_budget"): 1,
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_kind"): 1,
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_budget"): 1,
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_keep_rank"): 1,
    ("mind/src/mind/curiosity.py", "candidates", "curiosity_budget"): 1,
    ("brain/src/brain/console/domain_views.py", "_spec_of", "curiosity_kind"): 1,
    ("mind/src/mind/topics.py", "is_topic", "is_glance"): 1,
    ("brain/src/brain/context/blocks.py", "_arm_kind", "curiosity_budget"): 1,
    ("brain/src/brain/context/blocks.py", "_arm_kind", "curiosity_kind"): 1,
    ("brain/src/brain/context/blocks.py", "_curiosity_class", "curiosity_budget"): 1,
    ("brain/src/brain/mind_loop/inner_life.py", "open_questions_block", "is_arm"): 1,
    ("mind/src/mind/agenda.py", "resolve_asked", "is_arm"): 1,
    ("mind/src/mind/curiosity.py", "near_open", "is_glance"): 1,
    ("mind/src/mind/pursuit.py", "route_of", "is_glance"): 1,
    ("mind/src/mind/pursuit.py", "asked_rows", "is_arm"): 1,
    ("mind/src/mind/pages.py", "collect_keyed", "is_arm"): 1,
}

#: **AN IMPORT IS NOT A READ AND IS NOT COUNTED, EITHER WAY ROUND.** A plain
#: `from mind.residents import is_arm` binds the name and an aliased one
#: binds another, and neither drives a branch; what the census counts is the
#: USE, which is why the alias map exists at all. Four modules import one of
#: these names and three of them appear above; `tools/arm_expiry_repair.py`
#: imports only `CURIOSITY_PREFIX` and is not a reader of the class (results
#: 289 s2 established that from its `specs()`).


def test_the_caller_set_is_complete_and_nothing_was_left_unresolved():
    """Step 1's census, as an assertion, with its denominator printed first.

    The walk must reach the two owners' own definitions, or it is reading
    nothing and an empty set would match an empty set. Then the exact site
    set, then the per-site counts, then -- the part a grep cannot do -- the
    list of spellings this walk could not resolve, which must be empty.
    """
    found, unresolved, dynamic = _census()
    assert dynamic > 0, (
        "the walk ruled out no dynamic attribute read at all, so its "
        "`getattr` clause is not reading anything")

    owners = [("mind/src/mind/residents.py", "<def>", "is_arm"),
              ("mind/src/mind/residents.py", "<def>", "curiosity_kind")]
    for owner in owners:
        assert found.get(owner) == 1, f"the walk did not reach {owner}: {found}"

    assert set(found) == set(EXPECTED_SITES), (
        "a reader of the arm class arrived or left without 295's list moving: "
        f"new={sorted(set(found) - set(EXPECTED_SITES))} "
        f"gone={sorted(set(EXPECTED_SITES) - set(found))}")
    assert found == EXPECTED_READS
    assert unresolved == [], (
        "a watched name appears in a shape this walk cannot resolve to a "
        f"caller, so the caller set is not established: {unresolved} "
        f"(out of {dynamic} dynamic attribute reads ruled out)")


def test_the_walk_catches_the_three_shapes_a_grep_would_miss():
    """**THE CENSUS IS SEEN TO FIND WHAT IT CLAIMS TO FIND.** A checker's
    verdict is worth nothing until its count agrees with what is known to be
    there, so the walker is driven over a source it is known to contain an
    aliased import, an attribute read, a `getattr` and a bare string.
    """
    src = (
        "from mind.residents import is_arm as _armed\n"
        "from mind import residents\n"
        "def a(key, row):\n"
        "    return _armed(key, row)\n"
        "def b(key, row):\n"
        "    return residents.is_arm(key, row)\n"
        "def c(mod):\n"
        "    return getattr(mod, 'is_arm')\n"
        "def d():\n"
        "    return 'curiosity_kind'\n"
        "def e(name):\n"
        "    return getattr(residents, name)\n"
        "def f(obj):\n"
        "    return getattr(obj, 'other', None)\n"
    )
    walk = _Walk("<probe>")
    walk.visit(ast.parse(src))
    assert walk.found == {
        ("<probe>", "a", "is_arm"): 1,
        ("<probe>", "b", "is_arm"): 1,
        ("<probe>", "c", "is_arm"): 1,
    }
    assert walk.unresolved == [
        ("<probe>", 10, "string 'curiosity_kind'"),
        ("<probe>", 12, "getattr on the owner's module with a computed name"),
    ]
    assert walk.dynamic == 1, "the unrelated getattr is ruled out, not flagged"


def test_the_writers_are_a_closed_set_and_every_one_passes_a_kind():
    """The other half of the census: every production call to
    `arm_curiosity` names a `kind`, by AST and not by trusting the six
    `WRITERS` above to be all of them.
    """
    calls: list[tuple[str, int, bool]] = []
    for root in PRODUCTION_SRC:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = str(path.relative_to(REPO_ROOT))
            for node in ast.walk(ast.parse(path.read_text(), filename=rel)):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = (func.attr if isinstance(func, ast.Attribute)
                        else getattr(func, "id", None))
                if name == "arm_curiosity":
                    calls.append((rel, node.lineno,
                                  any(k.arg == "kind" for k in node.keywords)))
    assert len(calls) == 3, f"the arm sites moved: {calls}"
    assert sorted({c[0] for c in calls}) == [
        "brain/src/brain/social/moment.py",
        "mind/src/mind/loom.py",
        "mind/src/mind/preoccupation.py",
    ]
    assert [c for c in calls if not c[2]] == [], "an arm site passes no kind"
