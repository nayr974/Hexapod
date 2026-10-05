"""TASK 142 (planning's addition): every DESIGNED entry point has a non-test caller.

**WHY.** This phase has shipped six pieces that were complete, green and unreachable:
`l4.words` (called only from the INSTEAD route), the whole social stack (`MomentTask` never
constructed), `pressure=0.0` (the quantity never passed), the availability penalty (the
argument never passed), told_silent (the damper never read) and design 3.6's `welcome` (the
term never drawn). Every one was found by a person reading for a caller, and each took a
task of its own to wire. A dependency arrow is not a wiring, and a green test on an
unreachable function says only that the function works.

So this walks the AST of `brain/social/` and `mind/` and asks, of each designed entry point,
whether any NON-TEST module calls it. The answer is pinned as a SET, the way 139.1 pinned
the agenda origins that could not act and 139.4 pinned the rungs nobody requests: a new
caller-less entry point goes red here, and so does WIRING one, which is how the pin gets
removed by the task that earns it.

**THE SET IS `{note}` TODAY**, which is gx10-1's 142 Part 0: `Moment.note()` raises the focus
level and nothing in production calls it, so the live focus map is empty, `Follow` never
renders, and 142 Part 1's slower decay decays nothing. Part 0 builds the turn-path caller and
this set becomes empty.
"""

from __future__ import annotations

import ast
from pathlib import Path

from brain.social import moment as moment_mod

#: The entry points the design names, as `(module stem, function or method name)`.
#: Each is a thing the plan says the robot DOES, so each needs somebody to ask for it.
DESIGNED = {
    ("moment", "note"),          # C1: an interaction raises the focus level
    ("moment", "decide"),        # D2: the gate's decision
    ("perform", "perform"),      # E3.1: the one performer
    ("l4", "words"),             # E1/E2: the words job
    ("l4", "interpret"),         # 138: the interpretation
    ("bid", "initiate"),         # D3: an act the robot starts
}

#: Pinned, and the set is the finding (planning's ruling, 2026-10-05): `note` has no
#: production caller until gx10-1's 142 Part 0 lands, at which point this becomes `set()`
#: and the test that asserted otherwise is what says so.
#: EMPTIED 2026-10-05 BY TASK 142 PART 0, in the commit that earned it -- which
#: is the shape gx10-2 landed this pin for. `Moment.note()` was the only writer
#: of the focus map and had no production caller, so the live `social.moment`
#: row read `focus=[]` with Ryan identified and present, `best_focus` returned
#: nothing, `Follow` never rendered, and 40 `social.gaze_policy` rows in fifteen
#: minutes read `explore`. He said it: "the robot is in active conversation with
#: me and still looking around all over the place."
#:
#: The red this set produced at gx10-2's tree WAS the handshake: it asserted
#: `[] == [("moment", "note")]` with `callers found: {... 'moment.note':
#: ['moment'] ...}`, i.e. the pin naming the one thing that had just stopped
#: being true. A pin is removed by the task that makes it false, never by the
#: task that wrote it -- the same arrangement as 139.1's unreachable agenda
#: origins and 139.4's unrequested rungs.
#:
#: ALL SIX designed entry points now have a non-test caller. If this set grows
#: again, something was built and never wired, which is the fault this file
#: exists for and which cost four separate findings in one subsystem
#: (`Gate.decide`, `MomentTask`, `pressure=0.0`, `tts_ok=None`) before it did.
CALLER_LESS: set[tuple[str, str]] = set()

#: **THE CALLER MAY LIVE ANYWHERE IN THE PRODUCTION TREE, which my first version got
#: wrong twice.** It searched only `brain/social/` and `mind/`, so `l4.interpret` read as
#: caller-less when its caller is the scheduler job in `brain/mind_loop/loop.py`; and it
#: skipped same-file callers as "internal", so `Gate.decide` read as caller-less when
#: `MomentTask._decide` -- a different class in the same module -- is exactly its
#: production consumer. Both are the population fault this test exists to catch, in the
#: test. The population is now every tracked module under `brain/src` and `mind/src`, and
#: only DIRECT RECURSION is excluded.
ROOTS = (
    Path(moment_mod.__file__).resolve().parents[2],                      # brain/src/brain
    Path(moment_mod.__file__).resolve().parents[4] / "mind" / "src" / "mind",
)


def _modules() -> list[Path]:
    out: list[Path] = []
    for root in ROOTS:
        if root.is_dir():
            out.extend(sorted(p for p in root.rglob("*.py")
                              if "__pycache__" not in p.parts))
    return out


def _calls_in(path: Path) -> set[str]:
    """Every name called in this module, by attribute or bare name.

    A call inside the function of the same name is DIRECT RECURSION and is not a caller;
    everything else counts, including a call from another class in the same module, which
    is how `MomentTask` consumes `Gate.decide`.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf8", errors="replace"))
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                if not isinstance(inner, ast.Call):
                    continue
                func = inner.func
                called = (func.attr if isinstance(func, ast.Attribute)
                          else getattr(func, "id", ""))
                if called and called != node.name:
                    names.add(called)
        elif isinstance(node, ast.Call):
            func = node.func
            called = (func.attr if isinstance(func, ast.Attribute)
                      else getattr(func, "id", ""))
            if called:
                names.add(called)
    return names


def _definers(name: str) -> set[str]:
    """Which module stems DEFINE this entry point, so a caller in the same file counts
    as internal rather than as a consumer."""
    out = set()
    for path in _modules():
        try:
            tree = ast.parse(path.read_text(encoding="utf8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                out.add(path.stem)
    return out


def _imports(path: Path) -> set[str]:
    """Every module name this file imports, by last segment and by alias."""
    try:
        tree = ast.parse(path.read_text(encoding="utf8", errors="replace"))
    except SyntaxError:
        return set()
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name.rsplit(".", 1)[-1])
                if a.asname:
                    out.add(a.asname)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                out.add(node.module.rsplit(".", 1)[-1])
            for a in node.names:
                out.add(a.name)
                if a.asname:
                    out.add(a.asname)
    return out


def test_every_designed_entry_point_has_a_NON_TEST_caller():
    """And the caller-less set is pinned, so wiring one reds this test.

    **A CALLER MUST IMPORT THE DEFINER, which my first two versions did not require and
    which made the answer wrong in BOTH directions.** Matching a bare name over the tree
    reported `moment.note` as called by `becoming`, `playback`, `server`, `session`, `taste`
    and `telemetry` -- every one of them a DIFFERENT `note` (`taste.note`, `people.note`, a
    logger's) -- and `moment.decide` as called by `binder` and `engine` for the same reason.
    A name is not a function, which is the grep-one-spelling fault inverted: too loose
    instead of too narrow. So a call counts only from a module that imports the defining
    module, by name or alias, or from the definer itself.
    """
    found: set[tuple[str, str]] = set()
    report: dict[str, list[str]] = {}
    for stem, name in sorted(DESIGNED):
        callers = [p.stem for p in _modules()
                   if name in _calls_in(p)
                   and (p.stem == stem or stem in _imports(p))]
        report[f"{stem}.{name}"] = sorted(callers)
        if not callers:
            found.add((stem, name))
    assert found == CALLER_LESS, (
        f"caller-less entry points {sorted(found)} against the pinned "
        f"{sorted(CALLER_LESS)}; callers found: {report}")


def test_the_PIN_ITSELF_is_a_real_statement_about_the_tree():
    """A pin over a population of zero would pass for ever, so the population is asserted
    and so is the fact that most entry points DO have callers."""
    modules = _modules()
    assert len(modules) > 30, f"only {len(modules)} modules walked"
    assert ("moment", "decide") in DESIGNED
    #: `decide`'s production caller IS `moment.py` -- `MomentTask._decide` calling
    #: `self._gate.decide` -- so a same-module call counts; and `l4.interpret`'s caller is
    #: the scheduler job in `brain/mind_loop/loop.py`, which is why the population is the
    #: whole production tree and not `social/` alone.
    assert "moment" in _definers("decide")
    assert _definers("perform") == {"perform"}
    assert any(p.stem == "loop" for p in _modules()), \
        "brain/mind_loop is outside the population, so a scheduler-registered caller is "\
        "invisible -- the fault this test was written with"
