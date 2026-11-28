"""BRIEF 672, the gateway's half: when his speech pauses, and when it goes on.

The engine's half is `brain/turn/speculation.py`, whose docstring is the
design. This module is the one decision the gateway owns: the moment to start.

THE PAUSE is the VAD's close, before the turn-end rules decide: `pause_s` of
consecutive windows under the VAD threshold while an utterance is open.
`speech_end` -- the commit -- is the same run of quiet windows reaching
`BRAIN_VOICE_MIN_SILENCE_S` (0.5 s live), so the pause always comes first and
the speculation has the rest of that half second, the commit's final, the
second listen and the Pi's round trip to get its first token. One window under
the threshold inside a word is not a pause; a few are.

THE RESUME is his voice going on after a pause: `VAD_MIN_SPEECH_S` of
consecutive windows at or over the threshold, the same run the VAD itself
needs to call an onset. It aborts the speculation (`more_speech`); the next
pause starts another on the longer words.

Pure: fed one probability per scored window, it says `pause`, `resume` or
nothing. The session calls it from `_note_vad_frame`, the tap every scored
window already passes through.
"""

from __future__ import annotations

__all__ = ["PAUSE", "PAUSE_S", "RESUME", "PauseWatch"]

PAUSE = "pause"
RESUME = "resume"
#: Four 32 ms windows. `BRAIN_VOICE_SPECULATE_PAUSE_S` moves it.
PAUSE_S = 0.128
#: The VAD's 512-sample window at 16 kHz.
WINDOW_S = 512 / 16000


class PauseWatch:
    """One socket's pause and resume, window by window."""

    def __init__(self, *, threshold: float, pause_s: float = PAUSE_S,
                 resume_s: float = 0.10) -> None:
        self.threshold = float(threshold)
        self.pause_windows = max(1, round(float(pause_s) / WINDOW_S))
        self.resume_windows = max(1, round(float(resume_s) / WINDOW_S))
        self._quiet = 0
        self._voiced = 0
        self.paused = False

    def reset(self) -> None:
        self._quiet = self._voiced = 0
        self.paused = False

    def feed(self, prob: float, *, open_: bool) -> str | None:
        """One scored window. `open_`: an utterance is open (onset called and
        no final yet). Outside one, nothing is a pause and the state clears."""
        if not open_:
            self.reset()
            return None
        if float(prob) >= self.threshold:
            self._quiet = 0
            self._voiced += 1
            if self.paused and self._voiced >= self.resume_windows:
                self.paused = False
                return RESUME
            return None
        self._voiced = 0
        self._quiet += 1
        if not self.paused and self._quiet == self.pause_windows:
            self.paused = True
            return PAUSE
        return None
