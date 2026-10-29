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
    for i in range(residents.ACTIVE_CAP):
        write_question(store, f"where did the blue mug {i} go", salience=0.90 - i * 0.01)
    weakest = write_question(store, "loom weaving", salience=0.10)

    residents.decay_curiosities(store, NOW + 1.0)

    assert status_of(store, weakest) == "archived", "the weakest durable row overflows"
    drops = [r["json"] for r in store.query("ledger", where={"source": residents.MEMORY_SOURCE})
             if r["json"].get("event") == "curiosity.drop"]
    assert len(drops) == 1, drops
    assert drops[0]["budget"] == "durable"
    assert drops[0]["kind"] == "over_cap:durable"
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


# ------------------------------------------------- the caller set, by AST


PRODUCTION_SRC = ("brain/src", "mind/src", "perception/src", "body/src")

#: The names that decide the arm class. A reader of any of them is a caller
#: this brief had to find.
WATCHED = frozenset({"is_arm", "ARM_PREFIXES", "curiosity_kind"})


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
    ("mind/src/mind/residents.py", "is_arm", "curiosity_kind"):
        "the field first",
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"):
        "the dated fallback, for a row with no readable kind",
    ("mind/src/mind/residents.py", "drop_curiosity", "is_arm"):
        "the `curiosity.drop` ledger row's `budget` field: reflective vs durable",
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_kind"):
        "the pass row's three-state `kind_source` count",
    ("mind/src/mind/curiosity.py", "decay_curiosities", "is_arm"):
        "the reflective budget and the durable one, one read each",
    ("brain/src/brain/console/domain_views.py", "_spec_of", "curiosity_kind"):
        "which census bucket and which item kind the console shows",
}

#: The per-site read COUNT, because a set alone loses a second read at one
#: site: `decay_curiosities` reads `is_arm` TWICE, once per budget, and a
#: census that folded them would have lost the durable half (results 289 s9).
EXPECTED_READS = {
    ("mind/src/mind/residents.py", "<def>", "curiosity_kind"): 1,
    ("mind/src/mind/residents.py", "<def>", "is_arm"): 1,
    ("mind/src/mind/residents.py", "is_arm", "curiosity_kind"): 1,
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"): 1,
    ("mind/src/mind/residents.py", "drop_curiosity", "is_arm"): 1,
    ("mind/src/mind/curiosity.py", "decay_curiosities", "curiosity_kind"): 1,
    ("mind/src/mind/curiosity.py", "decay_curiosities", "is_arm"): 2,
    ("brain/src/brain/console/domain_views.py", "_spec_of", "curiosity_kind"): 1,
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
