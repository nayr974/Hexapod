"""Per-word speaker tags reduced to one turn speaker. Task 34 Part D.2.

**The engine gives words, not turns.** `speaker_diarization: true` on
`session.update` makes the STT service tag **every word** of the completed
transcription with a speaker; there is **no transcript-level speaker field and
no change signal** (results 34 D.1 and D.1c, read on gx10-2 from the wire).
So the gateway has to do the reduction itself, and this module is that
reduction and nothing else: no I/O, no sockets, no store.

--------------------------------------------------------------------------
WHAT THE IDS CAN AND CANNOT BE RELIED ON FOR
--------------------------------------------------------------------------

D.1c measured the shape: the ids are **1-based** (`1`, `2` -- not `0` and
`1`), and within one completed transcription they are a **stable identity
handle**, not a switch counter -- an A-B-A clip in a single commit comes back
`1, 2, 1` (`adfcd90`). **Attribution WITHIN an utterance is sound**, and that
is the one job these ids do.

**Across an utterance boundary they cannot be relied on, and that is the
strongest true statement available.** It was tempting to say more in both
directions and neither holds:

* gx10-2's cross-commit probe put **two different voices in two separate
  commits of one session, same epoch, and both came back `speaker_1`** --
  three times, including reversed. So the numbering is not session-positional.
* this robot's own rows contradict that at least once. Turns 38389-38391 of
  2026-09-13: `speaker_1` alone, then a split `speaker_2`x6 / `speaker_1`x2,
  then **`speaker_2` alone 3.2 s later** -- the numbering carried straight
  across two boundaries. And of 318 single-voice turns that night, 305 were
  `speaker_1`, 13 `speaker_2` and one `speaker_3`, so a lone voice is not
  always number 1 either.

A short-gap hypothesis fits both sets; it is gx10-2's to test and is **not**
written here as a fact. **Nothing downstream assumes either behaviour**:
`speaker_bindings.key` is `<speaker_epoch>:<turn_seq>:<speaker_N>`
(`brain/turn/binder.py`), so a binding is evidence about one turn and no later
turn can inherit it, whichever way the cache behaves. `speaker_epoch` is still
minted here, per socket (`stt.NemoSpeechWsStream`), because the engine has
never heard of the field (D.1) and the key needs it.

--------------------------------------------------------------------------
THE REDUCE RULE
--------------------------------------------------------------------------

Fixed in `docs/results/34-...md` ("D.2's shape, fixed before it is built",
decision 3) before any code was written, refined by D.1c's two-speaker clip,
and narrowed again by the live rows of 2026-09-13:

  **majority by word count, keyed on `start`. One tagged voice binds the turn.
  A CONTESTED turn binds its majority only when that majority holds at least
  `MAJORITY_FRACTION_MIN` of the tagged words AND at least
  `MAJORITY_WORDS_MIN` of them; below either bar it binds nobody. The split is
  recorded either way.**

* **Keyed on `start`, never on `end`**, and that is measured, not stylistic:
  the boundary between two speakers is exact at word `start` (zero words
  starting after the true change were tagged to the earlier speaker, in either
  order), but a long final word's `end` ran **1.16 s past the change** into the
  silence. A rule keyed on `end` would see an overlap that is not there.
  `end` is used for talk time and for the turn's span, never for attribution
  or ordering.
* **THE BARS APPLY TO THE CONTESTED CASE ONLY, and that is measured, not
  cautious.** A lone tagged voice binds its turn at any length, exactly as it
  did before. Of 318 single-speaker turns on the night of 2026-09-13, **168
  were under five words** -- 36 of one word, 47 of two, 40 of three, 45 of
  four -- so a uniform five-word bar would refuse **53%** of this robot's
  clean attributions to fix one contested turn. The newest row in the store as
  this was written is a two-word single-speaker turn at fraction 1.0 that
  binds today and must keep binding
  (`tests/contract/test_voice_protocol_v1.py`).

* **A contested turn needs both bars, and each can refuse alone.** D.2 bound
  nobody on any split at all; that refused a live turn of
  `{speaker_2: 27, speaker_1: 3}` -- fraction 0.9, one person with a three-
  word interjection over them -- which is plainly hers. 0.75 is the share
  below which "the majority" stops meaning one person talking; five words is
  the floor below which a fraction computed over a handful of words is noise
  (6-vs-4 clears the count bar and fails the share; 4-vs-1 clears the share
  and fails the count; both bind nobody).

  What is still untested and is why the bars are where they are rather than
  lower: D.1c is two voices at the floor of a similarity scale, taking turns
  with silence between, on a clean file. Overlapping speech, similar voices
  and a live mic are all unmeasured, and binding a name to the loudest half of
  a genuinely two-person turn is the failure that costs a person their name.

* **The split is recorded in BOTH cases** -- counts, fraction and talk
  seconds, through `majority`, `majority_fraction`, `counts` and `speakers` on
  every tagged turn, and onto the `turn_marks` row through
  `session._speaker_block`. A bound majority says what it was bound over; a
  refused one says what it was refused for.

--------------------------------------------------------------------------
THE WIRE SHAPE
--------------------------------------------------------------------------

`voice-protocol-v1.schema.json`'s `final` makes the four diarization fields
`dependentRequired` on each other: **all four together or none**. `speaker`
may be `null` (its type is `["string","null"]`), so a split turn is legal on
the wire -- it is `speaker: null` with `speakers`, `turn` and `speaker_epoch`
beside it, which is exactly "the diarizer ranked no speaker". But
`speakers[].talk_s` and `turn` are **seconds**, so a tagged final whose words
carry no timings cannot be reported at all: there is no honest number to put
in either field and a partial set is invalid. `frame_fields` returns `{}` in
that case and the caller records it.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Iterable, Mapping
from typing import Any

__all__ = [
    "MAJORITY_FRACTION_MIN",
    "MAJORITY_WORDS_MIN",
    "SPEAKER_ID_RE",
    "SpeakerWord",
    "TurnSpeaker",
    "frame_fields",
    "normalize_speaker_id",
    "reduce_words",
    "words_from_event",
]

#: `voice-protocol-v1.schema.json`, `final.speaker`: a frame whose speaker does
#: not match this fails validation, so every id crossing the boundary is put
#: into this shape or dropped.
SPEAKER_ID_RE = re.compile(r"^speaker_[0-9]+$")

_INT_RE = re.compile(r"^[0-9]+$")

#: The two bars a **contested** turn's majority must clear to bind. See the
#: module docstring for why they are a pair and why neither is applied to a
#: single-voice turn. `>=` on both, so 0.75 exactly and 5 words exactly bind.
MAJORITY_FRACTION_MIN = 0.75
MAJORITY_WORDS_MIN = 5


def normalize_speaker_id(raw: Any) -> str | None:
    """The engine's id as the contract spells it, or None.

    The engine's own shape is not pinned down by its docs -- `api.md` says only
    that a word carries `speaker` "when diarization is on", D.1c's dump shows
    ids **1** and **2**, and the binary's RTTM writer emits `speaker_%d`. So
    both an integer and a `speaker_N` string are accepted and anything else is
    refused rather than guessed at: an id that cannot be put into the
    contract's `^speaker_[0-9]+$` is an id no frame may carry.
    """
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return f"speaker_{raw}" if raw >= 0 else None
    if isinstance(raw, float):
        return f"speaker_{int(raw)}" if raw >= 0 and raw.is_integer() else None
    if isinstance(raw, str):
        text = raw.strip()
        if SPEAKER_ID_RE.match(text):
            return text
        if _INT_RE.match(text):
            return f"speaker_{int(text)}"
    return None


def _number(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int | float):
        return float(raw)
    return None


@dataclasses.dataclass(frozen=True)
class SpeakerWord:
    """One entry of the completed event's `words[]`.

    Keys, from the wire (D.1c): `word`, `start`, `end`, `confidence`,
    `speaker`. Everything but `word` may be missing, and `speaker` is missing
    on every word when diarization was not accepted.
    """

    word: str = ""
    speaker: str | None = None
    start: float | None = None
    end: float | None = None
    confidence: float | None = None

    @classmethod
    def from_json(cls, obj: Any) -> SpeakerWord | None:
        if not isinstance(obj, Mapping):
            return None
        return cls(
            word=str(obj.get("word") or ""),
            speaker=normalize_speaker_id(obj.get("speaker")),
            start=_number(obj.get("start")),
            end=_number(obj.get("end")),
            confidence=_number(obj.get("confidence")),
        )


def words_from_event(message: Mapping[str, Any]) -> tuple[SpeakerWord, ...]:
    """`words[]` off one `...transcription.completed` message, or empty."""
    raw = message.get("words")
    if not isinstance(raw, list):
        return ()
    out = [SpeakerWord.from_json(item) for item in raw]
    return tuple(word for word in out if word is not None)


@dataclasses.dataclass(frozen=True)
class TurnSpeaker:
    """The reduction's whole answer: a speaker or None, plus a split flag."""

    #: The bound speaker, or None. The lone tagged voice when there is one;
    #: on a contested turn the majority, but only when it clears both bars.
    speaker: str | None
    #: More than one speaker was tagged in this turn -- a tie is one case of
    #: it. **True does not mean nobody was bound any more**; it means the turn
    #: was contested, and `speaker` says how it resolved.
    split: bool
    #: Every speaker in the turn, dominant (most words) first, as the
    #: contract's `speakers` array wants it.
    speakers: tuple[dict[str, Any], ...] = ()
    #: `[t0, t1]` over the whole turn, or None when no word carried timings.
    turn: tuple[float, float] | None = None
    #: Words per speaker, in dominant order. The evidence for the rest.
    counts: tuple[tuple[str, int], ...] = ()
    #: The speaker with the most words -- None on a tie -- and its share of
    #: the tagged words. Recorded whether or not it bound, so a refused
    #: majority says what it was refused for.
    majority: str | None = None
    majority_fraction: float = 0.0

    @property
    def tagged(self) -> bool:
        """Did the engine tag anything at all? The positive diarization check."""
        return bool(self.counts)

    @property
    def timed(self) -> bool:
        return self.turn is not None


def reduce_words(words: Iterable[SpeakerWord]) -> TurnSpeaker:
    """The rule, and the only place it is decided.

    Input: the turn's per-word tags. Output: a speaker or None, plus a split
    flag and the whole split as evidence. See the module docstring for why it
    is this rule and why the two bars apply to the contested case only.
    """
    ordered = sorted(
        (w for w in words),
        # Keyed on `start`. A word with no start keeps its arrival order, which
        # is the engine's own emission order.
        key=lambda w: (w.start is None, w.start if w.start is not None else 0.0),
    )
    counts: dict[str, int] = {}
    talk: dict[str, float] = {}
    first_seen: dict[str, int] = {}
    starts: list[float] = []
    ends: list[float] = []
    for index, word in enumerate(ordered):
        if word.start is not None:
            starts.append(word.start)
        if word.end is not None:
            ends.append(word.end)
        if word.speaker is None:
            continue
        counts[word.speaker] = counts.get(word.speaker, 0) + 1
        first_seen.setdefault(word.speaker, index)
        if word.start is not None and word.end is not None and word.end > word.start:
            talk[word.speaker] = talk.get(word.speaker, 0.0) + (word.end - word.start)
    if not counts:
        return TurnSpeaker(speaker=None, split=False)
    order = sorted(
        counts,
        key=lambda spk: (-counts[spk], -talk.get(spk, 0.0), first_seen[spk]),
    )
    total = sum(counts.values())
    majority = order[0]
    # A tie for first place is not a majority. `counts` is the rule's quantity;
    # talk time breaks the display order only.
    if len(order) > 1 and counts[order[1]] == counts[majority]:
        majority = None
    majority_fraction = (counts[majority] / total) if majority else 0.0
    span: tuple[float, float] | None = None
    if starts and ends:
        span = (round(min(starts), 3), round(max(ends), 3))
    speakers = tuple(
        {"spk": spk, "talk_s": round(talk.get(spk, 0.0), 3), "words": counts[spk]}
        for spk in order
    )
    split = len(order) > 1
    # THE BIND. One tagged voice binds it, as it always has. A contested turn
    # binds its majority only when that majority clears BOTH bars -- share and
    # count -- and binds nobody otherwise, which still covers every tie and
    # every near-even split. Bound or not, the whole split is carried below.
    if not split:
        bound: str | None = order[0]
    elif (
        majority is not None
        and majority_fraction >= MAJORITY_FRACTION_MIN
        and counts[majority] >= MAJORITY_WORDS_MIN
    ):
        bound = majority
    else:
        bound = None
    return TurnSpeaker(
        speaker=bound,
        split=split,
        speakers=speakers,
        turn=span,
        counts=tuple((spk, counts[spk]) for spk in order),
        majority=majority,
        majority_fraction=majority_fraction,
    )


def frame_fields(result: TurnSpeaker, speaker_epoch: str | None) -> dict[str, Any]:
    """The contract's four `final` fields, **all four or none**.

    Empty when the engine tagged nothing, when the socket minted no epoch, or
    when the words carry no timings -- `speakers[].talk_s` and `turn` are
    seconds and there is no honest value for them without `start`/`end`, and
    the schema's `dependentRequired` refuses a partial set.
    """
    if not result.tagged or not speaker_epoch or result.turn is None:
        return {}
    return {
        "speaker": result.speaker,
        "speakers": [
            {"spk": entry["spk"], "talk_s": entry["talk_s"]} for entry in result.speakers
        ],
        "turn": [result.turn[0], result.turn[1]],
        "speaker_epoch": speaker_epoch,
    }
