"""BRIEF 650: the moment's subject matching does not hold the loop.

`personality.md` section 3 (the social mind), its gate's subject term (3.5).
Live on gx10-1 the loop watch named the social moment's tick holding the
event loop 324 to 390 ms at a time in `subject.match_words`, `_by_initials`
and `stem`, under `Gate._subject_pressure` <- `price` (every robot line of the
live session matched against each offer's words, for every offer, twice a
tick), and the read-ahead named a `get state` on the loop under
`residents.note_for_key` <- `Gate._offer_words` (a closed curiosity's row, the
key a want carried). Decision 216: nothing may delay a voice turn.

THE FIX: the matching is done AHEAD of the tick on the moment's worker thread
(`Gate.ahead_of_tick`, from `MomentTask._tick_read_ahead`, before the
read-ahead's prefetch), keyed by what it is made of; the tick only ages what
matched (`subject.pressure_from`). The offers' note reads are held in the
read-ahead from the same place. No cap on the lines (decisions 83, 187).

DOUBLES ONLY: a real `Store` under tmp_path (never the live one), 490's read
spy. Every assertion is about the thread a call ran on or the answer it gave,
never a duration. Every instant derives from a row this file seeds.
"""

from __future__ import annotations

import asyncio
import random
import threading
import types
from typing import Any

import pytest
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.store import read_ahead as ra
from brain.store.read_ahead import ReadAhead

from mind import agenda, subject
from tests.contract.test_490_periodic_ticks_hold_no_loop import ReadSpy
from tests.rules.test_557_the_social_moment_reads_the_store_off_the_loop import (
    SESSION,
    WHO,
    _built,
    _plain_gate,
)

#: The brief's session: 600 robot lines (and his turns between them).
ROBOT_LINES = 600
CLOSED_KEY = "curiosity.q650-the-loom-closed"
_VOCAB = """sleeves magic gathering cards deck building camera music roon plants
garden coffee weather morning evening project hexapod servo motor kitchen dinner
recipe guitar piano movie series episode weekend travel airport ticket meeting
standup office laptop keyboard monitor printer battery charger window curtain
painting brush canvas photo album birthday party friends family sister brother
puppy kitten walking running cycling swimming hiking mountain river forest beach
ocean island bridge castle museum library novel author chapter""".split()
#: The matcher's own functions, spied for the thread they run on.
_MATCHERS = ("match_words", "turn_on_words", "words", "lines_of", "_by_initials")


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    with Store.open(tmp_path / "bench-650.db") as handle:
        yield handle


@pytest.fixture()
def drained():
    """The loop reads a tick provokes, kept out of the suite's autouse check
    so the arm can name them. Every arm asserts it empty."""
    ra.LOOP_READS.clear()
    yield ra.LOOP_READS
    ra.LOOP_READS.clear()


def _line(rng: random.Random) -> str:
    said = [rng.choice(_VOCAB) for _ in range(rng.randint(10, 24))]
    if rng.random() < 0.3:
        said.insert(rng.randint(0, len(said)), "MTG")
    return " ".join(said).capitalize() + ". " + " ".join(
        rng.choice(_VOCAB) for _ in range(6)) + "?"


def _session(store: Any, *, seed: int, lines: int = ROBOT_LINES) -> float:
    """`lines` robot lines in the live session, a turn of his after each; the
    wall instant of the last row, read back from it."""
    rng = random.Random(seed)
    rid = 0
    for _ in range(lines):
        store.append("turns", {"session_id": SESSION, "role": "assistant",
                               "source": "social", "text": _line(rng)}, writer="test")
        rid = store.append("turns", {"session_id": SESSION, "role": "user",
                                     "source": "voice", "text": _line(rng)}, writer="test")
    return moment_mod._epoch(store.query("turns", where={"id": rid})[0]["ts"])


def _offer(store: Any, wall: float, subject_text: str, **item: Any) -> Any:
    """An agenda item, and the candidate the tick's drain makes of it."""
    agenda.offer(store, agenda.Item(subject=subject_text, origin="intention",
                                    target=WHO, **item), now=wall)
    rows_now = [r for r in (store.get("state", agenda.STATE) or {})["json"]["items"]
                if r.get("subject") == agenda.slug(subject_text)
                or subject_text in str(r.get("subject"))]
    assert rows_now, "the item did not reach the agenda"
    candidate = agenda.to_candidate(rows_now[-1], now=wall)
    assert candidate is not None and candidate.lowest_rung == rows.RUNG_WORDS
    return candidate


def _spy(monkeypatch, loop_thread: int) -> list[str]:
    """Every call of the matcher's functions made on the loop's thread."""
    on_loop: list[str] = []
    for name in _MATCHERS:
        real = getattr(subject, name)

        def wrapped(*args: Any, _real: Any = real, _name: str = name, **kwargs: Any) -> Any:
            if threading.get_ident() == loop_thread:
                on_loop.append(_name)
            return _real(*args, **kwargs)

        monkeypatch.setattr(subject, name, wrapped)
    return on_loop


async def _rig(store: Any, wall: list[float], *, spy: bool = True):
    """557's parts (a read spy, the read-ahead over it, a moment and a gate
    built over that on a worker thread), on a wall clock the test moves."""
    slow = ReadSpy(store, armed=True)
    ahead = ReadAhead(slow if spy else store)
    moment = await _built(lambda: moment_mod.Moment(
        ahead, clock=lambda: 1000.0, wall=lambda: wall[0]))
    gate = await _built(lambda: moment_mod.Gate(
        ahead, moment, clock=lambda: 1000.0, wall=lambda: wall[0], rng=None))
    return slow, ahead, gate


async def _served(ahead: Any, gate: Any, tick) -> Any:
    """`MomentTask._tick_read_ahead` around `tick`, with the task's gate."""
    return await moment_mod.MomentTask._tick_read_ahead(types.SimpleNamespace(
        _store=ahead, _gate=gate, _before_tick=lambda: None, tick=tick))


# ------------------------------------------- (a) the matching leaves the loop


@pytest.mark.asyncio
async def test_a_long_session_is_matched_off_the_loop_from_the_first_tick(
        store, monkeypatch) -> None:
    """600 robot lines and one offer on their subject: the served tick prices
    it with no matcher call on the loop thread -- on the first tick, and on
    the tick after a newer turn lands (the lines are re-read and re-matched).
    RED before 650: `lines_of`, `words` and `match_words` ran on the loop,
    every line against the offer, inside the tick (the 324-390 ms holds)."""
    wall = _session(store, seed=650) + 5.0
    candidate = _offer(store, wall, "magic gathering card sleeves")
    clock = [wall]
    slow, ahead, gate = await _rig(store, clock)
    want = _plain_gate(store, wall).price(candidate, episode="e1", present=[WHO])
    assert want["subject_pressure"] > 0.0 and want["subject_words"], want
    loop_thread = threading.get_ident()
    on_loop = _spy(monkeypatch, loop_thread)
    slow.arm()

    def tick() -> dict[str, Any]:
        return gate.price(candidate, episode="e1", present=[WHO])

    got = await _served(ahead, gate, tick)
    assert got == want
    assert not on_loop, f"the subject matching ran on the loop: {sorted(set(on_loop))}"

    #: A newer exchange on the subject: the lines are new, matched again.
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "social",
                           "text": "Your magic gathering sleeves came today"},
                 writer="test")
    rid = store.append("turns", {"session_id": SESSION, "role": "user", "source": "voice",
                                 "text": "nice, the camera is charging"}, writer="test")
    wall2 = moment_mod._epoch(store.query("turns", where={"id": rid})[0]["ts"]) + 5.0
    monkeypatch.undo()
    want2 = _plain_gate(store, wall2).price(candidate, episode="e1", present=[WHO])
    on_loop = _spy(monkeypatch, loop_thread)
    clock[0] = wall2
    got2 = await _served(ahead, gate, tick)
    assert got2 == want2 and got2["subject_pressure"] > want["subject_pressure"]
    assert not on_loop, f"the subject matching ran on the loop: {sorted(set(on_loop))}"
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ------------------------------------------ (b) the read-ahead's named read


@pytest.mark.asyncio
async def test_a_closed_curiositys_note_is_read_ahead_not_on_the_loop(
        store, drained) -> None:
    """The watch line's read: `get state` <- `residents._raw` <-
    `note_for_key` <- `_offer_words`, for a want carrying a CLOSED curiosity's
    key (648's scan holds only the live ones). Served from the prefetch on the
    first tick, and its note still reaches the price. RED before 650:
    `ReadOnTheLoop` (`get state curiosity.q650-...`), caught in `LOOP_READS`."""
    wall = _session(store, seed=651, lines=40) + 5.0
    store.set("state", CLOSED_KEY, {"json": {
        "question": "why does the loom hum when it rains", "status": "resolved"}},
        writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "source": "social",
                           "text": "The loom hums whenever it rains"}, writer="test")
    candidate = _offer(store, wall, "the thing", store_key=CLOSED_KEY)
    want = _plain_gate(store, wall).price(candidate, episode="e1", present=[WHO])
    assert "loom" in want["subject_words"], ("the note never reached the price", want)
    slow, ahead, gate = await _rig(store, [wall])
    slow.arm()
    got = await _served(ahead, gate, lambda: gate.price(candidate, episode="e1",
                                                        present=[WHO]))
    assert not drained, list(drained)
    assert got == want
    assert not slow.on_loop, f"a store read ran on the loop thread: {slow.on_loop}"


# ------------------------------------- (c) the decider's answer is unchanged


def _pressure_before_650(lines, offer, *, now, lexicon=None):
    """`subject.pressure_on` as it stood at 70ab074c, verbatim: the reference."""
    want = offer if isinstance(offer, frozenset) else frozenset(offer)
    if not want:
        return 0.0, []
    total, named = 0.0, set()
    for line in lines:
        found = subject.match_words(line.get("words") or (), want, lexicon)
        if not found:
            continue
        subj = frozenset(found.words)
        if subject.turn_on_words(line.get("his_before") or (), subj, lexicon):
            continue
        later = (line.get("later") or [])[int(line.get("later_from") or 0):]
        if any(subject.turn_on_words(said, subj, lexicon) for at, said in later if at <= now):
            continue
        answered = line.get("answered_at")
        part = subject.common_pressure(
            float(line["at"]), now=now, weight=subject.W_SUBJECT,
            half_life=subject.SUBJECT_HL_S,
            answered_at=(float(answered) if answered is not None
                         and float(answered) <= now else None),
            answered_half_life=subject.SUBJECT_ANSWERED_HL_S)
        if part < subject.SUBJECT_PRUNE:
            continue
        total += part
        named |= subj
    return total, sorted(named)


@pytest.mark.asyncio
async def test_the_decider_picks_and_weighs_as_before_on_a_seeded_session(store) -> None:
    """The gate's pick and weights over a seeded session and four offers are
    the plain store's, served with the matching done ahead; and the split
    halves answer what `pressure_on` answered at 70ab074c, at every instant
    (his take-ups and his own raises landing between them). RED before 650:
    `subject.subject_matches` and `Gate.ahead_of_tick` do not exist."""
    wall = _session(store, seed=652, lines=200) + 5.0
    offers = [_offer(store, wall, text) for text in (
        "magic gathering card sleeves", "the hexapod servo motor",
        "a weekend hiking by the river", "the library novel chapter")]
    plain = _plain_gate(store, wall)
    want = [plain.price(c, episode="e1", present=[WHO]) for c in offers]
    assert sum(1 for w in want if w["subject_pressure"] > 0.0) >= 2, want
    _slow, ahead, gate = await _rig(store, [wall], spy=False)
    got = await _served(ahead, gate, lambda: [gate.price(c, episode="e1", present=[WHO])
                                              for c in offers])
    assert got == want
    assert (moment_mod.best_first(list(zip(offers, got, strict=True)))
            == moment_mod.best_first(list(zip(offers, want, strict=True))))
    lines = subject.lines_of(subject.read_turns(store, now=wall, session=SESSION))
    lexicon = subject.lexicon(store)
    first = float(lines[0]["at"])
    for c in offers:
        words = plain._offer_words(c)
        found = subject.subject_matches(lines, words, lexicon=lexicon)
        for now in (first, wall, wall + subject.SUBJECT_ANSWERED_HL_S,
                    wall + subject.SUBJECT_HL_S * 3):
            assert subject.pressure_from(found, now=now) == _pressure_before_650(
                lines, words, now=now, lexicon=lexicon)


# ------------------------------------- (d) a voice turn is not held by it


@pytest.mark.asyncio
async def test_a_voice_turn_arriving_during_a_match_is_not_delayed(store, monkeypatch) -> None:
    """While the tick's subject matching is in progress, a coroutine standing
    for his voice turn is scheduled on the loop: it runs to its end BEFORE
    the matching does. RED before 650: the matching ran on the loop thread,
    so nothing else on the loop could run until it returned."""
    wall = _session(store, seed=653, lines=60) + 5.0
    candidate = _offer(store, wall, "magic gathering card sleeves")
    _slow, ahead, gate = await _rig(store, [wall], spy=False)
    loop = asyncio.get_running_loop()
    loop_thread = threading.get_ident()
    voice_done = threading.Event()
    seen: dict[str, Any] = {"during": None, "on_loop": 0}
    real = subject.match_words

    async def his_turn() -> None:
        voice_done.set()

    def matching(*args: Any, **kwargs: Any) -> Any:
        if threading.get_ident() == loop_thread:
            seen["on_loop"] += 1
        elif seen["during"] is None:
            asyncio.run_coroutine_threadsafe(his_turn(), loop)
            seen["during"] = voice_done.wait(timeout=10.0)
        return real(*args, **kwargs)

    monkeypatch.setattr(subject, "match_words", matching)
    await _served(ahead, gate, lambda: gate.price(candidate, episode="e1", present=[WHO]))
    assert seen["during"] is True, "his turn did not run while the matching did"
    assert seen["on_loop"] == 0, f"{seen['on_loop']} matches ran on the loop"


# ---------------------------------- planning's addition: a held pass's cause


@pytest.mark.asyncio
async def test_a_pass_a_reply_took_writes_its_own_cause_on_its_runs_row(store) -> None:
    """Brief 600's held pass (an inner-life pass a reply took) ends ABORTED
    `held_for_reply`; its `runs` row's `error` names that cause. RED before
    650: `why._REASON_WHY` had no entry for it, so the row said `unknown`."""
    from brain.turn import why

    from tests.rules import test_600_what_a_voice_turn_still_waits_behind as t600

    await t600.test_a_pass_a_reply_took_writes_nothing_and_ends_held_not_error(store)
    held = [r for r in store.query("runs", order="id") if r["state"] == "ABORTED"]
    assert [r["error"] for r in held] == ["held_for_reply"], held
    assert getattr(why, "WHY_HELD_FOR_REPLY", None) == "held_for_reply"
    assert why.WHY_HELD_FOR_REPLY in why.WHYS
