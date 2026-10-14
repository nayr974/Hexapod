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

import importlib.util
import inspect
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

#: `tests/rules/test_context.py`, the module these pins are about.
TEST_CONTEXT = REPO / "tests" / "rules" / "test_context.py"

#: Built from parts, like `bad_port` below, so this file's own source carries
#: no copy of the string its citation pin searches for.
STUB_URL = "http://stub:" + str(4 * 2000)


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

    `http://stub:8000` is explicitly ALLOWED and that is deliberate:
    `test_context.py:2067`, `test_context.py:2099` and `test_context.py:2161`
    pass it into `tier_a_counter` as a FIXTURE string that is never dialled,
    and changing those would be the fixture-versus-dialled-default confusion
    that cost a whole sweep on task 147. The pin is about LOOPBACK, which is
    the only thing a probe can reach.

    THOSE THREE NUMBERS ARE MACHINE-CHECKED by the arm below, which parses
    them back out of this docstring and asserts them EQUAL to the lines that
    carry the string. They were wrong when written -- `:1960`, `:1992` and
    `:2054`, eighty-eight lines off, against a pre-final draft -- and two of
    the three were cited in the abbreviated `:NNNN` form, which is why a
    reader could not even tell what file they were in. Each one is spelled
    with its filename for that reason.

    **RENUMBERED +8 ON 2026-10-13 BY 147 B.2, WHICH MOVED THEM RATHER THAN
    FOUND THEM WRONG** (`:2059`/`:2091`/`:2153` -> `:2067`/`:2099`/`:2161`).
    That commit gave `test_main_turns_the_refusal_into_a_named_exit_1` two
    fixture tier URLs -- eight lines, well above these three -- because
    `config_from` now refuses an unset `BRAIN_TIER_*_URL` before `serve` is
    reached. Recorded as a MOVE on purpose: a corrected citation with no note
    is indistinguishable from one that was always right, and the record would
    then lose the fact that this arm is what caught it. It did its job twice.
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


def test_the_cited_stub_sites_are_the_lines_that_carry_the_stub_url():
    """ARM 3b. THE CITATION IN ARM 3'S DOCSTRING IS CHECKED, NOT PROSE.

    A `file:line` nobody verifies goes stale and says nothing when it does,
    which is exactly what happened here: the first version of ARM 3's
    docstring cited `:1960`, `:1992` and `:2054`, eighty-eight lines off,
    written against a pre-final draft of `test_context.py`, and no gate in the
    suite could tell -- the citation is the ONE part of ARM 3 that was prose.

    So the numbers are parsed back OUT of that docstring and checked against
    the lines that really carry the string, EQUAL and not merely contained:
    equality is what notices a fourth site appearing as well as a cited one
    moving. The reader's control is the sites it finds being non-zero and the
    cited count being 3 -- a loader that read nothing, or a regex pointed at
    the wrong text, would fail those rather than pass by emptiness.
    """
    doc = test_no_module_global_in_test_context_holds_the_old_tier_a_port.__doc__
    assert doc, "ARM 3's docstring is where the citation lives"
    cited = sorted({int(n) for n in re.findall(r"test_context\.py:(\d+)", doc)})
    assert len(cited) == 3, (
        f"ARM 3 cites {len(cited)} lines of test_context.py, {cited}; this pin "
        "is written for the three fixture sites and its denominator is pinned "
        "so a dropped citation cannot pass by subtraction")

    lines = TEST_CONTEXT.read_text(encoding="utf-8").splitlines()
    carry = sorted(i for i, line in enumerate(lines, 1) if STUB_URL in line)
    assert carry, (
        f"no line of {TEST_CONTEXT} carries {STUB_URL!r}, so this reader found "
        "nothing and its verdict about the citation would be vacuous")
    assert cited == carry, (
        f"ARM 3's docstring cites {cited} as the lines passing {STUB_URL!r} "
        f"into `tier_a_counter`; the lines that actually carry it are {carry}. "
        "Correct the docstring -- a citation nothing verifies goes stale again.")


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
