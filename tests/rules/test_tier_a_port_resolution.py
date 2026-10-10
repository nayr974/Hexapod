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
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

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
    `test_context.py:1960`, `:1992` and `:2054` pass it into `tier_a_counter`
    as a FIXTURE string that is never dialled, and changing those would be the
    fixture-versus-dialled-default confusion that cost a whole sweep on task
    147. The pin is about LOOPBACK, which is the only thing a probe can reach.
    """
    spec = importlib.util.spec_from_file_location(
        "test_context_under_scan", REPO / "tests" / "rules" / "test_context.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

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
