"""BRIEF 798, planning's addition (01:06Z 12-05): the holder was arithmetic.

796's watchdog named what held the loop for a second or more after 796's own
move: `interests.held_apart`'s pair scan under `merge_duplicates` (1018 ms at
00:54:31Z and 1006 ms at 01:06:33Z, each hold 3.3 s to its end), reached from
the inner life's mull by `feed_finding` ON the loop. And by grep, every other
pure-Python vector loop the loop's ticks reach: the asked-again check's scan
over his resolved questions (on his reply), the late context's subject
cosines, the subconscious's repeat scan over its held thoughts, and the
answer booking's ranking of a line's frame rows.

Each is moved to a worker thread (or made a set lookup), as 796 moved
`said_meaning.table`. Every arm is about the THREAD the arithmetic ran on, or
about how many times a list was walked: never a duration. Red on 94d8c2209.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import pytest
from brain.store import Store
from brain.store.read_ahead import on_the_loop
from mind.common import iso

from mind import interests
from tests.rules.live_state import no_live_state_dir  # noqa: F401


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-798.db") as handle:
        yield handle


class ThreadSpy:
    """Wraps a pure function: each call notes whether it ran on a loop's
    thread."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.on_loop = 0
        self.off_loop = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if on_the_loop():
            self.on_loop += 1
        else:
            self.off_loop += 1
        return self.real(*args, **kwargs)


# ------------------------------------------------- (a) the pair scan, and its caller


class CountedPairs(list):
    """`interests.APART_MEMBER`'s list, counting each walk of it."""

    walks = 0

    def __iter__(self):
        CountedPairs.walks += 1
        return super().__iter__()


def test_the_merge_walks_the_apart_pairs_once_not_once_per_pair() -> None:
    """RED before 798: `held_apart` walked every apart pair for every pair of
    live entries (N^2/2 walks of the list); now the set is taken once."""
    state: dict[str, Any] = {"interests": [
        {"id": f"page-{i}", "topic": f"subject number {i} {chr(97 + i)}word",
         "charge": 0.2, "status": "active", "evidence": [], "kind": "subject"}
        for i in range(24)]}
    state[interests.APART_MEMBER] = CountedPairs(
        [[f"page-{i}", f"page-{i + 1}"] for i in range(0, 23, 2)])
    CountedPairs.walks = 0
    interests.merge_duplicates(state, time.time())
    assert CountedPairs.walks <= 2, f"the apart pairs were walked {CountedPairs.walks} times"


def test_a_pair_held_apart_is_still_held_apart() -> None:
    a, b, c = {"id": "john"}, {"id": "john-smith"}, {"id": "jane"}
    state = {interests.APART_MEMBER: [["john-smith", "john"], ["x", "y", "z"]]}
    assert interests.held_apart(state, a, b) and interests.held_apart(state, b, a)
    assert not interests.held_apart(state, a, c)
    assert not interests.held_apart(state, {"id": ""}, b)


def test_a_goalless_finding_feeds_its_interest_off_the_loop(store, monkeypatch) -> None:
    """RED before 798: `feed_finding` (and so `interests.feed`, its save and
    the merge's pair scan, under `interests.LOCK`) ran on the loop inside the
    inner life's `mull`."""
    from brain.mind_loop import inner_life

    from tests.rules.test_492_a_goal_step_is_carried_out import seeded_wall
    from tests.rules.test_495_a_goal_can_begin_the_day_it_is_wanted import _faculty

    wall = seeded_wall(store)
    state = interests.load(store)
    state["interests"] = [{"topic": "Dragon Shield Sleeves", "charge": 0.15,
                           "last": iso(wall), "evidence": [], "status": "active",
                           "meta": False}]
    interests.save(store, state, now=wall)
    spy = ThreadSpy(interests.feed)
    monkeypatch.setattr(interests, "feed", spy)
    faculty = _faculty(store, wall, None, engine=object())

    async def a_pass(why: str = "", *, now: float | None = None, topic: str = "") -> dict:
        return {"trigger": "quiet", "run_id": "r-798", "effects": {"DETAIL": 1},
                "gist": "So that is why.", "found": [
                    {"kind": "DETAIL", "key": "curiosity.sleeve-dust",
                     "text": "Dragon Shield matte sleeves shed dust better than glossy ones.",
                     "source": "https://sleeves.example/dust"}]}

    faculty._mull = a_pass  # type: ignore[method-assign]
    asyncio.run(faculty.mull("act", now=wall, wants=[]))
    assert spy.off_loop == 1 and spy.on_loop == 0, (spy.on_loop, spy.off_loop)
    entry = interests.find(interests.load(store), "Dragon Shield Sleeves")
    assert entry is not None and entry["charge"] == pytest.approx(0.30, abs=1e-3), entry
    assert inner_life.feed_finding is not None


# ------------------------------------------------- (c) the other vector loops


def test_the_asked_again_scan_runs_off_the_loop(monkeypatch) -> None:
    """RED before 798: `Checker.check` took a pure-Python cosine against every
    question he has resolved this session, on the loop, on his reply."""
    from brain.turn import asked_again

    spy = ThreadSpy(asked_again._cosine)
    monkeypatch.setattr(asked_again, "_cosine", spy)
    vec = [1.0, 0.0, 0.0]

    async def embed(texts, **_kw):
        return [vec for _ in texts]

    checker = asked_again.Checker(None, embed)
    asked = [asked_again.Asked(f"question {i}?", f"curiosity.q{i}", None, "", "meaning")
             for i in range(5)]
    checker._vectors = {a.question: ([1.0, 0.0, 0.0] if i == 3 else [0.0, 1.0, 0.0])
                        for i, a in enumerate(asked)}

    async def known(_run_id: str) -> list:
        return asked

    checker.asked = known  # type: ignore[method-assign]
    hit, _cost = asyncio.run(checker.check("r-798", "question three again?"))
    assert hit is not None and hit.asked is asked[3]
    assert spy.on_loop == 0 and spy.off_loop == 5, (spy.on_loop, spy.off_loop)


def test_the_late_contexts_subject_cosines_run_off_the_loop(monkeypatch) -> None:
    """RED before 798: `LateContext._same_subject` took its cosines inline."""
    from brain.turn import late_context as lc

    spy = ThreadSpy(lc._cosine)
    monkeypatch.setattr(lc, "_cosine", spy)

    class _Gateway:
        async def embed(self, texts, **_kw):
            return [[1.0, 0.0], *([[1.0, 0.1], [0.0, 1.0]][:len(texts) - 1])]

    late = lc.LateContext(_Gateway())
    got = asyncio.run(late._same_subject("the hall light", ["hall light", "the weather"]))
    assert got == [True, False]
    assert spy.on_loop == 0 and spy.off_loop == 2, (spy.on_loop, spy.off_loop)


@pytest.mark.asyncio
async def test_the_subconscious_repeat_scan_runs_off_the_loop(store, monkeypatch) -> None:
    """RED before 798: a pass took a cosine to each held thought on the loop
    (`repeat_of` in `pass_once`)."""
    from tests.rules import test_753_the_subconscious_does_not_repeat_itself as t753

    mod = t753.sc()
    spy = ThreadSpy(mod.cosine)
    monkeypatch.setattr(mod, "cosine", spy)
    fac, _gw, box = t753._bench(store, [t753.thought("mull", 6, text=t753.MUG),
                                        t753.thought("notice", 6, text=t753.MUG_AGAIN)])
    t0 = box[0]
    for i, text in enumerate(("Ryan picks up a green mug", "Ryan sits back in the chair")):
        box[0] = t0 + 240 * i
        await t753._pass(fac, store, text)
    assert len(t753.reinforced(store)) == 1, "no repeat was judged: the arm has no subject"
    assert spy.off_loop >= 1 and spy.on_loop == 0, (spy.on_loop, spy.off_loop)


def test_a_lines_frame_is_ranked_off_the_loop(monkeypatch) -> None:
    """RED before 798: the answer booking ranked a line's frame rows by a
    pure-Python cosine each, on the loop (`AnswerJudge.book`)."""
    from brain.mind_loop import curiosity_answers as ca

    spy = ThreadSpy(ca.cosine)
    monkeypatch.setattr(ca, "cosine", spy)
    rows = {"curiosity.a": [1.0, 0.0], "curiosity.b": [0.0, 1.0]}

    async def run() -> list:
        return await asyncio.to_thread(ca.rank_frames, [[1.0, 0.0]], rows) \
            if hasattr(ca, "rank_frames") else []

    ranked = asyncio.run(run())
    assert ranked and ranked[0][0][1] == "curiosity.a"
    #: And `book` takes the ranking through the worker thread, not inline.
    import inspect

    source = inspect.getsource(ca.AnswerJudge.book)
    assert "asyncio.to_thread(rank_frames" in source
    assert spy.on_loop == 0 and threading.current_thread() is threading.main_thread()
