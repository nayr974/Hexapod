"""Task 112 C.7.2: `/health`'s ambient block carries `dropped`.

**THE FIX C.7 LANDED HAD NO WITNESS.** `abort_ambient` looped
`for consumer in stopped:` over the parameter the next line tests for None, so
the deferred ambient work was dropped only when nothing had been aborted --
the inverse of task 18's 2026-09-07 ruling. The fix is live on the robot, and its
only live confirmation is a voice turn cutting an in-flight ambient call, which
is Ryan's to produce.

`gateway.ambient_dropped` counted those drops and was exposed on no route, in no
ledger row and in no state row, so the only trace a drop left was
`gateway.py`'s `log.info` in `brain.log` -- a file carrying Ryan's transcripts,
readable as counts or a restricted cut and never raw. The health block's own
comment already said `aborts` is "the one thing about the yield rule's second
half that cannot be read from the ledger after the fact"; the drop was in the
same position and worse off. A quantity that costs nothing to keep is kept BEFORE
the window, not wanted after it.
"""

from __future__ import annotations

import pathlib

from brain.app import Brain, Config
from brain.gateway import GatewayConfig, ModelGateway, TierConfig

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[1]

#: An address nothing answers on: this test never starts an engine. Every gateway
#: call it makes is synchronous bookkeeping -- `defer_ambient`, `abort_ambient`,
#: `drop_deferred` -- which is the whole point of those being non-blocking.
OFFLINE = "http://127.0.0.1:1/v1"


def _brain(gateway: ModelGateway) -> Brain:
    brain = Brain(Config(prompts_root=str(REPO / "prompts"), tier_a_url=OFFLINE))
    brain.gateway = gateway
    return brain


def _gateway() -> ModelGateway:
    #: Two tiers with nothing bound to either, the `test_yield.py` idiom.
    return ModelGateway(GatewayConfig(
        a=TierConfig(base_url=OFFLINE, served_model_name="tier-a"),
        b=TierConfig(base_url=OFFLINE, served_model_name="tier-b")))


def test_the_ambient_block_carries_all_four_counters():
    """`in_flight`, `aborts`, `exempted` and now `dropped`. Named as a set, so
    removing one is a failing test rather than a gap somebody notices during an
    outage."""
    got = _brain(_gateway()).health()["ambient"]
    assert set(got) == {"in_flight", "aborts", "exempted", "dropped"}
    assert got["dropped"] == {}, "a fresh gateway has dropped nothing"


def test_dropped_moves_when_drop_deferred_runs():
    """**The assertion is on what the drop RECORDED**, both in the counter and in
    the callback, because `drop_deferred` calls `drop(reason)` under
    `contextlib.suppress(Exception)` so that a drop can never cost the admission
    path. A broken callback is therefore invisible, and a test that only checked
    the callback would pass on a gateway that never counted -- and one that only
    checked the counter would pass on a drop that never reached the deferring
    object. Both, or neither means anything.
    """
    gateway = _gateway()
    brain = _brain(gateway)
    reasons: list[str] = []

    gateway.defer_ambient("warm:reachy", reasons.append, tier="a", consumer="warm")
    assert gateway.deferred_ambient() == ["warm:reachy"], "precondition"
    assert brain.health()["ambient"]["dropped"] == {}, "precondition"

    #: `abort_ambient` with nothing in flight: `stopped` is empty, so this is the
    #: drop path on its own. The abort-AND-deferral pair -- the case C.7's defect
    #: broke -- is held by
    #: `test_an_abort_and_a_deferral_together_still_drops_the_deferral`, which
    #: needs a stub engine to put a call in flight.
    assert gateway.abort_ambient(tier="a", reason="voice:reachy") == []

    assert gateway.deferred_ambient() == []
    assert reasons == ["voice:reachy"], "the callback never ran, or not with the reason"
    assert brain.health()["ambient"]["dropped"] == {"warm": 1}


def test_dropped_counts_by_consumer_and_accumulates():
    """It is a counter, not a flag: two drops by one consumer read 2, and a
    second consumer gets its own key. A reader asking "has this ever happened"
    needs the count, because the answer that matters is how often."""
    gateway = _gateway()
    brain = _brain(gateway)

    for key in ("warm:reachy", "warm:other"):
        gateway.defer_ambient(key, lambda _r: None, tier="a", consumer="warm")
        gateway.abort_ambient(tier="a", reason="voice")
    gateway.defer_ambient("gist:1", lambda _r: None, tier="a", consumer="gist")
    gateway.abort_ambient(tier="a", reason="voice")

    assert brain.health()["ambient"]["dropped"] == {"warm": 2, "gist": 1}


def test_a_gateway_without_the_counter_reads_empty_and_does_not_raise():
    """The block uses `getattr(..., {})` like its three siblings, because
    `health()` is called before `start()` and by `deploy/brain.service`'s two
    `ExecStartPre` barriers: a 503 here would turn a warm-up into a start
    failure, so a missing attribute is an empty dict and never an exception."""
    class Bare:
        pass

    brain = _brain(_gateway())
    brain.gateway = Bare()
    got = brain.health()["ambient"]
    assert got["dropped"] == {} and got["aborts"] == {} and got["exempted"] == {}
