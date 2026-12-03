"""Brief 768: the matcher does not refuse a thing it still holds.

The churn read (bench/736/churn736.txt): 66,443 of 74,905 re-mints since 12-02
00:00Z were refusals of a thing still held, out of sight p50 0 s; the model
airplane 32.9 re-mints per enter. bench/768/refusals768.txt: the newest 100
model_airplane refusals never share a tick with another model_airplane mint,
have no rename beside them, and come in the same second as model_rocket (40)
and toy_airplane (23) mints -- one thing seen under several names and boxes.

The recorded shapes, on a real `ObjectModel` at the live tolerances:
  * a box that shrinks to part of the thing (size ratio over 1.774, IoU under
    0.25) with its centre still inside the thing's last box: the same thing;
  * a flapping name the thing has already been called, on a box that is not
    the rename clause's 0.5: a vote on that thing, never a new key;
and what still says otherwise:
  * a second box of that name in the frame is a second thing;
  * a centre outside the thing's last box, the head still, is not this thing;
and a refusal writes its reason on the re-mint row.

Red on w765 (8fbcb245b) for the first two and the reasons.
"""

from __future__ import annotations

from perception.detect_objects import ObjectDetection

from perception import objects as obj

WH = (1920, 1080)


def _box(label, x1, y1, x2, y2):
    return ObjectDetection(bbox=(x1, y1, x2, y2), score=0.9, label=label, raw_label=label)


def _model():
    m = obj.ObjectModel()
    m.wall = lambda: 1_800_000_000.0
    return m


def _held(m, label, box, n=2, t0=0.0):
    for i in range(n):
        m.sight([_box(label, *box)], t0 + i, WH, head_yaw_deg=0.0)
    (e,) = [e for e in m.entities.values()]
    return e


BIG = (800, 200, 1120, 520)          # 320 px: the thing
PART = (920, 320, 1000, 400)         # 80 px inside it, centred: ratio 4, IoU 0.06


def test_a_box_that_shrinks_to_part_of_the_thing_is_the_same_thing():
    m = _model()
    e = _held(m, "model_airplane", BIG)
    m.sight([_box("model_airplane", *PART)], 2.0, WH, head_yaw_deg=0.0)
    assert m.re_mints == 0, m.re_mint_events
    assert e.last_seen == 2.0 and len(m.entities) == 1


def test_a_name_the_thing_was_already_called_is_a_vote_not_a_key():
    m = _model()
    e = _held(m, "model_rocket", BIG)
    # One frame where it was called both, on one box (702e's twin, 0.9).
    m.sight([_box("model_rocket", *BIG), _box("model_airplane", *BIG)], 2.0, WH,
            head_yaw_deg=0.0)
    assert e.names.get("model_airplane") == 1 and len(m.entities) == 1
    m.sight([_box("model_airplane", *PART)], 3.0, WH, head_yaw_deg=0.0)
    assert len(m.entities) == 1, f"a new key: {sorted(m.entities)}"
    assert e.last_seen == 3.0 and e.names["model_airplane"] == 2


def test_a_second_box_of_that_name_in_the_frame_is_a_second_thing():
    m = _model()
    _held(m, "model_airplane", BIG)
    m.sight([_box("model_airplane", *BIG), _box("model_airplane", *PART)], 2.0, WH,
            head_yaw_deg=0.0)
    assert len(m.entities) == 2
    (row,) = m.re_mint_events
    assert row["refusal"] == "claimed", row


def test_a_jump_no_head_motion_explains_is_not_this_thing():
    m = _model()
    _held(m, "model_airplane", BIG)
    m.sight([_box("model_airplane", 1300, 300, 1380, 380)], 2.0, WH, head_yaw_deg=0.0)
    assert len(m.entities) == 2
    (row,) = m.re_mint_events
    assert row["refusal"] == "far" and row["nearest_deg"] > 5.0, row


def test_the_head_turning_explains_the_jump():
    """The head turned 10 deg left between the two frames, so the box moved
    right in the image; in the body frame it is where it was."""
    m = _model()
    e = _held(m, "model_airplane", BIG)
    # 10 deg at the frame's focal length is ~145 px near the centre.
    m.sight([_box("model_airplane", 1045, 300, 1125, 380)], 2.0, WH, head_yaw_deg=10.0)
    assert m.re_mints == 0, m.re_mint_events
    assert e.last_seen == 2.0


def test_a_thing_not_seen_last_frame_does_not_continue():
    """Continuity is from the last detection run only; after a gap the
    measured clauses alone decide, as before."""
    m = _model()
    _held(m, "model_airplane", BIG)
    m.sight([], 2.0, WH, head_yaw_deg=0.0)
    m.sight([_box("model_airplane", *PART)], 3.0, WH, head_yaw_deg=0.0)
    assert len(m.entities) == 2
    assert m.re_mint_events[0]["refusal"] == "size"


def test_a_box_that_flickers_back_to_its_place_keeps_its_key():
    """The replay's main shape (bench/768/replay768.txt): a box named once,
    unseen for longer than its 0.25 lasts (9 s at the 60 s TTL), back in the
    same box -- 53 of 80 and 19 of 71 re-mints. It takes the key it had."""
    m = _model()
    m.sight([_box("model_rocket", *BIG)], 0.0, WH, head_yaw_deg=0.0)
    (key,) = list(m.entities)
    for t in range(1, 12):
        m.tick(float(t))
        m.sight([], float(t), WH, head_yaw_deg=0.0)
    assert key not in m.entities, "the rig: the tentative key decayed away"
    m.tick(12.0)
    m.sight([_box("model_rocket", *BIG)], 12.0, WH, head_yaw_deg=0.0)
    assert list(m.entities) == [key], sorted(m.entities)
    assert m.re_mints == 0, m.re_mint_events


def test_a_box_at_another_place_is_still_a_new_key():
    m = _model()
    m.sight([_box("model_rocket", *BIG)], 0.0, WH, head_yaw_deg=0.0)
    for t in range(1, 12):
        m.tick(float(t))
        m.sight([], float(t), WH, head_yaw_deg=0.0)
    m.tick(12.0)
    m.sight([_box("model_rocket", 100, 600, 300, 800)], 12.0, WH, head_yaw_deg=0.0)
    assert m.re_mints == 1
