"""Body protocol v2, both sides, against `body-protocol-v2.schema.json`.

Task 37 Part A.3, on task 23's precedent for the console API
(`tests/contract/test_console_api.py`): "every frame in the schema has a
producer test and a consumer test, and a frame that neither side emits is not
in the contract."

THE THREE RULES THIS FILE IS BUILT ON

1.  **The frame table is transcribed, not read out of the schema.**
    `tests/contract/test_console_api.py` gives the reason, quoting
    `tests/contract/test_store.py` about `LEDGER_SOURCES`: "a test that reads
    the value it is checking asserts nothing." So `PRODUCERS` and `CONSUMERS`
    below are typed out, and `test_the_table_and_the_schema_agree_in_both_
    directions` then proves the transcription has not drifted -- in both
    directions, which is the half a one-way containment check would miss.

2.  **A consumer test asserts an EFFECT.** Not "it did not raise". The body's
    consumer is `body.frames.apply` over a `BodyState`, and every assertion
    below names a field of that state. The brain's consumer is
    `brain.body.v2.parse`, which returns what the brain would act on.

3.  **Nothing here blocks.** Both reference modules are pure -- no socket, no
    engine, no store, no `receive_json`. `docs/results/34-reverse-channel-and-
    the-speaker.md` records a v1 contract test that "blocked forever rather
    than failing" on a bare `ws.receive_json()`; that shape does not exist in
    this file.

WHAT IT DOES NOT TOUCH. No systemd unit, no live store, no Pi, no network.
The live brain does not import `brain/body/v2.py` (`brain/body/__init__.py`
does not list it) and nothing runs the `body` package, so this file exercises
code that is on disk and in no running process.
"""

from __future__ import annotations

import json
import pathlib

import jsonschema
import pytest
from brain.body import v2
from brain.body.telemetry import HEAD_SPEED_SINCE, BodyTelemetry

from body import frames as bf

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO / "docs" / "contracts" / "body-protocol-v2.schema.json"
CONTRACT_PATH = REPO / "docs" / "contracts" / "body-protocol-v2.md"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
ROOT = jsonschema.Draft202012Validator(SCHEMA)
DEFS = SCHEMA["$defs"]

RUN = "r3f9a1c2d4e5b"
TS = "2026-09-11T23:20:14.512Z"
FRAME_TS = "2026-09-11T23:20:14.480Z"


# --------------------------------------------------------------------------
# The frame table, transcribed from `docs/contracts/body-protocol-v2.md`.
# Each row is (frame type, contract section). Deliberately typed out; see
# rule 1 in the module docstring.
# --------------------------------------------------------------------------

#: Contract section 3: the eleven frames the BODY produces and the BRAIN
#: consumes. `speaker_report` is the eleventh and the only one added since the
#: freeze -- transcribed here like the rest, so the addition had to be typed
#: into this table to exist.
BODY_TO_BRAIN: tuple[tuple[str, str], ...] = (
    ("chat.send", "3.1"),
    ("chat.abort", "3.2"),
    ("chat.overheard", "3.3"),
    ("chat.bind", "3.4"),
    ("pose", "3.5"),
    ("touch", "3.6"),
    ("imu_event", "3.7"),
    ("playback", "3.8"),
    ("sensors", "3.9"),
    ("status", "3.10"),
    ("speaker_report", "3.11"),
)

#: Contract section 4: the sixteen frames the BRAIN produces and the BODY
#: consumes. `volume` (4.14, CHANGE-LOG 2026-09-15) and `conversation` (4.15,
#: task 363) are the two added since the freeze -- transcribed here like the
#: rest, so an addition had to be typed into this table to exist.
BRAIN_TO_BODY: tuple[tuple[str, str], ...] = (
    ("hello", "4.1"),
    ("user_message_ack", "4.2"),
    ("assistant_delta", "4.3"),
    ("run_state", "4.4"),
    ("mood", "4.5"),
    ("mute", "4.6"),
    ("beeps", "4.7"),
    ("rest", "4.8"),
    ("session_reset", "4.9"),
    ("gaze", "4.10"),
    ("look_at", "4.11"),
    ("sfx", "4.12"),
    ("emotion", "4.12"),
    ("base_state", "4.13"),
    ("volume", "4.14"),
    ("conversation", "4.15"),
    ("sfx_levels", "4.16"),
    ("antennas", "4.17"),
)

#: Contract section 8: in the family, never on a robot client's queue. The
#: first four are v1 robot frames v2 DROPS on the evidence in section 8; the
#: last two were web-only in v1 too.
NEVER_ON_THE_ROBOT_SOCKET: tuple[str, ...] = (
    "user_message",
    "tool_call",
    "speaker_relabel",
    "wake",
    "inner_voice",
    "iv_proposal",
)


def check(frame: dict, *, direction: str) -> dict:
    """Root schema, per-type schema, and the emitter-required list.

    The same three checks `tests/contract/test_body_protocol_v1.py` makes,
    and for the same reason: the root `oneOf` only proves the frame matched
    *a* branch, the per-type `$defs` entry is the strong statement, and
    `x-emitter-required` -- "the fields that side always sets" -- is stronger
    still.
    """
    ROOT.validate(frame)
    per_type = DEFS[frame["type"]]
    jsonschema.Draft202012Validator({**per_type, "$defs": DEFS}).validate(frame)
    missing = [f for f in per_type.get("x-emitter-required", ()) if f not in frame]
    assert not missing, f"{direction} frame {frame['type']} is missing {missing}"
    return frame


def fails(frame: dict) -> bool:
    """Does this frame fail the root schema? Used by the seen-to-fail block."""
    return bool(list(ROOT.iter_errors(frame)))


# ==========================================================================
# The table against the schema and against the contract document
# ==========================================================================


def test_the_table_and_the_schema_agree_in_both_directions() -> None:
    """Rule 1: the transcription cannot drift silently, either way."""
    assert {t for t, _ in BODY_TO_BRAIN} == set(DEFS["inbound"]["properties"]["type"]["enum"])
    assert {t for t, _ in BRAIN_TO_BODY} == set(DEFS["outbound"]["properties"]["type"]["enum"])
    # And the reference modules' own lists, which are a third transcription.
    assert set(v2.BODY_FRAMES) == {t for t, _ in BODY_TO_BRAIN}
    assert set(v2.ROBOT_FRAMES) == {t for t, _ in BRAIN_TO_BODY}
    assert set(bf.ROBOT_FRAMES) == set(v2.ROBOT_FRAMES)
    assert set(bf.NON_ROBOT_FRAMES) == set(v2.NON_ROBOT_FRAMES) == set(NEVER_ON_THE_ROBOT_SOCKET)


@pytest.mark.parametrize(
    ("frame_type", "section"), [*BODY_TO_BRAIN, *BRAIN_TO_BODY]
)
def test_every_frame_in_the_table_is_in_the_contract_document(
    frame_type: str, section: str
) -> None:
    """The document is the contract; the schema is its machine half."""
    text = CONTRACT_PATH.read_text(encoding="utf-8")
    assert f"`{frame_type}`" in text, f"{frame_type} is not named in the contract"
    assert f"### {section}" in text or f"#### {section}" in text


def test_the_two_sides_spell_the_timestamp_the_same_way() -> None:
    """Invariant 14. The body must not import the brain, so `iso_ms` is
    written twice (`perception/row_keys.py`'s argument). This is what makes
    the duplication a contract and not a copy."""
    import datetime as dt

    when = dt.datetime(2026, 9, 11, 23, 20, 14, 512_000, tzinfo=dt.UTC)
    assert v2.iso_ms(when) == bf.iso_ms(when) == TS
    jsonschema.Draft202012Validator(DEFS["ts"]).validate(v2.iso_ms(when))


# ==========================================================================
# PRODUCER tests: body to brain (the body builds, the schema validates)
# ==========================================================================


def test_producer_chat_send() -> None:
    check(bf.chat_send("hello there", client_msg_id="m1", speaker="speaker_0",
                       speaker_epoch="aosc-7f3a", ts=TS), direction="in")


def test_producer_chat_abort() -> None:
    for reason in bf.ABORT_REASONS:
        check(bf.chat_abort(RUN, reason, ts=TS), direction="in")


def test_producer_chat_overheard() -> None:
    check(bf.chat_overheard("did you feed the cat", speaker="speaker_1",
                            speaker_epoch="aosc-7f3a", ts=TS), direction="in")


def test_producer_chat_bind() -> None:
    check(bf.chat_bind("speaker_0", "ryan", "aosc-7f3a", confidence=0.9, ts=TS),
          direction="in")


def test_producer_pose() -> None:
    check(bf.pose(-8.0, 2.5, True, ts=TS), direction="in")


def test_producer_touch() -> None:
    for sensor in bf.TOUCH_SENSORS:
        check(bf.touch(sensor, True, ts=TS), direction="in")
    check(bf.touch("head", False, held_ms=420, ts=TS), direction="in")


def test_producer_imu_event() -> None:
    for event in bf.IMU_EVENTS:
        check(bf.imu_event(event, 1.8, ts=TS), direction="in")
    check(bf.imu_event("bump", None, ts=TS), direction="in")


def test_producer_playback() -> None:
    for state in bf.PLAYBACK_STATES:
        check(bf.playback(state, run_id=RUN, samples_played=91_200,
                          sample_rate=24_000, clauses_played=2,
                          text_played="Hi there.", ts=TS), direction="in")


def test_producer_playback_position_source() -> None:
    """3.8, CHANGE-LOG 2026-09-15. The addition's producer half.

    Every member of the enum is emitted and checked, and the builder refuses
    anything else -- the source is the field the gateway's two playback-keyed
    rules decide whether to trust a position by, and a value outside the four
    would be read as `unread` on the far side with nothing saying why.
    """
    for source in bf.POSITION_SOURCES:
        frame = bf.playback("position", run_id=RUN, samples_played=91_200,
                            sample_rate=24_000, position_source=source,
                            clauses_played=2, text_played="Hi there.", ts=TS)
        assert frame["position_source"] == source
        check(frame, direction="in")
    with pytest.raises(ValueError, match="position_source"):
        bf.playback("position", run_id=RUN, samples_played=1, sample_rate=24_000,
                    position_source="dac", ts=TS)


def test_the_position_source_vocabulary_is_one_declaration_in_three_places() -> None:
    """The body's tuple, the brain's mirror and the schema's enum.

    Written out three times because the brain does not import the body and the
    body does not import the brain (`v2.CAMERA_DETAIL_REQUIRED`'s argument);
    asserted equal here, which is what makes the duplication a contract and not
    a copy. `gateway_voice.playback` is the fourth reader and is included: it
    is the module that decides which of them a threshold may be computed from.
    """
    from brain.gateway_voice import playback as gw

    enum = tuple(SCHEMA["$defs"]["playback"]["properties"]["position_source"]["enum"])
    assert bf.POSITION_SOURCES == v2.POSITION_SOURCES == enum
    assert set(enum) == {gw.SOURCE_DEVICE, gw.SOURCE_LATENCY,
                         gw.SOURCE_BUFFER, gw.SOURCE_UNREAD}
    assert gw.TRUSTED_SOURCES == {gw.SOURCE_DEVICE, gw.SOURCE_LATENCY}


SPEAKER_REPORT_FIELDS = dict(
    run_id=RUN, buffered_max=8192, buffered_end=118, underruns=2,
    underruns_speech=1, underruns_filler=1,
    filler_dropped_samples=4800, cleared_samples=0, clears=0,
    behind_ms=412.0, device_rate=16_000,
)

#: The `end_reason` values the schema, the brain's mirror and the body all
#: carry. `cancelled` joined them on 2026-09-24 (body 0.8.4, task 83 Part B),
#: in the SAME commit set as the deploy that started sending it -- so the body
#: never shipped ahead of the brain and no barge row was written with a null
#: label. It sat in a `BODY_ONLY_END_REASONS` tuple for exactly one build,
#: with the assertions below written to FAIL the moment the brain half landed
#: rather than to pass quietly; that is what sent this edit here.
#: `refused` joined on 2026-11-07 (brief 388, body 0.8.17), body, brain and
#: schema in one commit, as `cancelled` did.
SCHEMA_END_REASONS = ("drained", "deadline", "cancelled", "refused")


def test_producer_speaker_report() -> None:
    """3.11, added 2026-09-24. Every member of the closed `end_reason`, and
    the refusal of anything else -- the field is what says whether `behind_ms`
    is a measurement, a lower bound, or (body 0.8.4) neither, because the
    audio was thrown away rather than played."""
    assert set(bf.SPEAKER_END_REASONS) == set(SCHEMA_END_REASONS)
    for reason in SCHEMA_END_REASONS:
        frame = bf.speaker_report(end_reason=reason, ts=TS,
                                  **SPEAKER_REPORT_FIELDS)
        assert frame["end_reason"] == reason
        # `cancelled` validates against the frozen contract now. For one build
        # this loop's third member was asserted to FAIL here, as the receipt
        # for an owed brain-side change; it landed with the deploy and the
        # assertion did its job by failing, which is why this reads as it does.
        check(frame, direction="in")
    with pytest.raises(ValueError, match="end_reason"):
        bf.speaker_report(end_reason="stopped", ts=TS, **SPEAKER_REPORT_FIELDS)


def test_the_speaker_report_splits_its_underruns_by_what_was_playing() -> None:
    """body 0.8.4, task 83 item 4. `underruns` keeps the meaning every earlier
    reading of `/status` was taken under; the two beside it say which of those
    partial fills the LISTENER heard as a gap in the reply.

    The undivided number cannot answer that, and the reason is structural: the
    thinking loop, the sfx banks and the tool cue all run through the same
    `SpeakerBuffer`, and a filler stop ends on a partial fill exactly as a
    starved reply does. They sum to the total, asserted here so that a future
    emitter that maintains the split somewhere other than `pull`'s own line
    cannot silently disagree with it."""
    frame = bf.speaker_report(end_reason="drained", ts=TS,
                              **SPEAKER_REPORT_FIELDS)
    assert frame["underruns_speech"] == 1
    assert frame["underruns_filler"] == 1
    assert frame["underruns_speech"] + frame["underruns_filler"] == frame[
        "underruns"]
    # `additionalProperties: true` on this frame, so the two new keys travel
    # against the frozen schema untouched -- which is what makes the split
    # shippable while `brain/body/v2.py`'s parser has not taken them.
    check(frame, direction="in")


def test_producer_speaker_report_carries_a_null_run_id() -> None:
    """Invariant 11: "the body will see runs it did not start". A record about
    one is joinable to nothing, and the honest field is the null `playback`
    already sends -- not a fabricated id and not an omitted frame."""
    frame = bf.speaker_report(**{**SPEAKER_REPORT_FIELDS, "run_id": None},
                              end_reason="drained", ts=TS)
    assert frame["run_id"] is None
    check(frame, direction="in")


def test_the_speaker_end_reason_vocabulary_is_one_declaration_in_three_places() -> None:
    """The body's tuple, the brain's mirror and the schema's enum, for
    `POSITION_SOURCES`' reason: neither side imports the other, so the
    duplication is only a contract if something asserts it."""
    enum = tuple(SCHEMA["$defs"]["speaker_report"]["properties"]["end_reason"]["enum"])
    # RESTORED TO THE THREE-WAY EQUALITY IT WAS WRITTEN AS, 2026-09-24. For
    # one commit it was stated as a DIVERGENCE instead, because body 0.8.4
    # added `cancelled` in a window in which another session held `brain/` and
    # the frozen contract; the brain's mirror and the schema landed it in the
    # same commit set as the deploy, so the body never shipped ahead of the
    # brain and no barge row was ever written with a null label. The
    # divergence form is worth remembering rather than deleting: it let a test
    # assert an owed change precisely enough to fail the day it arrived,
    # instead of being weakened to accommodate it.
    assert bf.SPEAKER_END_REASONS == v2.SPEAKER_END_REASONS == enum == SCHEMA_END_REASONS, (
        "the body's tuple, the brain's mirror and the schema's enum are one "
        "vocabulary in three files and nothing imports across them, so this "
        "assertion is the only thing that makes the duplication a contract."
    )


def test_producer_sensors() -> None:
    # 3.9: the shipped value for DoA is null until the array is measured.
    check(bf.sensors(battery_pct=78.0, battery_charging=False, ts=TS), direction="in")
    check(bf.sensors(doa_deg=-31.0, doa_confidence=0.4, ts=TS), direction="in")


#: 3.10, added 2026-09-14. The shape a body with a camera sends, typed out
#: here rather than taken from the body's own builder so that a change to the
#: builder cannot quietly change what the contract test believes.
CAMERA_DETAIL = {
    "faults": 2,
    "last_fault": "jpeg_sink: stalled: no frame for 3.2s since the last frame",
    "branches": {
        "lores_sink": {"frames": 41207, "hz": 14.9, "stalled": False, "empty_pulls": 0},
        "jpeg_sink": {"frames": 21873, "hz": 0.0, "stalled": True, "empty_pulls": 11},
    },
}


def test_producer_status() -> None:
    # 3.10: `unknown` is the default, and it is a legal frame.
    check(bf.status(app_version="0.1.0", uptime_s=412.6, ts=TS), direction="in")
    check(bf.status(app_version="0.1.0", uptime_s=412.6, camera="ok",
                    audio="ok", motion="fault", reconnects=2, ts=TS), direction="in")


def test_producer_status_camera_detail_is_absent_not_empty_with_no_camera() -> None:
    """3.10, CHANGE-LOG 2026-09-14: the ABSENT case, which is the normal one.

    gx10-1 has no camera and no GStreamer, so every shell that runs on a
    development box emits this frame. An optional field whose absent case is
    untested is a check that passes because it never runs -- task 35's R2/R4,
    which printed "all >= 3.0 s" over an empty list. So the absence is
    asserted as a fact about the frame, not left implied by not mentioning it.
    """
    frame = check(bf.status(app_version="0.1.0", uptime_s=412.6, ts=TS), direction="in")
    assert "camera_detail" not in frame
    # And absent is not the same statement as zero: a body with no camera has
    # not looked, so it has no fault count to report.
    with_camera = bf.status(app_version="0.1.0", uptime_s=412.6, camera="ok",
                            camera_detail={"faults": 0, "last_fault": None}, ts=TS)
    assert with_camera["camera_detail"] == {"faults": 0, "last_fault": None}
    check(with_camera, direction="in")


def test_producer_status_camera_detail_present_carries_the_count_and_the_words() -> None:
    """3.10, CHANGE-LOG 2026-09-14: the PRESENT case, at the schema."""
    frame = check(
        bf.status(app_version="0.1.0", uptime_s=412.6, camera="fault",
                  camera_detail=CAMERA_DETAIL, ts=TS),
        direction="in",
    )
    assert frame["camera"] == "fault"
    assert frame["camera_detail"]["faults"] == 2
    assert frame["camera_detail"]["last_fault"].startswith("jpeg_sink: ")
    # 0.0 Hz is a real, legal value -- the whole reason the body accounts for
    # the throughput window BEFORE the blocking pull (results 34 :482-484).
    assert frame["camera_detail"]["branches"]["jpeg_sink"]["hz"] == 0.0


def test_the_camera_detail_required_keys_are_one_list_in_three_places() -> None:
    """A reader and a writer share the key as one constant, never two strings.

    Three copies exist because neither side imports the other and the schema
    is a document; this is what makes them a contract rather than a copy, and
    it is the same assertion `iso_ms` gets.
    """
    assert bf.CAMERA_DETAIL_REQUIRED == v2.CAMERA_DETAIL_REQUIRED
    assert set(bf.CAMERA_DETAIL_REQUIRED) == set(DEFS["camera_detail"]["required"])


#: Task 38 D.1: a robot that is not moving while every surface says it is.
#: A tick at a clean 46.98 Hz, a pose committed on every move, and twelve
#: acknowledged sends out of 1,841 attempted.
MOTION_DETAIL = {
    "faults": 3,
    "last_fault": "set_target: ConnectionResetError: [Errno 104] Connection reset by peer",
    "sends_attempted": 1841,
    "sends_acknowledged": 12,
    "poses_committed": 1841,
    "ticks": 9402,
    "tick_hz": 46.98,
    "send_hz": 0.0,
    "slow_sends": 0,
    "max_send_ms": 0.0,
    "stalled": {"tick": False, "send": True},
    "rt": "SCHED_RR 40",
}


def test_producer_status_motion_detail_is_absent_not_empty_with_no_motion() -> None:
    """3.10, CHANGE-LOG 2026-09-14: the ABSENT case, which is the shipped one.

    A body that has not started a `MovementManager` omits the key. Asserted
    as a fact about the frame rather than left implied, for the reason the
    camera's twin gives: an optional field whose absent case is untested is a
    check that never runs.
    """
    frame = check(bf.status(app_version="0.1.0", uptime_s=412.6, ts=TS), direction="in")
    assert "motion_detail" not in frame
    # Absent is not zero: a body with no motion system has not looked.
    fresh = bf.status(app_version="0.1.0", uptime_s=412.6, motion="ok", ts=TS,
                      motion_detail={"faults": 0, "last_fault": None,
                                     "sends_attempted": 0, "sends_acknowledged": 0})
    assert fresh["motion_detail"]["faults"] == 0
    check(fresh, direction="in")


def test_producer_status_motion_detail_shows_a_healthy_rate_over_a_frozen_robot() -> None:
    """3.10: the pair, which is the whole reason the field exists.

    `docs/rules/body-motion.md` 19.6 item 2: with one counter, incremented
    before the send, "every send can be failing and every surface says the
    robot is fine". Two counters say it in one line.
    """
    frame = check(
        bf.status(app_version="0.1.0", uptime_s=412.6, motion="fault",
                  motion_detail=MOTION_DETAIL, ts=TS),
        direction="in",
    )
    assert frame["motion"] == "fault"
    assert frame["motion_detail"]["sends_attempted"] == 1841
    assert frame["motion_detail"]["sends_acknowledged"] == 12
    assert frame["motion_detail"]["last_fault"].startswith("set_target: ")
    # 0.0 Hz is a legal, printable value here for the camera's reason: the
    # window is closed by the watchdog's thread, not by the thread that
    # stopped.
    assert frame["motion_detail"]["send_hz"] == 0.0
    # The tick is fine. That is the point -- it is what makes this failure
    # invisible without the pair.
    assert frame["motion_detail"]["tick_hz"] > 46.0


def test_producer_status_motion_detail_refuses_an_object_with_no_send_counts() -> None:
    """A motion-health object that cannot be read must not be emittable.

    Seen to fail by construction: the two cases below are the object a
    careless producer builds (the camera's two required keys, copied) and
    they are refused at the producer, not on the wire.
    """
    for bad in ({"faults": 0, "last_fault": None},
                {"faults": 0, "last_fault": None, "sends_attempted": 5}):
        with pytest.raises(ValueError, match="motion_detail must carry"):
            bf.status(app_version="0.1.0", uptime_s=1.0, motion_detail=bad)


HEAD_SPEED = {
    "cap_deg_per_s": 61.25,
    "headroom": 1.75,
    "moving_ticks": 20418,
    "clamped_ticks": 311,
    "clamped_moves": 23,
    "leased_ticks": 147,
    "peak_refused_deg_per_s": 106.7,
    "last_reason": "head.yaw 106.7 deg/s over the 61.25 deg/s cap",
}


def test_producer_status_head_speed_is_absent_not_zeroed_with_no_budget() -> None:
    """3.10, CHANGE-LOG 2026-10-06: the absent case, which is the one a body
    with no motion system ships.

    `head_speed` is optional INSIDE an optional object, so its absent case
    has two spellings and both are asserted: no `motion_detail` at all, and a
    `motion_detail` that carries the four required keys and no budget. A zero
    refusal count from a body with no budget would read as "looked, found
    nothing wrong", which is `camera_detail`'s rule one field down.
    """
    bare = check(bf.status(app_version="0.1.0", uptime_s=1.0, ts=TS), direction="in")
    assert "motion_detail" not in bare
    nobudget = check(
        bf.status(app_version="0.1.0", uptime_s=1.0, motion="ok", ts=TS,
                  motion_detail={"faults": 0, "last_fault": None,
                                 "sends_attempted": 9, "sends_acknowledged": 9}),
        direction="in",
    )
    assert "head_speed" not in nobudget["motion_detail"]


def test_producer_status_head_speed_carries_the_refusals_and_motion_stays_ok() -> None:
    """3.10, CHANGE-LOG 2026-10-06: the frame the 2026-10-06 incident would
    have produced, and the rule that a bound cap is NOT a fault.

    Ryan asked "why would the head movement and speed not be throttled?" and
    the answer was that every limiter lived in the asker. This object is what
    the body-side bound says when it refuses: twenty-three episodes, a peak
    of 106.7 deg/s refused (the single-tick offer against a holding cap; the
    unbounded trajectory peaks at 144.4), and `motion` still `ok` -- a budget
    that is refusing is a budget that is working, and `fault` would make it
    indistinguishable from a dead tick.
    """
    detail = {**MOTION_DETAIL, "head_speed": HEAD_SPEED}
    frame = check(
        bf.status(app_version="0.1.0", uptime_s=412.6, motion="ok", ts=TS,
                  motion_detail=detail),
        direction="in",
    )
    assert frame["motion"] == "ok"
    hs = frame["motion_detail"]["head_speed"]
    assert hs["clamped_moves"] == 23
    assert hs["peak_refused_deg_per_s"] == 106.7
    assert hs["last_reason"].startswith("head.yaw ")
    # The denominator is on the wire beside the count. A `clamped_ticks` with
    # no `moving_ticks` is a count with no scale.
    assert hs["clamped_ticks"] <= hs["moving_ticks"]


def test_the_head_speed_counters_carry_no_bearing() -> None:
    """3.10, CHANGE-LOG 2026-10-06, and this is a PRIVACY test.

    `gaze_policy.describe()` refuses a person's bearing in its own row
    because "a second copy in the ledger is a second place to wipe", and a
    person's bearing is their position. So this object's keys are magnitudes
    and reasons, and the test is written against the SCHEMA's property list
    rather than against the fixture -- a fixture cannot fail when a future
    key is added, and the whole risk here is a future key.
    """
    allowed = set(DEFS["motion_detail"]["properties"]["head_speed"]["properties"])
    forbidden = {
        "yaw", "yaw_deg", "target", "target_yaw", "goal", "goal_yaw", "origin",
        "commanded_yaw", "last_face_yaw", "bearing", "position", "p", "doa_deg",
        "pose", "head_yaw", "who", "person",
    }
    assert not (allowed & forbidden), f"a bearing reached the budget object: {allowed & forbidden}"
    # And the words themselves must not carry one: the reason the body writes
    # is a speed against a cap, with a channel NAME and no number that is a
    # place. Asserted on the real writer, not on the fixture.
    from body.motion.budget import HeadSpeedBudget
    from body.motion.channels import CH_HEAD_YAW
    budget = HeadSpeedBudget()
    budget.apply(CH_HEAD_YAW, 9.0)
    assert budget.last_reason is not None
    assert "deg/s" in budget.last_reason and "cap" in budget.last_reason
    assert set(HEAD_SPEED) <= allowed


def test_the_motion_detail_required_keys_are_one_list_in_three_places() -> None:
    """A reader and a writer share the key as one constant, never two strings."""
    assert bf.MOTION_DETAIL_REQUIRED == v2.MOTION_DETAIL_REQUIRED
    assert set(bf.MOTION_DETAIL_REQUIRED) == set(DEFS["motion_detail"]["required"])
    # And the pair is genuinely required, not merely documented: the schema
    # would accept the camera's two-key object if this had been copied.
    assert "sends_attempted" in DEFS["motion_detail"]["required"]
    assert "sends_acknowledged" in DEFS["motion_detail"]["required"]


# ==========================================================================
# PRODUCER tests: brain to body (the brain builds, the schema validates)
# ==========================================================================


def test_producer_hello() -> None:
    check(v2.build_hello("hexapod-gx10-1", "b41f0c2e9a77", "reachy", ts=TS),
          direction="out")


def test_producer_user_message_ack() -> None:
    check(v2.build_user_message_ack("m1", RUN, ts=TS), direction="out")
    # The gate-dropped turn: a null run id is the only frame it gets.
    check(v2.build_user_message_ack("m1", None, ts=TS), direction="out")


def test_producer_assistant_delta() -> None:
    check(v2.build_assistant_delta(RUN, 0, "Hi there. ", ts=TS), direction="out")


def test_producer_run_state() -> None:
    for state in ("final", "silent", "aborted", "error"):
        check(v2.build_run_state(RUN, state, "", ts=TS), direction="out")
    check(v2.build_run_state(RUN, "aborted", "stall-timeout", ts=TS), direction="out")


def test_producer_mood() -> None:
    check(v2.build_mood("curious", 0.62, 0.31, 0.44, ts=TS), direction="out")
    check(v2.build_mood(None, 0.0, 0.0, 0.0, ts=TS), direction="out")


def test_producer_mute_and_beeps() -> None:
    check(v2.build_mute(False, ts=TS), direction="out")
    check(v2.build_beeps(True, ts=TS), direction="out")


def test_producer_volume() -> None:
    """4.14, added 2026-09-15. Both ends of the range and the knob's default."""
    for level in (v2.VOLUME_MIN, 10, v2.DEFAULT_VOLUME_LEVEL, v2.VOLUME_MAX):
        frame = check(v2.build_volume(level, ts=TS), direction="out")
        assert frame["level"] == level
        assert isinstance(frame["level"], int) and not isinstance(frame["level"], bool)


def test_producer_conversation() -> None:
    """4.15, task 363. Exactly true, false or null; anything else is null."""
    for value in (True, False, None):
        assert check(v2.build_conversation(value, ts=TS), direction="out")[
            "conversation"] is value
    assert v2.build_conversation(1, ts=TS)["conversation"] is None
    assert fails({"type": "conversation", "ts": TS})
    assert fails({"type": "conversation", "ts": TS, "conversation": "false"})


def test_producer_sfx_levels() -> None:
    """4.16, brief 536. Three numbers 0-4; the builder refuses, never clamps."""
    frame = check(v2.build_sfx_levels(0.5, 1, 4.0, ts=TS), direction="out")
    assert (frame["beep"], frame["chirp"], frame["thinking"]) == (0.5, 1.0, 4.0)
    assert isinstance(frame["chirp"], float)
    for bad in (4.1, -0.1, True, "1", float("nan")):
        with pytest.raises(ValueError):
            v2.build_sfx_levels(1.0, bad, 1.0, ts=TS)
    assert fails({"type": "sfx_levels", "ts": TS, "beep": 1.0, "chirp": 1.0})
    assert fails({"type": "sfx_levels", "ts": TS, "beep": 1.0, "chirp": 5, "thinking": 1})
    status = bf.status(app_version="0.8.20", uptime_s=1.0,
                       sfx_levels={"beep": 1.0, "chirp": 0.5, "thinking": 2.0})
    check(status, direction="in")
    assert v2.parse(status).data["sfx_levels"] == {"beep": 1.0, "chirp": 0.5, "thinking": 2.0}
    assert v2.parse(bf.status(app_version="0.8.19", uptime_s=1.0)).data["sfx_levels"] is None


def test_consumer_sfx_levels_is_absolute_state() -> None:
    """4.16. The brain's real frame through the body's real applier."""
    s = state()
    assert s.sfx_levels is None
    assert bf.apply(s, v2.build_sfx_levels(0.25, 1.0, 3.0, ts=TS)) is True
    assert s.sfx_levels == {"beep": 0.25, "chirp": 1.0, "thinking": 3.0}
    assert bf.apply(s, {"type": "sfx_levels", "ts": TS, "beep": -1, "chirp": 0.5}) is True
    assert s.sfx_levels == {"beep": 0.25, "chirp": 0.5, "thinking": 3.0}


def test_producer_volume_default_is_the_console_knobs_own_default() -> None:
    """The converge push's level and the console's slider are one number.

    Two declarations of 70 that could drift would be a robot that boots at a
    level the console never shows, with nothing to see: the store row is absent
    on a fresh box exactly when nobody has touched the slider, which is exactly
    when the two would disagree and nobody would be looking.
    """
    from brain.console import knobs as knobmod

    spec = next(s for s in knobmod.CATALOGUE if s.name == "robot.volume")
    assert spec.value == v2.DEFAULT_VOLUME_LEVEL
    assert (spec.min, spec.max) == (v2.VOLUME_MIN, v2.VOLUME_MAX)
    assert spec.type == "int"


def test_producer_rest() -> None:
    check(v2.build_rest(0.35, False, "stir", "overheard", ts=TS), direction="out")
    check(v2.build_rest(0.0, False, None, "", ts=TS), direction="out")


def test_producer_session_reset() -> None:
    """4.9 / ambiguity 1: both boundaries announce themselves now."""
    for reason in v2.RESET_REASONS:
        check(v2.build_session_reset(reason, ts=TS), direction="out")


def test_producer_gaze_all_three_shapes() -> None:
    check(v2.build_gaze_target(yaw_deg=-12.4, pitch_deg=3.1, frame_ts=FRAME_TS,
                               ttl_ms=400, track_id=17, label="ryan",
                               confidence=0.87,
                               image={"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11},
                               ts=TS), direction="out")
    check(v2.build_gaze_release(ts=TS), direction="out")
    check(v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120_000, ts=TS),
          direction="out")
    check(v2.build_gaze_hold_release(ts=TS), direction="out")


def test_producer_look_at() -> None:
    for kind in v2.LOOK_KINDS:
        check(v2.build_look_at(yaw_deg=24.0, pitch_deg=-3.0, kind=kind,
                               label="ryan", hold_ms=2500, ts=TS), direction="out")


def test_producer_sfx_and_emotion() -> None:
    check(v2.build_sfx("thinking", run_id=RUN, ts=TS), direction="out")
    check(v2.build_sfx("thinking", stop=True, ts=TS), direction="out")
    check(v2.build_emotion("curious", 0.6, run_id=RUN, ts=TS), direction="out")
    check(v2.build_emotion(None, 0.0, ts=TS), direction="out")


def test_producer_base_state() -> None:
    check(v2.build_base_state(False, None, ts=TS), direction="out")
    check(v2.build_base_state(True, 91.5, ts=TS), direction="out")


# ==========================================================================
# CONSUMER tests: the brain consumes what the body sent
# ==========================================================================


def test_consumer_chat_send() -> None:
    parsed = v2.parse(bf.chat_send("hello", client_msg_id="m1", speaker="speaker_0",
                                   speaker_epoch="aosc-7f3a", ts=TS))
    assert parsed == v2.Inbound("chat.send", {
        "text": "hello", "speaker": "speaker_0", "speaker_epoch": "aosc-7f3a",
        "client_msg_id": "m1", "system_context": None, "supersedes_run_id": None,
    })


def test_consumer_chat_abort_maps_every_closed_reason_to_a_cause() -> None:
    """3.2: the point of closing the set is that `why.WHY_BODY_ABORT` stops
    being the answer. Every v2 reason must survive normalisation."""
    from brain.turn import why

    for reason in v2.ABORT_REASONS:
        parsed = v2.parse(bf.chat_abort(RUN, reason, ts=TS))
        assert parsed is not None
        assert parsed.data["reason"] == reason
    # And the v1 body's two spellings still land, for as long as the old app
    # is the way back.
    assert v2.normalise_abort_reason("superseded-merge") == "superseded_merge"
    assert v2.normalise_abort_reason("user") is None
    assert v2.normalise_abort_reason(None) is None
    # None is `why`'s "the body asked and did not say why", which is exactly
    # the row a v2 body never writes.
    assert why.abort_why(None, origin=why.ORIGIN_BODY) == why.WHY_BODY_ABORT


def test_consumer_chat_overheard() -> None:
    parsed = v2.parse(bf.chat_overheard("did you feed the cat", speaker="speaker_1"))
    assert parsed is not None and parsed.data["text"] == "did you feed the cat"


def test_consumer_chat_bind_requires_the_epoch() -> None:
    """3.4: v2 requires it, because a bare tag names a different person within
    the hour (task 34 Part C)."""
    parsed = v2.parse(bf.chat_bind("speaker_0", "ryan", "aosc-7f3a", ts=TS))
    assert parsed is not None
    assert parsed.data["speaker_epoch"] == "aosc-7f3a"
    # The seen-to-fail half: a bare tag is ignored and nothing is written.
    assert v2.parse({"type": "chat.bind", "speaker": "speaker_0", "label": "ryan"}) is None


def test_consumer_pose() -> None:
    parsed = v2.parse(bf.pose(-8.0, 2.5, True, ts=TS))
    assert parsed is not None
    assert parsed.data["yaw_deg"] == -8.0
    assert parsed.data["pitch_deg"] == 2.5
    assert parsed.data["moving"] is True


def test_consumer_touch() -> None:
    parsed = v2.parse(bf.touch("head", False, held_ms=420))
    assert parsed is not None
    assert parsed.data == {"sensor": "head", "touched": False, "held_ms": 420}


def test_consumer_imu_event() -> None:
    parsed = v2.parse(bf.imu_event("tilt", 24.0))
    assert parsed is not None and parsed.data == {"event": "tilt", "magnitude": 24.0}


def test_consumer_playback() -> None:
    parsed = v2.parse(bf.playback("position", run_id=RUN, samples_played=91_200,
                                  sample_rate=24_000, clauses_played=2,
                                  text_played="Hi there."))
    assert parsed is not None
    assert parsed.data["samples_played"] == 91_200
    assert parsed.data["clauses_played"] == 2
    assert parsed.data["text_played"] == "Hi there."


def test_consumer_playback_reads_an_absent_position_source_as_unread() -> None:
    """3.8, CHANGE-LOG 2026-09-15. The addition's consumer half, and the rule
    that makes it safe: a body older than the change says nothing about where
    its position came from, and **that silence must not read as the trusted
    source**. `unread`, never `device`."""
    built = bf.playback("position", run_id=RUN, samples_played=91_200,
                        sample_rate=24_000, position_source="device")
    assert v2.parse(built).data["position_source"] == "device"
    older = {k: v for k, v in built.items() if k != "position_source"}
    assert v2.parse(older).data["position_source"] == "unread"
    strange = {**built, "position_source": "dac"}
    assert v2.parse(strange).data["position_source"] == "unread", (
        "a value outside the four is read the way `_fault` reads one: as the "
        "answer that claims nothing")


def test_consumer_speaker_report() -> None:
    """3.11's consumer half: every count reaches the brain as the body sent
    it, and `run_id` is on the parsed data because it is the join."""
    parsed = v2.parse(bf.speaker_report(end_reason="drained",
                                        **SPEAKER_REPORT_FIELDS))
    assert parsed is not None
    assert parsed.data["run_id"] == RUN
    assert parsed.data["underruns"] == 2
    assert parsed.data["filler_dropped_samples"] == 4800
    assert parsed.data["buffered_max"] == 8192
    assert parsed.data["behind_ms"] == 412.0
    assert parsed.data["end_reason"] == "drained"


def test_consumer_speaker_report_refuses_an_end_reason_it_cannot_read() -> None:
    """The same rule `position_source` follows, and here it decides whether a
    duration is a measurement: a value outside the closed THREE becomes `None`,
    never `drained`. A row claiming `drained` for a body that said something
    else would make `behind_ms` read as a measurement when it is a bound."""
    built = bf.speaker_report(end_reason="deadline", **SPEAKER_REPORT_FIELDS)
    assert v2.parse(built).data["end_reason"] == "deadline"
    assert v2.parse({**built, "end_reason": "stopped"}).data["end_reason"] is None
    older = {k: v for k, v in built.items() if k != "end_reason"}
    assert v2.parse(older).data["end_reason"] is None
    # body 0.8.4's third member, READ now rather than dropped to `None`. For
    # one build this asserted the opposite -- that the row survived with every
    # delta and only the label was lost -- as the receipt for an owed
    # brain-side change. The change landed in the same commit set as the
    # deploy, so no barge row was ever written unlabelled, and this assertion
    # failing is what brought the edit here.
    cancelled = bf.speaker_report(end_reason="cancelled",
                                  **SPEAKER_REPORT_FIELDS)
    parsed = v2.parse(cancelled)
    assert parsed is not None
    assert parsed.data["end_reason"] == "cancelled"
    assert parsed.data["cleared_samples"] == 0
    assert parsed.data["run_id"] == RUN
    # The refusal rule itself is unchanged and still closed: a fourth value is
    # still `None`, which is what keeps `behind_ms` honest -- on a `cancelled`
    # row it is not a drain measurement at all.
    assert v2.parse({**cancelled, "end_reason": "flushed"}).data["end_reason"] is None


def test_consumer_speaker_report_survives_a_partial_or_malformed_record() -> None:
    """A record is never worth the socket. Contract 2.2 and invariant 12: a
    frame the brain cannot read is ignored, not fatal -- so a half-written
    record, or one whose counts arrived as strings through some proxy, parses
    to zeros and writes one honest row instead of raising on the receive loop.
    """
    bare = {"type": "speaker_report", "ts": TS}
    parsed = v2.parse(bare)
    assert parsed is not None
    assert parsed.data["underruns"] == 0
    assert parsed.data["behind_ms"] == 0.0
    assert parsed.data["run_id"] is None
    assert parsed.data["end_reason"] is None

    junk = {"type": "speaker_report", "ts": TS, "run_id": RUN,
            "underruns": "lots", "buffered_max": None, "behind_ms": [1],
            "clears": {"a": 1}, "end_reason": 7}
    parsed = v2.parse(junk)
    assert parsed is not None
    assert parsed.data["underruns"] == 0
    assert parsed.data["buffered_max"] == 0
    assert parsed.data["behind_ms"] == 0.0
    assert parsed.data["clears"] == 0
    assert parsed.data["end_reason"] is None


def test_consumer_sensors_keeps_a_null_doa_null() -> None:
    """3.9: a null is the honest value; a zero would be a bearing."""
    parsed = v2.parse(bf.sensors(battery_pct=78.0))
    assert parsed is not None and parsed.data["doa_deg"] is None


def test_consumer_status_reads_an_unlooked_field_as_unknown_not_ok() -> None:
    """3.10: a checker that has not run must not report health."""
    parsed = v2.parse(bf.status(app_version="0.1.0", uptime_s=1.0))
    assert parsed is not None
    assert parsed.data["camera"] == parsed.data["audio"] == parsed.data["motion"] == "unknown"
    # And a garbage value falls to `unknown`, never to `ok`.
    bad = dict(bf.status(app_version="0.1.0", uptime_s=1.0))
    bad["camera"] = "fine"
    assert v2.parse(bad).data["camera"] == "unknown"


def test_consumer_status_camera_detail_absent_reads_as_none_not_as_zero() -> None:
    """3.10, CHANGE-LOG 2026-09-14, the consumer's half of the absent case.

    The effect asserted is that the brain can tell "I have no camera" from
    "my camera is fine": `None` and `{"faults": 0}` are different values and
    must stay different, because a brain that collapsed them would read a
    body that has never looked as a body that looked and found nothing wrong.
    """
    absent = v2.parse(bf.status(app_version="0.1.0", uptime_s=1.0))
    assert absent is not None and absent.data["camera_detail"] is None

    clean = v2.parse(
        bf.status(app_version="0.1.0", uptime_s=1.0, camera="ok",
                  camera_detail={"faults": 0, "last_fault": None})
    )
    assert clean.data["camera_detail"] == {"faults": 0, "last_fault": None}


def test_consumer_status_camera_detail_present_reaches_the_brain_intact() -> None:
    """3.10: the count and the words, and health STILL comes from `camera`."""
    parsed = v2.parse(
        bf.status(app_version="0.1.0", uptime_s=1.0, camera="fault",
                  camera_detail=CAMERA_DETAIL)
    )
    assert parsed is not None
    assert parsed.data["camera"] == "fault"
    assert parsed.data["camera_detail"]["faults"] == 2
    assert parsed.data["camera_detail"]["last_fault"].startswith("jpeg_sink: ")
    assert parsed.data["camera_detail"]["branches"]["jpeg_sink"]["stalled"] is True


#: THE DISCRIMINATOR FOR THE ABSENT CASE, and it is already on the frame:
#: `status.app_version` (`body/frames.py:616`, set from `shell/app.py:894`'s
#: `self.version`). `HEAD_SPEED_SINCE` is the brain reader's own constant,
#: imported rather than retyped, and `tests/rules/test_body_telemetry.py`
#: pins it against `body.__version__`.
PRE_BUDGET_VERSION = "0.8.2"


def _reader(frame: dict) -> dict:
    """The brain's `/health` reading of one status frame.

    `BodyTelemetry(None)`: `note_status` writes no row, so no store is
    needed. The reader is fed `v2.parse`'s output, which is the same thing
    `brain/body/server.py`'s `status` branch does.
    """
    sink = BodyTelemetry(None, clock=lambda: 1_000.0)
    parsed = v2.parse(frame)
    assert parsed is not None
    sink.note_status(parsed.data)
    detail = sink.motion_detail()
    assert detail is not None
    return detail


def test_consumer_status_head_speed_reaches_the_brain_intact_or_is_absent() -> None:
    """3.10, CHANGE-LOG 2026-10-06, the consumer's half, in both states.

    The effect asserted is that the brain can tell "this body has no head
    budget" from "this body's budget has refused nothing": the key missing
    and the key present with zeros are different readings and must stay
    different. And health still comes from `motion` -- nothing about the
    budget is derived here.

    SPLIT 2026-10-06, task 145's reader, on gx10-2's catch. This test was
    written the day the field landed, while `head_speed` was optional on
    EVERY body, so its "or is absent" arm was unconditional -- and an
    unconditional absent arm **passes for ever the day `budget.py:305` stops
    writing `leased_ticks`**. It had become the pin behind a load-bearing
    field, and it could not go red for the failure it was guarding.

    The arm is now QUALIFIED BY THE VERSION THE FRAME CARRIES. Below
    `HEAD_SPEED_SINCE` the key is honestly absent -- an older Pi has no
    budget to report -- and that is this test, now driven with a
    `PRE_BUDGET_VERSION` frame instead of the `0.1.0` placeholder every other
    test in this file uses. At or above it, absence is a FAULT and belongs to
    `test_consumer_status_head_speed_absent_from_a_budget_bearing_body_is_a_fault`
    below, which is the arm that can now go red.
    """
    old_body = bf.status(app_version=PRE_BUDGET_VERSION, uptime_s=1.0,
                         motion="ok",
                         motion_detail={"faults": 0, "last_fault": None,
                                        "sends_attempted": 9,
                                        "sends_acknowledged": 9})
    nobudget = v2.parse(old_body)
    assert nobudget is not None
    assert "head_speed" not in nobudget.data["motion_detail"]
    # ...AND THE ABSENCE IS NOT CALLED A FAULT, which is what makes this the
    # contract's honest arm rather than its silent one.
    honest = _reader(old_body)
    assert honest["head_speed_expected"] is False
    assert honest["head_speed_missing"] is False

    parsed = v2.parse(
        bf.status(app_version=HEAD_SPEED_SINCE, uptime_s=1.0, motion="ok",
                  motion_detail={**MOTION_DETAIL, "head_speed": HEAD_SPEED})
    )
    assert parsed is not None
    assert parsed.data["motion_detail"]["head_speed"] == HEAD_SPEED
    # The health flag is unchanged by a cap that is refusing.
    assert parsed.data["motion"] == "ok"


def test_consumer_status_head_speed_absent_from_a_budget_bearing_body_is_a_fault() -> None:
    """THE ARM THE DISJUNCTION ABOVE COULD NOT FAIL ON. Split 2026-10-06.

    `test_consumer_status_head_speed_reaches_the_brain_intact_or_is_absent`
    was an `or`: present-and-intact OR absent. The second half held for any
    body, so the day `body/motion/motion/budget.py`'s `detail()` stopped
    writing `leased_ticks` -- or the day the manager stopped attaching
    `MotionHealth.head_budget` -- the contract test would have gone on
    passing, for ever, on the arm that no longer meant anything. The field is
    not optional any more in the sense that matters: two of the body's
    one-shot gestures run UNCAPPED under a counted `speed_cap_lease`
    (`LookVoice("left")` at 125.75 deg/s, `ConfusedShakeVoice` at
    335.43 deg/s, both measured) and THE ENTIRE JUSTIFICATION FOR THAT HOLE
    IS THAT IT IS COUNTED.

    So the two absences are separated here, and this is the one that can go
    red: a body reporting `HEAD_SPEED_SINCE` or newer and sending no
    `head_speed`. Seen to go red by reverse-applying the version test in
    `BodyTelemetry._head_speed_expected`.
    """
    frame = bf.status(app_version=HEAD_SPEED_SINCE, uptime_s=1.0, motion="ok",
                      motion_detail={"faults": 0, "last_fault": None,
                                     "sends_attempted": 9,
                                     "sends_acknowledged": 9})
    parsed = v2.parse(frame)
    assert parsed is not None
    # The wire is as the wire is -- v2 invents nothing. The fault is not that
    # the key is missing from the frame; it is that the brain must SAY SO.
    assert "head_speed" not in parsed.data["motion_detail"]

    detail = _reader(frame)
    assert detail["head_speed_expected"] is True
    assert detail["head_speed_missing"] is True, (
        f"a body reporting {HEAD_SPEED_SINCE} sent no head_speed and /health "
        "did not call it a fault: the counted lease on "
        "LookVoice/ConfusedShakeVoice is unjustified for as long as this "
        "reads clean"
    )
    assert "head_speed" not in detail

    # And the HEALTHY reading of the same body is the other value, so the
    # assertion above is known to be about the absence and not about a field
    # that is always true.
    live = _reader(
        bf.status(app_version=HEAD_SPEED_SINCE, uptime_s=1.0, motion="ok",
                  motion_detail={**MOTION_DETAIL, "head_speed": HEAD_SPEED})
    )
    assert live["head_speed_expected"] is True
    assert live["head_speed_missing"] is False
    assert live["head_speed"]["leased_ticks"] == HEAD_SPEED["leased_ticks"]
    # The denominator travels with it, on this surface too.
    assert live["head_speed"]["moving_ticks"] == HEAD_SPEED["moving_ticks"]


def test_a_newer_body_than_the_budget_still_owes_the_counters() -> None:
    """The split's arm must not be a single-version equality.

    `HEAD_SPEED_SINCE` is a FLOOR, not a match: body 0.8.9 and 0.9.0 ship the
    budget too, and a version compare spelled `==` would hand every future
    body the honest-absence arm and put the dead disjunction straight back.

    `0.8.10` (task 156, 2026-10-12) is the DISCRIMINATING row and is why it is
    in this list: it is the first version whose STRING order disagrees with
    its numeric order against the floor -- `"0.8.10" >= "0.8.8"` is **False**
    while `(0, 8, 10) >= (0, 8, 8)` is True. A reader that compared the
    version as text would, on this exact version and no earlier one, decide
    the live robot is older than the budget and stop expecting the head-speed
    counters at all -- a surface going quiet on a version bump, with nothing
    failing. `_version_tuple` parses to ints, which is what makes this pass;
    the row exists so that stays true.
    """
    for version in ("0.8.9", "0.8.10", "0.9.0", "1.0.0"):
        detail = _reader(
            bf.status(app_version=version, uptime_s=1.0, motion="ok",
                      motion_detail={"faults": 0, "last_fault": None,
                                     "sends_attempted": 9,
                                     "sends_acknowledged": 9})
        )
        assert detail["head_speed_expected"] is True, version
        assert detail["head_speed_missing"] is True, version


def test_consumer_status_a_malformed_motion_detail_drops_head_speed_too() -> None:
    """3.10: malformed reads as None, never as zero -- including the budget.

    `_motion_detail` returns None for an object missing a required key, and
    that must take `head_speed` with it. A brain that kept a budget object
    out of a frame it had otherwise rejected would be reading one half of a
    message it had decided not to trust.
    """
    raw = bf.status(app_version="0.1.0", uptime_s=1.0, motion="ok",
                    motion_detail={**MOTION_DETAIL, "head_speed": HEAD_SPEED})
    # Seen to pass first, so the assertion below is known to be about the
    # removed key and not about the fixture.
    assert v2.parse(raw).data["motion_detail"]["head_speed"] == HEAD_SPEED
    raw["motion_detail"] = {k: v for k, v in raw["motion_detail"].items()
                            if k != "sends_acknowledged"}
    assert v2.parse(raw).data["motion_detail"] is None


def test_consumer_status_motion_detail_absent_reads_as_none_not_as_zero() -> None:
    """3.10, CHANGE-LOG 2026-09-14, the consumer's half of the absent case."""
    absent = v2.parse(bf.status(app_version="0.1.0", uptime_s=1.0))
    assert absent is not None and absent.data["motion_detail"] is None

    fresh = v2.parse(
        bf.status(app_version="0.1.0", uptime_s=1.0, motion="ok",
                  motion_detail={"faults": 0, "last_fault": None,
                                 "sends_attempted": 0, "sends_acknowledged": 0})
    )
    assert fresh.data["motion_detail"]["sends_attempted"] == 0


def test_consumer_status_motion_detail_present_reaches_the_brain_intact() -> None:
    """3.10: the pair and the words, and health STILL comes from `motion`."""
    parsed = v2.parse(
        bf.status(app_version="0.1.0", uptime_s=1.0, motion="fault",
                  motion_detail=MOTION_DETAIL)
    )
    assert parsed is not None
    assert parsed.data["motion"] == "fault"
    assert parsed.data["motion_detail"]["sends_attempted"] == 1841
    assert parsed.data["motion_detail"]["sends_acknowledged"] == 12
    assert parsed.data["motion_detail"]["last_fault"].startswith("set_target: ")
    assert parsed.data["motion_detail"]["stalled"]["send"] is True
    assert parsed.data["motion_detail"]["rt"] == "SCHED_RR 40"


def test_consumer_a_malformed_motion_detail_reads_as_none_never_as_healthy() -> None:
    """The same rule `_fault` follows, plus one the camera does not need.

    The last case is the one worth having: `acknowledged` greater than
    `attempted` is not a healthy robot with an odd number in it, it is a
    producer that has miscounted, and the one thing every reader will do with
    this object is compare those two.
    """
    for bad in ({}, {"faults": 1, "last_fault": None},
                {"faults": 1, "last_fault": None, "sends_attempted": 3},
                {"faults": 1, "last_fault": None, "sends_attempted": 3,
                 "sends_acknowledged": -1},
                {"faults": 1, "last_fault": None, "sends_attempted": 3,
                 "sends_acknowledged": True},
                {"faults": 1, "last_fault": None, "sends_attempted": "3",
                 "sends_acknowledged": 3},
                {"faults": 1, "last_fault": None, "sends_attempted": 3,
                 "sends_acknowledged": 4},
                "not an object", 7):
        frame = dict(bf.status(app_version="0.1.0", uptime_s=1.0, motion="fault"))
        frame["motion_detail"] = bad
        assert v2.parse(frame).data["motion_detail"] is None, bad


def test_consumer_a_malformed_camera_detail_reads_as_none_never_as_healthy() -> None:
    """The same rule `_fault` follows: the brain must not be able to conclude
    "the camera is fine" from a frame that did not say so."""
    for bad in ({}, {"faults": 2}, {"last_fault": "x"}, {"faults": -1, "last_fault": None},
                {"faults": True, "last_fault": None}, {"faults": "2", "last_fault": None},
                {"faults": 1, "last_fault": 7}, "not an object", 3):
        frame = dict(bf.status(app_version="0.1.0", uptime_s=1.0, camera="fault"))
        frame["camera_detail"] = bad
        assert v2.parse(frame).data["camera_detail"] is None, bad


def test_consumer_the_brain_ignores_an_unknown_inbound_type() -> None:
    """Invariant 12, and 6.4 for the non-object case."""
    assert v2.parse({"type": "chat.nope", "text": "x"}) is None
    assert v2.parse("not an object") is None
    assert v2.parse(None) is None


# ==========================================================================
# CONSUMER tests: the body consumes what the brain sent
# ==========================================================================


def state(brain_id: str | None = "hexapod-gx10-1") -> bf.BodyState:
    s = bf.BodyState()
    if brain_id is not None:
        s.expect(brain_id)
    return s


def test_consumer_hello_accepts_the_brain_it_expects() -> None:
    s = state()
    assert bf.apply(s, v2.build_hello("hexapod-gx10-1", "b41f0c2e9a77", "reachy", ts=TS))
    assert s.brain_id == "hexapod-gx10-1"
    assert s.instance_id == "b41f0c2e9a77"
    assert s.session_id == "reachy"


def test_consumer_hello_refuses_another_brain_which_is_the_task_09_incident() -> None:
    """2.0. On 2026-09-06 a stale `.env` handed the robot's body to a
    different brain on this LAN for ~90 s, accepted with no credential asked
    for on either end (results 09, finding 15). This is the branch that
    refuses it."""
    s = state()
    with pytest.raises(bf.IdentityRefused):
        bf.apply(s, v2.build_hello("some-other-brain", "aaaa", "reachy", ts=TS))
    assert s.brain_id is None  # nothing was adopted


def test_consumer_hello_refuses_a_v1_brain() -> None:
    s = state()
    stale = dict(v2.build_hello("hexapod-gx10-1", "aaaa", "reachy", ts=TS))
    stale["protocol"] = "body/1"
    with pytest.raises(bf.IdentityRefused):
        bf.apply(s, stale)


def test_consumer_a_new_instance_id_drops_per_run_state() -> None:
    """2.0: `instance_id` is how the body learns the brain restarted."""
    s = state()
    bf.apply(s, v2.build_hello("hexapod-gx10-1", "one", "reachy", ts=TS))
    s.run_text[RUN] = "half a reply"
    s.pending["m1"] = None
    bf.apply(s, v2.build_hello("hexapod-gx10-1", "two", "reachy", ts=TS))
    assert s.run_text == {} and s.pending == {}


def test_consumer_user_message_ack_ignores_an_id_it_has_no_send_for() -> None:
    """6.7. The brain's own turns carry real ids (`presence:46130`), so a
    loose match would resolve somebody else's send."""
    s = state()
    s.pending["m1"] = None
    assert bf.apply(s, v2.build_user_message_ack("presence:46130", RUN, ts=TS))
    assert s.pending == {"m1": None}
    assert bf.apply(s, v2.build_user_message_ack(None, RUN, ts=TS))
    assert s.pending == {"m1": None}
    assert bf.apply(s, v2.build_user_message_ack("m1", RUN, ts=TS))
    assert s.pending == {"m1": RUN}


def test_consumer_assistant_delta_accumulates_and_run_state_drops_it() -> None:
    s = state()
    bf.apply(s, v2.build_assistant_delta(RUN, 0, "Hi ", ts=TS))
    bf.apply(s, v2.build_assistant_delta(RUN, 1, "there.", ts=TS))
    assert s.run_text[RUN] == "Hi there."
    bf.apply(s, v2.build_run_state(RUN, "final", "", ts=TS))
    assert RUN not in s.run_text


def test_consumer_run_state_for_a_run_the_body_never_saw_is_not_an_error() -> None:
    """Ambiguity 10 / invariant 13: a queue-age-cap terminal is the first and
    only frame for its id."""
    s = state()
    assert bf.apply(s, v2.build_run_state("rdeadbeef0123", "aborted", "queue-age-cap", ts=TS))


def test_consumer_mood_mute_beeps_rest_are_absolute_state() -> None:
    s = state()
    bf.apply(s, v2.build_mood("curious", 0.62, 0.31, 0.44, ts=TS))
    bf.apply(s, v2.build_mute(True, ts=TS))
    bf.apply(s, v2.build_beeps(False, ts=TS))
    bf.apply(s, v2.build_rest(0.35, False, "stir", "overheard", ts=TS))
    assert s.mood == ("curious", 0.62)
    assert s.muted is True
    assert s.beeps_enabled is False
    assert s.rest == (0.35, False, "stir", "overheard")


def test_consumer_volume_is_absolute_state_and_reaches_the_body() -> None:
    """4.14. The brain's real frame through the body's real consumer."""
    s = state()
    assert s.volume == bf.DEFAULT_VOLUME_LEVEL == 100
    assert bf.apply(s, v2.build_volume(10, ts=TS)) is True
    assert s.volume == 10
    assert bf.apply(s, v2.build_volume(0, ts=TS)) is True
    assert s.volume == 0


def test_consumer_conversation_is_acted_on_and_moves_no_gaze_state() -> None:
    """4.15. The brain's real frame through the body's real applier: taken,
    and nothing in `BodyState` moves -- it is not 4.10.2's release."""
    s = state()
    assert bf.apply(s, v2.build_gaze_target(yaw_deg=1.0, pitch_deg=0.0, frame_ts=TS,
                                            ttl_ms=400, ts=TS, track_id=7)) is True
    before = (s.target, s.hold, s.local_tracker_suppressed)
    for value in (True, False, None):
        frame = v2.build_conversation(value, ts=TS)
        assert bf.apply(s, frame) is True
        assert bf.conversation_value(frame) == ("ok", value)
    assert (s.target, s.hold, s.local_tracker_suppressed) == before


def test_consumer_a_malformed_volume_keeps_the_last_good_level() -> None:
    """4.14, and the asymmetry with `beeps` is the point.

    `beeps` fails OPEN on a malformed frame because the worst it can do is
    silence a robot that was told nothing. A volume that failed open to 0 would
    take the robot's voice away with `/status` still reporting audio `ok`, so a
    level that is not an integer in range leaves the last good level standing.
    """
    s = state()
    bf.apply(s, v2.build_volume(40, ts=TS))
    for bad in ("loud", None, 4.5, True, [40]):
        assert bf.apply(s, {"type": "volume", "ts": TS, "level": bad}) is True
        assert s.volume == 40, bad
    # absent entirely, which is what an older brain would send
    assert bf.apply(s, {"type": "volume", "ts": TS}) is True
    assert s.volume == 40


def test_consumer_a_malformed_rest_reads_as_awake() -> None:
    """4.8, carried from v1: the body lifts rather than pinning asleep."""
    s = state()
    bf.apply(s, {"type": "rest", "ts": TS, "depth": "deep", "resting": True,
                 "event": None, "reason": ""})
    assert s.rest is not None and s.rest[0] == 0.0


def test_consumer_session_reset_drops_every_per_run_thing() -> None:
    """4.9: the one moment at which every run id the body holds is dead."""
    s = state()
    s.run_text[RUN] = "half"
    s.pending["m1"] = RUN
    bf.apply(s, v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120_000, ts=TS))
    bf.apply(s, v2.build_sfx("thinking", ts=TS))
    assert bf.apply(s, v2.build_session_reset("daily", ts=TS))
    assert s.run_text == {} and s.pending == {}
    assert s.hold is None and s.local_tracker_suppressed is False
    assert s.sfx_playing == set()
    assert s.resets == 1


# ---------------------------------------------------------------- gaze, 4.10


def test_consumer_gaze_target_lands_with_both_coordinate_systems() -> None:
    s = state()
    bf.apply(s, v2.build_gaze_target(yaw_deg=-12.4, pitch_deg=3.1, frame_ts=FRAME_TS,
                                     ttl_ms=400, track_id=17, label="ryan",
                                     image={"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11},
                                     ts=TS))
    assert s.target is not None
    assert (s.target.yaw_deg, s.target.pitch_deg) == (-12.4, 3.1)
    # 4.10.1: `image` rides along so a body WITH a local tracker and a body
    # WITHOUT one both work from one frame.
    assert s.target.image == {"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11}
    assert s.target.track_id == 17 and s.target.label == "ryan"


def test_consumer_gaze_release_drops_the_target_at_once() -> None:
    s = state()
    bf.apply(s, v2.build_gaze_target(yaw_deg=1.0, pitch_deg=1.0, frame_ts=FRAME_TS,
                                     ttl_ms=400, ts=TS))
    bf.apply(s, v2.build_gaze_release(ts=TS))
    assert s.target is None


def test_consumer_gaze_hold_suppresses_the_local_tracker() -> None:
    """4.10.3, and the whole reason the hold exists. `rest` suppresses
    sound-seeking turns and idle glances but not face-following, and parks no
    pose -- task 31 C.3 could not record a person sequence because the Pi's
    own tracker panned the head during the take."""
    s = state()
    bf.apply(s, v2.build_rest(1.0, True, "settle", "quiet", ts=TS))
    assert s.local_tracker_suppressed is False, "rest must NOT suppress the tracker"
    bf.apply(s, v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120_000, ts=TS))
    assert s.local_tracker_suppressed is True
    assert s.hold is not None and s.hold.ttl_ms == 120_000


def test_consumer_a_hold_is_released_by_all_three_of_its_release_paths() -> None:
    """4.10.3: the TTL lapsing, a target arriving, or `hold: null`."""
    # 1. hold: null
    s = state()
    bf.apply(s, v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120_000, ts=TS))
    bf.apply(s, v2.build_gaze_hold_release(ts=TS))
    assert s.hold is None and s.local_tracker_suppressed is False
    # 2. a real target wins
    s = state()
    bf.apply(s, v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=120_000, ts=TS))
    bf.apply(s, v2.build_gaze_target(yaw_deg=5.0, pitch_deg=0.0, frame_ts=FRAME_TS,
                                     ttl_ms=400, ts=TS))
    assert s.hold is None and s.local_tracker_suppressed is False
    assert s.target is not None
    # 3. the TTL, with no link at all -- invariant 17, a hold ALWAYS ends
    s = state()
    bf.apply(s, v2.build_gaze_hold(yaw_deg=0.0, pitch_deg=0.0, ttl_ms=1_000, ts=TS))
    assert s.hold is not None
    assert not bf.hold_expired(s.hold, "2026-09-11T23:20:15.011Z")
    assert bf.hold_expired(s.hold, "2026-09-11T23:20:15.512Z")


def test_consumer_a_target_expires_on_its_ttl() -> None:
    s = state()
    bf.apply(s, v2.build_gaze_target(yaw_deg=1.0, pitch_deg=1.0, frame_ts=FRAME_TS,
                                     ttl_ms=400, ts=TS))
    assert s.target is not None
    assert not bf.target_expired(s.target, "2026-09-11T23:20:14.900Z")
    assert bf.target_expired(s.target, "2026-09-11T23:20:14.913Z")


def test_frame_ts_splits_perceptions_latency_from_the_links() -> None:
    """4.10.4. Measurable on the body for the first time: results 31 C.5.2
    records that the Pi serves no frame timestamp and its ETag is a counter,
    so this split needed a Pi-side change first."""
    s = state()
    bf.apply(s, v2.build_gaze_target(yaw_deg=1.0, pitch_deg=1.0, frame_ts=FRAME_TS,
                                     ttl_ms=400, ts=TS))
    assert s.target is not None
    assert bf.perception_latency_ms(s.target) == pytest.approx(32.0)
    assert bf.link_latency_ms(s.target, "2026-09-11T23:20:14.531Z") == pytest.approx(19.0)


# ------------------------------------------------------- look_at, sfx, base


def test_consumer_look_at_records_the_bearing_and_leaves_kind_to_slice_2() -> None:
    """4.11: a body that treats every `kind` as `raw` is conformant. The room
    is left on purpose (Pi-side item 14)."""
    s = state()
    bf.apply(s, v2.build_look_at(yaw_deg=24.0, pitch_deg=-3.0, kind="person",
                                 label="ryan", hold_ms=2500, ts=TS))
    assert s.last_look_at == {"yaw_deg": 24.0, "pitch_deg": -3.0, "kind": "person",
                              "label": "ryan", "hold_ms": 2500}


def test_consumer_beeps_off_makes_the_next_sfx_a_no_op() -> None:
    """4.7: the gate is on the BODY, so a body that reconnected to a brain
    that forgot still cannot make a noise it was told not to."""
    s = state()
    bf.apply(s, v2.build_beeps(False, ts=TS))
    bf.apply(s, v2.build_sfx("thinking", ts=TS))
    assert s.sfx_playing == set()
    bf.apply(s, v2.build_beeps(True, ts=TS))
    bf.apply(s, v2.build_sfx("thinking", ts=TS))
    assert s.sfx_playing == {"thinking"}
    bf.apply(s, v2.build_sfx("thinking", stop=True, ts=TS))
    assert s.sfx_playing == set()


def test_consumer_emotion_and_base_state() -> None:
    s = state()
    bf.apply(s, v2.build_emotion("curious", 0.6, run_id=RUN, ts=TS))
    bf.apply(s, v2.build_base_state(True, 91.5, ts=TS))
    assert s.emotion == ("curious", 0.6)
    assert s.base_moving is True and s.base_heading_deg == 91.5


def test_consumer_the_body_ignores_an_unknown_outbound_type() -> None:
    """Invariant 12, unchanged from v1 and relied on by every v2 addition."""
    s = state()
    assert bf.apply(s, {"type": "not_a_frame", "ts": TS}) is False
    assert bf.apply(s, "not an object") is False


# ==========================================================================
# THE DELETION RULE: a frame that neither side emits is not in the contract
# ==========================================================================


@pytest.mark.parametrize("frame_type", NEVER_ON_THE_ROBOT_SOCKET)
def test_a_dropped_frame_does_not_reach_the_robot_socket(frame_type: str) -> None:
    """Contract section 8. Four of these are v1 ROBOT frames v2 drops, on the
    evidence that no body has ever consumed them; `wake` fails in both
    directions (nothing in this brain emits one either)."""
    assert v2.reaches_robot_socket(frame_type) is False
    s = state()
    assert bf.apply(s, {"type": frame_type, "run_id": RUN}) is False
    assert s.refused == [frame_type]


@pytest.mark.parametrize("frame_type", [t for t, _ in BRAIN_TO_BODY])
def test_every_kept_frame_does_reach_the_robot_socket(frame_type: str) -> None:
    """The other direction of the same rule, so it is seen to hold both ways."""
    assert v2.reaches_robot_socket(frame_type) is True


@pytest.mark.parametrize("frame_type", NEVER_ON_THE_ROBOT_SOCKET)
def test_a_dropped_frame_is_declared_but_is_not_a_member_of_the_wire(
    frame_type: str
) -> None:
    """It keeps its shape in the schema (task 37 A.4 protects the shape) and
    loses its membership (A.3 governs delivery). Both halves, asserted."""
    assert DEFS[frame_type]["x-robot-socket"] is False
    assert frame_type not in DEFS["outbound"]["properties"]["type"]["enum"]


def test_the_brain_has_no_builder_for_a_dropped_frame() -> None:
    """`brain/body/v2.py` refuses them the way `frames.py` refuses
    `inner_voice`: by having no builder at all."""
    for frame_type in NEVER_ON_THE_ROBOT_SOCKET:
        assert not hasattr(v2, f"build_{frame_type}")


# ==========================================================================
# SEEN TO FAIL. Every rule above, run once against input that must break it.
# CLAUDE.md: "A check is seen to fail before it is trusted", both ways.
# ==========================================================================


def test_seen_to_fail_a_gaze_carrying_both_target_and_hold() -> None:
    """Invariant 16, and the schema's `oneOf` is what enforces it."""
    both = {"type": "gaze", "ts": TS, "frame_ts": FRAME_TS, "ttl_ms": 400,
            "target": {"yaw_deg": 1.0, "pitch_deg": 0.0},
            "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}}
    assert fails(both)
    # And the body refuses to guess which half was meant.
    s = state()
    assert bf.apply(s, both) is False
    assert s.hold is None and s.target is None


def test_seen_to_fail_a_gaze_target_without_a_frame_ts() -> None:
    """4.10.1: `frame_ts` is required on the target shape, because it is the
    whole of the latency split (4.10.4)."""
    no_frame_ts = {"type": "gaze", "ts": TS, "ttl_ms": 400,
                   "target": {"yaw_deg": 1.0, "pitch_deg": 0.0}}
    assert fails(no_frame_ts)


def test_seen_to_fail_a_hold_without_a_ttl() -> None:
    """Invariant 17: a hold always ends, so a hold with no deadline is not a
    frame this protocol has."""
    assert fails({"type": "gaze", "ts": TS, "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}})


def test_seen_to_fail_an_abort_reason_outside_the_closed_set() -> None:
    """3.2. Both halves: the schema refuses it, and the builder refuses it."""
    assert fails({"type": "chat.abort", "ts": TS, "run_id": RUN, "reason": "because"})
    with pytest.raises(ValueError, match="chat.abort reason"):
        bf.chat_abort(RUN, "because")
    # And the brain does not silently promote an unknown reason to a cause.
    assert v2.normalise_abort_reason("because") is None


def test_seen_to_fail_a_chat_bind_without_an_epoch() -> None:
    """3.4: v1 accepted it and resolved from `turns`; v2 does not."""
    assert fails({"type": "chat.bind", "ts": TS, "speaker": "speaker_0", "label": "ryan"})
    with pytest.raises(ValueError, match="speaker_epoch"):
        bf.chat_bind("speaker_0", "ryan", "")


def test_seen_to_fail_a_frame_missing_an_emitter_required_field() -> None:
    """The `x-emitter-required` half of `check` is the strong statement; this
    is it failing."""
    thin = dict(v2.build_hello("hexapod-gx10-1", "b41f0c2e9a77", "reachy", ts=TS))
    del thin["instance_id"]
    with pytest.raises(jsonschema.ValidationError):
        check(thin, direction="out")


def test_seen_to_fail_a_timestamp_without_milliseconds() -> None:
    """Invariant 14. `datetime.isoformat()` gives six digits or none, and
    neither is this format -- which is why `iso_ms` exists."""
    import datetime as dt

    when = dt.datetime(2026, 9, 11, 23, 20, 14, 512_000, tzinfo=dt.UTC)
    assert fails({"type": "mute", "ts": when.isoformat(), "muted": False})
    assert fails({"type": "mute", "ts": "2026-09-11T23:20:14Z", "muted": False})
    assert not fails(v2.build_mute(False, ts=v2.iso_ms(when)))


def test_seen_to_fail_a_dropped_frame_offered_to_the_robot_socket() -> None:
    """Section 8's rule, seen to refuse. A `user_message` is a real frame of
    the family and fails the WIRE schema, which is the difference between
    'declared' and 'delivered'."""
    user_message = {"type": "user_message", "run_id": RUN, "text": "hello",
                    "speaker": None, "label": None, "seq": 41, "via": "voice",
                    "trigger": "voice", "client_msg_id": "m1"}
    assert fails(user_message)  # not a member of `outbound`
    # but it is still a well-formed member of the family:
    jsonschema.Draft202012Validator({**DEFS["user_message"], "$defs": DEFS}).validate(
        user_message
    )


def test_seen_to_fail_a_status_that_claims_health_it_has_not_checked() -> None:
    """3.10: `unknown` is not `ok`, and the builder refuses a made-up state."""
    with pytest.raises(ValueError, match="status camera"):
        bf.status(app_version="0.1.0", uptime_s=1.0, camera="probably")
    assert fails({"type": "status", "ts": TS, "app_version": "0.1.0",
                  "uptime_s": 1.0, "brain_reachable": True, "camera": "probably",
                  "audio": "ok", "motion": "ok", "reconnects": 0})


def test_seen_to_fail_a_camera_detail_with_no_fault_count() -> None:
    """3.10, CHANGE-LOG 2026-09-14, seen to fail on BOTH sides.

    An object that says it is camera health and carries no fault count is
    exactly the shape of thing that passes for ever because nobody reads it,
    so the builder refuses it and the schema refuses it.
    """
    with pytest.raises(ValueError, match="camera_detail"):
        bf.status(app_version="0.1.0", uptime_s=1.0, camera="fault",
                  camera_detail={"last_fault": "jpeg_sink: stalled"})
    thin = dict(bf.status(app_version="0.1.0", uptime_s=1.0, camera="fault", ts=TS))
    thin["camera_detail"] = {"last_fault": "jpeg_sink: stalled"}
    assert fails(thin)
    # And the negative control: the same frame WITH the count validates, so
    # the failure above is about the missing key and not about the frame.
    thin["camera_detail"] = {"faults": 1, "last_fault": "jpeg_sink: stalled"}
    assert not fails(thin)


def test_seen_to_fail_a_run_state_with_a_non_terminal_state() -> None:
    """Invariant 2, unchanged from v1: `pending` and `streaming` are
    engine-internal and never reach the wire."""
    assert fails({"type": "run_state", "ts": TS, "run_id": RUN,
                  "state": "streaming", "reason": ""})


def test_seen_to_fail_a_volume_outside_the_closed_bounds() -> None:
    """4.14, seen to fail on BOTH sides and in both directions.

    A level of 250 is the shape that matters: a caller that computed one and a
    builder that clamped instead of refusing would give a robot at full volume
    with nothing in the journal.
    """
    for bad in (-1, 101, 250):
        assert fails({"type": "volume", "ts": TS, "level": bad})
        with pytest.raises(ValueError, match="volume level"):
            v2.build_volume(bad)
    # Not an integer: the schema says integer because the knob is an int knob,
    # and the builder REFUSES rather than coercing -- `int(70.5)` is 70, which
    # would validate, be one step off, and say nothing.
    assert fails({"type": "volume", "ts": TS, "level": 70.5})
    for not_a_level in ("loud", "70", 70.5, None, True, [70]):
        with pytest.raises(ValueError, match="volume level"):
            v2.build_volume(not_a_level)
    # The negative control: the same frame in range passes, so the failures
    # above are about the bound and not about the frame.
    assert not fails(v2.build_volume(70, ts=TS))


def test_seen_to_fail_a_session_reset_that_does_not_say_which_boundary() -> None:
    """4.9 / ambiguity 1: the whole addition is that it says which."""
    assert fails({"type": "session_reset", "ts": TS, "reason": "whenever"})
    with pytest.raises(ValueError, match="session_reset reason"):
        v2.build_session_reset("whenever")


# ==========================================================================
# The reconnect rules, which are the body's alone (2.4)
# ==========================================================================


def test_backoff_is_250ms_doubling_to_a_5s_cap() -> None:
    delays, current = [], None
    for _ in range(8):
        current = bf.next_backoff_s(current)
        delays.append(current)
    assert delays == [0.25, 0.5, 1.0, 2.0, 4.0, 5.0, 5.0, 5.0]


def test_a_4401_refusal_is_not_a_successful_connection() -> None:
    """2.4, from `bench/10/partB/00-token-carriers.md` section 4b: `/robot`
    accepts the socket and THEN closes it 4401, so a body with the wrong
    token sees a successful handshake and, without this rule, reconnects once
    a second for ever."""
    assert bf.is_refusal(bf.UNAUTHORIZED_CLOSE_CODE, 0.4) is True
    assert bf.is_refusal(1012, 0.4) is True       # inside the window
    assert bf.is_refusal(1012, 600.0) is False    # a real link that lived
