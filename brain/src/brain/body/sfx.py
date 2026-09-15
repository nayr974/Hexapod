"""The two sounds the old app made that were not speech, given their caller.

Task 39 Part F.2. `v2.build_sfx` was written by Part A.3 with the rest of the
v2 emitters and **had no caller anywhere in `brain/src/brain`**. The body's half
was finished and waiting: `body/shell/audio.py:_on_sfx` handles the frame,
`body/shell/sfx.py` renders nine banks at construction (361,564 bytes,
synthesised, no asset file), `beeps_enabled` is true, and `sfx.played` on the
body's `/status` has read **0 for the whole life of the shell**. The robot has
never made a sound that was not speech.

WHAT THIS SENDS, AND WHY EXACTLY THESE TWO

  `docs/rules/body-audio.md` sections 13 and 14 extract the old app's sfx
  behaviour, and a read of `~/Repos/RRRobot` at `487a4db` gives the cadence
  each sound actually had. Of the nine banks, **two are events the brain owns**
  -- it is the brain that knows a reply is being waited for and the brain that
  calls a tool -- and those two are the ones here:

  1. **The filler on a long hold.** The old app armed a delayed task the moment
     the brain's ack came back with a real `run_id`
     (`audio_coordinator.py:1762`, right after the null-run early return at
     `:1746-1752`, whose comment is "Stay silent (no chirp, no thinking loop)")
     and cancelled it on the first reply delta. The delay is
     `_THINKING_DELAY_S: Final[float] = 1.0` (`audio_coordinator.py:107`),
     declared as "How long chat.send is allowed to wait for a first reply delta
     before the looping 'thinking' sound starts... Cancelled on first delta (no
     sound at all) for the median case (~700 ms response)". **That is this
     module's whole shape**, moved one hop upstream: the brain now arms the
     timer, because under body protocol v2 the brain is what knows.

  2. **The tool chirp, on tool START only.** `main.py:641-643` wires
     `set_on_tool_call(lambda _name: self.audio.bridge.play_tool_chirp())` to
     the brain's `tool_call` frame, which the old brain broadcast *before*
     executing ("Surface the call AS IT HAPPENS", `engine.py:1289-1291`).
     **There is no tool-end or tool-result frame in that protocol at all** --
     one `"type": "tool"` broadcast exists in the whole of the old brain -- so
     one chirp per call, at the start, is not a choice this module is making.
     This brain's `turn/engine.py:2644` emits the same frame at the same point.

WHAT THIS DELIBERATELY DOES NOT SEND, AND THAT IS MOST OF THEM

  A sound the person did not ask for is worse than silence, and six of the nine
  banks are not the brain's to fire:

  * `clobber` and `reject` are **VAD facts**. The clobber beep is queued after
    `speaker.clear()` on a barge that interrupted audible audio, and the
    ordering is the rule (13); `reject` needs the retracted burst's duration
    against `_REJECT_BEEP_MIN_DURATION_S = 0.5`. Both are known on the body,
    at the moment they happen, and neither survives the trip to the brain and
    back with its timing intact.
  * `face_lock` is a **camera fact** -- the genuine scanning-to-tracking edge
    (`camera_worker.py:1588-1590`), deliberately not the CALM_HOLD re-acquire.
  * `greeting` is the first sound the app makes, at its own startup, before any
    brain is necessarily reachable.
  * `ack` IS a brain-ack event (`audio_coordinator.py:1760`) and is the one
    real candidate. It is left out on purpose: the old app gated it on
    `play_chirp = not (reply_was_audible or clobbered_tts)` and forced it off
    on a MERGE resend, "one chirp per utterance"
    (`audio_coordinator.py:1589-1591`) -- state about what the SPEAKER was
    doing, which this tap does not have. Sending it ungated would put a chirp
    on top of a reply the robot was already speaking. It wants the barge state
    and a decision from Ryan about whether every turn should click, not a
    guess from here.
  * `thinking_intro` is not sent by anybody: the body plays it itself as phase
    one of the loop (`_start_thinking_loop`), exactly as the old app did.

THE LOOP BANK IS `ambient`, NOT `thinking`, AND THAT IS NOT A TYPO

  The old app's two-phase wait is one `_thinking_intro_bank` clip and then a
  loop over **`_ambient_bank`** (`audio_subprocess.py:2434-2442`, then
  `2443-2466`). `build_thinking_bank` is built at boot and reached only as the
  fallback `self._ambient_bank or self._thinking_bank` (`:2443`) -- and
  `_ambient_bank` is never empty, so in service **the `thinking` bank never
  played a single clip**. The shell reproduces the split faithfully: its
  `ambient` bank is rendered at `think * 0.6` and its `thinking` bank at
  `think`, matching the old peaks (`_AMBIENT_PEAK = 0.040 * _THINKING_VOL`
  against the intro's `0.21`). Sending `thinking` would work, and would be
  louder than anything the robot has ever played under a reply. So: `ambient`.

WHAT THE BODY DOES WITH IT, WHICH IS WHY THERE IS NO TIMER DOWNSTREAM

  `_on_sfx` dispatches `thinking` and `ambient` into `_start_thinking_loop`,
  whose cadence is the speaker's backpressure and never a clock (rules 14, "the
  loop is `while not stop: pick a clip; await speaker.write(clip)`"). It also
  breaks itself the moment a speech run starts. The `stop` frame this tap sends
  on the first delta is therefore the second of two independent stops, not the
  only one -- which is the right way round for a sound that must not outlive
  the wait it fills.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from . import v2

log = logging.getLogger(__name__)

Frame = dict[str, Any]

#: `audio_coordinator.py:107`'s `_THINKING_DELAY_S`, carried whole with its
#: reason: "Cancelled on first delta (no sound at all) for the median case
#: (~700 ms response)". It is a value to re-measure against this brain's
#: latency, not a constant of nature -- but it is carried rather than invented,
#: because the number a person already lived with is the safe starting point
#: for a sound they did not ask for. Note the old app's own docstrings still
#: say "3 s" in two places (`audio_ipc.py:181`, `filler_sounds.py:1074`); the
#: live value was 1.0, and `docs/rules/body-audio.md` section 17 is the list of
#: comments that disagree with their code.
THINKING_DELAY_S = 1.0

#: The bank the wait LOOPS. See the module docstring: the old app looped
#: ambient and never played the `thinking` bank at all.
THINKING_BANK = "ambient"

#: One chirp per tool call, at the call's start. There is no end frame.
TOOL_BANK = "tool"

#: How many sessions' pending waits are tracked at once. A bound, not a
#: tuning: this brain serves one robot and `reachy` is the only session that
#: has ever reached a body, but a tap that grew a dict entry per session id
#: for ever is the fault `look.py:MAX_LIVE_RUNS` exists to refuse.
MAX_LIVE_SESSIONS = 8


class _Wait:
    """One session's pending or running filler, and nothing else.

    `timer` is armed and cancelled; `playing` says whether a `stop` is owed.
    Both are needed: a wait cancelled before the delay elapsed must NOT send a
    stop for a loop that never started, or the body pops a `_sfx_stop` entry
    that is not there and the next real stop has nothing to set.
    """

    __slots__ = ("run_id", "timer", "playing")

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.timer: asyncio.TimerHandle | None = None
        self.playing = False


class SfxTap:
    """`frame_tap`-shaped: wraps `broadcast`, watches, and puts `sfx` on it.

    Modelled on `look.py:LookAtTap`, including the two rules that matter more
    than anything this class decides: **the robot is served first** (the
    downstream call happens before a single byte is looked at), and **the tap
    never breaks the broadcast** (every observation is inside a `try`, because
    a reply must not be lost over a beep).
    """

    def __init__(
        self,
        downstream: Callable[[str, Frame], None],
        *,
        delay_s: float = THINKING_DELAY_S,
        max_sessions: int = MAX_LIVE_SESSIONS,
    ) -> None:
        self.downstream = downstream
        self.delay_s = float(delay_s)
        self.max_sessions = max_sessions
        self._waits: OrderedDict[str, _Wait] = OrderedDict()
        self.armed = 0
        self.filler_sent = 0
        self.filler_stopped = 0
        self.tool_sent = 0
        self.cancelled_before_sound = 0

    def __call__(self, session_id: str, frame: Frame) -> None:
        try:
            self.downstream(session_id, frame)
        finally:
            try:
                self._observe(session_id, frame)
            except Exception:  # noqa: BLE001 - never break the broadcast
                log.exception(
                    "sfx: the tap raised on a %s frame", (frame or {}).get("type")
                )

    def snapshot(self) -> dict[str, Any]:
        return {
            "armed": self.armed,
            "filler_sent": self.filler_sent,
            "filler_stopped": self.filler_stopped,
            "tool_sent": self.tool_sent,
            "cancelled_before_sound": self.cancelled_before_sound,
            "waiting": len(self._waits),
        }

    def close(self) -> None:
        """Cancel every pending timer. For a test's teardown and a shutdown."""
        for wait in list(self._waits.values()):
            self._disarm(wait)
        self._waits.clear()

    # -- the watch ----------------------------------------------------------

    def _observe(self, session_id: str, frame: Frame) -> None:
        if not isinstance(frame, dict):
            return
        kind = frame.get("type")
        run_id = str(frame.get("run_id") or "")

        if kind == "user_message_ack":
            # The old app's exact gate: a turn the brain DROPPED acks with
            # `run_id: null` (`turn/engine.py:586`) and the robot stays silent
            # -- no chirp, no thinking loop (`audio_coordinator.py:1746-1752`).
            # An empty room, a resting name-gate: nothing the person needs a
            # sound about, because nothing is being waited for.
            if run_id:
                self._arm(session_id, run_id)
            return

        if kind == "tool_call":
            # Tool START. `_on_sfx` writes one clip; if the wait loop is
            # running the shell's speaker mixes them, which is the old app's
            # "the ambient keeps flowing underneath" (rules 14).
            self.tool_sent += 1
            self._send(session_id, TOOL_BANK, run_id=run_id or None)
            return

        if kind == "assistant_delta":
            # The first word of the reply. The wait is over whether or not it
            # ever made a sound -- and in the median case it did not, which is
            # the design.
            self._end(session_id, run_id)
            return

        if kind == "run_state":
            # Contract 4.5's one terminal. An aborted or errored run ends the
            # wait exactly as a finished one does; a filler that outlived its
            # run is the worst version of this sound.
            self._end(session_id, run_id)

    # -- the wait -----------------------------------------------------------

    def _arm(self, session_id: str, run_id: str) -> None:
        """Cancel-and-replace, as `_kick_thinking_delay` is.

        Back-to-back turns must not stack two timers: the second ack replaces
        the first wait rather than adding to it, and the first wait's loop --
        if it had started -- is stopped on the way out, because the run it was
        filling for is no longer the one being waited on.
        """
        previous = self._waits.pop(session_id, None)
        if previous is not None:
            self._stop_if_playing(session_id, previous)

        wait = _Wait(run_id)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No loop: a synchronous caller, which in this repo is a test that
            # is not exercising the wait. The tool chirp above still works, and
            # a filler that cannot be scheduled is silence -- the safe failure.
            log.debug("sfx: no running loop; the filler for run %s is not armed", run_id)
            return
        wait.timer = loop.call_later(self.delay_s, self._fire, session_id, run_id)
        self._waits[session_id] = wait
        self._waits.move_to_end(session_id)
        self.armed += 1
        while len(self._waits) > self.max_sessions:
            dropped_id, dropped = self._waits.popitem(last=False)
            self._disarm(dropped)
            log.info("sfx: dropped the pending filler for session %s (bound)", dropped_id)

    def _fire(self, session_id: str, run_id: str) -> None:
        """The delay elapsed with no reply delta. Start the loop."""
        wait = self._waits.get(session_id)
        if wait is None or wait.run_id != run_id:
            return
        wait.timer = None
        wait.playing = True
        self.filler_sent += 1
        self._send(session_id, THINKING_BANK, run_id=run_id)

    def _end(self, session_id: str, run_id: str) -> None:
        wait = self._waits.get(session_id)
        if wait is None:
            return
        # A delta or terminal for a DIFFERENT run leaves this wait alone: the
        # brain can be finishing a previous run's stream while the new one is
        # still being waited for, and ending the wrong wait is a filler that
        # keeps playing under the reply it was supposed to precede.
        if run_id and wait.run_id != run_id:
            return
        self._waits.pop(session_id, None)
        if wait.timer is not None:
            self.cancelled_before_sound += 1
        self._disarm(wait)
        self._stop_if_playing(session_id, wait)

    def _stop_if_playing(self, session_id: str, wait: _Wait) -> None:
        if not wait.playing:
            return
        wait.playing = False
        self.filler_stopped += 1
        self._send(session_id, THINKING_BANK, run_id=wait.run_id, stop=True)

    @staticmethod
    def _disarm(wait: _Wait) -> None:
        if wait.timer is not None:
            wait.timer.cancel()
            wait.timer = None

    def _send(
        self, session_id: str, bank: str, *, run_id: str | None, stop: bool = False
    ) -> None:
        """One `sfx` frame onto the same broadcast the reply goes down.

        `build_sfx` refuses a bank outside `v2.SFX_BANKS`, so the two names
        this module holds are checked against the body's asset list by
        `tests/rules/test_body_sfx.py` rather than by the robot's silence.
        """
        self.downstream(session_id, v2.build_sfx(bank, run_id=run_id, stop=stop))


def sfx_tap(downstream: Callable[[str, Frame], None], **kwargs: Any) -> SfxTap:
    """`frame_tap`-shaped constructor, for `brain/app.py`'s wiring line."""
    return SfxTap(downstream, **kwargs)


__all__ = [
    "MAX_LIVE_SESSIONS",
    "THINKING_BANK",
    "THINKING_DELAY_S",
    "TOOL_BANK",
    "SfxTap",
    "sfx_tap",
]
