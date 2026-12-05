"""BRIEF 810 (section 9, the agenda): the answered-twin test is a lookup.

On live (12-05, 808 landed) `pursuit` was 15.7 s of the agenda collect's
29.1 s, and all of it was `topics.answered_twin`: each of 352 asked rows was
compared with the 838 answered by computing BOTH questions' words
(`subject.words`, `_initials_of` and `stem` under it) for every pair --
248,094 calls a collect (gx10-1 profile, read-only, 14:13Z). Now each
question's words are computed once per collect, in the collect's cache, and
the answered pool is indexed by word (`topics.TwinIndex`): a row's
candidates are the answered rows sharing `TWIN_MIN_SHARED` of its words, and
on those the comparison is the one it always was. No threshold moved, no row
left out: the twin of every asked row equals the old pairwise function's,
which this file holds verbatim (`_pairwise_twin`).
"""

from __future__ import annotations

import contextlib
import random
import threading
import time

import pytest
from brain.store import Store, read_clock

from mind import agenda, pursuit, subject, topics

WRITER = "test-810"
#: Live sizes, gx10-1 mode=ro 12-05: the asked rows pursuit tests, and the
#: answered pool (`resolve_via` asked, resolved).
LIVE_ASKED = 352
LIVE_ANSWERED = 838

NOUNS = ("lamp hallway bulb garden tomato bicycle chain guitar string kettle window "
         "shelf book river bridge coffee grinder printer cable desk chair keyboard "
         "monitor sweater sleeve jacket boots camera tripod battery charger router "
         "playlist album concert drummer piano violin recipe pasta oven bread "
         "flour yeast garage ladder paint brush canvas sketch notebook calendar "
         "meeting deadline project robot servo motor sensor wheel bracket screw "
         "drill solder board circuit display speaker headphones podcast episode "
         "season movie theatre ticket station train platform weather umbrella "
         "jogging marathon shoes knee doctor appointment dentist pharmacy").split()
VERBS = ("fixed finished started bought replaced moved painted tested built played "
         "watched cooked planned visited ordered cleaned tuned charged wired").split()
NAMES = ("Slay the Spire", "Magic: The Gathering", "Hollow Knight", "Stardew Valley",
         "Raspberry Pi", "Home Assistant", "Dungeons and Dragons", "Blue Prince")
OPENERS = ("Did you", "Have you", "When you", "Why did you", "How long since you",
           "Was it you who", "About the weekend: did you")


def _question(rng: random.Random, nouns: list[str]) -> str:
    """A live-shaped question: an opener, a verb, nouns, sometimes a name or
    initials (so `_initials_of` does its live work)."""
    parts = [rng.choice(OPENERS), rng.choice(VERBS), "the", nouns[0]]
    for noun in nouns[1:]:
        parts += [rng.choice(("and the", "with the", "near the", "for the")), noun]
    if rng.random() < 0.4:
        parts += ["while playing", rng.choice(NAMES)]
    if rng.random() < 0.15:
        parts += ["or the", rng.choice(("MTG", "DnD", "HK", "RPi")), "thing"]
    tail = rng.choice(("?", " last week?", ", or was that someone else?",
                       " before the meeting on Friday?"))
    return " ".join(parts) + tail


def _seed() -> tuple[list[tuple[str, dict]], list[tuple[str, dict]]]:
    """352 asked rows and 838 answered, deterministic: a fifth of the asked
    re-word an answered question (its nouns, reshuffled, one added; most stay
    twins), a fifth
    share two of its nouns and no more (a near miss), the rest are new."""
    rng = random.Random(810)
    iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
    answered_nouns = [rng.sample(NOUNS, rng.randint(3, 6)) for _ in range(LIVE_ANSWERED)]
    answered = [(f"curiosity.answered-{i:04d}",
                 {"question": _question(rng, nouns), "status": "resolved",
                  "resolve_via": "asked", "kind": "question", "origin": "live",
                  "resolved_at": iso, "answer": "Yes, last week."})
                for i, nouns in enumerate(answered_nouns)]
    asked = []
    for i in range(LIVE_ASKED):
        roll = i % 5
        if roll == 0:
            nouns = list(rng.choice(answered_nouns))
            rng.shuffle(nouns)
            nouns.append(rng.choice(NOUNS))
        elif roll == 1:
            base = rng.choice(answered_nouns)
            nouns = base[:2] + rng.sample([n for n in NOUNS if n not in base], 4)
        else:
            nouns = rng.sample(NOUNS, rng.randint(3, 6))
        asked.append((f"curiosity.asked-{i:04d}",
                      {"question": _question(rng, nouns), "status": "open",
                       "kind": "question", "origin": "live", "resolve_via": "ask him",
                       "about": "person:ryan", "salience": 0.3 + (i % 7) / 10,
                       "first_seen": iso, "created_at": iso,
                       "details": [{"text": f"He mentioned the {nouns[0]} on the call.",
                                    "at": iso}]}))
    return asked, answered


def _pairwise_twin(row, answered) -> str:
    """The 809 `topics.answered_twin` (11ba62dd6), verbatim but for its pool
    being handed: every pair, both questions' words computed for it."""
    from mind import subject as subj

    mine = subj.words(topics._question(row))
    if len(mine) < topics.TWIN_MIN_SHARED:
        return ""
    for key, other in answered:
        if str(other.get("status") or "") != "resolved" \
                or str(other.get("resolve_via") or "") not in topics.ANSWERED_VIA:
            continue
        theirs = subj.words(topics._question(other))
        shared = mine & theirs
        if len(shared) >= topics.TWIN_MIN_SHARED and \
                len(shared) >= topics.TWIN_SHARE * min(len(mine), len(theirs)):
            return str(key)
    return ""


@pytest.fixture(scope="module")
def seed():
    return _seed()


@pytest.fixture(scope="module")
def live_store(tmp_path_factory, seed):
    asked, answered = seed
    path = tmp_path_factory.mktemp("s810") / "hexapod-810.db"
    with Store.open(path) as store:
        for key, row in asked + answered:
            store.set("state", key, {"json": row}, writer=WRITER)
        yield store


class _Counted:
    """`subject.words`, counting each call by its text."""

    def __init__(self) -> None:
        self.real = subject.words
        self.calls: dict[str, int] = {}
        self.on = False

    def __call__(self, text):
        if self.on:
            self.calls[str(text)] = self.calls.get(str(text), 0) + 1
        return self.real(text)

    @contextlib.contextmanager
    def stage(self, name: str):
        """Counting inside the two faculties' stages only (the collect's
        look words the raised item's question for its own reasons)."""
        self.on = name in ("pursuit", "topics")
        try:
            yield
        finally:
            self.on = False


@contextlib.contextmanager
def _busy_thread():
    """799c's method: one busy Python thread beside the work."""
    stop = threading.Event()

    def spin() -> None:
        n = 0
        while not stop.is_set():
            n += 1

    t = threading.Thread(target=spin, daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()


class _Stages:
    def __init__(self) -> None:
        self.seen: dict[str, dict[str, float]] = {}

    @contextlib.contextmanager
    def __call__(self, name: str):
        t0 = time.monotonic()
        with read_clock.counting() as tally:
            yield
        self.seen[name] = {"s": time.monotonic() - t0, "rows": tally.rows}


# ------------------------------------------------------------- exactness


def test_the_twin_of_every_asked_row_is_the_pairwise_one(live_store, seed, monkeypatch):
    """Row for row, at live size, the index answers what the pairwise test
    answered, through the collect's index (`twin_index`) and through a
    handed pool alike. The seed holds twins, near misses (two shared words,
    under `TWIN_SHARE`) and strangers, so both answers are exercised. The
    pairwise reference runs with `subject.words` remembered by text (it is
    pure, so the answer is the same; only its 295,000 recomputations go).
    RED on 809 (11ba62dd6): `topics.twin_index` does not exist."""
    asked, answered = seed
    pool = sorted(answered)
    real = subject.words
    memo: dict[str, frozenset] = {}

    def remembered(text):
        if text not in memo:
            memo[text] = real(text)
        return memo[text]

    monkeypatch.setattr(subject, "words", remembered)
    old = {key: _pairwise_twin(row, pool) for key, row in asked}
    monkeypatch.setattr(subject, "words", real)
    twins = [k for k, v in old.items() if v]
    assert len(twins) >= LIVE_ASKED // 8, "fixture: most re-worded asked rows are twins"
    assert len(twins) < LIVE_ASKED, "fixture: not every row is a twin"
    near = [k for k, row in asked if not old[k] and any(
        len(real(topics._question(row)) & real(topics._question(o)))
        >= topics.TWIN_MIN_SHARED for _k, o in pool)]
    assert near, "fixture: rows sharing two words that are not twins"

    index = topics.twin_index(live_store, cache={})
    assert {key: topics.answered_twin(live_store, row, index=index)
            for key, row in asked} == old
    assert {key: topics.answered_twin(live_store, row, answered=pool)
            for key, row in asked} == old
    assert {key: topics.answered_twin(live_store, row) for key, row in asked[:40]} == \
        {key: old[key] for key, _r in asked[:40]}


def test_the_index_holds_every_answered_row_and_only_those(live_store, seed):
    """No row left out: every `ANSWERED_VIA` resolved row is in the index, in
    the pool's order, and a resolved row answered another way is not."""
    _asked, answered = seed
    pool = sorted(answered) + [("curiosity.searched", {
        "question": "Did you fix the lamp and the bulb?", "status": "resolved",
        "resolve_via": "search"})]
    index = topics.TwinIndex(pool)
    assert index.keys == [k for k, _r in sorted(answered)]
    assert topics.answered_twin(
        live_store, {"question": "Did you fix the lamp and the bulb?"},
        answered=pool[-1:]) == ""


# ----------------------------------------------------- once per row, in time


def test_each_question_s_words_are_computed_once_a_collect(live_store, seed, monkeypatch):
    """`subject.words` is called at most once per row in a collect's pursuit
    and topics stages together: the asked rows and the answered pool alike.
    RED on 809: 265,460 calls, 352 x 838 pairs each wording both questions."""
    asked, answered = seed
    counted = _Counted()
    monkeypatch.setattr(subject, "words", counted)
    agenda.collect(live_store, now=time.time(), writers=(pursuit, topics),
                   stage=counted.stage)
    #: the seed's questions.
    questions = {topics._question(r) for _k, r in asked + answered}
    on_rows = {t: n for t, n in counted.calls.items() if t in questions}
    assert sum(on_rows.values()) <= len(asked) + len(answered), sum(on_rows.values())
    assert max(on_rows.values()) == 1, max(on_rows.values())
    assert {topics._question(r) for _k, r in asked} <= set(on_rows)


def test_the_pursuit_stage_is_under_a_second(live_store, seed, capsys):
    """A collect's pursuit stage at live size takes under 1 s with no busy
    thread, and is stated beside one (799c's method). RED on 809: 352 x 838
    pairs of `subject.words` (15.7 s on live)."""
    asked, _answered = seed
    alone = _Stages()
    agenda.collect(live_store, now=time.time(), writers=(pursuit,), stage=alone)
    busy = _Stages()
    with _busy_thread():
        agenda.collect(live_store, now=time.time(), writers=(pursuit,), stage=busy)
    with capsys.disabled():
        print(f"\n810 seed ({LIVE_ASKED} asked, {LIVE_ANSWERED} answered): pursuit "
              f"{alone.seen['pursuit']['s']:.3f} s alone, "
              f"{busy.seen['pursuit']['s']:.3f} s beside a busy thread")
    #: fixture: every asked row reached the twin test.
    assert len(pursuit.asked_rows(live_store, now=time.time())) + \
        sum(1 for _k, r in asked if topics.answered_twin(live_store, r)) == LIVE_ASKED
    assert alone.seen["pursuit"]["s"] < 1.0, alone.seen
    assert busy.seen["pursuit"]["s"] < 3.0, busy.seen
