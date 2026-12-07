"""TASK 213 step 2b: every origin a writer uses is DECLARED.

**THE FINDING.** `inner_life.py:821` mints agenda items with `origin="inner_life"`
— the largest live bucket on the agenda, 6 of 15 — and that string was in no
declared set. `ORIGINS` is `(*SHELF_LIFE_S,)`, so the origin did not exist as far
as the agenda was concerned, and the item's value came from `DEFAULT_VALUE` by
fallback rather than from anybody's decision.

**SITES BY AST, VALUES BY IMPORT**, which is this repo's own rule and the reason
this file is not a grep. Task 181 found a test that enumerated a set by `eval`
over its literal and read a computed definition as EMPTY — a reader inventing a
value inside the test written to catch readers inventing values. So: the WRITERS
are found by walking for `Item(...)` constructions, and the declared values are
read by importing the tables.

**A FILE-LEVEL GREP WOULD HAVE ANSWERED WRONG, AND NEARLY DID.** `grep origin=`
over `mind/` returns `rituals.py:743` (`origin="resident"`), `rituals.py:911`
(`"nightly"`), `curiosity.py:792` (`"pass"`) and `rhythm.py:794` (`"rhythm"`),
and brief 213 lists all of them as agenda writers. None of them is one: those are
a RITUAL row's origin and two CANDIDATE origins, different payloads in the same
files. The discriminator is which constructor the keyword belongs to — the
`l4.py`/`agenda_id` lesson from results 158, in another module.
"""

from __future__ import annotations

import ast
import pathlib

from brain.mind_loop.inner_life import IDEA_SHELF_LIFE_S
from brain.mind_loop.inner_life import SOURCE as INNER_LIFE_SOURCE
from brain.mind_loop.notice import ORIGIN as NOTICE_ORIGIN
from brain.turn.afterthought import ORIGIN as AFTERTHOUGHT_ORIGIN
from mind.agenda import (
    DEFAULT_SHELF_LIFE_S,
    DEFAULT_VALUE,
    ORIGINS,
    SHELF_LIFE_S,
    VALUE_BY_ORIGIN,
)

from mind import asked as asked_mod
from mind import attention as attention_mod
from mind import correspond as correspond_mod
from mind import expectation as expectation_mod
from mind import feed as feed_mod
from mind import followups as followups_mod
from mind import found as found_mod
from mind import goals as goals_mod
from mind import interests as interests_mod
from mind import loom as loom_mod
from mind import position as position_mod
from mind import pursuit as pursuit_mod
from mind import relief as relief_mod
from mind import reverie as reverie_mod
from mind import say as say_mod
from mind import topics as topics_mod

REPO = pathlib.Path(__file__).resolve().parents[2]

#: `agenda.from_row` rebuilds an `Item` out of a stored row, so its `origin` is
#: whatever was written earlier and not a new one. Excluded BY NAME and by
#: function, never by "it has no literal", because a rehydrator that started
#: naming an origin would then slip past silently.
REHYDRATORS = {("mind/agenda.py", "from_row")}

#: `spool` has no Python writer at all: migration 0019 carries the reflective
#: row over with `origin='spool'` in SQL (`agenda.py:33` says so). Declared and
#: real, and invisible to any AST walk over `.py` files — which is why the
#: assertion below is "every writer's origin is declared" and NOT "every
#: declared origin has a writer". The converse would red on `spool` for ever
#: and teach the next reader to weaken it.
SQL_ONLY_ORIGINS = {"spool"}


def _item_origins() -> dict[str, set[str]]:
    """`{origin: {site, ...}}` for every `Item(...)` built under the packages.

    A non-literal `origin=` is resolved by IMPORT where the expression names a
    module constant or attribute this test can reach, and reported unresolved
    otherwise — never guessed, and never skipped, because a skipped site is a
    writer nobody checked.
    """
    resolved: dict[str, set[str]] = {}
    unresolved: list[str] = []
    for pkg in ("brain/src", "mind/src"):
        for path in sorted((REPO / pkg).rglob("*.py")):
            rel = path.relative_to(REPO).as_posix().replace(f"{pkg}/", "")
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            enclosing = _function_spans(tree)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                name = (func.id if isinstance(func, ast.Name)
                        else func.attr if isinstance(func, ast.Attribute) else None)
                if name != "Item":
                    continue
                where = enclosing.get(node.lineno, "")
                if (rel, where) in REHYDRATORS:
                    continue
                site = f"{rel}:{node.lineno}"
                value = _origin_of(node, rel)
                if value is None:
                    unresolved.append(site)
                    continue
                resolved.setdefault(value, set()).add(site)
    assert unresolved == [], (
        f"an `Item(...)` origin could not be resolved: {unresolved}. Resolve it "
        "here rather than skipping the site -- a writer this test cannot read "
        "is a writer nobody is checking.")
    return resolved


#: `origin=<NAME>` sites whose constant this test resolves BY IMPORT, keyed by
#: the file that writes them. Keyed by file and not by bare name because the
#: whole point of this walk is that a name means nothing without the thing it
#: belongs to -- the `origin=`-in-four-files lesson in this module's docstring,
#: applied to the resolver itself. TASK 311 added the second entry and TASK 324
#: the third.
NAMED_ORIGINS: dict[tuple[str, str], str] = {
    ("brain/mind_loop/inner_life.py", "SOURCE"): INNER_LIFE_SOURCE,
    ("mind/expectation.py", "ORIGIN"): expectation_mod.ORIGIN,
    ("mind/goals.py", "ORIGIN"): goals_mod.ORIGIN,
    #: BRIEF 354: the deliberation's one bid (`converse`, and `make`'s offer).
    ("mind/relief.py", "ORIGIN"): relief_mod.ORIGIN,
    #: BRIEF 364: the deliberation's one want (`say.agenda_item`).
    ("mind/say.py", "ORIGIN"): say_mod.ORIGIN,
    #: BRIEF 380: the reaction a scene pass offers (`say.reaction_item`).
    ("mind/say.py", "REACTION_ORIGIN"): say_mod.REACTION_ORIGIN,
    #: BRIEF 369: the one writer of a WORKED topic (`topics.agenda_items`).
    ("mind/topics.py", "ORIGIN"): topics_mod.ORIGIN,
    #: BRIEF 449: the asked-route curiosity's one item (`pursuit.agenda_items`).
    ("mind/pursuit.py", "ORIGIN"): pursuit_mod.ORIGIN,
    #: BRIEF 458: the one item a `connect` offers (`attention.connect_item`).
    ("mind/attention.py", "CONNECT_ORIGIN"): attention_mod.CONNECT_ORIGIN,
    #: BRIEF 456: the night's one note (`correspond.item_for`).
    ("mind/correspond.py", "ORIGIN"): correspond_mod.ORIGIN,
    #: BRIEF 592: a notice's one item (`notice.offer_notice`).
    ("brain/mind_loop/notice.py", "ORIGIN"): NOTICE_ORIGIN,
    #: BRIEF 646: an afterthought's one item (`afterthought.Afterthought._offer`).
    ("brain/turn/afterthought.py", "ORIGIN"): AFTERTHOUGHT_ORIGIN,
    #: BRIEF 730 (1): what it looked up itself (`found.item_for`).
    ("mind/found.py", "ORIGIN"): found_mod.ORIGIN,
    #: BRIEF 730 (3): a follow-up on a plan or an event of his (`followups.item_for`).
    ("mind/followups.py", "ORIGIN"): followups_mod.ORIGIN,
    #: BRIEF 730 (2): a story from the feeds (`feed.item_for`).
    ("mind/feed.py", "ORIGIN"): feed_mod.ORIGIN,
    #: BRIEF 752: something it has been into (`interests.item_for`).
    ("mind/interests.py", "ORIGIN"): interests_mod.ORIGIN,
    #: BRIEF 859: his ask that came to something (`asked.item_for`).
    ("mind/asked.py", "ORIGIN"): asked_mod.ORIGIN,
    #: BRIEF 867: a view of its own to tell (`position.agenda_items`).
    ("mind/position.py", "TELL_ORIGIN"): position_mod.TELL_ORIGIN,
}


def _origin_of(node: ast.Call, rel: str = "") -> str | None:
    """The `origin=` keyword's VALUE, by literal or by import."""
    for kw in node.keywords:
        if kw.arg != "origin":
            continue
        if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
        #: `origin=SOURCE`, `origin=ORIGIN` -- a module constant in a file this
        #: test can name, read by import and never by reading its literal.
        if isinstance(kw.value, ast.Name) and (rel, kw.value.id) in NAMED_ORIGINS:
            return NAMED_ORIGINS[(rel, kw.value.id)]
        #: `origin=spec.name` -- the loom/reverie Spec, both read by import.
        #: Resolved to BOTH, because one site serves two faculties and a test
        #: that resolved it to one would declare half a population.
        if (isinstance(kw.value, ast.Attribute) and kw.value.attr == "name"
                and isinstance(kw.value.value, ast.Name)
                and kw.value.value.id == "spec"):
            return f"{loom_mod.LOOM.name}|{reverie_mod.REVERIE.name}"
        return None
    return None


def _function_spans(tree: ast.AST) -> dict[int, str]:
    """`{lineno: enclosing function name}`, so a rehydrator is excluded by
    FUNCTION and not by file."""
    spans: dict[int, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            for line in range(node.lineno, end + 1):
                spans[line] = node.name
    return spans


def _written_origins() -> set[str]:
    out: set[str] = set()
    for origin in _item_origins():
        out.update(origin.split("|"))
    return out


def test_EVERY_ORIGIN_A_WRITER_USES_IS_DECLARED_in_both_tables():
    """THE PIN. Red before 2b on `inner_life`, in both tables at once.

    Both tables and not one: `SHELF_LIFE_S` decides whether the origin EXISTS
    (`ORIGINS` is derived from its keys) and `VALUE_BY_ORIGIN` decides what its
    items are worth. An origin in one and not the other is an item that exists
    and is priced by fallback, which is the state `inner_life` was in.
    """
    written = _written_origins()
    assert written, "the AST walk found no `Item(...)` writer at all"

    missing_shelf = sorted(written - set(SHELF_LIFE_S))
    missing_value = sorted(written - set(VALUE_BY_ORIGIN))

    assert missing_shelf == [], (
        f"{missing_shelf} mint agenda items and are absent from `SHELF_LIFE_S`, "
        f"so they are not in `ORIGINS` ({ORIGINS}) and their items expire at "
        f"`DEFAULT_SHELF_LIFE_S` ({DEFAULT_SHELF_LIFE_S}) by fallback. Declare "
        "the origin with the shelf its WRITER actually uses; if the writer "
        "passes its own `shelf_life_s`, this table must agree with that number "
        "and not with a neighbouring faculty's.")
    assert missing_value == [], (
        f"{missing_value} mint agenda items and are absent from "
        f"`VALUE_BY_ORIGIN`, so they are priced at `DEFAULT_VALUE` "
        f"({DEFAULT_VALUE}) -- a value nobody chose, which moves the day "
        "`DEFAULT_VALUE` does.")


def test_the_writers_found_are_the_ones_expected_and_the_walk_can_fail():
    """A CHECK IS SEEN TO FAIL BEFORE IT IS TRUSTED, and its denominator is
    printed rather than assumed.

    The population is asserted EQUAL, not `>=`: a writer that disappears is as
    interesting as one that arrives, and a `>=` here would let the walk silently
    stop reaching a package.

    **THE POPULATION IS `origin -> FILE` AND A COUNT, NOT `file:line`, AND THAT
    IS A CORRECTION OF THIS ARM'S FIRST VERSION** (2026-10-17, task 214, by the
    author of the first version). It pinned `inner_life.py:820` and went red on
    214's landing because 214 added ten lines to `FRAME`, two hundred lines
    above the writer: the pin was reporting a line number that had moved, not a
    writer that had changed, and the repair for that is never a fourth number
    (CLAUDE.md, the stale-citation rule: "name the PINNED thing"). Nothing
    discriminating is lost. A writer arriving, a writer disappearing, a writer
    moving to another file and a SECOND site appearing in the same file all
    still red; only the line number, which cannot change meaning without also
    changing the file or the count, is out. The line numbers are PRINTED in the
    failure message so a reader is still sent to the site.
    """
    sites = _item_origins()
    found = {o: sorted(s) for o, s in sorted(sites.items())}
    files = {o: sorted({s.rsplit(":", 1)[0] for s in ss}) for o, ss in found.items()}

    assert files == {
        "becoming": ["mind/becoming.py"],
        "intention": ["mind/intentions.py"],
        #: BRIEF 369: `inner_life` LEFT -- an IDEA joins or arms a topic and
        #: writes no Item (decision 142, nothing is raised raw). The origin
        #: stays declared in both tables for the items already on the agenda.
        #: `loom|reverie` stays: `loom.agenda_items` is still the keyed-item
        #: builder 219's, 355's and 367's arms drive, though no `collect`
        #: asks it any more.
        "loom|reverie": ["mind/loom.py"],
        "topic": ["mind/topics.py"],
        "ritual": ["mind/rituals.py"],
        #: TASK 311 gave it TWO sites, a ripened deviation and a fresh
        #: surprise; BRIEF 739 retired predict and its surprise, so ONE.
        "expectation": ["mind/expectation.py"],
        #: TASK 324: the seventh writer. ONE site, because the faculty offers
        #: ONE item -- the focus goal -- and the focus pick is its own answer
        #: to "which goal is alive right now"; a second site here would mean
        #: the faculty had started deciding that twice.
        "goal": ["mind/goals.py"],
        #: BRIEF 354: the eighth writer, ONE site -- `relief.agenda_item`,
        #: which both a `converse` bid and a `make`'s offer go through, so the
        #: deliberation offers the agenda one shape of item and not two.
        "relief": ["mind/relief.py"],
        #: BRIEF 364: the ninth writer, ONE site -- `say.agenda_item`, the one
        #: want a `mind_say` deliberation offers for the person it was about.
        "deliberation": ["mind/say.py"],
        #: BRIEF 380: the tenth writer, ONE site -- `say.reaction_item`, the
        #: one thing a scene pass may say about what he just did.
        "reaction": ["mind/say.py"],
        #: BRIEF 449: the eleventh writer, ONE site -- `pursuit.agenda_items`,
        #: the loudest asked-route question about him or the room.
        "curiosity": ["mind/pursuit.py"],
        #: BRIEF 458: the twelfth writer, ONE site -- `attention.connect_item`,
        #: the one thing a `connect` thought brings up.
        "connect": ["mind/attention.py"],
        #: BRIEF 456: the thirteenth writer, ONE site -- `correspond.item_for`,
        #: the night's one note.
        "night": ["mind/correspond.py"],
        #: BRIEF 592: the fourteenth writer, ONE site -- `notice.offer_notice`,
        #: what the robot just saw at its novelty's want.
        "notice": ["brain/mind_loop/notice.py"],
        #: BRIEF 646: the fifteenth writer, ONE site -- `Afterthought._offer`,
        #: the one thing a reply's afterthought check adds.
        "afterthought": ["brain/turn/afterthought.py"],
        #: BRIEF 686 (7): the sixteenth writer, ONE site -- `selfhood._mint`,
        #: a sentence that entered or left its soul.
        "self": ["mind/selfhood.py"],
        #: BRIEF 730 (1): the seventeenth writer, ONE site -- `found.item_for`,
        #: what it looked up itself.
        "found": ["mind/found.py"],
        #: BRIEF 730 (3): the eighteenth writer, ONE site -- `followups.item_for`.
        "followup": ["mind/followups.py"],
        #: BRIEF 730 (2): the nineteenth writer, ONE site -- `feed.item_for`.
        "feed": ["mind/feed.py"],
        #: BRIEF 752: the twentieth writer, ONE site -- `interests.item_for`.
        "interest": ["mind/interests.py"],
        #: BRIEF 859: the twenty-first writer, ONE site -- `asked.item_for`,
        #: his ask brought back, kept until told.
        "asked": ["mind/asked.py"],
        #: BRIEF 867: the twenty-second writer, ONE site --
        #: `position.agenda_items`, a view told once per state.
        "position": ["mind/position.py"],
    }, found

    #: ONE SITE PER ORIGIN, asserted separately, because the file-level
    #: population above would read a second `Item(...)` in the same file as the
    #: same entry -- and a second writer of one origin is exactly the kind of
    #: thing this walk exists to see (CLAUDE.md: "naming a site asserts its
    #: count first").
    assert {o: len(ss) for o, ss in found.items()} == {
        #: BRIEF 513: the second and third `intention` sites are a task's
        #: (`intentions.task_item`): a due one, and what an own-hand one found.
        "becoming": 1, "intention": 3, "topic": 1,
        "loom|reverie": 1, "ritual": 1, "expectation": 1,  # 739: no surprise site
        #: BRIEF 370: the second `goal` site is the finished enrichment
        #: goal's one offer (`goals._offer_finished`), beside the focus offer.
        #: BRIEF 492: the third is a goal's finding (`goals._offer_finding`).
        "goal": 3,
        "relief": 1, "deliberation": 1, "reaction": 1, "curiosity": 1,
        "connect": 1, "night": 1, "notice": 1, "afterthought": 1, "self": 1,
        "found": 1, "followup": 1, "feed": 1, "interest": 1, "asked": 1,
        "position": 1}, found

    #: THE PLANTED WRITER, so a walk that matched nothing cannot read as a clean
    #: tree. Five instruments on these boxes in one night reported "no output".
    planted = ast.parse("x = Item(subject='s', origin='not_a_faculty')\n")
    hits = [_origin_of(n) for n in ast.walk(planted)
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "Item"]
    assert hits == ["not_a_faculty"], hits


def test_the_inner_lifes_shelf_is_the_writers_own_number_and_NOT_a_day():
    """THE HALF OF BRIEF 213 STEP 2b THAT WAS WRONG, pinned so it is not
    "corrected" back.

    The brief ruled this origin's shelf EQUAL to `reverie`'s on the stated
    premise that inner-life items "take the default shelf (86400 s) ... by
    fallback". Driven, they do not: `inner_life.py:821` passes
    `shelf_life_s=IDEA_SHELF_LIFE_S` and `Item.shelf` prefers the item's own, so
    the shelf has always been six hours and a day was never involved. Writing
    `DAY_S` into the table would have put a number there that no item ever has.

    The VALUE half of the ruling was right and is applied: equal to `reverie`'s,
    both being the robot's own reflection reaching the agenda.

    The duplication is forced by the layering — `mind/` cannot import `brain/` —
    so the two constants are held equal HERE, which is the only place that can
    import both.
    """
    assert SHELF_LIFE_S["inner_life"] == IDEA_SHELF_LIFE_S == 6 * 3600.0
    assert SHELF_LIFE_S["inner_life"] != DEFAULT_SHELF_LIFE_S, (
        "if these ever coincide, this arm stops discriminating and the table "
        "entry's whole point (that it is NOT the default) needs re-stating")
    assert VALUE_BY_ORIGIN["inner_life"] == VALUE_BY_ORIGIN["reverie"] == 4.0
    assert INNER_LIFE_SOURCE in ORIGINS


def test_a_declared_origin_with_no_python_writer_is_named_and_not_swept():
    """`spool` is declared, real, and written only by migration 0019 in SQL.

    Asserted so the pin above keeps its one-way direction on purpose. The
    converse assertion — every declared origin has a writer — would red on
    `spool` for ever and teach the next reader to weaken the rule, which is how
    an allowlist becomes a population.
    """
    assert SQL_ONLY_ORIGINS <= set(ORIGINS)
    assert SQL_ONLY_ORIGINS.isdisjoint(_written_origins())
