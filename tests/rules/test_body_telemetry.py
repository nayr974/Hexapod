"""Task 38 Part B.2: `pose`, `touch` and `imu_event` reaching the store.

THE THREE CLAIMS, EACH WITH ITS OWN SEEN-TO-FAIL

  1. `pose` lands on `state.body_pose` and perception can READ IT OVER THE
     STORE SOCKET -- proved against a real `StoreServer` under the real
     `PERCEPTION` ACL, not against an in-process store, because the socket is
     the only way perception ever touches this row.
  2. ONE LEDGER ROW PER CHANGE OF `moving`, not one per frame. The
     seen-to-fail counts what a row-per-frame writer would have produced over
     the same feed, so "it writes fewer rows" is a number and not a hope.
  3. The key both sides name is ONE constant. The seen-to-fail asks the store
     for the pre-constant spelling and gets the nothing that task 34's
     `pcm_sec` got.

WHAT IS NOT TESTED HERE, AND IT IS THE READER

  `state.body_pose` has NO READER IN THE RUNNING SYSTEM YET. Its reader is
  task 38 Part E.2 -- perception's camera-motion compensation. Everything
  below proves the row is written, is shaped as declared and is readable the
  way perception will read it; nothing below proves anybody reads it, because
  nobody does. That is recorded in `brain/body/telemetry.py`'s docstring, in
  `brain/row_keys.py` and in the results as an untested rule, per CLAUDE.md.
"""

from __future__ import annotations

import asyncio
import json
import pathlib

import brain.row_keys as bk
import jsonschema
import perception.row_keys as pk
import pytest
from brain.body import BODY_TELEMETRY_FRAMES, BodyTelemetry, dispatch, v2
from brain.body.telemetry import IMU_KIND, LEDGER_SOURCE, WRITER, body_pose_row
from brain.store import Store, StoreClient, StoreServer

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)


def _valid(frame: dict) -> dict:
    """Every frame fed to the dispatcher below is first proved conformant, so
    a test cannot pass on a frame no body could send."""
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    return frame


def pose_frame(yaw=-8.0, pitch=2.5, moving=True, ts="2026-09-14T06:00:00.100Z"):
    return _valid({"type": "pose", "ts": ts, "yaw_deg": yaw,
                   "pitch_deg": pitch, "moving": moving})


def _feed(frames, *, store, telemetry=None, session_id="reachy"):
    sink = telemetry if telemetry is not None else BodyTelemetry(store)
    for frame in frames:
        asyncio.run(dispatch(None, session_id, frame, telemetry=sink))
    return sink


def _ledger(store, event=None):
    #: TASK 112 B.6: `order="id asc"` is EXPLICIT now. It was implicit, and
    #: migration 0016's index changed what implicit means: `query` promises no
    #: default order (`docs/contracts/store.md`), the planner now prefers
    #: `ledger_source_event_id` for a `source=` filter, and its rows come back
    #: newest-first within an event. These assertions were always about the
    #: order rows were WRITTEN in, and now they say so.
    rows = [r["json"] for r in store.query(
        "ledger", where={"source": LEDGER_SOURCE}, order="id asc")]
    return [r for r in rows if event is None or r.get(bk.EVENT) == event]


# =====================================================================
# 1. the row, its shape, and the key both sides name
# =====================================================================


def test_a_pose_frame_lands_on_state_body_pose(tmp_path):
    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame()], store=store)
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_YAW_DEG] == -8.0
    assert row[bk.POSE_PITCH_DEG] == 2.5
    assert row[bk.POSE_MOVING] is True
    assert row[bk.POSE_TS] == "2026-09-14T06:00:00.100Z"
    assert row[bk.POSE_SEQ] == 1
    assert row[bk.POSE_RECEIVED_AT] > 0.0


def test_the_written_row_is_exactly_what_both_modules_declare(tmp_path):
    """The round trip, against the real writer, in both directions.

    `tests/rules/test_row_keys.py` asserts the same thing through its own
    registry; it is asserted here as well because this is the file that fails
    first when the writer changes, and the failure message names the frame.
    """
    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame()], store=store)
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert set(row) == set(bk.BODY_POSE_WRITES) == set(pk.BODY_POSE_WRITES)
    assert set(bk.BODY_POSE_READS) <= set(row)
    assert bk.BODY_POSE_STATE_KEY == pk.BODY_POSE_STATE_KEY


def test_the_wrong_spelling_of_the_key_is_seen_to_return_nothing(tmp_path):
    """SEEN TO FAIL, in task 34's exact shape.

    "Asking for a key that does not exist returns nothing, which is not the
    same as a field being empty" (CLAUDE.md). If the two modules ever spelled
    this key twice, the reader's `get` would answer `None` and a checker
    written on it would report a pose feed of zeros as a quiet success. The
    plausible misspellings are asserted to answer None so the contrast is on
    the record beside the pass.
    """
    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame()], store=store)
    assert store.get("state", bk.BODY_POSE_STATE_KEY) is not None
    for wrong in ("head_pose", "body_pose_now", "pose"):
        assert store.get("state", wrong) is None

    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    # and the field spellings, the same way
    for wrong in ("yaw", "yaw_degrees", "is_moving", "seq"):
        assert row.get(wrong) is None


@pytest.mark.asyncio
async def test_perception_can_read_the_pose_over_the_store_socket(tmp_path):
    """THE PATH PERCEPTION WILL ACTUALLY USE, under the real ACL.

    `docs/contracts/store.md`: perception writes through the brain over a unix
    socket and is the only planned client. The socket is request/reply, so the
    brain cannot push a `pose` down it -- it writes the row and perception
    asks. `acl.PERCEPTION` leaves reads unrestricted ("nothing in the store is
    a secret from a process on the same box that can already see the camera"),
    and this proves that rather than assuming it.
    """
    store = Store.open(tmp_path / "hexapod.db")
    # `await`ed, not `asyncio.run`: this test already owns a running loop.
    await dispatch(None, "reachy", pose_frame(yaw=12.5, pitch=-1.0, moving=False),
                   telemetry=BodyTelemetry(store))
    sock = tmp_path / "store.sock"
    async with StoreServer(store, sock):
        async with StoreClient(sock) as client:
            row = await client.get("state", pk.BODY_POSE_STATE_KEY)
    assert row["json"][pk.POSE_YAW_DEG] == 12.5
    assert row["json"][pk.POSE_MOVING] is False
    # every key Part E.2 is promised, present on the row that crossed
    assert set(pk.BODY_POSE_READS) <= set(row["json"])


# =====================================================================
# 2. one ledger row per CHANGE of `moving`
# =====================================================================


#: 22 frames, three transitions in them. Written as data so the two counts
#: below are read off the same feed.
FEED = (
    [pose_frame(moving=False) for _ in range(5)]
    + [pose_frame(moving=True) for _ in range(6)]
    + [pose_frame(moving=False) for _ in range(11)]
)


def test_one_row_per_change_and_not_one_per_frame(tmp_path):
    """Claim 2, with the number a row-per-frame writer would have produced.

    At the contract's 10 Hz a row per frame is 36,000 ledger rows an hour for
    a head that did not move. What is worth keeping is the edge: contract 3.5
    says the completion "matters more than the rate", and a completion IS a
    `moving` false edge.
    """
    store = Store.open(tmp_path / "hexapod.db")
    sink = _feed(FEED, store=store)
    rows = _ledger(store, bk.BODY_POSE_EVENT)

    # SEEN TO FAIL: what one row per frame would have been, on this same feed.
    assert len(FEED) == 22
    assert len(rows) == 3 != len(FEED)
    assert sink.poses == 22 and sink.pose_edges == 3

    assert [r[bk.POSE_MOVING] for r in rows] == [False, True, False]
    # the first pose of a process is a transition from "unknown" and is
    # recorded once, so the ledger always has a state to read an edge against
    assert rows[0]["was_moving"] is None
    assert rows[1]["was_moving"] is False
    assert [r[bk.POSE_SEQ] for r in rows] == [1, 6, 12]


def test_a_move_that_never_ends_writes_no_second_row(tmp_path):
    """SEEN TO FAIL the other way: no transition, no row.

    Without this, a writer that emitted a row on every frame would still pass
    the test above if the feed happened to alternate. Here nothing changes
    after the first frame and exactly one row exists.
    """
    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame(moving=True) for _ in range(30)], store=store)
    assert len(_ledger(store, bk.BODY_POSE_EVENT)) == 1


def test_the_state_row_is_replaced_on_every_frame_even_without_an_edge(tmp_path):
    """The other half of the same rule: the ROW is per frame, the LEDGER is
    per edge. Perception needs the freshest pose, not the last edge."""
    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame(yaw=float(i), moving=True) for i in range(4)], store=store)
    row = store.get("state", bk.BODY_POSE_STATE_KEY)["json"]
    assert row[bk.POSE_YAW_DEG] == 3.0
    assert row[bk.POSE_SEQ] == 4
    assert len(_ledger(store, bk.BODY_POSE_EVENT)) == 1


def test_the_edge_detector_survives_a_reconnect(tmp_path):
    """One sink per brain PROCESS, not per connection.

    The body reconnects with a 250 ms to 5 s backoff (contract 2.4). A
    per-connection edge detector would write an edge on every reconnect, for a
    head that never moved -- which is the row-per-frame fault wearing a
    different hat.
    """
    store = Store.open(tmp_path / "hexapod.db")
    sink = BodyTelemetry(store)
    _feed([pose_frame(moving=True)] * 3, store=store, telemetry=sink)
    # ... the socket drops and comes back; the same sink serves it ...
    _feed([pose_frame(moving=True)] * 3, store=store, telemetry=sink)
    assert len(_ledger(store, bk.BODY_POSE_EVENT)) == 1


def test_held_s_is_how_long_the_previous_state_lasted(tmp_path):
    """The number Part F reads a commanded move's duration out of."""
    store = Store.open(tmp_path / "hexapod.db")
    ticks = iter([100.0, 100.25])   # one clock read per pose frame
    sink = BodyTelemetry(store, clock=lambda: next(ticks))
    _feed([pose_frame(moving=False), pose_frame(moving=True)],
          store=store, telemetry=sink)
    rows = _ledger(store, bk.BODY_POSE_EVENT)
    assert rows[0]["held_s"] is None      # nothing preceded the first
    assert rows[1]["held_s"] == 0.25


# =====================================================================
# 3. `touch` and `imu_event`
# =====================================================================


def test_touch_is_one_row_per_edge(tmp_path):
    store = Store.open(tmp_path / "hexapod.db")
    press = _valid({"type": "touch", "ts": "2026-09-14T06:00:01.000Z",
                    "sensor": "head", "touched": True, "held_ms": None})
    release = _valid({"type": "touch", "ts": "2026-09-14T06:00:03.500Z",
                      "sensor": "head", "touched": False, "held_ms": 2500})
    _feed([press, release], store=store)
    rows = _ledger(store, bk.BODY_TOUCH_EVENT)
    assert [r["touched"] for r in rows] == [True, False]
    assert [r["held_ms"] for r in rows] == [None, 2500]
    assert {r["sensor"] for r in rows} == {"head"}


def test_imu_events_wire_event_becomes_the_rows_kind(tmp_path):
    """The one spelling that differs between the wire and the row, asserted.

    `imu_event`'s wire field for which event it was is `event` (contract 3.7)
    and `event` is already the ledger row's discriminator. One name cannot be
    both. This asserts BOTH halves -- that `event` on the row is the
    discriminator and that `kind` carries the wire's value -- because a reader
    that guessed the other way round would silently read `body.imu_event` as
    the kind of bump.
    """
    store = Store.open(tmp_path / "hexapod.db")
    frame = _valid({"type": "imu_event", "ts": "2026-09-14T06:00:04.000Z",
                    "event": "bump", "magnitude": 1.8})
    _feed([frame], store=store)
    row = _ledger(store, bk.BODY_IMU_EVENT)[0]
    assert row[bk.EVENT] == bk.BODY_IMU_EVENT == "body.imu_event"
    assert row[IMU_KIND] == "bump"
    assert row["magnitude"] == 1.8
    # SEEN TO FAIL: the guess a reader would make from the wire's own names.
    assert row.get("event") != "bump"


def test_the_bodys_own_edge_time_reaches_the_row(tmp_path):
    """SEEN TO FAIL against `v2.parse` alone, which is where it would be lost.

    `v2.parse` carries `ts` on `pose` and not on `touch`/`imu_event`: the
    frozen contract tests assert those two data dicts by exact equality. The
    field matters anyway -- `ts` is the BODY's edge time and the ledger row's
    own `ts` column is the brain's RECEIVE time, and the two differ by the
    link (18.8 ms p50, 43.3 ms max, results 31 C.5.2). Slice 3's touch gate
    reads the edge. So the dispatcher re-attaches it, and this asserts both
    halves: that `parse` does not carry it, and that the row does.
    """
    touch = _valid({"type": "touch", "ts": "2026-09-14T06:00:01.000Z",
                    "sensor": "head", "touched": True, "held_ms": None})
    imu = _valid({"type": "imu_event", "ts": "2026-09-14T06:00:04.000Z",
                  "event": "tilt", "magnitude": 24.0})
    assert "ts" not in v2.parse(touch).data        # SEEN TO FAIL, at the parse
    assert "ts" not in v2.parse(imu).data

    store = Store.open(tmp_path / "hexapod.db")
    _feed([touch, imu], store=store)
    assert _ledger(store, bk.BODY_TOUCH_EVENT)[0][bk.POSE_TS] == \
        "2026-09-14T06:00:01.000Z"
    assert _ledger(store, bk.BODY_IMU_EVENT)[0][bk.POSE_TS] == \
        "2026-09-14T06:00:04.000Z"


def test_every_row_is_written_where_recall_cannot_reach_it(tmp_path):
    """`ledger.source` and `writer`, and why they are what they are.

    `brain/context/recall.py:LEDGER_SOURCES` excludes `gateway` -- "this
    process talking to itself ... putting them in front of the model would
    present the robot's own accounting as a memory". Body telemetry is that
    kind of row, so it must stay out, and `writer` separates it from the rest
    of `gateway` without parsing the json.
    """
    from brain.context.recall import LEDGER_SOURCES

    store = Store.open(tmp_path / "hexapod.db")
    _feed([pose_frame(), _valid({"type": "imu_event", "ts": "2026-09-14T06:00:04.000Z",
                                 "event": "tilt", "magnitude": None})], store=store)
    rows = store.query("ledger", where={"source": LEDGER_SOURCE},
                       order="id asc")  # B.6: explicit, see :66
    assert rows and {r["writer"] for r in rows} == {WRITER}
    assert LEDGER_SOURCE not in set(LEDGER_SOURCES)



# =====================================================================
# 3b. the per-reply speaker record (contract 3.11, body 0.8.3)
# =====================================================================


SPEAKER_TS = "2026-09-24T00:11:02.480Z"


def speaker_frame(run_id="r3f9a1c2d4e5b", *, ts=SPEAKER_TS, **over):
    fields = {"type": "speaker_report", "ts": ts, "run_id": run_id,
              "buffered_max": 8192, "buffered_end": 118, "underruns": 2,
              "filler_dropped_samples": 4800, "cleared_samples": 0,
              "clears": 0, "behind_ms": 412.0, "device_rate": 16000,
              "end_reason": "drained"}
    fields.update(over)
    return _valid(fields)


def test_one_row_per_reply_keyed_by_run_id(tmp_path):
    """3.11. ONE row, and the key is the column the brain's own tables join on.

    `runs` and `tts_trace` are keyed on `run_id`; so is `body.sfx` and so is
    `body.emotion`. A speaker record that could not be joined to the reply it
    is about would be a table of numbers with nothing to compare them to --
    which is what `status.audio_detail`'s lifetime counters already are.
    """
    store = Store.open(tmp_path / "hexapod.db")
    sink = _feed([speaker_frame("r0000000000aa"), speaker_frame("r0000000000bb", underruns=0)],
                 store=store)
    rows = _ledger(store, bk.BODY_SPEAKER_EVENT)
    assert len(rows) == 2, "one row per reply, never one per frame of it"
    assert [r["run_id"] for r in rows] == ["r0000000000aa", "r0000000000bb"]
    assert [r["underruns"] for r in rows] == [2, 0]
    assert rows[0]["buffered_max"] == 8192
    assert rows[0]["filler_dropped_samples"] == 4800
    assert rows[0]["behind_ms"] == 412.0
    assert rows[0]["end_reason"] == "drained"
    assert sink.snapshot()["speaker_reports"] == 2


def test_the_row_avoids_all_three_ledger_traps(tmp_path):
    """The three faults found in this very table on 2026-09-23, each checked.

    1. `ledger.ts` is a COLUMN. The body's stamp is `frame_ts`, so
       `json_extract(json,'$.frame_ts')` answers and the column keeps meaning
       the brain's receive time. (The three older body rows spell it `ts`
       inside the json as well -- `POSE_TS` is `"ts"` -- and that is exactly
       the ambiguity this one does not add to.)
    2. NOT DOUBLE ENCODED. 28,041 `model_gateway` rows are a JSON-encoded
       *string* and every `json_extract` over them is silently NULL. The
       stored value must be an object.
    3. NO CROSS-BOX ARITHMETIC. The Pi's stamp and this box's `ts` column are
       skewed by up to ~3 s and by the BST/UTC hour, so both are stored and
       neither is subtracted from the other; `behind_ms` is a number the body
       measured on one monotonic clock.
    """
    import json as _json

    store = Store.open(tmp_path / "hexapod.db")
    _feed([speaker_frame("r0000000000cc")], store=store)
    raw = [r for r in store.query("ledger", where={"source": LEDGER_SOURCE},
                                  order="id asc")][0]  # B.6: explicit

    row = raw["json"]
    assert isinstance(row, dict), (
        "trap 2: a JSON-encoded string here makes every json_extract NULL"
    )
    assert _json.loads(_json.dumps(row)) == row

    assert row["frame_ts"] == SPEAKER_TS
    assert "ts" not in row, (
        "trap 1: `ts` is the ledger's own column; a second one inside the json "
        "makes json_extract(json,'$.ts') mean two different instants"
    )
    assert raw["ts"] and raw["ts"] != row["frame_ts"]


def test_a_brain_that_never_receives_the_frame_behaves_exactly_as_it_did(tmp_path):
    """THE TEST THAT PROTECTS THE ROLLBACK.

    body 0.8.2 is the way back and sends no `speaker_report` at all. The
    contract's CHANGE-LOG promises its absence is ordinary -- no row, no
    warning, and nothing the brain derives missing -- and a promise in prose
    is not a promise. So: a whole session of the frames an 0.8.2 body does
    send, and the assertion is that the speaker rows are ZERO while everything
    else is untouched and no error was counted.
    """
    store = Store.open(tmp_path / "hexapod.db")
    sink = _feed(
        [pose_frame(moving=True),
         _valid({"type": "touch", "ts": "2026-09-24T00:00:01.000Z",
                 "sensor": "head", "touched": True, "held_ms": None}),
         pose_frame(moving=False),
         _valid({"type": "imu_event", "ts": "2026-09-24T00:00:04.000Z",
                 "event": "bump", "magnitude": 3.0})],
        store=store,
    )
    assert _ledger(store, bk.BODY_SPEAKER_EVENT) == []
    assert sink.snapshot()["speaker_reports"] == 0
    assert sink.errors == 0
    # and every pre-0.8.3 reading is exactly what it was
    assert sink.poses == 2 and sink.pose_edges == 2
    assert sink.touches == 1 and sink.imu_events == 1
    assert store.get("state", bk.BODY_POSE_STATE_KEY) is not None


def test_a_malformed_or_partial_record_writes_one_honest_row_and_does_not_raise(tmp_path):
    """A record is never worth the socket (contract 2.2, invariant 12).

    Three shapes a real link can produce -- a frame cut short, a frame whose
    counts came through something that stringified them, and a frame with an
    `end_reason` this brain does not know -- and none of them may raise inside
    the receive loop. The row still lands, with zeros where the body said
    nothing readable and `None` where it said something unreadable, because a
    missing row and a row of zeros are different claims and only one of them
    is true here.
    """
    store = Store.open(tmp_path / "hexapod.db")
    cut = {"type": "speaker_report", "ts": SPEAKER_TS, "run_id": "r0000000000dd"}
    # The junk is deliberately of THREE kinds, because the naive spelling
    # `int(x or 0)` survives two of them: `None` is falsy and `"3"` is
    # int-able, so only a list or a dict distinguishes it (seen to fail,
    # 2026-09-24). A test whose input cannot reach the fault it is about is
    # the failure this repo keeps finding.
    stringy = {**speaker_frame("r0000000000ee"), "underruns": "3", "behind_ms": "nope",
               "buffered_max": None, "clears": [7], "cleared_samples": {"n": 1}}
    strange = {**speaker_frame("r0000000000ff"), "end_reason": "stopped"}
    sink = _feed([cut, stringy, strange], store=store)

    rows = _ledger(store, bk.BODY_SPEAKER_EVENT)
    assert len(rows) == 3
    assert sink.errors == 0

    assert rows[0]["run_id"] == "r0000000000dd"
    assert rows[0]["underruns"] == 0 and rows[0]["behind_ms"] == 0.0
    assert rows[0]["end_reason"] is None

    assert rows[1]["underruns"] == 3, "a numeric string is still a number"
    assert rows[1]["behind_ms"] == 0.0 and rows[1]["buffered_max"] == 0
    assert rows[1]["clears"] == 0 and rows[1]["cleared_samples"] == 0

    assert rows[2]["end_reason"] is None, (
        "outside the closed two it is not read as `drained`: that would make "
        "`behind_ms` look like a measurement when it may be a lower bound"
    )


def test_a_malformed_record_does_not_kill_the_gateway(tmp_path):
    """The same claim at the SOCKET, because "the dispatcher survives it" and
    "the receive loop survives it" are two claims. The round trip after the
    junk is the proof: the socket is still up and still answering."""
    from brain.body import ConvergeState, Hub, build_app
    from fastapi.testclient import TestClient

    store = Store.open(tmp_path / "hexapod.db")
    sink = BodyTelemetry(store)
    app = build_app(
        engine=object(), hub=Hub(),
        converge=ConvergeState(store, clock=lambda: 1_000.0),
        debug_frames=False, health=lambda: {"status": "ok"}, telemetry=sink,
    )
    with TestClient(app) as client, client.websocket_connect("/robot") as ws:
        while ws.receive_json()["type"] != "beeps":
            pass
        ws.send_json({"type": "speaker_report", "ts": SPEAKER_TS,
                      "run_id": "r00000000ab01", "underruns": [1, 2, 3],
                      "behind_ms": {"ms": 4}, "end_reason": 9})
        ws.send_json(speaker_frame("r00000000ab02"))
        ws.send_json({"type": "chat.telepathy"})
    rows = _ledger(store, bk.BODY_SPEAKER_EVENT)
    assert [r["run_id"] for r in rows] == ["r00000000ab01", "r00000000ab02"]
    assert rows[0]["underruns"] == 0 and rows[0]["behind_ms"] == 0.0
    assert sink.errors == 0


# =====================================================================
# 4. the dispatcher, and the two ways it must NOT change
# =====================================================================


def test_without_a_sink_the_three_frames_fall_through(tmp_path):
    """The v1 path, unchanged: unknown type, no effect, no reply.

    A brain built without telemetry is a v1 brain on this point rather than
    one that half-handles a frame, which is what keeps
    `tests/contract/test_body_protocol_v1.py` a test of the way back.
    """
    store = Store.open(tmp_path / "hexapod.db")
    for frame in (pose_frame(), _valid({"type": "touch", "ts": "2026-09-14T06:00:01.000Z",
                                        "sensor": "body", "touched": True,
                                        "held_ms": None})):
        asyncio.run(dispatch(None, "reachy", frame, telemetry=None))
    assert store.get("state", bk.BODY_POSE_STATE_KEY) is None
    assert store.query("ledger") == []


def test_every_name_the_dispatcher_routes_to_exists_on_the_sink():
    """A reader naming a method no writer has, caught at import time.

    `BODY_TELEMETRY_FRAMES` is a dict of wire type -> method name. A typo in
    it would raise `AttributeError` inside the receive loop, one frame at a
    time, in a process nobody is watching.
    """
    instance = BodyTelemetry(None)
    for wire, method in BODY_TELEMETRY_FRAMES.items():
        assert wire in v2.BODY_FRAMES, wire
        assert callable(getattr(BodyTelemetry, method, None)), method
        # ... and on an INSTANCE: the dispatcher calls `getattr(telemetry,
        # name)`, and a counter assigned in `__init__` under the same name
        # shadows the method there and nowhere on the class (social autonomy
        # A2 did exactly this with `self.sensors = 0`; caught by its own test).
        assert callable(getattr(instance, method, None)), method
    # and `status` is deliberately not one of them (results 37 C.3)
    assert "status" not in BODY_TELEMETRY_FRAMES


def test_a_store_that_refuses_the_write_is_counted_and_not_raised(tmp_path):
    """The instrument never stops the robot, and never reports zero quietly.

    `brain/app.py:_record_start`'s rule, applied on the socket path: a failed
    write is stepped over AND counted, so "the brain received no pose" and
    "the brain could not write one" are different readings.
    """

    class _Refuses:
        def set(self, *a, **k):
            raise RuntimeError("no")

        def append(self, *a, **k):
            raise RuntimeError("no")

    sink = BodyTelemetry(_Refuses())
    asyncio.run(dispatch(None, "reachy", pose_frame(), telemetry=sink))
    assert sink.poses == 1
    assert sink.errors == 2          # the state row and the first edge row
    assert sink.snapshot()["errors"] == 2


def test_a_pose_sent_over_the_real_socket_lands_in_the_store(tmp_path):
    """END TO END, through `/robot` itself, with the debug validator on.

    Every other test in this file calls `dispatch` directly. This one sends
    the frame the way a body sends it -- over the websocket, through
    `build_app`'s receive loop, with `debug_frames=True` so the inbound schema
    check runs -- because "the dispatcher stores it" and "the socket reaches
    the dispatcher" are two claims and only one of them was being made.
    """
    from brain.body import ConvergeState, Hub, build_app
    from fastapi.testclient import TestClient

    store = Store.open(tmp_path / "hexapod.db")
    sink = BodyTelemetry(store)
    app = build_app(
        engine=object(), hub=Hub(),
        converge=ConvergeState(store, clock=lambda: 1_000.0),
        debug_frames=True, health=lambda: {"status": "ok"}, telemetry=sink,
    )
    with TestClient(app) as client, client.websocket_connect("/robot") as ws:
        while ws.receive_json()["type"] != "beeps":
            pass
        ws.send_json(pose_frame(yaw=3.5, moving=True))
        ws.send_json(_valid({"type": "touch", "ts": "2026-09-14T06:00:01.000Z",
                             "sensor": "antenna_left", "touched": True,
                             "held_ms": None}))
        # a round trip that proves the two above were consumed: the socket is
        # still up and still answering, so the receive loop did not raise.
        ws.send_json({"type": "chat.telepathy"})
    assert store.get("state", bk.BODY_POSE_STATE_KEY)["json"][bk.POSE_YAW_DEG] == 3.5
    assert sink.poses == 1 and sink.touches == 1 and sink.errors == 0


def test_the_builder_and_the_frame_agree_on_every_field(tmp_path):
    """`body_pose_row` is the declared writer; this is it, called directly."""
    row = body_pose_row(yaw_deg=1.0, pitch_deg=2.0, moving=False,
                        ts="2026-09-14T06:00:00.000Z", received_at=5.0, seq=3)
    assert set(row) == set(bk.BODY_POSE_WRITES)
    assert row[bk.POSE_MOVING] is False
