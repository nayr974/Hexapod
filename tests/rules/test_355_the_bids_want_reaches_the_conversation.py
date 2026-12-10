"""TASK 355: the bid's want reaches the conversation.

Ryan's report is the design: "when I have followed up on a bid, and asked the
robot "What do you want?" it doesn't seem to have any context as to why it made
a bid or what it wants to talk about". Success: when he answers a glance with
"what do you want?", the turn carries the want in words.

THREE STATES, each driven, never two:

* no delivered bid, an empty want, a stale one, or a cooled one: NO LINE;
* a delivered want not yet taken up: THE LINE;
* taken up: the line on THAT turn, then nothing.

A bid DECIDED but not DELIVERED keeps nothing (pinned).

WHO IS "HIS": the live shape on 2026-11-01 was `speaker_1` on the turn and
`id:Ryan` on the bid, so the take-up turns are seeded with the diarizer tag and
the rule is the conversation (`source IN HIS_TURN_SOURCES` on the live session),
never the speaker equalling the bid's `who`.

Every instant is derived from a row this file seeds or from the store's own
stamp on a row it wrote -- there is no date literal here (`make test-clock`).
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
import types
from typing import Any

import pytest
from brain.context import blocks
from brain.context.assembly import ContextAssembler, LiveBlockSource
from brain.context.blocks import as_epoch
from brain.context.history import HistorySource
from brain.context.self_block import compose
from brain.social import bid as bid_mod
from brain.social import l4, last_bid, rows
from brain.social import moment as moment_mod
from brain.social import perform as perform_mod
from brain.store import Store

from mind import agenda, cooling, loom, residents
from tests.rules.live_state import no_live_state_dir  # noqa: F401

from .test_context import PROMPTS, stub_tokens
from .test_social_l4 import SESSION, _SubmitEngine

WHO = "id:Ryan"
#: The live diarizer shape a voice-opened turn carries (2026-11-01).
DIARIZED = "speaker_1"
SUBJECT = "whether the kettle ever got descaled"
QUESTION = "Whether the tap he keeps forgetting is the one he mentioned on Tuesday."


@pytest.fixture()
def store(tmp_path):
    """A real `Store` on tmp_path. Never the live one."""
    return Store.open(tmp_path / "hexapod.db")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


class _Relay:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok

    def set_policy(self, policy, *, now=None) -> bool:
        return self.ok


class _Hub:
    def __init__(self, clients: int = 1) -> None:
        self.clients = clients

    def broadcast_robot(self, session_id, frame):
        return (self.clients, 0)

    def robot_clients(self, session_id):
        return ["c"] * self.clients


class _Loop:
    """`call_soon_threadsafe` run at once, so the hook's hand-off is driven."""

    def call_soon_threadsafe(self, fn, *args):
        fn(*args)


def answerer(store, *, clients: int = 1) -> bid_mod.Answerer:
    """The REAL `Answerer`, whose `initiate` writes the act row and keeps the want."""
    relay = _Relay(ok=clients > 0)
    m = moment_mod.Moment(store, relay=relay)
    return bid_mod.Answerer(store, m, hub=_Hub(clients), relay=relay,
                            session_id=SESSION)


# ------------------------------------------------------------ the fixtures


def _agenda_item(store, *, at: float) -> str:
    """A worded agenda item (no store key), through `agenda.add`/`save`."""
    state = agenda.load(store)
    item = agenda.Item(subject=SUBJECT, origin="becoming", target=WHO)
    agenda.add(state, item, now=at)
    agenda.save(store, state)
    return item.ident()


def _loom_item(store, *, at: float, question: str = QUESTION) -> str:
    """A keyed item, through 219's writers: `arm_curiosity` then `loom.agenda_items`."""
    residents.arm_curiosity(
        store, now=at, faculty="loom", kind="loom", arm_id="loom-abc123def45",
        question=question, watch_terms=["tap"], refractory_s=600.0,
        expires_in_s=86400.0, person=WHO)
    items = loom.agenda_items(store, now=at)
    assert len(items) == 1
    state = agenda.load(store)
    #: BRIEF 373: as a `topic` item -- one of origin loom is never a candidate.
    agenda.add(state, dataclasses.replace(items[0], origin="topic"), now=at)
    agenda.save(store, state)
    return dataclasses.replace(items[0], origin="topic").ident()


def _decision(store, ident: str, *, at: float, rung: int) -> dict[str, Any]:
    """THE REAL GATE, through the real `to_candidate` and the real `_decide`.

    Only the price and the floor rung are set, so the gate picks the rung under
    test; `meta` (subject, origin, store_key, agenda_id) is the crossing's own.
    """
    state = agenda.load(store)
    row = next(r for r in state["items"] if r["id"] == ident)
    candidate = agenda.to_candidate(row, now=at)
    assert candidate is not None
    priced = dataclasses.replace(candidate, value=40.0, lowest_rung=rung)
    clock = [1000.0]
    scene = moment_mod.Moment(store, clock=lambda: clock[0], wall=lambda: at)
    gate = moment_mod.Gate(store, scene, clock=lambda: clock[0], wall=lambda: at,
                           rng=None)
    task = moment_mod.MomentTask(store, scene, clock=lambda: clock[0], gate=gate)
    decision = task._decide(priced, episode="e1", present=[WHO], opening=None,
                            speaking=False)
    assert decision is not None and decision["rung"] == rung, decision
    return decision


def _acts(store) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": rows.SOURCE},
                                           order="id")
            if r["json"].get("event") == rows.ACT]


def _glance(store, decision, *, clients: int = 1) -> dict[str, Any]:
    out = run(perform_mod.perform(decision, store=store,
                                  answerer=answerer(store, clients=clients),
                                  session_id=SESSION))
    return out


def _his_turn(store, text: str, *, run_id: str, speaker: str = DIARIZED,
              source: str = "voice", session: str = SESSION) -> float:
    """One user row, as the engine writes it. Returns the store's own stamp."""
    store.append("turns", {"session_id": session, "role": "user", "text": text,
                           "speaker": speaker, "source": source, "run_id": run_id},
                 writer="brain.turn.engine")
    got = store.query("turns", where={"run_id": run_id, "role": "user"}, limit=1)
    at = as_epoch(got[0]["ts"])
    assert at is not None
    return float(at)


def _reply(store, text: str, *, run_id: str, session: str = SESSION) -> None:
    store.append("turns", {"session_id": session, "role": "assistant", "text": text,
                           "run_id": run_id}, writer="brain.turn.engine")


def _self_state(store) -> dict[str, Any]:
    """The rows `LiveBlockSource.self_block` reads, read the way it reads them."""
    out = {}
    for key, _ in blocks.SELF_LINES:
        got = store.get("state", key)
        out[key] = None if got is None else got.get("json")
    return out


def _just_now(state, *, now: float) -> list[str]:
    """The kept act's line as the turn carries it. BRIEF 556 MOVED a WORDLESS
    act's line out of the Self block into its own tail slot
    (`last_bid.line`, `assembly.BID_CAUSE_SLOT`); a spoken rung's stays in
    the Self block. Both are read, so a line in either place is seen and a
    line in both would be two."""
    lines = [line for line in compose(state, now=now) if line.startswith("Just now")]
    slot = last_bid.line(state.get(last_bid.STATE_KEY), now=now,
                         agenda=state.get(agenda.STATE))
    return lines + ([slot] if slot else [])


#: BRIEF 556: the slot's closing sentence.
TRUE = " " + last_bid.TRUE_ANSWER_MINE


# ---------------------------------------------- (1) the act row's want


def test_a_delivered_rung_0_act_for_an_agenda_item_writes_its_want_in_words(store):
    """WHAT REDS THIS: the act row keeping only `subject_chars` (pre-355)."""
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    decision = _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE)
    out = _glance(store, decision)
    assert out["performed"] is True, out

    (act,) = _acts(store)
    assert act["delivered"] is True and act["rung"] == rows.RUNG_GLANCE
    #: THE SAME TEXT THE WORDS FRAME WOULD QUOTE, by the same function.
    expected = l4.want_text(subject=decision["subject"], note="",
                            store_key=decision.get("store_key", ""))
    assert expected and act["want"] == expected
    assert expected in l4.words_frame(subject=decision["subject"], origin="becoming",
                                      store_key=decision.get("store_key", ""))
    assert act["subject_chars"] == len(decision["subject"])
    assert act["origin"] == "becoming"
    assert set(act) == rows.ACT_KEYS

    kept = last_bid.read(store)
    assert kept is not None and kept["want"] == expected
    assert kept["taken_up"] is False and kept["agenda_id"] == ident


def test_the_want_is_219s_three_cases_and_a_keyed_miss_is_empty_never_the_key(store):
    """Pinned against the real resolver (`residents.note_for_key`) and the real
    frame, case by case:

    * keyed + readable row -> the faculty's own question;
    * keyed + no readable row -> "" (NEVER the key, never its slug), and the
      frame refuses with `NO_WANT_FRAME`;
    * no key -> the subject's words (the first test above).
    """
    t0 = time.time()
    ident = _loom_item(store, at=t0)
    decision = _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE)
    key = decision["store_key"]
    assert key

    #: CASE 1: the row resolves.
    _glance(store, decision)
    act = _acts(store)[-1]
    assert act["want"] == residents.note_for_key(store, key) == QUESTION
    assert QUESTION in l4.words_frame(subject=decision["subject"], note=QUESTION,
                                      store_key=key)

    #: CASE 2: the row no longer has its question (written through the writer).
    residents._write(store, key, {"status": "open", "origin": "loom"})
    assert residents.note_for_key(store, key) == ""
    before = last_bid.read(store)
    _glance(store, decision)
    act = _acts(store)[-1]
    assert act["delivered"] is True
    assert act["want"] == ""
    assert key not in str(act) and decision["subject"] not in act["want"]
    #: BRIEF 921 (rider 1): the refusal, then the choice (`WORDS_FRAME`) as
    #: the frame's last lines.
    frame = l4.words_frame(subject=decision["subject"], note="", store_key=key)
    assert frame.startswith(l4.NO_WANT_FRAME) and frame.endswith(l4.WORDS_FRAME)
    #: An empty want keeps nothing: the earlier delivered want stands.
    assert last_bid.read(store) == before


def test_a_bid_DECIDED_but_NOT_DELIVERED_keeps_nothing(store):
    """Two ways a chosen act does not go out, and neither keeps a want.

    * a wordless rung no client took: the act's door declines it, so there is
      no act and no line;
    * a remark the run answered `STAY_SILENT`: the act row IS written (the
      decision is recorded) and carries its want, `delivered: false` -- and
      nothing is kept for the conversation.
    """
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    out = _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE),
                  clients=0)
    assert out["performed"] is False
    assert _acts(store) == []
    assert last_bid.read(store) is None

    decision = _decision(store, ident, at=t0, rung=rows.RUNG_WORDS)
    out = run(perform_mod.perform(
        decision, store=store, engine=_SubmitEngine(store, "STAY_SILENT"),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True,
        session_id=SESSION, now=t0))
    assert out["performed"] is False
    (act,) = _acts(store)
    assert act["delivered"] is False and act["want"] == decision["subject"]
    assert last_bid.read(store) is None
    assert _just_now(_self_state(store), now=t0 + 1.0) == []


# ---------------------------------------------- (2) the line and its window


def test_the_line_renders_inside_the_window_and_nothing_at_window_plus_one(store):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    state = _self_state(store)
    at = float(state[last_bid.STATE_KEY]["at"])
    want = state[last_bid.STATE_KEY]["want"]

    (line,) = _just_now(state, now=at + 40.0)
    #: BRIEF 728: the want line is the robot's own, first person.
    assert line == (f"I looked over at Ryan a moment ago, with a note of my own "
                    f"for him: “{want}”." + TRUE)

    window = last_bid.window_s()
    assert window == last_bid.DEFAULT_WINDOW_S == 600.0
    assert _just_now(state, now=at + window) != []
    assert _just_now(state, now=at + window + 1.0) == []


def test_the_window_is_the_one_knob(store, monkeypatch):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    state = _self_state(store)
    at = float(state[last_bid.STATE_KEY]["at"])
    monkeypatch.setenv(last_bid.WINDOW_ENV, "60")
    assert _just_now(state, now=at + 59.0) != []
    assert _just_now(state, now=at + 61.0) == []


def test_an_empty_want_renders_nothing(store):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    state = _self_state(store)
    row = dict(state[last_bid.STATE_KEY])
    at = float(row["at"])
    state[last_bid.STATE_KEY] = row | {"want": ""}
    assert _just_now(state, now=at + 5.0) == []


def test_a_spoken_rung_4_acts_line_names_the_remark(store):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    decision = _decision(store, ident, at=t0, rung=rows.RUNG_WORDS)
    remark = "Did the kettle ever get descaled?"
    out = run(perform_mod.perform(
        decision, store=store, engine=_SubmitEngine(store, remark),
        speech_enabled=True, rest_factor=0.0, tts_ok=lambda: True,
        session_id=SESSION, now=t0))
    assert out["performed"] is True, out
    assert out["act"]["want"] == decision["subject"]

    state = _self_state(store)
    kept = state[last_bid.STATE_KEY]
    assert kept["said"] == remark and kept["rung"] == rows.RUNG_WORDS
    (line,) = _just_now(state, now=float(kept["at"]) + 12.0)
    assert f"said “{remark}” to Ryan 12 s ago" in line
    assert line.endswith(f"with a note of my own for him: “{decision['subject']}”")


def test_a_cooled_topic_renders_nothing(store):
    """310's cooling wins: a topic he has gone quiet on is not pressed again."""
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    kept = last_bid.read(store)
    at = float(kept["at"])
    assert kept["topic_key"]
    assert _just_now(_self_state(store), now=at + 5.0) != []

    state = agenda.load(store)
    cooling.cool(state, kept["topic_key"], now=at + 1.0)
    agenda.save(store, state)
    assert _just_now(_self_state(store), now=at + 5.0) == []


# ---------------------------------------------- (3) taken up, once


def test_his_turn_inside_the_window_renders_the_line_once_whoever_the_diarizer_said(store):
    """THE WHOLE CLAIM, through the real assembler and the real hook.

    The turn carries `speaker_1`, the live diarizer shape, and the bid's who is
    `id:Ryan`: the conversation takes the want up, not the identity.
    """
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    want = last_bid.read(store)["want"]

    watch = last_bid.TakeUpWatch(store, session_id=SESSION)
    watch.bind_loop(_Loop())
    watch.register()
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens),
                           history=HistorySource(store))
    asm.align(stub_tokens)

    turn_at = _his_turn(store, "what do you want?", run_id="r-his-1")
    first = asm.build("what do you want?", now=turn_at, speaker=DIARIZED,
                      session_id=SESSION)
    tail = first.messages[-1]["content"]
    assert "I looked over at Ryan a moment ago" in tail and f"“{want}”" in tail

    #: The reply lands: its terminal takes the want up.
    _reply(store, "I was wondering about the kettle.", run_id="r-his-1")
    kept = last_bid.read(store)
    assert kept["taken_up"] is True and kept["taken_up_run"] == "r-his-1"
    assert watch.taken_up == 1
    #: Through `agenda.mark_raised`'s existing path: the item's day is spent.
    assert agenda.spent_today(agenda.load(store), ident, now=turn_at)

    _his_turn(store, "oh right", run_id="r-his-2")
    second = asm.build("oh right", now=turn_at + 20.0, speaker=DIARIZED,
                       session_id=SESSION)
    tail = second.messages[-1]["content"]
    assert "Just now" not in tail and want not in tail
    assert "I looked over" not in tail
    assert "## Now" in tail and "oh right" in tail


def test_the_robots_own_turn_and_another_session_take_nothing_up(store):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    watch = last_bid.TakeUpWatch(store, session_id=SESSION)
    watch.bind_loop(_Loop())
    watch.register()

    #: The social layer's own remark is `role='user'`, `source='social'`.
    store.append("turns", {"session_id": SESSION, "role": "user", "text": "hm",
                           "source": "social", "run_id": "r-social"},
                 writer="brain.social.submit")
    _reply(store, "hm", run_id="r-social")
    #: A bench session's exchange.
    _his_turn(store, "what do you want?", run_id="r-bench", session="bench-355")
    _reply(store, "nothing", run_id="r-bench", session="bench-355")
    assert last_bid.read(store)["taken_up"] is False
    assert not agenda.spent_today(agenda.load(store), ident, now=t0)


def test_a_turn_after_the_window_takes_nothing_up(store):
    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    _his_turn(store, "what do you want?", run_id="r-late")
    assert last_bid.take_up_run(store, "r-late", session_id=SESSION,
                                window=-1.0) is False
    assert last_bid.read(store)["taken_up"] is False


# ---------------------------------------------- (4) the context and /health


def test_the_line_is_in_the_tail_and_the_prefix_is_untouched(store):
    """THE CACHE QUESTION, MEASURED. The line renders into the volatile tail
    (the user message), below the sealed history; the system message -- the
    cached prefix plus the history region -- is byte-identical with and
    without the line, and the line is counted in `tail_tokens`. BRIEF 556
    MOVED a wordless act's line from the Self block to its own protected
    slot; the cache arms are unchanged."""
    from brain.context.assembly import BID_CAUSE_SLOT

    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    at = float(last_bid.read(store)["at"])
    asm = ContextAssembler(PROMPTS, count_tokens=stub_tokens,
                           live=LiveBlockSource(store, count_tokens=stub_tokens))
    asm.align(stub_tokens)
    with_line = asm.build("what do you want?", now=at + 30.0)
    without = asm.build("what do you want?", now=at + last_bid.window_s() + 30.0)

    slot = next(b.text for b in with_line.slots if b.name == BID_CAUSE_SLOT)
    assert slot.startswith("I looked over at Ryan")
    self_slot = next(b.text for b in with_line.slots if b.name == "self")
    assert "Just now" not in self_slot and slot not in self_slot
    assert slot in with_line.messages[-1]["content"]
    assert slot not in with_line.messages[0]["content"]
    assert with_line.messages[0] == without.messages[0]
    assert with_line.tail_tokens > without.tail_tokens


def test_health_carries_the_five_fields(store):
    from brain.app import Brain

    t0 = time.time()
    ident = _agenda_item(store, at=t0)
    _glance(store, _decision(store, ident, at=t0, rung=rows.RUNG_GLANCE))
    kept = last_bid.read(store)

    fake = types.SimpleNamespace(store=store, social_moment_task=None)
    fake._addressing_health = dict
    fake._decision_health = dict
    fake._addressed_shadow_health = dict
    fake._last_bid_health = lambda: Brain._last_bid_health(fake)
    fake.read_social_store_health = lambda: Brain.read_social_store_health(fake)
    got = Brain.social_health(fake)["last_bid"]
    assert tuple(got) == last_bid.HEALTH_FIELDS == (
        "at", "rung", "who", "want_chars", "taken_up")
    assert got == {"at": kept["ts"], "rung": rows.RUNG_GLANCE, "who": WHO,
                   "want_chars": len(kept["want"]), "taken_up": False}


def test_the_brain_binds_the_take_up_hook_on_the_live_session(store):
    from brain.app import Brain

    fake = types.SimpleNamespace(store=store,
                                 config=types.SimpleNamespace(session_id=SESSION),
                                 last_bid_watch=None)
    watch = Brain._bind_last_bid_take_up(fake, _Loop())
    assert watch is fake.last_bid_watch
    assert last_bid.TakeUpWatch.HOOK_NAME in store.view_hooks
