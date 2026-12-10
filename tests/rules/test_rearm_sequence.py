"""TASK 152 item 1: the re-arm, driven once end to end through the app's own path.

**WHY A SEQUENCE AND NOT MORE UNIT TESTS.** Both head knobs have been 0 since
2026-10-09T16:13:15Z (RYAN-DECISIONS 49), and under them sit body 0.8.9, the
`frame_who` roster-key fix, 146 items 1 and 2, 149, 141 commit 2, 142 Parts 2
and 3 and the `/health.social` block -- none of them exercised together on the
robot. Ryan's window is for CONFIRMING, not experimenting. Every piece has its
own green file already; what no file has is the ORDER, and this tree's own rule
says why that matters: "tests that share a harness are not coverage of the paths
the harness does not drive", and "a guard is tested against the state sequence
that ordered it, not only against its own deletion" (CLAUDE.md, task 46).

**THE CONSTRUCTION IS THE APP'S, LINE FOR LINE**, because the fault this brief
exists under was a constructor that did not exist: `MomentTask` was never built
on any box, so C1, C2, D2, D3 and E3 were unreachable however the knobs were
set, and `BRAIN_SOCIAL_MOMENT=1` in a restart would have changed nothing. The
five lines in `_rig` below are `app.py:2437-2446`'s, and the relay with its
policy driver is `app.py:2332-2337`'s. A rig that builds the objects its own way
is a rig that can pass while the robot cannot reach them.

**THE KNOBS GO THROUGH THE APP'S OWN PARSERS AND THEY DISAGREE ON POLARITY.**
`BRAIN_SOCIAL_MOMENT` is an ALLOWLIST (`_on`, `app.py:1358`) so a typo leaves it
off; `BRAIN_GAZE_POLICY` is a DENYLIST (`_flag(..., False)`, `app.py:1352`) so a
typo turns it ON. Two knobs, one restart, opposite failure modes -- and the
brief's own citation for them (`app.py:1331-1337`) is three lines of tier URLs,
which is why these are read through the functions rather than imitated.

**WHAT THIS FILE ASSERTS FROM, and it is not the doubles' attributes.** Every
stage reads the live surfaces by their measured key paths: `/health.social` is
`{"enabled": …, **MomentTask.describe()}` (`app.py:5260-5266`), and the moment's
own counters hang under its `moment` key. Brief 152 item 3 named four paths that
do not exist -- `plainer` is at `.answerer.plainer`, `views_held` and `period_s`
are under `.moment`, and `hold_offers` is not on the social block at all but on
the relay at `body.gaze_relay.counters.hold_offers` -- so the paths here were
read from the writers on 2026-10-13 and are asserted as paths, never as a count
of keys (the count has been 19, 18 and 20 in three readings of one surface).
"""

from __future__ import annotations

import ast
import pathlib
import sys

import pytest
from body.motion.bus import ForceBus
from body.motion.channels import (
    CH_ANT_LEFT,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_YAW,
    FACING_CHANNELS,
    N_CHANNELS,
)
from body.motion.consumer import MotionFrames
from body.motion.emotion import EmotionState
from body.motion.integrator import TARGET_HZ
from body.motion.voices import EmotionVoice
from brain.app import _flag, _on
from brain.body import gaze_relay
from brain.body.gaze_policy import GazePolicyDriver, boot_policy
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.mind_loop import residents as residents_mod
from brain.social import bid as bid_mod
from brain.social import moment as moment_mod
from brain.social import rows
from brain.social import scene as scene_mod
from brain.social.bid import Answerer
from brain.store import Store
from mind.common import write_state

from mind import drives as drives_mod
from perception import gaze

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

SESSION = "reachy"


class Clock:
    """One clock for every object in the rig, advanced by hand.

    The rig's objects are aged against each other, so they share this. Two
    clocks in one rig is the fault 139.3 paid for: a damper stamped by the mind
    loop's wall clock and aged against a monotonic read is silently inert, green
    offline and absent in the field.
    """

    def __init__(self, at: float = 1_000.0) -> None:
        self.at = float(at)

    def __call__(self) -> float:
        return self.at

    def advance(self, dt: float) -> float:
        self.at += float(dt)
        return self.at


class Rig:
    """`app.py`'s own construction, with a real hub, relay, scene and store.

    Modelled on `tests/rules/test_social_conversation_hold.py`'s `Rig`, which
    established that the relay must be REAL (the hold lives on
    `GazeRelay.set_policy`, so a stub cannot see it). This one adds what the app
    also builds and that rig does not need: the `Gate`, and the policy DRIVER
    with its boot policy, which is the object `BRAIN_GAZE_POLICY` actually
    selects.
    """

    def __init__(self, store, tmp_path, *, gaze_policy_env: str,
                 social_moment_env: str, social_answer_env: str | None = None,
                 clock: Clock | None = None) -> None:
        self.clock = clock or Clock()
        self.store = store
        #: THROUGH THE APP'S PARSERS, from the env STRINGS a restart would carry.
        self.social_moment_on = _on(social_moment_env)
        #: **A THIRD KNOB, BECAUSE `app.py` BUILDS THE ANSWERER UNDER ITS OWN.**
        #: My first version of this rig built the `Answerer` under
        #: `BRAIN_SOCIAL_MOMENT` alone and its docstring claimed the
        #: construction was `app.py:2437-2446`'s "line for line", which it was
        #: not: `app.py:2438-2441` builds it only `if cfg.social_answer`, and
        #: `MomentTask` takes `answerer=None` happily ("the other way round is
        #: meaningful -- a moment that holds openness and focus and initiates,
        #: without answering"). Every assertion in results 152 is true of the
        #: LIVE configuration -- gx10-1 read `BRAIN_SOCIAL_ANSWER=1` off the
        #: brain's child at 19:3xZ -- so nothing there was wrong; the gap was
        #: that the rig could not express the other case at all. Defaults to
        #: the moment's own value so every existing call site is unchanged.
        self.social_answer_on = _on(
            social_moment_env if social_answer_env is None else social_answer_env)
        self.gaze_policy_on = _flag(gaze_policy_env, False)
        self.rows: list[tuple] = []

        self.hub = Hub()
        self.client = self.hub.register(SESSION, "robot")
        #: `app.py:2332-2337`. `boot_policy` is the knob's whole effect on the
        #: head: OFF is `Follow(None)`, which passes every frame (the
        #: pre-module behaviour); ON installs Explore and waits for the social
        #: layer to NAME a person.
        self.driver = GazePolicyDriver(
            boot_policy(self.gaze_policy_on),
            on_change=lambda *a: self.rows.append(a),
            at=self.clock())
        self.relay = GazeRelay(self.hub, session_id=SESSION,
                               path=tmp_path / "gaze.json", clock=self.clock,
                               policy=self.driver)
        self.feed = scene_mod.SceneFeed()
        self.scene_task = scene_mod.SceneTask(store, self.feed, clock=self.clock)

        #: `app.py:2436-2446`, in order, and only when the knob is on -- which
        #: is the point: with it off there is no task, and `/health.social`
        #: reads `enabled: false` with a reason rather than zeroed counters.
        #: The ANSWERER sits under its own knob inside this block, exactly as
        #: `app.py:2438-2441` has it; see `social_answer_on` above for the
        #: correction that put it there.
        self.moment = None
        self.answerer = None
        self.gate = None
        self.task = None
        if self.social_moment_on:
            self.moment = moment_mod.Moment(store, relay=self.relay,
                                            clock=self.clock)
            if self.social_answer_on:
                self.answerer = Answerer(store, self.moment, hub=self.hub,
                                         relay=self.relay, session_id=SESSION,
                                         clock=self.clock)
            self.gate = moment_mod.Gate(store, self.moment)
            self.task = moment_mod.MomentTask(store, self.moment,
                                              answerer=self.answerer,
                                              gate=self.gate,
                                              clock=self.clock)

    # ---------------------------------------------------------------- surfaces

    def social_health(self) -> dict:
        """`/health.social`, built the way `app.py:5255-5266` builds it.

        Not a call into the app: `Brain.start()` opens the store and spends
        `/tokenize` POSTs on the live engine. This is that method's own two
        branches, which is what a reader of `/health` gets.
        """
        if self.task is None:
            return {"enabled": False,
                    "reason": "BRAIN_SOCIAL_MOMENT=0 or unavailable"}
        return {"enabled": True, **self.task.describe()}

    def relay_snapshot(self) -> dict:
        return self.relay.snapshot(now=self.clock())

    @property
    def policy(self):
        return self.relay.policy.policy


@pytest.fixture()
def store(tmp_path):
    return Store.open(tmp_path / "hexapod.db")


# ------------------------------------------------------- STAGE 0: the two knobs


def test_THE_KNOBS_DISAGREE_ON_POLARITY_AND_A_TYPO_GOES_OPPOSITE_WAYS():
    """One restart, two parsers, two failure modes. Read from `app.py`'s own.

    This is the stage before any object exists, and it is a stage because the
    re-arm is a line in a step file that somebody types. `BRAIN_SOCIAL_MOMENT`
    off on a typo is a quiet no-op; `BRAIN_GAZE_POLICY` ON on a typo installs
    Explore and the head stops following, which is what the 36 bad minutes of
    2026-10-09 looked like from outside.
    """
    for value in ("1", "true", "yes", "on", "ON ", "TRUE"):
        assert _on(value) is True, value
        assert _flag(value, False) is True, value
    for value in ("0", "false", "no", "off", ""):
        assert _on(value) is False, value
        assert _flag(value, False) is False, value
    #: THE TYPO, and the whole reason both are named in the step line.
    assert _on("yse") is False, "the allowlist knob must stay OFF on a typo"
    assert _flag("yse", False) is True, (
        "the denylist knob turns ON on a typo -- this is the live polarity, "
        "not a defect to fix here (task 130 s4), and it is why the re-arm's "
        "step line prints the knobs the new process is RUNNING with")


def test_THE_KNOB_OFF_MEANS_NO_TASK_AND_A_REASON_RATHER_THAN_ZEROS(store, tmp_path):
    """`enabled: false` with a reason is a different reading from zeroed counters.

    A reader who sees `ticks: 0` cannot tell a layer that is off from one that
    is on and idle; the app's own branch keeps them apart, and the re-arm's
    first read is this field.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="", social_moment_env="")
    assert rig.task is None
    health = rig.social_health()
    assert health["enabled"] is False
    assert "BRAIN_SOCIAL_MOMENT=0" in health["reason"]
    assert "ticks" not in health, "an off layer must not publish counters"


def test_BOOT_WITH_THE_GAZE_KNOB_OFF_IS_FOLLOW_ANY_WHICH_PASSES_EVERY_FRAME(
        store, tmp_path):
    """OFF is the pre-module behaviour and it is the one that TRACKS A FACE.

    `BRAIN_GAZE_POLICY` does the opposite of what its name suggests
    (CLAUDE.md): off runs `Follow(None)`, which passes every face frame to the
    body; on installs Explore and waits for the social layer to name somebody.
    Asserted here so the re-arm's step line cannot be read backwards.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="", social_moment_env="1")
    assert rig.gaze_policy_on is False
    assert rig.policy.kind == "follow"
    assert rig.policy.who is None, "Follow(None): every frame passes"


def test_BOOT_WITH_THE_GAZE_KNOB_ON_IS_EXPLORE_UNTIL_SOMEBODY_IS_NAMED(
        store, tmp_path):
    """ON is Explore at boot, which is what makes stage 1's naming the claim.

    The 15:37:50Z flip of 2026-10-09 was taken believing the knob enabled
    tracking; it installed this, and with `frame_who` broken a named Follow then
    dropped every frame. Item 1 exists to establish that the named Follow now
    matches the frames, so the boot state it starts from is asserted first.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    assert rig.gaze_policy_on is True
    assert rig.policy.kind == "explore", (
        "the knob installs an Explore boot policy; a `follow` here means "
        "`boot_policy` no longer reads the knob")


def test_THE_SOCIAL_BLOCKS_KEY_PATHS_ARE_THE_ONES_152_ITEM_3_WILL_READ(
        store, tmp_path):
    """The paths, measured, asserted as PATHS and never as a key count.

    Brief 152 named four that do not exist. This is the pin that the ones its
    step-line script reads are reachable, and that the three nested surfaces
    are nested the way the script expects. The count is deliberately not
    asserted: one surface has been read as 19, 18 and 20 keys in three days.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    health = rig.social_health()
    #: Flat on the social block (`MomentTask.describe()`).
    for key in ("enabled", "scored", "looks_raised", "thoughts_raised",
                "ticks", "held", "queued", "drained"):
        assert key in health, key
    #: NOT flat on it, whatever item 3 said.
    for key in ("plainer", "hold_offers", "views_held", "period_s"):
        assert key not in health, (
            f"{key} is not a top-level key of /health.social; brief 152 item 3 "
            f"named it as one")
    #: One level down, where they really are.
    assert "answerer" in health and "plainer" in health["answerer"]
    assert "moment" in health
    for key in ("views_held", "curiosities_noted", "discharges", "restless",
                "period_s", "dwelling", "dwell_subject", "best_f", "best_who",
                "openness", "policy", "policy_who"):
        assert key in health["moment"], key
    #: And `hold_offers` is the RELAY's counter, on a different surface.
    snap = rig.relay_snapshot()
    assert "hold_offers" in snap["counters"]
    assert "hold_offers" not in health


def test_THE_RELAY_SNAPSHOTS_KEY_LIST_IS_READ_FROM_ITS_WRITER_NOT_RETYPED(
        store, tmp_path):
    """149's rule, and the amendment this brief took: the LIST, never the count.

    `GazeRelay.snapshot()`'s top-level keys read 2026-10-13T17:0xZ. The
    assertion is a subset by name plus the two-sided "no yaw at any level",
    which is what 149 actually established; a count here would rot on the next
    commit to that method and teach a reader to check a number.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    snap = rig.relay_snapshot()
    for key in ("running", "path", "path_source", "schema", "seen", "cursor",
                "counters", "feed", "reaching", "policy", "hold"):
        assert key in snap, key
    #: The pair the re-arm is read on lives under `reaching.pair`, split into
    #: an OPEN delta and the last CLOSED window -- which is why "passed is
    #: climbing" needs two samples and not one read.
    assert "pair" in snap["reaching"]
    assert set(snap["reaching"]["pair"]) >= {"window_s", "open", "closed"}
    for key in ("passed", "policy_dropped", "delivered", "dropped", "no_client"):
        assert key in snap["reaching"]["pair"]["open"], key

    def _yaw(node, path=""):
        found = []
        if isinstance(node, dict):
            for key, value in node.items():
                if "yaw" in key:
                    found.append(f"{path}.{key}")
                found += _yaw(value, f"{path}.{key}")
        return found

    assert _yaw(snap) == [], (
        "149: the relay's snapshot publishes no yaw key at any level, and a "
        "double that supplied one made a real consumer green and inert")


# ----------------------------------- STAGE 1: a named Follow matches the frames
#
# **THIS IS THE CLAIM THE BRIEF EXISTS TO ESTABLISH, NOT ASSUME.** On 2026-10-05
# the first named Follow dropped EVERY frame: `frame_who()` returned the bare
# label `'Ryan'` while the policy carried the roster key `id:Ryan`, and
# `gaze_policy.py:628`'s `passes = policy.who is None or who == policy.who` was
# False for all 8,429 of them while `passed` froze at 22. From outside that read
# as `policy: follow`, i.e. working. `3cf370a4` fixed `frame_who` to the roster-key
# space; what no test drove is the fix THROUGH the real policy and the real relay,
# with frames built by perception's own writer.


def _sink(rig: Rig):
    """PERCEPTION'S OWN `GazeDocument`, writing to the path the relay polls.

    **MY FIRST VERSION HAND-WROTE THE DOCUMENT AND THE RELAY REFUSED IT**, which
    is the whole argument for using the writer: `build_target` returns the frame,
    and the SINK wraps each one as `{"seq": n, "frame": {...}}` before
    `document()` publishes `{ts, seq, frames}` (`gaze.py:623-625, 664`). My
    wrapper put the bare frame in `frames` and the relay logged "a frames entry
    has no integer seq" and counted it malformed -- correct of it, and exactly
    the reader-guesses-the-writer's-shape fault, caught here only because the
    relay validates. A fixture is built by CALLING THE WRITER (CLAUDE.md).
    """
    from perception.gaze import GazeDocument

    return GazeDocument(str(rig.relay.path), clock=rig.clock)


def _write(rig: Rig, sink, *, label: str | None, track_id: int | None = 7,
           yaw: float = 4.0) -> None:
    """One frame through the writer, published to the file the relay reads."""
    from perception.gaze import build_target, iso_ms

    #: **AND THE STAMP COMES FROM THE WRITER'S OWN FORMATTER TOO.** My second
    #: version formatted it with `strftime("%Y-%m-%dT%H:%M:%SZ")` and the relay
    #: refused every frame: the contract is "ISO-8601 UTC with exactly three
    #: decimals and a Z", which `perception.gaze.iso_ms` (`gaze.py:318`)
    #: produces and a hand-rolled format silently does not. Two refusals in a
    #: row from one fixture, both because a reader wrote what it imagined the
    #: writer writes -- and both caught only because the relay VALIDATES. A
    #: producer that trusted its sender would have taken either.
    stamp = iso_ms(rig.clock())
    sink.send(build_target(yaw_deg=yaw, pitch_deg=0.0, frame_ts=stamp, ts=stamp,
                           track_id=track_id, label=label, confidence=0.9))


def test_A_NAMED_FOLLOW_PASSES_THE_FRAMES_IT_IS_NAMED_FOR(store, tmp_path):
    """`passed` climbs and `dropped` stays 0 -- the pair, as one reading.

    The two halves come from two owners (`passed` is the POLICY's decision,
    `dropped` is the socket's) and `_reach_counts` gathers them for exactly
    this reason: "the knob is on AND frames are reaching the body" is the
    reading, and a reader who fetches the halves from two surfaces is the
    reader results 146 §0.1 describes.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    assert rig.policy.kind == "explore", "precondition: the boot state"

    #: The social layer names him, through the production chokepoint.
    from brain.body.gaze_policy import Follow

    assert rig.relay.set_policy(Follow("id:Ryan"), now=rig.clock()) is True
    assert rig.policy.kind == "follow" and rig.policy.who == "id:Ryan"

    before = rig.driver.counts.passed
    sink = _sink(rig)
    for _ in range(5):
        rig.clock.advance(0.5)
        _write(rig, sink, label="Ryan", track_id=7)
        rig.relay.poll(now=rig.clock())

    counts = rig.driver.counts
    assert counts.passed > before, (
        f"a named Follow dropped the frames it was named for: passed "
        f"{before} -> {counts.passed}, dropped {counts.dropped} -- this is "
        f"the 2026-10-05 fault, and `frame_who` is the fix")
    assert counts.dropped == 0, (
        f"the policy dropped {counts.dropped}: the label on the frame is not "
        f"matching the roster key the policy carries")
    #: **THE TWO SPELLINGS AGREE AT 0 HERE, WHICH PROVES NOTHING**, so the
    #: agreement is asserted in the next test, where the value has MOVED
    #: (gx10-1's point, 2026-10-13: "or the agreement is two zeros shaking
    #: hands"). Kept as a stated precondition rather than deleted, because a
    #: non-zero here would mean this stage's own claim had failed.
    assert rig.relay.counters.policy_dropped == 0 == counts.dropped
    #: And the pair as the re-arm reads it, off the live surface.
    pair = rig.relay_snapshot()["reaching"]["pair"]["open"]
    assert pair["passed"] >= 1 and pair["dropped"] == 0, pair


def test_THE_LABEL_SPACE_IS_THE_FAULT_AND_A_BARE_LABEL_WOULD_STILL_DROP(
        store, tmp_path):
    """The discriminating frame: a label that is NOT the roster key's suffix.

    `id:Ryan` labelled "Ryan" is the case the fix handles; the case that proves
    the fix is about a NAMESPACE and not a prefix strip is a person whose label
    and key differ by more than the prefix. With `who='id:Ryan'` a frame
    labelled `Rondeau` must be DROPPED -- otherwise the comparison has become
    "anything with a label", which would pass the test above for the wrong
    reason.
    """
    from brain.body.gaze_policy import Follow

    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    rig.relay.set_policy(Follow("id:Ryan"), now=rig.clock())
    sink = _sink(rig)
    for _ in range(3):
        rig.clock.advance(0.5)
        _write(rig, sink, label="Rondeau", track_id=9)
        rig.relay.poll(now=rig.clock())
    counts = rig.driver.counts
    assert counts.passed == 0, (
        "a frame labelled for somebody else passed a named Follow")
    assert counts.dropped >= 1, counts.dropped
    #: **ONE QUANTITY, TWO SPELLINGS, ASSERTED WHERE IT HAS MOVED.** The
    #: policy's own refusal is `DriverCounts.dropped`; the relay mirrors it as
    #: `counters.policy_dropped` and keeps its own `dropped` for the SOCKET's
    #: queue drops. A re-arm read that took the relay's `dropped` for the
    #: policy's would read 0 straight through the 2026-10-05 fault -- a wrong
    #: reading wearing a verified pattern's name -- so the pair is checked on a
    #: non-zero, and `rearm_read.py` reads both.
    assert rig.relay.counters.policy_dropped == counts.dropped >= 1
    assert rig.relay.counters.dropped == 0, (
        "the relay's own `dropped` is the socket's queue drops and must not "
        "move when the POLICY refuses a frame")


def test_AN_UNLABELLED_FRAME_FALLS_BACK_TO_THE_TRACK_KEY(store, tmp_path):
    """`frame_who` is `id:<label>` else `track:<id>` (3cf370a4), so a frame with
    no label is not nameless -- it is `track:9`, which a Follow named for the
    track passes and one named for a person does not. Driven both ways in one
    test because the two readings are what the roster-key space means."""
    from brain.body.gaze_policy import Follow

    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    rig.relay.set_policy(Follow("track:9"), now=rig.clock())
    sink = _sink(rig)
    rig.clock.advance(0.5)
    _write(rig, sink, label=None, track_id=9)
    rig.relay.poll(now=rig.clock())
    assert rig.driver.counts.passed >= 1, "track:9 did not match track_id 9"

    rig.relay.set_policy(Follow("id:Ryan"), now=rig.clock())
    dropped_before = rig.driver.counts.dropped
    rig.clock.advance(0.5)
    _write(rig, sink, label=None, track_id=9)
    rig.relay.poll(now=rig.clock())
    assert rig.driver.counts.dropped > dropped_before, (
        "an unlabelled frame passed a Follow named for a person")


# --------------------------- STAGE 2: the act, and where the head points
#
# **THE BRIEF'S STAGE 2 ASKS FOR A BOUND THAT NO LONGER EXISTS.** Its words are
# "a `curious` act fires and the commanded head goal stays within 3 deg of the
# face (body 0.8.9's bound, exercised through the real emotion spec)", written
# 2026-10-09. On 2026-10-12 Ryan read 0.8.9 as too flat ("the animations have
# been working prefectly previously") and task 156 REVERTED IT ENTIRELY: body
# 0.8.10 is the live version, `EMOTION_SUPPRESSION` is back at 0.5, every spec
# is at its full range, and "the bound and `motion/gazefirst.py` [are] gone
# entirely" (`body/__init__.py:5-57`). The measured worst facing error is
# **55.04 deg** again, by design and by his word. A stage asserting 3 deg would
# fail on the live robot for the correct reason, and a stage asserting 55 would
# be asserting the lurch.
#
# 0.8.10's second half is what replaces it: the `emotion` frame's optional
# `facing`, sent `false` by the brain for an act during a conversation, which
# the body answers by withholding that activation's PULLS on the two channels
# that aim the head (`channels.FACING_CHANNELS`). So stage 2's subject is that
# field -- and it is where the re-arm's risk now sits, because the two halves
# were built on two boxes and NOTHING HAS EVER DRIVEN THEM AGAINST EACH OTHER:
# `tests/rules/test_social_moment.py:718` says so in its own docstring ("This
# asserts the WIRE, which is all the brain can assert"), and gx10-1's
# `tests/body/motion/test_act_facing_off.py` starts from a hand-written
# `{"type": "emotion", "tag": "curious", ...}`. Both packages import here, so
# the join is assertable on this box and is the stage this file contributes.


def _emotion_frames(rig: Rig) -> list[dict]:
    """The emotion frames the hub really queued for the robot client."""
    return [f for f in rig.client.queue
            if isinstance(f, dict) and f.get("type") == "emotion"]


def _through_the_body(frame: dict, *, t: float = 0.0
                      ) -> tuple[ForceBus, MotionFrames]:
    """THE BRAIN'S OWN FRAME, THROUGH THE BODY'S OWN OBJECTS, to a real bus.

    `MotionFrames.handle` is the body's wire-side router and `_read_facing` its
    allowlist parse; `EmotionState.bump` holds the per-activation flag;
    `EmotionVoice.contribute` is the one place the spec becomes pulls. Nothing
    here is retyped: the only input is the dict the brain broadcast.

    The manager is a recorder because `MovementManager` is a thread with a
    47 Hz integrator and the quantity under test is the BUS, not the thread --
    and `queue_emotion`'s signature is mirrored exactly (the stub rule: a
    double of a registry mirrors the real signature or the test counts what the
    `except` swallowed).
    """
    class _Recorder:
        def __init__(self) -> None:
            self.bumps: list[tuple[str, float, bool]] = []

        def queue_emotion(self, emotion_name: str, delta: float = 0.8, *,
                          facing: bool = True) -> None:
            self.bumps.append((emotion_name, delta, facing))

        def queue_emotion_clear(self) -> None:
            raise AssertionError("an act frame must not clear the emotion")

    recorder = _Recorder()
    frames = MotionFrames(manager=recorder)
    assert frames.handle(frame) is True, f"the body refused the frame: {frame!r}"
    assert len(recorder.bumps) == 1, recorder.bumps
    name, delta, facing = recorder.bumps[0]

    state = EmotionState()
    state.bump(name, delta, 0.0, facing=facing)
    bus = ForceBus(N_CHANNELS)
    EmotionVoice(state).contribute(t=t, dt=1.0 / TARGET_HZ, bus=bus,
                                   my_factor=1.0)
    return bus, frames


def _scene(rig: Rig, *, runs_in_flight: int, attentive: bool = True,
           who: str = "id:Ryan", held_s: float = 0.5) -> dict:
    """`state.social.scene`, built by the writer's own row constructors.

    **`held_s` IS A GLANCE BY DEFAULT SINCE TASK 227, AND IT IS A PRECONDITION OF THE
    SEQUENCES BELOW RATHER THAN A DETAIL.** `attentive_since` is what the look input is
    worth now (`moment.look_credit`), and a hold at or past `FOCUS_LOOK_FULL_S` puts the
    target in the FOLLOW band -- which holds the head (so a rung-0 glance can never
    reach the relay, `bid.py:118`) and prices every want about him at
    `AVAILABILITY_FOCUSED` (3x, task 139.5). This helper carried 12.0 s, which before
    227 was worth a flat `FOCUS_LOOK` 0.2 and left him in the SILENT band, so the
    precondition was INHERITED rather than stated; stages 6 and 7 pass `held_s`
    deliberately and everything above them is a glance.

    `scene_person` validates the identity class and `conversation_block`
    DERIVES the state, so the conversation word under test is the writer's
    verdict and not a string typed here -- which is the whole reason
    `moment.py:1782-1789` reads it from this row rather than re-deriving it.

    `SceneTask.compute()` is not called: it would need a `room_now` roster, the
    `runs` table and the process-wide `speaking_state` singleton, and the
    scene's COMPUTATION has its own tests. What this helper must not do is
    invent the row's shape, so the key set is asserted against the writer's
    constructor below (`test_...SHAPE_IS_THE_WRITERS`).
    """
    row = scene_mod.scene_row(
        people=[scene_mod.scene_person(
            who=who, identity=rows.IDENTITY_NAMED, since_s=30.0,
            bearing_deg=4.0, attentive=attentive,
            attentive_since_s=held_s if attentive else None,
            absence_before_s=None)],
        conversation=scene_mod.conversation_block(
            runs_in_flight=runs_in_flight, speaking=False, onset_busy=False,
            since_last_turn_end_s=1.0, muted=False),
        ts=scene_mod._iso(rig.clock()))
    rig.store.set("state", rows.SCENE_STATE, {"json": row},
                  writer=scene_mod.WRITER)
    return row


def _opening(rig: Rig, *, who: str = "id:Ryan") -> dict:
    """One `social.opening`, appended by the SceneTask's own emitter.

    `opening_row` raises on a kind outside `OPENING_KINDS` and `_emit` is the
    writer's own append with its own source and writer strings, so the row the
    moment task reads is the row the scene writes.
    """
    row = scene_mod.opening_row(
        kind=rows.OPENING_ATTENTIVE, strength=1.0, detector="attentive",
        window_s=5.0, who=who, ts=scene_mod._iso(rig.clock()))
    rig.scene_task._emit(row)
    return row


def _tick(rig: Rig) -> dict | None:
    """One `MomentTask.tick`, asserting THAT IT RAN and not that it changed.

    **`tick()` RETURNS None WHEN THE ROW DID NOT CHANGE** ("Decay, decide,
    render, and write ON CHANGE. Returns the row or None",
    `moment.py:1199`), so a None is an ordinary healthy tick on a settled
    scene -- two of the stages below produce one. My first version of this
    sequence asserted `tick() is not None` at every stage and went red on
    exactly those two: a reader taking "no change" for "did not run", which is
    the convincing-zero family in a return value. The counter is the instrument
    that distinguishes them.
    """
    before = rig.task.ticks
    row = rig.task.tick()
    assert rig.task.ticks == before + 1, (
        f"the tick did not run: ticks {before} -> {rig.task.ticks}")
    return row


def _act_rows(rig: Rig) -> list[dict]:
    """Every `social.act` row in the store, newest first, read as rows.

    From the STORE and not from the answerer's counters: the counter says a
    decision was taken and the row says what it was, and the two have
    disagreed before (`f5bc04bb`, a counter that incremented without the move
    it was named for).
    """
    return [payload for payload in
            ((stored.get("json") or {}) for stored in rig.store.query(
                "ledger", where={"source": rows.SOURCE}, order="id desc",
                limit=20))
            if payload.get("event") == rows.ACT]


def test_STAGE_2_THE_SCENE_ROWS_SHAPE_IS_THE_WRITERS(store, tmp_path):
    """The fixture's guard: my row's keys are `scene_row`'s, at both levels.

    A hand-shaped scene would be the invented-shape fault, and the moment task
    reads `conversation.state` -- one wrong key there and `in_conversation`
    would read False for ever while every assertion below still passed.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    row = _scene(rig, runs_in_flight=1)
    reference = scene_mod.scene_row(people=[], conversation={}, ts="x")
    assert set(row) == set(reference), (set(row) ^ set(reference))
    assert set(row["conversation"]) == set(scene_mod.conversation_block(
        runs_in_flight=0, speaking=False, onset_busy=False,
        since_last_turn_end_s=None, muted=None))
    #: And the writer's verdict, not a word typed here.
    assert row["conversation"]["state"] == rows.CONVERSATION_TO_ROBOT
    assert row["conversation"]["state"] in rows.CONVERSATION_ACTIVE_STATES
    #: Read back through the task's own reader, which is the real consumer.
    assert rig.task._scene()["conversation"]["state"] == rows.CONVERSATION_TO_ROBOT


def test_STAGE_2_THE_ANSWER_PATH_CANNOT_REACH_AN_EMOTION_SO_THE_FLAG_IS_MOOT(
        store, tmp_path):
    """**THE STAGE AS WRITTEN CANNOT HAPPEN, AND THIS IS WHY.** A measured stop.

    `MomentTask.tick` is the ONLY production site that knows a conversation is
    in progress (`moment.py:1790`), and it hands that reading to exactly one
    consumer: `_answer_new_openings` -> `Answerer.answer`. That call passes NO
    `episode_s` (`moment.py:2298`, keywords `in_conversation` and `speaking`
    only), and `rung_for` needs `episode_s >= EPISODE_RUNG1_S` to return
    `RUNG_EMOTION`: "An episode length of None is NOT zero -- it is 'the
    opening row did not say' -- so it declines rather than guessing short"
    (`bid.py:113-115`).

    **AND DURING A CONVERSATION IT IS NARROWER STILL, WHICH ONLY THE SEQUENCE
    SHOWS.** The same tick's `_hold_head` has just put the policy at
    `Follow(id:Ryan)` (146 item 1, the hold the conversation itself creates),
    and at `follow` the None arm returns None rather than a glance
    (`bid.py:123-124`: a glance at someone the head already follows is a no-op
    the person cannot see). So the opening is DECLINED, no `social.act` row is
    written at all, and the facing flag this tick computed reaches nothing.
    Measured here, not argued: arm 1 is the conversation, arm 2 is the same
    fixture at idle, where the opening IS answered -- so arm 1's decline is a
    fact about the policy and not a broken fixture.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    _scene(rig, runs_in_flight=1)
    _opening(rig)
    _tick(rig)
    #: ARM 1 -- a conversation in progress, the head held on him.
    assert rig.policy.kind == "follow" and rig.policy.who == "id:Ryan", (
        f"precondition: the hold did not take ({rig.policy!r}), so the "
        f"decline below would be about something else")
    assert (rig.task.answered, rig.answerer.acts, rig.answerer.declined) == (0, 0, 1), (
        f"answered={rig.task.answered} acts={rig.answerer.acts} "
        f"declined={rig.answerer.declined}: the answer path's outcome during a "
        f"conversation has changed, and stage 2 may now be reachable -- "
        f"re-read results 152 section 3 before the re-arm")
    assert _emotion_frames(rig) == [], (
        "an emotion frame reached the hub from the answer path: drive the "
        "facing flag through this tick and re-read results 152 section 3")
    acts = _act_rows(rig)
    assert acts == [], f"a declined opening wrote an act row: {acts[:1]}"

    #: ARM 2 -- THE CONTROL. The same opening at idle is answered, at rung 0,
    #: and still emits no emotion: `compose(RUNG_GLANCE)` is `[glance]`.
    quiet = Rig(Store.open(tmp_path / "quiet.db"), tmp_path,
                gaze_policy_env="1", social_moment_env="1")
    _scene(quiet, runs_in_flight=0)
    _opening(quiet)
    _tick(quiet)
    assert quiet.task.answered == 1, (
        f"the control failed: the opening was declined at idle too "
        f"(declined={quiet.answerer.declined}), so arm 1 proves nothing")
    control = _act_rows(quiet)
    assert control and control[0]["rung"] == rows.RUNG_GLANCE, control[:1]
    assert control[0]["parts"] == [rows.ACT_GLANCE], control[0]["parts"]
    assert _emotion_frames(quiet) == [], (
        "rung 0 emitted an emotion frame; `compose` now puts an animation on "
        "a glance and every reading in this stage changes")


@pytest.mark.parametrize("episode_s,expected", [
    (None, rows.RUNG_GLANCE),
    (rows.EPISODE_RUNG1_S - 0.01, rows.RUNG_GLANCE),
    (rows.EPISODE_RUNG1_S, rows.RUNG_EMOTION),
])
def test_STAGE_2_THE_RUNG_TURNS_ON_EPISODE_S_AND_NOTHING_ELSE(episode_s, expected):
    """The discriminating boundary, so the test above is about `episode_s`.

    `policy_kind` is `explore` here on purpose: at `follow` the None arm
    declines entirely (`bid.py:123-124`) and the three arms would not be one
    comparison. Both readings are true of the re-arm and both are stated.
    """
    assert bid_mod.rung_for(kind=rows.OPENING_ATTENTIVE, episode_s=episode_s,
                            policy_kind="explore") == expected
    #: And under a named Follow -- which is what stage 1 just established --
    #: an episode the row did not measure answers with nothing at all.
    assert bid_mod.rung_for(kind=rows.OPENING_ATTENTIVE, episode_s=None,
                            policy_kind="follow") is None


def _initiate_call_keywords(path: str) -> list[tuple[int, list[str]]]:
    """The keyword NAMES of every `.initiate(...)` call in a file, by AST.

    A grep would match the word in a docstring (`CLAUDE.md`'s denominator
    rule: a "no hardcoded address" test once matched the comment explaining
    why there is none), and the question here is precisely what the CALL
    passes.
    """
    tree = ast.parse((REPO / path).read_text())
    found = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "initiate"):
            found.append((node.lineno,
                          sorted(k.arg for k in node.keywords if k.arg)))
    return found


def test_STAGE_2_THE_TWO_SITES_THAT_CAN_ANIMATE_NOW_PASS_IN_CONVERSATION():
    """**WIRED BY TASK 164, AND THIS PIN IS NOW THE POSITIVE.**

    When 152 drove this stage, `_emotion` was reachable only from `initiate`,
    and the two production callers that can ask for an emotion-bearing rung --
    `perform.py` (the decision performer) and `l4.py` (the INSTEAD route) --
    passed no `in_conversation` and took the permissive default, so
    `facing: false` was never sent by anything. That was results 152 section
    1.2, and the pin here asserted the ABSENCE so it would red the day somebody
    wired it. Task 164 wired it, this test went red as designed, and it is
    replaced by the assertion that both sites pass it. The walk over every
    production caller lives in
    `tests/rules/test_social_facing_caller.py`, which is 164's file; what stays
    here is the 152 stage's own claim, now in its true form.

    The control is unchanged and still earns its place: `moment.py`'s `answer`
    call passes it too, so a matcher that found nothing cannot pass this.
    """
    for path in ("brain/src/brain/social/perform.py",
                 "brain/src/brain/social/l4.py"):
        calls = _initiate_call_keywords(path)
        assert calls, f"{path}: no `.initiate(` call found at all (moved?)"
        for lineno, keywords in calls:
            assert "in_conversation" in keywords, (
                f"{path}:{lineno} passes {keywords} -- 164's wiring is gone from "
                f"this site and the robot animates its facing channels during "
                f"his replies again (results 152 section 1.2 for the symptom)")
    #: THE CONTROL: the site that already passed it before 164.
    answers = []
    tree = ast.parse((REPO / "brain/src/brain/social/moment.py").read_text())
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "answer"):
            answers.append(sorted(k.arg for k in node.keywords if k.arg))
    assert any("in_conversation" in kw for kw in answers), (
        f"the control failed: no `.answer(` call in moment.py passes "
        f"in_conversation ({answers}), so the assertions above prove nothing")


def test_STAGE_2_WHEN_THE_FLAG_IS_PASSED_THE_REAL_BODY_GIVES_UP_THE_HEAD(
        store, tmp_path):
    """THE JOIN, which is what stage 2 is worth at the re-arm.

    The brain's `Answerer` really broadcasts, the hub really queues, and the
    frame that comes off that queue goes into the body's own router, parse,
    emotion state and voice. `episode_s` is passed HERE because the tick
    cannot (the test above is that finding); this is what the robot will do on
    the day something wires it, measured now rather than on the robot.

    Asserted as ZERO WEIGHT and not a smaller one: a reduced share is what the
    3 deg bound was, and it is what flattened the eleven animations.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    _scene(rig, runs_in_flight=1)
    opening = _opening(rig)
    assert rig.answerer.answer(opening, episode_s=rows.EPISODE_RUNG1_S + 0.5,
                               in_conversation=True) is not None
    frames = _emotion_frames(rig)
    assert frames, "the act emitted no emotion frame to join on"
    frame = frames[-1]
    assert frame["facing"] is False, frame
    assert frame["tag"] == "curious", frame

    bus, body = _through_the_body(frame)
    assert body.emotion.facing_off == 1, (
        f"the body parsed the brain's own frame as facing-ON "
        f"(facing_off={body.emotion.facing_off}, "
        f"facing_bad={body.emotion.facing_bad}) -- the two halves disagree "
        f"about the wire, which no single-box test can see")
    assert body.emotion.facing_bad == 0, (
        "the brain sent a `facing` value the body's allowlist refused; it "
        "fails SAFE to the full animation, so this is the lurch arriving "
        "through a typo")
    for channel in FACING_CHANNELS:
        _, weight = bus.weighted_target(channel)
        assert weight == 0.0, (
            f"channel {channel} is still pulled at weight {weight} while the "
            f"robot is answering him")
    #: **AND NOT A BLANKET FLATTENING**: the act must still read as the act.
    #: `curious`'s own non-facing pulls are the control, so a body that had
    #: dropped everything would fail here rather than pass the two above.
    #: HISTORY: until brief 379 (decision 147, body 0.8.16) the control was
    #: CH_BODY_YAW, curious's 0.20 rad body lean. No emotion pulls body_yaw
    #: now, so the control is its head ROLL (the held cock and the sway that
    #: replaced its yaw in 377), which is not a facing channel either.
    for channel in (CH_HEAD_ROLL, CH_ANT_LEFT):
        _, weight = bus.weighted_target(channel)
        assert weight > 0.0, (
            f"channel {channel} lost its pull too: `facing: false` has become "
            f"a second blanket flattening, which is 0.8.9 under a new name")


def test_STAGE_2_THE_SAME_ACT_WITH_NOBODY_PASSING_THE_FLAG_AIMS_THE_HEAD(
        store, tmp_path):
    """THE REVERSE-APPLY, AS A LIVE ARM: today's robot, through both halves.

    This is the brief's third fix driven on the pre-fix behaviour without
    reverting any source, because nobody needs to revert anything -- the
    default IS the pre-fix behaviour, and the test above showed no production
    caller overrides it. So this arm is not a hypothetical: it is what the
    robot does during a reply right now. Before brief 377 the weight it
    asserted was the 49 deg yaw sway Ryan reported; since 377 the act aims the
    head on pitch only.

    The peak is read over a whole 5 s sway cycle, because `curious`'s yaw
    target is 0.0 at t=0 and a single sample would read a live pull as none
    (gx10-1's own lesson in `test_act_facing_off.py:148-157`).
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    _scene(rig, runs_in_flight=1)
    opening = _opening(rig)
    #: `in_conversation` omitted exactly as `perform.py:98` omits it.
    assert rig.answerer.answer(opening,
                               episode_s=rows.EPISODE_RUNG1_S + 0.5) is not None
    frame = _emotion_frames(rig)[-1]
    assert "facing" not in frame, (
        f"a frame with no caller for the flag carried {frame.get('facing')!r}; "
        f"absent means today's full behaviour on both sides and the two halves "
        f"must agree on that too")

    pulled = {channel: 0.0 for channel in FACING_CHANNELS}
    for tick in range(int(5.0 * TARGET_HZ) + 1):
        bus, body = _through_the_body(frame, t=tick / TARGET_HZ)
        assert body.emotion.facing_off == 0
        for channel in FACING_CHANNELS:
            target, weight = bus.weighted_target(channel)
            if weight > 0.0:
                pulled[channel] = max(pulled[channel], abs(target))
    #: BRIEF 377 (decision 146, body 0.8.15): no emotion pulls head.yaw, so
    #: with the flag absent the act aims the head on PITCH alone -- `curious`'s
    #: chin-up, `StaticPull(CH_HEAD_PITCH, -0.22, 0.4)` -- and yaw is never
    #: pulled at all. Before 377 this arm read the 0.85 rad (48.7 deg) yaw
    #: sway Ryan reported; that number is now 0.0 by construction.
    assert pulled[CH_HEAD_YAW] == 0.0, (
        f"`curious` pulled head yaw to {pulled[CH_HEAD_YAW]:.3f} rad; no "
        f"emotion may turn the head off its target (decision 146)")
    assert pulled[CH_HEAD_PITCH] > 0.2, (
        f"the field-absent `curious` pitch pull read "
        f"{pulled[CH_HEAD_PITCH]:.3f} rad; the chin-up is the act's facing "
        f"half and must arrive in full")


# ------------- STAGES 3 TO 7: the glance, the idle release, the way back
#
# **ONE TEST, ONE CLOCK, IN ORDER**, because the order is what no file drives
# (CLAUDE.md task 46: "Test the sequence, not the predicates"). Every reading is
# taken from `/health.social.moment` by the key path the re-arm's script reads,
# and the two instants that are DERIVED are computed by the code under test
# rather than typed: `hold_window_s(1.0)` for the idle release (814.149 s today,
# and "nothing in this repo may type that number", `moment.py:136`) and
# `explore_period_s` for the cadence.


def test_STAGES_3_TO_7_THE_GLANCE_THE_IDLE_RELEASE_AND_THE_WAY_BACK(
        store, tmp_path):
    """Explore -> a glance act and back -> a conversation -> 814 s -> Explore at
    the restless cadence -> a look -> Follow again.

    **STAGE 3 IS THE GLANCE THE ROBOT CAN ACTUALLY PERFORM**, which is not the
    one the brief names; `test_STAGE_3_THE_PERIODIC_ASIDE_HAS_NO_CONSUMER`
    below is that finding. What exists is the rung-0 act: `Glance(who, dwell_s,
    then)` set on the relay by `bid._glance`, and `rung_for` refuses it while
    the head is already following (`bid.py:118`, 123-124), so it is a glance TO
    a face from Explore and the next render takes the head back.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    assert rig.policy.kind == "explore", "precondition: the boot policy"

    # -- STAGE 3: the glance act, and back ------------------------------------
    _scene(rig, runs_in_flight=0)
    _opening(rig)
    _tick(rig)
    assert rig.policy.kind == "glance" and rig.policy.who == "id:Ryan", (
        f"the rung-0 act did not reach the relay: {rig.policy!r}")
    assert rig.policy.dwell_s > 0.0, (
        "a glance with no dwell is a target the head never holds")
    acts = _act_rows(rig)
    assert acts and acts[0]["rung"] == rows.RUNG_GLANCE, acts[:1]

    rig.clock.advance(3.0)
    _scene(rig, runs_in_flight=0, attentive=False)
    _tick(rig)
    assert rig.policy.kind == "explore", (
        f"the head did not come back from the glance: {rig.policy!r} -- the "
        f"glance is a dwell and the next render is what ends it")

    # -- STAGE 1 AGAIN: his turn, the hold, Follow ---------------------------
    rig.clock.advance(2.0)
    _scene(rig, runs_in_flight=1)
    _tick(rig)
    held = rig.social_health()["moment"]
    assert held["policy"] == "follow" and held["policy_who"] == "id:Ryan", held
    assert held["best_f"] == 1.0, "a turn raises focus to 1.0 (142 Part 0)"
    assert held["openness"] == rows.OPENNESS_ENGAGED, held["openness"]

    # -- STAGE 4: 814 s of idle, and the release is DERIVED -------------------
    window_s = moment_mod.hold_window_s(1.0)
    assert 810.0 < window_s < 820.0, (
        f"hold_window_s(1.0) is {window_s:.3f} s; the stage is written against "
        f"the DERIVED window and this guard exists so a change to "
        f"FOCUS_HALF_LIFE_S or FOCUS_TRAILING_F is read here rather than "
        f"silently changing what this test waits for")
    rig.clock.advance(window_s + 1.0)
    _scene(rig, runs_in_flight=0, attentive=False)
    _tick(rig)
    idle = rig.social_health()["moment"]
    assert idle["policy"] == "explore", (
        f"the head was still following {idle['policy_who']!r} after "
        f"{window_s:.1f} s of idle; `render` stops returning Follow when F "
        f"crosses FOCUS_TRAILING_F, which is this window's definition")
    assert idle["best_f"] < rows.FOCUS_TRAILING_F, idle["best_f"]
    assert rig.policy.kind == "explore" and rig.policy.period_s == tuple(
        idle["period_s"]), (
        f"the relay's Explore period {rig.policy.period_s} and the published "
        f"{idle['period_s']} disagree -- the re-arm reads the published one")

    # -- STAGE 5: the cadence comes from the restless LEVEL -------------------
    #: THE LEVEL IS COMPUTED BY THE MIND'S OWN FUNCTION, not typed: a literal
    #: 1.0 here would pass against a `_restless_level` that had stopped reading
    #: the row.
    #:
    #: **THE HOUR IS NO LONGER AN INPUT (task 201, 2026-10-16), SO THE GUARD
    #: THAT STOOD HERE IS RE-AIMED AND NOT DELETED.** It used to read
    #: `quiet_hours(noon) is False` alone, because `restless_level` returned
    #: 0.0 at night whatever the ramp said, and tzdata has already moved this
    #: zone's rules under this suite once (America/Vancouver's permanent DST,
    #: 2026-10-01) -- so a silent 0.0 would have made this stage assert the
    #: band it was already in. 201 removed that condition from the need and put
    #: NO damper in its place, which leaves the old reading INERT: a tz move
    #: can no longer zero this stage, and a guard that cannot fail is prose.
    #: What replaces it is the property 201 establishes -- the level is the SAME
    #: inside and outside quiet hours for equal disengagement -- which is both
    #: why this instant is safe to pick and, unlike the reading it replaces,
    #: something that FAILS on the pre-201 function.
    noon = 1_760_025_600.0        # 09:00 America/Vancouver (not noon; the name
                                  # predates this stage), outside quiet hours
    night = noon - 8 * 3600.0     # 01:00 the same day, inside them
    assert drives_mod.quiet_hours(noon) is False and drives_mod.quiet_hours(night) is True, (
        f"the two instants no longer straddle quiet hours (day {noon}, night "
        f"{night}): tzdata or the quiet bounds moved, and this guard is "
        f"measuring nothing")
    _idle_s = drives_mod.RESTLESS_FULL_MIN * 60.0
    assert drives_mod.restless_level(night - _idle_s, night) == drives_mod.restless_level(
            noon - _idle_s, noon), (
        f"`restless_level` reads the hour again: at the same "
        f"{drives_mod.RESTLESS_FULL_MIN:.0f} min of disengagement the night "
        f"reads {drives_mod.restless_level(night - _idle_s, night)} and the "
        f"day {drives_mod.restless_level(noon - _idle_s, noon)} -- the need is "
        f"zeroed or damped at night again and task 201 has been reverted")
    levels = drives_mod.levels(
        noon, last_engaged_at=noon - drives_mod.RESTLESS_FULL_MIN * 60.0)
    assert levels["restless"] == 1.0, levels
    #: The row's SHAPE is the production writer's, asserted against it.
    #: TASK 212 added `circadian_mult` to the production writer's row (the
    #: multiplier the levels grew under). 1.0 is the knob-off reading, which
    #: is what `drives_tick` writes for the `reference` below.
    #: TASK 338 added `growth_sources` -- what the growth need was read from.
    #: `{0, 0, None}` is the MEASURED EMPTY LEDGER a store with no goals row
    #: and no resolved curiosity yields, which is what `drives_tick` writes
    #: for the `reference` below; three `None`s would be the ABSENT reading of
    #: a box that has not ticked, and the two must not be confused here either.
    row = {"ts": noon, "levels": levels, "chronic": {}, "circadian_mult": 1.0,
           "growth_sources": {"goals": 0, "curiosities": 0, "newest_at": None},
           #: BRIEF 705 added `social_sources` -- what the connection need was
           #: walked from; `{0, None}` is the measured empty read, as above.
           "social_sources": {"samples": 0, "newest_at": None},
           #: BRIEF 919 added `circadian` and `tz` -- the curve the levels grew
           #: under, which `mood.relieve` reads to ease a need by its real
           #: level; the knob-off reading and the default zone here.
           "circadian": False, "tz": drives_mod.DEFAULT_TZ}
    reference = residents_mod.drives_tick(
        Store.open(tmp_path / "drives-shape.db"), noon)
    assert set(row) == set(reference), set(row) ^ set(reference)
    write_state(rig.store, residents_mod.DRIVES_STATE, row,
                writer=drives_mod.WRITER)

    rig.clock.advance(5.0)
    _scene(rig, runs_in_flight=0, attentive=False)
    _tick(rig)
    restless = rig.social_health()["moment"]
    assert restless["restless"] == 1.0, (
        f"the moment read restless={restless['restless']} from the row the "
        f"mind's own writer shape just wrote")
    expected = moment_mod.explore_period_s(restless=1.0)
    assert tuple(restless["period_s"]) == expected, (
        f"published {restless['period_s']} against the derived {expected}")
    #: AND IT MOVED: the mid band is what the previous stage read, so this is a
    #: difference and not a coincidence of defaults.
    assert tuple(restless["period_s"]) != tuple(idle["period_s"]), (
        f"a fully restless robot draws its goals from the same band as a "
        f"middling one ({restless['period_s']}) -- 142 Part 3's mapping is "
        f"not reaching the policy")
    assert restless["period_s"][1] < idle["period_s"][0] or (
        restless["period_s"][1] <= idle["period_s"][0]), (
        "142 Part 3's bands are meant to TILE: the high band's top lands on "
        "the mid band's floor")

    # -- STAGES 6 AND 7: a HELD look raises focus, and Follow returns ---------
    #: ON THE EPISODE, which is why the scene goes not-attentive between the
    #: looks: `_attentive_seen` carries one credit per episode, so ticks with
    #: `attentive` held True are one look and not several.
    #:
    #: **AND THE LOOK IS HELD SINCE TASK 227** (RYAN-DECISIONS 93): a glance earns
    #: nothing at all now, so this stage drives the hold the scene already calls a
    #: held look (`rows.ATTENTIVE_HELD_S`, which is `FOCUS_LOOK_FULL_S`) and gets a
    #: FULL credit for it. The hold reaches the scene through the row the real
    #: writer builds, as everything in this rig does.
    rig.clock.advance(5.0)
    _scene(rig, runs_in_flight=0, attentive=False)
    _tick(rig)
    before = rig.social_health()["moment"]["best_f"]
    rig.clock.advance(5.0)
    _scene(rig, runs_in_flight=0, attentive=True,
           held_s=rows.FOCUS_LOOK_FULL_S)
    _tick(rig)
    looked = rig.social_health()["moment"]
    assert looked["best_f"] > before, (
        f"a look from him did not raise focus ({before} -> {looked['best_f']}) "
        f"-- 142 Part 2, RYAN-DECISIONS 43")
    assert looked["best_f"] - before > rows.FOCUS_LOOK_FULL / 2.0, (
        f"focus moved by {looked['best_f'] - before:.4f}, which is less than "
        f"half of a full held look {rows.FOCUS_LOOK_FULL}: the raise is arriving "
        f"as decay noise rather than as the look")
    #: STAGE 7 -- Follow again, and since 227 from the FOLLOW band rather than the
    #: trailing one: his ruling is that five to ten seconds of looking adds
    #: strongly, so ONE held look reaches the band where three edges used to be
    #: needed, and the openness that follows it is `engaged`. The discriminating
    #: reading is the pair: the band AND the openness, so a look worth the old flat
    #: 0.2 fails on both rather than on neither.
    assert looked["policy"] == "follow" and looked["policy_who"] == "id:Ryan", (
        looked)
    assert moment_mod.band(looked["best_f"]) == rows.FOCUS_BAND_HIGH, (
        looked["best_f"])
    assert looked["openness"] == rows.OPENNESS_ENGAGED, (
        f"one HELD look reached {looked['openness']!r}; FOCUS_LOOK_FULL is "
        f"{rows.FOCUS_LOOK_FULL} and FOCUS_FOLLOW_F is {rows.FOCUS_FOLLOW_F}, so "
        f"a hold past {rows.FOCUS_LOOK_FULL_S} s reaches engaged on its own")
    assert rig.policy.kind == "follow" and rig.policy.who == "id:Ryan", (
        f"the relay did not take the policy back: {rig.policy!r}")


def test_STAGE_3_THE_PERIODIC_ASIDE_NOW_HAS_ITS_PRODUCTION_CONSUMER():
    """**FLIPPED BY TASK 226, 2026-10-19.** This pinned the opposite for a
    reason that expired: `glance_aside_period_s` owned a cadence nothing called,
    which was the `Gate.decide`/`box_census.sh` shape -- a tested function with
    no subject. Its own text said why it was pinned rather than wired: "an aside
    cadence in the relay is a behaviour change on the head, days before a window
    whose purpose is CONFIRMING, and it is not this brief's item."

    226 is that item, on Ryan's word ("have we disabled the robot's idle
    behavior? It now is just looking at me 100% of the time"). The cadence now
    has exactly one production consumer, and the assertion is the MIRROR of the
    old one: a caller must exist, and it must be the app's seam rather than a
    second copy of the bands somewhere.

    The denominator is still printed, for the reason the old pin recorded: its
    own first version excluded `moment.py` by substring, which also excluded
    `test_social_moment.py`, and reported "no callers anywhere" where the truth
    was "two, both tests". The population is named by DIRECTORY and every
    occurrence is in the message.
    """
    import subprocess

    out = subprocess.run(
        ["git", "grep", "-n", "glance_aside_period_s", "--",
         "brain/", "mind/", "perception/", "body/", "tools/"],
        cwd=REPO, capture_output=True, text=True)
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    assert lines, "the cadence function vanished entirely"
    #: **CALLS AND IMPORTS, NOT MENTIONS.** The first cut of this flipped pin
    #: asserted the name was absent from `gaze_policy.py` and went red on that
    #: module's own COMMENTS explaining why it cannot import the cadence -- the
    #: grep-denominator-matches-the-docstring fault, committed inside the arm
    #: whose predecessor had recorded the same shape two paragraphs up. A
    #: reference is a line that CALLS the function or IMPORTS it.
    def is_reference(line: str) -> bool:
        body = line.split(":", 2)[-1].lstrip()
        if body.startswith("#"):
            return False
        return "glance_aside_period_s(" in body or "import" in body

    production = [ln for ln in lines
                  if not ln.startswith(("tests/", "brain/src/brain/social/moment.py"))
                  and is_reference(ln)]
    #: THE CONSUMER, by name. `app.py:_aside_band` is the seam the driver calls
    #: per draw; `gaze_policy.py` must NOT appear, because it cannot import the
    #: cadence (`social/moment.py` already imports from it -- the reverse is a
    #: cycle) and a hit there would mean somebody copied the bands.
    assert any("brain/src/brain/app.py" in ln for ln in production), (
        "no production caller; occurrences:\n" + "\n".join(lines))
    assert not any("body/gaze_policy.py" in ln for ln in production), (
        "the driver must reach the cadence through its seam, never by import "
        "(that direction is an import cycle); occurrences:\n" + "\n".join(lines))

def test_STAGE_8_THE_HEARTBEAT_KEEPS_THE_FEED_FRESH_WITHOUT_PUSHING_A_FRAME(
        store, tmp_path):
    """Fresh for three horizons without one new frame, then stale when it stops.

    **EVERY INTERVAL HERE IS DERIVED FROM THE CODE UNDER TEST**: the write
    period is `perception.gaze.HEARTBEAT_PERIOD_S` and the span is the relay's
    own `MAX_HORIZON_MS`, because the two sides' numbers are exactly what 149
    item 2 reasoned about ("400 ms is the tightest horizon the relay can ever
    apply to anything this module writes") and a literal 3.0 here would stop
    tracking either of them.
    """
    from brain.body.gaze_policy import Follow

    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    rig.relay.set_policy(Follow("id:Ryan"), now=rig.clock())
    sink = _sink(rig)
    rig.clock.advance(0.5)
    _write(rig, sink, label="Ryan")
    rig.relay.poll(now=rig.clock())
    first = rig.relay_snapshot()
    assert first["feed"]["condition"] == gaze_relay.FEED_RELAYING, first["feed"]
    seq_then = first["cursor"]
    passed_then = rig.driver.counts.passed
    assert passed_then >= 1, "precondition: the target frame reached the policy"

    span_s = 2.0 * gaze_relay.MAX_HORIZON_MS / 1000.0
    assert span_s > gaze_relay.CONDITION_DWELL_S, (
        f"the span {span_s} s does not outlast the condition dwell "
        f"{gaze_relay.CONDITION_DWELL_S} s, so a stale reading could not have "
        f"been REPORTED inside it and this stage would prove nothing")
    elapsed = 0.0
    while elapsed < span_s:
        rig.clock.advance(gaze.HEARTBEAT_PERIOD_S)
        elapsed += gaze.HEARTBEAT_PERIOD_S
        assert sink.heartbeat() is True, "the heartbeat failed to write"
        rig.relay.poll(now=rig.clock())
    beating = rig.relay_snapshot()
    assert beating["feed"]["condition"] == gaze_relay.FEED_RELAYING, (
        f"the feed read {beating['feed']['condition']!r} after {span_s:.1f} s "
        f"of heartbeats: this is 149 item 2's whole claim, and without it an "
        f"idle room reads as perception having stopped")
    #: **WITHOUT BECOMING NEW**, which is the half that makes it honest.
    assert beating["cursor"] == seq_then, (
        f"the cursor moved {seq_then} -> {beating['cursor']}: a heartbeat "
        f"appended a frame, which would be the rejected design (repeating the "
        f"last measurement on a timer is a lie about a MEASUREMENT)")
    assert rig.driver.counts.passed == passed_then, (
        f"the policy saw {rig.driver.counts.passed - passed_then} new frame(s) "
        f"from heartbeats alone")
    assert beating["counters"]["unchanged"] > 0, beating["counters"]
    #: And perception's own counters tell a heartbeat from a frame.
    doc = sink.describe()["counters"]
    assert doc["heartbeats"] > 0 and doc["frames"] == 1, doc

    #: NOW THE WRITER STOPS -- which is the pre-149 world and the fault that
    #: `stale` now names. The same span, the same polls, no writes.
    elapsed = 0.0
    while elapsed < span_s:
        rig.clock.advance(gaze.HEARTBEAT_PERIOD_S)
        elapsed += gaze.HEARTBEAT_PERIOD_S
        rig.relay.poll(now=rig.clock())
    stopped = rig.relay_snapshot()
    assert stopped["feed"]["condition"] == gaze_relay.FEED_STALE, (
        f"the feed read {stopped['feed']['condition']!r} with nobody writing "
        f"for {span_s:.1f} s; `stale` is the one condition that means the "
        f"writer stopped, and if it cannot be reached it names nothing")


def test_STAGE_8_THREE_MISSED_HEARTBEATS_STILL_READ_FRESH(store, tmp_path):
    """`HEARTBEAT_DIVISOR`'s margin, driven rather than argued.

    `gaze.py:297-299` says the period divides the tightest horizon by 4 so
    "three consecutive heartbeats can be missed -- an overrun tick, a failed
    write, a GC pause -- and the document still reads fresh. The margin is
    named so it can be argued with." This is the arm that makes it a
    measurement: writing at THREE times the period must still read fresh, and
    the divisor is read from the module rather than typed.
    """
    from brain.body.gaze_policy import Follow

    assert gaze.HEARTBEAT_DIVISOR >= 2, gaze.HEARTBEAT_DIVISOR
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1")
    rig.relay.set_policy(Follow("id:Ryan"), now=rig.clock())
    sink = _sink(rig)
    rig.clock.advance(0.5)
    _write(rig, sink, label="Ryan")
    rig.relay.poll(now=rig.clock())

    missed = gaze.HEARTBEAT_PERIOD_S * (gaze.HEARTBEAT_DIVISOR - 1)
    span_s = 2.0 * gaze_relay.MAX_HORIZON_MS / 1000.0
    elapsed = 0.0
    while elapsed < span_s:
        rig.clock.advance(missed)
        elapsed += missed
        assert sink.heartbeat() is True
        rig.relay.poll(now=rig.clock())
    snap = rig.relay_snapshot()
    assert snap["feed"]["condition"] == gaze_relay.FEED_RELAYING, (
        f"writing every {missed * 1000:.0f} ms -- "
        f"{gaze.HEARTBEAT_DIVISOR - 1} periods, the margin the module claims "
        f"-- read {snap['feed']['condition']!r}. The divisor's margin is not "
        f"there, and an overrun tick on the robot would show as perception "
        f"having stopped")


# ----------- ITEM 4: the knob set for the window, with and without the sign
#
# The brief asks for "the knob set that gives Follow-by-name and the hold
# without orient", because the DoA sign (146 item 5) is Ryan's physical step and
# gates the orient reflex. **THERE IS NO ORIENT KNOB**: `app.py:2341-2347`
# builds `OrientReflex` inside `if cfg.gaze_policy:` with nothing else to turn
# it off, so `BRAIN_GAZE_POLICY=1` arms the reflex and the Explore boot policy
# together. The set below is therefore the answer, and what it costs is the
# boot policy and nothing else.


def test_ITEM_4_FOLLOW_BY_NAME_AND_THE_HOLD_NEED_ONLY_THE_SOCIAL_KNOB(
        store, tmp_path):
    """`BRAIN_SOCIAL_MOMENT=1`, `BRAIN_GAZE_POLICY=0`: named, held, no orient.

    The social layer reaches the head through `GazeRelay.set_policy`, which the
    gaze-policy knob does not gate -- it chooses the BOOT policy
    (`boot_policy`, `gaze_policy.py:120-122`) and, in `app.py`, whether the
    orient reflex is constructed at all. So with the knob off the robot boots
    at `Follow(None)` (plain face tracking, which is what Ryan confirmed on
    2026-10-09) and the moment still renders `Follow(id:Ryan)` the moment it
    names him, and the frames still pass.

    Driven rather than read off `app.py`: a knob's effect is read from its
    parser AND the branch it selects, and a reading from the file is what put
    the 15:37:50Z flip on the robot believing it enabled tracking.
    """
    rig = Rig(store, tmp_path, gaze_policy_env="", social_moment_env="1")
    assert rig.gaze_policy_on is False
    assert rig.policy.kind == "follow" and rig.policy.who is None, (
        f"the boot policy is {rig.policy!r}; with the knob off it is "
        f"Follow(None), which passes every face frame")
    assert rig.task is not None, "the social task must still be built"

    _scene(rig, runs_in_flight=1)
    _tick(rig)
    named = rig.social_health()["moment"]
    assert named["policy"] == "follow" and named["policy_who"] == "id:Ryan", (
        f"with BRAIN_GAZE_POLICY=0 the social layer did not reach the head: "
        f"{named}. This knob set is the one the window uses while the DoA sign "
        f"is unmeasured, so this is the assertion that it works")
    assert rig.policy.kind == "follow" and rig.policy.who == "id:Ryan"

    sink = _sink(rig)
    for _ in range(4):
        rig.clock.advance(0.5)
        _write(rig, sink, label="Ryan")
        rig.relay.poll(now=rig.clock())
    counts = rig.driver.counts
    assert counts.passed >= 4 and counts.dropped == 0, (
        f"passed {counts.passed}, dropped {counts.dropped}")


def test_ITEM_4_THE_ORIENT_REFLEX_HAS_NO_KNOB_OF_ITS_OWN():
    """The finding behind the set above, pinned at the branch that decides it.

    `OrientReflex` is constructed under `if cfg.gaze_policy:` and under no
    other condition, and `cfg` carries no orient field at all. So "re-arm the
    gaze policy but leave orient off" is not expressible in the environment
    today, and the honest answer to the brief's question is the knob set above
    plus this sentence. Read by AST so a comment cannot satisfy it.

    If someone adds a knob, this reds and item 4's answer changes.
    """
    tree = ast.parse((REPO / "brain/src/brain/app.py").read_text())
    orient_sites = [node for node in ast.walk(tree)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "OrientReflex"]
    assert len(orient_sites) == 1, (
        f"{len(orient_sites)} OrientReflex construction(s) in app.py; the "
        f"finding is about the ONE site and its guard")
    #: The guard, read as the enclosing `if` test's source text.
    guards = []
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            for inner in ast.walk(node):
                if inner in orient_sites:
                    guards.append(ast.unparse(node.test))
    assert "cfg.gaze_policy" in guards, (
        f"the orient reflex's guards are {guards}; the item-4 answer rests on "
        f"it being built by the gaze-policy knob alone")
    #: AND THERE IS NO ORIENT FIELD ON THE CONFIG, which is the other half:
    #: a knob that existed but was unread would be a different finding.
    config = (REPO / "brain/src/brain/app.py").read_text()
    assert "BRAIN_ORIENT" not in config, (
        "app.py now names a BRAIN_ORIENT knob -- the window can arm the gaze "
        "policy with orient off, and item 4's answer in results 152 is stale")


def test_THE_ANSWERER_SITS_UNDER_ITS_OWN_KNOB_AS_APP_PY_HAS_IT(store, tmp_path):
    """**THE RIG'S OWN FIDELITY, and it is a correction of this file.**

    `app.py:2438-2441` builds the `Answerer` only `if cfg.social_answer`, inside
    the `if cfg.social_moment:` block, and `MomentTask` takes `answerer=None`
    happily -- its own comment says why that combination is meaningful: "a
    moment that holds openness and focus and initiates, without answering".
    This rig built it under the moment knob alone while claiming `app.py`'s
    construction line for line, so it could not express the live robot's other
    configuration at all. Found when gx10-1 read `BRAIN_SOCIAL_ANSWER=1` off the
    brain's CHILD (the pid holding 3 fds on the store, not the `uv run`
    wrapper) at 19:3xZ, which is the configuration every other test in this
    file runs under -- so nothing asserted here was wrong, and the gap was the
    case nobody could reach.

    Driven both ways, because a default that selects a code path is a fixture
    and not a default (task 84 B: twenty test files exercised a pipeline the
    robot had stopped running).
    """
    #: ANSWER OFF: the task exists, the moment renders, nothing answers.
    rig = Rig(store, tmp_path, gaze_policy_env="1", social_moment_env="1",
              social_answer_env="")
    assert rig.task is not None and rig.moment is not None
    assert rig.answerer is None, "the answerer was built with its knob off"
    assert rig.task._answerer is None
    _scene(rig, runs_in_flight=1)
    _opening(rig)
    _tick(rig)
    named = rig.social_health()["moment"]
    assert named["policy"] == "follow" and named["policy_who"] == "id:Ryan", (
        f"the moment stopped holding the head when the ANSWER knob went off: "
        f"{named}. The two knobs are independent and this is the combination "
        f"app.py calls meaningful")
    assert rig.task.answered == 0, (
        f"answered={rig.task.answered} with no answerer built at all")
    assert _emotion_frames(rig) == [] and _act_rows(rig) == []

    #: ANSWER ON: the live configuration, and the one every other test uses.
    live = Rig(Store.open(tmp_path / "answer-on.db"), tmp_path,
               gaze_policy_env="1", social_moment_env="1", social_answer_env="1")
    assert live.answerer is not None and live.task._answerer is not None
    #: AND THE DEFAULT IS THE MOMENT'S OWN VALUE, so every call site in this
    #: file that names two knobs still builds what it did before the fix.
    both = Rig(Store.open(tmp_path / "default.db"), tmp_path,
               gaze_policy_env="1", social_moment_env="1")
    assert both.social_answer_on is True and both.answerer is not None
