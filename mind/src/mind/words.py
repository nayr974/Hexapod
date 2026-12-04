"""BRIEF 788: the words that reach him -- one owner.

Ryan, 2026-12-04, of a line the robot said aloud and the console showed:
"should we strip the string "SAY: " to protect against this? SAY: Right, you
did take it -- I doubted you for no reason. [EMOTION:affectionate]
[LOOK:ryan]". The model wrote `[spoke first, unprompted]`, a blank line, then
`SAY: Right, ...` (run `r86d3d619eb2e`, turn 52192): the head was a bracket,
so the head-only `SAY:` strip never matched, and the cue was sent to the
voice and written to the `turns` row.

`SAY:` is not a grammar this brain has: prose is spoken as written and the
decline is the bare `STAY_SILENT`. A `SAY:` the model still writes is a
habit, and it is control, never words -- wherever it starts a LINE: at the
head of the text, or right after a line break, after any blanks and bracketed
tags on that line (which stay, for the tag strip to read). Mid-sentence it is
his words or the robot's -- "I'll say: yes" keeps its verb. The token goes and
what follows it stays, so `SAY: STAY_SILENT` reads `STAY_SILENT` and is still
a decline wherever a decline is read.

`words_for_him` is the one function. Every path that sends text to the voice
(`brain.context.emotion_tags`'s one walk, which the voice session, the
presynth, L4 and the afterthought read through), the `turns` row
(`RunEngine._persist_assistant_turn`, which the console's transcript and the
history read) and the speak-first hold (`turn.gates.strip_say`) passes through
it, and so do the readers that used to spell their own `re.sub`
(`brain.context.sighting`, `mind.worth`, `mind.residents`). `mind` imports
nothing of `brain`, so the owner lives here and `brain` imports it.

Pure, never raises on a str.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["SAY_LINE_RE", "at_line_start_after", "open_say_at", "words_for_him"]

#: A line-start `SAY:` cue. Its line starts at the text's head (blanks and
#: line breaks before it included, as the head-only strip always read it) or
#: right after a `\n`; any bracketed tags ahead of the cue on that line stay
#: (`tags`), the blanks go. The cue may wear markdown emphasis (`**SAY:**`,
#: 730's round 5) and any case (task 13 Part C ruling 4: one cue, one
#: behaviour).
_CUE = (r"(?P<tags>(?:\[[^\[\]\n]*\][ \t\r]*)*)"
        r"(?:\*{1,2}|_{1,2})?(?P<cue>SAY[ \t]*:)(?:\*{1,2}|_{1,2})?[ \t]*")
SAY_LINE_RE = re.compile(r"(?:^[ \t\r\n]*|(?<=\n)[ \t\r]*)" + _CUE, re.IGNORECASE)
#: The same, for a chunk whose first character does not start a line.
_SAY_AFTER_BREAK_RE = re.compile(r"(?<=\n)[ \t\r]*" + _CUE, re.IGNORECASE)

#: Every bracket: a tag, a bare cue or an unknown one, and an unclosed one at
#: the end (697c's `residents._TAG_RE`, the widest of the three readers' own).
_BRACKET_RE = re.compile(r"\[[^\[\]\n]{0,80}\]|\[[^\]\n]*$")
_SPACE_RE = re.compile(r"\s+")
#: The trailing blanks and brackets that leave a line still at its start.
_TRAILING_LEAD_RE = re.compile(r"(?:[ \t\r]+|\[[^\[\]\n]*\])+\Z")
#: A cue still arriving at the end of a line start: `S`, `SA`, `SAY`, `SAY `,
#: or an emphasis mark ahead of one.
_PARTIAL_RE = re.compile(
    r"(?:^|(?<=\n))[ \t\r]*(?:\[[^\[\]\n]*\][ \t\r]*)*"
    r"(?P<piece>(?:\*{1,2}|_{1,2})?(?:S|SA|SAY[ \t]*)?)\Z",
    re.IGNORECASE)


def words_for_him(text: Any, *, head: bool = True, keep_tags: bool = False,
                  cues: list[str] | None = None) -> str:
    """The words of `text` that reach him: every line-start `SAY:` dropped.

    `head`: the text's first character starts a line (a whole reply, or a
    delta that follows a line break). A stream's chunk that does not is
    `head=False`, so a delta is never eaten for where it was cut.

    `keep_tags=True` drops the cue and touches nothing else -- the speech
    path's own walk then reads the tags out with their offsets, and the
    `turns` row keeps them (the model learns its tag habit from its own
    lines). `keep_tags=False` also drops every bracket and folds whitespace
    to single spaces, stripped: the plain words, for a reader's comparison.

    `cues`, when given, has each dropped cue appended as written (`SAY:`,
    `say :`) -- the ledger's `stripped_cues` record.
    """
    def drop(match: re.Match[str]) -> str:
        if cues is not None:
            cues.append(match.group("cue"))
        return match.group("tags")

    out = (SAY_LINE_RE if head else _SAY_AFTER_BREAK_RE).sub(drop, str(text or ""))
    if keep_tags:
        return out
    return _SPACE_RE.sub(" ", _BRACKET_RE.sub(" ", out)).strip()


def at_line_start_after(text: str, was: bool) -> bool:
    """After `text` streamed, does the next chunk start a line?

    Trailing blanks and brackets leave a line at its start; a text of nothing
    else leaves the state as it `was`. Pure."""
    rest = _TRAILING_LEAD_RE.sub("", text or "")
    if not rest:
        return was
    return rest.endswith("\n")


def open_say_at(text: str, head: bool) -> int | None:
    """Where a line-start cue still arriving begins at the end of `text`, or
    None: `\\nSA` + `Y: hi` is held until it is whole, as a split tag is.
    `head` says whether `text` itself starts a line. Pure."""
    t = text or ""
    match = _PARTIAL_RE.search(t)
    if match is None or not match.group("piece"):
        return None
    if match.start() == 0 and not head:
        return None
    return match.start("piece")
