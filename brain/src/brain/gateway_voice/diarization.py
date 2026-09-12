"""Per-word speaker tags reduced to one turn speaker. Task 34 Part D.2.

**The engine gives words, not turns.** `speaker_diarization: true` on
`session.update` makes the STT service tag **every word** of the completed
transcription with a speaker; there is **no transcript-level speaker field and
no change signal** (results 34 D.1 and D.1c, read on gx10-2 from the wire).
So the gateway has to do the reduction itself, and this module is that
reduction and nothing else: no I/O, no sockets, no store.

--------------------------------------------------------------------------
THE IDS ARE POSITIONAL AND SESSION-LOCAL, WHICH IS THE IMPORTANT PART
--------------------------------------------------------------------------

D.1c measured it rather than assuming it: the ids are **1-based** (`1`, `2` --
not `0` and `1`), and they mean **"the nth voice to speak on this socket"**.
The same two voices, in a clip built in both orders, **swap ids** when the
order of first speech swaps. So an id carries no identity across sockets, and
this box replaces its STT socket every 30 minutes
(`BRAIN_VOICE_STT_MAX_SESSION_S=1800`), which renumbers everyone about 48
times a day.

That is why `speaker_epoch` exists and why it is minted **here**, in the
gateway, per socket (`stt.NemoSpeechWsStream`): the engine has never heard of
the field (D.1), and without it a binding made at 10:00 would be read against
a different person's id at 10:31. **Anything that stores a speaker id must
key it on the pair `(speaker_epoch, speaker)`.**

--------------------------------------------------------------------------
THE REDUCE RULE
--------------------------------------------------------------------------

Fixed in `docs/results/34-...md` ("D.2's shape, fixed before it is built",
decision 3) before any code was written, and refined by D.1c's two-speaker
clip:

  **majority by word count, keyed on `start`; a tie or a split binds nobody
  and is recorded as a split.**

* **Keyed on `start`, never on `end`**, and that is measured, not stylistic:
  the boundary between two speakers is exact at word `start` (zero words
  starting after the true change were tagged to the earlier speaker, in either
  order), but a long final word's `end` ran **1.16 s past the change** into the
  silence. A rule keyed on `end` would see an overlap that is not there.
  `end` is used for talk time and for the turn's span, never for attribution
  or ordering.
* **A split binds nobody.** `speaker` is None whenever more than one speaker
  is tagged in the turn, and `split` says so. The majority is still computed
  and carried (`majority`, `majority_fraction`, and `speakers` dominant
  first), so the refinement D.1c's clip suggests -- bind the strict-majority
  voice when it is more than half the words, as it was at 75 against 26 --
  is one line here and needs no new data path. It is deliberately NOT taken
  tonight: the clip is two voices at the floor of a similarity scale, taking
  turns with silence between, on a clean file. Overlapping speech, similar
  voices and a live mic are all untested, and binding a name to the loudest
  half of a two-person turn is the failure that costs a person their name.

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

    #: The bound speaker, or None. None whenever `split` is True.
    speaker: str | None
    #: More than one speaker was tagged in this turn -- a tie is one case of it.
    split: bool
    #: Every speaker in the turn, dominant (most words) first, as the
    #: contract's `speakers` array wants it.
    speakers: tuple[dict[str, Any], ...] = ()
    #: `[t0, t1]` over the whole turn, or None when no word carried timings.
    turn: tuple[float, float] | None = None
    #: Words per speaker, in dominant order. The evidence for the rest.
    counts: tuple[tuple[str, int], ...] = ()
    #: The speaker with the most words, even when the split binds nobody, and
    #: its share of the tagged words. Carried so the refinement D.1c suggests
    #: is a one-line change with its input already here.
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
    flag. See the module docstring for why it is this rule; D.1c's clip may
    yet refine the split case, and `majority` is carried for it.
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
    span: tuple[float, float] | None = None
    if starts and ends:
        span = (round(min(starts), 3), round(max(ends), 3))
    speakers = tuple(
        {"spk": spk, "talk_s": round(talk.get(spk, 0.0), 3), "words": counts[spk]}
        for spk in order
    )
    split = len(order) > 1
    return TurnSpeaker(
        # "A tie or a split binds nobody": one speaker binds, more than one
        # does not. The majority is computed either way and carried above.
        speaker=None if split else order[0],
        split=split,
        speakers=speakers,
        turn=span,
        counts=tuple((spk, counts[spk]) for spk in order),
        majority=majority,
        majority_fraction=(counts[majority] / total) if majority else 0.0,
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
