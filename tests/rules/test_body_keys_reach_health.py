"""BRIEF 321: what the body publishes, the brain shows -- and the rule that
reds when the next producer adds a field the consumer drops.

THE FACT THIS EXISTS FOR, AND WHY THE KEY IS THE SMALL HALF OF IT

  Task 319 added `status.motion_detail.head_speed.per_channel` to the body's
  writer (`body/motion/budget.py:detail`). The v2 schema's `head_speed` is
  `additionalProperties: true`, so the frame VALIDATED. `v2._motion_detail`
  passes `head_speed` through whole, so it reached the brain. And
  `telemetry.HEAD_SPEED_KEYS` -- a hand-maintained tuple of the keys `/health`
  will carry -- did not name it, so `head_speed_counters` dropped it and
  `/health` never showed it. **A producer added a field, the schema accepted
  it because it accepts anything, the consumer dropped it, and nothing
  anywhere said no.**

  Adding `per_channel` to that tuple fixes one instance. This file is the
  rule, and the rule is the deliverable: it must fail when a FUTURE producer
  adds a key the consumer drops. So nothing below is a list of today's keys.

HOW THE SUBJECT IS ESTABLISHED, WHICH IS THE WHOLE DISCIPLINE HERE

  A hand-maintained key list and the writer's actual output are two copies of
  one fact, and only one of them was ever checked. That is the fault family
  this brief is the ninth or tenth instance of, so this file refuses to hold
  a second copy of anything:

  1. THE OPEN POINTS ARE WALKED OUT OF THE SCHEMA, not grepped and not typed.
     `grep additionalProperties brain/src/brain/body/v2.py` finds exactly ONE
     hit and it is inside a COMMENT -- the schema is a JSON document and the
     brain's module only points at it. Worse, an object schema that simply
     OMITS `additionalProperties` is open too, by JSON Schema's own default,
     and a grep cannot see an omission at all. `_open_points()` loads the
     document and walks it.

  2. THE WRITER'S KEYS COME FROM CALLING THE WRITER. Every frame and every
     nested object below is built by the body package's own producer --
     `body.frames`' builders, `MotionHealth.detail`, `CameraHealth.detail`,
     `HeadSpeedBudget.detail` -- and never typed out here. Brief 320's own
     correction: a hand-written double can be faithful to the level above and
     blind to the level below, so the fixture is GENERATED from the real
     writer rather than written beside it.

  3. AND THE CALL IS PROVED EXHAUSTIVE BY AN AST WALK, because a writer that
     emits a key only on a branch the fixture never takes would make this
     whole file a reading whose subject was not observable.
     `_source_key_literals` parses the writer's source and collects every
     string key it can place in its output -- dict-literal keys and
     `out["k"] = ...` assignment targets -- and
     `test_the_fixture_exercises_every_key_the_writers_source_can_emit`
     asserts the called output covers that set. An AST walk and not a grep:
     a grep on this box this week reported a method that exists only in a
     comment and missed an attribute access that was the whole of two tools.

THE TWO STAGES, BECAUSE ONE OF THEM WOULD NOT HAVE CAUGHT 319

  wire    the body's frame against `v2.parse`. Every selective consumer in
          the brain's parser is here: `parse` itself, `_camera_detail`,
          `_motion_detail`.
  health  the `head_speed` subtree against what `BodyTelemetry.motion_detail`
          actually publishes on `/health`. 319 PASSES THE WIRE STAGE --
          `_motion_detail` passes `head_speed` through whole -- and is dropped
          one level further on, by `HEAD_SPEED_KEYS`. A rule that stopped at
          the parser would have gone green over the exact fault it was
          written for.

WHAT IS NOT A DROP. `type` becomes `Inbound.kind` and is not a data field;
`ts` is the body's clock and the brain stamps its own receipt time. Both are
in `DROPPED_ON_PURPOSE` with their reason, like everything else: there is no
implicit exemption, because an implicit exemption is a key list again.

WHAT THE SWEEP FOUND BESIDES 319, AND IT IS WHY THE SWEEP WAS ASKED FOR

  * `camera_detail.dead` -- the camera pipeline would not start, or its bus
    posted an ERROR, which is fatal for the life of the process. The body
    puts the words on the wire; `_camera_detail` keeps `branches` and
    `unavailable` and does not keep this one, while `_motion_detail` DOES
    keep its own `dead` two functions down. An asymmetry, not a decision.
  * `playback.first_speech_sample`, `playback.buffered_samples_at_start` and
    `playback.device_rate` -- three fields task 40 put on the wire on
    2026-09-18 so the brain could write turn-end -> first-heard. The
    producer's own docstring says they are what "lets the brain write
    turn-end -> first-heard, and until it existed the quantity the user
    complains about was not measurable anywhere".

    AND 321 SAID OF THESE THREE "the brain has never read one of them",
    WHICH WAS FALSE. It is corrected here because a wrong premise left in a
    rule file is the half a later reader trusts: the brain has read all
    three since task 44, on the gateway's playback path.
    `PlaybackTracker._note_first_sound` takes them off the RAW frame
    (`body/server.py` hands the registry `frame`, not `parsed.data`, which
    is why it worked while this branch dropped them), `FirstSound` turns two
    of them into milliseconds on the device's own axis, and
    `gateway_voice/marks.py` writes `eos_to_first_heard_ms` on every reply,
    which the console's latency series already shows. What was missing was
    the `/health.body` RENDERING alone -- the figures the published number
    was computed from.

  BRIEF 331 (2026-10-30) SHOWED ALL FOUR, so `OWED` is now EMPTY and a test
  asserts it stays empty. That is the difference between a table and a rule:
  the next key the brain drops with nobody's decision behind it cannot be
  parked here with an `OWED:` line and a clean suite. It is shown, or it is
  justified in a sentence that does not begin `OWED:`, or the suite is red.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import json
import pathlib
import textwrap
from typing import Any

import body.frames as bf
import pytest
from body.motion.budget import HeadSpeedBudget
from body.motion.channels import CH_ANT_LEFT, CH_ANT_RIGHT, CH_HEAD_YAW
from body.motion.health import MotionHealth
from body.shell.camera import CameraHealth
from brain.body import v2
from brain.body.telemetry import (
    PLAYBACK_DEVICE_KEYS,
    BodyTelemetry,
    head_speed_counters,
)

from tests.rules.telemetry_harness import dispatch

#: **A WHOLE-TREE ARM, AND THEREFORE ALWAYS IN `make precheck`'s SET** (brief
#: 340). This file's population is the TREE and not the span: a change ANYWHERE
#: is its input, so no span `tools/span_tests.py` computes ever reaches it, and
#: before 340 that was not hypothetical -- 338's precheck was GREEN on a tree
#: where a sibling arm was already red, and the receipt found it thirteen
#: minutes later. The mark is the DECLARATION and
#: `span_tests.declares_whole_tree` reads it by AST, so it is here and in no
#: list anywhere else.
pytestmark = pytest.mark.whole_tree

# ===========================================================================
# 1. THE OPEN POINTS, WALKED OUT OF THE SCHEMA DOCUMENT
# ===========================================================================


def _schema() -> dict[str, Any]:
    return json.loads(v2.SCHEMA_PATH.read_text())


def _object_points(node: Any, path: str = "") -> list[tuple[str, Any, tuple[str, ...]]]:
    """Every object schema in the document, with its `additionalProperties`.

    An OBJECT SCHEMA is one that says `type: object` or carries `properties`.
    Both spellings are collected because `camera_detail.branches`'s value
    schema is the second kind, and it is exactly the sort of point a reader
    counting `"type": "object"` would miss.
    """
    out: list[tuple[str, Any, tuple[str, ...]]] = []
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            out.append(
                (
                    path,
                    node.get("additionalProperties", _ABSENT),
                    tuple(sorted((node.get("properties") or {}).keys())),
                )
            )
        for key, value in node.items():
            out.extend(_object_points(value, f"{path}/{key}"))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            out.extend(_object_points(value, f"{path}/{i}"))
    return out


#: `additionalProperties` ABSENT is not `additionalProperties: false`. JSON
#: Schema's default is to accept anything, so an omission is an OPEN point and
#: reads identically to `true` for the purpose of this file. Spelled as a
#: sentinel rather than `None`, because `None` is a value a schema can hold.
_ABSENT = "<absent>"


def _open_points() -> list[tuple[str, Any, tuple[str, ...]]]:
    """The object schemas that accept a key nobody declared."""
    return [
        row for row in _object_points(_schema()) if row[1] is True or row[1] == _ABSENT
    ]


def _refs(node: Any):
    if isinstance(node, dict):
        if "$ref" in node:
            yield node["$ref"].split("/")[-1]
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def _reachable(start: str) -> set[str]:
    """The `$defs` reachable from one of the document's two directions.

    The direction matters: on `outbound` the BODY is the consumer and the
    brain is the producer, so "a key the body publishes that the brain drops"
    is not a statement about those points at all. Computed from the document's
    own `$ref` graph so the split cannot drift from the schema.
    """
    defs = _schema()["$defs"]
    seen: set[str] = set()
    stack = [start]
    while stack:
        name = stack.pop()
        if name in seen or name not in defs:
            continue
        seen.add(name)
        stack.extend(_refs(defs[name]))
    return seen


# ===========================================================================
# 2. THE WRITER, CALLED -- NEVER A TYPED FIXTURE
# ===========================================================================


class _Clock:
    """A clock a test can move. `MotionHealth`/`CameraHealth`'s own seam."""

    def __init__(self) -> None:
        self.t = 0.0

    def mono(self) -> float:
        return self.t


def _motion_writer() -> tuple[MotionHealth, HeadSpeedBudget]:
    """A real `MotionHealth` with a real `HeadSpeedBudget`, both EXERCISED.

    Every counter is moved and every conditional key is made present, because
    a fixture that takes one branch of the writer is a reading whose subject
    was half observable. `test_the_fixture_exercises_every_key_...` is what
    holds this honest rather than this comment.
    """
    clock = _Clock()
    health = MotionHealth(clock)
    health.note_start(0.0)
    health.note_rt("SCHED_FIFO 10 requested and granted")
    #: The documented seam for an unrecoverable motion system. Nothing in the
    #: package sets it today (`health.py`: "Nothing sets this today"), and the
    #: key is in the writer's source, so the fixture must make it present or
    #: the AST check reds -- which is the check doing its job.
    health.dead = "tick: wedged in a voice"
    budget = HeadSpeedBudget()
    for channel in (CH_HEAD_YAW, CH_ANT_LEFT, CH_ANT_RIGHT):
        budget.apply(channel, 9.0)  # over the cap: clamped, one episode
        budget.apply(channel, 0.1)  # under it: moving, not clamped
        budget.apply(channel, 9.0, leased=True)  # a finite gesture's lease
    health.attach_head_budget(budget)
    health.note_tick(0.01)
    health.note_commit(0.01)
    health.note_send_attempt(0.01)
    health.note_send_ack(0.02, 99.0, slow_ms=5.0)
    health.note_fault("set_target", "the daemon refused the pose")
    clock.t = 10.0
    health.close_windows(10.0)
    return health, budget


def _camera_writer() -> CameraHealth:
    clock = _Clock()
    health = CameraHealth(clock)
    health.note_start(0.0)
    health.unavailable = "gi is not importable on this box"
    health.dead = "pipeline: would not reach PLAYING"
    health.note_fault("rgb", "no frame for 4.0s")
    return health


def _frames() -> dict[str, dict[str, Any]]:
    """ONE FRAME PER INBOUND TYPE, each from the body's own builder.

    Every optional argument is passed. An omitted optional is a key the
    fixture would not see, and this file's whole subject is the keys a
    consumer does not see.
    """
    motion, _ = _motion_writer()
    camera = _camera_writer()
    return {
        "chat.send": bf.chat_send(
            "hello",
            speaker="ryan",
            speaker_epoch=3,
            client_msg_id="m-1",
            supersedes_run_id="r-0",
            system_context="the room is quiet",
        ),
        "chat.abort": bf.chat_abort("r-1", "barge_in"),
        "chat.overheard": bf.chat_overheard("a mumble", speaker="ryan", speaker_epoch=3),
        "chat.bind": bf.chat_bind(
            session_id="s-1", speaker="ryan", speaker_epoch=3,
            label="Ryan", confidence=0.91,
        ),
        "pose": bf.pose(12.5, -3.0, True),
        "touch": bf.touch("head", True, held_ms=120),
        "imu_event": bf.imu_event("bump", 1.5),
        "playback": bf.playback(
            "end", run_id="r-1", samples_played=48000, sample_rate=24000,
            position_source="device", clauses_played=2, text_played="hello",
            first_speech_sample=512, buffered_samples_at_start=4096,
            device_rate=16000,
        ),
        "sensors": bf.sensors(
            doa_deg=31.0, doa_confidence=0.6, battery_pct=82, battery_charging=True,
        ),
        "speaker_report": bf.speaker_report(
            run_id="r-1", buffered_max=8192, buffered_end=0, underruns=1,
            underruns_speech=1, underruns_filler=0, filler_dropped_samples=320,
            cleared_samples=0, clears=0, behind_ms=12.5, device_rate=16000,
            # BRIEF 388: a `refused` report, so `refused_why` -- which the
            # builder emits on that member only in practice -- is exercised.
            end_reason="refused", samples_out=48000, refused_why="replaced",
        ),
        "status": bf.status(
            app_version="0.8.8", uptime_s=412.6, brain_reachable=True,
            camera="ok", audio="ok", motion="ok", reconnects=2,
            camera_detail=camera.detail(), motion_detail=motion.detail(),
            # BRIEF 536: the filler-sound scales the banks hold.
            sfx_levels={"beep": 1.0, "chirp": 0.5, "thinking": 1.0},
        ),
    }


def _writer_outputs() -> list[tuple[Any, dict[str, Any]]]:
    """Each body-side writer PAIRED WITH ITS OWN CALLED OUTPUT.

    Paired, and not two flat sets, because the first version of this file
    unioned every writer's output and compared each writer's source against
    the union -- so `CameraHealth.detail`'s `dead` satisfied
    `MotionHealth.detail`'s `dead`, and deleting the motion fixture's branch
    left the check GREEN. That is the fault this whole brief is about, found
    in the instrument written to catch it: two copies of one fact, and the
    comparison taken against whichever copy happened to be in scope. One
    writer, one output, one comparison.

    Writers are named by REFERENCE and never by string, so a rename moves
    them instead of silently emptying the list.
    """
    frames = _frames()
    motion, budget = _motion_writer()
    camera = _camera_writer()
    return [
        (bf.chat_send, frames["chat.send"]),
        (bf.chat_abort, frames["chat.abort"]),
        (bf.chat_overheard, frames["chat.overheard"]),
        (bf.chat_bind, frames["chat.bind"]),
        (bf.pose, frames["pose"]),
        (bf.touch, frames["touch"]),
        (bf.imu_event, frames["imu_event"]),
        (bf.playback, frames["playback"]),
        (bf.sensors, frames["sensors"]),
        (bf.speaker_report, frames["speaker_report"]),
        (bf.status, frames["status"]),
        (MotionHealth.detail, motion.detail()),
        (CameraHealth.detail, camera.detail()),
        (HeadSpeedBudget.detail, budget.detail()),
    ]


# ===========================================================================
# 3. THE TABLE: EVERY KEY THE CONSUMER DOES NOT KEEP, WITH ITS REASON
# ===========================================================================

#: `"<stage>:<dotted path>"` -> the one line that says why the consumer does
#: not show it. A key the writer emits and the consumer drops must be here or
#: the rule reds. There is no implicit exemption: an implicit exemption is a
#: hand-maintained key list with no name, which is the fault this file is
#: about.
DROPPED_ON_PURPOSE: dict[str, str] = {
    # -- not data fields ---------------------------------------------------
    "wire:chat.send.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:chat.abort.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:chat.overheard.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:chat.bind.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:pose.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:touch.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:imu_event.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:playback.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:sensors.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:speaker_report.type": "the frame's discriminator; it becomes `Inbound.kind`",
    "wire:status.type": "the frame's discriminator; it becomes `Inbound.kind`",
    # `pose` is the one frame whose parse KEEPS `ts`: its row carries the
    # body's clock beside the brain's `received_at`, which is the only place
    # the two clocks are compared.
    "wire:chat.send.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:chat.abort.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:chat.overheard.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:chat.bind.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:touch.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:imu_event.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:playback.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:sensors.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:speaker_report.ts": "the body's clock; the brain stamps its own receipt time",
    "wire:status.ts": "the body's clock; the brain stamps its own receipt time",
    # -- THE GAP SECTION, NOW EMPTY. BRIEF 331. -----------------------------
    #
    # 321 declared four keys OWED here and this brief shows all four, so
    # there is nothing in this section and `OWED` below is empty. The four,
    # and where each one now goes:
    #
    #   `status.camera_detail.dead` -> `v2._camera_detail` keeps it, as
    #       `_motion_detail` always kept its own. The asymmetry was the whole
    #       of that entry.
    #   `playback.first_speech_sample`, `playback.buffered_samples_at_start`,
    #   `playback.device_rate` -> `v2.parse`'s `playback` branch keeps all
    #       three with `_count_or_none`, `BodyTelemetry.note_playback` holds
    #       them, and `/health.body.playback` renders them beside the two
    #       milliseconds `gateway_voice.playback.device_ms` derives.
    #
    # AND 321'S REASON FOR THOSE THREE WAS WRONG, which is worth the lines
    # because the wrong half is the half a later reader would trust: it said
    # "the brain has never read one of them". The brain HAS read them since
    # task 44, on the gateway's path -- `PlaybackTracker._note_first_sound`
    # takes them off the RAW frame (`body/server.py` hands the registry
    # `frame`, not `parsed.data`), `FirstSound` turns two of them into
    # milliseconds, and `gateway_voice/marks.py` writes
    # `eos_to_first_heard_ms` on every reply, which the console's latency
    # series shows. What was owed was the `/health.body` RENDERING alone.
    # The brief corrects its own author's premise in as many words.
}

#: The subset of the table whose reason is a GAP rather than a justification.
#: Named so the count is machine-readable and section 12's audit row can
#: carry it: "dropped on purpose" and "dropped and nobody decided" must not
#: be one number, which is the whole lesson of this brief.
#:
#: **EMPTY SINCE BRIEF 331**, and
#: `test_the_owed_set_is_empty_and_a_new_owed_key_is_a_red_test` is what
#: keeps it that way. DERIVED from the table and never typed, so the zero is
#: a reading of the rows rather than a second copy of a count -- which is
#: this file's own first discipline.
OWED: frozenset[str] = frozenset(
    key for key, why in DROPPED_ON_PURPOSE.items() if why.startswith("OWED:")
)


# ===========================================================================
# 4. THE WALK: writer tree against consumer tree, key for key
# ===========================================================================


def _unconsumed(written: Any, kept: Any, path: str) -> list[str]:
    """Dotted paths of every key in the writer's tree not in the consumer's.

    Recursive, so a key added inside a nested object is caught at its own
    depth. That is not a nicety: 319's key is three levels down
    (`status.motion_detail.head_speed.per_channel`) and a top-level
    comparison would have been green over it.
    """
    if not isinstance(written, dict):
        return []
    if not isinstance(kept, dict):
        return [f"{path}.{k}" if path else k for k in sorted(written)]
    missing: list[str] = []
    for key in sorted(written):
        here = f"{path}.{key}" if path else key
        if key not in kept:
            missing.append(here)
        else:
            missing.extend(_unconsumed(written[key], kept[key], here))
    return missing


def _source_key_literals(func) -> set[str]:
    """Every string key the writer's SOURCE can place in its output.

    Dict-literal keys and `out["k"] = ...` assignment TARGETS. Targets only,
    never a subscript read, so `health["app_version"]` on the right-hand side
    of something cannot be mistaken for a key the writer emits.
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key in node.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    keys.add(key.value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.slice, ast.Constant)
                    and isinstance(target.slice.value, str)
                ):
                    keys.add(target.slice.value)
    return keys


def _flat_keys(node: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            out.add(key)
            out |= _flat_keys(value)
    return out


# ===========================================================================
# 5. THE TESTS
# ===========================================================================


def test_the_open_points_are_walked_out_of_the_document_and_counted() -> None:
    """Every `additionalProperties`-open object in v2, enumerated and counted.

    SEEN TO FAIL: `grep -c additionalProperties brain/src/brain/body/v2.py`
    is 1 and that one hit is inside a comment, so a count taken the way the
    brief's own fact was taken reports one open point. The document has far
    more, and most of them are open by OMISSION -- which a grep cannot see at
    all.
    """
    points = _object_points(_schema())
    opens = _open_points()
    closed = [p for p in points if p not in opens]
    inbound, outbound = _reachable("inbound"), _reachable("outbound")

    def side(path: str) -> str:
        head = path.split("/")
        name = head[2] if len(head) > 2 and head[1] == "$defs" else ""
        if name in inbound:
            return "inbound"
        if name in outbound:
            return "outbound"
        return "unreferenced"

    by_side: dict[str, list[str]] = {}
    for path, _ap, _props in opens:
        by_side.setdefault(side(path), []).append(path)

    print(f"\nv2 object schemas: {len(points)}")
    print(f"OPEN (additionalProperties true or absent): {len(opens)}")
    print(f"CLOSED: {len(closed)} -> {[p[0] for p in closed]}")
    for name in sorted(by_side):
        print(f"  {name}: {len(by_side[name])}")
        for path in sorted(by_side[name]):
            print(f"    {path}")
    print(f"DROPPED_ON_PURPOSE: {len(DROPPED_ON_PURPOSE)}  of which OWED: {len(OWED)}")

    # The document is open nearly everywhere, and that is the finding, not an
    # accident of this run: a bound on the count would go green on a document
    # that had closed every point, so what is asserted is the SHAPE -- the
    # brain's own module carries no `additionalProperties: false` anywhere on
    # the body surface, so a producer key is legal at every one of these.
    assert len(opens) >= 40, (
        "the v2 document was open at 45 of 46 object schemas when this rule "
        f"was written; it is now open at {len(opens)} of {len(points)}, which "
        "is a contract change this rule should be re-read against"
    )
    assert by_side.get("inbound"), "no inbound open point: the walk found nothing"


def test_the_fixture_exercises_every_key_the_writers_source_can_emit() -> None:
    """The subject is observable: the call takes every branch the source has.

    This is the test that makes every other test in this file a reading of
    the writer rather than a reading of the fixture. Without it, a writer
    that emits `dead` only when it is dead would be absent from the fixture,
    absent from the comparison, and silently exempt from the rule.

    SEEN TO FAIL: drop `health.dead = ...` from `_motion_writer` and this
    reds naming `dead`, which is the shape of the hole it closes. It did NOT
    red on the first version of this test, and the reason is in
    `_writer_outputs`' docstring -- the comparison was against a union of
    every writer's output, so another writer's `dead` stood in for the one
    that was missing. That miss is why the pairing exists.
    """
    unreached: dict[str, set[str]] = {}
    for writer, output in _writer_outputs():
        missing = _source_key_literals(writer) - _flat_keys(output)
        if missing:
            unreached[f"{writer.__module__}.{writer.__qualname__}"] = missing
    assert not unreached, (
        "a key in a writer's source is not in that writer's output here, so "
        f"the rule below cannot see it: {unreached}"
    )


@pytest.mark.parametrize("kind", sorted(_frames()))
def test_every_key_the_body_writes_reaches_the_brains_parser_or_says_why_not(
    kind: str,
) -> None:
    """STAGE `wire`: the body's real frame against `v2.parse`.

    SEEN TO FAIL: remove `"dead"` from `_camera_detail`'s pass-through loop
    -- or any other key from any of the three selective consumers -- and this
    reds naming the dotted path, which is what a producer adding a field
    would see.
    """
    frame = _frames()[kind]
    parsed = v2.parse(frame)
    assert parsed is not None, f"the brain's parser ignores its own frame type {kind}"
    for dotted in _unconsumed(frame, parsed.data, ""):
        key = f"wire:{kind}.{dotted}"
        assert key in DROPPED_ON_PURPOSE, (
            f"the body writes {dotted} on a `{kind}` frame and the brain's "
            f"parser drops it. Show it, or add {key!r} to DROPPED_ON_PURPOSE "
            "with a one-line reason."
        )


def test_every_head_speed_key_the_body_writes_reaches_health_or_says_why_not() -> None:
    """STAGE `health`: the budget's real object against `/health`'s.

    THE TEST 319 WOULD HAVE RED. The wire stage above passes `head_speed`
    through whole, so it is green on 319's key; this one is not, because the
    drop is `HEAD_SPEED_KEYS` one level further on.

    SEEN TO FAIL: remove `"per_channel"` from `HEAD_SPEED_KEYS` and this reds
    naming `per_channel`; that is the pre-fix code, and it is how this test
    was first run.
    """
    motion, budget = _motion_writer()
    frame = bf.status(
        app_version="0.8.8", uptime_s=1.0, motion="ok",
        motion_detail=motion.detail(),
    )
    parsed = v2.parse(frame)
    assert parsed is not None
    telemetry = BodyTelemetry(store=_NoStore(), clock=lambda: 1000.0)
    telemetry.note_status(parsed.data)
    published = telemetry.motion_detail()
    assert published is not None, "a status frame arrived and /health shows nothing"
    shown = published.get("head_speed")
    assert shown is not None, (
        "the body reported a budget and `/health` carries no `head_speed`"
    )
    for dotted in _unconsumed(budget.detail(), shown, ""):
        key = f"health:motion_detail.head_speed.{dotted}"
        assert key in DROPPED_ON_PURPOSE, (
            f"the body writes head_speed.{dotted} and `/health` drops it. "
            f"Show it, or add {key!r} to DROPPED_ON_PURPOSE with a reason."
        )


def test_health_carries_each_capped_channels_own_counters(
) -> None:
    """BRIEF 321 ITEM 1: the three channels, each with its own cap and counts.

    The question Ryan's 2026-10-30 report asks -- "are the ANTENNAS inside
    the limit" -- cannot be answered by a sum, and before this the sum was
    all `/health` had. Asserted against the body's own channel names, read
    off the writer, never typed here.

    SEEN TO FAIL: on the pre-fix `HEAD_SPEED_KEYS` there is no `per_channel`
    on `/health` at all and this reds at the first assertion.
    """
    motion, budget = _motion_writer()
    frame = bf.status(
        app_version="0.8.8", uptime_s=1.0, motion="ok",
        motion_detail=motion.detail(),
    )
    parsed = v2.parse(frame)
    assert parsed is not None
    telemetry = BodyTelemetry(store=_NoStore(), clock=lambda: 1000.0)
    telemetry.note_status(parsed.data)
    shown = telemetry.motion_detail()["head_speed"]["per_channel"]

    written = budget.detail()["per_channel"]
    assert set(shown) == set(written), "a capped channel is missing from /health"
    assert len(shown) == 3, f"three channels are capped; /health shows {sorted(shown)}"
    for name, row in written.items():
        assert shown[name] == row, f"{name}'s counters differ from the writer's"
        #: THE ROW'S OWN CAP. The day Ryan sets a second number for the
        #: antennas, this surface already says which channel is held to what.
        assert "cap_deg_per_s" in shown[name]

    #: AND THE FLAT COUNTERS ARE STILL THE SUM, so no existing reader changed
    #: meaning. Summed from the per-channel rows, not from a second constant.
    flat = telemetry.motion_detail()["head_speed"]
    for counter in ("moving_ticks", "clamped_ticks", "clamped_moves", "leased_ticks"):
        assert flat[counter] == sum(r[counter] for r in shown.values()), counter


def test_the_per_channel_rows_carry_no_bearing() -> None:
    """The privacy rule, one level down, on the keys the writer ACTUALLY emits.

    `budget.py`'s own docstring: "a person's bearing is their position", and
    `tests/contract/test_body_protocol_v2.py` asserts it against the schema's
    declared property list. `per_channel` is NOT in that list -- it rides on
    `additionalProperties: true` -- so the schema-side assertion cannot see
    it, and this is the gate that can.

    SEEN TO FAIL: add `"yaw_deg"` to the per-channel row in
    `budget.detail()` and this reds.
    """
    _motion, budget = _motion_writer()
    forbidden = {
        "yaw", "yaw_deg", "target", "target_yaw", "goal", "goal_yaw", "origin",
        "commanded_yaw", "last_face_yaw", "bearing", "position", "p", "doa_deg",
        "pose", "head_yaw", "who", "person",
    }
    rows = budget.detail()["per_channel"]
    for name, row in rows.items():
        assert not (set(row) & forbidden), (
            f"a bearing reached {name}'s per-channel row: {set(row) & forbidden}"
        )


def test_an_unreadable_per_channel_is_absent_and_the_flat_counters_survive(
) -> None:
    """The refusal branches `_per_channel` was written around, ARMED.

    They existed unexercised in the first version of this change, which is
    the instrument-fault family this brief is about: a guard nothing drives
    is a guard nobody has checked. Three cases, and the rule in each is
    `head_speed_counters`' own -- an object that cannot be read as counters
    is not published as counters, and the FLAT reading the surface had
    before task 319 never goes away with it.

    SEEN TO FAIL: drop the `isinstance(value, dict)` guard from
    `_per_channel` and case 1 reds with a `TypeError`/an iterated string;
    drop the per-row `isinstance` and case 2 publishes `"not-a-row"` as a
    channel whose counters are a string.
    """
    _motion, budget = _motion_writer()
    good = budget.detail()

    # 1. `per_channel` is not an object at all.
    hostile = {**good, "per_channel": "head.yaw clamped a lot"}
    out = head_speed_counters(hostile)
    assert out is not None, "a readable flat budget must still be published"
    assert "per_channel" not in out, "an unreadable split was published anyway"
    assert out["moving_ticks"] == good["moving_ticks"], "the flat reading was lost"
    assert out["clamped_ticks"] == good["clamped_ticks"]

    # 2. One channel's ROW is not an object; the others survive it.
    rows = {**good["per_channel"], "ant_broken": "stalled"}
    out = head_speed_counters({**good, "per_channel": rows})
    assert out is not None
    assert "ant_broken" not in out["per_channel"], "a string was published as counters"
    assert set(out["per_channel"]) == set(good["per_channel"]), (
        "a bad row took the good ones with it"
    )

    # 3. A key inside a row that the brain does not name is dropped -- which
    #    is the DESIGNED behaviour (the privacy gate one level down) and the
    #    reason the rule test above exists to make such a drop loud. Armed
    #    here so "selected by name" is a tested property and not a comment.
    rows = {
        name: {**row, "yaw_deg": 12.5}
        for name, row in good["per_channel"].items()
    }
    out = head_speed_counters({**good, "per_channel": rows})
    assert out is not None
    for name, row in out["per_channel"].items():
        assert "yaw_deg" not in row, f"a bearing reached {name} through a row"
        assert set(row) == set(good["per_channel"][name]), name


def test_the_walk_names_a_key_whose_consumer_kept_something_that_is_not_an_object(
) -> None:
    """`_unconsumed`'s type-mismatch branch, armed. HARNESS, not production.

    It is the branch that fires when a consumer keeps a key but replaces the
    OBJECT under it with a scalar -- a real shape (a parser that summarises
    an object into a count) and the one case where "the key is present" and
    "its contents reached anybody" come apart. Unarmed, the rule would report
    such a consumer as keeping everything.
    """
    assert _unconsumed({"a": {"b": 1, "c": 2}}, {"a": 5}, "") == ["a.b", "a.c"]
    assert _unconsumed({"a": {"b": 1}}, {"a": {"b": 1}}, "") == []
    assert _unconsumed({"a": 1}, {}, "") == ["a"]


def test_health_writes_does_not_move_because_the_key_is_nested() -> None:
    """`HEALTH_WRITES` is an equality over `/health`'s TOP-LEVEL keys.

    CLAUDE.md says "`HEALTH_WRITES` is asserted equal to `/health`'s keys",
    which reads as though a key reaching `/health` moves that equality. It
    does not, and this test is here so the next reader does not have to
    re-establish it: the equality is over `Brain.health()`'s top-level keys
    (`row_keys.SURFACES["health"]`, `tests/rules/test_row_keys.py`), `body`
    is the top-level key this brief's key lands under, and the key itself is
    four levels down. `perception/row_keys.py` has no `HEALTH_WRITES` at all.
    """
    import brain.row_keys as bk
    import perception.row_keys as pk

    assert "body" in bk.HEALTH_WRITES
    assert "motion_detail" not in bk.HEALTH_WRITES, "nested keys are not declared here"
    assert "per_channel" not in bk.HEALTH_WRITES
    assert not hasattr(pk, "HEALTH_WRITES")


# ===========================================================================
# 6. THE CONSOLE: THE BODY BLOCK'S FIRST NAMED RENDERER
# ===========================================================================

#: The SPA bundle. Asserted as text, which is how every other console rule in
#: this tree is asserted (`tests/contract/test_269_...`): there is no JS
#: runtime on this box, so the subject is the source.
_BUNDLE = pathlib.Path(__file__).resolve().parents[2] / "console" / "index.html"


def _code() -> str:
    """The bundle's JavaScript with its `//:` comment lines dropped.

    Every change in that bundle is explained by a comment block that QUOTES
    what it replaced, so an assertion about the code would pass on the
    comment that describes it. The subject is the code.
    """
    return "\n".join(
        line for line in _BUNDLE.read_text().splitlines()
        if not line.lstrip().startswith("//")
    )


def test_the_console_renders_the_three_channels_as_one_table() -> None:
    """BRIEF 321 ITEM 1: a named renderer for the body block, at last.

    Before this card the `/health` body block had NO named renderer -- the
    whole of it was readable only as JSON in the Health page's Raw card
    (`brain/app.py`'s own comment says so, counting 0 hits for `motion_detail`
    in the bundle) -- and that is precisely why 319's dropped key could go
    unnoticed. A table nobody reads is not a surface.

    SEEN TO FAIL: this reds on the pre-change bundle, where `headSpeedPanel`
    does not exist and `h.brain.body` is referenced nowhere.
    """
    code = _code()
    assert "function headSpeedPanel(" in code, "no renderer for the body block"
    #: WIRED, not merely defined. A renderer nothing calls is the
    #: `request_success_total{finished_reason="abort"}` shape in a browser.
    assert "headSpeedPanel((h.brain || {}).body)" in code, (
        "`headSpeedPanel` is defined and never called with the body block"
    )
    assert "head-speed budget per channel" in code, "the card has no title"
    #: THE ROWS COME OFF THE OBJECT. A typed list of channel names in the
    #: console would be a fourth copy of a fact the body owns -- which is this
    #: brief's own lesson -- and a channel Ryan adds later would be invisible.
    assert "Object.keys(hs.per_channel" in code, (
        "the channel rows must be read off `per_channel`, not typed"
    )
    #: As QUOTED LITERALS, which is the only form that would be a typed list.
    #: A bare substring match reads `head.yaw_deg` in the radar's cone
    #: arithmetic as a channel name -- found by this assertion failing on its
    #: own first run, which is the same label-is-not-the-arithmetic family
    #: this whole file is about, in a test.
    for name in ("head.yaw", "ant_left", "ant_right"):
        for literal in (f'"{name}"', f"'{name}'", f"`{name}`"):
            assert literal not in code, (
                f"{name} is typed into the console; the rows come off the object"
            )


def test_the_console_reads_the_keys_the_brain_actually_publishes() -> None:
    """THE LEVEL-CROSSING CHECK, and brief 320's correction is why it is here.

    "A hand-written double can be faithful to the level above and blind to the
    level below." The console is a consumer like any other, and a console that
    reads `clamped` where the brain publishes `clamped_ticks` would render a
    dash for ever and pass every test above. So the key list this asserts is
    the BRAIN's own tuple, read from the module, never typed here.

    SEEN TO FAIL: rename any member of `HEAD_SPEED_CHANNEL_KEYS` and this
    reds naming it, which is the drift it exists to catch.
    """
    from brain.body.telemetry import HEAD_SPEED_CHANNEL_KEYS

    code = _code()
    missing = [key for key in HEAD_SPEED_CHANNEL_KEYS if f"r.{key}" not in code]
    assert not missing, (
        "the brain publishes these per-channel keys and the console names "
        f"none of them: {missing}"
    )


class _NoStore:
    """A store that is never written. `BodyTelemetry`'s production signature.

    CLAUDE.md: "a store double's `append` carries the production signature
    (`*, writer: str`)". `note_status` writes NO ROW by design, so a raise
    here would be the test's own assertion that the surface stays row-free.
    """

    def set(self, table: str, key: str, payload: dict, *, writer: str) -> None:
        raise AssertionError("note_status writes no row")

    def append(self, table: str, payload: dict, *, writer: str) -> None:
        raise AssertionError("note_status writes no row")


# ===========================================================================
# 7. BRIEF 331: THE FOUR OWED KEYS, SHOWN -- AND THE COUNT THAT READS ZERO
# ===========================================================================
#
# 321 declared four keys OWED: dropped by the brain and NOT justified. Each
# one's drop needed a brain-side reader, which is this brief. The planning
# session's own premise for the three `playback` fields was wrong and is
# corrected in the brief: the brain DOES read them, on the gateway's playback
# path -- `gateway_voice/playback.py`'s `PlaybackTracker._note_first_sound`
# reads `first_speech_sample`, `buffered_samples_at_start` and `device_rate`
# off the RAW frame (`body/server.py:643` hands it `frame`, not
# `parsed.data`), `FirstSound` turns the first two into milliseconds on the
# device's axis, and `gateway_voice/marks.py` writes
# `eos_to_first_heard_ms` on every reply. What was owed is only the
# `/health.body` RENDERING: `v2.parse`'s `playback` branch dropped all three,
# so a reader of `/health.body` could not see the device-side figures the
# marks were computed from.


def _playback_health(frame: dict[str, Any]) -> dict[str, Any] | None:
    """One `playback` frame driven down the REAL path to `/health.body`.

    **THROUGH `server.dispatch`, NOT THROUGH `v2.parse` DIRECTLY.** The whole
    chain is the subject: the dispatcher's `playback` branch parses the
    frame, `BodyTelemetry.note_playback` holds the figures and
    `playback_detail()` renders them. Calling `v2.parse` here instead would
    leave the WIRING with no arm -- a renderer nothing calls is this repo's
    `request_success_total{finished_reason="abort"}`, and it is the one
    mutation (delete the `telemetry.note_playback` call from the dispatcher)
    that a test of the pieces alone goes green over.

    Driven and not reasoned about: three of the last five briefs on this box
    had a premise wrong in the direction that mattered, and the real object
    is right here.
    """
    sink = BodyTelemetry(store=_NoStore(), clock=lambda: 1000.0)
    asyncio.run(dispatch(None, "reachy", frame, telemetry=sink))
    assert sink.playbacks == 1, (
        "the dispatcher's `playback` branch did not reach the telemetry sink"
    )
    return sink.playback_detail()


def test_health_body_playback_carries_the_three_fields_and_the_two_milliseconds(
) -> None:
    """BRIEF 331 ITEM 1. The device-side figures, on `/health.body.playback`.

    SEEN TO FAIL on the pre-331 code: `v2.parse`'s `playback` branch keeps
    six fields and none of these three, `BodyTelemetry` has no
    `note_playback` and no `playback_detail`, and `/health.body` has no
    `playback` key at all -- so this reds at the first attribute.

    THE TWO MILLISECONDS ARE THE GATEWAY'S OWN ARITHMETIC, NOT A SECOND
    COPY. `device_ms` is one function with two callers:
    `FirstSound._device_ms` (the gateway's reply marks) and this surface.
    Asserted by IDENTITY below, because a second implementation here is
    exactly how the gateway's 24 kHz gets into a figure about a 16 kHz
    device -- the fault `DEVICE_RATE`'s own comment was written against.
    """
    from brain.body import telemetry as bt
    from brain.gateway_voice import playback as gw

    assert bt.device_ms is gw.device_ms, (
        "the brain's body surface must CALL the gateway's one implementation; "
        "a second definition of samples -> ms is this brief's own defect"
    )

    shown = _playback_health(bf.playback(
        "position", run_id="r-1", samples_played=48_000, sample_rate=24_000,
        position_source="device", clauses_played=2, text_played="hello",
        first_speech_sample=512, buffered_samples_at_start=4096,
        device_rate=16_000,
    ))
    assert shown is not None, "a playback frame arrived and /health shows nothing"

    # 1. AS THE BODY SENT THEM. Not re-scaled, not rounded, not defaulted.
    assert shown["first_speech_sample"] == 512
    assert shown["buffered_samples_at_start"] == 4096
    assert shown["device_rate"] == 16_000

    # 2. The two derived milliseconds, on the DEVICE's axis. 512 and 4096
    #    samples at 16 kHz; against the gateway's 24 kHz they would read
    #    21.333 and 170.667 -- wrong by 1.5x, which is the whole reason
    #    `device_rate` is on the wire beside them.
    assert shown["filler_ahead_ms"] == 32.0
    assert shown["buffered_at_start_ms"] == 256.0

    # 3. AND THE SAME NUMBERS THE REPLY'S MARKS CARRY, off the gateway's own
    #    object rather than off this test's arithmetic.
    stamp = gw.FirstSound(
        run_id="r-1", at=0.0, source=gw.FIRST_SOUND_BODY,
        first_speech_samples=512, buffered_at_start=4096, device_rate=16_000,
    )
    assert shown["filler_ahead_ms"] == stamp.filler_ahead_ms
    assert shown["buffered_at_start_ms"] == stamp.buffered_at_start_ms


def test_a_playback_frame_without_the_device_fields_renders_null_for_all_five(
) -> None:
    """BRIEF 331 ITEM 1, THE ARM THAT CATCHES A ZERO COERCION.

    A body before task 40 (2026-09-18) sends none of the three, and the
    brain must read `null`. `int(frame.get(k) or 0)` -- the spelling every
    other field in that branch uses -- would publish `0`, and `0` is an
    ANSWER to all three questions: "no filler played before the first word",
    "nothing was queued at `audio.start`", "the device runs at 0 Hz". Three
    zeros meaning "not measured" is a recorded fault of this repo
    (`_number_or_none`'s docstring, results 118 8.5).

    SEEN TO FAIL on the pre-331 code at `note_playback`, like the arm above;
    and it is the arm that reds if the fix is written with `_int_or` instead
    of `_count_or_none`, which is the mutation that looks right.
    """
    built = bf.playback("position", run_id="r-1", samples_played=0,
                        sample_rate=24_000)
    older = {
        key: value for key, value in built.items()
        if key not in ("first_speech_sample", "buffered_samples_at_start",
                       "device_rate")
    }
    assert "device_rate" not in older

    shown = _playback_health(older)
    assert shown is not None, "a playback frame arrived and /health shows nothing"
    for key in ("first_speech_sample", "buffered_samples_at_start",
                "device_rate", "filler_ahead_ms", "buffered_at_start_ms"):
        assert shown[key] is None, (
            f"{key} reads {shown[key]!r} on a body that sent no such field; "
            "an absent reading is not a zero"
        )

    #: AND NOTHING HAS ARRIVED IS THE THIRD READING, kept apart from both:
    #: `None` for the whole object means no `playback` frame has reached this
    #: process, which is `motion_detail`'s rule one key over.
    empty = BodyTelemetry(store=_NoStore(), clock=lambda: 1000.0)
    assert empty.playback_detail() is None


def test_camera_detail_dead_reaches_the_brain_as_motions_own_does() -> None:
    """BRIEF 331 ITEM 2. The asymmetry, closed.

    `CameraHealth.dead` is "the pipeline would not start, or its bus posted
    an ERROR" -- fatal for the life of the process. `_motion_detail` keeps
    its own `dead` two functions down; `_camera_detail` dropped it. Not a
    decision: an asymmetry.

    SEEN TO FAIL on the pre-331 code: `_camera_detail`'s pass-through loop is
    `("branches", "unavailable")` and this reds on the first assertion.
    """
    camera = _camera_writer()
    motion, _budget = _motion_writer()
    assert camera.detail()["dead"], "the fixture's camera is not dead"

    parsed = v2.parse(bf.status(
        app_version="0.8.8", uptime_s=1.0, camera="fault", motion="ok",
        camera_detail=camera.detail(), motion_detail=motion.detail(),
    ))
    assert parsed is not None
    assert parsed.data["camera_detail"]["dead"] == camera.detail()["dead"]
    #: THE SYMMETRY IS THE POINT, so both are read in one assertion rather
    #: than the camera's alone: the reason this key was owed is that the two
    #: functions disagreed about the same field.
    assert parsed.data["motion_detail"]["dead"] == motion.detail()["dead"]

    #: AND A LIVE CAMERA STILL CARRIES NO `dead`. Absent, never an empty
    #: string: `CameraHealth.detail` omits the key until something sets it,
    #: and a `"dead": None` on every healthy frame would make the field
    #: unreadable for the one thing it says.
    alive = _live_camera()
    assert "dead" not in alive.detail()
    live = v2.parse(bf.status(app_version="0.8.8", uptime_s=1.0, camera="ok",
                              camera_detail=alive.detail()))
    assert live is not None
    assert "dead" not in live.data["camera_detail"]


def _live_camera() -> CameraHealth:
    """A camera that started and is not dead. `_camera_writer` minus the kill."""
    health = CameraHealth(_Clock())
    health.note_start(0.0)
    return health


def test_the_owed_set_is_empty_and_a_new_owed_key_is_a_red_test() -> None:
    """BRIEF 331 ITEM 3. The count reads zero, and it is PINNED at zero.

    321 named four keys the brain dropped with no decision behind them and
    put the count in a table a test reads. This brief shows all four, so the
    set is empty -- and the assertion is that it STAYS empty. That is the
    difference between a table and a rule: the next key dropped without a
    reader cannot be parked here with an `OWED:` line and a clean suite. It
    is either shown, or justified in one sentence that does not begin
    `OWED:`, or this test is red.

    SEEN TO FAIL on the pre-331 code: `OWED` holds the four 321 declared and
    this reds naming them.

    `HEALTH_WRITES` IS UNTOUCHED, and
    `test_health_writes_does_not_move_because_the_key_is_nested` above is
    why: that equality is over `/health`'s TOP-LEVEL keys and every key this
    brief adds is nested under `body`.
    """
    assert OWED == frozenset(), (
        "a key is dropped by the brain with no decision behind it: "
        f"{sorted(OWED)}. Show it on `/health`, or replace its `OWED:` line "
        "with the one sentence that justifies the drop. A gap does not live "
        "in this table."
    )
    #: THE DENOMINATOR TRAVELS WITH THE ZERO. A zero over an empty table is
    #: not a reading: it is what this file would print if every entry had
    #: been deleted, which is the "empty instrument exits 0" fault this repo
    #: has recorded eight times.
    assert len(DROPPED_ON_PURPOSE) >= 21, (
        "the justified drops are gone too; this zero would then be an empty "
        f"instrument rather than a reading ({len(DROPPED_ON_PURPOSE)} rows)"
    )
    assert not [why for why in DROPPED_ON_PURPOSE.values() if why.startswith("OWED:")]


def test_the_console_body_card_lists_the_playback_device_figures() -> None:
    """BRIEF 331: the five keys on a human surface, not only in Raw JSON.

    The level-crossing check of
    `test_the_console_reads_the_keys_the_brain_actually_publishes`, applied
    to this brief's keys: the key list is the BRAIN's own tuple, read off the
    module and never typed here, so a console reading `filler_ms` where the
    brain publishes `filler_ahead_ms` cannot be green.

    SEEN TO FAIL on the pre-331 bundle: `playbackPanel` does not exist and
    none of the five keys is named in 4,900 lines.
    """
    code = _code()
    assert "function playbackPanel(" in code, "no renderer for the playback figures"
    #: WIRED, not merely defined.
    assert "playbackPanel((h.brain || {}).body)" in code, (
        "`playbackPanel` is defined and never called with the body block"
    )
    missing = [key for key in PLAYBACK_DEVICE_KEYS if f"p.{key}" not in code]
    assert not missing, (
        "the brain publishes these playback keys and the console names none "
        f"of them: {missing}"
    )
    assert len(PLAYBACK_DEVICE_KEYS) == 5, PLAYBACK_DEVICE_KEYS


def test_the_health_body_block_names_the_playback_reader() -> None:
    """BRIEF 331: `/health.body` CALLS `playback_detail`. The wiring, armed.

    A reader defined and never called is this repo's most-repeated fault --
    `request_success_total{finished_reason="abort"}`, registered and exported
    and never incremented -- and it is the one mutation every other arm here
    goes green over: `BodyTelemetry.playback_detail` can be perfect while
    `Brain.health()`'s body block has no `playback` key, and nothing but
    this would say so.

    BY AN AST WALK OF `app.py` AND NOT A GREP, for the reason this file's
    own `_source_key_literals` exists: the body block is wrapped in forty
    lines of comment that quote the key's name, and a grep would pass on the
    comment that describes the code. The subject is the dict literal.

    SEEN TO FAIL on the pre-331 code: the body block has fourteen keys and
    `playback` is not among them, so this reds naming the keys it found.
    """
    import brain.app as app_module

    tree = ast.parse(pathlib.Path(app_module.__file__).read_text())
    blocks = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Dict)
        and "motion_detail" in [
            k.value for k in node.keys
            if isinstance(k, ast.Constant) and isinstance(k.value, str)
        ]
    ]
    assert len(blocks) == 1, (
        f"the `/health` body block is not one dict literal any more ({len(blocks)} "
        "carry `motion_detail`); this arm's subject moved"
    )
    block = blocks[0]
    #: PAIRED BY POSITION, never two filtered lists zipped by index. The
    #: block's first entry is `**(self.identity.as_dict() ...)`, whose key is
    #: `None` in the AST, so a `[k.value for k in keys if isinstance(...)]`
    #: list is one shorter than `values` and every lookup is off by one --
    #: which this arm did on its first run, and it pointed at
    #: `motion_detail`'s call and reported it as `playback`'s. A confident
    #: wrong subject, in the instrument.
    pairs = {
        key.value: value
        for key, value in zip(block.keys, block.values, strict=True)
        if isinstance(key, ast.Constant) and isinstance(key.value, str)
    }
    keys = sorted(pairs)
    assert "playback" in pairs, (
        "`/health.body` carries no `playback` key, so `playback_detail` is a "
        f"reader nothing calls. The block's keys: {keys}"
    )
    value = pairs["playback"]
    called = {
        node.func.attr for node in ast.walk(value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "playback_detail" in called, (
        "`/health.body.playback` is built by something other than "
        f"`BodyTelemetry.playback_detail`: {sorted(called)}"
    )


def test_every_playback_frame_replaces_the_held_figures() -> None:
    """BRIEF 331: a figure never outlives the frames that produced it.

    The reading must follow the body down as well as up. A Pi rolled back
    below task 40 (2026-09-18) sends no such fields, and a surface that kept
    the last figures it ever saw would show a live-looking `filler_ahead_ms`
    for a body that reports none -- which is `gaze_relay`'s
    `last_push_age_s` argument one surface over, and the same shape as
    `_head_speed`, which is REPLACED BY EVERY STATUS FRAME including one
    carrying no budget.

    SEEN TO FAIL on a `note_playback` that writes each field only when the
    frame carries one (`if x is not None:`), which is the natural-looking
    mutation: the second frame then still reads 512 and 32.0.
    """
    sink = BodyTelemetry(store=_NoStore(), clock=lambda: 1000.0)
    modern = bf.playback("position", run_id="r-1", samples_played=48_000,
                         sample_rate=24_000, first_speech_sample=512,
                         buffered_samples_at_start=4096, device_rate=16_000)
    asyncio.run(dispatch(None, "reachy", modern, telemetry=sink))
    assert sink.playback_detail()["filler_ahead_ms"] == 32.0

    older = {
        key: value for key, value in
        bf.playback("position", run_id="r-2", samples_played=0,
                    sample_rate=24_000).items()
        if key not in ("first_speech_sample", "buffered_samples_at_start",
                       "device_rate")
    }
    asyncio.run(dispatch(None, "reachy", older, telemetry=sink))
    shown = sink.playback_detail()
    assert shown["playbacks"] == 2
    assert shown["run_id"] == "r-2", "the held run did not follow the frame"
    assert shown["state"] == "position", "the held state did not follow the frame"
    #: THE AGE, armed because an unarmed field is a field nobody has checked.
    #: Zero against this sink's fixed clock, which is the reading that says
    #: the figures beside it are current; `motion_detail`'s
    #: `last_status_age_s` is the same field one key over, and its argument
    #: is that a large age says NO FRAME ARRIVED and says nothing at all
    #: about the figures.
    assert shown["last_playback_age_s"] == 0.0
    for key in PLAYBACK_DEVICE_KEYS:
        assert shown[key] is None, (
            f"{key} still reads {shown[key]!r} from the PREVIOUS frame; a "
            "figure must not outlive the frames that produced it"
        )
