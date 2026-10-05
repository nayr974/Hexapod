"""The robot makes a sound that is not speech. Task 39 Part F.2.

**The finding this file exists for.** `v2.build_sfx` was written by task 37
Part A.3 with the other v2 emitters and **had no caller anywhere in
`brain/src/brain`** -- `grep -rn build_sfx brain/src/brain` returned the
definition, the `__all__` entry and nothing else. The body's half was finished
and waiting: `_on_sfx` handles the frame, nine banks are rendered at
construction (361,564 bytes, synthesised, no asset file), `beeps_enabled` is
true, and `sfx.played` on the body's `/status` read **0**. So the robot had
never made a sound that was not speech, and there was no way to test the
speaker path without a whole LLM reply -- which is exactly what made an hour
of diagnosis on 2026-09-15 cost an hour.

Two things close it, and this file owns both:

1. The tap that sends `sfx` on the two events the brain owns, with the old
   app's cadence (`brain/body/sfx.py` carries the RRRobot lines).
2. `POST /api/robot/beep`, behind the same token as every other robot action,
   so the speaker can be asked directly.

The bank names are the load-bearing part and they are checked against the
body's real `SfxBanks`, never retyped: a name that is right in the brain and
wrong on the body is dropped with an INFO line on a Pi, which is silence.
"""

from __future__ import annotations

import array
import asyncio
import json
import pathlib
from typing import Any

import jsonschema
import pytest
from body.shell import audio as body_audio
from body.shell import sfx as body_sfx
from brain.body import Hub, v2
from brain.body import sfx as brain_sfx
from brain.console import EventBus, mount_console
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

from brain import row_keys as bk

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
TOKEN = "console-token-for-the-tests"

#: The schema pins `run_id` to `^r[0-9a-f]{12}$` (v1 `engine.py:330-331`,
#: unchanged in v2), so the tap's frames are validated against real ones.
RUN_1 = "r0f3a91c4b2d6"
RUN_2 = "r7e12b4d80a35"


def person_ack(tap, run_id, *, client_msg_id="m1", session="reachy",
               text="what's the weather like") -> None:
    """The TWO frames the engine emits for a turn A PERSON spoke, in order.

    TASK 143 ITEM 5. The ack no longer carries the chirp on its own: the chirp
    waits one frame for `user_message`, which is the only frame that says
    whether a person produced this turn (`via`, `trigger` -- contract 4.2) and
    which `turn/engine.py:2411` emits synchronously on this same broadcast
    immediately after the ack. So a person's chirp still lands at the instant
    it always did, and a turn the ROBOT initiated defers to its first word.

    **BUILT BY CALLING THE WRITER** (`frames.user_message`), never a dict
    shaped like the frame: the predicate reads two of its fields by name and a
    fixture that invented their spelling would pass against a reader that
    invented the same one.
    """
    from brain.body import frames

    tap(session, {"type": "user_message_ack", "client_msg_id": client_msg_id,
                  "run_id": run_id})
    tap(session, frames.user_message(
        run_id=run_id, text=text, speaker="speaker_1", label=None, seq=1,
        via="voice", trigger="voice", client_msg_id=client_msg_id))


def robot_ack(tap, run_id, *, client_msg_id="presence:1", session="reachy",
              trigger="presence", text="Ryan just arrived") -> None:
    """The two frames for a turn the ROBOT produced: the arrival greeting's.

    `via=None` and a trigger below `voice` in the admission table, which is
    what `presence.turn_for` and `submit.remark_turn` really build.
    """
    from brain.body import frames

    tap(session, {"type": "user_message_ack", "client_msg_id": client_msg_id,
                  "run_id": run_id})
    tap(session, frames.user_message(
        run_id=run_id, text=text, speaker=None, label=None, seq=1,
        via=None, trigger=trigger, client_msg_id=client_msg_id))


def validate(frame: dict) -> dict:
    """Every frame this file builds, against the frozen v2 schema."""
    jsonschema.validate(
        frame, {"$ref": "#/$defs/sfx", "$defs": V2_SCHEMA["$defs"]}
    )
    return frame


class Sink:
    """The downstream of the tap: what the robot would have been sent."""

    def __init__(self) -> None:
        self.frames: list[tuple[str, dict]] = []

    def __call__(self, session_id: str, frame: dict) -> None:
        self.frames.append((session_id, frame))

    def sfx(self, bank: str | None = None) -> list[dict]:
        return [
            f
            for _, f in self.frames
            if f.get("type") == "sfx" and (bank is None or f.get("bank") == bank)
        ]

    def filler(self) -> list[dict]:
        """Everything the WAIT sent. Part G puts an `ack` chirp on the same
        frame the wait is armed on, so a test about the filler says so."""
        return self.sfx(brain_sfx.THINKING_BANK)

    def kinds(self) -> list[str]:
        return [str(f.get("type")) for _, f in self.frames]


@pytest.fixture()
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one (`~/.local/share/hexapod`)."""
    return Store.open(tmp_path / "hexapod.db")


# ==========================================================================
# 1. THE CLOSED SET: one list, checked against the body's real assets
# ==========================================================================


def test_the_brains_bank_list_is_the_bodys_asset_list() -> None:
    """**The two sides share the set, they do not each hold a copy.**

    `v2.SFX_BANKS` is transcribed (the brain does not import the body, and the
    body does not import the brain -- the same rule `POSITION_SOURCES` and
    `CAMERA_DETAIL_REQUIRED` follow), and this is what makes the transcription
    a contract rather than a copy. A bank renamed on the body side fails here,
    in a second, instead of reaching the robot as a frame counted under
    `sfx.dropped_unknown_bank` with an INFO line on a Pi nobody is reading.

    The names in the brief were read off the live robot's `/status` on
    2026-09-15; this asserts them against the code that renders them.
    """
    banks = body_sfx.SfxBanks(16000)
    assert v2.SFX_BANKS == banks.names()
    assert v2.SFX_BANKS == (
        "ack", "ambient", "clobber", "face_lock", "greeting",
        "mute_off", "mute_on", "reject", "thinking", "thinking_intro",
        "tool",
    )
    # `mute_off` and `mute_on` are body 0.8.6's, and they are the one pair in
    # this list the brain never sends: the body plays them itself when the
    # `mute` frame changes the state it holds. They are here anyway, because
    # this tuple is the body's ASSET LIST transcribed, and a brain that cannot
    # name an asset the body has is a console that cannot audition it.
    # And the two the body loops rather than plays once, which is the dispatch
    # in `_on_sfx` and the only pair a `stop` frame means anything for.
    for bank in v2.SFX_LOOP_BANKS:
        assert bank in v2.SFX_BANKS
    assert set(v2.SFX_LOOP_BANKS) == {"thinking", "ambient"}


def test_an_unknown_bank_cannot_be_constructed() -> None:
    """The emitter is closed even though the wire is open (contract 4.12).

    Seen to fail in the direction that matters: the typo is the realistic
    fault, and before this it produced a frame that validated against the
    schema, went out on the socket, and made no sound.
    """
    for bad in ("thinkng", "chirp", "tool_chirp", "", "ACK"):
        with pytest.raises(ValueError, match="sfx bank must be one of"):
            v2.build_sfx(bad)

    # And every real one builds and validates.
    for bank in v2.SFX_BANKS:
        validate(v2.build_sfx(bank))


def test_the_two_banks_the_tap_names_exist() -> None:
    """The module-level constants, against the same list.

    `brain/body/sfx.py` holds `ambient` and `tool` as its own names; a test
    that only checked `SFX_BANKS` would not catch a typo in one of them.
    """
    assert brain_sfx.THINKING_BANK in v2.SFX_BANKS
    assert brain_sfx.TOOL_BANK in v2.SFX_BANKS
    assert body_sfx.SfxBanks(16000).has(brain_sfx.THINKING_BANK)
    assert body_sfx.SfxBanks(16000).has(brain_sfx.TOOL_BANK)


def test_the_loop_bank_is_ambient_and_that_is_the_old_apps_choice() -> None:
    """**`ambient`, not `thinking`** -- and the reason is measurable here.

    The old app looped `_ambient_bank` and reached `_thinking_bank` only as
    the fallback `self._ambient_bank or self._thinking_bank`
    (`audio_subprocess.py:2443`), which never fired because the ambient bank is
    never empty. The shell reproduces the split in its RENDER, so the choice is
    audible: sending `thinking` would play a bank the old app never played, at
    a level above the one the person lived with.
    """
    assert brain_sfx.THINKING_BANK == "ambient"
    banks = body_sfx.SfxBanks(16000)
    scales = banks.scales()
    assert scales["thinking"] > 0
    # The render is quieter for `ambient` than for `thinking`: `think * 0.6`
    # against `think`, which is the old `_AMBIENT_PEAK` against the louder
    # family. Asserted on the rendered bytes, not on the constants.
    loudest = {
        name: max(max(clip) if clip else 0 for clip in banks.banks[name] or [b""])
        for name in ("ambient", "thinking")
    }
    assert loudest["ambient"] <= loudest["thinking"], (
        "the ambient loop must not be louder than the thinking bank"
    )


# ==========================================================================
# 2. THE TAP: the frame is built and sent on the chosen events
# ==========================================================================


def test_the_shells_speaker_does_not_mix_and_the_record_no_longer_says_it_does(
) -> None:
    """A FALSE RECORDED BELIEF, corrected against the code it describes.

    `brain/body/sfx.py`'s `tool_call` branch said: "`_on_sfx` writes one clip;
    if the wait loop is running the shell's speaker mixes them, which is the
    old app's 'the ambient keeps flowing underneath'". **The shell's speaker
    does not mix.** `SpeakerBuffer` is one serial FIFO shared by speech and
    filler -- `drop_filler`'s own docstring says so ("Filler and speech share
    one FIFO") -- and `pull` hands the device whole chunks in order.

    The consequence is the one nobody carried across: the module's OTHER
    argument (`:118-121`, the ack is over before the reply's first PCM) is
    true of the ack because the ack PRECEDES the reply. A tool cue issued
    DURING speech has no such property: it is queued behind whatever speech is
    already in the FIFO, and lands in the pause after the sentence instead of
    at the call. 1.4 s of queued reply is 1.4 s late, measured here off the
    buffer rather than argued.
    """
    buf = body_audio.SpeakerBuffer(rate=16_000, prefill_ms=0.0)
    speech = b"\x11\x11" * 22_400          # 1.4 s of the reply, already queued
    cue = b"\x22\x22" * 6_400              # 0.4 s tool cue, issued during it
    buf.write(speech, speech=True)
    buf.write(cue, cue=True)

    heard = buf.pull(22_400)
    assert heard == speech, (
        "a mixing speaker would have the cue audible inside the sentence; "
        "this one plays the sentence first, whole"
    )
    assert buf.pull(6_400) == cue, "the cue lands 1.4 s late, in the pause"

    source = pathlib.Path(brain_sfx.__file__).read_text("utf-8")
    assert "speaker mixes them" not in source, (
        "the tool_call comment still records mixing the shell does not do"
    )
    assert "queued BEHIND" in source, (
        "the correction has to name the consequence, not just delete the claim"
    )


def test_every_sfx_frame_sent_leaves_a_ledger_row() -> None:
    """THE INSTRUMENT THAT WAS NOT THERE.

    Until now the only record of a cue was `snapshot()`'s in-memory counters,
    which a brain restart wipes: "did the robot chirp for that tool call, and
    when" was an agent-hour of reading, not a query. The emotion tap's row
    (`brain/app.py:1590`) is the shape copied here -- a `gateway` ledger row
    under the `body.` prefix, carrying `run_id`, which joins to `runs`.
    """
    sink = Sink()
    rows: list[dict] = []
    tap = brain_sfx.sfx_tap(sink, ledger=rows.append)
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "weather", "args": "-"})

    frames = sink.sfx()
    assert len(frames) == 1
    assert len(rows) == 1, "one frame sent, one row"
    row = rows[0]
    assert row[bk.EVENT] == bk.BODY_SFX_EVENT
    assert row["bank"] == brain_sfx.TOOL_BANK
    assert row["run_id"] == RUN_1
    assert row["session_id"] == "reachy"
    assert row["stop"] is False
    # The variant is the BODY's unseeded pick, so the brain records that it
    # chose none rather than recording a number it does not have.
    assert row["variant"] is None
    # The stamp is the one that went out on the wire, not a second clock read.
    assert row["frame_ts"] == frames[0]["ts"]
    assert tap.snapshot()["rows"] == 1
    assert tap.snapshot()["row_errors"] == 0


def test_a_ledger_that_raises_never_costs_a_frame() -> None:
    """The tap sits in the broadcast chain: a record is never worth a reply.

    `emotion.py:_write_row`'s rule, applied to the same kind of sink. Seen to
    fire, not merely written: the sink below raises on every call.
    """
    sink = Sink()

    def angry(_row: dict) -> None:
        raise RuntimeError("the store is down")

    tap = brain_sfx.sfx_tap(sink, ledger=angry)
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "weather", "args": "-"})

    assert len(sink.sfx()) == 1, "the chirp still went out"
    assert sink.kinds() == ["tool_call", "sfx"], "the reply still went out first"
    assert tap.snapshot()["row_errors"] == 1
    assert tap.snapshot()["rows"] == 0


def test_a_tool_call_sends_one_chirp() -> None:
    """Tool START, one chirp, and no end frame exists to send a second on.

    `main.py:641-643` wired the old app's chirp to the brain's `tool_call`
    frame, which this brain emits at `turn/engine.py:2644` before the tool
    runs. There is exactly one `"type": "tool` broadcast in the whole of the
    old brain, so "one per call at the start" is carried, not invented.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "weather", "args": "-"})

    frames = sink.sfx()
    assert len(frames) == 1
    assert frames[0]["bank"] == "tool"
    assert frames[0]["run_id"] == RUN_1
    assert frames[0]["stop"] is False
    validate(frames[0])

    # The robot is served first: the tool_call reached the downstream before
    # the chirp did. A reply must never wait behind a beep.
    assert sink.kinds() == ["tool_call", "sfx"]

    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "clock", "args": "-"})
    assert len(sink.sfx()) == 2, "one chirp per call"
    assert tap.snapshot()["tool_sent"] == 2


@pytest.mark.asyncio
async def test_a_long_hold_starts_the_filler() -> None:
    """The ack arms the wait; the delay elapses; the loop starts.

    `audio_coordinator.py:1762` armed `_kick_thinking_delay()` on an ack with a
    real `run_id`, and `_THINKING_DELAY_S = 1.0` is the wait
    (`audio_coordinator.py:107`). The delay is shortened here and nowhere else;
    the rest is the production path.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        person_ack(tap, RUN_1, client_msg_id="m1")
        assert sink.filler() == [], "the filler must not play before the wait"
        await asyncio.sleep(0.08)

        frames = sink.filler()
        assert len(frames) == 1
        assert frames[0]["bank"] == "ambient"
        assert frames[0]["run_id"] == RUN_1
        assert frames[0]["stop"] is False
        validate(frames[0])
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_a_fast_reply_makes_no_sound_at_all() -> None:
    """**The median case, and the whole reason for the delay.**

    "Cancelled on first delta (no sound at all) for the median case (~700 ms
    response)" (`audio_coordinator.py:107`). A robot that chirped on every turn
    would be worse than one that stayed silent, which is the standing rule for
    a sound the person did not ask for.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.2)
    try:
        person_ack(tap, RUN_1, client_msg_id="m1")
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0, "text": "Yes."})
        await asyncio.sleep(0.3)
        assert sink.filler() == [], "a fast reply still made a filler noise"
        assert tap.snapshot()["cancelled_before_sound"] == 1
        assert tap.snapshot()["filler_sent"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_the_filler_is_stopped_by_the_first_word_of_the_reply() -> None:
    """A filler that outlives its wait plays under the reply. One `stop`."""
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        person_ack(tap, RUN_1, client_msg_id="m1")
        await asyncio.sleep(0.08)
        assert len(sink.filler()) == 1

        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0, "text": "The"})
        frames = sink.filler()
        assert len(frames) == 2
        assert frames[1]["bank"] == "ambient"
        assert frames[1]["stop"] is True
        validate(frames[1])

        # And not a second time on the next delta: the wait is over, not
        # repeatedly ending.
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 1, "text": " sill"})
        assert len(sink.filler()) == 2
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_a_terminal_ends_the_wait_even_with_no_reply() -> None:
    """An aborted or errored run ends the filler exactly as a finished one.

    The run that produces no text at all is the one where a filler left
    running would play for ever.
    """
    for state in ("final", "aborted", "error"):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
        try:
            person_ack(tap, RUN_1, client_msg_id="m")
            await asyncio.sleep(0.08)
            assert len(sink.filler()) == 1, state
            tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": state, "reason": ""})
            frames = sink.filler()
            assert len(frames) == 2 and frames[1]["stop"] is True, state
        finally:
            tap.close()


@pytest.mark.asyncio
async def test_a_dropped_turn_stays_silent() -> None:
    """**`run_id: null` means the brain refused the turn. No sound.**

    `turn/engine.py:586` acks a gate-dropped turn with a null run. The old app
    returned early on exactly that -- "Stay silent (no chirp, no thinking
    loop)" (`audio_coordinator.py:1746-1752`) -- because an empty room or a
    resting name-gate is not something the person is waiting on. A robot that
    chirped at a turn it had decided to ignore would be announcing the refusal.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1", "run_id": None})
        await asyncio.sleep(0.08)
        assert sink.sfx() == []
        assert tap.snapshot()["armed"] == 0
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_back_to_back_turns_do_not_stack_two_fillers() -> None:
    """Cancel-and-replace, as `_kick_thinking_delay` is.

    Two acks in a row must leave one wait, not two: the second turn supersedes
    the first, and a filler still playing for the superseded run is stopped on
    the way out rather than left to overlap the new one.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        person_ack(tap, RUN_1, client_msg_id="m1")
        await asyncio.sleep(0.08)
        assert len(sink.filler()) == 1

        person_ack(tap, RUN_2, client_msg_id="m2")
        frames = sink.filler()
        assert frames[1]["stop"] is True, "r1's filler was left playing under r2"
        await asyncio.sleep(0.08)
        assert len(sink.filler()) == 3
        assert sink.filler()[2]["run_id"] == RUN_2
        assert sink.filler()[2]["stop"] is False
    finally:
        tap.close()


@pytest.mark.asyncio
async def test_the_tap_never_breaks_the_broadcast() -> None:
    """`look.py`'s rule, carried: a reply is never lost over a beep."""
    class Boom(Sink):
        def __call__(self, session_id: str, frame: dict) -> None:
            super().__call__(session_id, frame)
            if frame.get("type") == "sfx":
                raise RuntimeError("the socket went away")

    sink = Boom()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.02)
    try:
        # The raise happens inside `_observe`, which is inside the guard.
        tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "x", "args": "-"})
        assert sink.kinds() == ["tool_call", "sfx"]
    finally:
        tap.close()


def test_no_timer_means_silence_not_a_crash() -> None:
    """Armed with no running loop: the filler is skipped, nothing raises.

    The safe failure for a sound is silence. The tool chirp is unaffected,
    because it needs no timer.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink, delay_s=0.01)
    person_ack(tap, RUN_1, client_msg_id="m1")
    assert sink.filler() == []
    tap("reachy", {"type": "tool_call", "run_id": RUN_1, "name": "x", "args": "-"})
    assert len(sink.sfx(brain_sfx.TOOL_BANK)) == 1


# ==========================================================================
# 3. THE ACKNOWLEDGEMENT CHIRP (task 39 Part G)
#
# Ryan, 2026-09-15: "yes I would like an acknowledgement chirp". The rule is
# `audio_coordinator.py:1589-1591`'s, read around rather than trusted as one
# line: BOTH of its terms are facts about the past, so the decision is made at
# the ack and never waits. See `brain/body/sfx.py`'s docstring.
# ==========================================================================


def _decode(clip: bytes) -> array.array:
    a = array.array("h")
    a.frombytes(clip)
    if array.array("h", [1]).tobytes()[0] == 0:  # big-endian host
        a.byteswap()
    return a


def _measure(clip: bytes, rate: int = 16000) -> tuple[float, float, int, int]:
    """(seconds, peak 0-1, pitch of the first half, pitch of the second half).

    Pitch by zero-crossing rate, which is exact enough for a sine burst and
    needs no dependency: these clips are one or two pure tones.
    """
    a = _decode(clip)
    half = len(a) // 2

    def zcr(seg: array.array) -> int:
        crossings = sum(1 for i in range(1, len(seg)) if (seg[i - 1] < 0) != (seg[i] < 0))
        return round(crossings * rate / (2 * max(1, len(seg))))

    peak = max((abs(v) for v in a), default=0) / 32767.0
    return len(a) / rate, peak, zcr(a[:half]), zcr(a[half:])


def test_the_ack_bank_is_chosen_on_the_rendered_bytes() -> None:
    """**The bank is not chosen by its name.** Same method as `ambient`.

    What the old app actually PLAYED for the acknowledgement is
    `filler_sounds.build_bank()`: assigned to `_filler_bank`
    (`audio_subprocess.py:1496`) and picked from by `_play_filler` (`:2975`),
    which is its only consumer. Its render has three properties, all readable
    in `~/Repos/RRRobot` at `filler_sounds.py:116-128` and `:57`:

      * peak `_PEAK_AMPLITUDE = 0.18`,
      * pitch ASCENDING in every clip (C5->G5, A4->E5, a 500->800 Hz sweep),
      * every clip at most 180 ms.

    Decode all nine of the shell's banks and exactly one is all three. The
    test is the search, not the assertion: `greeting` also ascends and is
    excluded by its LENGTH, `clobber` is a two-tone of the same shape and is
    excluded by its DIRECTION, and both facts come off the PCM.
    """
    banks = body_sfx.SfxBanks(16000)

    matches = []
    for name in banks.names():
        clips = banks.banks[name]
        if not clips:
            continue
        measured = [_measure(c) for c in clips]
        if all(
            abs(peak - 0.18) < 0.005 and seconds <= body_sfx.ACK_MAX_S and second > first
            for seconds, peak, first, second in measured
        ):
            matches.append(name)

    assert matches == [brain_sfx.ACK_BANK] == ["ack"], (
        "the old app's acknowledgement render is ascending, 0.18 peak and "
        f"under {body_sfx.ACK_MAX_S}s; the shell banks that are all three: {matches}"
    )

    # The two near misses, named so a future bank cannot quietly join them.
    greeting = _measure(banks.banks["greeting"][0])
    assert greeting[0] > body_sfx.ACK_MAX_S, "greeting ascends but is too long"
    assert greeting[3] > greeting[2], "greeting does ascend -- length is the cut"
    clobber = _measure(banks.banks["clobber"][0])
    assert clobber[3] < clobber[2], "clobber is the DESCENDING two-tone"


def test_the_clobber_reasons_are_the_bodys_own_closed_set() -> None:
    """Retyping the body's reasons is the fault `SFX_BANKS` exists to refuse.

    A suppression spelled wrong is a suppression that never fires, and it
    fires so rarely that nobody would notice. Every member is a real contract
    3.2 reason (`v2.ABORT_REASONS`) or its v1 spelling.
    """
    known = set(v2.ABORT_REASONS) | set(v2.LEGACY_ABORT_REASONS)
    assert set(brain_sfx.CLOBBER_ABORT_REASONS) <= known
    # And the engine's own causes are NOT in it: nobody spoke.
    assert not set(brain_sfx.CLOBBER_ABORT_REASONS) & {
        "preempt", "stall-timeout", "shutdown", "queue-age-cap", "reset",
    }


def test_an_admitted_turn_is_acknowledged_at_the_ack() -> None:
    """**The decision point.** The ack frame, and nothing later.

    The old app fired it here too (`audio_coordinator.py:1759-1760`, `if
    play_chirp: self.bridge.play_filler()`), in the same breath as arming the
    filler. Waiting for "no audible reply is coming" would cost up to ~4.6 s
    by results 39's own numbers (a 4.0 s clause hold measured at its cap plus
    a 575-599 ms first chunk), and a late chirp is worse than none.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    person_ack(tap, RUN_1, client_msg_id="m1")

    chirps = sink.sfx(brain_sfx.ACK_BANK)
    assert len(chirps) == 1
    assert chirps[0]["run_id"] == RUN_1
    assert chirps[0]["stop"] is False
    validate(chirps[0])
    # The robot is served first, here as everywhere: both frames reached the
    # downstream before the chirp did.
    assert sink.kinds() == ["user_message_ack", "user_message", "sfx"]
    #: **AND IT IS STILL "AT THE ACK" IN EVERY SENSE THAT MATTERS** (task 143
    #: item 5): the chirp is one frame later, on the `user_message` the engine
    #: emits in the next statement of the same synchronous broadcast
    #: (`turn/engine.py:2410-2415`), not one tick or one second later. Ryan's
    #: acknowledgement chirp is unmoved; what moved is the ROBOT'S OWN turn,
    #: which has no utterance to acknowledge.
    snap = tap.snapshot()
    assert (snap["utterances"], snap["ack_sent"]) == (1, 1)
    assert (snap["ack_at_ack"], snap["ack_at_first_word"]) == (1, 0)
    assert snap["ack_dropped_unspoken"] == 0


def test_a_reply_that_speaks_is_not_chirped_over() -> None:
    """**Suppression 1: `reply_was_audible`.** Seen to fail before it was trusted.

    `audio_coordinator.py:1508` is `reply_was_audible = phase is
    ReplyPhase.SPEAKING`, sampled BEFORE the utterance is routed, and `:1587`
    says what it is for in the app's own words: "no chirp piled on top of a
    just-cleared speaker".

    It matters more here than it did there. The old app had a second guard on
    the device -- `_play_filler` refused while a streaming TTS session was open
    (`audio_subprocess.py:2961-2971`) -- and the shell's `_on_sfx` has NO
    equivalent: it writes the clip straight to the speaker. This is the only
    guard between a chirp and a reply the robot is saying out loud.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)

    # The gateway reports the reply's first streamed token. This is the same
    # call `brain/app.py:_on_speech` already receives (task 14 Part D).
    tap.note_speech(True, "first token of " + RUN_1)
    person_ack(tap, RUN_2, client_msg_id="m2")

    assert sink.sfx(brain_sfx.ACK_BANK) == [], "the chirp landed on top of speech"
    snap = tap.snapshot()
    assert snap["ack_sent"] == 0
    assert snap["ack_suppressed_speaking"] == 1
    assert snap["utterances"] == 1, "the denominator counts the turn either way"

    # The last audio chunk is out; the next turn is acknowledged again.
    tap.note_speech(False, "audio.end")
    person_ack(tap, RUN_1, client_msg_id="m3")
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1


def test_a_clobbered_utterance_is_not_chirped() -> None:
    """**Suppression 2: `clobbered_tts`.** Seen to fail before it was trusted.

    The Pi's barge is `chat.abort` then `chat.send` (`docs/rules/
    voice-gateway.md` 4), so the aborted terminal reaches this tap BEFORE the
    ack it suppresses -- which is why the fact is latched rather than read.
    `turn/why.py` owns the judgement; nothing here re-derives it.

    The MERGE resend the old app suppressed separately (`:1590-1591`, "one
    chirp per utterance") arrives as the same terminal with the body's
    `superseded_merge` reason, so one predicate covers both and no counter of
    utterances is needed to do it.
    """
    for reason in ("barge_in", "superseded_merge"):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink)
        person_ack(tap, RUN_1, client_msg_id="m1")
        assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1, reason

        tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "aborted",
                       "reason": reason})
        person_ack(tap, RUN_2, client_msg_id="m2")

        chirps = sink.sfx(brain_sfx.ACK_BANK)
        assert len(chirps) == 1, f"{reason}: the clobbering utterance chirped"
        snap = tap.snapshot()
        assert snap["ack_suppressed_clobbered"] == 1, reason
        assert (snap["utterances"], snap["ack_sent"]) == (2, 1), reason


def test_the_brains_own_abort_is_not_a_clobber() -> None:
    """A run the ENGINE ended is not the person cutting the robot off.

    `turn/why.py:185-211`: "The ENGINE's own aborts -- `preempt`,
    `stall-timeout`, `robot-overflow`, `queue-age-cap`, `shutdown`, `reset` --
    name themselves and are not barges: nobody spoke." Suppressing on those
    would make the robot go quiet exactly when it had already failed the
    person once.
    """
    for reason in ("preempt", "stall-timeout", "queue-age-cap", "shutdown"):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink)
        tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "aborted",
                       "reason": reason})
        person_ack(tap, RUN_2, client_msg_id="m")
        assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1, reason
    # A run that simply ended is not a clobber either.
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "final", "reason": ""})
    person_ack(tap, RUN_2, client_msg_id="m")
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1


def test_one_barge_silences_one_utterance_and_not_the_next() -> None:
    """The latch is consumed by the ack it belongs to, chirp or no chirp.

    Two silent turns from one barge would read to the person as the robot
    having stopped hearing them, which is the opposite of what an
    acknowledgement is for. The case that makes it subtle: the ack that
    consumes the latch is ALSO suppressed by `speaking`, so the pop cannot
    live behind that early return.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    tap.note_speech(True, "first token")
    tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "aborted",
                   "reason": "barge_in"})
    person_ack(tap, RUN_2, client_msg_id="m2")
    assert sink.sfx(brain_sfx.ACK_BANK) == []
    assert tap.snapshot()["ack_suppressed_speaking"] == 1

    tap.note_speech(False, "audio.end")
    person_ack(tap, RUN_1, client_msg_id="m3")
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1, "the barge silenced two turns"
    assert tap.snapshot()["ack_suppressed_clobbered"] == 0


def test_a_suppressed_ack_leaves_a_ledger_row() -> None:
    """**TASK 111 D.4: THE SINK THE TWO SUPPRESSION COUNTERS DID NOT HAVE.**

    `ack_suppressed_speaking` and `ack_suppressed_clobbered` lived only in
    memory and only on `/health`, so a restart zeroed them and they read
    "untested" for a week while their triggers fired dozens of times. The row
    that would have said so could not come from `_write_row`: that one is
    called from `_send`, and a suppression sends no frame -- which is exactly
    the hole.

    Driven **both ways for each cause**: once against the state that must
    produce the row, and once against an ack that chirps, which must produce
    the `body.sfx` row and no suppression row at all.
    """
    # -- (a) `reply_was_audible`: the robot is speaking.
    sink = Sink()
    rows: list[dict] = []
    tap = brain_sfx.sfx_tap(sink, ledger=rows.append)
    tap.note_speech(True, "first token")
    person_ack(tap, RUN_2, client_msg_id="m1")

    assert sink.sfx(brain_sfx.ACK_BANK) == [], "the chirp landed on top of speech"
    assert [r[bk.EVENT] for r in rows] == [bk.BODY_SFX_SUPPRESSED_EVENT], (
        "the suppression left no row"
    )
    row = rows[0]
    assert row[bk.SFX_SUPPRESSED] == bk.SFX_SUPPRESSED_SPEAKING
    assert row["run_id"] == RUN_2, "the row names the utterance that was not acknowledged"
    assert row["session_id"] == "reachy"
    # The chirp that would have been sent, so the two event names join.
    assert row["bank"] == brain_sfx.ACK_BANK
    # Null and not absent: both causes read the same way in one query.
    assert row["clobbered_run"] is None
    snap = tap.snapshot()
    assert (snap["suppressed_rows"], snap["rows"], snap["row_errors"]) == (1, 0, 0), (
        "no frame was sent, so `rows` must not have moved"
    )

    # -- the must-NOT state, on the same tap: the speech ends and the next ack
    # chirps. One `body.sfx` row, and no second suppression row.
    tap.note_speech(False, "audio.end")
    person_ack(tap, RUN_1, client_msg_id="m2")
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1
    assert [r[bk.EVENT] for r in rows] == [
        bk.BODY_SFX_SUPPRESSED_EVENT, bk.BODY_SFX_EVENT,
    ], "an ack that chirped wrote a suppression row"
    assert tap.snapshot()["suppressed_rows"] == 1

    # -- (b) `clobbered_tts`: the person cut the previous reply off.
    sink = Sink()
    rows = []
    tap = brain_sfx.sfx_tap(sink, ledger=rows.append)
    person_ack(tap, RUN_1, client_msg_id="m1")
    assert [r[bk.EVENT] for r in rows] == [bk.BODY_SFX_EVENT]
    tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "aborted",
                   "reason": "barge_in"})
    person_ack(tap, RUN_2, client_msg_id="m2")

    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1, "the clobbering utterance chirped"
    assert [r[bk.EVENT] for r in rows] == [
        bk.BODY_SFX_EVENT, bk.BODY_SFX_SUPPRESSED_EVENT,
    ]
    row = rows[-1]
    assert row[bk.SFX_SUPPRESSED] == bk.SFX_SUPPRESSED_CLOBBERED
    assert row["run_id"] == RUN_2
    # The join from this silence to the barge that bought it.
    assert row["clobbered_run"] == RUN_1
    snap = tap.snapshot()
    assert (snap["suppressed_rows"], snap["rows"]) == (1, 1)
    # The counters and the rows are the same two facts, told apart the same way.
    assert snap["ack_suppressed_clobbered"] == 1
    assert snap["ack_suppressed_speaking"] == 0


def test_a_ledger_that_raises_on_a_suppression_costs_a_counter_only() -> None:
    """The failure mode of the new row is `row_errors`, never a lost chirp.

    The same rule `_write_row` already keeps, driven on the new path: the sink
    below raises on every call, and what must survive is the absence of the
    chirp being a DECISION rather than a crash inside `_chirp`.
    """
    sink = Sink()

    def angry(_row: dict) -> None:
        raise RuntimeError("the store is down")

    tap = brain_sfx.sfx_tap(sink, ledger=angry)
    tap.note_speech(True, "first token")
    person_ack(tap, RUN_2, client_msg_id="m1")

    assert sink.kinds() == ["user_message_ack", "user_message"], (
        "the ack still went out")
    snap = tap.snapshot()
    assert (snap["row_errors"], snap["suppressed_rows"], snap["rows"]) == (1, 0, 0)
    # And the in-memory counter the row was added FOR is untouched by the
    # record's failure.
    assert snap["ack_suppressed_speaking"] == 1


def test_the_health_counter_reads_chirps_against_utterances() -> None:
    """**The ratio is the reading**, and the two silences are told apart.

    `brain/app.py`'s `health()["body"]["sfx"]` is this snapshot verbatim. A
    raw count of chirps says nothing: 9 could be every turn or half of them.
    `ack_sent / utterances` is the reading, and the two suppression counters
    are what keeps a ratio below 1 from being a mystery.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)

    person_ack(tap, RUN_1, client_msg_id="a")
    tap.note_speech(True, "first token")
    person_ack(tap, RUN_2, client_msg_id="b")
    tap.note_speech(False, "audio.end")
    tap("reachy", {"type": "run_state", "run_id": RUN_2, "state": "aborted",
                   "reason": "barge_in"})
    person_ack(tap, RUN_1, client_msg_id="c")

    snap = tap.snapshot()
    assert snap["utterances"] == 3
    assert snap["ack_sent"] == 1
    assert snap["ack_suppressed_speaking"] == 1
    assert snap["ack_suppressed_clobbered"] == 1
    # Nothing is unaccounted for: every utterance either chirped or is named.
    assert snap["ack_sent"] + snap["ack_suppressed_speaking"] + snap[
        "ack_suppressed_clobbered"
    ] == snap["utterances"]
    # The counters keep the shape the tap already published.
    assert {"armed", "filler_sent", "filler_stopped", "tool_sent", "waiting"} <= set(snap)


def test_a_brain_with_no_voice_gateway_still_acknowledges() -> None:
    """`speaking` defaults False, and that is the safe default.

    `note_speech` is fed by `brain/app.py:_on_speech`, which exists only when
    the voice gateway is mounted. A brain with `BRAIN_VOICE_ENABLED=0` can
    make no audible reply at all, so every admitted turn is acknowledged --
    the failure direction is a chirp too many, never an acknowledgement
    missing.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    for i, run in enumerate((RUN_1, RUN_2, RUN_1)):
        person_ack(tap, run, client_msg_id=f"m{i}")
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 3
    assert tap.snapshot()["speaking"] is False


# ==========================================================================
# 2b. WHERE THE CHIRP GOES (task 143 item 5, ruled 2026-10-05)
#
# THE MEASUREMENT THAT ORDERED IT. The arrival greeting of 2026-10-05: the tone
# at `body.sfx` 06:16:31.277Z, on `turn_admitted`, and the robot's voice at
# `body.speaker played_s=2.688` 06:16:47.788Z -- **16.5 s after its own
# promise**. The ruling: the tone moves to immediately before the audio
# ("because the gap is ~14 s and not the ~2 s that would have let it stay"),
# and a tone must not fire if the words never come.
#
# THE RULE, in one sentence: a turn A PERSON spoke chirps at the ack as it
# always did, and a turn the ROBOT produced chirps at its FIRST WORD -- or not
# at all, if there never is one.
#
# The arrival greeting and the name-ask are NOT special-cased against each
# other: both are `trigger="presence"` with `via=None`, so they take the same
# arm, and so do a remark (`proactive`) and the inner voice's delivery.
# ==========================================================================


def test_A_TURN_THE_ROBOT_PRODUCED_CHIRPS_AT_ITS_FIRST_WORD_not_at_the_ack() -> None:
    """**THE 16.5 SECONDS.** Driven as the sequence, because that is the fault.

    A predicate taken after the delta would pass on the old code too; what is
    asserted here is that NO tone exists at the ack and one exists at the first
    word, in that order, for the same run.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)

    robot_ack(tap, RUN_1)
    #: AT THE ACK: silence. This is where the tone used to be, 16.5 s early.
    assert sink.sfx(brain_sfx.ACK_BANK) == [], "the tone fired on the decision"
    snap = tap.snapshot()
    assert (snap["utterances"], snap["ack_sent"]) == (1, 0)

    #: THE FIRST WORD: the model has produced a token, so there IS something to
    #: say, and the audio has not started. The `ack` bank renders at 180 ms and
    #: the measured first-token-to-first-TTS-byte gap on that greeting was
    #: 535.7 ms, so the clip is over before the reply's first PCM.
    tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0,
                   "text": "Hello"})
    chirps = sink.sfx(brain_sfx.ACK_BANK)
    assert len(chirps) == 1 and chirps[0]["run_id"] == RUN_1
    validate(chirps[0])

    snap = tap.snapshot()
    assert (snap["ack_sent"], snap["ack_at_ack"], snap["ack_at_first_word"]) == (
        1, 0, 1)

    #: AND ONLY ONCE: the rest of the reply's deltas are not each a tone.
    for seq in range(1, 5):
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": seq,
                       "text": " there"})
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1


def test_A_REFUSED_REMARK_MAKES_NO_TONE_AT_ALL() -> None:
    """**THE CASE THE RULING NAMES.** "A tone that promises speech and is then
    refused is worse than no tone."

    Three ways a promise goes unkept, each driven to its own terminal, and the
    `ack` bank stays empty through all three:

      SILENT   the robot decided not to speak after all -- `l4.words`'s
               `stay_silent`, which is a real run with a real terminal.
      ERROR    a cold engine, the 12.4 s prefill timing out, `TierUnavailable`.
      ABORTED  a voice turn pre-empted the remark before its first token,
               which is the ambient abort working as designed.

    The refusals UPSTREAM of a run -- `tts_down`, `too_soon`, `capped`,
    `resting`, `speaking` -- never reach `engine.submit` at all
    (`social/submit.py`'s `pre_checks`), so there is no ack, no
    `user_message` and no delta, and the tap is never called: those are
    asserted by the empty-tap arm at the end rather than by a frame nobody
    sends.
    """
    for state, reason in (("silent", ""), ("error", "TierUnavailable"),
                          ("aborted", "aborted_for_voice")):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink)
        robot_ack(tap, RUN_1, trigger="proactive", client_msg_id=None,
                  text="(a remark)")
        assert sink.sfx(brain_sfx.ACK_BANK) == [], state
        tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": state,
                       "reason": reason})
        assert sink.sfx(brain_sfx.ACK_BANK) == [], (
            f"a run that reached {state} with no word still made a sound")
        snap = tap.snapshot()
        assert (snap["ack_sent"], snap["ack_dropped_unspoken"]) == (0, 1), state

    #: AND THE POSITIVE IN THE SAME TEST, so none of the above is vacuous: the
    #: same frames with a delta before the terminal DO chirp.
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    robot_ack(tap, RUN_1, trigger="proactive")
    tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0,
                   "text": "There's"})
    tap("reachy", {"type": "run_state", "run_id": RUN_1, "state": "final"})
    assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1
    assert tap.snapshot()["ack_dropped_unspoken"] == 0

    #: A REFUSAL UPSTREAM OF THE RUN never reaches this tap, so the tap that
    #: saw nothing sent nothing -- and the counter says the promise was never
    #: made rather than made and dropped.
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    snap = tap.snapshot()
    assert (snap["utterances"], snap["ack_sent"],
            snap["ack_dropped_unspoken"]) == (0, 0, 0)
    assert sink.frames == []


def test_THE_GREETING_AND_THE_NAME_ASK_TAKE_THE_SAME_ARM() -> None:
    """One rule, not a special case per wake kind.

    Both are `presence` turns built by the same `presence.turn_for`, so neither
    the `kind` nor the text can put them on different arms -- which is what the
    ruling asked for. The remark and the inner voice's delivery ride it too.
    """
    for trigger, text in (("presence", "Ryan just arrived"),
                          ("presence", "[LOOK:450ed9] ask who this is"),
                          ("proactive", "(a remark)"),
                          ("iv_proposal_deliver", "(a daydream)")):
        sink = Sink()
        tap = brain_sfx.sfx_tap(sink)
        robot_ack(tap, RUN_1, trigger=trigger, text=text)
        assert sink.sfx(brain_sfx.ACK_BANK) == [], trigger
        tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0,
                       "text": "Hi"})
        assert len(sink.sfx(brain_sfx.ACK_BANK)) == 1, trigger
        assert tap.snapshot()["ack_at_first_word"] == 1, trigger


def test_THE_PERSON_SET_IS_DERIVED_FROM_THE_ADMISSION_TABLE() -> None:
    """`voice` and `web`, and not a second list typed in `sfx.py`.

    A seventh robot-initiated trigger added to `turn/states.py`'s `PRIORITY`
    joins the robot's arm by arithmetic rather than by somebody remembering
    this file. Driven against the real table, both ways round.
    """
    from brain.turn.states import PRIORITY

    assert brain_sfx.person_triggers() == {"voice", "web"}
    assert brain_sfx.person_triggers() == frozenset(
        name for name, level in PRIORITY.items() if level == PRIORITY["voice"])
    for robot in ("presence", "proactive", "ritual", "inner_voice",
                  "iv_proposal", "iv_proposal_deliver"):
        assert robot in PRIORITY, robot
        assert robot not in brain_sfx.person_triggers(), robot


def test_EVERY_PRODUCTION_ROBOT_TURN_BUILDER_READS_AS_THE_ROBOTS() -> None:
    """**THE TEST THAT CATCHES THE NEXT ONE.** `Turn.via` and `Turn.trigger`
    BOTH default to `"voice"` (`turn/turns.py:36-37`), so a new robot-initiated
    builder that forgot one would read as a person's on that field alone -- and
    the cost of being wrong in that direction is a tone 16 s early, which is
    the fault this item fixed.

    So the four production builders are DRIVEN, not described, and both fields
    are asserted on each. Under `sfx._person_spoke`'s `and`, getting either
    field right is enough; this is what keeps both right.
    """
    from brain.mind_loop import deliver, presence
    from brain.social import submit
    from brain.turn.states import PRIORITY, priority_of

    wake = presence.parse(
        {"event": "wake", "delivered": False, "kind": "arrival:Ryan",
         "identity": "Ryan", "away_s": 3600}, row_id=1, ts=1_791_000_000.0)
    assert wake is not None
    builders = {
        "presence": presence.turn_for(wake, session_id="reachy"),
        "remark": submit.remark_turn(),
        "proposer": deliver.proposer_turn(None, now=0.0, observation="x"),
        "deliver": deliver.deliver_turn({"block": "b", "directive": "d"}),
    }
    for name, turn in builders.items():
        assert turn.via is None, f"{name} carries a person's `via`"
        assert turn.trigger not in brain_sfx.person_triggers(), name
        assert priority_of(turn.trigger) < PRIORITY["voice"], name

    #: AND THE PREDICATE AGREES WITH THE BUILDERS, through the real frame.
    from brain.body import frames

    for name, turn in builders.items():
        frame = frames.user_message(
            run_id=RUN_1, text=turn.text or "x", speaker=turn.speaker,
            label=None, seq=1, via=turn.via, trigger=turn.trigger,
            client_msg_id=turn.client_msg_id)
        assert brain_sfx._person_spoke(frame) is False, name

    #: THE POSITIVE, so the four above are not vacuous: a voice turn's own
    #: frame reads as a person's.
    assert brain_sfx._person_spoke(frames.user_message(
        run_id=RUN_1, text="hello", speaker="speaker_1", label=None, seq=1,
        via="voice", trigger="voice", client_msg_id="m1")) is True

    #: AND THE `and` IS WHAT MAKES A FORGOTTEN FIELD SAFE: either one missing
    #: reads as the robot's, which defers the tone rather than sending it early.
    assert brain_sfx._person_spoke(frames.user_message(
        run_id=RUN_1, text="x", speaker=None, label=None, seq=1,
        via="voice", trigger="presence", client_msg_id=None)) is False
    assert brain_sfx._person_spoke(frames.user_message(
        run_id=RUN_1, text="x", speaker=None, label=None, seq=1,
        via=None, trigger="voice", client_msg_id=None)) is False
    #: An unreadable frame is the robot's too, never a person's.
    assert brain_sfx._person_spoke({}) is False


def test_A_SUPERSEDED_PROMISE_IS_DROPPED_and_does_not_chirp_for_the_next_run() -> None:
    """Cancel-and-replace, as `_arm` is, and for its reason.

    A second ack on the same session supersedes the first: a tone for a run
    nobody is waiting on any more is the stale-filler fault in a one-shot
    sound, and a latch left set would chirp on the NEXT run's first word while
    naming the old one.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    robot_ack(tap, RUN_1, trigger="presence")
    robot_ack(tap, RUN_2, trigger="presence")
    assert sink.sfx(brain_sfx.ACK_BANK) == []
    assert tap.snapshot()["ack_dropped_unspoken"] == 1

    #: The FIRST run's delta is not the second's promise.
    tap("reachy", {"type": "assistant_delta", "run_id": RUN_1, "seq": 0,
                   "text": "stale"})
    assert sink.sfx(brain_sfx.ACK_BANK) == [], "a superseded run chirped"

    tap("reachy", {"type": "assistant_delta", "run_id": RUN_2, "seq": 0,
                   "text": "Hello"})
    chirps = sink.sfx(brain_sfx.ACK_BANK)
    assert len(chirps) == 1 and chirps[0]["run_id"] == RUN_2


def test_A_DROPPED_TURN_STILL_MAKES_NO_SOUND() -> None:
    """`run_id: null` is a gate's refusal and was already silent. Unchanged.

    Kept here beside the new rule because the two now share a property -- no
    run, no tone -- by two different mechanisms, and a reader should see that
    the old one was not replaced.
    """
    sink = Sink()
    tap = brain_sfx.sfx_tap(sink)
    tap("reachy", {"type": "user_message_ack", "client_msg_id": "m1",
                   "run_id": None})
    assert sink.sfx(brain_sfx.ACK_BANK) == []
    snap = tap.snapshot()
    assert (snap["utterances"], snap["ack_sent"],
            snap["ack_dropped_unspoken"]) == (0, 0, 0)


# ==========================================================================
# 3. THE CONSOLE ACTION: the same token as every other robot action
# ==========================================================================


def _console(store: Store, hub: Hub, tmp_path, *, token: str | None = TOKEN) -> Any:
    """The REAL console API. Nothing about the route is retyped here."""
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app,
        store=store,
        hub=hub,
        bus=EventBus(),
        token=token,
        session_id="reachy",
        static_dir=static,
    )
    assert api is not None
    app.state.console = api
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_the_beep_action_requires_the_token(store: Store, tmp_path) -> None:
    """**The one the brief names.** No token, no beep.

    It is not a new auth path and this test is the proof that it did not invent
    one: `beep` is a member of `ROBOT_ACTIONS`, and the route calls
    `api.authorize(request)` before it looks at the action. The failure modes
    checked are the three a hand-rolled check would get wrong -- no header, the
    wrong token, and the `?token=` carrier the SSE stream needs.
    """
    client = _console(store, Hub(), tmp_path)

    assert client.post("/api/robot/beep", json={}).status_code == 401
    assert client.post(
        "/api/robot/beep", json={}, headers={"Authorization": "Bearer nope"}
    ).status_code == 401
    assert client.post("/api/robot/beep?token=nope", json={}).status_code == 401

    assert client.post("/api/robot/beep", json={}, headers=_auth()).status_code == 200
    assert client.post(f"/api/robot/beep?token={TOKEN}", json={}).status_code == 200


def test_the_beep_action_sends_the_frame(store: Store, tmp_path) -> None:
    """The route builds a real `sfx` frame and broadcasts it. No state.

    A beep is an event, not a setting: nothing is written to `state`, because a
    stored beep is a robot that chirps every time it reconnects (contract 2.1
    converges `state`, and `CONVERGE_ORDER` deliberately does not name `sfx`).
    """
    client = _console(store, Hub(), tmp_path)
    body = client.post("/api/robot/beep", json={}, headers=_auth()).json()

    assert body["action"] == "beep"
    assert body["bank"] == "ack"
    assert body["stop"] is False
    validate(body["frame"])
    assert body["frame"]["type"] == "sfx"
    assert body["frame"]["bank"] == "ack"

    assert "sfx" not in v2.CONVERGE_ORDER
    assert store.get("state", "sfx") is None, "a beep is not a setting"

    # A named bank goes through, and it is checked against the closed set.
    body = client.post(
        "/api/robot/beep", json={"bank": "tool"}, headers=_auth()
    ).json()
    assert body["frame"]["bank"] == "tool"


def test_the_beep_action_refuses_a_bank_the_body_does_not_have(
    store: Store, tmp_path
) -> None:
    """422 with the list, rather than a frame the robot silently drops."""
    client = _console(store, Hub(), tmp_path)
    reply = client.post("/api/robot/beep", json={"bank": "chirp"}, headers=_auth())
    assert reply.status_code == 422
    assert reply.json()["error"]["detail"]["banks"] == list(v2.SFX_BANKS)

    # And a `stop` for a bank that is not a loop: the body would pop a
    # `_sfx_stop` entry that was never there, which is a no-op that reads like
    # a working control.
    reply = client.post(
        "/api/robot/beep", json={"bank": "ack", "stop": True}, headers=_auth()
    )
    assert reply.status_code == 422
    assert reply.json()["error"]["detail"]["loop_banks"] == list(v2.SFX_LOOP_BANKS)

    reply = client.post(
        "/api/robot/beep", json={"bank": "ambient", "stop": True}, headers=_auth()
    )
    assert reply.status_code == 200
    assert reply.json()["frame"]["stop"] is True


def test_the_brain_does_not_gate_the_beep_on_beeps(store: Store, tmp_path) -> None:
    """**The gate is the BODY's, and the brain must not hold a second copy.**

    Checked against the contract rather than assumed: 4.7 says `beeps` is "the
    gate on `sfx`" and gives the reason for its side -- "putting the gate on
    the body rather than the brain means a body that reconnected to a brain
    that forgot still cannot make a noise it was told not to". So the route
    sends the frame with beeps off, and the body drops it and counts it.

    The two halves of that drop already have their tests and are not
    duplicated here: `tests/contract/test_body_protocol_v2.py:
    test_consumer_beeps_off_makes_the_next_sfx_a_no_op` for the state machine
    and `tests/body/test_shell_audio.py:
    test_sfx_is_gated_on_beeps_at_the_play_site` for the speaker. This test
    owns only the brain's half of the split: that it does not second-guess it.

    The failure it forbids is the quiet one. A brain-side copy of the predicate
    would disagree with the body the first time either drifted, and the console
    would then report a beep that nothing made -- with `sfx.dropped_beeps_off`
    on the body's status the only place the truth existed.
    """
    client = _console(store, Hub(), tmp_path)
    store.set("state", "beeps", {"json": False}, writer="test")

    reply = client.post("/api/robot/beep", json={}, headers=_auth())
    assert reply.status_code == 200, "the brain refused a beep the body owns"
    assert reply.json()["frame"]["type"] == "sfx"


def test_the_beep_reaches_a_connected_body(store: Store, tmp_path) -> None:
    """The count in the answer is the hub's, so "0 clients" is diagnosable.

    The route reports how many robot clients the frame went to. That number is
    the first half of the end-to-end read; `sfx.played` on the body's own
    status is the second, and only the body can supply it.
    """
    hub = Hub()
    client = _console(store, hub, tmp_path)

    body = client.post("/api/robot/beep", json={}, headers=_auth()).json()
    assert body["clients"] == 0, "no body is connected in this test"

    handle = hub.register("reachy", "robot")
    try:
        body = client.post("/api/robot/beep", json={}, headers=_auth()).json()
        assert body["clients"] == 1
        queued = [
            f for f in _drain(handle) if isinstance(f, dict) and f.get("type") == "sfx"
        ]
        assert len(queued) == 1
        validate(queued[0])
        assert queued[0]["bank"] == "ack"
    finally:
        hub.unregister(handle)


def _drain(handle: Any) -> list[Any]:
    """Whatever the hub has queued for this client, without blocking.

    `HubClient.queue` is a `deque` and not an `asyncio.Queue`, deliberately:
    the terminal-frame rule evicts from the LEFT of a full queue and
    `asyncio.Queue` does not offer that (`hub.py:69-72`).
    """
    queue = getattr(handle, "queue", None)
    if queue is None:  # pragma: no cover - the hub's shape changed
        raise AssertionError(f"no queue on {handle!r}")
    return list(queue)
