"""289: a curiosity the robot raised from its own glance is an ARM.

Results 284's 5.1 part: `residents.ARM_PREFIXES` did not hold `view.`, and
`residents.is_arm(key)` is `body.startswith(ARM_PREFIXES)`, which
`curiosity.decay_curiosities` uses to put a row in the REFLECTIVE budget
(`REFLECTIVE_CAP`, 10) or the DURABLE one (`ACTIVE_CAP`, 8). So every
`curiosity.view.object.<label>` and `curiosity.view.activity.<activity>` row
the social layer armed was counted against the durable cap beside the
questions Ryan asks -- a glance crowding out his question, which is the wrong
way round. The planning session ruled in brief 289 that the glance is an arm:
the same class as the other things the robot notices and lets go of, and the
durable budget is for what it is asked and what it keeps on purpose.

Every `now` here is a number the test chooses and there is no date literal in
this file: the budgets are arithmetic over `now - last_decay_ts`, so a shifted
clock cannot reach them.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store

from mind import curiosity as curiosity_mod
from mind import loom, preoccupation, residents, reverie

REPO_ROOT = Path(__file__).resolve().parents[2]

#: A plain epoch, not a calendar date. Nothing in the decay reads a wall
#: clock, and a date literal in a test is a fuse.
NOW = 1_700_000_000.0


@pytest.fixture()
def store(tmp_path):
    #: NOT `hexapod.db`: this box must never hold a file by that name.
    with Store.open(tmp_path / "test-289.db") as handle:
        yield handle


def row(store, key, **payload):
    store.set("state", key, {"json": payload}, writer="test")


def plain(store, question, salience, *, at=NOW):
    """One of his own curiosities, keyed the way the memory tool keys them."""
    key = residents.curiosity_key(question)
    row(store, key, question=question, salience=salience, status="open",
        ephemeral=False, last_decay_ts=at, last_touched_ts=at)
    return key


# --------------------------------------------- the glance, through its writer


class _Rig:
    """`brain.social.moment.Moment._note_view`, the arm site, over a store.

    The fixture is BUILT BY CALLING THE WRITER: `_note_view` is what spells
    `view.<why>.<subject>` and what calls `residents.arm_curiosity`, so a
    test that typed the key itself would be pinning its own spelling rather
    than production's.
    """

    def __init__(self, store: Any, now: float) -> None:
        from brain.social import moment as moment_mod

        made = moment_mod.Moment.__new__(moment_mod.Moment)
        made._store = store              # noqa: SLF001
        made._view_noted = None          # noqa: SLF001
        made._wall = lambda: now         # noqa: SLF001
        made.curiosities_noted = 0
        self.moment = made
        self.store = store

    def note(self, why: str, subject: str) -> str:
        before = set(self._keys())
        self.moment._note_view(why=why, subject=subject)   # noqa: SLF001
        new = set(self._keys()) - before
        assert len(new) == 1, f"the writer wrote {len(new)} rows, not one"
        return new.pop()

    def _keys(self) -> list[str]:
        return [k for k, _r in residents.read_curiosities(self.store)]


def glance(store, why, subject, *, salience=None, at=NOW):
    """A glance arm through the writer, its salience then set if asked.

    `arm_curiosity` mints at `ARM_SALIENCE` and takes no salience argument,
    so a test that needs a glance to outrank a faculty arm writes the number
    back onto the row the writer produced rather than inventing a row.
    """
    key = _Rig(store, at).note(why, subject)
    payload = dict(store.get("state", key)["json"])
    payload["last_decay_ts"] = at
    payload["last_touched_ts"] = at
    if salience is not None:
        payload["salience"] = salience
    row(store, key, **payload)
    return key


def status_of(store, key):
    got = store.get("state", key)
    return None if got is None else got["json"].get("status")


def open_keys(store):
    return [k for k, r in residents.read_curiosities(store)
            if r.get("status") not in ("archived", "abandoned", "resolved")]


# ---------------------------------------------------- the defect, reproduced


def _row(store, key):
    """The payload `is_arm` reads. 295 made `row` a REQUIRED argument."""
    got = store.get("state", key)
    return None if got is None else got["json"]


def test_the_writer_spells_a_dot_and_is_arm_now_knows_it(store):
    """**RED ON THE PRE-FIX CODE.** The narrowest statement of 284's 5.1.

    **295 AMENDMENT: `is_arm` TAKES THE ROW.** The claim is unchanged -- a
    glance is an arm -- but it is now settled by the `kind` the writer put on
    the row and not by the key's dot. Both halves are asserted below, because
    289's finding was about the SPELLING and 295's fix must not quietly stop
    testing it: the key is still `view.object.<label>`.
    """
    key = glance(store, "object", "lamp_base")
    assert key == "curiosity.view.object.lamp-base", "the writer's own spelling"
    assert residents.is_arm(key, _row(store, key)) is True
    other = glance(store, "activity", "cooking")
    assert residents.is_arm(other, _row(store, other)) is True


def test_a_glance_no_longer_falls_out_of_the_durable_budget(store):
    """**RED ON THE PRE-FIX CODE**, and it is the behaviour the brief names.

    `ACTIVE_CAP` is 8. Eight of his own questions plus one glance is nine
    rows in the durable budget before this landing, the glance is the
    weakest, and the glance is the one the pass abandons. After it the glance
    is in the reflective budget, where it is alone, so all nine rows live --
    the eight questions BECAUSE the glance left, which is the point.
    """
    his = [plain(store, f"where did the blue mug {i} go", 0.90 - i * 0.01)
           for i in range(residents.ACTIVE_CAP)]
    seen = glance(store, "object", "mouse", salience=0.50)

    residents.decay_curiosities(store, NOW + 1.0)

    assert status_of(store, seen) == "open", "the glance is an arm, not an overflow"
    assert [k for k in his if status_of(store, k) != "open"] == []
    assert sorted(open_keys(store)) == sorted([*his, seen])


def test_his_own_question_is_durable_before_and_after(store):
    """The CONTROL the brief asks for: a `curiosity.<slug>` row written by
    `mind.residents` stays durable in both. Green on the pre-fix code, which
    is what makes it a control -- nine of his questions against `ACTIVE_CAP`
    8 and the weakest is dropped, unchanged by this landing.

    BRIEF 568: the durable class has no archive cap any more, so all nine of
    his questions stay open; they are still durable (no arm among them).
    """
    his = [plain(store, f"what is the thing on the shelf {i}", 0.90 - i * 0.01)
           for i in range(residents.ACTIVE_CAP + 1)]
    assert [residents.is_arm(k, _row(store, k)) for k in his] == [False] * len(his)

    residents.decay_curiosities(store, NOW + 1.0)

    assert status_of(store, his[-1]) == "open", "568: his questions are not capped"
    assert sorted(open_keys(store)) == sorted(his)
    assert {residents.curiosity_budget(k, _row(store, k)) for k in his} == {
        residents.BUDGET_DURABLE}


@pytest.mark.parametrize("question", [
    "view object mouse",
    "view.object.mouse",
    "View. Object. Mouse?",
    "viewpoints",
    "view",
    "what is that in view, exactly?",
])
def test_no_question_he_asks_can_slug_into_the_view_family(question):
    """The collision guard, and the reason `view.` is safe to add.

    `curiosity_key` slugifies through `common.slug`, which maps every
    non-alphanumeric to a space and joins on hyphens, so a key body from his
    words carries no DOT. `view.` is the only arm prefix with one, which is
    what makes this family unreachable from anything he can say -- see the
    next test for what the hyphenated three cannot claim.
    """
    key = residents.curiosity_key(question)
    assert "." not in key[len(residents.CURIOSITY_PREFIX):], key
    #: 295: an explicit `None` row, because the subject here is the KEY and
    #: the dated prefix fallback is what reads it. The row-level answer is
    #: `test_295_...`'s.
    assert residents.is_arm(key, None) is False, key


@pytest.mark.parametrize("question,prefix", [
    ("loom weaving", "loom-"),
    ("reverie music", "reverie-"),
    ("preoccupation again", "preoccupation-"),
])
def test_a_two_word_question_CAN_collide_with_a_hyphenated_prefix(question, prefix):
    """**A HAZARD 289 FOUND, DID NOT CREATE AND DOES NOT FIX** (results 289
    s6.1, routed to planning).

    `test_a_plain_slug_beginning_with_a_faculty_name_is_not_an_arm` in
    `tests/contract/test_console_curiosity_census.py` argues that the hyphen
    is what keeps `curiosity.looming-deadlines` out of the loom bucket. That
    is true of ONE word. `slug` joins his words on hyphens, so a question
    whose first word IS a faculty name puts the hyphen there itself, and both
    `is_arm` and the console census then read his question as that faculty's
    arm. This asserts the collision so it is a known shape rather than a
    surprise in a budget.

    It is the argument FOR the dot, not against it: the family this brief
    added is the one family that cannot be reached this way.

    **295 FIXED IT, AND THIS ARM STAYS, NARROWED TO THE FALLBACK.** Brief
    295 step 1 made arm-ness a `kind` field the writer sets, so the row
    `mind.curiosity.add` writes for `loom weaving` now says `question` and
    is durable -- `test_295_...`'s three collision cases are exactly these
    three. What survives here is the statement about a row that has NO kind,
    which is every such row already in the store: the dated fallback reads
    the key, and the key still collides. That is why the fallback is dated
    and why its removal waits on a census saying no such row is live.
    """
    key = residents.curiosity_key(question)
    assert key == f"{residents.CURIOSITY_PREFIX}{prefix}{question.split()[1]}"
    assert residents.is_arm(key, None) is True, "the FALLBACK still collides"
    assert residents.is_arm(key, {}) is True, "a row with no kind is the same case"
    assert residents.is_arm(key, {residents.KIND_FIELD: residents.KIND_QUESTION}) is False, (
        "and the field settles it: 295"
    )


# ----------------------------------------------- the sites whose branch moved


def test_the_drop_row_names_the_budget_the_row_was_actually_in(store):
    """`residents.drop_curiosity`'s ledger `budget` field moved with the
    readers, TWICE, and this arm has been re-aimed each time (289: was
    `durable`, then `reflective`; 295 step 2: `glance`), read through
    `residents.curiosity_budget` so the enforcer and the record cannot say
    different words.

    BRIEF 590: no budget archives by count any more, so the drop is driven by
    the glance's own staleness rule, and the record still
    names the budget the row was in.
    """
    keys = [glance(store, "object", f"label-{i}", salience=0.90 - i * 0.01,
                   at=NOW - 60.0 * (residents.GLANCE_CAP + 1 - i))
            for i in range(residents.GLANCE_CAP + 1)]
    stale = dict(_row(store, keys[0]), last_touched_ts=NOW - residents.DURABLE_ABANDON_S - 1.0)
    store.set("state", keys[0], {"json": stale}, writer="test")

    residents.decay_curiosities(store, NOW + 1.0)

    drops = [r["json"] for r in store.query("ledger", where={"source": residents.MEMORY_SOURCE})
             if r["json"].get("event") == "curiosity.drop"]
    assert len(drops) == 1, drops
    assert drops[0]["budget"] == "glance"
    assert drops[0]["kind"] == ("ephemeral untouched 3 h" if stale.get("ephemeral")
                                else "durable untouched 30 d")
    assert status_of(store, keys[0]) == "archived"
    assert [k for k in keys[1:] if status_of(store, k) != "open"] == []
    #: And never the key: a `curiosity.<slug>` body is his content.
    assert "key" not in drops[0] and "label-0" not in str(drops[0])


def test_every_console_bucket_agrees_with_the_budget_class():
    """The bridge arm: the console's display table and the mind's membership
    test are two grains of one fact and have ONE owner between them.

    `domain_views.CURIOSITY_BUCKETS` groups what Ryan reads -- `view.object.`
    and `view.activity.` apart, because he asked to be able to tell a glance
    from his own question -- while `residents.ARM_PREFIXES` says which budget
    a row falls in. 284 built the first while the second did not know the
    family at all, which is the gap this brief closes; this asserts they
    cannot drift again. **RED ON THE PRE-FIX CODE** on the two view buckets.
    """
    from brain.console import domain_views

    seen = {}
    for spec in domain_views.CURIOSITY_BUCKETS:
        prefix = spec["prefix"]
        if prefix is None:
            #: `plain` is his own question, keyed by the writer's grammar.
            body = residents.curiosity_key("what is that")[len(residents.CURIOSITY_PREFIX):]
        else:
            body = f"{prefix}something"
        #: 295: driven through the DATED FALLBACK (an explicit `None` row),
        #: because this arm is about the two PREFIX tables agreeing. The
        #: field-level agreement -- every bucket's `kind` against
        #: `residents.CURIOSITY_KINDS` -- is `test_295_...`'s bridge arm.
        seen[spec["bucket"]] = (residents.is_arm(body, None), spec["faculty"] is not None)

    for bucket, (armed, has_writer) in seen.items():
        if bucket == "plain":
            assert (armed, has_writer) == (False, True), bucket
        elif has_writer:
            assert armed is True, f"{bucket} has an arm site but is not an arm"
        else:
            assert armed is False, f"{bucket} has no writer but counts as an arm"

    #: And the two buckets with no writer are absent from the tuple itself,
    #: which is the claim their served `reason` string makes.
    assert not any(p in residents.ARM_PREFIXES for p in ("belief-", "replay-"))
    assert seen.keys() >= {"plain", "view.object", "view.activity",
                           "loom", "reverie", "preoccupation", "belief", "replay"}


# --------------------------------------------------- what the building found


def test_the_reflective_budget_has_one_slot_of_designed_headroom(store):
    """**RE-AIMED BY 295 STEP 2, AND THE MEASUREMENT IT MADE IS KEPT.**

    This arm was written for 289 and asserted the defect: `REFLECTIVE_CAP` is
    10, the three faculties' own caps are loom's `ARM_CAP` 4, reverie's 3 and
    preoccupation's `MAX_ALIVE` 2 -- nine designed arms in ten slots -- and
    289 put every open glance into that one spare slot, so three glances that
    outranked a faculty arm evicted TWO of them. The number was read rather
    than assumed, and the eviction was reproducible. That was the finding
    routed to planning, and brief 295 step 2 is the answer to it.

    What is asserted here now:

      * the arithmetic is unchanged -- 4 + 3 + 2 = 9 against a cap of 10, one
        slot of headroom, which the brief requires to stay true and which a
        fourth budget is not allowed to quietly repair by moving;
      * and the SAME fixture, which used to lose two faculty arms, now loses
        none, because the three glances are counted against `GLANCE_CAP` and
        the only thing a glance can evict is another glance.

    The before-picture is not deleted: `tests/rules/test_295_*`'s
    `test_a_glance_over_its_cap_evicts_a_glance_and_never_a_faculty_arm`
    drives the same shape past the glance cap, and `is_glance` is what both
    read. Results 295 s12.
    """
    #: BRIEF 590: the arm caps are gone and `REFLECTIVE_CAP` is the gate's
    #: per-tick view of the class, never an archive; the fixture keeps the
    #: designed nine (4 + 3 + 2) it was written around.
    designed = 4 + 3 + preoccupation.MAX_ALIVE
    assert residents.REFLECTIVE_CAP - designed == 1
    faculty = []
    for prefix, n in (("loom-", 4), ("reverie-", 3),
                      ("preoccupation-", preoccupation.MAX_ALIVE)):
        for i in range(n):
            key = f"{residents.CURIOSITY_PREFIX}{prefix}{i}"
            row(store, key, question=f"{prefix}{i}", salience=residents.ARM_SALIENCE,
                status="open", ephemeral=False, last_decay_ts=NOW, last_touched_ts=NOW,
                kind=prefix.rstrip("-"))
            faculty.append(key)
    assert len(faculty) == designed

    #: Three glances the robot keeps returning to, so they outrank arms minted
    #: at `ARM_SALIENCE` and never touched again. Before 295 step 2 this is
    #: exactly what evicted two of the nine.
    glances = [glance(store, "object", f"thing-{i}", salience=0.90) for i in range(3)]
    assert all(residents.is_glance(k, _row(store, k)) for k in glances)
    assert len(glances) <= residents.GLANCE_CAP, (
        "the fixture must sit INSIDE the glance budget, or this arm would be "
        "measuring the glance cap instead of the faculties' headroom")

    residents.decay_curiosities(store, NOW + 1.0)

    assert [k for k in faculty if status_of(store, k) != "open"] == [], (
        "a faculty arm paid for a glance: the glance budget is not separate"
    )
    assert [k for k in glances if status_of(store, k) != "open"] == []


# ------------------------------------------------- the site list, pinned


#: Brief 289 step 1: every reader of `is_arm` and `ARM_PREFIXES` in production
#: source, by AST, with the branch each drives. A reader that arrives without
#: a line here fails this test rather than inheriting the class in silence.
#:
#: **AMENDED BY 295 STEP 2, AND THE AMENDMENT IS THE POINT OF THE ARM.** Both
#: of the two readers outside the owner are gone from this list, and neither
#: was deleted: `drop_curiosity` and `decay_curiosities` now ask
#: `residents.curiosity_budget`, the ONE owner of "which of the four budgets
#: is this row in", which asks `is_arm` once on their behalf. This census is
#: scoped to `is_arm`/`ARM_PREFIXES` by name, so it sees the move as readers
#: leaving; `tests/rules/test_295_*`'s census watches the budget names too and
#: holds the full after-picture.
EXPECTED_SITES = {
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"):
        "the owner: the membership test itself",
    ("mind/src/mind/residents.py", "curiosity_budget", "is_arm"):
        "295 step 2: the reflective budget -- an arm that is not a glance",
    #: BRIEF 440: only a QUESTION is his to answer; an arm he replied to is
    #: taken up (368), never closed.
    ("brain/src/brain/mind_loop/inner_life.py", "open_questions_block", "is_arm"):
        "440: the ended pass is shown the questions, never the arms",
    ("mind/src/mind/agenda.py", "resolve_asked", "is_arm"):
        "440: his reply closes a question, never an arm",
    #: BRIEF 449: the asked route's item is a question, never an arm.
    ("mind/src/mind/pursuit.py", "asked_rows", "is_arm"):
        "449: the asked route closes a question, never an arm",
    #: BRIEF 625b: a question about him is routed to him, never an arm.
    ("mind/src/mind/pursuit.py", "route_of", "is_arm"):
        "625b: a question about him is asked of him, never an arm",
    #: BRIEF 541: a topic page files a question of his, never an arm.
    ("mind/src/mind/pages.py", "collect_keyed", "is_arm"):
        "541: a page files his questions, never the arms",
    #: CONSOLE SLICE 4: the questions view counts an arm apart, never as a question.
    ("brain/src/brain/console/social_views.py", "questions", "is_arm"):
        "slice 4: the Questions card counts arms apart from his questions",
}

EXPECTED_READS = {
    ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES"): 1,
    ("mind/src/mind/residents.py", "curiosity_budget", "is_arm"): 1,
    ("brain/src/brain/mind_loop/inner_life.py", "open_questions_block", "is_arm"): 1,
    ("mind/src/mind/agenda.py", "resolve_asked", "is_arm"): 1,
    ("mind/src/mind/pursuit.py", "asked_rows", "is_arm"): 1,
    ("mind/src/mind/pursuit.py", "route_of", "is_arm"): 1,
    ("mind/src/mind/pages.py", "collect_keyed", "is_arm"): 1,
    ("brain/src/brain/console/social_views.py", "questions", "is_arm"): 1,
}

PRODUCTION_SRC = ("brain/src", "mind/src", "perception/src", "body/src")


def _reader_sites() -> dict[tuple[str, str, str], int]:
    names = {"is_arm", "ARM_PREFIXES"}
    found: dict[tuple[str, str, str], int] = {}
    for root in PRODUCTION_SRC:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = str(path.relative_to(REPO_ROOT))
            tree = ast.parse(path.read_text(), filename=rel)
            stack: list[str] = []

            def walk(node: ast.AST, stack: list[str] = stack, rel: str = rel) -> None:
                if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    stack = [*stack, node.name]
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, ast.Name) and child.id in names:
                        if isinstance(child.ctx, ast.Load) and stack:
                            k = (rel, stack[-1], child.id)
                            found[k] = found.get(k, 0) + 1
                    elif isinstance(child, ast.Attribute) and child.attr in names:
                        if stack:
                            k = (rel, stack[-1], child.attr)
                            found[k] = found.get(k, 0) + 1
                    walk(child, stack, rel)

            walk(tree)
    return found


def test_the_readers_of_the_arm_class_are_the_two_that_survived_step_2():
    """Step 1's census, as an assertion. The denominator comes first: the
    walk must find the owner's own read, or it is reading nothing.
    """
    found = _reader_sites()
    owner = ("mind/src/mind/residents.py", "is_arm", "ARM_PREFIXES")
    assert found.get(owner) == 1, f"the walk did not reach the owner: {found}"
    assert set(found) == set(EXPECTED_SITES), (
        "a reader of the arm class arrived or left without 289's list moving"
    )
    assert found == EXPECTED_READS


def test_no_module_spells_an_arm_prefix_beside_the_owner():
    """"A set two modules agree on has ONE owner both import." The faculty
    `Spec`s own their own `prefix` (loom's `"loom-"`, reverie's) because the
    per-faculty arm cap is a different question from the budget class; what
    must not exist is a second copy of the TUPLE.
    """
    copies = []
    for root in PRODUCTION_SRC:
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = str(path.relative_to(REPO_ROOT))
            if rel.endswith("mind/residents.py"):
                continue
            for node in ast.walk(ast.parse(path.read_text(), filename=rel)):
                if not isinstance(node, ast.Tuple):
                    continue
                values = [e.value for e in node.elts
                          if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                if len(values) > 1 and set(values) & set(residents.ARM_PREFIXES):
                    copies.append((rel, node.lineno, values))
    assert copies == [], f"a second copy of ARM_PREFIXES: {copies}"


def test_the_arm_class_and_the_faculty_specs_still_agree():
    """Each faculty `Spec.prefix` is an arm by the owner's test, so a renamed
    faculty prefix that forgot the tuple is caught here and not by a row
    quietly changing budget.

    **295 STEP 2 RE-AIMED THE IDENTITY CLAUSE.** It used to read
    `curiosity_mod.is_arm is residents.is_arm`; `mind.curiosity` no longer
    imports `is_arm` at all, because it asks `curiosity_budget` instead, so
    the same claim -- the budget enforcer and the owner are one object, not
    two copies that drift -- is made about the function it does import.
    """
    assert curiosity_mod.curiosity_budget is residents.curiosity_budget
    for prefix in (loom.LOOM.prefix, reverie.REVERIE.prefix):
        assert prefix in residents.ARM_PREFIXES, prefix
    assert "preoccupation-" in residents.ARM_PREFIXES
    assert "view." in residents.ARM_PREFIXES
