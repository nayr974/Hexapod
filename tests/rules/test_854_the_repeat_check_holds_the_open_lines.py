"""BRIEF 854 (personality.md 3.4; 697c: a line already open in other words is
not minted again): the repeat check holds the open lines warm.

697c's check had never worked live: every call since 11-30 (750 of 750) died
on its 10 s deadline, because each call re-embedded every open item's line
(833 to 1,053) and the per-process cache filled only on success. Now 799's
pattern: the open items' line vectors are held warm (`line_repeat.AgendaLines`,
kept in `memory_vectors` by row and words' hash, loaded at boot on the warm
memory's keeper, extended on an add, dropped on a close), a call embeds ONLY
its new line and the comparison is a matrix product. The threshold and the
rule (`curiosity.repeat_of`, `LINE_REPEAT_BAR`) are unchanged.

THE EMBEDDER'S COST IS MODELLED, NOT SLEPT: the doubles raise the gateway's own
`DeadlineExceeded` when a call's texts at `COST_S` each pass its `deadline_s`
(live, 833+ lines never fit 10 s), so main's every-open-line call fails exactly
as it did live, with no clock in the test. The "inside 1 s" bound is the
call's own monotonic elapsed time around ONE awaited call, beside the count of
texts it embedded (exactly one): the count is the claim, the 1 s bound is
generous (the call is a 1000 x 384 product, milliseconds) so a loaded parallel
run cannot trip it. Each test was seen RED on cad7c3134.

DOUBLES ONLY: a real `Store` under tmp_path, never the live one.
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
import time

import pytest
from brain.gateway.errors import DeadlineExceeded
from brain.mind_loop import line_repeat
from brain.store import Store
from mind.common import epoch

from mind import curiosity

pytestmark = pytest.mark.asyncio

WRITER = "test-854"
#: Live, 12-05: 833 to 1,053 open lines per call, 0 of 750 inside 10 s.
OPEN_LINES = 1000
COST_S = 0.012
#: The replay's own pair (bench, 7 days to 12-06): an open line and the
#: paraphrase the faculties minted again, and a line about something else.
OPEN_LINE = "Which Spire boss beat you last?"
PARAPHRASE = "Which Spire boss actually killed you last?"
UNRELATED = "Is the desk lamp new?"
REAL = frozenset({OPEN_LINE, PARAPHRASE, UNRELATED})


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-854.db") as handle:
        yield handle


@pytest.fixture(autouse=True)
def _no_held_left():
    yield
    getattr(line_repeat, "_HELD", {}).clear()


def _vec(text: str) -> list[float]:
    """A bag of words hashed into 384 dims, unit length (799's)."""
    out = [0.0] * 384
    for word in re.findall(r"[a-z0-9]{3,}", text.lower()):
        out[int(hashlib.sha1(word.encode()).hexdigest(), 16) % 384] += 1.0
    norm = math.sqrt(sum(x * x for x in out))
    return [x / norm for x in out] if norm else out


_BGE: list = []


def _bge():
    from brain.gateway.embed import BgeSmallEmbedder

    if not _BGE:
        emb = BgeSmallEmbedder()
        if not emb.available():
            pytest.skip("no bge-small snapshot on this box")
        _BGE.append(emb)
    return _BGE[0]


class Gateway:
    """`embed` with the embedder's cost modelled against the call's deadline."""

    def __init__(self, real: bool = False) -> None:
        self.calls: list[tuple[list[str], str]] = []
        self.real = real

    async def embed(self, texts, *, deadline_s=None, **kw):
        texts = [str(t) for t in texts]
        self.calls.append((texts, str((kw.get("tags") or {}).get("consumer") or "")))
        if deadline_s is not None and len(texts) * COST_S > float(deadline_s):
            raise DeadlineExceeded(f"{len(texts)} texts past {deadline_s} s",
                                   tier="embed", deadline_s=deadline_s)
        out = [_vec(t) for t in texts]
        if self.real:
            want = [i for i, t in enumerate(texts) if t in REAL]
            if want:
                made = _bge().encode([texts[i] for i in want])
                for i, v in zip(want, made, strict=True):
                    out[i] = list(v)
        return out

    def texts(self, consumer: str = line_repeat.CONSUMER) -> list[str]:
        return [t for batch, c in self.calls if c == consumer for t in batch]


def _seed(store, n: int, *, extra: tuple[str, ...] = ()) -> tuple[list[str], float]:
    """`n` open agenda items (and `extra`), each its own line. The instant is
    the last row's own stamp."""
    keys = []
    lines = [*extra, *(f"Did the parcel number {i} from shelf {i * 7} ever arrive?"
                       for i in range(n))]
    for i, line in enumerate(lines):
        key = f"curiosity.bench-854-{i:04d}"
        store.set("state", key, {"json": {"question": line, "status": "open",
                                          "origin": "page", "kind": "question"}},
                  writer=WRITER)
        keys.append(key)
    now = float(epoch(store.get("state", keys[-1])["updated_at"]))
    return keys, now


async def _held(store, gateway):
    """The keeper's build, as a boot leaves it (absent on main: nothing)."""
    if not hasattr(line_repeat, "AgendaLines"):
        return None
    lines = line_repeat.AgendaLines(store)
    line_repeat.hold(lines)
    await lines.keep(gateway)
    return lines


async def test_with_a_thousand_open_lines_a_call_embeds_one_text_inside_a_second(store):
    """RED on cad7c3134: the call embedded the new line and all 1,000 open
    lines in one request, which passed its 10 s deadline (`DeadlineExceeded`,
    as live 750 of 750) and returned None: no repeat judged."""
    keys, _now = _seed(store, OPEN_LINES)
    keeper = Gateway()
    await _held(store, keeper)
    gateway = Gateway()
    began = time.monotonic()
    got = await line_repeat.line_vectors(store, gateway, ["Did you ever water the fern?"])
    elapsed = time.monotonic() - began
    assert got is not None, f"no vectors: the call embedded {len(gateway.texts())} texts"
    assert gateway.texts() == ["Did you ever water the fern?"], len(gateway.texts())
    assert len(gateway.calls) == 1
    assert elapsed < 1.0, elapsed
    assert len(got) == OPEN_LINES + 1


async def test_a_paraphrase_of_an_open_line_is_a_repeat_and_an_unrelated_line_is_not(store):
    """The bar and the rule unchanged (`LINE_REPEAT_BAR`), the comparison a
    matrix product against the held lines, among 1,000 open items. RED on
    cad7c3134: the call passed its deadline, so nothing was judged a repeat."""
    keys, now = _seed(store, OPEN_LINES, extra=(OPEN_LINE,))
    await _held(store, Gateway(real=True))
    gateway = Gateway(real=True)
    para = await line_repeat.line_vectors(store, gateway, [PARAPHRASE])
    repeat = curiosity.repeat_of(store, PARAPHRASE, para, now=now)
    assert repeat is not None, "the paraphrase was not judged a repeat"
    assert repeat[0] == keys[0] and repeat[2] == OPEN_LINE
    assert repeat[1] >= curiosity.LINE_REPEAT_BAR
    other = await line_repeat.line_vectors(store, gateway, [UNRELATED])
    assert other is not None
    assert curiosity.repeat_of(store, UNRELATED, other, now=now) is None
    assert gateway.texts() == [PARAPHRASE, UNRELATED]


async def test_a_restart_loads_the_vectors_and_embeds_none(store):
    """The keeper's vectors are kept in `memory_vectors`; a new process's boot
    (the warm memory's, on its worker) takes them all and embeds nothing.
    RED on cad7c3134: no `agenda` on the warm memory, nothing kept."""
    from brain.context.warm_memory import WarmMemory

    keys, _now = _seed(store, 40)
    await _held(store, Gateway())
    getattr(line_repeat, "_HELD", {}).clear()
    #: the restart: a new keeper on the same file.
    lines = line_repeat.AgendaLines(store)
    line_repeat.hold(lines)
    warm = WarmMemory(store, agenda=lines)
    await asyncio.to_thread(warm.boot)
    after = Gateway()
    await lines.keep(after)
    assert after.calls == [], after.calls
    assert lines.health()["vectors"] == len(keys) == lines.counters["kept_loaded"]
    call = Gateway()
    got = await line_repeat.line_vectors(store, call, ["Did you ever water the fern?"])
    assert call.texts() == ["Did you ever water the fern?"] and len(got) == len(keys) + 1


async def test_a_closed_items_vector_is_gone(store):
    """Resolved, its vector leaves the held matrix and its `memory_vectors`
    row is deleted (the state hook marks it; the keeper drops it). An added
    item is held with the vector the call already made. RED on cad7c3134."""
    from brain.context.warm_memory import WarmMemory

    keys, now = _seed(store, 6)
    lines = line_repeat.AgendaLines(store)
    line_repeat.hold(lines)
    warm = WarmMemory(store, agenda=lines)
    warm.attach()
    warm.boot()
    keeper = Gateway()
    await lines.keep(keeper)
    closed = keys[2]
    question = store.get("state", closed)["json"]["question"]
    assert store.get("memory_vectors", line_repeat.vector_key(closed)) is not None
    curiosity.resolve(store, closed, "it came on tuesday", now=now + 60, tell=False)
    await lines.keep(keeper)
    assert store.get("memory_vectors", line_repeat.vector_key(closed)) is None
    assert lines.health()["held"] == len(keys) - 1
    got = await line_repeat.line_vectors(store, Gateway(), ["Did you ever water the fern?"])
    assert question not in got
    #: added: the minted line's vector is the one its call made, not embedded again.
    store.set("state", "curiosity.bench-854-new", {"json": {
        "question": "Did you ever water the fern?", "status": "open", "origin": "loom",
        "kind": "question"}}, writer=WRITER)
    before = len(keeper.calls)
    await lines.keep(keeper)
    assert len(keeper.calls) == before and lines.health()["held"] == len(keys)
    assert store.get("memory_vectors", "agenda:curiosity.bench-854-new") is not None
