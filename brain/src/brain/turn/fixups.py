"""The STT name fixup: the mishearing is rewritten before anyone reads it.

Task 45, 2026-09-18. `docs/results/45-name-fixups.md` is the measurement this
exists for, and it is one number: in **3,324 real user turns over eleven days
the string "Reachy" appears ZERO times**, while "Richie" appears 44 times,
"Reggie" 8 and "Ricci" 7. The robot's own name has never once reached the
model. Worse, it is not a silent failure -- **30 assistant turns echo the
mishearing back**, so the robot has spent eleven days apologising for a
mistake it did not make.

The old app did this upstream, inside the STT service
(`RRRobot/cortex/app/substitutions.py:41-111`, list
`RRRobot/cortex/config/stt_substitutions.json`), so the brain and the console
never saw "Richie" at all. This brain has no STT substitution service, so the
rewrite happens at the brain's own voice ingest instead -- **once**, at the
submitter, before the gate stack, the model, the console and the ledger.

The rules are that file's, verbatim: `word_boundary: true` and
`case_insensitive: true` on every entry, which is `\\b` + `re.IGNORECASE`
here.

EIGHT RULES, OF TWO DIFFERENT KINDS
-----------------------------------

Seven of them correct a **mishearing of the robot's own name** and all seven
rewrite to `Reachy`. The eighth, `Sydney -> Sidney`, does not: it corrects the
**spelling of a person's name**, and the robot is not in it.

Ryan settled both halves on 2026-09-18, verbatim: *"All of the examples were
common transcription errors of the spoken 'Reachy', so acceptable that
'Reggie' is included. 'Sydney' to 'Sideny' was another preferred transcription
change, although not the robot's name."*

(He typed `Sideny`; the rule is `Sydney -> Sidney`, which is what
`RRRobot/cortex/config/stt_substitutions.json:33-34` actually carries and what
is written below. The typo is quoted, not propagated.)

**The eighth rule is not an odd one out and it is not a robot-name rule.** Two
things follow from that and a future reader must not undo either:

* it is carried, so do not delete it as a stray; and
* **it is NOT a wake name.** The table below is a MAPPING, and the wake set is
  derived from the entries whose replacement is `Reachy` -- so the exclusion
  is a fact of the data and not a second list to keep in sync. Adding "Sidney"
  to the wake set would have the robot answer to a guest's name, and the
  derivation makes that unreachable rather than merely discouraged.

EXACT STRINGS, NEVER FUZZY
--------------------------

Commit `cc0bd41` (2026-07-07) already priced the alternative and rejected it:
*"edit-distance scores 'reach'/'preachy' above the real mishearings, so it
would false-wake and miss"*. Every rule here is a literal alternative in one
word-boundary alternation. `preachy`, `reach`, `enriched Richies` and
`Ricciardo` must not match, and `test_fixups.py` proves each of them beside a
case that does.
"""

from __future__ import annotations

import dataclasses
import re

#: What every rule below rewrites to, and the robot's wake word.
CANONICAL_NAME = "Reachy"

#: **THE WHOLE LIST, AND THE ONLY COPY OF IT.** All eight rows of
#: `RRRobot/cortex/config/stt_substitutions.json:1-51`, in that file's order,
#: `from -> to`, verbatim. ONE PER LINE, so removing any single rule is a
#: one-line deletion.
#:
#: **It is a mapping and not a list, and that is load-bearing.** The wake set
#: is derived below from the entries whose replacement IS the robot's name, so
#: `Sydney -> Sidney` is excluded from it *by what it does* rather than by a
#: second list somebody has to remember to keep in sync -- which would be the
#: same shape as the three copies this task collapsed, one level up. A ninth
#: rule added here cannot accidentally teach the robot a new name: if the
#: replacement is not `Reachy`, it is not a wake name, automatically.
#:
#: `Richie` and `Reggie` are ordinary given names and `Ricci` is a real
#: surname, so a blanket rewrite could in principle make a guest called Richie
#: unnameable in the transcript. **That question was put to Ryan and he closed
#: it**: *"All of the examples were common transcription errors of the spoken
#: 'Reachy', so acceptable that 'Reggie' is included."* All seven stay, and
#: there is deliberately NO flag or switch guarding them -- scaffolding for a
#: decision already made is just a second thing to read.
#: `brain/src/brain/tools/reserved_names.py:196-206` is where the same trade
#: is priced for enrolment, and it takes the other side on purpose: there a
#: real Richie "pays one extra sentence" and is then believed.
FIXUPS: dict[str, str] = {
    "Richie": CANONICAL_NAME,
    "Ritchie": CANONICAL_NAME,
    "Reachie": CANONICAL_NAME,
    "Rachine": CANONICAL_NAME,
    "Ricci": CANONICAL_NAME,
    # THE ODD ONE OUT, AND IT IS MEANT TO BE HERE. This one does not correct a
    # mishearing of the robot -- it corrects the spelling of a PERSON's name,
    # and the robot is not in it. Ryan, 2026-09-18: *"'Sydney' to 'Sideny' was
    # another preferred transcription change, although not the robot's name."*
    # (He typed `Sideny`; the rule is `Sydney -> Sidney`, which is what the old
    # file at `:33-34` carries. The typo is quoted, not propagated.) Do not
    # tidy it away as a stray, and do not read it as a robot-name rule: the
    # derivation below is what keeps the difference true.
    "Sydney": "Sidney",
    "Reggie": CANONICAL_NAME,
    "Richia": CANONICAL_NAME,
}

#: The entries whose replacement is the robot's own name -- DERIVED, never
#: maintained. This is what `gates.SEEDED_WAKE_ALIASES` and
#: `enrolment_wake.ROBOT_NAMES` read, and it is why nothing that rewrites to a
#: person can reach `GateConfig.all_names` and have the robot answer to a
#: guest's name.
MISHEARD_AS_REACHY: tuple[str, ...] = tuple(
    heard for heard, written in FIXUPS.items() if written == CANONICAL_NAME
)

#: The wake vocabulary this table implies: the robot's name and every
#: mishearing of it, and nothing else. `gates.py` keeps its own split between
#: canonical names and aliases; this is the set that split must add up to.
WAKE_NAMES: tuple[str, ...] = (CANONICAL_NAME, *MISHEARD_AS_REACHY)

#: One word-boundary, case-insensitive alternation over all eight rules, built
#: once. `re.escape` because the rule strings are data, not pattern source.
#: `heard.lower() -> written`. `case_insensitive: true` was on every row of
#: the old file, so the match is folded and the table has to be too.
_WRITTEN_FOR: dict[str, str] = {h.lower(): w for h, w in FIXUPS.items()}

_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(heard) for heard in FIXUPS) + r")\b",
    re.IGNORECASE,
)


def _match_case(heard: str, canonical: str) -> str:
    """`canonical` wearing the case pattern of the text that was matched.

    The old rules were `case_insensitive: true` with a single fixed `to`
    string, so this is the one place the port is not byte-for-byte: a shouted
    "RICHIE!" becoming a demure "Reachy" reads as a second transcription error
    to whoever is looking at the console. Three patterns are preserved --
    lower, UPPER (two letters or more, so a one-letter token is not "shouted")
    and Title -- and anything else (`RiChIe`) takes the canonical spelling,
    because there is no case pattern there to keep.
    """
    if heard.islower():
        return canonical.lower()
    if heard.isupper() and len(heard) > 1:
        return canonical.upper()
    if heard[:1].isupper() and heard[1:].islower():
        return canonical[:1].upper() + canonical[1:].lower()
    return canonical


def _written_for_match(match: re.Match[str]) -> str:
    heard = match.group(0)
    return _match_case(heard, _WRITTEN_FOR[heard.lower()])


def apply(text: str) -> str:
    """Every rule applied to `text` -- seven to `Reachy`, one to `Sidney`.

    Whole words only, any case, and a no-op (the same object) when nothing
    matches -- which is 98.3% of turns (`docs/results/45-name-fixups.md`,
    "58 of 3,324 turns").
    """
    if not text:
        return text
    return _PATTERN.sub(_written_for_match, text)


@dataclasses.dataclass(frozen=True)
class Fixup:
    """What one ingest did: the text as heard, and the text as read."""

    text: str
    text_raw: str | None = None

    @property
    def changed(self) -> bool:
        return self.text_raw is not None


def heard(text: str) -> Fixup:
    """`text` as everything downstream should read it, plus the original.

    `text_raw` is None when nothing was rewritten, so a caller stores the
    original only on the turns that have one.
    """
    fixed = apply(text)
    return Fixup(text=fixed, text_raw=None if fixed == text else text)


def fix_turn(turn: object) -> bool:
    """Rewrite a `Turn` in place at ingest. True when it changed.

    **Called ONCE per turn, by the submitter, before `engine.submit`.** The
    three voice submitters are `body/server.py` (`chat.send`, the DEPLOYED
    path -- the Pi submits over `/robot` and the mic socket is `drive=0` --
    and `chat.overheard`) and `gateway_voice/session.py`'s driving socket.
    Not in the engine: a turn typed into the console is not a transcript, and
    a person who types "Richie" meant it.

    Idempotent, because no rule's `to` is any rule's `from`: applying it twice
    changes nothing. It is still applied once, so `text_raw` is the microphone's
    words and not an intermediate.

    Typed `object` and written defensively for the same reason `Turn.gate_outcome`
    is typed `Any`: this module is imported by `turn/gates.py` and must not
    import back out of it. Never raises -- a fixup that fails must cost the
    turn nothing.
    """
    try:
        result = heard(getattr(turn, "text", "") or "")
    except Exception:  # pragma: no cover - defensive; see docstring
        return False
    if result.text_raw is None:
        return False
    turn.text_raw = result.text_raw  # type: ignore[attr-defined]
    turn.text = result.text  # type: ignore[attr-defined]
    return True


__all__ = [
    "CANONICAL_NAME",
    "FIXUPS",
    "MISHEARD_AS_REACHY",
    "WAKE_NAMES",
    "Fixup",
    "apply",
    "fix_turn",
    "heard",
]
