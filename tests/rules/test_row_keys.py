"""Task 36 Part J.3: every key a reader names is one a writer writes.

THE FIVE CASES, AND THE THREE THAT ARE THIS PART'S.

Five times in one week a reader named a key the writer does not write and
passed silently for days. Three of them are this file's regression tests:

  `pcm_sec`             (task 34) a checker asked the `turn_marks` row for
                        `pcm_sec`; the writer writes `pcm_seconds`, and
                        "`pcm_bytes` is never filled" was reported on the
                        nothing that came back.
  `present_duration_s`  (task 35 B.4) the replay's rules R2 and R4 read
                        `present_duration_s` off `room_now.roster[]`, which
                        publishes `present_s`. Every row read None, R2's delay
                        list was empty, and it printed "all >= 3.0 s" over an
                        empty list and was reported as a pass twice.
  `HEALTH_KEYS`         (task 36 E.3) `bench/19/partB/speak_trace.py` has
                        asked `/health` for `engines`, `tts`, `stt`, `tier_a`
                        and `tier_b` since task 19 and **none has ever
                        existed**; `trim_health` dropped them in silence.

THE OTHER TWO ARE NOT THIS PART'S AND ARE NAMED SO THAT A LATER INSTANCE OF
THEM IS NOT READ AS A REGRESSION IN J:

  * the golden-sequence replay whose detector raised on every fresh frame and
    produced a correctly keyed report of zeros (task 35 W.6) is closed by
    CLAUDE.md's overlay rule and by `tick.py`'s guard -- the run exits 2 with
    no report when the detector ran on none of the fresh frames. Nothing about
    it is a key.
  * the stage counters published into a `describe()` only the replay read
    (task 35 G, task 36 D) are closed by **Part I**: `stage_counters` is now
    the sibling of `stages` on `tick_summary`. That is a plumbing fault, not a
    spelling one.

WHAT THE ROUND TRIP ASSERTS, AND WHY IT IS EQUALITY AND NOT CONTAINMENT. For
every surface, the real writer builds a real row and the test asserts
`set(row) == WRITES` -- so a key added, renamed or dropped in the writer fails
here on the next run, in both directions -- and `READS <= WRITES`, which is
the whole of the three cases above.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys

import brain.row_keys as bk
import perception.row_keys as pk
import pytest
from brain.app import Brain, Config
from brain.body.telemetry import body_pose_row
from brain.gateway_voice.cut import CutTap, build_turn_cut_row
from brain.gateway_voice.marks import MARK_NAMES, build_turn_marks_row
from brain.mind_loop.speech_outcome import SpeechOutcomeRecorder
from brain.turn.rows import (
    build_queued_dropped_row,
    build_speech_cancelled_row,
    build_turn_admitted_row,
    build_turn_coalesced_row,
    build_turn_dropped_row,
    build_turn_merged_row,
)
from perception.ingest_head import FrameSlot
from perception.objects import ObjectEntity, ObjectModel
from perception.people import PeopleModel, PersonEntity, PersonsStage
from perception.room import RoomStage
from perception.tick import LogLedger, PerceptionTick

from tests.rules.live_state import no_live_state_dir  # noqa: F401

#: **A WHOLE-TREE ARM, AND THEREFORE ALWAYS IN `make precheck`'s SET** (brief
#: 340). This file's population is the TREE and not the span: a change ANYWHERE
#: is its input, so no span `tools/span_tests.py` computes ever reaches it, and
#: before 340 that was not hypothetical -- 338's precheck was GREEN on a tree
#: where this arm was already red, and the receipt found it thirteen minutes
#: later. The mark is the DECLARATION and `span_tests.declares_whole_tree` reads
#: it by AST, so it is here and in no list anywhere else.
pytestmark = pytest.mark.whole_tree

REPO = pathlib.Path(__file__).resolve().parents[2]


# =====================================================================
# the fixtures: every row kind, from its own writer
# =====================================================================


class _Objects:
    """What `RoomStage` asks of an objects stage: `.model.admitted()`."""

    def __init__(self, model) -> None:
        self.model = model


def room_now_row() -> dict:
    """`state.room_now`, from `RoomStage.payload`, with one person in view and
    one admitted object -- so `roster[]` and `objects[]` are both non-empty and
    both come from their own writer."""
    people = PeopleModel()
    entity = PersonEntity(key="anon:abc", track_id="t1", first_seen=100.0,
                          last_seen=160.0, pid="abc", status="present",
                          confidence=0.9, bbox=(100.0, 100.0, 300.0, 400.0))
    people.entities[entity.key] = entity
    objects = ObjectModel()
    shelf = ObjectEntity(key="obj:shelf:1", label="shelf", first_seen=100.0,
                         last_seen=160.0, persistence=0.9, bearing=0.2,
                         admitted=True)
    objects.entities[shelf.key] = shelf
    stage = RoomStage(PersonsStage(faces=None, people=people), store=None,
                      entities=False, objects=_Objects(objects))
    slot = FrameSlot(frame=None, fresh=True, age_s=0.1, camera="ok",
                     camera_ok=True, dark_s=0.0, frozen_s=0.0)
    return stage.payload(slot, people.snapshot(200.0), mono=200.0, wall=1_789_000_000.0)


def tick_summary_row() -> dict:
    return PerceptionTick(stages=[], ledger=LogLedger("test")).summary_row()


def health_row() -> dict:
    """`Brain(Config()).health()`. Pure: `__init__` builds nothing and
    `health()` reports the config the process was built with."""
    return Brain(Config()).health()


def turn_marks_row() -> dict:
    return build_turn_marks_row(
        marks={name: 10.0 + i for i, name in enumerate(MARK_NAMES)},
        run_id="r1", session_id="s1", socket_id="k1", client_msg_id="c1",
        reason="final", drive=True, driven=True, transcript="hello there",
        pcm_bytes=48_000, sample_rate=24_000,
        now_monotonic=100.0, now_wall=1_789_000_000.0,
        speaker={"tag": "speaker_0"},
        # TASK 108. Conditional on the row like `speaker` is, and declared
        # like `speaker` is, so the canonical row has to carry it: with the
        # flag off the whole block is ABSENT, which is how a reader tells
        # that from a second pass that declined, and the contract still has
        # to say what the block's keys are when it is present.
        stt_source={"stt_source": "second_pass", "second_pass_ms": 21.0,
                    "streaming_chars": 18, "second_pass_chars": 19,
                    "texts_differ": True, "second_pass_truncated": False,
                    "second_pass_status": 200},
    )


def turn_cut_row() -> dict:
    """TASK 47. The REAL tap, fed real frames, taken the way `_finish_turn`
    takes it -- not a hand-written dict, because a hand-written dict is a
    second spelling of the row and this file exists about second spellings."""
    tap = CutTap()
    for i in range(60):
        tap.note((i + 1) * tap.frame_s, 0.9, 0.05)
        if i == 40:
            tap.mark_commit("the last partial before the commit")
    return build_turn_cut_row(
        tap.take(), session_id="s1", socket_id="k1", run_id="r1",
        client_msg_id="c1", reason="silence:0.35", turn_marks_id=99,
        word_span=(0.12, 1.84),
    )


class _TurnStore:
    """The three columns migration 0009 put on `turns`, as a store."""

    def __init__(self) -> None:
        self.row: dict = {"id": 7, "run_id": "r1", "role": "assistant"}

    def query(self, table, where=None, order=None, limit=None):
        return [self.row] if table == "turns" else []

    def set_speech_outcome(self, turn_id, *, outcome, spoken_ms=None,
                           chunks=None, writer):
        assert int(turn_id) == 7
        self.row[bk.SPEECH_OUTCOME] = outcome
        self.row[bk.SPEECH_SPOKEN_MS] = spoken_ms
        self.row[bk.SPEECH_CHUNKS] = chunks
        return True


class _Observer:
    run_id = "r1"

    class progress:
        spoken_chars = 12
        emitted_chars = 12


def speech_outcome_row() -> dict:
    """The `turns` row after a reply's audio ended, through the real recorder."""
    store = _TurnStore()
    rec = SpeechOutcomeRecorder(store)
    obs = _Observer()
    rec.note_audio(obs, True, run_id="r1")
    rec.note_chunk(obs, 3, run_id="r1")
    rec.note_audio(obs, False, "audio_end", run_id="r1", spoken_ms=1000)
    return store.row


def sev_event_row() -> dict:
    """`sev_event`, from `perception/sev.py:SevStage._event_row`. TASK 42 B.

    THE REAL WRITER, WITH NO ENGINE AND NO `cv2`. The row builder is a pure
    function of what the worker already has, so it is called with a real
    `Clip`, a real `MotionScore`, a real `Reply`, a real salience dict and a
    real `NoveltyResult` -- the same objects the worker passes -- and nothing
    here needs the overlay. `SevStage` is built with `start=False` so no worker
    thread exists and with no store, so the row goes nowhere.

    The equality this feeds is the one that matters for a row whose reader is
    the NEXT slice (Part C): `SEV_EVENT_READS` is declared and unexercised
    today, exactly as `BODY_POSE_READS` was between task 38's Part B and
    Part E, and this is what holds the writer to it in the meantime.
    """
    from perception.sev import (
        Clip,
        Confirmation,
        MotionScore,
        NoveltyResult,
        Reply,
        SevStage,
        salience,
    )

    stage = SevStage(faces=None, client=object(), start=False,
                     yield_to_speech=False)
    clip = Clip(frames=[(100.0, b"a"), (101.0, b"b")], onset=100.0, end=104.5,
                width=1280, height=720, mp4=b"x" * 64, mux_ms=12.0)
    scored = salience(novelty=0.8, motion=42.0, vl_score=0.7)
    return stage._event_row(
        event_id="sev_abc123", at="2026-09-18T09:00:00.000Z",
        ts="2026-09-18T09:00:00.000Z", text="stands up",
        doing="sitting at a desk", trigger="motion", scored=scored,
        novelty=NoveltyResult(novelty=0.8, similarity=0.2, prior="sits down"),
        confirm=Confirmation(confirmed=True, via="persistence"),
        keyframe="/run/user/1000/hexapod/sev-keyframes/sev_abc123.jpg",
        clip=clip, score=MotionScore(motion=42.0, pairs=8, shift_px=11.0),
        reply=Reply(doing="sitting at a desk", event="stands up",
                    vl_score=0.7, form="lines", raw_chars=64),
        usage={"prompt_tokens": 3615, "completion_tokens": 21},
        call_ms=3540.0, started=1_789_000_000.0, fire_at=102.0)


def sev_call_row() -> dict:
    """`sev_call`, from `perception/sev.py:SevStage._call_row`. TASK 106 D.1.

    THE REAL WRITER, WITH NO ENGINE AND NO `cv2`, `sev_event_row`'s shape and
    for the same reason: the row builder is a pure function of what the worker
    already has.

    IT IS BUILT FOR A FILTERED DESCRIBE, which is the case that did not exist
    before this part -- 71.8 % of every call SEV makes and the reason the
    gateway ledger under-reports its Tier A traffic 4.14x. `emitted` is `None`
    (a filtered describe was never scored) and `non_event_reason` is set, so
    the two fields whose absence would be indistinguishable from an
    un-updated writer are both non-trivial on the fixture.
    """
    from perception.sev import (
        FILTER_NON_EVENT,
        NON_EVENT_SAID_NONE,
        Clip,
        MotionScore,
        Reply,
        SevStage,
    )

    stage = SevStage(faces=None, client=object(), start=False,
                     yield_to_speech=False, pause_enabled=False)
    clip = Clip(frames=[(100.0, b"a"), (101.0, b"b")], onset=100.0, end=104.5,
                width=1280, height=720, mp4=b"x" * 64, mux_ms=12.0)
    return stage._call_row(
        event_id="sev_abc123", describe_n=5_463, at=1_789_000_003.5,
        result_class=FILTER_NON_EVENT, non_event_reason=NON_EVENT_SAID_NONE,
        reply=Reply(doing="sitting at a desk", event="NONE", vl_score=0.1,
                    form="lines", raw_chars=64),
        usage={"prompt_tokens": 2296, "completion_tokens": 30},
        finish_reason="stop", call_ms=3540.0, started=1_789_000_000.0,
        trigger="motion", fire_at=102.0,
        gate=MotionScore(motion=9.4, pairs=2, shift_px=1.0),
        score=MotionScore(motion=7.1, pairs=7, shift_px=11.0),
        clip=clip, emitted=None, event_chars=4)


def body_pose_state_row() -> dict:
    """`state.body_pose`, from its real writer (task 38 Part B.2).

    The one surface here whose WRITER is the brain and whose READER is
    perception; every other one runs the other way. The reader is task 38
    Part E.2 and does not exist yet, so `BODY_POSE_READS` is a promise the
    round trip holds the writer to before there is anybody to break.
    """
    return body_pose_row(yaw_deg=-8.0, pitch_deg=2.5, moving=True,
                         ts="2026-09-14T06:00:00.100Z", received_at=1_789_298_174.0,
                         seq=1)


def speech_cancelled_row() -> dict:
    """TASK 48 PART B instrument 1, from its real writer."""
    return build_speech_cancelled_row(
        session_id="reachy", run_id="rabc", socket_id="0a1b", reason="barge_in",
        driven=True, was_speaking=True, notified=True, queue_depth=1,
        unspoken_chars=42)


def turn_merged_row() -> dict:
    return build_turn_merged_row(
        session_id="reachy", run_id=None, supersedes_run_id="r470181c02fc6",
        fragment_seq=3, inflight_age_s=2.44, window_s=12.0, max_chars=800,
        joined_text="I'm mine in the morning. Is that / That's what he was gonna say",
        fragment_text="That's what he was gonna say", audible=True,
        speaker="speaker_1", speaker_epoch="e1", bound_name="Ryan", n_present=1)


def turn_coalesced_row() -> dict:
    return build_turn_coalesced_row(
        session_id="reachy", queued_run_id="r8cdae8b65c7a", active_run_id="rfeb4",
        queued_age_s=1.2, joined_text="one / two", incoming_text="two",
        capped=False, speaker="speaker_1", speaker_epoch="e1")


def queued_dropped_row() -> dict:
    return build_queued_dropped_row(
        session_id="reachy", dropped_run_id="r8cdae8b65c7a",
        barge_run_id="r470181c02fc6", reason="barge-drop-queued",
        queued_age_s=0.8, text="I'm mine in the morning.", trigger="voice",
        via="voice", client_msg_id="m2")


def turn_dropped_row() -> dict:
    """336: the row gained a key (`run_id`, the turn's own), and nothing held
    the declaration to the writer -- `turn_dropped` was the one surface in
    `SURFACES` with no fixture here."""
    return build_turn_dropped_row(
        session_id="reachy", reason="addressing:overheard", phase_idle=True,
        text="did you see the game last night", trigger="voice", via="voice",
        client_msg_id="m1", run_id="r8cdae8b65c7a")


def turn_admitted_row() -> dict:
    return build_turn_admitted_row(
        session_id="reachy", run_id="rabc", turn_id=81421, turn_seq=6647,
        admitted_ts=1_789_298_174.5, commit_ts=1_789_298_174.1,
        commit_source="gateway", n_present=2, n_present_fresh=True,
        room_age_s=0.4, trigger="voice", via="voice", speaker="speaker_1",
        speaker_epoch="e1", merged_fragments=7)


def swallowed_exception_row() -> dict:
    """The real writer, from a real exception. `build_swallowed_exception_row`
    is what `Brain._record_swallow` calls at both handlers."""
    from brain.app import build_swallowed_exception_row

    return build_swallowed_exception_row(
        site=bk.SWALLOWED_SITE_PREFIX_WARM,
        exc=TypeError("tzinfo argument must be None or of a tzinfo subclass"),
        since_start_s=0.046, session_id="reachy")


#: surface name -> (the module that declares it, the row it produces)
FIXTURES = {
    "body_pose": body_pose_state_row,
    "room_now": room_now_row,
    "room_roster": lambda: room_now_row()[pk.ROOM_ROSTER][0],
    "room_objects": lambda: room_now_row()[pk.ROOM_OBJECTS][0],
    "tick_summary": tick_summary_row,
    "sev_event": sev_event_row,
    "sev_call": sev_call_row,
    "health": health_row,
    "turn_marks": turn_marks_row,
    "turn_cut": turn_cut_row,
    "speech_outcome": lambda: {k: v for k, v in speech_outcome_row().items()
                               if k in bk.SPEECH_OUTCOME_WRITES},
    "speech_cancelled": speech_cancelled_row,
    "turn_merged": turn_merged_row,
    "turn_coalesced": turn_coalesced_row,
    "queued_run_dropped": queued_dropped_row,
    "turn_dropped": turn_dropped_row,
    "turn_admitted": turn_admitted_row,
    "swallowed_exception": swallowed_exception_row,
}


# =====================================================================
# 1. the round trip, both directions
# =====================================================================


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_the_writer_writes_exactly_what_is_declared(name):
    """`set(row) == WRITES`. A key added, renamed or dropped fails here.

    Equality and not containment on purpose: containment catches the writer
    that stops writing a key and misses the writer that starts writing one,
    and an undeclared key is a key the next reader will name from the row
    instead of from the module.
    """
    surface = bk.SURFACES[name]
    row = set(FIXTURES[name]())
    assert row == set(surface.writes), (
        f"{surface.name} ({surface.writer}): "
        f"the writer writes {sorted(row - surface.writes)} that is not declared, "
        f"and declares {sorted(surface.writes - row)} that it does not write")


@pytest.mark.parametrize("name", sorted(bk.SURFACES))
def test_every_key_a_reader_names_is_one_the_writer_writes(name):
    """THE RULE, IN ONE LINE. `READS <= WRITES` for every surface."""
    surface = bk.SURFACES[name]
    assert surface.reads <= surface.writes, (
        f"{surface.name}: readers name {sorted(surface.reads - surface.writes)}, "
        f"which {surface.writer} does not write")


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_every_key_a_reader_names_is_on_the_row_that_kind_produces(name):
    """The same rule against the real row rather than the declaration."""
    surface = bk.SURFACES[name]
    row = FIXTURES[name]()
    assert not (surface.reads - set(row)), (
        f"{surface.name}: {sorted(surface.reads - set(row))} is named by a "
        f"reader and is not on the row {surface.writer} produced")


# =====================================================================
# 2. the three cases, each seen to fail against the pre-fix spelling
# =====================================================================


def _missing(reads: set[str], row: dict) -> set[str]:
    """What the round trip reports. The three tests below drive it both ways."""
    return set(reads) - set(row)


def test_pcm_sec_against_pcm_seconds_task_34():
    row = turn_marks_row()
    assert _missing(set(bk.TURN_MARKS_READS), row) == set()
    # THE PRE-FIX SPELLING, SEEN TO FAIL. `pcm_sec` is what the checker asked
    # for; asking for a key that does not exist returns nothing, which is not
    # the same as a field being empty (CLAUDE.md).
    assert _missing(set(bk.TURN_MARKS_READS) | {"pcm_sec"}, row) == {"pcm_sec"}
    assert row[bk.MARKS_PCM_SECONDS] == pytest.approx(1.0)


def test_present_duration_s_against_present_s_task_35_b4():
    roster = room_now_row()[pk.ROOM_ROSTER][0]
    assert _missing(set(pk.ROSTER_READS), roster) == set()
    # THE PRE-FIX SPELLING, SEEN TO FAIL. This is the one that printed
    # "delay from first sighting [] s, all >= 3.0 s" and passed twice.
    old = {pk.SNAPSHOT_PRESENT_DURATION_S}
    assert _missing(set(pk.ROSTER_READS) | old, roster) == old
    assert roster[pk.ROSTER_PRESENT_S] == pytest.approx(100.0)


def test_health_keys_against_the_brains_own_health_task_36_e3():
    row = health_row()
    assert _missing(set(bk.HEALTH_READS), row) == set()
    # THE PRE-FIX SPELLING, SEEN TO FAIL: five of `speak_trace.py`'s nine
    # keys, none of which has ever existed on this brain.
    phantom = {"engines", "tts", "stt", "tier_a", "tier_b"}
    assert _missing(set(bk.HEALTH_READS) | phantom, row) == phantom


def test_the_instrument_no_longer_asks_for_the_five():
    """`bench/19/partB/speak_trace.py` reads the constant, not a tuple.

    Task 28's frozen copy (`bench/28/gx10-1/partE2/speak_trace28.py`) still
    carries the nine; it is a dated record of a measurement that ran and is
    left as it ran.
    """
    sys.path.insert(0, str(REPO / "bench" / "19" / "partB"))
    sys.path.insert(0, str(REPO / "bench" / "10"))
    try:
        import speak_trace
    finally:
        sys.path.pop(0)
        sys.path.pop(0)
    keys = set(speak_trace.health_keys())
    assert keys == set(bk.HEALTH_READS)
    assert keys <= set(bk.HEALTH_WRITES)
    # and the degradation is no longer quiet
    assert speak_trace.trim_health({"status": "ok"})["_absent"] == sorted(
        set(bk.HEALTH_READS) - {"status"})


# =====================================================================
# 3. the two modules, held equal
# =====================================================================

#: Every name `brain/row_keys.py` mirrors from `perception/row_keys.py`.
#: `SNAPSHOT_PRESENT_DURATION_S` is perception-internal and deliberately not
#: mirrored; `LINTED`, `LINTED_EVENTS`, `GENERIC_KEYS` and `SURFACES` are each
#: module's own and are compared separately below.
#: TASK 113: `swallowed_exception`'s two halves are ONE ROW SHAPE WITH A
#: DELIBERATE SEAM, so these names are the ones that must NOT be equal.
#:
#: What IS mirrored and is left in, because it is the whole point: the event
#: name `swallowed_exception`, and the four key spellings `site`, `exc_type`,
#: `exc_sha8`, `since_start_s`. Those five agreeing across the import boundary
#: is what lets one predicate find every swallowed exception in the robot and
#: read the same fields from either process. They are checked here for free, by
#: the same automatic mirror that turned these fourteen red when the perception
#: half landed -- which is how the divergence was found rather than declared.
#:
#: Why each of the fourteen diverges:
#:   SOURCE / WRITER      the seam itself: `perception` / `perception.swallow`
#:                        against `gateway` / `brain.app`. Telling the halves
#:                        apart is the job.
#:   STAGE                perception-only. The gateway carries `session_id` in
#:                        this slot: same arity, same shape, one field whose
#:                        meaning is per-process, because a tick has stages
#:                        where a turn has sessions.
#:   SITE_* and SITES     the handlers are per-process by definition. A shared
#:                        slug would name a handler the other process does not
#:                        have.
#:   WRITES / READS       differ only by that one field, and differ BECAUSE of
#:                        it; holding them equal would forbid the seam above.
SWALLOW_SEAM = {
    "SWALLOWED_SOURCE", "SWALLOWED_WRITER", "SWALLOWED_STAGE",
    "SWALLOWED_SITES", "SWALLOWED_WRITES", "SWALLOWED_READS",
} | {n for n in vars(pk) if n.startswith("SWALLOWED_SITE_")}

MIRRORED = sorted(
    n for n in vars(pk)
    if n.isupper() and n not in {
        "SNAPSHOT_PRESENT_DURATION_S", "LINTED", "LINTED_EVENTS",
        "GENERIC_KEYS", "SURFACES",
    } | SWALLOW_SEAM
)


def test_the_swallow_rows_five_shared_names_are_the_ones_that_matter():
    """The seam above excuses fourteen names; this asserts the five it does NOT
    excuse are really shared, so the exclusion cannot quietly grow to cover the
    event name itself and leave the two halves unfindable by one query."""
    for name in ("SWALLOWED_EXCEPTION_EVENT", "SWALLOWED_SITE",
                 "SWALLOWED_EXC_TYPE", "SWALLOWED_EXC_SHA8",
                 "SWALLOWED_SINCE_START_S"):
        assert name in MIRRORED, f"{name} must stay mirrored, not seamed"
        assert getattr(bk, name) == getattr(pk, name), name
    assert bk.SWALLOWED_SOURCE != pk.SWALLOWED_SOURCE, (
        "the two halves must be distinguishable by source")
    #: and the arity is the same on both sides, which is what makes them one
    #: shape rather than two rows that happen to share a name
    assert len(bk.SWALLOWED_WRITES) == len(pk.SWALLOWED_WRITES) == 7


@pytest.mark.parametrize("name", MIRRORED)
def test_the_two_keys_modules_agree(name):
    """THE PRICE OF TWO MODULES, PAID HERE.

    `brain` must not import `perception` and `perception` may take no
    dependency, so the declaration is written twice. This is what keeps the
    two halves one declaration: every mirrored name, key for key.
    """
    assert hasattr(bk, name), f"brain.row_keys is missing {name}"
    assert getattr(bk, name) == getattr(pk, name), name


def test_the_rung_prefixes_are_the_ladders_own_order():
    """TASK 242. A THIRD SPELLING OF RULES 5's LADDER, PINNED TO ITS OWNER.

    `people.key_rung` owns the `tr:` < `anon:` < `id:` ladder and the brain must
    not import `perception`, so the social layer's gaze preference reads
    `brain.row_keys.KEY_RUNG_PREFIXES` instead -- the
    `ROSTER_STATUS_UNKNOWN_STABLE` arrangement: one fact, several spellings,
    one test that cannot let them drift.

    **IT IS NOT MIRRORED INTO `perception/row_keys.py` AND THE PIN IS AGAINST
    THE OWNER INSTEAD.** A copy on perception's side would be a fourth
    spelling with no reader there (`people._RUNGS` is the real one), so this
    drives both FUNCTIONS over the declared prefixes rather than comparing two
    tables -- one step closer to the thing that would actually be a fault.

    **THE ORDER IS WHAT IS PINNED, NOT THE NUMBERS.** The owner's `key_rung`
    counts up from the bottom for a MIGRATION DIRECTION; `rows.key_rung` counts
    for a PREFERENCE and reads the tuple top-down, so the two are deliberately
    different quantities and no number crosses the boundary. Driven through
    both functions rather than compared as literals, because a literal table
    here would be a fourth spelling.
    """
    from brain.social import rows as social_rows

    from perception import people

    assert not hasattr(pk, "KEY_RUNG_PREFIXES"), (
        "a mirror on perception's side would be a fourth spelling with no "
        "reader there; the pin below is against `people.key_rung` itself")
    keys = [p + "x" for p in bk.KEY_RUNG_PREFIXES]
    #: STRONGEST FIRST on both sides, by each side's own function.
    assert [people.key_rung(k) for k in keys] == sorted(
        (people.key_rung(k) for k in keys), reverse=True), keys
    assert [social_rows.key_rung(k) for k in keys] == sorted(
        (social_rows.key_rung(k) for k in keys), reverse=True), keys
    #: and the set is the same set the owner recognises: a prefix declared here
    #: that `key_rung` does not know would rank above nothing.
    assert all(people.key_rung(k) >= 0 for k in keys)
    assert people.key_rung("speaker_1") == -1
    assert social_rows.key_rung("speaker_1") == -1
    #: the brain's OTHER two spellings, from before 242, are the same strings
    #: -- pinned rather than re-pointed, so a drift fails here instead of
    #: becoming a fourth ladder.
    from brain.tools import enrolment

    assert enrolment.ID_KEY_PREFIX == bk.KEY_RUNG_PREFIXES[0]
    assert enrolment.ANON_KEY_PREFIX in bk.KEY_RUNG_PREFIXES


def test_the_roster_status_value_is_the_trackers_own_word():
    """TASK 133 PART B. A roster `status` VALUE, not a key, mirrored because the
    brain decides a name-ask on it (`presence.CONFIRM_ASKABLE_STATUS`). Three
    spellings of one word, pinned equal here so they cannot drift: the tracker
    writes it, both key modules declare it.
    """
    from perception import track

    assert pk.ROSTER_STATUS_UNKNOWN_STABLE == track.STATUS_UNKNOWN_STABLE
    assert bk.ROSTER_STATUS_UNKNOWN_STABLE == track.STATUS_UNKNOWN_STABLE


def test_the_re_mint_counter_name_is_the_writers_own_field():
    """TASK 151 STEP 4. A COUNTER THE BRAIN READS OFF A ROW PERCEPTION WRITES.

    `brain/console/health.py` lifts `stage_counters.objects.re_mints` onto
    `GET /api/health`'s perception block, and the brain never imports
    perception -- which is the exact arrangement this module exists for. The
    writer's end is a DATACLASS FIELD NAME, which no constant can be, so this
    is the only thing that can hold the two spellings together: the field is
    asserted present on a real `ObjectCounters`, and the stage path against
    `ObjectsStage.name` itself.

    The dot matters. A stage path containing a literal dot is not reachable by
    `json_extract('$.stage_counters.persons.tracker.x')` -- the dot parses as
    nested objects and the extract returns NULL for ever -- so the counter was
    put on the `objects` stage and not a sub-path of it.
    """
    from perception.objects import ObjectCounters, ObjectsStage

    assert pk.OBJECT_RE_MINTS in vars(ObjectCounters()), (
        "the declared counter name is not a field of the writer's counters")
    assert pk.OBJECT_RE_MINTS_REHYDRATED in vars(ObjectCounters())
    assert pk.TICK_STAGE_OBJECTS == ObjectsStage.name
    assert "." not in pk.TICK_STAGE_OBJECTS
    assert pk.OBJECT_RE_MINT in pk.PERCEPTION_EVENTS
    assert pk.OBJECT_RE_MINT in pk.LINTED_EVENTS


def test_the_mirror_is_complete_in_the_other_direction_too():
    """Every perception surface is in the brain's registry with the same sets."""
    for key, spec in pk.SURFACES.items():
        assert key in bk.SURFACES, key
        assert bk.SURFACES[key].writes == spec.writes, key
        assert bk.SURFACES[key].reads == spec.reads, key


def test_the_snapshot_spelling_and_the_row_spelling_are_both_declared():
    """One quantity, two names, one hop apart -- and this is the hop the
    `present_duration_s` reader fell down.

    `people.PersonEntity.as_dict` publishes seconds-since-first-seen as
    `present_duration_s` on the perception-internal snapshot; the row that
    leaves the process calls it `present_s`. Neither is renamed (renaming
    either changes a live row shape for a spelling); both are declared, so the
    next reader chooses instead of guessing.
    """
    people = PeopleModel()
    entity = PersonEntity(key="anon:x", track_id="t", first_seen=1.0, last_seen=2.0)
    people.entities[entity.key] = entity
    snapshot_person = people.snapshot(3.0)["people"][0]
    assert pk.SNAPSHOT_PRESENT_DURATION_S in snapshot_person
    assert pk.ROSTER_PRESENT_S not in snapshot_person
    row_person = room_now_row()[pk.ROOM_ROSTER][0]
    assert pk.ROSTER_PRESENT_S in row_person
    assert pk.SNAPSHOT_PRESENT_DURATION_S not in row_person


# =====================================================================
# 4. the lint: clean on the tree, and seen to fire
# =====================================================================


def test_the_linted_set_is_exactly_what_it_claims():
    for mod in (pk, bk):
        declared = {k for s in mod.SURFACES.values() for k in (s.writes | s.reads)}
        assert mod.LINTED == (declared - mod.GENERIC_KEYS) | mod.LINTED_EVENTS
        # the generic list is a filter over declared keys, never a way to
        # declare a key that no surface has
        assert mod.GENERIC_KEYS & declared, "GENERIC_KEYS filters nothing"


def test_wake_is_declared_and_is_not_linted():
    """`wake` is an ordinary English word: `brain/turn/gates.py` uses it three
    times for the rest gate's own action and none of those is a ledger row.
    Flagging them would be the "fires on everything" failure on the first run.
    """
    assert bk.WAKE in bk.PERCEPTION_EVENTS
    assert bk.WAKE not in bk.LINTED_EVENTS


def test_the_lint_is_clean_on_the_tree():
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "row_keys_lint.py")],
        capture_output=True, text=True, cwd=str(REPO))
    assert out.returncode == 0, out.stdout + out.stderr


def test_the_lint_is_seen_to_fire(tmp_path, monkeypatch):
    """SEEN TO FAIL, WHICH FOR A LINT MEANS SEEN TO FIRE.

    A lint nobody has watched catch something is a lint that catches nothing.
    Three plants: a read of a linted key, an event name as a bare string, and
    a generic key that must NOT fire.
    """
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import row_keys_lint as lint
    finally:
        sys.path.pop(0)

    planted = tmp_path / "planted.py"
    planted.write_text(
        '"""A docstring naming tick_summary, which must not fire."""\n'
        'def f(row):\n'
        '    a = row.get("present_s")\n'          # fires: roster key
        '    b = row["n_present"]\n'              # fires: room_now key
        '    c = row.get("ts")\n'                 # generic: must not fire
        '    d = {"present_s": 1}\n'              # a dict literal: must not fire
        '    e = row.get("event") == "tick_summary"\n'   # fires: event name
        '    g = row.get("in_view")  # row-keys-lint: ignore\n'  # silenced
        '    return a, b, c, d, e, g\n'
    )
    rel = str(planted.relative_to(tmp_path))
    monkeypatch.setattr(lint, "REPO", tmp_path)
    reg = lint.Reg(lint.PERCEPTION_KEYS, ("room_now", "room_roster", "tick_summary"),
                   "planted", events=True)
    found, silenced = lint.scan_file(rel, reg)

    assert sorted(f.literal for f in found) == ["n_present", "present_s", "tick_summary"]
    assert silenced == 1, "the escape hatch must be counted, not invisible"
    assert "ROSTER_PRESENT_S" in str(next(f for f in found if f.literal == "present_s"))


def test_every_registered_file_exists():
    """A registry entry that points at a moved file must fail loudly, not
    silently stop checking it."""
    sys.path.insert(0, str(REPO / "tools"))
    try:
        import row_keys_lint as lint
    finally:
        sys.path.pop(0)
    for rel in lint.REGISTRY:
        assert (REPO / rel).exists(), rel
