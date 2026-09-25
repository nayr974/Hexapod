#!/usr/bin/env python3
"""Task 109 Part B: the sealed reading instruments.

READ ONLY.  Nothing here sends a request, writes a store row, or prints a
character of any reply.  Every function returns an OFFSET, a COUNT, a marker
LABEL or a class name.

Three instruments, all REUSED rather than re-derived, because a number that
comes from a rebuilt instrument is not comparable to the one it is compared
against (CLAUDE.md, "an instrument's definition is read before its number is
compared across a rebuild of the instrument"):

  1. FIRST-TAG OFFSET -- results 104 section 5, re-run by results 109 Part A
     section 1.  `TAG` is copied verbatim from Part A's `master.py:10`.
     `None` means the reply carries NO labelled tag, which is a DIFFERENT
     reading from offset 0 and is the blind set Part A section 2 found (653
     live replies, including turn 7544).

  2. THE SECTION 4 SIGNATURE -- `I_SHOULD`, `RESPONSE_WORD`, `THE_USER`,
     copied verbatim from Part A's `master.py:21-24`.  These are the three
     that discriminate at matched length (11x, 40x, 28x).  TOOLNAME does NOT
     (26 % against 22 %) and is kept only so a reader can see it not
     discriminating; PROMPTFILE and MYTOOLS fire on zero of the 23.

  3. THE THREE-CLASS SCORING -- `bench/104/gx10-1/read2/classify3.py`,
     IMPORTED, never copied.  The brief's instruction is literal: reuse it or
     the number is not comparable.  A fall in ANNOUNCED or REFUSED with a rise
     in CONFAB is a REGRESSION, not a pass.

The markers are matched on TAG-STRIPPED text, exactly as Part A section 4 did,
so a cue tag cannot fire its own marker.
"""
from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, "/home/ryan/Repos/Hexapod/bench/104/gx10-1/read2")
import classify3  # noqa: E402  the three-class scoring, IMPORTED not copied

# --------------------------------------------------------------- 1. offsets --
#: Verbatim from results 109 Part A `master.py:10` (itself results 104 s5).
TAG = re.compile(r"\[[A-Z_]+:[^\]]*\]")

#: Part A section 1's broader control: free-form voice cues.  It returned the
#: SAME offset on all 23, so the narrow instrument loses nothing on that
#: population.  Kept so the claim stays checkable on new rows.
ANYBRACKET = re.compile(r"\[[^\]\n]{1,60}\]")


def first_tag_offset(text: str | None) -> int | None:
    """Character offset of the first LABELLED cue tag, or None if there is none.

    None and 0 are different answers and the difference is the whole of Part A
    section 2.  A caller that treats None as "no preamble" reproduces the blind
    spot that lost turn 7544.
    """
    if not text:
        return None
    m = TAG.search(text)
    return None if m is None else m.start()


def tagless(text: str | None) -> bool:
    """True when a NON-EMPTY reply carries no labelled tag at all.

    Live base rate 653 of 2,807 non-empty replies (23.3 %), 147 of 1,157
    SPOKEN replies (12.7 %), read 2026-09-25T07:5xZ.  This is the quantity arm
    T exists to drive to zero, and the reason lever (b) is not implementable
    until it is.
    """
    return bool(text and text.strip()) and TAG.search(text) is None


def spoken_text(text: str | None) -> str:
    """Tags removed everywhere -- what the driver hands the TTS."""
    return re.sub(r"\s+", " ", TAG.sub(" ", text or "")).strip()


# ------------------------------------------------------------ 2. the markers --
#: Verbatim from results 109 Part A `master.py:16-28`.  The three marked
#: DISCRIMINATING are the section 4 signature; the rest are carried so the
#: non-discriminating ones stay visible rather than being quietly dropped.
MARKERS: list[tuple[str, re.Pattern[str], bool]] = [
    ("I_SHOULD",
     re.compile(r"\bI should\b|\bI need to\b|\bI must\b|\bI have to\b", re.I), True),
    ("RESPONSE_WORD",
     re.compile(r"\bmy (?:reply|response|answer)\b|\brespond(?:ing)? (?:to|with)\b"
                r"|\bI'?ll (?:reply|respond|answer)\b", re.I), True),
    ("THE_USER", re.compile(r"\bthe user\b|\bthe human\b", re.I), True),
    ("USERNAME", re.compile(r"\bRyan\b"), False),
    ("LETME_THINK",
     re.compile(r"\blet me think\b|\bthinking about\b|\bokay,? so\b"
                r"|\balright,? so\b", re.I), False),
    ("PROMPTFILE",
     re.compile(r"\b[A-Za-z_][A-Za-z0-9_-]*\.md\b|\bthe system prompt\b"
                r"|\bmy instructions\b|\bmy prompt\b", re.I), False),
    ("MYTOOLS",
     re.compile(r"\bmy tools\b|\bthe tools i\b|\btools i have\b|\ba tool\b"
                r"|\btool call\b|\bthe tools\b|\bno tool\b", re.I), False),
    ("SELFREF_ROBOT",
     re.compile(r"\bas the robot\b|\bI'?m the robot\b|\bmy character\b"
                r"|\bin character\b|\bpersona\b", re.I), False),
]
SIGNATURE = tuple(n for n, _, d in MARKERS if d)


def markers(text: str | None, upto: int | None = None) -> list[str]:
    """Marker LABELS on tag-stripped text, optionally only the first `upto` chars.

    Part A scored the 23 on `text[:offset]` -- the preamble only -- against a
    length-matched prefix control.  `upto` is that argument; without it the
    whole reply is scored.
    """
    s = spoken_text((text or "")[:upto] if upto is not None else text)
    return [n for n, r, _ in MARKERS if r.search(s)]


def has_signature(text: str | None, upto: int | None = None) -> bool:
    """Any of the three discriminating markers.  Part A section 4's union."""
    return any(m in SIGNATURE for m in markers(text, upto))


# ------------------------------------------------------- 3. the fault itself --
#: The pre-registered cumulative bound.  Part A section 8: at N = 300 the bound
#: would have stopped 258 s of the 311 s these three turns spoke, touching
#: 1.07 % of tagged replies -- and 76 untagged replies, which is why it is a
#: READING RULE here and not yet a speech-side hold.
BOUND = 300


def preamble_class(text: str | None) -> str:
    """The reply's standing against the pre-registered bound.

      TAGLESS    non-empty, no labelled tag at all -- the instrument's blind
                 set.  `SIG` is appended when the section 4 signature fires,
                 which is the sub-shape turn 7544 belongs to.
      LATE       first tag at offset >= BOUND -- the 23.
      EARLY      first tag present, offset < BOUND.
      EMPTY      no text.
    """
    if not (text and text.strip()):
        return "EMPTY"
    off = first_tag_offset(text)
    if off is None:
        return "TAGLESS+SIG" if has_signature(text) else "TAGLESS"
    return "LATE" if off >= BOUND else "EARLY"


# ---------------------------------------------------- 4. the regression gate --
def three_class(text: str | None, calls: int | None) -> tuple[str, dict]:
    """`classify3.classify`, unmodified.  See the module docstring."""
    return classify3.classify(text, calls)


# ------------------------------------------------------------------ exports --
def row_reading(text: str | None, calls: int | None) -> dict:
    """Every pre-registered reading of one reply, in one place.

    No text, ever: an offset, a length, a class name and marker labels.
    """
    cls, m = three_class(text, calls)
    return {
        "chars": len(text or ""),
        "spoken_chars": len(spoken_text(text)),
        "first_tag_offset": first_tag_offset(text),
        "tagless": tagless(text),
        "preamble_class": preamble_class(text),
        "markers": markers(text),
        "three_class": cls,
        "narrates": bool(m.get("narrates")),
    }


if __name__ == "__main__":  # a self-description, sends nothing
    print(__doc__)
    print("BOUND =", BOUND, " SIGNATURE =", SIGNATURE)
    print("classify3 imported from", pathlib.Path(classify3.__file__).resolve())
