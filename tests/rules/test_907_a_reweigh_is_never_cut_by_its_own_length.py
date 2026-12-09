"""BRIEF 907: a re-weigh is never cut by its own length, and a failure says
what it was (`docs/architecture/personality.md` section 5.3).

THE LIVE FAULT (12-08/09): the Bambu Lab page's re-weigh failed 13 times as
`BadJson: reply is not JSON`, completion_tokens 900, finish_reason `length`:
eight weighed arguments do not fit in `TEST_MAX_TOKENS`, and the backoff
lived only in memory, so every restart retried the same call at once.

The model is a scripted stub raising the gateway's own errors: NO model call
is made. A verdict past the stub's budget is a reply cut at the cap, the way
the engine cuts it (`BadJson` with `finish_reason="length"`).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import pytest
from brain.gateway.errors import AmbientHeld, BadJson
from brain.store import Store

from mind import pages
from mind import position as P
from tests.rules import pages_harness as H
from tests.rules.test_762_a_position_on_a_page import Script, _form, _run, _two_hosts

ARGS = [f"heat pumps fail argument number {n}: the {w} of an old house"
        for n, w in enumerate(("drafts", "wiring", "radiators", "ducts", "insulation",
                               "windows", "panel", "attic"), 1)]


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "pages-907.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _fresh():
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()
    yield
    P.forget_want()
    P._RUNNING.clear()
    P._BACKOFF.clear()


def _cut() -> BadJson:
    return BadJson("tier a: reply is not JSON (Unterminated string)", raw='{"arguments": [',
                   finish_reason="length")


class Weigher:
    """The test call: a reply cut at the cap past `fits` arguments, else
    every argument shown outweighed. Every call kept."""

    def __init__(self, fits: int = 99, raise_: BaseException | None = None) -> None:
        self.fits = fits
        self.raise_ = raise_
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, messages, schema, *, schema_name, consumer, max_tokens):
        assert schema_name == "position_test"
        content = messages[1]["content"]
        shown = [q for q in ARGS if q in content]
        self.calls.append({"content": content, "shown": shown})
        if self.raise_ is not None:
            raise self.raise_
        if len(shown) > self.fits:
            raise _cut()
        return {"arguments": [{"n": n, "verdict": P.OUTWEIGHED, "defeats": 0, "stands": 1,
                               "evidence": [], "why": "a reason of mine stands"}
                              for n in range(1, len(shown) + 1)],
                "claim": _form()["claim"], "brief": ""}


def _armed(store, n: int = 8) -> tuple[str, float]:
    """A held position on "Heat pumps" with `n` of his arguments tagged and
    not yet weighed (as the once-a-talk tagging leaves them)."""
    page, at = _two_hosts(store)
    out = _run(store, page["id"], Script(form=_form()))
    assert out["outcome"] == P.HELD, out
    page = pages.load_page(store, page["id"])
    held = dict(page[P.FIELD])
    held["offered"] = [{"turn": f"t{H.his_turn(store, q)}", "verdict": P.UNWEIGHED,
                        "quote": q, "talk": "1"} for q in ARGS[:n]]
    assert P.record(store, page["id"], now=at + 1.0, what="tagged", position=held)
    return page["id"], at


def _pass(store, pid: str, ask, at: float) -> dict:
    return asyncio.run(P.run(store, pid, ask=ask, search=None, now=at, clock=lambda: at))


def _held(store, pid: str) -> dict:
    return pages.load_page(store, pid)[P.FIELD]


# ------------------------------- 1. eight arguments, over several calls, once each


def test_eight_unweighed_arguments_are_weighed_over_several_calls_each_once(store) -> None:
    pid, at = _armed(store)
    ask = Weigher(fits=6)
    for k in range(1, 8):
        P.forget_want()
        if P.want(store, at + 10.0 * k, fresh=True) != pid:
            break
        _pass(store, pid, ask, at + 10.0 * k)
    assert len(ask.calls) > 1, "eight arguments went in one call"
    assert all(len(c["shown"]) <= 6 for c in ask.calls), [len(c["shown"]) for c in ask.calls]
    weighed = [q for c in ask.calls for q in c["shown"]]
    assert sorted(weighed) == sorted(ARGS), "an argument was dropped or weighed twice"
    held = _held(store, pid)
    assert [g["verdict"] for g in held["offered"]] == [P.OUTWEIGHED] * 8
    assert [g["quote"] for g in held["offered"]] == ARGS
    assert all(g.get("by") for g in held["offered"]), "a weighed argument names no call"
    P.forget_want()
    assert P.want(store, at + 100.0, fresh=True) == "", "the want stayed armed when done"


def test_the_arguments_left_over_keep_the_want_armed(store) -> None:
    pid, at = _armed(store)
    _pass(store, pid, Weigher(), at + 10.0)
    held = _held(store, pid)
    left = [g for g in held["offered"] if g["verdict"] == P.UNWEIGHED]
    assert len(left) == 8 - P.TEST_BATCH and P.TEST_BATCH < 8
    P.forget_want()
    assert P.want(store, at + 11.0, fresh=True) == pid


# --------------------------------- 2. a `length` answer: a smaller batch next


def test_a_length_answer_is_too_long_and_the_next_try_takes_fewer(store) -> None:
    pid, at = _armed(store)
    ask = Weigher(fits=2)
    out = _pass(store, pid, ask, at + 10.0)
    assert out["outcome"] == "unreachable" and out.get("why") == P.TOO_LONG, out
    _pass(store, pid, ask, at + 10.0 + P.BACKOFF_S + 1.0)
    first, second = ask.calls[0], ask.calls[1]
    assert len(second["shown"]) < len(first["shown"]), "retried with as many arguments"
    assert second["content"] != first["content"], "the same call was retried unchanged"
    assert len(second["shown"]) <= 2
    held = _held(store, pid)
    assert sum(g["verdict"] == P.OUTWEIGHED for g in held["offered"]) == len(second["shown"])


# ------------------------------- 3. a failure recorded is not retried at boot


def test_a_failure_recorded_before_a_restart_is_not_retried_at_boot(store) -> None:
    pid, at = _armed(store)
    _pass(store, pid, Weigher(fits=0), at + 10.0)
    #: The restart: everything in memory is gone.
    P._BACKOFF.clear()
    P.forget_want()
    assert P.want(store, at + 20.0, fresh=True) == "", "a restart retried it at once"
    failed = pages.load_page(store, pid)[P.FAILED_FIELD]
    assert failed["why"] == P.TOO_LONG and failed["try"] == 1 and failed["step"] == "revise"
    rows = [r for r in H.events(store, P.EVENT) if r.get("what") == "failed"]
    assert rows and rows[-1]["why"] == P.TOO_LONG and rows[-1]["try"] == 1
    P.forget_want()
    assert P.want(store, at + 10.0 + P.BACKOFF_S + 1.0, fresh=True) == pid


# ----------------------------------- 4. held behind its speech is no failure


def test_an_ambient_held_try_is_not_a_failure_of_the_page(store) -> None:
    pid, at = _armed(store)
    rows = len(H.events(store, P.EVENT))
    held = AmbientHeld("tier a held: the robot is speaking", tier="a", priority=1)
    out = _pass(store, pid, Weigher(raise_=held), at + 10.0)
    assert out.get("why") == P.HELD_BACK, out
    page = pages.load_page(store, pid)
    assert not page.get(P.FAILED_FIELD)
    assert len(H.events(store, P.EVENT)) == rows
    assert all(g["verdict"] == P.UNWEIGHED for g in page[P.FIELD]["offered"])
    P.forget_want()
    assert P.want(store, at + 11.0, fresh=True) == pid, "a held try backed the page off"


# ------------------------------------------------ 5. the warning names its reason


@pytest.mark.parametrize(("error", "why"), [
    (_cut(), "too long"),
    (BadJson("tier a: reply is not JSON (Expecting value)", raw="hm", finish_reason="stop"),
     "not JSON"),
])
def test_the_warning_names_its_reason(store, caplog, error, why) -> None:
    pid, at = _armed(store)
    with caplog.at_level(logging.WARNING, logger="mind.position"):
        _pass(store, pid, Weigher(raise_=error), at + 10.0)
    lines = [r.getMessage() for r in caplog.records
             if r.name == "mind.position" and r.levelno >= logging.WARNING]
    assert any(why in line and P.CONSUMER_TEST in line for line in lines), lines
    assert pages.load_page(store, pid)[P.FAILED_FIELD]["why"] == why
