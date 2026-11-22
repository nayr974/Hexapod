"""BRIEF 531: a presence turn's prompt is as cached as it was.

STEP 0 (gx10-1, read-only, 2026-11-17): NO BLOCK MOVES. For each of the four
presence turns since 509's publish (22:13:47Z), `cached_tokens` equals EXACTLY
the prefix of the session's last seal before it (`history_reseed`
`prefix_tokens_after`): 22400 of 26517, 25600 of 33300, 28800 of 31183, 24000
of 36921. The uncached remainder is the OPEN span between that seal and the
tail -- 90, 350, 87 and 204 overheard rows written since the seal (the last
also carrying 473 more from before the 04:28Z boot) -- and the `grew` reseal
right after each turn (1->4, 3->8, 5->7, 2->10 blocks) is the size of it.

WHY THE SPAN STAYED OPEN. An overheard row has no run, and
`SessionHistory.append_rows` held every run-less row PENDING until a row of
another run arrived, so the overheard lines entered the region only when the
presence turn's own user row flushed them, after every seal and every warm.
And the per-turn seal fires on an assistant row only (`Brain._on_turn_row`),
so nothing sealed them while he was away and the music was overheard. A voice
turn of his pays the same, but his turns follow each other and few lines lie
between; an arrival follows an absence. The same mechanism read 0.839 on the
presence turn of 2026-11-16 01:31Z, before 509: 509's label is not the cause.

THE BUILD. An overheard line joins the region at once (it has no reply to
wait for), and `Brain._on_turn_row` seals the region once a block's worth of
overheard words is open (`history.overheard_line_words`), so the warm holds
the lines before he arrives. The sealed prefix only ever grows; nothing is
dropped; the tail (own_line included) is untouched.

DOUBLES ONLY: a real `Store` under tmp_path, the real `ContextAssembler`, a
word-count tokenizer, a `LiveBlockSource` whose own_line is a fixed line.
Every arm was seen to fail on the pre-531 tree.
"""

from __future__ import annotations

import pathlib
from types import SimpleNamespace

import pytest
from brain.context import history as history_mod
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.store import Store

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
SESSION = "reachy"
BLOCK = 1600
OWN = "## A line of your own\nYou said: I found out what the MoFi sticker means."


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "bench-531.db") as s:
        yield s


def stub_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


class OwnLineLive(LiveBlockSource):
    """The live source with an own_line slot open (or shut) by hand."""

    def __init__(self, store, line: str = "") -> None:
        super().__init__(store, count_tokens=stub_tokens)
        self.line = line

    def own_line(self, session_id: str) -> str:
        return self.line


def assembler(store, live) -> ContextAssembler:
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK, live=live,
                           #: BRIEF 577: as the brain builds it, the tail held.
                           history=history_mod.HistorySource(store, tail=True),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    return asm


def say(store, run: str, user: str, reply: str) -> None:
    store.append("turns", {"session_id": SESSION, "role": "user", "text": user,
                           "source": "voice", "run_id": run}, writer="test")
    store.append("turns", {"session_id": SESSION, "role": "assistant", "text": reply,
                           "run_id": run}, writer="test")


def overhear(store, n: int) -> list[str]:
    lines = [f"and the lights will guide you home verse {i} ignite your bones"
             for i in range(n)]
    for text in lines:
        store.append("turns", {"session_id": SESSION, "role": "user", "text": text,
                               "source": "overheard", "speaker": "speaker_1"},
                     writer="test")
    return lines


def seal(asm) -> None:
    """What the brain does on a seal: read the store, then re-pad."""
    asm.refresh_history(SESSION)
    asm.seal_history(SESSION, stub_tokens)


def system(asm, text: str, **kw) -> str:
    return asm.build(text, session_id=SESSION, **kw).messages[0]["content"]


def the_case(store, live):
    asm = assembler(store, live)
    say(store, "r1", "what is that sticker on the record", "It means a half-speed master.")
    seal(asm)  # the per-turn seal after his reply
    voice = system(asm, "Yeah.")
    voice_warm = system(asm, "", sealed_only=True)
    lines = overhear(store, 300)  # he is away; the music is overheard
    seal(asm)  # the overheard seal, before he comes back
    warm = system(asm, "", sealed_only=True)
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "(he is back)",
                           "source": "presence", "run_id": "rp"}, writer="test")
    presence = system(asm, "(he is back)",
                      system_context="He has just come into the room.")
    return voice, voice_warm, warm, presence, lines


def assert_cached(voice, voice_warm, warm, presence, lines):
    assert voice.startswith(voice_warm), "the voice turn does not carry its warm"
    assert presence.startswith(voice_warm), "the presence turn moved a sealed byte"
    assert presence.startswith(warm), "the presence turn does not carry the last warm"
    open_span = presence[len(warm):]
    assert not [t for t in lines if t in open_span], (
        "overheard lines lie OPEN between the warm and the tail: the engine "
        "prefills them on his arrival")
    assert all(t in warm for t in lines), "an overheard line was dropped"


def test_a_presence_turn_after_a_voice_turn_shares_the_warm_up_to_the_tail(store):
    assert_cached(*the_case(store, OwnLineLive(store)))


def test_the_same_with_an_own_line_slot_open(store):
    live = OwnLineLive(store, OWN)
    voice, voice_warm, warm, presence, lines = the_case(store, live)
    assert_cached(voice, voice_warm, warm, presence, lines)
    assert OWN not in voice_warm and OWN not in warm, "own_line is in the sealed prefix"


def test_an_overheard_line_joins_the_region_without_waiting_for_a_run(store):
    region = history_mod.SessionHistory(SESSION, block=BLOCK,
                                        layout=history_mod.LAYOUT_PER_TURN)
    rows = [{"id": 1, "session_id": SESSION, "role": "user", "text": "la la la",
             "source": "overheard", "run_id": None}]
    assert region.append_rows(rows) == 1
    assert region.turns == 1 and region.needs_reseal


# ------------------------------------------------ the wiring: Brain._on_turn_row


class NowLoop:
    def call_soon_threadsafe(self, fn, *args):
        fn(*args)


def hooked_brain(store):
    from brain.app import Brain, Config

    brain = Brain(Config(tier_a_url="http://127.0.0.1:1/offline",
                         prompts_root=str(PROMPTS)))
    brain.store = store
    brain.assembler = SimpleNamespace(block=BLOCK)
    brain._history_loop = NowLoop()
    scheduled: list[str] = []
    brain._schedule_per_turn_seal = scheduled.append
    return brain, scheduled


def test_overheard_rows_seal_the_region_once_a_block_of_them_is_open(store):
    brain, scheduled = hooked_brain(store)
    per_line = history_mod.overheard_line_words(
        {"text": "and the lights will guide you home verse 0 ignite your bones"})
    need = -(-int(BLOCK * history_mod.WORDS_PER_TOKEN) // per_line)
    for _ in range(need - 1):
        overhear(store, 1)
        brain._on_turn_row("turns")
    assert scheduled == [], "a seal per overheard line would add a block per line"
    overhear(store, 1)
    brain._on_turn_row("turns")
    assert scheduled == [SESSION], "a block of open overheard lines was not sealed"
    overhear(store, 1)
    brain._on_turn_row("turns")
    assert scheduled == [SESSION], "the count did not restart at the seal"


def test_a_reply_still_seals_and_restarts_the_overheard_count(store):
    brain, scheduled = hooked_brain(store)
    overhear(store, 10)
    brain._on_turn_row("turns")
    say(store, "r2", "hello", "Hi.")
    brain._on_turn_row("turns")
    assert scheduled == [SESSION]
    assert brain._overheard_open.get(SESSION, 0) == 0


# ---------------------------------------- BRIEF 577: the prefix, before/after


def voice_turn_prefix(store, *, tail: bool) -> tuple[int, int]:
    """His voice turn after two exchanges, each sealed as the brain seals it:
    the turn's cached prefix and its warm's, with the tail held or not."""
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens, block=BLOCK,
                           live=OwnLineLive(store),
                           history=history_mod.HistorySource(store, tail=tail),
                           history_layout=history_mod.LAYOUT_PER_TURN)
    asm.align(stub_tokens)
    seal(asm)
    warm = asm.build("", session_id=SESSION, sealed_only=True)
    voice = asm.build("Yeah.", session_id=SESSION)
    return voice.prefix_tokens, warm.prefix_tokens


def test_577_the_voice_turns_cached_prefix_ends_where_the_tail_begins(store, capsys):
    """577 ruling (a): the tail's lines are held out of the seal, so the
    cached prefix is the seal WITHOUT them -- shorter by the blocks the last
    exchanges sealed -- and still the warm's, byte for byte."""
    say(store, "r1", "what is that sticker on the record", "It means a half-speed master.")
    say(store, "r2", "who presses them", "A plant in California, mostly.")
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "Yeah.",
                           "source": "voice", "run_id": "r3"}, writer="test")
    before, before_warm = voice_turn_prefix(store, tail=False)
    after, after_warm = voice_turn_prefix(store, tail=True)
    with capsys.disabled():
        print(f"\n577 cached prefix, voice turn: before {before} (warm {before_warm}), "
              f"after {after} (warm {after_warm}), block {BLOCK}")
    assert before == before_warm and after == after_warm, "the turn is not its warm"
    assert after < before and (before - after) % BLOCK == 0, (
        "the tail's blocks did not leave the seal whole")
