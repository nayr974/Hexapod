"""The re-say guard: a continuation request does not say the reply twice.

**Defect D-E2**, task 13 E.14, and **task 360**. A turn can take more than one
Tier A request: `first_clause_hold` splits the reply at the first clause and
resumes it, and the tool loop re-opens the turn after every tool. On a later
request the model is free to start its reply again from the top.

* 2026-09-06, `history-probe` turn 3, run `r0e8387b6a4c6`: request 1 wrote 45
  tokens of answer and a `remember_fact` call, the tool ran, and request 2
  wrote the same 41 tokens a second time, BYTE FOR BYTE. Task 13 built the
  literal guard below.
* 2026-11-01 18:32:43Z, turn 13306, run `r3d3c192efa21`: request 2 wrote the
  answer and a `remember_fact` call, and request 3 -- the post-tool
  continuation -- wrote it again with two words changed ("Belleville Three"
  for "The Belleville three", "Thursday" for "Friday"). The literal guard stood
  down at the first differing word and the robot spoke 42 s, two copies.

THREE VERDICTS (`judged_by`), one per guarded request:

* `literal` -- the request's text is a leading slice of what the run has said,
  or the whole of it and then more. Today's rule, unchanged: held while it
  matches, dropped, and anything past the re-said text is released.
* `similar` -- task 360, and ONLY on the post-tool continuation (`similar=True`;
  the hold path's request 2, which continues request 1's prefix in place under
  `continue_final_message`, keeps the literal rule alone). The first sentence
  of the request is held and judged by CONTAINMENT; contained, it is dropped,
  and so is each sentence after it while it stays contained; the first
  sentence that is not is released, with everything after it, and the guard
  stands down. The model's correction of a fact inside a re-say ("Thursday")
  is lost with the re-say BY DESIGN: the first copy was spoken and is the
  record.
* `none` -- a genuine continuation: released whole, at most one sentence held.

CONTAINMENT, AND WHY NOT THE CLAUSE INDEX. The brief's first wording compared
post-tool clause k with prior clause k. The live segmentation defeats that:
copy one's clause 0 is "Juan Atkins. The Belleville three."; copy two split it
into "Juan Atkins." and "Belleville Three.", so the index is off by one from
the start and clause 5 against clause 0 scores a token-set ratio of 0.667,
under the 0.8 bound -- the guard would have stood down and the bug stood
(planning's ruling, 2026-11-01: containment replaces the index wording). So a
sentence is judged against EVERYTHING the run has already said: its normalised
token sequence is matched into the run's with stdlib `difflib` (no new
dependency, `autojunk` off so common words are not junked on a long reply),
and it is contained when the matched share is at or above
`BRAIN_ECHO_GUARD_SIMILARITY` (0.8) -- or when exactly ONE of its tokens is
unmatched in a sentence of four or more. That allowance is the corrected-fact
case and nothing wider: the live clause 8, "Died Thursday, sixty-four.", is
four tokens with one changed, 0.75 by the share, and it must go with the
re-say. A sentence of five or more with one changed already clears 0.8.

NORMALISATION: lower case; every bracketed stage tag (`[EMOTION:..]`,
`[LOOK:..]`, `[long pause]`, any `[...]`) removed; punctuation dropped; the
articles a/an/the dropped; whitespace collapsed. Tokens are words.

THE HOLD IS NOT A STALL (`docs/rules/turn-latency-invariants.md`, invariant 8
and invariant 20: the FIRST-AUDIBLE-CLAUSE budget). The guard is armed on a
post-tool request only, so the pre-tool pass -- the one that puts the turn's
first audible clause out -- never passes through it, and its budget and its
test are unchanged. On the post-tool request the hold is bounded by the first
sentence boundary or `BRAIN_ECHO_GUARD_HOLD_MS` (400 ms), whichever comes
first, measured from the first held delta that carries a WORD (a bare tag is
not speech; the live copy two opened with two tags), and enforced by a timer
on the engine's clock as well as on every delta, so a stalled stream is
released too. And it is released EARLY the moment the held words cannot be a
re-say: three complete tokens that are not in what was said. The bound
releases only a partial that has stopped reading as a re-say: one whose words
are all already said is held to its sentence end (turn 45828, `_still_a_re_say`).
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable
from typing import Any

from .pacing import cut_at_first_sentence

JUDGED_LITERAL = "literal"
JUDGED_SIMILAR = "similar"
JUDGED_NONE = "none"
JUDGED = (JUDGED_LITERAL, JUDGED_SIMILAR, JUDGED_NONE)

#: `BRAIN_ECHO_GUARD_SIMILARITY`: the matched share at which a sentence is a re-say.
DEFAULT_SIMILARITY = 0.8
#: `BRAIN_ECHO_GUARD_HOLD_MS`: the most a post-tool first sentence is held.
DEFAULT_HOLD_MS = 400.0
#: A held partial with this many complete words not in what was said is new.
NOVEL_RELEASE = 3

#: The one trailing line the tool result carries on the turn's post-tool
#: request, in the brain's voice (task 360 item 3): the model is TOLD it has
#: spoken, not only shown the assistant message.
TOOL_RESULT_ALREADY_SAID = (
    "(you have already said the above aloud; go on from there, do not say it again)")
#: BRIEF 909: THE FOLD LAP'S LINE QUOTES WHAT WAS SAID. On a fold (645) the
#: line sits after the search results, so "the above" read as the results and
#: about one fold in four restated its first sentence (12-09 05:58:11Z). On a
#: FOLD lap, and only there, the line names the words themselves, says to go
#: on from their last word, and leaves a correction its own sentence (the
#: "Analogue Productions, not the mail-order shop I said" case stays allowed).
FOLD_ALREADY_SAID = (
    "(you have already said aloud «{said}»; go on from their last word and say none "
    "of those words again; if what was found corrects them, you may say so in a new "
    "sentence, only if you must)")
_FOLD_LINE = re.compile(
    r"\n\(you have already said aloud «[^\n]*»; go on from their last word "
    r"and say none of those words again; [^\n]*\)\Z")

_TAG = re.compile(r"\[[^\]]*\]")
_OPEN_TAG = re.compile(r"\[[^\]]*$")
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")
_ARTICLES = frozenset({"a", "an", "the"})


def fold_already_said(spoken: str) -> str:
    """`FOLD_ALREADY_SAID` for the words a fold lap has said aloud: stage tags
    out, whitespace on one line (the line is stripped by its shape)."""
    said = " ".join(_TAG.sub(" ", spoken or "").split())
    return FOLD_ALREADY_SAID.format(said=said)


def strip_already_said(content: str) -> str:
    """A tool result without its trailing already-said line, either kind
    (task 366: the line rides the latest result only)."""
    suffix = f"\n{TOOL_RESULT_ALREADY_SAID}"
    if content.endswith(suffix):
        return content[: -len(suffix)]
    match = _FOLD_LINE.search(content)
    return content[: match.start()] if match else content


def normalise(text: str) -> list[str]:
    """The tokens a sentence is judged by (see the module docstring)."""
    lowered = _TAG.sub(" ", (text or "").lower().replace("’", "'"))
    return [w for w in _WORD.findall(lowered) if w not in _ARTICLES]


def _complete_tokens(text: str) -> list[str]:
    """`normalise` over a PARTIAL: a trailing word or tag still arriving is out."""
    body = _OPEN_TAG.sub("", text or "")
    if body and (body[-1].isalnum() or body[-1] in "'’"):
        body = re.sub(r"[\w'’]+$", "", body)
    return normalise(body)


def _matched(tokens: list[str], said: list[str]) -> int:
    if not tokens or not said:
        return 0
    matcher = difflib.SequenceMatcher(None, tokens, said, autojunk=False)
    return sum(block.size for block in matcher.get_matching_blocks())


def contained(
    sentence: str | list[str],
    said: str | list[str],
    threshold: float = DEFAULT_SIMILARITY,
) -> bool:
    """Is `sentence` a re-say of something in `said`? Containment, not index."""
    tokens = normalise(sentence) if isinstance(sentence, str) else sentence
    prior = normalise(said) if isinstance(said, str) else said
    n = len(tokens)
    if not n:
        return False
    matched = _matched(tokens, prior)
    return matched >= threshold * n or (n >= 4 and n - matched <= 1)


def sentences(text: str) -> int:
    """How many sentences `text` holds, by the speaker's sentence rule."""
    count = 0
    rest = (text or "").strip()
    while rest:
        head, rest = cut_at_first_sentence(rest)
        if not head:
            break
        count += 1
    return count + (1 if normalise(rest) else 0)


_LITERAL, _FIRST, _SUPPRESS = "literal", "first", "suppress"


class EchoGuard:
    """Feed it each released delta of a continuation request.

    `similar=False` is task 13's guard byte for byte (the hold path's request
    2). `similar=True` is the post-tool continuation: `clock` and `release`
    (the engine's emit for text the timer frees) bound the hold.
    """

    __slots__ = (
        "prior", "buffer", "active", "suppressed", "similar", "threshold",
        "hold_s", "clock", "release", "phase", "judged_by", "suppressed_clauses",
        "held_since", "timer", "_said",
    )

    def __init__(
        self,
        prior: str,
        *,
        similar: bool = False,
        threshold: float = DEFAULT_SIMILARITY,
        hold_ms: float = DEFAULT_HOLD_MS,
        clock: Any = None,
        release: Callable[[str], None] | None = None,
    ) -> None:
        self.prior = (prior or "").strip()
        self.buffer = ""
        self.suppressed = 0
        self.suppressed_clauses = 0
        self.active = bool(self.prior)
        self.similar = bool(similar)
        self.threshold = float(threshold)
        self.hold_s = max(0.0, float(hold_ms)) / 1000.0
        self.clock = clock
        self.release = release
        self.phase = _LITERAL
        self.judged_by: str | None = None
        self.held_since: float | None = None
        self.timer: Any = None
        self._said: list[str] | None = None

    # ------------------------------------------------------------ the feed

    def feed(self, text: str) -> str:
        """The part of `text` that may be emitted. `""` while holding."""
        if not self.active:
            return text
        self.buffer += text
        probe = self.buffer.lstrip()
        if not probe:
            return ""
        if self.similar:
            self._start_hold()
        if self.phase == _LITERAL:
            if self.prior.startswith(probe):
                return ""
            if probe.startswith(self.prior):
                # The whole of it, said again, and then some. The tail is new.
                tail = probe[len(self.prior):]
                self._suppress(self.buffer[: len(self.buffer) - len(tail)])
                self.judged_by = JUDGED_LITERAL
                self._stand_down()
                return tail
            if not self.similar:
                self.judged_by = JUDGED_NONE
                return self._release_all()
            self.phase = _FIRST
        return self._judge()

    def _judge(self) -> str:
        """Drop whole contained sentences; release at the first new one."""
        while True:
            lead = len(self.buffer) - len(self.buffer.lstrip())
            head, tail = cut_at_first_sentence(self.buffer[lead:])
            if self.phase == _FIRST:
                # A one-word opening ("Yes.") is too little to call a re-say:
                # the first unit runs on to the sentence that gives it two.
                while head and len(normalise(head)) < 2:
                    more, tail2 = cut_at_first_sentence(tail)
                    if not more:
                        head = ""
                        break
                    head, tail = head + more, tail2
            if head:
                if contained(head, self.said, self.threshold):
                    self._suppress(self.buffer[: lead + len(head)])
                    self.buffer = tail
                    self.judged_by = JUDGED_SIMILAR
                    self.phase = _SUPPRESS
                    self._cancel_timer()
                    if not tail:
                        return ""
                    continue
                return self._release_all()
            partial = _complete_tokens(self.buffer)
            if len(partial) - _matched(partial, self.said) >= NOVEL_RELEASE:
                return self._release_all()
            if self.phase == _FIRST and self._expired() and not self._still_a_re_say():
                return self._release_all()
            return ""

    # ------------------------------------------------------------ the ends

    def finish(self) -> str:
        """The request ended normally: judge what is still held. Text to emit."""
        if not self.active:
            return ""
        if self.phase == _LITERAL:
            # Never grew past what had been said: a duplicate, whole or partial.
            if self.buffer.strip():
                self._suppress(self.buffer)
                self.judged_by = JUDGED_LITERAL
            self.buffer = ""
            self._stand_down()
            return ""
        rest = self.buffer
        floor = 2 if self.phase == _FIRST else 1
        if len(normalise(rest)) >= floor and contained(rest, self.said, self.threshold):
            self._suppress(rest)
            self.judged_by = JUDGED_SIMILAR
            self.buffer = ""
            self._stand_down()
            return ""
        if not normalise(rest) and self.phase == _SUPPRESS:
            # Only tags or punctuation left after a re-say: part of it.
            self._suppress(rest)
            self.buffer = ""
            self._stand_down()
            return ""
        return self._release_all()

    def close(self) -> int:
        """End of the request. Returns the characters dropped as a duplicate.

        Still holding here is task 13's case -- the request never grew past
        what had been said, so it is dropped. A post-tool guard is `finish`ed
        by the engine first on a normal end; reaching here still holding a
        non-literal buffer is an errored request, and that text is not a
        re-say, so it is not counted as one.
        """
        if self.active:
            if self.phase == _LITERAL and self.buffer:
                self._suppress(self.buffer)
                if self.buffer.strip():
                    self.judged_by = JUDGED_LITERAL
            self.buffer = ""
            self._stand_down()
        return self.suppressed

    def verdict(self) -> str:
        return self.judged_by or JUDGED_NONE

    # ------------------------------------------------------------ the hold

    @property
    def said(self) -> list[str]:
        if self._said is None:
            self._said = normalise(self.prior)
        return self._said

    def _start_hold(self) -> None:
        if self.held_since is not None or self.clock is None:
            return
        if not normalise(_OPEN_TAG.sub("", self.buffer)):
            return  # a bare tag, or one still arriving, is not speech
        self.held_since = self.clock.now()
        if self.release is not None and hasattr(self.clock, "call_later"):
            self.timer = self.clock.call_later(self.hold_s, self._on_timer)

    def _expired(self) -> bool:
        return (self.held_since is not None and self.clock is not None
                and self.clock.now() - self.held_since >= self.hold_s)

    def _on_timer(self) -> None:
        """The hold's bound, fired by the clock: a stalled first sentence goes."""
        self.timer = None
        if not self.active or self.phase != _FIRST:
            return
        if self._still_a_re_say():
            # Turn 45828: every word held is one already said, so the bound
            # waits for the sentence; the first new words release it
            # (`_judge`, on the next delta).
            return
        text = self._release_all()
        if text and self.release is not None:
            self.release(text)

    def _still_a_re_say(self) -> bool:
        """The held partial's complete words read as a re-say (`contained`).

        TURN 45828 (run r2e69d311cb65, 2026-11-29 05:36Z): a one-word opening
        ("Porpoise.") is judged with the sentence after it, and at Tier A's
        ~45 ms a token that sentence ended ~700 ms into the hold. The 400 ms
        bound released a partial whose every word was already said, the
        guard read `none` and both copies were spoken. A partial that is
        still a re-say is held to its sentence; one that has turned new goes
        at the bound, as before.
        """
        partial = _complete_tokens(self.buffer)
        return bool(partial) and contained(partial, self.said, self.threshold)

    def _cancel_timer(self) -> None:
        timer, self.timer = self.timer, None
        if timer is not None:
            timer.cancel()

    # ------------------------------------------------------------ helpers

    def _suppress(self, text: str) -> None:
        self.suppressed += len(text)
        self.suppressed_clauses += sentences(text)

    def _release_all(self) -> str:
        held, self.buffer = self.buffer, ""
        if self.judged_by is None:
            self.judged_by = JUDGED_NONE
        self._stand_down()
        return held

    def _stand_down(self) -> None:
        self.active = False
        self._cancel_timer()


# ====================================================================== 692

#: BRIEF 692: the `ledger` event (`source='gateway'`, the echo guard's) for a
#: read-back the guard kept off the voice, one row per dropped line.
READ_BACK_EVENT = "read_back_dropped"
#: The row's keys, exactly.
READ_BACK_ROW_KEYS = frozenset({
    "event", "run_id", "session_id", "label", "pass", "dropped_chars", "followed"})

_LEADING_TAGS = re.compile(r"\s*(?:\[[^\]]*\]\s*)*")
_OPEN, _LINE = "open", "line"


class ReadBackGuard:
    """BRIEF 692: a reply is never his own line read back.

    Bench 633 (`bench/633/amend`), turns 43662 and 43943, and gx10-1 twice in
    fourteen days (`r60331b032a9f`, "Ryan: Just a transcript.", SPOKEN;
    `r69d001b32b6b`, "speaker_1: And right the avox person..."): the reply
    was his own words under his own label, the shape `ContextAssembler.build`
    gives his line (`f"{speaker}: {user_text}"`), copied back as the answer.

    THE ECHO GUARD'S FAMILY, JUDGED AGAINST HIS TURN. `EchoGuard` judges a
    continuation against what the RUN has said; this judges the OPENING of a
    reply of his against what HE said, by the same `normalise` (tags out)
    and the same `contained` at the same 0.8.

    WHAT IS A LABEL. One of `labels` (his resolved label, his raw diarizer
    tag, `user`; case folded) and then a COLON, at the very start of the
    reply once leading stage tags and whitespace are skipped. A name in a
    sentence ("Ryan, it's on the shelf.") is not a label: the guard holds
    only while the opening could still BE `label:`, and lets everything go
    on the first character that cannot -- the comma here, the "F" of
    "Fair", so an ordinary reply waits for nothing.

    WHAT IS DROPPED. The label, always: it is a transcript's head, never
    speech. Then each whole sentence after it while it is `contained` in his
    words; the leading tags go with the first sentence's verdict. The first
    sentence that is not contained is released with everything after it
    ("Ryan: You said it's cluttered, so I'll leave it." speaks the answer).
    A held partial with `NOVEL_RELEASE` complete words he did not say is
    released early, as `EchoGuard`'s is.

    PASSES. `finish` ends a stretch (a request's end, a tool call, the
    terminal): what is held is judged, and a guard that released no word re-
    opens for the next pass, so 676's one answer step is judged too. A pass
    that dropped its line and released no word sets `read_back`.
    """

    __slots__ = ("labels", "his", "threshold", "active", "phase", "buffer", "lead",
                 "label", "dropped", "dropped_lines", "passes", "read_back", "followed",
                 "_dropped_this_pass")

    def __init__(self, labels: Any, his_words: str, *,
                 threshold: float = DEFAULT_SIMILARITY) -> None:
        self.labels = tuple(sorted({str(x).strip().lower() for x in labels or ()
                                    if str(x or "").strip()}, key=len, reverse=True))
        self.his = normalise(his_words)
        self.threshold = float(threshold)
        self.active = bool(self.labels)
        self.phase = _OPEN
        self.buffer = ""
        #: The stage tags ahead of the label, held for the first sentence's verdict.
        self.lead = ""
        #: The label as the model wrote it (the row's), the characters dropped,
        #: the sentences of his dropped, and the passes that dropped a line.
        self.label = ""
        self.dropped = 0
        self.dropped_lines = 0
        self.passes = 0
        #: A pass dropped its line and released no word (676's step is owed).
        self.read_back = False
        #: Speech of its own followed a dropped line (and was released).
        self.followed = False
        self._dropped_this_pass = False

    # ------------------------------------------------------------ the feed

    def feed(self, text: str) -> str:
        """The part of `text` that may be spoken now. `""` while holding."""
        if not self.active:
            return text
        self.buffer += text
        return self._open() if self.phase == _OPEN else self._line()

    def _open(self) -> str:
        lead = _LEADING_TAGS.match(self.buffer).group(0)
        body = self.buffer[len(lead):]
        if not body or (body.startswith("[") and "]" not in body):
            return ""  # only tags, whitespace, or a tag still arriving
        folded = body.lower()
        for label in self.labels:
            if folded.startswith(label):
                stripped = body[len(label):].lstrip(" \t")
                if not stripped:
                    return ""  # "Ryan" so far: a colon may follow
                if stripped.startswith(":"):
                    self.label = body[:len(label)]
                    self.lead = lead
                    self.dropped += len(body) - len(stripped) + 1
                    self.buffer = stripped[1:]
                    self.phase = _LINE
                    if not self._dropped_this_pass:
                        self._dropped_this_pass = True
                        self.passes += 1
                    return self._line()
            elif label.startswith(folded):
                return ""  # "Rya" so far
        return self._release_all()

    def _line(self) -> str:
        while True:
            lead = len(self.buffer) - len(self.buffer.lstrip())
            head, tail = cut_at_first_sentence(self.buffer[lead:])
            if head:
                if not normalise(head) or contained(head, self.his, self.threshold):
                    self._drop(self.buffer[:lead + len(head)])
                    self.buffer = tail
                    continue
                return self._release_all()
            partial = _complete_tokens(self.buffer)
            if len(partial) - _matched(partial, self.his) >= NOVEL_RELEASE:
                return self._release_all()
            return ""

    def finish(self) -> str:
        """A stretch ended: judge what is held. Returns the text to speak."""
        if not self.active:
            return ""
        if self.phase == _OPEN:
            if not normalise(self.buffer):
                # Tags or nothing: released, and the guard stays open.
                held, self.buffer = self.buffer, ""
                return held
            return self._release_all()
        rest = self.buffer
        if normalise(rest) and not contained(rest, self.his, self.threshold):
            return self._release_all()
        self._drop(rest)
        self.buffer = ""
        self.read_back = True
        self.phase = _OPEN
        self._dropped_this_pass = False
        return ""

    def stand_down(self) -> None:
        """Nothing more is judged (a declined head, the run's end)."""
        self.active = False
        self.buffer = ""

    # ------------------------------------------------------------ helpers

    def _drop(self, text: str) -> None:
        self.dropped += len(text)
        if normalise(text):
            self.dropped_lines += 1
        if self.lead:
            # The leading tags go with the first sentence's verdict.
            self.dropped += len(self.lead)
            self.lead = ""

    def _release_all(self) -> str:
        if self.phase == _LINE:
            #: The label stays dropped; the lead tags (when the first sentence
            #: was not dropped) go out with what follows.
            self.followed = self.followed or bool(self.dropped_lines)
            held = self.lead + self.buffer.lstrip()
        else:
            held = self.buffer
        self.buffer = ""
        self.lead = ""
        self.active = False
        return held
