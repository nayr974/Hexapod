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

BRIEF 792: AND A HISTORY LABEL AT THE REPLY'S HEAD. The model wrote turn
52192's `[spoke first, unprompted]` because its own history writes that
note; the voice dropped it as a bracket, but the `turns` row and the console
kept it, and a speaker label in the "Ryan:" form would have been spoken. At
the HEAD of a reply only (`head_labels=`), the labels the history itself
writes are dropped: its bracketed notes, the `heard in the room` and `the
music` forms, and a speaker label that is one of the names the history is
using or the robot's own. The SET is the history writer's
(`brain.context.history.head_labels`, its own constants); this module only
holds its shape (`HeadLabels`) and the walk. Nothing mid-reply is touched.

Pure, never raises on a str.
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any

__all__ = ["SAY_LINE_RE", "HeadLabels", "at_line_start_after", "open_say_at",
           "still_reply_head", "strip_emphasis", "words_for_him"]


@dataclasses.dataclass(frozen=True)
class HeadLabels:
    """BRIEF 792: the labels a history line opens with, as its writer spells
    them (`brain.context.history.head_labels` builds this; one owner).

    `markers`: whole bracketed notes (`[spoke first, unprompted]`), lowercased.
    `names`: speaker labels written as `name: ...` (`ryan`, `reachy`, `heard
    in the room`), lowercased. `titled`: those of `names` the writer may
    follow with a parenthesised title (`the music ("Fix You"): ...`)."""

    markers: frozenset[str] = frozenset()
    names: frozenset[str] = frozenset()
    titled: frozenset[str] = frozenset()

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


#: BRIEF 792: the head walk's pieces. A blank run; any bracket (a history
#: marker is dropped, any other -- a tag -- is kept where it stood); a `SAY:`
#: cue; a speaker label and its colon.
_HEAD_BLANK_RE = re.compile(r"\s+")
_HEAD_BRACKET_RE = re.compile(r"\[([^\[\]\n]*)\]")
_HEAD_CUE_RE = re.compile(r"(?:\*{1,2}|_{1,2})?(SAY[ \t]*:)(?:\*{1,2}|_{1,2})?", re.IGNORECASE)
_HEAD_LABEL_RE = re.compile(
    r"(?P<name>[^\n:\[\]()]{1,60}?)[ \t]*(?P<title>\([^()\n]{0,120}\))?[ \t]*:")
#: A title still arriving after a titled label: `the music (`, `("Fix Y`.
_OPEN_TITLE_RE = re.compile(r" ?\([^()\n]{0,120}(?:\) ?)?\Z")
_BLANKS_RE = re.compile(r"[ \t]+")


def _label_at(text: str, pos: int, labels: HeadLabels) -> re.Match[str] | None:
    match = _HEAD_LABEL_RE.match(text, pos)
    if match is None:
        return None
    name = " ".join(match.group("name").split()).lower()
    if name not in labels.names:
        return None
    if match.group("title") is not None and name not in labels.titled:
        return None
    return match


def _head_walk(text: str, labels: HeadLabels,
               cues: list[str] | None = None) -> tuple[int, list[str], bool]:
    """`(where the walk stopped, the tags it kept, whether it dropped
    anything)`: over the reply's head, the blanks, the history's markers and
    labels and a `SAY:` cue go, and any other bracket is kept in order."""
    pos, kept, dropped = 0, [], False
    while pos < len(text):
        match = _HEAD_BLANK_RE.match(text, pos)
        if match is not None:
            pos = match.end()
            continue
        match = _HEAD_BRACKET_RE.match(text, pos)
        if match is not None:
            if " ".join(match.group(0).split()).lower() in labels.markers:
                dropped = True
            else:
                kept.append(match.group(0))
            pos = match.end()
            continue
        match = _HEAD_CUE_RE.match(text, pos)
        if match is not None:
            if cues is not None:
                cues.append(match.group(1))
            pos, dropped = match.end(), True
            continue
        match = _label_at(text, pos, labels)
        if match is not None:
            pos, dropped = match.end(), True
            continue
        break
    return pos, kept, dropped


def _drop_head_labels(text: str, labels: HeadLabels, cues: list[str] | None) -> str:
    found: list[str] = []
    pos, kept, dropped = _head_walk(text, labels, found)
    if not dropped:
        return text
    if cues is not None:
        cues.extend(found)
    rest = text[pos:]
    return " ".join([*kept, rest]) if kept and rest else " ".join(kept) or rest


def words_for_him(text: Any, *, head: bool = True, keep_tags: bool = False,
                  cues: list[str] | None = None,
                  head_labels: HeadLabels | None = None) -> str:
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

    `head_labels` (BRIEF 792), with `head`: the text is the REPLY's head, and
    the history's own labels there are dropped (`HeadLabels`). A reply of
    nothing else is "" -- silence, not an empty clause.
    """
    def drop(match: re.Match[str]) -> str:
        if cues is not None:
            cues.append(match.group("cue"))
        return match.group("tags")

    out = str(text or "")
    if head and head_labels is not None:
        out = _drop_head_labels(out, head_labels, cues)
    out = (SAY_LINE_RE if head else _SAY_AFTER_BREAK_RE).sub(drop, out)
    if keep_tags:
        return out
    return _SPACE_RE.sub(" ", _BRACKET_RE.sub(" ", out)).strip()


#: BRIEF 921 RIDER: paired markdown emphasis around words -- `*x*`, `**x**`,
#: `_x_`, `__x__` and a backtick span -- on one line. A pair opens where no
#: word character (nor the same mark) stands before it and closes where none
#: follows, and the marks hug the words, so `2*3`, `snake_case`, `a_b.com`, a
#: tag's `very_happy` and a lone or spaced asterisk are not pairs.
_EMPHASIS_RE = re.compile(
    r"(?<![\w*])(?P<star>\*{1,3})(?=[^\s*])(?P<s>[^\n]*?[^\s*])(?P=star)(?![\w*])"
    r"|(?<![\w_])(?P<under>_{1,3})(?=[^\s_])(?P<u>[^\n]*?[^\s_])(?P=under)(?![\w_])"
    r"|(?<!`)(?P<tick>`{1,3})(?=[^\s`])(?P<t>[^\n`]*?[^\s`])(?P=tick)(?!`)")


def strip_emphasis(text: Any) -> str:
    """BRIEF 921 RIDER: `text` with its paired emphasis marks removed, the
    words inside kept (`*Against the Day*` -> `Against the Day`). Live, Tier A
    wrote a title in asterisks and nothing on the speech path took them.

    Applied where a pair is WHOLE: per clause in `brain.gateway_voice.tts.
    shape_text` (every clause to the engine) and on the `turns` row
    (`RunEngine._persist_assistant_turn`, the console's transcript and the
    history). Never per streamed delta, which can cut a pair in two. Pure."""
    def keep(match: re.Match[str]) -> str:
        return match.group("s") or match.group("u") or match.group("t") or ""

    out = str(text or "")
    if not any(c in out for c in "*_`"):
        return out
    return _EMPHASIS_RE.sub(keep, out)


def at_line_start_after(text: str, was: bool) -> bool:
    """After `text` streamed, does the next chunk start a line?

    Trailing blanks and brackets leave a line at its start; a text of nothing
    else leaves the state as it `was`. Pure."""
    rest = _TRAILING_LEAD_RE.sub("", text or "")
    if not rest:
        return was
    return rest.endswith("\n")


def still_reply_head(text: str, was: bool, labels: HeadLabels | None) -> bool:
    """BRIEF 792: after `text` streamed, is the next chunk still the reply's
    head? Only while everything so far was blanks, brackets, a cue or the
    history's labels. Pure."""
    if not was or labels is None:
        return False
    t = text or ""
    return _head_walk(t, labels)[0] >= len(t)


def _open_label_at(text: str, labels: HeadLabels) -> int | None:
    """BRIEF 792: where a history label still arriving at the reply's head
    begins (`Ry` of `Ryan:`, `the music ("Fix`), or None."""
    pos = _head_walk(text, labels)[0]
    piece = text[pos:]
    if not piece or "\n" in piece:
        return None
    norm = _BLANKS_RE.sub(" ", piece).lower()
    for name in labels.names:
        if name.startswith(norm):
            return pos
        if norm.startswith(name):
            rest = norm[len(name):]
            if rest in ("", " "):
                return pos
            if name in labels.titled and _OPEN_TITLE_RE.match(rest):
                return pos
    return None


def open_say_at(text: str, head: bool, labels: HeadLabels | None = None) -> int | None:
    """Where a line-start cue still arriving begins at the end of `text`, or
    None: `\\nSA` + `Y: hi` is held until it is whole, as a split tag is.
    `head` says whether `text` itself starts a line. Pure.

    BRIEF 792: `labels`, given only while `text` is the REPLY's head: a
    history label still arriving there is held the same way."""
    t = text or ""
    if labels is not None:
        at = _open_label_at(t, labels)
        if at is not None:
            return at
    match = _PARTIAL_RE.search(t)
    if match is None or not match.group("piece"):
        return None
    if match.start() == 0 and not head:
        return None
    return match.start("piece")
