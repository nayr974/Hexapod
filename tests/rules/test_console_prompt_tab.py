"""Task 98: the console's Prompt tab, end to end -- assemble, ring, route, payload.

Ryan asked to see "all the context that's fed to the robot each prompt in its
own tab". Three things have to hold for that to be worth looking at, and this
file tests them as ONE SEQUENCE rather than as three predicates, for CLAUDE.md's
reason ("a test per guard cannot see a fault in their composition, because each
mutant removes one guard from a harness that hands it the state it wants"):

1. `ContextAssembler.build` puts the assembly in its ring, bounded per session;
2. the ring's numbers are the ones the assembler actually built -- the blocks
   are spans of the message that was sent and the tail slots sum to
   `AssembledContext.tail_tokens`, not to a second, drifting count;
3. the route hands that to the console behind `CONSOLE_TOKEN`, and **nothing
   else** -- no store row, no ledger row, no log line, no file.

(3) is the hard line and it is asserted, not assumed: every test that drives a
prompt drives a distinctive marker through it and then searches every sink on
the box for that marker.
"""

from __future__ import annotations

import logging
import pathlib
import types

import pytest
from brain.console import mount_console
from brain.context.assembly import (
    PROMPT_RING_PER_SESSION,
    PROMPT_RING_SESSIONS,
    SEALED_KINDS,
    ContextAssembler,
    LiveBlockSource,
    PromptRing,
)
from brain.context.history import HistorySource
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.rules.live_state import no_live_state_dir  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parents[2]
PROMPTS = REPO / "prompts"
TOKEN = "console-token-for-the-tests"
SESSION = "reachy"
NOW = 1_788_600_000.0

#: The one string that must never leave the process except through the console
#: route. It is in the user's words, in the prelude and in the directive, so a
#: leak from any of the three sinks would carry it.
MARKER = "zqxj-marker-98"

#: The gist as perception folds it onto `state.room_now`: prose, longer than
#: `GIST_MAX_CHARS`, so the Scene line in the prompt is a clamp of it and the
#: tab has something to show beside the line.
GIST_TEXT = (
    "A man in a grey jumper sits at a desk under a shelf of records, typing on "
    "a mechanical keyboard beside a white mug, while a guitar leans against the "
    "wall behind him and the window shows late afternoon light."
)


def stub_tokens(text: str) -> int:
    """bench/03/loadgen.py's convention, as `tests/rules/test_context.py` uses it."""
    return int(round(len(text.split()) / 0.75))


def assembler(**kw) -> ContextAssembler:
    kw.setdefault("count_tokens", stub_tokens)
    return ContextAssembler(PROMPTS, **kw)


def _iso(now: float, ago_s: float) -> str:
    import datetime

    return (datetime.datetime.fromtimestamp(now - ago_s, datetime.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def room_row(*, gist_age_s: float = 40.0, gist: str | None = GIST_TEXT) -> dict:
    return {
        "ts": _iso(NOW, 5.0), "camera_ok": True, "people": 1, "unknowns": 0,
        "last_present_ts": _iso(NOW, 5.0), "names": ["Ryan"],
        "gist": None if gist is None else {
            "text": gist, "ts": _iso(NOW, gist_age_s), "age_s": round(gist_age_s, 3),
            "tier": "b", "etag": '"5c925f22-j407982"'},
    }


@pytest.fixture
def wired(tmp_path):
    """A brain-shaped object with a live assembler, and the console over it."""
    with Store.open(tmp_path / "hexapod.db") as store:
        store.set("state", "room_now", {"json": room_row()}, writer="perception.room")
        store.set("entities", "person:ryan",
                  {"kind": "person", "label": "Ryan", "last_seen": _iso(NOW, 4.0),
                   "confidence": 0.9, "source": "fused"}, writer="test")
        asm = assembler(prelude=f"Today the prelude says {MARKER}.",
                        live=LiveBlockSource(store, count_tokens=stub_tokens))
        asm.align()
        brain = types.SimpleNamespace(
            assembler=asm, tools=types.SimpleNamespace(names=lambda: ["recall", "look"]),
            hub=None, engine=None)
        app = FastAPI()
        mount_console(app, store=store, token=TOKEN, brain=brain,
                      session_id=SESSION, serve_static=False)
        with TestClient(app) as client:
            yield types.SimpleNamespace(store=store, asm=asm, client=client,
                                        root=tmp_path, app=app)


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def sinks(root: pathlib.Path) -> list[tuple[str, bytes]]:
    """Every byte this brain wrote to disk, by path.

    The store is a SQLite file with a WAL beside it, so the scan is over the
    whole directory rather than over a `SELECT`: a `SELECT` proves the text is
    not in the columns a reader knows to ask for, and the question here is
    whether it is anywhere at all -- including a table nobody named, a journal,
    or a file some part of this path decided to write.
    """
    return [(str(p), p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()]


# =========================================================== 1. the ring's bound


def test_the_ring_holds_twenty_per_session_and_the_twenty_first_evicts_the_oldest():
    """The bound is per session, and one session's traffic never evicts another's."""
    asm = assembler()
    for i in range(PROMPT_RING_PER_SESSION + 1):
        asm.build(f"turn {i} {MARKER}", now=NOW + i, session_id="a")
    for i in range(3):
        asm.build(f"other {i} {MARKER}", now=NOW + i, session_id="b")

    held_a = asm.prompts.entries("a")
    assert len(held_a) == PROMPT_RING_PER_SESSION, "the ring holds twenty per session"
    assert [e.id for e in held_a] == list(range(21, 1, -1)), \
        "newest first, and the first turn assembled is the one that fell off"
    assert asm.prompts.get(1) is None, "the 21st turn evicted the 1st"
    assert asm.prompts.get(2) is not None

    assert len(asm.prompts.entries("b")) == 3, "session b kept all three"
    assert asm.prompts.health()["evicted"] == 1
    assert asm.prompts.health()["sessions"] == 2


def test_a_new_session_evicts_the_least_recently_built_one_and_only_that():
    """Sessions cannot accumulate: the ring is bounded in sessions too."""
    asm = assembler()
    for i in range(PROMPT_RING_SESSIONS + 2):
        asm.build(f"hello from {i}", now=NOW + i, session_id=f"s{i}")
    health = asm.prompts.health()
    assert health["sessions"] == PROMPT_RING_SESSIONS
    assert health["evicted_sessions"] == 2
    assert asm.prompts.latest("s0") is None and asm.prompts.latest("s1") is None
    assert asm.prompts.latest("s2") is not None


def test_a_paced_turns_re_assemblies_are_one_entry_and_are_counted():
    """`_messages_for` runs once per burst and once per tool iteration.

    Twenty entries would otherwise be four turns, which is not what a picker of
    "the last 20 turns" means.
    """
    asm = assembler()
    # The room block and the clock MOVE between bursts -- that is the live
    # case, and a key taken over the rendered tail instead of over his words
    # would make each burst its own entry.
    for burst in range(3):
        asm.build("what time is it", now=NOW + 40 * burst, session_id="a",
                  room=f"## Room model (live)\nSeen {burst} s ago. Ryan is here.")
    asm.build("and the weather", now=NOW + 200, session_id="a",
              room="## Room model (live)\nSeen 1 s ago. Ryan is here.")

    held = asm.prompts.entries("a")
    assert [e.assemblies for e in held] == [1, 3]
    assert held[1].at == NOW + 80, "the entry is the LAST assembly of that turn"
    assert held[1].first_at == NOW, "and remembers when the turn was first built"
    assert asm.prompts.health()["coalesced"] == 2


def test_a_prefix_warm_is_counted_and_never_held():
    """A warm is not a turn: its user message is empty by design (task 46)."""
    asm = assembler()
    asm.build("Say ok.", now=NOW, session_id="a", sealed_only=True)
    asm.build("a real turn", now=NOW + 1, session_id="a")
    held = asm.prompts.entries("a")
    assert len(held) == 1 and held[0].user.endswith("a real turn")
    assert asm.prompts.health()["warms_skipped"] == 1


# ====================================== 2. the numbers are the assembler's own


def test_a_live_source_without_the_new_method_still_builds_a_prompt():
    """`live` is an injected seam, and the ring must not change what a prompt IS.

    `tests/test_warm_sealed_tail.py:Live` implements the two methods this
    assembler has always called and not task 98's third; the first version of
    this change called the third unconditionally and took five warm tests down
    with `AttributeError: 'Live' object has no attribute 'room_and_gist'`.
    """
    class OldLive:
        def room(self, now: float) -> str:
            return "## Room model (live)\nSeen 2 s ago. Ryan is here."

        def self_block(self, now: float) -> str:
            return "## Self (live)\nSettled."

    asm = assembler(live=OldLive())
    ctx = asm.build("hello", now=NOW, session_id="a")
    assert "Seen 2 s ago" in ctx.messages[1]["content"]
    entry = asm.prompts.latest("a")
    assert entry.scene is None, "no gist was read, and none is claimed"
    assert next(b for b in entry.blocks if b.name == "room").tokens > 0


def test_the_blocks_are_spans_of_the_message_that_was_sent():
    """Not a re-render: every block is a slice, in order, of what went out."""
    asm = assembler(prelude="Today is Thursday.")
    asm.align()
    ctx = asm.build("what time is it", now=NOW, speaker="Ryan",
                    system_context="[you were interrupted]")
    entry = asm.prompts.latest()
    system = ctx.messages[0]["content"]
    assert entry.system == system and entry.user == ctx.messages[1]["content"]

    spans = [b for b in entry.blocks if b.role == "system" and b.start >= 0]
    assert spans == sorted(spans, key=lambda b: b.start), "in order"
    cursor, gaps = 0, []
    for block in spans:
        assert block.start >= cursor, "and never overlapping"
        gaps.append(system[cursor:block.start])
        assert entry.text_of(block) == system[block.start:block.end]
        cursor = block.end
    gaps.append(system[cursor:])
    assert all(not gap.strip() for gap in gaps), \
        f"the blocks leave nothing but whitespace out: {[g for g in gaps if g.strip()][:1]}"


def test_the_blocks_numbers_are_the_ones_the_assembler_built_with():
    """The tail slots sum to `tail_tokens`; the seal is the prefix the build used."""
    asm = assembler(prelude="Today is Thursday.")
    asm.align()
    ctx = asm.build("what time is it", now=NOW, speaker="Ryan",
                    system_context="[you were interrupted]")
    entry = asm.prompts.latest()

    tail = sum(b.tokens for b in entry.blocks if b.kind in ("tail", "directive"))
    assert tail == ctx.tail_tokens, \
        "every tail slot's count is the one fit_tail summed, not a re-derivation"
    assert entry.prefix_tokens == ctx.prefix_tokens
    assert entry.seal["tokens"] == ctx.prefix_tokens
    assert entry.seal["block_tokens"] == asm.block
    assert entry.seal["on_boundary"] is True, "the sealed prefix ends on a block"
    assert entry.seal["prefix_tokens"] == asm.aligned.tokens_after
    assert entry.seal["bootstrap_tokens"] == asm.bootstrap_aligned.tokens_after
    assert entry.seal["counted_tokens"] + entry.seal["residual_tokens"] \
        == entry.prefix_tokens
    assert abs(entry.seal["residual_tokens"]) <= 8, \
        "the blocks counted one at a time agree with the aligner's whole count"

    names = [b.name for b in entry.blocks]
    assert names[:5] == ["AGENTS.md", "SOUL.md", "TOOLS.md", "IDENTITY.md", "USER.md"]
    assert "daily prelude" in names and "system_context" in names
    assert [b.name for b in entry.blocks if b.kind == "tail"] == \
        ["now", "room", "self", "recall", "user"]
    assert all(b.kind in SEALED_KINDS or not b.sealed for b in entry.blocks)


def test_the_session_history_is_a_block_of_its_own_with_its_turns_counted(tmp_path):
    """The conversation in the prompt is a block like any other, and is sealed.

    Driven through a real `HistorySource` over a real store rather than a
    hand-written region: the block is located by finding the region's own text
    inside the system message, and a region that stopped being appended
    verbatim would show here as a block "not found in the system message as it
    was sent" -- which is the thing a hand-built fixture could not catch.
    """
    with Store.open(tmp_path / "hexapod.db") as store:
        for i, (said, replied) in enumerate((("hello there", "hello Ryan"),
                                             ("what is the time", "just gone two"))):
            store.append("turns", {"session_id": SESSION, "role": "user", "text": said,
                                   "speaker": "Ryan", "run_id": f"r{i}"}, writer="test")
            store.append("turns", {"session_id": SESSION, "role": "assistant",
                                   "text": replied, "run_id": f"r{i}"}, writer="test")
        asm = assembler(prelude="Today is Thursday.", history=HistorySource(store))
        asm.align(stub_tokens)
        asm.refresh_history(SESSION)
        asm.seal_history(SESSION, stub_tokens)
        ctx = asm.build("and now", now=NOW, speaker="Ryan", session_id=SESSION)

        entry = asm.prompts.latest(SESSION)
        block = next(b for b in entry.blocks if b.kind == "history")
        assert block.name == "session history"
        assert block.start >= 0, "the region is found in the message, not inferred"
        assert "hello Ryan" in entry.text_of(block)
        assert block.sealed is True and block.tokens > 0
        assert entry.history_turns == ctx.history_turns == 4
        assert entry.seal["history_blocks"] == ctx.history_blocks >= 1
        assert entry.prefix_tokens == ctx.prefix_tokens
        assert abs(entry.seal["residual_tokens"]) <= 8, \
            "the history block is counted, not left in the residual"


def test_a_block_is_cached_only_when_it_is_below_the_seal_and_did_not_move():
    """Three states, and the third is "the ring cannot know", not "recomputed"."""
    asm = assembler(prelude="Today is Thursday.")
    asm.align()
    asm.build("first", now=NOW, session_id="a")
    first = asm.prompts.latest("a")
    assert {b.cached for b in first.blocks if b.sealed} == {None}, \
        "the first assembly of a session has nothing to compare against"
    assert all(b.cached is False for b in first.blocks if not b.sealed)

    # The directive on this turn and not the one before is deliberate: the
    # `system_context` section's separator is two newlines ABOVE its header,
    # and a block walk that charged them to the filler below it made that
    # filler read `cached=False` on every turn that carried a directive --
    # found in a payload dump before this assertion existed.
    asm.build("second", now=NOW + 1, session_id="a",
              system_context="[you were interrupted]")
    second = asm.prompts.latest("a")
    assert all(b.cached is True for b in second.blocks if b.sealed), \
        "an unchanged prefix is cached, block by block, directive or no directive"
    assert [b.name for b in second.blocks if b.kind == "directive"] == ["system_context"]
    user = next(b for b in second.blocks if b.name == "user")
    assert user.cached is False and "above the seal" in user.why

    # The 04:00 prelude rebuild: one block below the seal moves, and the
    # console says which one.
    asm.set_prelude("Today is Friday.")
    asm.align()
    asm.build("third", now=NOW + 2, session_id="a")
    third = asm.prompts.latest("a")
    moved = [b.name for b in third.blocks if b.sealed and b.cached is False]
    assert "daily prelude" in moved, moved
    assert "AGENTS.md" not in moved, \
        "the bootstrap files are sealed on their own boundary and do not move"


# ================================================== 3. the route, and the scene


def test_the_route_hands_the_console_the_context_with_the_scene_and_the_seal(wired):
    ctx = wired.asm.build(f"tell me about the room {MARKER}", now=NOW,
                          speaker="Ryan", session_id=SESSION,
                          system_context=f"[a directive {MARKER}]")
    entry = wired.asm.prompts.latest(SESSION)

    listed = wired.client.get("/api/prompt", headers=auth())
    assert listed.status_code == 200
    body = listed.json()
    assert body["count"] == 1 and body["prompts"][0]["id"] == entry.id
    assert body["prompts"][0]["said"] == f"Ryan: tell me about the room {MARKER}", \
        "the picker names the turn by the words it carried, not by the clock block"
    assert body["ring"]["per_session"] == PROMPT_RING_PER_SESSION
    assert body["sessions"][0]["session_id"] == SESSION

    latest = wired.client.get("/api/prompt/latest", headers=auth()).json()
    one = wired.client.get(f"/api/prompt/{entry.id}", headers=auth()).json()
    assert {k: v for k, v in one.items() if k != "age_s"} == \
        {k: v for k, v in latest.items() if k != "age_s"}, \
        "the newest prompt and that prompt by id are the same document"

    # the whole context, in the order it was sent
    assert [m["role"] for m in latest["messages"]] == ["system", "user"]
    assert latest["messages"][0]["text"] == ctx.messages[0]["content"]
    assert latest["messages"][1]["text"] == ctx.messages[1]["content"]
    assert MARKER in latest["messages"][1]["text"]

    # the blocks, with the numbers the assembler built
    blocks = {b["name"]: b for b in latest["blocks"]}
    assert blocks["AGENTS.md"]["sealed"] is True
    assert blocks["user"]["sealed"] is False and blocks["user"]["cached"] is False
    assert sum(b["tokens"] for b in latest["blocks"]
               if b["kind"] in ("tail", "directive")) == ctx.tail_tokens
    assert latest["tokens"]["prefix"] == ctx.prefix_tokens
    assert latest["seal"]["tokens"] == ctx.prefix_tokens

    # the Scene line, and the whole gist beside it
    scene = latest["scene"]
    assert scene["in_prompt"] is True
    assert scene["line"].startswith("Scene (vlm, ")
    assert scene["line"] in blocks["room"]["text"], "the line the model read"
    assert scene["text"] == GIST_TEXT, "the WHOLE gist, not the 140-char clamp"
    assert len(scene["line"]) < scene["chars"], "which is longer than the line"
    assert 39.0 <= scene["age_s"] <= 41.0, "and how old it was at this turn"
    assert scene["tier"] == "b" and scene["withheld"] is None
    assert scene["max_chars"] == 140

    # the tools, labelled as a live read and not as a capture
    assert latest["tools"]["names"] == ["recall", "look"]
    assert latest["tools"]["as_of"] == "now"


def test_a_gist_past_its_window_is_withheld_from_the_prompt_and_said_so(wired):
    """`GIST_MAX_AGE_S`: no line, no note, and until now no way to see why."""
    wired.store.set("state", "room_now", {"json": room_row(gist_age_s=900.0)},
                    writer="perception.room")
    wired.asm.build("anything", now=NOW, session_id=SESSION)
    scene = wired.client.get("/api/prompt/latest", headers=auth()).json()["scene"]
    assert scene["in_prompt"] is False and scene["line"] is None
    assert scene["text"] == GIST_TEXT, "the console still shows what was withheld"
    assert "past the 180 s window" in scene["withheld"]


def test_the_prompt_routes_refuse_without_the_token(wired):
    wired.asm.build(f"a turn {MARKER}", now=NOW, session_id=SESSION)
    entry = wired.asm.prompts.latest(SESSION)
    for path in ("/api/prompt", "/api/prompt/latest", f"/api/prompt/{entry.id}"):
        for headers in ({}, {"Authorization": "Bearer nope"}):
            response = wired.client.get(path, headers=headers)
            assert response.status_code == 401, (path, headers)
            assert response.json()["error"]["code"] == 401
            assert MARKER not in response.text and TOKEN not in response.text


def test_an_unknown_or_evicted_prompt_is_a_404_and_a_bad_id_a_422(wired):
    wired.asm.build("a turn", now=NOW, session_id=SESSION)
    assert wired.client.get("/api/prompt/9999", headers=auth()).status_code == 404
    assert wired.client.get("/api/prompt/latest?session=nobody",
                            headers=auth()).status_code == 404
    bad = wired.client.get("/api/prompt/not-an-id", headers=auth())
    assert bad.status_code == 422 and bad.json()["error"]["code"] == 422


def test_a_brain_with_no_assembler_says_so_rather_than_500(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        app = FastAPI()
        mount_console(app, store=store, token=TOKEN, session_id=SESSION,
                      serve_static=False)
        with TestClient(app) as client:
            response = client.get("/api/prompt", headers=auth())
            assert response.status_code == 503
            assert "no context assembler" in response.json()["error"]["message"]


# ============================================ the privacy boundary, asserted


def test_no_prompt_text_reaches_the_store_the_ledger_a_log_or_a_file(wired, caplog):
    """The hard line. Drive a marker through the prompt; search every sink.

    The sinks: every file under the brain's own directory (the store, its WAL,
    anything else this path might write), every `ledger` row, and every log
    record emitted while the turn was assembled and the console read it --
    captured at DEBUG on the root logger, so a `log.debug` of the prompt would
    be caught as surely as a `log.error` of it.
    """
    caplog.set_level(logging.DEBUG)
    ring = wired.asm.prompts
    wired.asm.build(f"remember that {MARKER} matters to me", now=NOW,
                    speaker="Ryan", session_id=SESSION,
                    recall=f"## Recall\nhe said {MARKER} once before",
                    system_context=f"[{MARKER} interrupted you]")
    entry = ring.latest(SESSION)
    served = wired.client.get(f"/api/prompt/{entry.id}", headers=auth())
    assert served.status_code == 200

    # It reached the console, which is the point of the task.
    assert MARKER in served.text

    # And nowhere else.
    for path, blob in sinks(wired.root):
        assert MARKER.encode() not in blob, f"the prompt text reached {path}"
    # THE SINK SEARCH IS SEEN TO FIND SOMETHING BEFORE ITS SILENCE IS BELIEVED.
    # The gist the fixture wrote IS in the store, legitimately (perception put
    # it there), and the same scan finds it -- so a scan that does not find the
    # marker is a scan that looked.
    assert any(b"A man in a grey jumper" in blob for _, blob in sinks(wired.root)), \
        "the scan finds text that IS in the store"
    assert MARKER not in repr(list(wired.store.query("ledger", limit=1000))), \
        "no ledger row carries the prompt"
    assert MARKER not in caplog.text, "no log line carries the prompt"

    # A repr is a log line waiting to happen: the ring's entries carry no text
    # in theirs, at any level of nesting.
    assert MARKER not in repr(entry)
    assert MARKER not in repr(entry.blocks)
    assert MARKER not in repr(ring.health())
    assert MARKER not in repr(ring.entries(SESSION))


def test_the_ring_is_memory_only_and_a_new_one_starts_empty():
    """If the process dies the ring dies, and that is the design."""
    first = PromptRing()
    asm = assembler(prompts=first)
    asm.build(f"a turn {MARKER}", now=NOW, session_id=SESSION)
    assert first.entries(SESSION)
    assert PromptRing().entries(SESSION) == [], \
        "nothing is read back from anywhere: a new process starts blind"
