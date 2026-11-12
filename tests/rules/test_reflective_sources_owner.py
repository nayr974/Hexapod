"""TASK 183: `REFLECTIVE_SOURCES` has ONE owner, and the pin has BOTH bounds.

`docs/architecture/personality.md` section 8's first firewall is "reflective
is not lived". The set that implements it lived in two modules until this
task: `mind/mood.py` and `mind/residents.py` each carried a literal, and a
source present in one and absent from the other is a moment that is
reflective to the nightly pass and **lived** to the valence — divergent,
silent, and visible only as slightly wrong mood weeks later.

**THE PIN NEEDS A FLOOR ON THE CONSUMER SIDE AND THE CENSUS IS WHY**
(gx10-1's find, 2026-10-15). Before this task the tree held two definitions
and **zero production imports of the name** — every import was in a test. So
"exactly one assignment in the tree" is also satisfied by one definition and
no consumers at all: delete both uses tomorrow and an upper-bound-only pin
stays green over a constant that is defined, owned, pinned and **dead**. That
is `last_status success is not can-run` in a new costume. An upper bound says
nobody forked it; a lower bound says it is still the thing being used; the
invariant needs both sentences.

**WHAT THIS PIN DOES NOT COVER, stated rather than implied.** It is a pin on
the NAME. A consumer can write `MINE = common.REFLECTIVE_SOURCES | {"x"}` and
diverge the effective set without ever assigning to the pinned name, and no
AST walk over that name will see it. The pin covers forked DEFINITIONS, not
forked DERIVATIONS. Catching the second would mean comparing the sets each
consumer USES at its own call site, which is not built.
"""

from __future__ import annotations

import ast
import pathlib
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
NAME = "REFLECTIVE_SOURCES"
OWNER = "mind/src/mind/common.py"
#: The production modules that must still READ it. Named, not counted: "two
#: importers" would be satisfied by two tests.
CONSUMERS = ("mind/src/mind/mood.py", "mind/src/mind/residents.py")

#: The membership, in the architecture's words, as ONE literal in the tree.
#: Section 8's "reflective is not lived" plus 181's inner life. **Something
#: has to say what the set IS** or the whole thing is self-consistent and
#: arbitrary; this is that sentence, and it is the irreducible residue after
#: both copies went (gx10-1's wording).
MEMBERS = {
    #: the five reflective faculties
    "loom", "reverie", "replay", "preoccupation", "belief",
    #: and the two older reflective kinds
    "contradiction", "reflection",
    #: and task 181's inner life, whose moments are thoughts and not events
    "inner_life", "inner_life_reflect", "inner_life_remember", "inner_life_goal",
    #: and the RETIRED proposer path's four (ruled 2026-10-15): the robot's
    #: own jottings are reflective by the firewall's own definition, whoever
    #: wrote them. `reflection` is already above -- the proposer emits it for
    #: a share-thought NOTE.
    "inner_voice", "reflect", "remember", "goal",
    #: and brief 457's subconscious: what it noticed in itself, never lived.
    "subconscious",
}


def tracked_py() -> list[str]:
    """The population: tracked `.py` files, from git, never a disk walk."""
    out = subprocess.run(["git", "ls-files", "*.py"], cwd=REPO,
                         capture_output=True, text=True, check=True)
    files = [f for f in out.stdout.split() if f]
    assert len(files) > 1000, f"the population reads {len(files)}: git was not asked"
    return files


def census() -> tuple[dict[str, int], dict[str, int]]:
    """`(assignments, imports)` of the name, by file, by AST.

    **SITES BY AST** — a static question about where a name is defined must
    not depend on what happens to be imported, and an import BINDS a name
    without defining it, so a walk that counted bindings would report every
    importer as an author. (The values are compared by import, below: only the
    runtime knows what `|` did. The first version of this check `eval`-ed the
    literals and read a computed one as EMPTY, inside the test written to
    catch readers inventing values.)
    """
    assigns: dict[str, int] = {}
    imports: dict[str, int] = {}
    for rel in tracked_py():
        tree = ast.parse((REPO / rel).read_text(), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == NAME for t in node.targets
            ):
                assigns[rel] = assigns.get(rel, 0) + 1
            if isinstance(node, ast.ImportFrom) and any(
                a.name == NAME for a in node.names
            ):
                imports[rel] = imports.get(rel, 0) + 1
    return assigns, imports


def test_EXACTLY_ONE_DEFINITION_AND_IT_IS_THE_OWNER():
    assigns, _ = census()
    assert assigns == {OWNER: 1}, (
        f"{NAME} is defined in {sorted(assigns)}; it has one owner ({OWNER}) "
        "and consumers import it")


def test_THE_CONSUMERS_STILL_READ_IT_which_an_upper_bound_cannot_say():
    """THE LOWER BOUND. Without it the pin is green over a dead constant."""
    _, imports = census()
    production = {f: n for f, n in imports.items() if not f.startswith("tests/")}
    for consumer in CONSUMERS:
        assert consumer in production, (
            f"{consumer} no longer imports {NAME}: either it stopped using the "
            "firewall or it forked it")
    assert len(production) >= 2, production


def test_THE_MEMBERS_ARE_THE_ARCHITECTURES_WORDS():
    from mind.common import (
        INNER_LIFE_SOURCES,
        PROPOSER_SOURCES,
        REFLECTIVE_SOURCES,
        SUBCONSCIOUS_SOURCES,
    )

    assert REFLECTIVE_SOURCES == MEMBERS
    assert INNER_LIFE_SOURCES <= REFLECTIVE_SOURCES
    #: the union HAPPENED, which is the one thing a literal reader cannot see
    assert len(REFLECTIVE_SOURCES) == (
        7 + len(INNER_LIFE_SOURCES) + len(PROPOSER_SOURCES) + len(SUBCONSCIOUS_SOURCES))
    #: THE GROUPS ARE DISJOINT, which is what makes the arithmetic above
    #: an assertion about the union rather than about numbers that
    #: happen to add up.
    assert not (INNER_LIFE_SOURCES & PROPOSER_SOURCES)
    assert not (SUBCONSCIOUS_SOURCES & (INNER_LIFE_SOURCES | PROPOSER_SOURCES))


def test_EVERY_CONSUMER_HOLDS_THE_OWNERS_OBJECT_not_a_copy_of_its_value():
    """**VALUES BY IMPORT**, and identity rather than equality: two frozensets
    that are equal today can diverge tomorrow, and the point of one owner is
    that there is nothing to diverge from."""
    from mind import common, mood, residents

    assert mood.REFLECTIVE_SOURCES is common.REFLECTIVE_SOURCES
    assert residents.REFLECTIVE_SOURCES is common.REFLECTIVE_SOURCES
    assert residents.INNER_LIFE_SOURCES is common.INNER_LIFE_SOURCES


def test_THE_RE_EXPORT_KEEPS_RESIDENTS_PUBLIC_SURFACE():
    """`residents.__all__` carried both names before 183 and still does: the
    set moved, the public spelling did not."""
    from mind import residents

    assert "REFLECTIVE_SOURCES" in residents.__all__
    assert "INNER_LIFE_SOURCES" in residents.__all__


# ------------------------------------------------------- seen to fail


@pytest.mark.parametrize("plant", [
    'REFLECTIVE_SOURCES = frozenset({"loom", "reverie"})',
    'REFLECTIVE_SOURCES = mood.REFLECTIVE_SOURCES | {"something"}',
])
def test_A_SECOND_DEFINITION_IS_NAMED_BY_THE_PIN(tmp_path, monkeypatch, plant):
    """REVERSE-APPLY: plant a second definition and watch the check name the
    file. Driven on a PLANTED tree with the real code path, both for a fresh
    literal and for a derivation that re-assigns the name — the second is the
    shape a helpful edit takes."""
    planted = tmp_path / "repo"
    (planted / "mind" / "src" / "mind").mkdir(parents=True)
    (planted / "mind" / "src" / "mind" / "common.py").write_text(
        'REFLECTIVE_SOURCES = frozenset({"loom"})\n')
    (planted / "mind" / "src" / "mind" / "other.py").write_text(plant + "\n")
    subprocess.run(["git", "init", "-q", str(planted)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(planted), "add",
                    "mind/src/mind/common.py", "mind/src/mind/other.py"],
                   check=True, capture_output=True)
    monkeypatch.setattr("tests.rules.test_reflective_sources_owner.REPO", planted)
    #: the population guard fires first on a two-file tree, which is itself
    #: the blind-population check doing its job -- so it is relaxed here and
    #: the census is called directly.
    monkeypatch.setattr(
        "tests.rules.test_reflective_sources_owner.tracked_py",
        lambda: ["mind/src/mind/common.py", "mind/src/mind/other.py"])
    assigns, _ = census()
    assert assigns == {"mind/src/mind/common.py": 1, "mind/src/mind/other.py": 1}
    with pytest.raises(AssertionError) as caught:
        test_EXACTLY_ONE_DEFINITION_AND_IT_IS_THE_OWNER()
    assert "other.py" in str(caught.value)


def test_A_CONSUMER_THAT_STOPS_IMPORTING_IT_IS_NAMED(monkeypatch):
    """The lower bound, seen to fail: the census is made to report no
    production importers and the clause names the consumer."""
    monkeypatch.setattr(
        "tests.rules.test_reflective_sources_owner.census",
        lambda: ({OWNER: 1}, {"tests/rules/test_reflective_sources_owner.py": 1}))
    with pytest.raises(AssertionError) as caught:
        test_THE_CONSUMERS_STILL_READ_IT_which_an_upper_bound_cannot_say()
    assert "mood.py" in str(caught.value)
