"""BRIEF 779 (personality.md 2.5, 7.1): when the two listens disagree in words,
the reply is shown both readings.

778 found that no model setting fixes the short turns: each listen is right
where the other is wrong ("Hey Robot." against "A robot?"; "Sleepy" against
"Slippy."), and 775's sentence already tells the reply to take the word that
fits. So the text that stood stays his turn's text everywhere it is kept (the
`turns` row, the history, every writer), and the reading it beat rides his
turn's TAIL as one line beside his words (`context.assembly.HEARD_SLOT`).

THE JOIN. On the deployed topology the microphone socket is `drive=0`: the
gateway runs the second pass and emits the `final`, and the Pi submits that
text back as `chat.send` over `/robot` -- the same split `committed.COMMITS`
bridges (its docstring has the argument). So this is the same shape: the
gateway notes `(stood, other)` under the session as the second pass returns,
and the engine takes the note whose stood words are the submission's own
(`words_key`), once, inside `MAX_AGE_S`. A driven socket's own `submit_turn`
goes through the same `engine.submit`, so both routes take it in one place.

NOTHING IS NOTED when the two agree once case and punctuation are set aside,
when either is missing or empty, or when the other reading is the text that
stood; a turn whose words match no note carries nothing.
"""

from __future__ import annotations

import re
import threading
import time

from .committed import MAX_AGE_S, words_key

#: Notes kept per session, oldest dropped first (the Pi submits finals in
#: order, a round trip after each; a handful covers any backlog).
HELD_PER_SESSION = 8

_NOT_WORD = re.compile(r"[^\w\s]+")


def bare_words(text: str | None) -> str:
    """A transcript with case and punctuation set aside: what "differ in
    words" compares. "Hey Robot." and "hey robot" are one reading."""
    return " ".join(_NOT_WORD.sub(" ", str(text or "")).split()).casefold()


def other_reading(stood: str | None, first: str | None, second: str | None) -> str | None:
    """The reading his turn's text did not take, or None.

    None when either listen is missing or empty, when they agree in words,
    or when what is left over says nothing the stood text does not. The
    second listen's text stood (its own source): the other is the first's.
    Otherwise the first's words stood whole or in part (746's rules, and
    782's `first_pass_brief` on a brief utterance), and the other is the
    second's: the note is written from whichever text did not stand.
    """
    first_w, second_w = bare_words(first), bare_words(second)
    if not first_w or not second_w or first_w == second_w:
        return None
    stood_w = bare_words(stood)
    other = (first if stood_w == second_w else second) or ""
    other = " ".join(other.split())
    if not other or bare_words(other) == stood_w:
        return None
    return other


class Readings:
    """Session id -> the recent `(at, stood words, other reading)` notes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._held: dict[str, list[tuple[float, str, str]]] = {}

    def note(self, session_id: str, stood: str | None, first: str | None,
             second: str | None, *, now: float | None = None) -> str | None:
        """The second pass returned. Keeps the other reading when there is
        one and answers it (None when nothing was kept)."""
        other = other_reading(stood, first, second)
        if not session_id or other is None:
            return None
        at = time.time() if now is None else now
        with self._lock:
            held = self._held.setdefault(session_id, [])
            held.append((float(at), words_key(stood), other))
            del held[:-HELD_PER_SESSION]
        return other

    def take(self, session_id: str, text: str | None, *,
             now: float | None = None) -> str | None:
        """The other reading of the utterance these words are, claimed once;
        None when no fresh note is these words'."""
        now = time.time() if now is None else now
        want = words_key(text)
        if not session_id or not want:
            return None
        with self._lock:
            held = [e for e in self._held.get(session_id, [])
                    if (now - e[0]) <= MAX_AGE_S and e[0] <= now + 1.0]
            for i, (_at, words, other) in enumerate(held):
                if words == want:
                    del held[i]
                    self._held[session_id] = held
                    return other
            self._held[session_id] = held
        return None

    def clear(self) -> None:
        """Tests, and nothing else."""
        with self._lock:
            self._held.clear()


#: The one registry. `gateway_voice/session.py` notes, `turn/engine.py` takes.
READINGS = Readings()

__all__ = ["HELD_PER_SESSION", "READINGS", "Readings", "bare_words", "other_reading"]
