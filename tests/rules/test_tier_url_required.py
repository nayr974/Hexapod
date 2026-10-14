"""**TASK 147 B.2's REMAINING HALF: the brain's own dead-port defaults.**

`94a31c7b` closed the GATEWAY PACKAGE's invented address (`gateway/types.py`
carried `http://127.0.0.1:8000` and `:8004`, `GatewayConfig.default()` handed
them to anybody who asked). That commit said plainly what it did NOT close:
`app.py` carried a SEPARATE pair of the same literals and `Config.from_env`
read them, so the half the brain actually falls back on was left standing.

This file is that half. The rule, already ruled: **a service URL is read from
the environment with no code default, or its absence fails loudly.**

WHY IT IS NOT MERELY TIDY. Neither port is what this box serves: on gx10-1 the
engine is on 18300 and Tier B is on gx10-2 at `:8004` OVER THE NETWORK, both
set explicitly in `~/.config/hexapod/brain.env`. So the constants were
addresses that point at nothing on this host, and the failure they produce is
the worst shape there is -- not "you forgot to configure me" at boot, but a
connection attempt against whatever happens to be on a loopback port, failing
late, in a different subsystem, with a message about the wrong thing.
`tests/conftest.py` records what that cost already: 57 tests across seven
files were found dialling 127.0.0.1:8000 through this very default, 183
connections in one whole-tree run, and `OFFLINE_TIER_A = ""` exists to pin it
out.

**WHERE THE REFUSAL LIVES, AND WHY IT IS NOT IN `from_env`.** It is at
`config_from`, the boot path (`main` -> `parse_args` -> `config_from` ->
`serve`), which is the shape `BRAIN_PREFIX_BLOCK` has used since task 55 Part
D: `from_env` reads it permissively to `None`, and `resolve_block_size`
refuses at startup with `BlockSizeUnset`. `tests/rules/test_context.py:555`
states that contract in one line -- `Config.from_env({}).prefix_block is
None, "unset means: refuse to start"`. (It was `:547` on `d40358cd`, where
this file was written. The number MOVED by +8 when this commit's own fixtures
landed above it; it was never wrong. The note stays because a renumbered
citation with no note is indistinguishable from one that never moved, and the
record would lose that two commits met here.) Putting the raise in
`from_env` instead was measured: it reds 54 tests across 17 files that use
`from_env` as a mapping reader to assert how one unrelated knob parses, and
buys nothing at boot that this does not.

Every `file:line` here is against `d40358cd`, the tree this was written on.
"""

from __future__ import annotations

import argparse
import ast
import logging
import re
from pathlib import Path

import pytest
from brain.app import BrainUnconfigured, Config, config_from, main

#: The two env names that ARE the configuration. Spelled here so a reader of
#: this file does not have to go to `app.py` to learn what is required.
REQUIRED = ("BRAIN_TIER_A_URL", "BRAIN_TIER_B_URL")

#: A fixture address, not a default: these tests need SOME address to supply
#: when they are proving the OTHER one is required. `:9000`/`:9004` is the
#: pair `94a31c7b` gave the seven gateway test files for the same reason.
FIXTURE_A = "http://127.0.0.1:9000"
FIXTURE_B = "http://127.0.0.1:9004"


def _args(**over: object) -> argparse.Namespace:
    """The flag namespace `config_from` reads, with nothing set by default.

    Built here rather than through `parse_args` so a new flag cannot silently
    change what this file is asserting; `config_from` reads each by name with
    `getattr(args, flag, None)`.
    """
    ns = argparse.Namespace(
        #: A path that cannot exist, so `load_env_file` contributes nothing
        #: and the only inputs are `os.environ` (cleared by the fixture
        #: below) and the flags.
        env_file="/nonexistent/147b2-no-such-env-file",
        host=None, port=None, store=None, store_socket=None, prompts=None,
        tier_a_url=None, tier_b_url=None, session=None, log_level=None,
        no_align=False, debug_frames=False,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


@pytest.fixture(autouse=True)
def _no_tier_urls_in_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """**The box's own environment must not decide these verdicts.**

    `config_from` merges `os.environ` over the env file, so a box that happens
    to export `BRAIN_TIER_A_URL` -- which gx10-1's brain unit does -- would
    turn every refusal assertion below green for a reason that has nothing to
    do with the code. A contract test whose verdict depends on the box's
    runtime state is the fault `test_console_api.py`'s 503 case already paid
    for once.
    """
    for name in REQUIRED:
        monkeypatch.delenv(name, raising=False)


def test_THE_BOOT_PATH_REQUIRES_BOTH_TIER_URLS() -> None:
    """`config_from` refuses an absence BY NAME.

    One name at a time, because a half-fixed check that required only Tier A
    would pass a test that dropped both -- the same reason
    `test_NEITHER_TIER_HAS_A_CODE_DEFAULT_FOR_ITS_ADDRESS` loops over its two
    tiers rather than asserting once.
    """
    for missing in REQUIRED:
        kw: dict[str, object] = {"tier_a_url": FIXTURE_A,
                                 "tier_b_url": FIXTURE_B}
        kw["tier_a_url" if missing.endswith("A_URL") else "tier_b_url"] = None
        with pytest.raises(BrainUnconfigured) as caught:
            config_from(_args(**kw))
        message = str(caught.value)
        assert missing in message, \
            f"the refusal does not name the missing name: {message}"
        assert "is not set" in message, \
            f"the refusal does not say it must be set: {message}"

    #: Neither one set at all: still a refusal, and it names Tier A first.
    with pytest.raises(BrainUnconfigured):
        config_from(_args())

    #: Both present is the configured state and must still build.
    cfg = config_from(_args(tier_a_url=FIXTURE_A, tier_b_url=FIXTURE_B))
    assert cfg.tier_a_url == FIXTURE_A
    assert cfg.tier_b_url == FIXTURE_B


def test_A_BLANK_IS_AN_ABSENCE(monkeypatch: pytest.MonkeyPatch) -> None:
    """An env file line left empty is a mistake, not a request for loopback.

    `_flag`'s denylist taught this repository what an empty value read as a
    default costs (`=` reads as OFF rather than as the default), and
    `from_mapping` in the gateway half already treats a blank as absent.
    """
    for missing in REQUIRED:
        for blank in ("", "   "):
            for name in REQUIRED:
                monkeypatch.setenv(
                    name, blank if name == missing else FIXTURE_A)
            with pytest.raises(BrainUnconfigured) as caught:
                config_from(_args())
            assert missing in str(caught.value)


def test_FROM_ENV_IS_PERMISSIVE_AND_INVENTS_NOTHING() -> None:
    """**The mapping reader reads; the boot path refuses.**

    This is `prefix_block`'s contract for an address: unset means "refuse to
    start", and the refusal is the boot path's job. What matters here is that
    an unset name yields `""` -- NOT a loopback address. An empty string makes
    `Brain._prefix_cache_totals` return None at its first line, which is
    exactly what the refused connection to the dead port produced anyway,
    minus the dial.
    """
    cfg = Config.from_env({})
    assert cfg.tier_a_url == "", "from_env invented an address"
    assert cfg.tier_b_url == ""

    #: And it still READS them when they are there, stripped.
    cfg = Config.from_env({"BRAIN_TIER_A_URL": f"  {FIXTURE_A}  ",
                           "BRAIN_TIER_B_URL": FIXTURE_B})
    assert cfg.tier_a_url == FIXTURE_A
    assert cfg.tier_b_url == FIXTURE_B


def test_THE_DATACLASS_STAYS_CONSTRUCTIBLE() -> None:
    """**The requirement is at the boundary, not on the field.**

    `Config` defaults every one of its ~30 fields and is built bare or
    near-bare throughout `tests/`; two of those fields having no default would
    also force the dataclass to be reordered or made `kw_only`, because a
    field without a default cannot follow fields that have one. A bare
    `Config()` is a FIXTURE, never a boot.
    """
    cfg = Config()
    assert cfg.tier_a_url == "", \
        "a bare Config() must carry NO address, and not a dead loopback one"
    assert cfg.tier_b_url == ""


def test_APP_PY_CARRIES_NO_LITERAL_TIER_ADDRESS() -> None:
    """THE DENOMINATOR, over the module's CODE and not its prose.

    A grep of the source matches the comment explaining why there is no
    address -- the shape where a check passes on the prose describing the
    thing it checks for, which the no-hardcoded-address test has already paid
    for once. So this walks the AST and inspects NON-DOCSTRING string
    constants only.

    Narrower than the gateway's version of this assertion, deliberately:
    `app.py` legitimately carries `DEFAULT_HOST = "127.0.0.1"` (a BIND
    address, which is this box's own and therefore knowable). What is refused
    is an address naming one of the two TIER ports.
    """
    import brain.app as app_mod

    #: The constants themselves are gone, not merely unused.
    for name in ("DEFAULT_TIER_A_URL", "DEFAULT_TIER_B_URL"):
        assert not hasattr(app_mod, name), \
            f"{name} is back and it can only invent an address"

    tree = ast.parse(Path(app_mod.__file__).read_text())
    docstrings = {
        id(ast.get_docstring(node, clean=False))
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef))
    }
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node.value) not in docstrings
    ]
    #: The instrument's own denominator, printed on failure: a run that
    #: scanned nothing would otherwise pass exactly like a clean one.
    assert len(literals) > 500, \
        f"the AST walk found only {len(literals)} string constants; blind"
    dead = re.compile(r"//[^/\s]*:(?:8000|8004)\b")
    bad = [t for t in literals if dead.search(t)]
    assert not bad, f"app.py carries a literal tier address in code: {bad}"


def test_THE_FLAGS_SATISFY_THE_REQUIREMENT() -> None:
    """**`--tier-a-url` is a way to CONFIGURE, so it must satisfy it.**

    `config_from` reads the env file under the environment, builds the Config,
    lays the flags on top, and validates LAST. Validating before the flags
    were applied would have refused `brain --tier-a-url http://host:port` for
    the absence of the very thing the flag supplies, on a box whose env file
    does not also set the name -- a flag that cannot be used alone.
    """
    cfg = config_from(_args(tier_a_url=FIXTURE_A, tier_b_url=FIXTURE_B))
    assert (cfg.tier_a_url, cfg.tier_b_url) == (FIXTURE_A, FIXTURE_B)

    #: One from the flag, one from the environment, is configured too.
    import os

    os.environ["BRAIN_TIER_B_URL"] = FIXTURE_B
    try:
        cfg = config_from(_args(tier_a_url=FIXTURE_A))
        assert (cfg.tier_a_url, cfg.tier_b_url) == (FIXTURE_A, FIXTURE_B)
    finally:
        del os.environ["BRAIN_TIER_B_URL"]


def test_MAIN_REFUSES_TO_START_AND_NAMES_THE_VARIABLE(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The operator-facing half: one legible sentence, and a non-zero exit.

    `BlockSizeUnset`'s own comment is the reason, and this is handled beside
    it: "a non-zero exit so systemd calls the unit `failed` rather than
    `active`. A traceback would say the same thing and bury it; the operator
    who hits this needs the sentence, and `Restart=on-failure` will put it in
    brain.log once every RestartSec until someone sets the variable."

    Driven through `main` rather than asserted of the handler, because the
    thing that matters is that nothing downstream of it runs: a refusal that
    still reached `serve` would bind sockets before failing. `serve` is NOT
    stubbed here for that reason -- if this ever stops refusing, the test
    fails by trying to start a brain rather than by an assertion, which is
    the louder of the two.

    Asserted through `caplog` on the same logger and with the same words as
    `test_context.py`'s `BlockSizeUnset` arm, because it is deliberately the
    same line of code.
    """
    with caplog.at_level(logging.CRITICAL, logger="brain.app"):
        code = main(["--env-file", "/nonexistent/147b2-no-such-env-file"])
    assert code == 1, "main must exit non-zero on an unconfigured tier"
    assert "refusing to start" in caplog.text, caplog.text
    assert "BRAIN_TIER_A_URL" in caplog.text, caplog.text
