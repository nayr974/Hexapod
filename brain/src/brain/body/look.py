"""`[LOOK:<ref>]` resolved by the brain into one `look_at` frame (contract 4.11).

Task 38 Part B.3. This is what closes Pi-side item 1 -- the object look -- on
the body package that IS the app on the robot (`body/src/body`, 0.8.10), and
it is deliberately additive: the frame it adds is new, and nothing the app
already reads changes.

WHAT IT DOES

  It wraps the engine's `broadcast`, the way `brain/console/events.py:
  frame_tap` already does, and watches the frames going out. It accumulates
  each run's `assistant_delta` text and, the first time a COMPLETE
  `[LOOK:<ref>]` appears in it, resolves the ref through the
  `object_bearing` route and puts one `look_at` on the same broadcast.

WHY IT WATCHES THE DELTAS RATHER THAN THE TERMINAL

  Two reasons, and the second is a live finding.

  1. The head should turn while the robot is speaking, which is what the app
     on the robot does today by parsing the tag out of the delta stream. That
     app is `body/src/body` at 0.8.10 -- `app` and `version` on
     `http://192.168.88.2:8765/status` say so. Waiting for the terminal would
     turn it after the reply was written.

  2. **A tag split across a delta boundary matched neither half.** On run
     `rc6c907da4b13` an `[EMOTION:` split across two deltas matched neither
     strip, stayed in the text as prose, "and the robot said 'EMOTION
     focused' out loud -- three times in one reply"
     (`brain/gateway_voice/session.py:2002-2015`, contract 4.3). Matching on
     the ACCUMULATED text rather than on each delta is the shape that cannot
     have that fault: `[LO` + `OK:shelf]` is one complete tag by the time the
     second delta lands, and `tests/rules/test_body_look_at.py` drives
     exactly that.

  The grammar is not re-spelled here. `brain/context/emotion_tags.py:
  parse_tags` is the one parser for `[LABEL:param]` and this reads its
  `ActionTag` list, because a second regex for the same grammar is how two
  spellings of one rule drift apart.

WHAT IT DOES NOT CHANGE, AND THIS IS THE CONSTRAINT

  **The tag is NOT stripped from `assistant_delta` here.** Contract 4.3's
  plain-text delta is a v2 change this part does not make, and the app on the
  robot parses the emotion tag out of the delta stream itself (reason 1
  above), so stripping it here would take away the bytes that app acts on.
  What this adds is one more frame: `look_at`, which v1 section 2.2 says a
  body ignores with no effect and no reply if it does not handle the type
  ("a reimplementation of the body must still ignore unknown types",
  v1 section 4). So this is additive by the contract, not by a fallback.

  RETIRED FRAMING, 2026-10-14. This block used to say the parser "stays as
  it is for the old app" and that "the shell acts on it; the old app does not
  notice it". There is no old app and no second deployed app: `body/src/body`
  IS the application running on the robot (`app`/`version` on
  `http://192.168.88.2:8765/status` read `body` / `0.8.10` on 2026-10-14),
  and it DOES handle `look_at` -- `motion/consumer.py`'s `_on_look_at`,
  counted on `/status` at `motion.look_at` (`open_loop` read 0 that day).
  `~/Repos/RRRobot` is a read-only SOURCE tree for ported rules and runs
  nowhere. The "way back from every Phase 5 slice" argument rested on that
  second app and does not survive it.

THE PERSON BRANCH IS OFF IN CODE, AND WAS OFF TWICE

  `object_bearing`'s person branch (task 35 Part H) is off by its own flag
  `PERCEPTION_OBJECT_BEARING_PERSONS`, and this route passes `persons=False`
  explicitly as well. The reason is a measurement, not a preference: results
  36 Part G.5 item 2 found that `core_tools._handle_look` **falls through**
  to the Pi's own wide-attention selector on `found: false`, and that client
  is live -- 142,262 `faces.json` pulls, 141,343 found, in one day on
  2026-09-13. An answer from the brain STOPS that fall-through and replaces a
  closed loop with an open one (`look_yaw_with_hold(yaw_deg, 0.5, 2.5)`: 3 s,
  no lock, no re-acquire). Whether a `kind: person` answer should instead arm
  the body's selector is Pi-side item 14 and task 38 Part D.4's decision,
  "made against the real motion code"; the flag flips only if that answer
  makes it safe. `LOOK_AT_PERSONS` here is the second half of the same switch
  so that flipping one does not silently flip the route.

  **RYAN, 2026-10-01: "Looking at people can go on."**
  (`docs/RYAN-DECISIONS.md` entry 16.) The measurement above is not retracted
  -- the fall-through is still what an answer replaces -- it is OVERRULED, by
  the person whose robot it is, and it goes on at a restart. The default in code
  stays `False` so that the fail-safe is the old behaviour; the ruling is
  carried by `LOOK_AT_PERSONS_ENV` in the brain's env file, read by
  `brain/app.py` and passed in here. Part D.4's "decided against the real
  motion code" is now a thing to WATCH rather than a gate to pass: if the open
  loop misbehaves on a person, the way back is removing one env line.

THE CONFIDENCE FLOOR IS THE BRAIN'S OWN, AND THAT IS A CHANGE OF STATUS

  The floor was inherited as a MIRROR. `_try_object_look` refuses the turn
  when `yaw_deg is None or bearing_conf < 0.25` (`_OBJECT_LOOK_MIN_CONF`,
  transcribed in `brain/console/perception_views.py`'s header), so the brain
  applied the same number on the reasoning that the Pi would refuse the turn
  anyway and commanding one would be pointless.

  **THAT REASONING NO LONGER HOLDS AND THE VALUE HAS NOT BEEN RE-DECIDED.**
  `_try_object_look` lives ONLY in `~/Repos/RRRobot`
  (`robot/src/rrrobot/tools/core_tools.py:261`, measured 2026-10-14: zero
  definitions of it in this repo), which is a read-only SOURCE tree for
  ported rules and runs nowhere. The application on the robot is
  `body/src/body` at 0.8.10, and it applies NO bearing-confidence floor at
  all -- `bearing_conf|MIN_CONF|min_conf` matches 0 lines under
  `body/src/body/` on that date. So `LOOK_MIN_BEARING_CONF` is not mirroring
  a downstream refusal any more; it is the ONLY floor, which makes it a
  policy nobody has reviewed as one rather than a transcription. A
  `[LOOK:x]` below it still produces no frame -- what is no longer true is
  that the body would have refused the same look.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from . import v2

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: `emotion_tags.ACTION_TAG_RE`'s label for this tag. One spelling.
LOOK_LABEL = "LOOK"

#: Transcribed from `_OBJECT_LOOK_MIN_CONF` in `~/Repos/RRRobot`'s
#: `tools/core_tools.py` -- PROVENANCE ONLY, that tree runs nowhere. The
#: original comment here said "below this the Pi refuses the turn, so the
#: brain does not command one either"; the app on the robot
#: (`body/src/body`, 0.8.10) has no bearing-confidence floor, so this is the
#: only one and it has never been decided on its own merits. See the module
#: docstring's floor section.
LOOK_MIN_BEARING_CONF = 0.25

#: Contract 4.11's `hold_ms`. 2.5 s MATCHES THE LIVE APP, re-measured
#: 2026-10-14: `body/src/body/motion/consumer.py:108-109` carries
#: `LOOK_TURN_DURATION_S = 0.5` and `LOOK_HOLD_DURATION_S = 2.5`, and
#: `_on_look_at` passes those explicitly, so `look_yaw_with_hold`'s own
#: signature defaults (0.45 / 2.0) are never the ones in force. Unlike the
#: floor above, this number survived the move -- "the app being replaced"
#: was the old framing, not a wrong figure (results 36 G.5 item 2).
LOOK_HOLD_MS = 2500

#: TASK 113: the look horizon is ONE constant and it lives at the route, as
#: `perception_views.OBJECT_MAX_AGE_S` -- read through the same lazy import this
#: module already uses, so a second spelling of the number cannot drift from it.
#: `max_age_s=None` below means "the route's constant".

#: Task 35 Part H's person branch. **THE CODE DEFAULT STAYS FALSE** and it is
#: the fail-safe: a brain whose env file is missing, truncated or not yet
#: written looks at no one, which is the state results 36 G.5 item 2 argued for
#: (see the module docstring). Ryan's ruling of 2026-10-01 turns it on at the
#: box, not here -- the knob below is how, and this line is what the knob
#: overrides.
LOOK_AT_PERSONS = False

#: THE SETTING, named here with the code that obeys it and read by the CALLER
#: -- exactly as `sev.MOTIONFIRE_GRACE_ENV` is named in the module it governs
#: and read by `tick.build_stages`. This module does NOT touch `os.environ`:
#: `brain/app.py` reads it into `Config.look_at_persons` with the same `_flag`
#: every other brain env flag goes through, and passes it to `look_at_tap` at
#: construction. One name, one reader, and a config line rather than a code
#: edit (results 42 Part D's finding).
#:
#: THIS IS NOT `PERCEPTION_OBJECT_BEARING_PERSONS`, AND BOTH LIVE IN
#: `brain.env`. That one is `perception_views.OBJECT_BEARING_PERSONS`, read at
#: MODULE IMPORT by the brain's own process -- its comment
#: (`brain/console/perception_views.py:1400-1433`) says in terms that despite
#: the prefix it belongs in `~/.config/hexapod/brain.env` and NOT in
#: `perception.env`, "and the wrong-file mistake is the silent one". So this is
#: two gates in one file, not two files.
#:
#: THEY GATE DIFFERENT THINGS AND DO NOT HAVE TO AGREE. `object_bearing` does
#: `people_enabled = OBJECT_BEARING_PERSONS if persons is None else
#: bool(persons)` (same file, `:1721`), and `look_at_for` ALWAYS passes
#: `persons=` explicitly -- never `None` -- so this knob alone decides what the
#: robot's `[LOOK:<name>]` resolves. The other one only sets the default for
#: the console route's own callers.
#:
#: AND THE TWO VOCABULARIES DIFFER. `app._flag` here is a denylist: anything
#: that is not `0`, `false`, `off`, `no` or empty is ON. `OBJECT_BEARING_PERSONS`
#: is an allowlist: only `1`, `true`, `yes`, `on`. `=maybe` turns this one ON
#: and that one OFF. Not reconciled here, because changing either vocabulary
#: changes every flag that shares it; recorded so the next reader of one line
#: does not infer the other.
LOOK_AT_PERSONS_ENV = "BRAIN_LOOK_AT_PERSONS"

#: How many live runs' reply text the tap holds at once, and how much of each.
#: A bound, not a tuning: a run whose terminal never arrives must not grow a
#: buffer for ever, and a reply long enough to matter has emitted its tag
#: thousands of characters earlier.
MAX_LIVE_RUNS = 8
MAX_RUN_CHARS = 16_384


def glance_for(store: Any, label: str, *, then: Any = None,
               now: float | None = None,
               hold_ms: int = LOOK_HOLD_MS) -> Any:
    """BRIEF 452 RULING (6): a `Glance` at a scene object, or None.

    The look-at-object primitive the social layer and the mind call: the
    label resolves exactly as the `[LOOK:<object>]` tag does (`look_at_for`
    through `perception_views.object_bearing`, the Pi's `bearing_conf` floor,
    the age cap and the pose compensation), and the glance dwells the tag's
    own hold. None whenever the tag would send nothing -- the head is never
    turned toward an absence.
    """
    from .gaze_policy import Glance

    frame = look_at_for(store, label, hold_ms=hold_ms, now=now)
    if frame is None:
        return None
    return Glance(who=None, dwell_s=float(hold_ms) / 1000.0, then=then,
                  label=str(label).strip(), yaw_deg=float(frame["yaw_deg"]),
                  pitch_deg=float(frame.get("pitch_deg") or 0.0))


def look_at_for(
    store: Any,
    ref: str,
    *,
    persons: bool = LOOK_AT_PERSONS,
    min_conf: float = LOOK_MIN_BEARING_CONF,
    hold_ms: int = LOOK_HOLD_MS,
    max_age_s: float | None = None,
    now: float | None = None,
    ts: str | None = None,
    face_live: Callable[[str], bool] | None = None,
) -> Frame | None:
    """One resolved `look_at`, or None when the brain has no answer.

    None on every one of: an empty ref, a route that raised, `found: false`,
    a null `yaw_deg`, and a `bearing_conf` under the Pi's floor. None means
    "say nothing", never "say zero": a `look_at` at yaw 0 is a command to
    face straight ahead, which is not what "I do not know where that is"
    means, and it is the exact shape of the fault this project keeps finding
    (a check that measures nothing, a bearing that is really an absence).

    `pitch_deg` is 0.0 because the route's `elevation_rad` is `None` on every
    answer it can give -- `perception/objects.py` stores no elevation -- and
    the contract's frame requires a number. That is a floor, recorded here,
    not a measurement.
    """
    token = str(ref or "").strip()
    if not token:
        return None
    # Imported here, not at module import: `console/perception_views.py` is
    # the console's module and `brain/body/` is on the socket path. A lazy
    # import keeps the socket importable if the console tree ever grows a
    # dependency the body does not have, and costs one dict lookup per call.
    from ..console import perception_views

    try:
        # `max_age_s=None` asks the route NOT to apply its own age bound, so
        # this call site can see the age of a bearing it is about to refuse and
        # SAY it. The route applies the bound for every other consumer (the Pi),
        # and the cap compared against here is the route's own constant, so the
        # horizon is one number however it is reached. The row bound still
        # applies, and it is a safety bound far above an hour's rows.
        answer = perception_views.object_bearing(store, token, persons=persons,
                                                 now=now, max_age_s=None)
    except Exception:  # noqa: BLE001 - a bearing is never worth a turn
        log.warning("look_at: the object_bearing route raised for %r", token,
                    exc_info=True)
        return None
    if not answer.get("found"):
        return None
    # TASK 111 D.6. The body's reader treats `yaw_deg` as ABSOLUTE -- it pulls
    # head.yaw + body_yaw hard toward it (`consumer.py:247-249`,
    # `manager.py:452-454`) -- and the route's `yaw_deg` is CAMERA-relative
    # (`IDENTITY_TF`). They agree only at head yaw 0, so every look that
    # resolved was off by exactly the current head yaw.
    #
    # The answer now carries the compensated angle beside it (task 111 D.1,
    # migration 0017), taken at the tick the bearing was taken, with the pose
    # it used. **`yaw_frame` is what decides, not the presence of a number**:
    # that check is the whole of this fix, and reading `body_yaw_deg` without
    # it would be the same defect with a different number in it.
    #
    # NO ARITHMETIC HERE, deliberately. The one subtraction lives in
    # `room.py`, where the bearing and the pose are in hand at the same
    # instant; a second spelling of it at this call site is how an axis ends
    # up mirrored in one place and not the other. And the brain has only
    # TODAY's head yaw, while this bearing may have been taken during another
    # pan -- `located: false` is an answer from memory.
    #
    # `head_camera` falls through to exactly today's behaviour rather than
    # refusing. Every row in the store reads `head_camera` until perception
    # has run against a body reporting a pose, and refusing would turn the one
    # look that resolves every eleven days into none.
    #
    # **BRIEF 378: A `head_camera` YAW IS CONVERTED, NOT SENT AS AN ABSOLUTE.**
    # The fall-through above sent the camera-relative angle to a body that
    # reads it as absolute, so a [LOOK:ryan] with him 4.3 deg left of centre
    # and the head at 34.7 deg turned the head to 4.3 -- 30 deg off him. A
    # `head_camera` answer is one perception took with NO pose (it names
    # `body` whenever it had one), so the pose used is the brain's own
    # `state.body_pose` while it is fresh (`perception_views.head_yaw_now`);
    # the answer's own `head_yaw_deg` is not read under a frame that does not
    # claim it -- the frame name decides, as above. AND ONLY FOR A BEARING THE
    # TRACKER STILL HOLDS (`IN_VIEW_GRACE_S`): today's head is the head the
    # bearing was taken with only while the bearing is live; one from memory
    # may have been taken during another pan, and adding today's yaw to it is
    # the D.6 defect a third way (the route's own comment). Otherwise, and
    # with no fresh pose, the old fall-through remains, named `head_camera`.
    frame = answer.get("yaw_frame") or "head_camera"
    if frame == "body" and answer.get("body_yaw_deg") is not None:
        yaw = answer.get("body_yaw_deg")
    else:
        yaw = answer.get("yaw_deg")
        head = None
        seen = answer.get("last_bearing_age_s")
        live = (isinstance(seen, (int, float)) and not isinstance(seen, bool)
                and float(seen) <= perception_views.IN_VIEW_GRACE_S)
        if yaw is not None and live:
            head = perception_views.head_yaw_now(
                store, time.time() if now is None else float(now))
        if yaw is not None and head is not None:
            yaw = perception_views.head_camera_to_body_deg(yaw, head)
            frame = "body"
    if yaw is None:
        return None
    try:
        conf = float(answer.get("bearing_conf") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    if conf < min_conf:
        log.info(
            "look_at: %r resolved at %.1f deg in %s but bearing_conf %.3f is "
            "under the Pi's own %.2f floor; no frame sent",
            token, float(yaw), frame, conf, min_conf,
        )
        return None
    # `kind` is served by the route only in the state that can also answer
    # `person` (task 35 H). With the branch off the route answers objects
    # alone, so `object` is the truthful kind; the `.get` is what makes this
    # right on the day the flag flips rather than a second thing to remember.
    kind = answer.get("kind") or "object"
    if kind not in v2.LOOK_KINDS:
        kind = "raw"
    # TASK 113 E.8. The age, read once and used twice: to refuse, and to say so.
    # `last_bearing_age_s` is the row's own `last_seen` against `now` -- the
    # route has served it on every answer since task 35 H and nothing read it.
    cap = (perception_views.OBJECT_MAX_AGE_S if max_age_s is None
           else float(max_age_s))
    age = answer.get("last_bearing_age_s")
    try:
        age_s = float(age) if age is not None else None
    except (TypeError, ValueError):
        age_s = None
    # A row with no stamp cannot be aged and keeps the benefit of the doubt,
    # which is the rule `_persistence_now` already applies to an unstamped row
    # (`perception_views.py:1390-1391`); a second spelling of that judgement
    # here would be the thing to argue with, not the silence.
    #: BRIEF 378: A STALE BEARING IS NOT SENT WHILE THE TRACKER HAS HIM. Past
    #: the tracker's own in-view limit (`perception_views.IN_VIEW_GRACE_S`, the
    #: roster's 4 s) a person's bearing is where he WAS, and if a live face
    #: track on that same person exists the head is already following him: a
    #: look to the old bearing would only turn it off his face.
    key = answer.get("object_id")
    if (kind == "person" and age_s is not None
            and age_s > perception_views.IN_VIEW_GRACE_S
            and face_live is not None and isinstance(key, str) and key):
        try:
            tracked = bool(face_live(key))
        except Exception:  # noqa: BLE001 - a bearing is never worth a turn
            tracked = False
        if tracked:
            log.info(
                "look_at: %r resolved at %.1f deg in %s but it is %s s old, past "
                "the tracker's %s s, and a live face track has him; no frame sent",
                token, float(yaw), frame, age_s, perception_views.IN_VIEW_GRACE_S)
            return None
    if age_s is not None and age_s > cap:
        # NOT "resolved to nothing". A refusal that says only that is
        # indistinguishable from a ref the route cannot answer at all, and the
        # difference between "your desk is too old" and "I have never seen a
        # desk" is the whole of what the next reader needs.
        log.info(
            "look_at: %r resolved at %.1f deg in %s but it was last seen %s s "
            "ago, past the %s s cap; no frame sent",
            token, float(yaw), frame, age_s, cap,
        )
        return None
    # The frame is on the line so the first `[LOOK:` turns after a pose arrives
    # are readable from the log alone, without going to the store to find out
    # which branch answered -- and since E.8 the AGE is too, because "aimed at
    # where it was last seen" and "aimed at what it can see" are the same line
    # otherwise. `located` is the route's own word for which one this was.
    log.info("look_at: %r -> %.1f deg in %s (last seen %s s ago, located %s, "
             "head %s, pose age %s)",
             token, float(yaw), frame, age_s, answer.get("located"),
             answer.get("head_yaw_deg"), answer.get("pose_age_s"))
    return v2.build_look_at(
        yaw_deg=float(yaw),
        pitch_deg=0.0,
        kind=kind,
        label=token,
        hold_ms=int(hold_ms),
        ts=ts,
    )


class LookAtTap:
    """The engine's `broadcast`, wrapped: deltas in, at most one `look_at` out.

    One per brain process. `__call__` has the `broadcast` signature so it can
    be handed straight to `RunEngine(broadcast=...)`, which binds the callable
    it is given at construction -- the same reason `frame_tap` is returned
    rather than installed.
    """

    def __init__(
        self,
        store: Any,
        downstream: Callable[[str, Frame], None],
        *,
        persons: bool = LOOK_AT_PERSONS,
        max_runs: int = MAX_LIVE_RUNS,
        max_chars: int = MAX_RUN_CHARS,
        face_live: Callable[[str], bool] | None = None,
    ) -> None:
        self.store = store
        self.downstream = downstream
        self.persons = persons
        #: BRIEF 378: `(person key) -> bool`, is a live face track on them.
        self.face_live = face_live
        self.max_runs = max_runs
        self.max_chars = max_chars
        #: run_id -> accumulated reply text, oldest first.
        self._text: OrderedDict[str, str] = OrderedDict()
        #: run_ids that have already spent their one look.
        self._looked: set[str] = set()
        #: BRIEF 651: run_id -> the `look_at` this run's tag sent, until the
        #: run's terminal. A bare `camera` later in the same reply photographs
        #: what this look turned to (`look_of`).
        self._sent: dict[str, Frame] = {}
        self.asks = 0
        self.sent = 0
        self.unresolved = 0

    def __call__(self, session_id: str, frame: Frame) -> None:
        # The robot is served first and this second, exactly as the console
        # tap is ordered: nothing here may delay a delta.
        try:
            self.downstream(session_id, frame)
        finally:
            try:
                self._observe(session_id, frame)
            except Exception:  # noqa: BLE001 - never break the broadcast
                log.exception("look_at: the tap raised on a %s frame",
                              (frame or {}).get("type"))

    def snapshot(self) -> dict[str, Any]:
        return {"asks": self.asks, "sent": self.sent,
                "unresolved": self.unresolved, "live_runs": len(self._text)}

    # -- the watch ----------------------------------------------------------

    def _observe(self, session_id: str, frame: Frame) -> None:
        if not isinstance(frame, dict):
            return
        kind = frame.get("type")
        run_id = str(frame.get("run_id") or "")
        if kind == "run_state":
            # Contract 4.4: the terminal. Whatever this run was going to ask
            # for, it has asked.
            self._text.pop(run_id, None)
            self._looked.discard(run_id)
            self._sent.pop(run_id, None)
            return
        if kind != "assistant_delta" or not run_id or run_id in self._looked:
            return
        text = (self._text.get(run_id) or "") + (frame.get("text") or "")
        if len(text) > self.max_chars:
            text = text[-self.max_chars :]
        self._text[run_id] = text
        self._text.move_to_end(run_id)
        while len(self._text) > self.max_runs:
            dropped, _ = self._text.popitem(last=False)
            self._looked.discard(dropped)
            self._sent.pop(dropped, None)
        ref = self._first_look(text)
        if ref is None:
            return
        # One look per run, decided here and not after the resolve: a ref the
        # route cannot answer must not make the brain re-resolve it on every
        # remaining delta of the reply.
        self._looked.add(run_id)
        self.asks += 1
        #: BRIEF 798b (5): the resolve reads the room's objects
        #: (`perception_views._located_objects`: median 148 ms, 1,009 ms on
        #: the loop inside his reply's delta). On the loop it runs on its own
        #: worker thread and the frame is sent back on the loop when made;
        #: the deltas go on meanwhile.
        from ..store.read_ahead import on_the_loop, submit_off_the_loop

        if on_the_loop():
            loop = asyncio.get_running_loop()
            store, persons, face_live = self.store, self.persons, self.face_live

            def resolve() -> None:
                try:
                    made = look_at_for(store, ref, persons=persons, face_live=face_live)
                except Exception:  # noqa: BLE001 - a bearing is never worth a turn
                    log.warning("look_at: the resolve raised for %r", ref, exc_info=True)
                    made = None
                loop.call_soon_threadsafe(self._resolved, session_id, run_id, ref, made)

            submit_off_the_loop("look-at", resolve)
            return
        self._resolved(session_id, run_id, ref,
                       look_at_for(self.store, ref, persons=self.persons,
                                   face_live=self.face_live))

    def _resolved(self, session_id: str, run_id: str, ref: str,
                  frame_out: Frame | None) -> None:
        """One `[LOOK:]`'s resolve, on the loop: the frame sent, or counted
        unresolved. Never raises into the broadcast."""
        try:
            self._send_resolved(session_id, run_id, ref, frame_out)
        except Exception:  # noqa: BLE001 - never break the broadcast
            log.exception("look_at: sending the resolved look raised")

    def _send_resolved(self, session_id: str, run_id: str, ref: str,
                       frame_out: Frame | None) -> None:
        if frame_out is None:
            self.unresolved += 1
            log.info("look_at: [LOOK:%s] on run %s resolved to nothing; the "
                     "body keeps its own behaviour", ref, run_id)
            return
        self.sent += 1
        log.info("look_at: [LOOK:%s] -> %s deg (%s) on run %s",
                 ref, frame_out["yaw_deg"], frame_out["kind"], run_id)
        self._sent[run_id] = frame_out
        self.downstream(session_id, frame_out)

    def look_of(self, run_id: str) -> Frame | None:
        """BRIEF 651: the `look_at` this run's `[LOOK:]` sent, or None.

        Asked by `camera` with no target: a reply that tagged a look and then
        called the camera photographs what the look turned to. None for a run
        with no look, one whose look resolved to nothing, and one past its
        terminal.
        """
        frame = self._sent.get(str(run_id or ""))
        return None if frame is None else dict(frame)

    @staticmethod
    def _first_look(text: str) -> str | None:
        """The first COMPLETE `[LOOK:<ref>]` in the accumulated reply.

        Through `emotion_tags.parse_tags`, which is the one parser for this
        grammar. A half-arrived tag matches nothing there, which is what makes
        accumulating the right shape rather than a workaround.
        """
        from ..context.emotion_tags import parse_tags

        _, tags = parse_tags(text)
        for tag in tags:
            if tag.label == LOOK_LABEL and tag.param:
                return tag.param
        return None


def look_at_tap(
    store: Any,
    downstream: Callable[[str, Frame], None],
    **kwargs: Any,
) -> LookAtTap:
    """`frame_tap`-shaped constructor, for `brain/app.py`'s wiring line."""
    return LookAtTap(store, downstream, **kwargs)


__all__ = [
    "LOOK_AT_PERSONS",
    "LOOK_AT_PERSONS_ENV",
    "LOOK_HOLD_MS",
    "LOOK_LABEL",
    "LOOK_MIN_BEARING_CONF",
    "MAX_LIVE_RUNS",
    "MAX_RUN_CHARS",
    "LookAtTap",
    "glance_for",
    "look_at_for",
    "look_at_tap",
]
