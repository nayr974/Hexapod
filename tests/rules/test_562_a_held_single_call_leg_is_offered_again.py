"""BRIEF 562: a held single-call leg is offered again in the same window.

561 made the legs that loop over many items wait out a hold and resume; a
leg that makes ONE model call (`becoming.comprehend` is the named case) and
was held still ended `ok: False`, the pool stamped it `deferred`, and nothing
offered it again before the next night, so one voice turn at the wrong second
cost the night's integrators (every leg that reads the digest).

Now every nightly model call takes a hold the same way: the one sleeping
wait 561 built (`becoming.through_holds` -> `GatewayProxy.wait_free` -> the
pool's `_serve` -> `hold_wait`), bounded by the window's end, then the call
again. The first two tests drive the real pool's serve path (the pipe's
requests go to `NightlyPool._serve`, in process: `served_runner` is `_child`
without the process) over the real `becoming` and `mood_integrate` legs and
a recording integrator after them. The third is the census: no nightly leg
handles `GatewayHeld` except through that one wait. Nothing reaches an
engine, a live store or a service.
"""

from __future__ import annotations

import ast
import datetime as _dt
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.nightly import (
    DEFERRED,
    DONE,
    Digest,
    Faculty,
    GatewayProxy,
    NightlyPool,
)

from mind import becoming, briefing

REPO = Path(__file__).resolve().parents[2]

DIGEST = {
    "day_summary": "Ryan worked at the desk most of the afternoon.",
    "events": ["the kettle boiled over", "Ryan fixed the hall light"],
    "people": [{"name": "ryan", "note": "in a good mood about the light"}],
    "emotional_texture": "steady, a little pleased",
    "themes": ["the house", "small repairs"],
    "reactions": ["liked the new lamp"],
    "questions": ["why did the light flicker for a week?"],
    "intentions": ["finish the shelf"],
}
MOOD = {"day_offset_v": 0.05, "day_offset_a": 0.02, "why": "a steady day"}


class AmbientHeld(Exception):
    """The brain gateway's hold, by the name `failure_reply` reads."""


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-562.db") as handle:
        yield handle


def the_day() -> _dt.date:
    """The service day that ended, from the clock (never a literal)."""
    return _dt.date.fromtimestamp(time.time()) - _dt.timedelta(days=1)


def seed_turn(store, day: _dt.date) -> None:
    """One turn of his at the target date's anchor, so comprehend has a corpus."""
    import sqlite3

    ts = becoming.ref_epoch(day)
    stamp = _dt.datetime.fromtimestamp(ts, _dt.UTC).isoformat(timespec="milliseconds") \
        .replace("+00:00", "Z")
    conn = sqlite3.connect(str(store.path))
    try:
        conn.execute(
            "INSERT INTO turns (ts, writer, session_id, role, text, speaker)"
            " VALUES (?,?,?,?,?,?)", (stamp, "test", "s", "user", "the light works", "ryan"))
        conn.commit()
    finally:
        conn.close()


class Script:
    """The pool's parent-side gateway call, scripted: each entry is the reply
    to one call (an exception raised). Records the consumers in order."""

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.asked: list[str] = []

    def __call__(self, req: dict) -> Any:
        self.asked.append(str(req.get("consumer")))
        if not self.replies:
            raise AssertionError(f"an unscripted call ({req.get('consumer')})")
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def served_runner(pool: NightlyPool):
    """`_child` in process: the leg's gateway is a `GatewayProxy` whose pipe
    is the pool's own `_serve`, so a `wait_free` is the pool's wait."""

    def run(f: Faculty, store, digest: Digest, day: _dt.date):
        ctx = replace(digest, gateway=GatewayProxy(pool._serve, f.tier, f.priority),
                      tier=f.tier, priority=f.priority, data=dict(digest.data),
                      gaps=dict(digest.gaps), upstream=dict(digest.upstream))
        result = f.run(store, ctx, day)
        return (DONE, dict(result), dict(ctx.data), 0)

    return run


class After:
    """An integrator after comprehend: records that it ran, and what it saw."""

    def __init__(self, order: list[str]) -> None:
        self.order = order
        self.saw: list[str] = []

    def __call__(self, store, digest, target_date):
        self.order.append("after")
        self.saw.append(str(digest.data.get("day_summary") or ""))
        return {"ok": True}


def window(store, script: Script, frees: list[bool]):
    """The real `becoming` and `mood_integrate` legs, and an integrator after
    them, on a pool whose hold wait returns `frees` in turn."""
    order: list[str] = []
    after = After(order)
    waits: list[float] = []

    def hold_wait(left: float) -> bool:
        waits.append(left)
        order.append("wait")
        return frees.pop(0)

    pool = NightlyPool(
        gateway_call=script, size=1,
        faculties=[
            Faculty(name="becoming", run=becoming.nightly, timeout_s=60.0, deps=(),
                    tier="a", priority=2, order=30),
            Faculty(name="mood_integrate", run=becoming.nightly_mood, timeout_s=60.0,
                    deps=("becoming",), tier="a", priority=2, order=42),
            Faculty(name="after", run=after, timeout_s=60.0, deps=("mood_integrate",),
                    tier="a", priority=2, order=50),
        ])
    pool._runner = served_runner(pool)
    pool.hold_wait = hold_wait
    pool.window_end = time.time() + 3600.0
    day = the_day()
    seed_turn(store, day)
    out = pool.run(store, target_date=day, resume=False)
    return {f["name"]: f for f in out["faculties"]}, after, waits, order


# ---------------------------- 1. held, then free: done, and the rest after it


def test_a_held_comprehend_waits_and_the_integrators_run_after_it_in_order(store) -> None:
    script = Script(AmbientHeld("tier a: becoming is ambient and the robot is speaking"),
                    DIGEST, MOOD)

    runs, after, waits, order = window(store, script, frees=[True])

    assert runs["becoming"]["state"] == DONE, runs["becoming"]
    assert runs["becoming"]["outcome"].get("ok") is not False
    assert len(waits) == 1 and 0 < waits[0] <= 3600.0, "one wait, bounded by the window"
    assert script.asked == ["becoming.comprehend", "becoming.comprehend", "becoming.mood"]
    assert runs["mood_integrate"]["state"] == DONE
    assert runs["after"]["state"] == DONE
    assert order == ["wait", "after"], "the integrators run after the held leg"
    assert after.saw == [DIGEST["day_summary"]], "the integrator read tonight's digest"
    assert becoming.load_row(store)["digest"]["events"] == DIGEST["events"]


# ------------------------- 2. held to the window's end: deferred, as it was


def test_a_comprehend_held_to_the_windows_end_is_deferred_and_nothing_after_runs(
        store) -> None:
    script = Script(AmbientHeld("tier a: becoming is ambient and the robot is speaking"))

    runs, after, waits, order = window(store, script, frees=[False])

    assert len(waits) == 1, "the leg waited, once, until the window's end"
    assert runs["becoming"]["state"] == DEFERRED, runs["becoming"]
    assert runs["becoming"]["outcome"]["error"] == "held"
    assert script.asked == ["becoming.comprehend"]
    assert runs["mood_integrate"]["state"] != DONE
    assert runs["after"]["state"] != DONE and after.saw == []
    assert order == ["wait"]
    assert becoming.load_row(store) == {}, "no digest: the date is due the next night"


# --------------- a leg with its own call route takes the same wait (briefing)


class _Proxy:
    def __init__(self, *replies: Any, frees: tuple[bool, ...] = ()) -> None:
        self.replies, self.frees, self.waits = list(replies), list(frees), 0

    def complete(self, messages, **kw):
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def wait_free(self) -> bool:
        self.waits += 1
        return self.frees.pop(0)


def test_the_briefing_summary_waits_out_a_hold_and_is_asked_again() -> None:
    from mind.nightly import GatewayHeld

    ctx = Digest(target_date=the_day(), gateway=_Proxy(GatewayHeld("speaking"), "News.",
                                                       frees=(True,)))
    assert briefing.call_text(ctx, [{"role": "user", "content": "?"}]) == ("News.", "")
    assert ctx.gateway.waits == 1

    ended = Digest(target_date=the_day(), gateway=_Proxy(GatewayHeld("speaking"),
                                                         frees=(False,)))
    assert briefing.call_text(ended, [{"role": "user", "content": "?"}]) == ("", "held")
    assert ended.gateway.waits == 1


# ------------------------------------------------------------ 3. the census


#: The one wait: the only production code that may name `GatewayHeld` (its
#: definition and the proxy that raises it, and `becoming.through_holds`).
HELD_OWNERS = {"mind/src/mind/nightly.py": None, "mind/src/mind/becoming.py": "through_holds"}
#: The only places a nightly leg's gateway handle is called directly.
CALL_METHODS = {"complete_json", "stream_json", "complete"}


def mind_py() -> list[str]:
    """The population: tracked `.py` under mind/src, from git, never a disk walk."""
    out = subprocess.run(["git", "ls-files", "mind/src/*.py"], cwd=REPO,
                         capture_output=True, text=True, check=True)
    files = [f for f in out.stdout.split() if f]
    assert len(files) > 50, f"the population reads {len(files)}: git was not asked"
    return files


def _enclosing(tree: ast.AST) -> dict[ast.AST, str]:
    """Each node's enclosing top-level function name ("" at module level)."""
    owner: dict[ast.AST, str] = {}
    for top in ast.walk(tree):
        if isinstance(top, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(top):
                owner.setdefault(node, top.name)
    return owner


def census() -> dict[str, list[str]]:
    """Every site, by AST, that handles a hold outside the one wait:
    `held` (a `GatewayHeld` named, by name or by string), `no_wait` (a
    `call_json` call without `wait_held=True`), `direct` (a gateway method
    called outside the one wait)."""
    found: dict[str, list[str]] = {"held": [], "no_wait": [], "direct": [], "calls": []}
    for rel in mind_py():
        tree = ast.parse((REPO / rel).read_text(), filename=rel)
        owner = _enclosing(tree)
        allowed = HELD_OWNERS.get(rel, "missing")
        for node in ast.walk(tree):
            where = f"{rel}:{getattr(node, 'lineno', 0)}"
            named = (isinstance(node, ast.Name) and node.id == "GatewayHeld") or (
                isinstance(node, ast.Attribute) and node.attr == "GatewayHeld") or (
                isinstance(node, ast.Constant) and node.value == "GatewayHeld")
            if named and allowed != "missing" and (allowed is None
                                                   or owner.get(node) == allowed):
                named = False
            if named:
                found["held"].append(where)
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else (
                func.attr if isinstance(func, ast.Attribute) else "")
            if name == "call_json":
                found["calls"].append(where)
                waits = [k for k in node.keywords if k.arg == "wait_held"]
                if not (waits and isinstance(waits[0].value, ast.Constant)
                        and waits[0].value.value is True):
                    found["no_wait"].append(where)
            if (name in CALL_METHODS and isinstance(func, ast.Attribute)
                    and rel != "mind/src/mind/nightly.py"
                    and not (rel == "mind/src/mind/becoming.py"
                             and owner.get(node) in ("call_json", "through_holds"))
                    and not (rel == "mind/src/mind/briefing.py"
                             and owner.get(node) == "call_text")):
                found["direct"].append(where)
    return found


def test_no_nightly_leg_handles_a_hold_except_through_the_one_wait() -> None:
    found = census()
    assert found["held"] == [], (
        "GatewayHeld is handled outside the one wait (becoming.through_holds): "
        f"{found['held']}")
    assert found["no_wait"] == [], (
        f"a nightly model call that does not wait out a hold: {found['no_wait']}")
    assert found["direct"] == [], (
        f"a gateway call outside call_json/call_text: {found['direct']}")


def test_the_census_still_sees_the_calls_which_an_empty_one_cannot_say() -> None:
    """THE LOWER BOUND: the census reads the call sites it pins."""
    calls = census()["calls"]
    assert len(calls) >= 18, calls
    for leg in ("becoming.py", "episodic.py", "intentions.py", "goals.py", "eras.py",
                "reflect.py", "curiosity.py", "rituals.py", "people.py", "page_cards.py"):
        assert any(c.startswith(f"mind/src/mind/{leg}:") for c in calls), leg
