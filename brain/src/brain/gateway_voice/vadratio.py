"""VAD events per turn: the number that makes the next capture-gain drift visible.

WHY IT EXISTS, AND WHAT IT WOULD HAVE CAUGHT

  2026-09-15 20:44:27Z, the Reachy Mini Audio card's `numid=10 'Headset
  Capture Volume'` went to 0 of 60 -- -60.00 dB, the bottom of the control's
  range -- from a dashboard session on Ryan's LAN. Silero's threshold is
  ABSOLUTE (`turn_end.VAD_THRESHOLD = 0.5`, on the model's own probability)
  while STT NORMALISES, so of the two consumers of one audio stream only one
  went quiet. STT kept transcribing -- 90 partials, 27 finals -- and the VAD
  produced no event at all, so every turn closed by `partial_stall` instead
  of by `silence:N`.

  Every other instrument read healthy. Bytes were arriving (`voice.mic_ingest`
  had them), `speech_dropped` was zero, every gate row said `admit: 1`, the
  microphone was not muted, and the model loaded and responded offline. The
  robot answered Ryan sometimes and ignored him otherwise, and **the only
  instrument that caught it was Ryan asking "is it hearing me"**, about seven
  hours in. `docs/rules/body-audio.md` section 21 is the rule.

  From 22:00 on 2026-09-15 to 03:00 on 2026-09-16: **0 `silence` ends and 43
  `partial_stall`**. That is this counter reading 0.0 for five hours with
  `turns` still climbing, and it is the drop a reader sees instead of waiting
  for a report from Ryan.

WHAT THE NUMBER IS, EXACTLY

  Every `VadEvent` the endpointer is handed is attributed to the turn it
  arrives in, and the count is pushed onto the window when that turn ends. A
  healthy turn carries a `speech_start` and a `speech_end`, so

      per_turn ~= 2.0        the VAD is voting on turns
      per_turn == 0.0        the VAD has stopped voting and turns are being
                             closed by something else -- read `reasons`
      per_turn is null       NO TURN HAS ENDED on this process yet

  **`null` is not `0.0`.** A ratio is a division and a fresh brain has no
  denominator; reporting 0.0 there would be a claim nobody made, and this is
  the fourth instrument in this repo built to CLAUDE.md's rule rather than
  corrected by it (`ingest.IngestRegistry`'s `measured_s` is the third).

  `recent_per_turn` is the same quantity over the last `RECENT_TURNS` turns
  and is the one to read. A lifetime mean over a brain that has been up for
  twelve hours dilutes a drift that started an hour ago into invisibility --
  which is exactly the fault window this counter exists for, since the gain
  change landed mid-session and the process never restarted.

  `reasons` is the second half and costs nothing: `turn_end.REASONS` already
  names all eight paths. The signature in the rule is a ratio at zero AND
  `partial_stall` taking every turn, and a reader who has one without the
  other is looking at something else.

WHY IT IS NOT ON THE ENDPOINTER

  `TurnEndpointer` is per socket and short-lived; the question is about the
  process. One per process, the way `FLOOR`, `HEARD`, `INGEST` and `PLAYBACK`
  are, for the reason `PlaybackRegistry` states: the writer is the gateway's
  task and the reader is an HTTP handler, and there is no object both already
  hold.
"""

from __future__ import annotations

import threading
from collections import Counter, deque
from typing import Any

__all__ = ["VAD_TURNS", "RECENT_TURNS", "VadTurnRatio"]

#: How many recent turns `recent_per_turn` averages over. Twenty is about ten
#: minutes of ordinary conversation and about forty seconds of the fault (the
#: 09-15 22:00 hour alone held 39 `partial_stall` ends), so the window is
#: short enough that a drift moves it within one exchange and long enough that
#: a single odd turn does not.
RECENT_TURNS = 20


class VadTurnRatio:
    """VAD events, turns, and the events-per-turn ratio over both spans.

    Locked for `IngestRegistry`'s reason: the writer is the voice gateway's
    task and the reader is an HTTP handler, they are on one loop today, and
    the type should not depend on that staying true. Every method is a few
    integer operations under that lock -- a counter that could block the
    microphone path would be a worse fault than the one it measures.
    """

    def __init__(self, recent_turns: int = RECENT_TURNS) -> None:
        self._lock = threading.Lock()
        self._recent: deque[int] = deque(maxlen=max(1, int(recent_turns)))
        #: Events seen since the last turn ended. Becomes one entry in
        #: `_recent` when it does, so events are attributed to a turn and
        #: never floated free of one.
        self._pending = 0
        self.events = 0
        self.turns = 0
        #: Per `VadEvent.kind`. `speech_start` and `speech_end` are the pair a
        #: healthy turn carries; `turn_timeout` is the VAD's own max-silence
        #: and max-speech path and is counted apart, because a ratio held up
        #: by timeouts is not a ratio held up by speech.
        self.kinds: Counter[str] = Counter()
        #: Per `turn_end.REASONS`. The other half of the rule's signature.
        self.reasons: Counter[str] = Counter()

    def note_event(self, kind: str) -> None:
        with self._lock:
            self.events += 1
            self._pending += 1
            self.kinds[str(kind)] += 1

    def note_turn(self, reason: str) -> None:
        """One turn ended. `reason` is the finalize reason, as logged.

        `silence:0.35` is folded to `silence` so the counter does not grow a
        key per configured gap: the value is already in the log line and the
        rule's signature is about WHICH PATH closed the turn.
        """
        head = str(reason or "").split(":", 1)[0] or "unknown"
        with self._lock:
            self.turns += 1
            self.reasons[head] += 1
            self._recent.append(self._pending)
            self._pending = 0

    def clear(self) -> None:
        """A test's reset. The process never calls it."""
        with self._lock:
            self._recent.clear()
            self._pending = 0
            self.events = 0
            self.turns = 0
            self.kinds.clear()
            self.reasons.clear()

    def snapshot(self) -> dict[str, Any]:
        """For `/health` under `voice.vad_per_turn`."""
        with self._lock:
            events, turns = self.events, self.turns
            recent = list(self._recent)
            pending = self._pending
            kinds = dict(self.kinds)
            reasons = dict(self.reasons)
        return {
            "events": events,
            "turns": turns,
            #: `null` UNTIL A TURN HAS ENDED. See the module docstring: a
            #: ratio with no denominator is not zero.
            "per_turn": None if turns == 0 else round(events / turns, 3),
            "recent_turns": len(recent),
            "recent_per_turn": (
                None if not recent else round(sum(recent) / len(recent), 3)
            ),
            #: Events in the turn that is open right now. Not in either ratio
            #: -- an unfinished turn has no denominator either -- and shown so
            #: that a reader watching a live turn can tell "the VAD is firing
            #: and this turn has not closed" from "the VAD is not firing".
            "pending": pending,
            "kinds": kinds,
            "reasons": reasons,
        }


#: One per process. See the module docstring's last paragraph.
VAD_TURNS = VadTurnRatio()
