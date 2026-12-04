"""BRIEF 777: both listens are told the names.

Ryan, 2026-12-04: "\"Hey Robot\" just came as \"A Robot\"". At 04:47:55Z the
second listen returned "A robot?" where the first had "Hey Robot.". The speech
server biases recognition toward caller-supplied phrases per request
(`speech_contexts=[{"phrases": [...], "boost": N}]`): on the second listen's
multipart POST, and in the streaming socket's `session.update` (accepted only
before the socket's first audio frame, so the streaming listen takes the list
the socket opened with and the next socket takes the next one).

THE PHRASES are the robot's name in the forms he opens a turn with
(`ROBOT_FORMS`), then the display names `render_known_people` shows, in its
order and under its bound. Which names those are has ONE owner,
`brain.context.blocks.known_people_names`; a stranger's handle never reaches it
(decision 402's `is_stranger_key`). The list is re-read when `mind.people`
changes: its row's `updated_at` is read on each request (one indexed keyed
read) and the names are rebuilt only when it moved.

THE BOOST is the console's `hearing.name_boost`, read per request like
`hearing.pre_roll_s`. Its default is results 777's pick: the highest boost that
invented no name on clips holding none.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

#: How he opens a turn to the robot (Ryan's own openings in the store:
#: "Robot", "Hey Robot", "Okay Robot"; "Hi Robot" by the brief).
ROBOT_FORMS: tuple[str, ...] = ("Robot", "Hey Robot", "Hi Robot", "Okay Robot")

NAME_BOOST_KNOB = "hearing.name_boost"
#: Results 777 (docs/results/777-name-boost.md): the bench's pick. No arm (0, 5,
#: 10, 20) invented a name or changed a word on either live model: Parakeet TDT
#: ignores boosting, and the live streaming GGUF carries no embedded tokenizer
#: so the server disables it. 5 is the server's RNNT clamp
#: (`boosting_max_boost`), the highest distinct value. Rerun that bench before
#: trusting it on a reconverted GGUF.
NAME_BOOST_DEFAULT = 5.0
NAME_BOOST_MIN = 0.0
NAME_BOOST_MAX = 20.0
NAME_BOOST_DESCRIPTION = (
    "How strongly both listens lean toward the robot's name and the names of the "
    "people it knows. 0 sends no names. The streaming model caps a request's boost "
    "at 5; the second listen's model (Parakeet TDT) ignores boosting, and the "
    "streaming GGUF needs its tokenizer embedded before it boosts (results 777). Read at each "
    "request (the streaming listen: at each socket's open).")

PEOPLE_KEY = "mind.people"


def name_boost(store: object) -> float:
    """The boost now, from its `knobs` row inside its bounds; the default with
    no store, no row or an unreadable one. Never raises."""
    if store is None:
        return NAME_BOOST_DEFAULT
    try:
        row = store.get("knobs", NAME_BOOST_KNOB)  # type: ignore[attr-defined]
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return NAME_BOOST_DEFAULT
        return min(NAME_BOOST_MAX, max(NAME_BOOST_MIN, float(value)))
    except Exception:  # noqa: BLE001 - a failed read hears with the default
        log.warning("voice: the name-boost setting could not be read", exc_info=True)
        return NAME_BOOST_DEFAULT


def _people(store: object) -> Mapping[str, Any] | None:
    """`state.mind.people`'s `people` member, read as the prelude reads it."""
    from ..context.prelude import known_people_rows

    return known_people_rows(store)


def _people_stamp(store: object) -> object:
    """The `mind.people` row's `updated_at`, or None when it cannot be read
    cheaply (a store without `read_sql`): None always rebuilds."""
    read_sql = getattr(store, "read_sql", None)
    if not callable(read_sql):
        return None
    try:
        rows = read_sql("SELECT updated_at FROM state WHERE key = ?", (PEOPLE_KEY,))
    except Exception:  # noqa: BLE001 - a failed stamp only costs a rebuild
        return None
    return ("row", rows[0][0]) if rows else ("none",)


def phrases_for(people: Mapping[str, Any] | None) -> tuple[str, ...]:
    """The robot's forms, then the names the prelude's block shows."""
    from ..context.blocks import known_people_names

    names = [n for n in known_people_names(people) if n not in ROBOT_FORMS]
    return ROBOT_FORMS + tuple(names)


class PhraseBook:
    """The phrase list, rebuilt when `mind.people` changes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stamp: object = None
        self._phrases: tuple[str, ...] = ROBOT_FORMS

    def phrases(self, store: object) -> tuple[str, ...]:
        if store is None:
            return ROBOT_FORMS
        stamp = _people_stamp(store)
        with self._lock:
            if stamp is not None and stamp == self._stamp:
                return self._phrases
        try:
            phrases = phrases_for(_people(store))
        except Exception:  # noqa: BLE001 - the robot's own name still goes
            log.warning("voice: the known names could not be read", exc_info=True)
            return ROBOT_FORMS
        with self._lock:
            self._stamp, self._phrases = stamp, phrases
        return phrases


PHRASE_BOOK = PhraseBook()


def speech_contexts(store: object, book: PhraseBook | None = None) -> list[dict[str, Any]]:
    """The `speech_contexts` value for one request: `[]` at boost 0."""
    boost = name_boost(store)
    if boost <= 0:
        return []
    phrases = (book or PHRASE_BOOK).phrases(store)
    return [{"phrases": list(phrases), "boost": boost}]


def marks(contexts: list[dict[str, Any]] | None, *, sent: bool = True) -> dict[str, Any]:
    """`turn_marks`' two keys for one request's `contexts`: the phrase count
    and the boost; 0 and 0.0 for `[]` (boost 0 sends none), both `None` when
    no request was made (`sent` false, or `contexts` None)."""
    from ..row_keys import MARKS_NAME_BOOST, MARKS_NAME_PHRASES

    if contexts is None or not sent:
        return {MARKS_NAME_PHRASES: None, MARKS_NAME_BOOST: None}
    return {
        MARKS_NAME_PHRASES: sum(len(c.get("phrases") or ()) for c in contexts),
        MARKS_NAME_BOOST: float(max((c.get("boost") or 0.0 for c in contexts),
                                    default=0.0)),
    }
