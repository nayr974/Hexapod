"""TASK 153 C: Tier A's port is READ FROM THE ENGINE, never remembered.

THE FAULT, AND WHY IT IS NOT A TYPO. `tests/rules/test_context.py:78` carried
`TIER_A_BASE = "http://127.0.0.1:8000"` -- task 08's address. The engine has
served on `--port 18300` since task 28. Four `live` tests in that file probed
`:8000/health`, got a connect refusal in about 3 ms, and skipped saying

    Tier A is not answering at http://127.0.0.1:8000/health

which is TRUE of `:8000` and carries no information about the engine at all.
So four of the receipt's 22 skips have been reported as CONDITIONAL -- the
`live` marker's contract is "skips itself when the engine is down, which is
the contract that marker already has" -- while in fact being UNREACHABLE for
as long as that constant has been wrong. Measured 2026-10-10 with Tier A up
and `VLLM::Worker` holding ~82-88 GiB: `:8000` -> `000`, `:18300` -> `200`.

THE WRONG-PORT TRAP, THREE TIMES PAID FOR. `:18802` for TTS cost an hour;
a probe nearly reported two live services dead on a `000`; and
`tools/quiet_gate.py` clause 3 exists for the 2026-09-26 instance
("a probe of `:8000` against an engine serving on `--port 18300` was nearly
reported as a dead engine").

**WHAT THIS FILE IS FOR, AND IT IS NOT "THE FOUR TESTS PASS".** With the
engine up those four now run; with it down they skip. A test asserting that
they PASS while the engine happens to be up is an instrument that cannot fail
in the direction that matters -- so what is pinned here is THE RESOLVER:

  1. the port comes OUT OF AN ARGV and is not a literal, driven with an argv
     carrying a port that is neither the old wrong one nor the live one, so
     neither remembered value can satisfy it;
  2. an argv that cannot be read is a SKIP WITH A REASON ABOUT THE ENGINE and
     never a fall-back to a remembered port -- the engine-down arm, driven by
     substituting the reader rather than by stopping anything;
  3. no module global in `test_context.py` holds a Tier A URL on the old
     port, checked as a VALUE scan over the module's namespace and not as a
     text scan, because a text scan reddens on its own docstring (a fault
     earned 2026-10-09).

NOTHING HERE DIALS ANYTHING and nothing here calls the live `docker`: the
reader is substituted in every arm. `tier_a_url_from_argv` is a pure function
over a token list by construction, and its own table of captured argv samples
lives in `tests/test_quiet_gate.py`.
"""

from __future__ import annotations

import ast
import importlib.util
import inspect
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

#: `tests/rules/test_context.py`, the module these pins are about.
TEST_CONTEXT = REPO / "tests" / "rules" / "test_context.py"

#: The fixture string the three cited sites in `test_context.py` pass into
#: `tier_a_counter`. Nothing dials it -- there is no host called `stub` -- and
#: that is the whole reason ARM 3 allows it where it forbids a loopback URL on
#: the same port.
#:
#: SPELLED PLAINLY SINCE 2026-10-16, and the comment that used to stand here
#: is deleted rather than reworded because it was FALSE: it claimed the
#: construction `"http://stub:" + str(4 * 2000)` kept "this file's own source"
#: from carrying a copy of the string its citation pin searches for, while
#: ARM 3's docstring below spells the string in plain prose, and the pin scans
#: `test_context.py` anyway, so a copy here could never have mattered. A
#: comment asserting a property its own file does not have is the fault this
#: module's docstring names in its third clause. `bad_port` in ARM 3 is a
#: DIFFERENT case and keeps its construction: that scan reads values out of a
#: namespace this process has imported, and a loopback literal written here
#: would be a value in it.
STUB_URL = "http://stub:8000"

#: ARM 3b's HAND-WRITTEN side: the three test functions in `test_context.py`
#: that pass `STUB_URL` into `tier_a_counter`. Spelled by NAME, because a name
#: survives a reflow of that file and a line number does not -- this pin was
#: anchored to three integers until 2026-10-16 and an edit one file away
#: reddened it twice. Written out HERE so the arm compares a reading of
#: `test_context.py` against a literal of this file's own, and never against a
#: second copy of the same reading.
#:
#: A TUPLE AND COMPARED AS A SORTED MULTISET, not a set: a set would collapse
#: two sites inside one function into one name and agree with itself about
#: three, which is the one case `CITED_STUB_SITE_COUNT` is here to catch. Kept
#: as two non-redundant readings in both directions.
CITED_STUB_SITE_FUNCTIONS = (
    "test_token_counter_falls_back_when_the_template_demands_a_user_turn",
    "test_token_counter_sends_the_user_turn_to_a_template_that_would_not_need_it",
    "test_the_calibration_probe_carries_no_tools_so_the_tool_block_is_not_subtracted",
)

#: And the COUNT, as its own literal and deliberately NOT
#: `len(CITED_STUB_SITE_FUNCTIONS)`: a length taken from that tuple would move
#: with it instead of pinning it, and the two have to be able to disagree.
CITED_STUB_SITE_COUNT = 3

#: Reported in place of a function name when a stub site has no enclosing
#: `def test_*` -- at module level, or inside a plain helper. A name is how
#: this pin cites a site, so a site that has no name must come back as
#: something that REDS the comparison, never as nothing: a dropped site is a
#: silent zero, which is the fault family the whole file is written against.
NO_TEST_FUNCTION = "<no enclosing def test_*>"


def load_test_context():
    """`test_context.py` as a module object, loaded BY PATH.

    By path because `tests/` has no `__init__.py` (`--import-mode=importlib`),
    the same reason `CONFTEST` above is loaded that way. One loader, used by
    every arm that needs the module: two spellings of this would be two things
    to keep in step.
    """
    spec = importlib.util.spec_from_file_location(
        "test_context_under_scan", TEST_CONTEXT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

#: The resolver under test, loaded the way the suite loads it: through
#: `tests/conftest.py`, which is where the one loader lives. Loaded by path
#: here because `tests/` has no `__init__.py` (`--import-mode=importlib`).
_spec = importlib.util.spec_from_file_location(
    "hexapod_tests_conftest_under_test", REPO / "tests" / "conftest.py")
assert _spec is not None and _spec.loader is not None
CONFTEST = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CONFTEST)

#: A REAL captured argv, trimmed to the tokens the parser reads, with the port
#: replaced by one that is NEITHER the old wrong port NOR the live one. That
#: is the point: 19999 cannot be produced by remembering anything.
ARGV_19999 = [
    "/usr/bin/python3", "-m", "vllm.entrypoints.openai.api_server",
    "--model", "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
    "--served-model-name", "qwen3.8-flash-next",
    "--gpu-memory-utilization", "0.700",
    "--host", "127.0.0.1", "--port", "19999",
]


def test_the_port_comes_out_of_the_argv_and_not_out_of_a_literal(monkeypatch):
    """ARM 1. The resolver is handed an argv on 19999 and must answer 19999.

    19999 is neither `8000` (the constant that was wrong) nor `18300` (the
    port it is wrong about), so NO remembered value passes this -- which is
    the difference between this test and one that asserts `18300`.
    """
    gate = CONFTEST.load_quiet_gate()
    monkeypatch.setattr(gate, "read_engine_argv",
                        lambda container, timeout: (ARGV_19999, "a captured argv"))

    base, how = CONFTEST.tier_a_base_from_the_engine()

    assert base == "http://127.0.0.1:19999", base
    # And the reason carries the argv TOKEN COUNT beside the port, clause 3's
    # own shape, so a blind read announces itself.
    assert f"{len(ARGV_19999)} argv tokens" in how, how
    assert "--port 19999" in how, how


def test_a_second_argv_moves_the_answer_with_it(monkeypatch):
    """ARM 1b, the control for ARM 1: the same resolver, a different argv, a
    different answer. One fixed argv could be satisfied by a constant that
    happened to equal it; two cannot."""
    gate = CONFTEST.load_quiet_gate()
    other = [*ARGV_19999[:-1], "20001"]
    monkeypatch.setattr(gate, "read_engine_argv",
                        lambda container, timeout: (other, "a captured argv"))
    assert CONFTEST.tier_a_base_from_the_engine()[0] == "http://127.0.0.1:20001"


@pytest.mark.parametrize(
    ("host", "expected"),
    [("0.0.0.0", "http://127.0.0.1:19999"),       # noqa: S104 - the argv's own token
     ("::", "http://[::1]:19999"),
     ("127.0.0.2", "http://127.0.0.2:19999")])
def test_the_host_comes_out_of_the_argv_too(monkeypatch, host, expected):
    """The HOST is read the same way, and an every-interface bind is probed on
    loopback because that is where this box's own consumer reaches it. Not a
    new rule: `tier_a_url_from_argv`'s, exercised through this resolver so the
    wiring between them is what is checked."""
    gate = CONFTEST.load_quiet_gate()
    argv = [*ARGV_19999]
    argv[argv.index("--host") + 1] = host
    monkeypatch.setattr(gate, "read_engine_argv",
                        lambda container, timeout: (argv, "a captured argv"))
    assert CONFTEST.tier_a_base_from_the_engine()[0] == expected


def test_an_unreadable_argv_is_a_reason_and_never_a_remembered_port(monkeypatch):
    """ARM 2, THE ENGINE-DOWN ARM, driven without stopping the engine.

    "I could not find it" and "it is not running" are different answers
    (`EngineArgvUnreadable`, task 99 G.1). Either way the resolver must return
    `None` and a reason NAMING THE ARGV READ -- and it must NOT fall back to
    18300, because a fallback is how a wrong port becomes a dead engine.

    Substituting `read_engine_argv` is what makes this arm takeable at all:
    stopping the engine to drive it would cost a nine-minute Tier A outage
    (measured, `docs/results/130-phase-a-arming.md`), and this session may not
    stop it.
    """
    gate = CONFTEST.load_quiet_gate()
    monkeypatch.setattr(
        gate, "read_engine_argv",
        lambda container, timeout: (None, "docker inspect qwen38-flash: exit 1: No such object"))

    base, how = CONFTEST.tier_a_base_from_the_engine()

    assert base is None
    assert "argv could not be read" in how, how
    assert "docker inspect" in how, how
    # THE WHOLE POINT: no remembered port anywhere in the answer.
    assert "18300" not in how and "8000" not in how, how


def test_an_argv_with_no_port_fails_rather_than_defaulting(monkeypatch):
    """ARM 2b. The argv WAS read and carries no `--port`. That is a third
    state and it is not "the engine is down": the reason says the argv was
    read, gives the token count, and still refuses to supply a port. vLLM's
    own default is not evidence about this engine."""
    gate = CONFTEST.load_quiet_gate()
    argv = [t for t in ARGV_19999 if t not in ("--port", "19999")]
    monkeypatch.setattr(gate, "read_engine_argv",
                        lambda container, timeout: (argv, "a captured argv"))

    base, how = CONFTEST.tier_a_base_from_the_engine()

    assert base is None
    assert "no usable port" in how, how
    assert f"{len(argv)} tokens" in how, how
    assert "18300" not in how and "8000" not in how, how


def test_no_module_global_in_test_context_holds_the_old_tier_a_port():
    """ARM 3, THE REGRESSION PIN, and it is a VALUE scan on purpose.

    A text scan over the file would match this test's own docstring and the
    comment in `test_context.py` that explains the fix -- the "prose scan
    reddening on its own docstring" fault, earned 2026-10-09. So this reads
    the module's NAMESPACE: every string global, and every string inside a
    tuple/list/dict global, must not be a Tier A URL on the old port.

    `http://stub:8000` is explicitly ALLOWED and that is deliberate. Three
    tests in `test_context.py` --

      * `test_token_counter_falls_back_when_the_template_demands_a_user_turn`
      * `test_token_counter_sends_the_user_turn_to_a_template_that_would_not_need_it`
      * `test_the_calibration_probe_carries_no_tools_so_the_tool_block_is_not_subtracted`

    -- pass it into `tier_a_counter` as a FIXTURE string that is never
    dialled, and changing those would be the fixture-versus-dialled-default
    confusion that cost a whole sweep on task 147. The pin is about LOOPBACK,
    which is the only thing a probe can reach.

    THOSE THREE NAMES ARE MACHINE-CHECKED by the arm below, which parses
    `test_context.py` with `ast`, takes every `tier_a_counter` call whose
    first argument is the stub literal, and asserts the `def test_*` those
    calls sit in EQUAL -- as a sorted multiset -- to
    `CITED_STUB_SITE_FUNCTIONS`, and their number equal to
    `CITED_STUB_SITE_COUNT`. Both of those are literals of this file, so the
    equality is a reading against a hand-written claim and not against
    itself. It also asserts each of the three names is defined exactly once in
    that file, because a citation by name is worth no more than the name's
    uniqueness, and that this docstring still spells all three.

    **WRONG WHEN WRITTEN, 2026-10-09**: `:1960`, `:1992` and `:2054`,
    eighty-eight lines off, against a pre-final draft of `test_context.py`,
    and two of the three in the abbreviated `:NNNN` form, so a reader could
    not even tell what file they were in.

    **RENUMBERED +8 ON 2026-10-13 BY 147 B.2, WHICH MOVED THEM RATHER THAN
    FOUND THEM WRONG** (`:2059`/`:2091`/`:2153` -> `:2067`/`:2099`/`:2161`).
    That commit gave `test_main_turns_the_refusal_into_a_named_exit_1` two
    fixture tier URLs -- eight lines, well above these three -- because
    `config_from` now refuses an unset `BRAIN_TIER_*_URL` before `serve` is
    reached.

    **RENUMBERED +1 ON 2026-10-16 BY 204** (`:2067`/`:2099`/`:2161` ->
    `:2068`/`:2100`/`:2162`), when 204 rewrapped a docstring about fifteen
    hundred lines ABOVE these three -- the live-run output path moving out of
    `bench/` -- and it gained one line. Nothing about the sites changed; the
    pin was red in five gates and gx10-2 corrected the integers by hand
    (`2c56b5f4`). Each move is recorded rather than quietly fixed because a
    corrected citation with no note is indistinguishable from one that was
    always right, and the record would then lose the fact that this arm is
    what caught it. It did its job three times.

    **RE-ANCHORED FROM LINE NUMBERS TO THE AST ON 2026-10-16**, which is why
    the citation above is three names and no longer three integers. THE TRADE,
    and it was gx10-2's constraint when the repair was handed over: a reflow
    of `test_context.py` now reds NOTHING, because a function name does not
    move when a line above it does; a FOURTH site still reds, on the literal
    count as well as on the name multiset; and a RENAME of one of these three
    still reds, which is right -- a citation to a name that is gone is as stale as
    one to a line that moved. What is given up is having the line numbers in
    this prose, so the arm below prints the sites' CURRENT lines in its own
    failure message: a reader who needs them gets them from the measurement
    instead of from a sentence that cannot stay true.
    """
    module = load_test_context()

    # Built from parts, so this file's own source carries no literal to match.
    bad_port = ":" + str(4 * 2000)
    loopback = ("127.0.0.1", "localhost", "0.0.0.0", "[::1]")   # noqa: S104

    def offenders(name, value, path=""):
        if isinstance(value, str):
            if bad_port in value and any(h in value for h in loopback):
                yield f"{name}{path} = {value!r}"
        elif isinstance(value, (tuple, list)):
            for i, v in enumerate(value):
                yield from offenders(name, v, f"{path}[{i}]")
        elif isinstance(value, dict):
            for k, v in value.items():
                yield from offenders(name, v, f"{path}[{k!r}]")

    found = [m for name, value in vars(module).items()
             if not name.startswith("__")
             for m in offenders(name, value)]
    assert found == [], (
        "a Tier A URL on the old port is back in a module global of "
        f"test_context.py: {found}. The port comes from the engine's argv "
        "through the `tier_a_base` fixture; a literal is the fault.")

    # AND THE SCAN IS SEEN TO FAIL, against a global this test plants itself.
    module.__dict__["_PLANTED_FOR_THE_CONTROL"] = "http://127.0.0.1:8000"
    planted = [m for name, value in vars(module).items()
               if not name.startswith("__")
               for m in offenders(name, value)]
    assert planted, ("the scan found nothing in a namespace that now holds "
                     "exactly the thing it looks for, so its empty result "
                     "above means nothing")


def callee_name(func):
    """The NAME a call is spelled with: `f(...)` -> `"f"`, `m.f(...)` -> `"f"`.

    `None` for anything else -- a call of a subscript, or of another call --
    which is not `tier_a_counter` under any spelling either way.
    """
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def stub_sites_by_function(source):
    """Every `tier_a_counter(<the stub literal>, ...)` call in `source`, as
    `(line number, enclosing function name)` pairs, found by PARSING.

    THIS IS THE SEMANTIC CLAIM ARM 3'S PROSE MAKES, and it is the whole reason
    the anchor is an AST and not a grep. `test_context.py` spells
    `tier_a_counter` FOURTEEN times (measured 2026-10-16, anchored grep):
    four imports -- one at module level, three inside tests -- one mention in
    a docstring, and NINE calls. Six of those nine pass `tier_a_base`, the
    fixture that reads Tier A's port out of the engine's own argv; three pass
    the stub string. A text scan for the string finds the three but cannot say
    they are arguments of that call; a text scan for `tier_a_counter` counts
    all fourteen, five of which are not calls at all. Only the parse separates
    them, and that separation is what ARM 3's allowance is about.

    THE NAME REPORTED IS THE OUTERMOST ENCLOSING `def test_*`, not the
    innermost `def`. That is not fastidiousness: nested helper names in
    `test_context.py` are REUSED, measured 2026-10-16 by an AST census of all
    109 of its definitions -- `get` four times, `query` four times, `handler`
    three times, `__init__` three times, none of them at module level. A site
    landing inside a nested `handler` would, under an innermost anchor, be
    cited to a name that names three things, and this arm would pass while
    pointing at nothing a reader could find. The outermost `def test_*` is a
    name pytest can collect and `ARM 3b` asserts is defined exactly once.

    A site with NO enclosing `def test_*` -- at module level, or inside a
    plain helper -- comes back as `NO_TEST_FUNCTION`, which reds the
    comparison. It is not dropped, because a dropped site is a silent zero.

    THREE KNOWN BLIND SPOTS, and they are blind spots and not bugs because
    every one of them fails toward RED -- the site vanishes, the count falls
    to two, and the arm says so. They are PLANTED in ARM 3b's control, with
    comments, so the boundary is found in the test rather than in a receipt:

      1. the stub URL must be the FIRST POSITIONAL argument. `base=<stub>` is
         invisible.
      2. it must be a plain literal in argument position. `tier_a_counter(
         SOME_CONST, ...)` with `SOME_CONST = "<the stub>"` is a real fourth
         site this cannot see; so is a string built from parts.
      3. the callee must be SPELLED `tier_a_counter`, as a bare name or as an
         attribute (`tokenizer.tier_a_counter(...)` IS found -- see
         `callee_name`). An `import ... as` ALIAS is not: the call then spells
         another name and nothing in the AST ties it back without resolving
         imports. `test_context.py` imports the symbol four times today (once
         at module level, three times inside tests) and aliases it none, so
         this is a live risk rather than a present fault.
    """
    sites = []

    def walk(node, stack):
        for child in ast.iter_child_nodes(node):
            if (isinstance(child, ast.Call)
                    and callee_name(child.func) == "tier_a_counter"
                    and child.args
                    and isinstance(child.args[0], ast.Constant)
                    and child.args[0].value == STUB_URL):
                anchor = next((n for n in stack if n.startswith("test_")),
                              NO_TEST_FUNCTION)
                sites.append((child.lineno, anchor))
            inner = (
                [*stack, child.name]
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                else stack)
            walk(child, inner)

    walk(ast.parse(source), [])
    return sorted(sites)


def def_name_census(source):
    """Every `def` name in `source`, as `{name: (at module level, anywhere)}`.

    ARM 3b cites a site by the name of the test it sits in, and NAMING A SITE
    ASSERTS ITS COUNT FIRST: a name that is defined twice cites two things and
    identifies neither. `(1, 1)` is the only reading that makes a citation
    mean one place in the file.

    Counted by parse rather than by an anchored `^def ` grep because a grep
    sees only column zero, which is exactly the nested redefinitions that
    make this check worth having.
    """
    tree = ast.parse(source)
    total = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            total[node.name] = total.get(node.name, 0) + 1
    module_level = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            module_level[node.name] = module_level.get(node.name, 0) + 1
    return {name: (module_level.get(name, 0), count)
            for name, count in total.items()}


def test_the_cited_stub_sites_are_the_functions_that_pass_the_stub_url():
    """ARM 3b. THE CITATION IN ARM 3'S DOCSTRING IS CHECKED, NOT PROSE.

    A `file:line` nobody verifies goes stale and says nothing when it does,
    which is exactly what happened here: the first version of ARM 3's
    docstring cited `:1960`, `:1992` and `:2054`, eighty-eight lines off,
    written against a pre-final draft of `test_context.py`, and no gate in the
    suite could tell -- the citation is the ONE part of ARM 3 that was prose.

    THIS ARM USED TO PARSE THREE INTEGERS back out of that docstring and
    assert them equal to the lines carrying the string. The equality was true
    and it was anchored to the wrong thing: ANY edit above the sites reddened
    it, and two did -- 147 B.2 on 2026-10-13 and 204 on 2026-10-16, the second
    for a rewrap fifteen hundred lines away, red in five gates, fixed by hand.
    Since 2026-10-16 the anchor is the parse: a site is
    `tier_a_counter(<the stub literal>, ...)` and the citation is the name of
    the outermost `def test_*` it sits in.

    TWO HAND-WRITTEN FACTS, ONE READING, AND THEY ARE NOT ONE FACT TWICE.
    `CITED_STUB_SITE_FUNCTIONS` and `CITED_STUB_SITE_COUNT` are literals of
    this file; the sites come out of `test_context.py`. An equality between
    two halves of ONE AST walk agrees with itself whatever the file says --
    the `REFLECTIVE_SOURCES` shape -- so neither side of either equality here
    is derived from the other. The names are compared as a SORTED MULTISET and
    the count is written out as `3` rather than as
    `len(CITED_STUB_SITE_FUNCTIONS)`, and those two choices are what make the
    pair non-redundant in both directions: a fourth site in a NEW function
    reds the names, a fourth site INSIDE one of the three cited functions reds
    the count and leaves a set of names agreeing with itself, and a multiset
    reds on it too.

    AND A NAME IS WORTH NO MORE THAN ITS UNIQUENESS, so each cited name must
    be defined exactly once at module level and once anywhere. This is not
    hypothetical in that file: an AST census of its 109 definitions on
    2026-10-16 found `get` four times, `query` four times, `handler` and
    `__init__` three times each, every one of them NESTED. A citation to a
    name that names three things identifies nothing, and the arm would pass
    while pointing nowhere. All three cited names read `(1, 1)` today; the
    assertion is there for the day one does not.

    EQUALITY, NOT CONTAINMENT, which is the trade gx10-2 set when this repair
    was handed over: **a fourth site reds on the integer and on the name
    multiset, a moved site reds on nothing.** Containment would buy the second
    and lose the first, and noticing a fourth site is most of what this pin is
    for.

    AND THE FINDER IS SEEN TO WORK BEFORE IT IS BELIEVED, against synthetic
    sources written below rather than against the file under scan, and through
    THE SAME ENTRY POINT the real assertion uses -- `stub_sites_by_function`
    takes source text in both cases, so the control cannot certify a code path
    the real reading never takes. The control is shown both halves of itself:
    four sites it MUST find (including one nested inside a `handler`, the name
    that really is defined three times, and one spelled as an ATTRIBUTE, which
    a bare-`ast.Name` matcher would be blind to), and five it must NOT count
    -- the `tier_a_base` fixture, a call of another name, and the three KNOWN
    BLIND SPOTS of `stub_sites_by_function` planted with comments naming them
    as such. A check shown only the cases it must reject has been shown half
    of itself; a finder that silently returned nothing would satisfy every
    count-shaped claim about absence forever, which is the fault family this
    file exists to refuse and the reason ARM 3 plants
    `_PLANTED_FOR_THE_CONTROL` in a namespace it has just scanned.

    The synthetic sources interpolate `STUB_URL` rather than spelling the
    string, so the control searches for the SAME needle the real assertion
    does; a control carrying its own copy would certify a different search.
    """
    # (1) THE CONTROL FIRST, through the same entry point as the real reading.
    must_find = [
        "test_one_passes_it_plainly",
        "test_two_passes_it_with_keywords",
        "test_three_hides_its_site_in_a_handler",
        "test_four_spells_the_callee_as_an_attribute",
    ]
    synthetic = (
        # ---- the four sites the finder MUST report, in line order ----
        "def test_one_passes_it_plainly():\n"
        f"    n = tier_a_counter({STUB_URL!r}, 'm')\n"
        "\n\n"
        "def test_two_passes_it_with_keywords():\n"
        f"    n = tier_a_counter({STUB_URL!r}, 'm', enable_thinking=False)\n"
        "\n\n"
        # Nested, and nested inside `handler` -- a name test_context.py really
        # does define three times. The site must be cited to the TEST.
        "def test_three_hides_its_site_in_a_handler():\n"
        "    def handler():\n"
        f"        return tier_a_counter({STUB_URL!r}, 'm')\n"
        "    return handler\n"
        "\n\n"
        # An ATTRIBUTE spelling, which `callee_name` resolves. A matcher that
        # accepted only a bare `ast.Name` is BLIND here and reports three.
        "def test_four_spells_the_callee_as_an_attribute():\n"
        f"    n = tokenizer.tier_a_counter({STUB_URL!r}, 'm')\n"
        "\n\n"
        # ---- and the known-negatives, every one planted on purpose ----
        # THE REAL DISTINCTION, and the one the parse is here to draw: the
        # fixture, which reads Tier A's port out of the engine's own argv. Six
        # calls in test_context.py look like this and none may be counted.
        "def test_live_takes_the_fixture(tier_a_base):\n"
        "    n = tier_a_counter(tier_a_base, 'm')\n"
        "\n\n"
        # A different callee entirely.
        "def test_a_call_of_another_name():\n"
        f"    n = other_counter({STUB_URL!r}, 'm')\n"
        "\n\n"
        # KNOWN BLIND SPOT 1: not the first positional argument.
        "def test_a_keyword_argument_is_not_seen():\n"
        f"    n = tier_a_counter('m', base={STUB_URL!r})\n"
        "\n\n"
        # KNOWN BLIND SPOT 2: a named constant in argument position. This is a
        # GENUINE stub site that the parse cannot see without resolving the
        # name, and it is the most plausible of the three to appear for real.
        # Accepted because it fails toward RED -- the site vanishes, the count
        # falls to two and the first assertion below says so -- never toward a
        # false green.
        f"SOME_CONST = {STUB_URL!r}\n"
        "\n\n"
        "def test_a_named_constant_is_not_seen():\n"
        "    n = tier_a_counter(SOME_CONST, 'm')\n"
        "\n\n"
        # KNOWN BLIND SPOT 3: an `import ... as` alias. The call then spells
        # another name and nothing in the tree ties it back without resolving
        # imports. test_context.py imports the symbol four times and aliases
        # it none, so this is a live risk and not a present fault.
        "from brain.context.tokenizer import tier_a_counter as tac\n"
        "\n\n"
        "def test_an_aliased_callee_is_not_seen():\n"
        f"    n = tac({STUB_URL!r}, 'm')\n"
    )
    control = stub_sites_by_function(synthetic)
    assert [name for _, name in control] == must_find, (
        f"the finder read {control} out of a nine-function source holding four "
        f"sites it must find and five it must not. Expected {must_find}. "
        "Until it reports those four and only those four, its verdict about "
        "test_context.py below is worth nothing: an empty finder satisfies an "
        "equality by emptiness, the fixture call and the foreign callee are "
        "what the parse exists to exclude, and the attribute spelling is the "
        "half a bare-name matcher would silently miss.")
    assert all(line > 0 for line, _ in control), control

    # (1b) AND THE SENTINEL IS EXERCISED, on its own source. A site with no
    #      enclosing `def test_*` has to come back NAMED and red rather than
    #      dropped, or the finder's claim not to drop anything is untested.
    orphans = stub_sites_by_function(
        f"n = tier_a_counter({STUB_URL!r}, 'm')\n"
        "\n\n"
        "def helper():\n"
        f"    return tier_a_counter({STUB_URL!r}, 'm')\n")
    assert [name for _, name in orphans] == [NO_TEST_FUNCTION] * 2, (
        f"a module-level stub site and one inside a plain helper came back as "
        f"{orphans}; both must be {NO_TEST_FUNCTION!r}, which reds the "
        "comparison. If either were dropped the count below would fall "
        "silently and read like an absence.")

    # (2) THE REAL READING, by parse and not by line.
    source = TEST_CONTEXT.read_text(encoding="utf-8")
    sites = stub_sites_by_function(source)
    where = ", ".join(f"{name} (line {line})" for line, name in sites)
    assert len(sites) == CITED_STUB_SITE_COUNT, (
        f"{TEST_CONTEXT} passes {STUB_URL!r} into `tier_a_counter` at "
        f"{len(sites)} sites, not the {CITED_STUB_SITE_COUNT} ARM 3 cites: "
        f"{where}. A fourth site is the thing this equality exists to notice, "
        "including a fourth inside one of the three functions already cited: "
        "read it, decide whether it is a fixture string like the other three "
        "or an address something will dial, and only then raise "
        "`CITED_STUB_SITE_COUNT` and add its function to "
        "`CITED_STUB_SITE_FUNCTIONS`.")
    assert sorted(name for _, name in sites) == sorted(
            CITED_STUB_SITE_FUNCTIONS), (
        f"the stub sites in {TEST_CONTEXT} sit in "
        f"{sorted(name for _, name in sites)}; ARM 3 cites "
        f"{sorted(CITED_STUB_SITE_FUNCTIONS)}. The sites are at {where}. "
        "Compared as a sorted multiset, so a repeat counts: a name that no "
        "longer matches is a RENAME or a relocated site, never a reflow -- "
        "correct `CITED_STUB_SITE_FUNCTIONS` and ARM 3's docstring together, "
        "because the two are the citation and they are checked against each "
        "other below.")

    # (2b) AND EACH CITED NAME NAMES EXACTLY ONE THING. Naming a site asserts
    #      its count first: a name defined twice cites two places and
    #      identifies neither, and this arm would pass while pointing nowhere.
    census = def_name_census(source)
    ambiguous = {n: census.get(n, (0, 0)) for n in CITED_STUB_SITE_FUNCTIONS
                 if census.get(n, (0, 0)) != (1, 1)}
    assert ambiguous == {}, (
        f"{TEST_CONTEXT} does not define each name ARM 3 cites exactly once "
        f"at module level and once anywhere: {ambiguous}, read as "
        "(module level, anywhere). All three read (1, 1) on 2026-10-16, when "
        "a census of that file's 109 definitions also found `get` and `query` "
        "four times each and `handler` and `__init__` three times each, all "
        "nested -- so a duplicate name here is a real shape, not a "
        "hypothetical, and a citation to one is worth nothing. Fix the name "
        "before trusting the two equalities above.")

    # (3) AND THE STRING APPEARS NOWHERE ELSE IN THAT FILE. A second,
    #     INDEPENDENT reading -- a text scan, not the parse -- and it is the
    #     half the old line-number equality bought that the parse alone would
    #     drop: a stub URL in a comment, or one reached through any of the
    #     three blind spots above, leaves the AST count at three and moves
    #     this. It is a COUNT and not a set of line numbers, so a reflow
    #     cannot move it.
    carry = [i for i, line in enumerate(source.splitlines(), 1)
             if STUB_URL in line]
    assert len(carry) == CITED_STUB_SITE_COUNT, (
        f"{len(carry)} lines of {TEST_CONTEXT} carry {STUB_URL!r} -- lines "
        f"{carry} -- but {len(sites)} of them are first arguments of "
        f"`tier_a_counter`: {where}. The two readings have to agree at "
        f"{CITED_STUB_SITE_COUNT}; where they differ the string is somewhere "
        "the parse cannot see it as a fixture argument, which is the "
        "ambiguity ARM 3's allowance is written to exclude.")

    # (4) AND ARM 3'S PROSE STILL HAS TO AGREE WITH THE PIN. This is what the
    #     line-number version bought and it is not given up: the docstring is
    #     where a reader looks, so every cited name must be named in it, and
    #     no `file:line` citation may creep back in -- nothing verifies one of
    #     those any more, which is why they moved out.
    doc = test_no_module_global_in_test_context_holds_the_old_tier_a_port.__doc__
    assert doc, "ARM 3's docstring is where the citation lives"
    unnamed = sorted(n for n in CITED_STUB_SITE_FUNCTIONS if n not in doc)
    assert unnamed == [], (
        f"ARM 3's docstring does not name {unnamed}, so its prose and this "
        "pin disagree about which sites may carry the stub URL. The pin is "
        "the citation of record; the prose has to read like it, or the next "
        "reader is back to trusting a sentence.")
    stale = re.findall(r"test_context\.py:(\d+)", doc)
    assert stale == [], (
        f"ARM 3's docstring carries a live `file:line` citation again: "
        f"{stale}. The citation moved to function names on 2026-10-16 exactly "
        "because nothing can keep a line number true across a reflow of "
        "test_context.py, and nothing in this suite checks these -- write a "
        "line number only as a bare `:NNNN` inside the dated history, where "
        "it records where a site WAS and claims nothing about where it is.")


def test_every_live_test_in_test_context_takes_the_engine_resolved_fixture():
    """ARM 4, AND ITS HEALTHY VALUE IS A COUNT THAT HAD TO MOVE.

    ARM 3 is ABSENCE-shaped: it scans for the old port and expects
    `found == []`, and an empty namespace, a renamed module or a loader that
    silently read nothing would each satisfy it (which is why it plants its
    own control). This arm reads a COUNT instead, and the count has a history
    anyone can check: **0** before task 153 C, **4** after it (four of the
    five `live` tests converted; the fifth still carried its own
    `LIVE_TIER_A_BASE` with a second hard-coded port in its default), and
    **5** now.

    THE DENOMINATOR IS ASSERTED ON PURPOSE. Without `len(live) == 5` the
    resolved count passes BY SUBTRACTION: delete a `live` test that does not
    take the fixture and the assertion goes green while the coverage went
    down. A new `live` test in `test_context.py` therefore reds this arm, and
    that is the intended cost -- one number to raise, in exchange for the
    fixture being the only way Tier A's address can arrive.
    """
    module = load_test_context()

    live = {name: fn for name, fn in vars(module).items()
            if name.startswith("test_") and callable(fn)
            and any(m.name == "live" for m in getattr(fn, "pytestmark", ()))}
    assert len(live) == 5, (
        f"test_context.py holds {len(live)} `live` tests, {sorted(live)}; the "
        "denominator is pinned so the next assertion cannot be satisfied by "
        "deleting a test instead of converting it")

    resolved = {n for n, fn in live.items()
                if "tier_a_base" in inspect.signature(fn).parameters}
    assert len(resolved) == 5, (
        "every `live` test in test_context.py takes Tier A's address from the "
        "`tier_a_base` fixture, which reads it out of the engine's own argv; "
        f"these {len(live) - len(resolved)} do not: "
        f"{sorted(set(live) - resolved)}")


def test_the_fixture_skips_rather_than_dialling_when_the_argv_is_unreadable(
        monkeypatch, pytestconfig):
    """The fixture's own behaviour, which is what the four `live` tests see:
    an unreadable argv is a `Skipped`, and the message is about the engine.

    Driven through the fixture FUNCTION rather than by requesting the fixture,
    because requesting it would make this test skip too -- and a test that
    skips is not a receipt.
    """
    gate = CONFTEST.load_quiet_gate()
    monkeypatch.setattr(gate, "read_engine_argv",
                        lambda container, timeout: (None, "docker inspect: unavailable"))
    # THE ACCESSOR IS VERSION-DEPENDENT and is read, not remembered: pytest 9
    # wraps a fixture in `FixtureFunctionDefinition` and exposes the body as
    # `_get_wrapped_function()`; pytest 8 and earlier used
    # `__pytest_wrapped__.obj`. `__wrapped__` is on both. Asserted so a pytest
    # upgrade that moves it fails HERE with a clear message rather than making
    # this arm silently unexercised.
    fixture = CONFTEST.tier_a_base
    fn = getattr(fixture, "__wrapped__", None)
    if fn is None:                                     # pragma: no cover
        getter = getattr(fixture, "_get_wrapped_function", None)
        fn = getter() if getter is not None else fixture.__pytest_wrapped__.obj
    assert callable(fn), (
        f"could not reach the fixture's body on pytest "
        f"{pytest.__version__}: {type(fixture).__name__} exposes "
        f"{[a for a in dir(fixture) if 'wrap' in a or 'func' in a]}")
    with pytest.raises(pytest.skip.Exception) as excinfo:
        fn()
    message = str(excinfo.value)
    assert "argv could not be read" in message, message
    assert "18300" not in message and "8000" not in message, message
