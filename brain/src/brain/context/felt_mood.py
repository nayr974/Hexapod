"""BRIEF 629 (1): the felt mood, held in memory for the voice.

THE GAP. `EmotionSpan` has always had a mood baseline -- the sentence after a
tag's two is spoken in the mood's `subtle` register, and every sentence of a
reply with no tag -- and nothing ever gave it a mood: each of the voice
session's three `EmotionSpan()` was built with none, so the same sentence
sounded the same in a bright mood and a sour one.

THE SHAPE. Every reply's span now starts from 627's FELT mood, as
`mind.mood.voice_mood` reads it off the mood row (the dominant episode's tag
and intensity, or the felt valence's leaning tag at its distance from rest);
the model's own `[EMOTION:x]` still overrides it per phrase (`EmotionSpan.arm`).

NOTHING WAITS (decision 216). The span is built on the reply's path, so it
reads MEMORY: this module's one holder, written by a view hook on the mood
row's writes (`attach`, registered by `brain.app` beside the mood push), which
run in the writer's thread after the commit. A reply never reads the store
for its mood. A row older than the mind's own staleness rule
(`mind.mood.MOOD_STALE_S`, rule 65) is held as no mood at all.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from mind.common import as_float

from mind import mood as _mood

from ..row_keys import MOOD_STATE_KEY
from .emotion_tags import EmotionSpan

log = logging.getLogger(__name__)

#: The store view hook's name.
HOOK_NAME = "felt-mood"


class FeltMood:
    """`(tag, strength, updated_at)` of the last mood row written. Any thread."""

    def __init__(self, clock: Any = time.time) -> None:
        self._lock = threading.Lock()
        self._held: tuple[str | None, float, float] = (None, 0.0, 0.0)
        self.clock = clock

    def set_row(self, row: Any) -> None:
        if not isinstance(row, dict):
            return
        tag, strength = _mood.voice_mood(row)
        at = as_float(row.get("updated_at"), 0.0)
        with self._lock:
            self._held = (tag, float(strength), at)

    def clear(self) -> None:
        with self._lock:
            self._held = (None, 0.0, 0.0)

    def get(self) -> tuple[str | None, float]:
        with self._lock:
            tag, strength, at = self._held
        if tag is None or self.clock() - at > _mood.MOOD_STALE_S:
            return None, 0.0
        return tag, strength


#: The process's one holder, as `speech_onset` is the process's one onset.
FELT = FeltMood()


def reply_span() -> EmotionSpan:
    """A reply's span, starting from the felt mood. Memory only."""
    tag, strength = FELT.get()
    return EmotionSpan(mood_tag=tag, mood_intensity=strength)


def attach(store: Any, holder: FeltMood = FELT) -> None:
    """Seed the holder from the mood row and keep it current on every write.

    The seed is the one store read, at boot; the hook reads the row once per
    write of it, in the writer's thread. A failed read is logged and leaves
    the holder as it was (a mood a moment old, never an error on a write)."""

    def read() -> None:
        try:
            row = store.get("state", MOOD_STATE_KEY)
        except Exception:  # noqa: BLE001 - a mood is never worth a write
            log.warning("felt mood: the mood row could not be read", exc_info=True)
            return
        holder.set_row((row or {}).get("json"))

    def hook(table: str, key: str | None) -> None:
        if table == "state" and key == MOOD_STATE_KEY:
            read()

    read()
    store.register_view_hook(HOOK_NAME, hook, tables=("state",))


__all__ = ["FELT", "HOOK_NAME", "FeltMood", "attach", "reply_span"]
