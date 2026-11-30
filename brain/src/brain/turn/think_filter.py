"""BRIEF 515: the robot never says its thinking aloud (decision 193).

Ryan, 2026-11-17 02:14Z: "the robot often exhibits <think> block behavior and
voices its thoughts out loud." This is the ONE filter at the reply stream's
boundary (`RunEngine._consume`, before the head-hold, the echo guard,
`run.text` and the `assistant_delta` frame), so nothing inside a thinking span
reaches the voice gateway's clause cutter, the TTS, the `turns` row or the
history a later turn is rendered from -- all four read what this releases.

STEP 0 (gx10-1's store, read-only, Ryan's last 200 voice turns on `reachy`,
2026-11-13 17:42Z to 2026-11-17 02:13Z, 190 assistant rows): ZERO literal
`<think>`/`</think>` in any form (and zero in all 5,694 assistant rows the
session has); every request carried `enable_thinking: false` and every
`stream_turn` came back `reasoning_tokens: 0`. The leak is the form the brief
names last, REASONING WITH NO TAG AT ALL, at the head of the reply, which is
what this model does when its scratchpad is pre-closed (`turn/engine.py`
`DEFAULT_THINKING`, task 40). The two spoken on those turns, verbatim:

    Ryan says "Crisis over" then "Yeah." -- casual, closing the loop on his
    earlier hand-on-forehead moment. I should respond briefly and naturally
    ...                                       (2026-11-15 19:25:48Z, 15.7 s)
    He's just said this out loud, and he's looking at me. A short, warm,
    human reply that takes what he said and turns it back a little. ...
                                              (2026-11-17 02:12:53Z, 11.3 s)

THE FORMS HANDLED, every one the brief lists:

* `<think>...</think>` anywhere: the span is dropped, the text either side is
  spoken. A tag split across deltas is held (at most one tag's length) until
  it is whole.
* `<think>` never closed: thinking to its end; nothing after it is spoken.
* `</think>` alone: when nothing has been spoken yet, everything before it was
  thinking (DeepSeek's `48273.</think>The calibration ...`, task 26); after
  speech has gone out the tag itself is dropped (released text cannot be
  recalled).
* `Thinking:` / `Reasoning:` at the head: thinking to its end.
* NO TAG: the head of the reply is classified before a byte of it leaves --
  the listener narrated in the third person ("Ryan says", "He's just said"),
  or the reply planned aloud ("I should respond", "a short, warm reply").
  Such a head is thinking to its end, exactly as an unclosed tag is, unless a
  `</think>` closes it.

THE COST TO AN ORDINARY REPLY. A head whose first word is not one a planning
sentence opens with is released the moment that word is complete, so most
replies leave exactly as they arrived. A head opening with one of
`HEAD_STARTERS` ("I", "So", "Okay", "He", "Ryan", ...) is held to its first
clause mark, sentence end, `HEAD_DECIDE_WORDS` words or the end of the
stream, which is where the clause cutter would cut it anyway, so the first
audio is not later. The text that leaves is byte-identical in every case.

BRIEF sixteen (brief 701's none arm: the rule caught 7 of 23 planning-shaped
replies). On a turn whose listener is named (`ThinkFilter.listener`, the
engine's `_listener_for`), a head sentence that NARRATES him in the third
person ("Ryan's back.", "He's keeping his answers short.") and is not address
is thinking: the sentence is dropped and what follows is a new head, spoken if
it is speech. A reply that is narration throughout speaks nothing, and his
turn takes 676's answer-now step. The vocative ("Ryan, ...") is address;
"He's right", "He's a ..." and "She ..." may be someone else and are spoken;
398's read-back ("... I'm not meant to greet him") is left to 398's guard.

Inner-life passes and goal steps are not filtered (`filtered_trigger`): only
a reply that is spoken.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .states import SPOKEN_ROBOT_TRIGGERS, WAKE_TRIGGERS

OPEN_TAG = "<think>"
CLOSE_TAG = "</think>"
_TAG_RE = re.compile(r"<\s*(/?)\s*think\s*>", re.IGNORECASE)
#: The longest partial tag that may sit at the end of a buffer: `< / think >`
#: with a little whitespace. Anything longer that has not closed is prose.
_PARTIAL_MAX = 16
_PARTIAL_RE = re.compile(r"<\s*/?\s*(?:t(?:h(?:i(?:n(?:k\s*)?)?)?)?)?$", re.IGNORECASE)

#: Forms, as written on the `reply_thinking` ledger row.
FORM_TAG_PAIR = "tag_pair"
FORM_UNCLOSED = "unclosed"
FORM_CLOSE_ONLY = "close_only"
FORM_PREFIX = "prefix"
FORM_UNTAGGED = "untagged"

#: The ledger row the thinking is kept on, for the console.
THINKING_EVENT = "reply_thinking"
THINKING_ROW_MAX_CHARS = 4000

#: The replies that are SPOKEN. Inner-life passes, `iv_proposal` and
#: `inner_voice` are not in it and are left exactly as they were.
SPOKEN_TRIGGERS: frozenset[str] = frozenset(
    (*WAKE_TRIGGERS, *SPOKEN_ROBOT_TRIGGERS, "ritual"))

#: A head opening with one of these is held until it can be classified.
HEAD_STARTERS: frozenset[str] = frozenset({
    #: BRIEF 670: the possessive listener ("Ryan's asking me to forget ...",
    #: the after-bench's spoken plan) was released at its first word.
    "ryan", "ryan's", "user's", "he", "he's", "hes", "she", "she's", "they", "they're",
    "the", "user", "okay", "ok", "alright", "hmm", "so", "i", "i'll", "i'm", "a",
    "short", "brief", "respond", "reply", "let", "thinking",
    "reasoning", "thought", "thoughts", "internal",
})
HEAD_DECIDE_WORDS = 12
HEAD_DECIDE_CHARS = 160

_LEADING_TAGS_RE = re.compile(r"^(?:\s*\[[^\]\n]{0,40}\])*\s*")
_FIRST_WORD_RE = re.compile(r"^([A-Za-z][A-Za-z'\u2019]*)(?=[^A-Za-z'\u2019])")
_SENTENCE_END_RE = re.compile(r"[.!?\n](?:\s|$)")
_CLAUSE_MARK_RE = re.compile("[,;:\u2014\u2013]")
#: A clause mark decides a head only after this many words, so "Okay," alone
#: does not decide "Okay, so the user wants ..." before its planning shows.
HEAD_CLAUSE_MIN_WORDS = 4
#: BRIEF 670: a head opening as an obligation ("I need to check what I can
#: see. The user is asking ...", the after-bench's other spoken plan) is not
#: decided at its first sentence: its planning shows in the second. Held to
#: `HEAD_DECIDE_WORDS` words, `HEAD_DECIDE_CHARS` or the stream's end.
_OBLIGATION_HEAD_RE = re.compile(r"^I (?:need to|should|have to|must)\b", re.IGNORECASE)
#: A head whose subject is the listener ("Ryan's just testing whether I'm
#: listening, so I'll keep it short and playful.", 2026-11-29 21:15Z, spoken
#: in full) is not decided at its first clause mark either: its narration
#: comes first and its plan only after the comma. Held as an obligation head
#: is. The vocative ("Ryan, ...", "Ryan.", "Ryan \u2014 ...") is not one.
_LISTENER_HEAD_RE = re.compile(
    r"^(?:ryan|he|she|user|hes)(?:['\u2019]s)?(?=\s+[A-Za-z])", re.IGNORECASE)

_LISTENER = r"(?:the user|the person|ryan|he|she)"
_SPEECH_VERB = (
    r"(?:says?|said|saying|asks?|asked|asking|tells?|told|telling|wants?|"
    r"wanted|seems?|mentions?|mentioned|repl(?:y|ies|ied)|responds?|"
    r"responded|answers?|answered|is looking at me|looking at me|"
    r"is closing|closing|is checking|checking in|is sharing|sharing)"
)
_REASONING_HEAD = [
    re.compile(r"^(?:thinking|reasoning|thoughts?|internal (?:monologue|reasoning))\s*:",
               re.IGNORECASE),
    re.compile(r"^(?:okay|ok|alright|hmm|so)[,.]?\s+(?:so,?\s+)?"
               + _LISTENER + r"\b", re.IGNORECASE),
    re.compile(r"^" + _LISTENER + r"(?:['\u2019]s|\s+is|\s+has|\s+was|\s+just)*\s+"
               + _SPEECH_VERB + r"\b", re.IGNORECASE),
    re.compile(r"^(?:I should|I need to|I'll|I will|I want to|I could|let me|"
               r"I'm going to)\s+(?:respond|reply|answer|acknowledge|keep (?:it|this|my)|"
               r"say something|think)\b", re.IGNORECASE),
    re.compile(r"^(?:a|my)\s+(?:short|brief|quick|warm|simple|natural)\b[^.!?]{0,60}"
               r"\b(?:reply|response|answer)\b", re.IGNORECASE),
    re.compile(r"^(?:respond|reply)\s+(?:briefly|warmly|naturally|with)\b", re.IGNORECASE),
    re.compile(r"\bthe user\b", re.IGNORECASE),
    #: BRIEF 670: a head that deliberates over its own tools ("I have a
    #: forget_fact tool available, so I should use it"): a tool's identifier,
    #: or the robot telling itself it has or should use a tool.
    re.compile(r"\b[a-z]+_[a-z]+(?:_[a-z]+)*\b"),
    re.compile(r"\b(?:I have an? [\w-]+ tool|tool available|I should use (?:it|the|that))\b",
               re.IGNORECASE),
    #: The listener narrated as the subject, then the robot planning its own
    #: reply ("Ryan's just testing whether I'm listening, so I'll keep it
    #: short"): neither half alone, both in one head.
    re.compile(r"^" + _LISTENER + r"(?:['\u2019]s|\s+is|\s+was|\s+has)?\s+[a-z][^\n]*?"
               r"(?:\bI(?:['\u2019]ll| will| should| want to| need to| can| could|"
               r"['\u2019]m going to)\s+(?:just\s+)?(?:riff|respond|reply|answer|acknowledge|"
               r"engage|mirror|tease|nudge|play along|"
               r"match (?:his|her|the) (?:energy|tone|vibe|mood)|"
               r"stay (?:warm|light|brief|short|playful))\b|"
               r"\bkeep (?:it|this|things|my (?:reply|answer))\s+"
               r"(?:short|brief|light|playful|warm|simple|casual|quick|to one)\b|"
               #: ... or talking about the turn itself (06:53:35Z and 20:58:34Z
               #: 11-29, both spoken: "this isn't an arrival", "in and out of frame").
               #: Not "greet him": a read-back of the inner directive is 398's guard's
               #: to refuse and retry (`turn/directive_echo.py`), after this filter.
               r"\b(?:arrival|in (?:and out of )?frame|"
               r"the thread|the vibe|one sentence|asked anything|bantering)\b)",
               re.IGNORECASE),
]


#: BRIEF sixteen: a head sentence that NARRATES the turn's listener in the third
#: person (brief 701's none arm: "Ryan's back. Quiet night.", "He's keeping his
#: answers short.", "He's awake again, at this hour."), not address, is thinking:
#: the sentence is dropped and what follows is a new head. Only on a turn whose
#: listener is named (`ThinkFilter.listener`); the bare filter is unchanged.
FORM_NARRATION = "narration"
#: The listener when the engine cannot name one: the household's one person,
#: as `_LISTENER` already names him. A bound label names someone else.
DEFAULT_LISTENER = "Ryan"
_DIARIZER_TAG_RE = re.compile(r"^(?:speaker_\d+|user|unknown)$", re.IGNORECASE)
#: How long a narrating head may be held while its sentences are read.
NARRATION_DECIDE_CHARS = 240
#: "He's" / "He is" (never a story's "He hit it", "He can close it"), then a
#: lowercase word. "She" is left out: on his turns the store has "she" only as
#: someone else ("She's your partner.", "She's probably right.").
_PRONOUN_NARRATION_RE = re.compile(
    r"^(?:[Hh]e(?:['\u2019]s|\s+is)|[Hh]es)\s+(?P<w>[a-z][\w'\u2019-]*)")
#: Arguably fine after "He's": agreement ("He's right" may be a third person's
#: claim) or an identity ("He's a good dog"): someone else, not narration.
_PRONOUN_SPEECH_WORDS = frozenset({
    "right", "wrong", "correct", "probably", "absolutely", "totally", "quite",
    "a", "an", "the", "one", "my", "our", "their", "this", "that", "some", "such", "no"})
#: After "Ryan's", a word that makes it "Ryan is/has" and not his thing.
_CONTRACTION_WORDS = frozenset({
    "back", "here", "there", "right", "wrong", "up", "down", "out", "in", "on", "at", "off",
    "away", "asleep", "awake", "still", "just", "been", "got", "gone", "not", "never",
    "always", "also", "already", "probably", "clearly", "really", "now", "home", "quiet",
    "busy", "done", "finished", "tired", "late", "early", "again"})
_ING_NOUNS = frozenset({
    "morning", "evening", "thing", "something", "nothing", "everything", "meeting",
    "wedding", "ceiling", "building", "painting", "clothing", "ring", "spring", "king",
    "wing", "string", "sibling", "pudding", "setting", "ending", "darling", "outing"})
#: Him again, in the third person, in the same sentence ("Ryan's sentence
#: trailed off, so he's groping for a word").
_HIM_AGAIN_RE = re.compile(r"\b(?:he|he['\u2019]s|his|him|himself)\b", re.IGNORECASE)
#: Address: second person, outside quoted words.
_ADDRESS_RE = re.compile(
    r"\b(?:you|your|yours|yourself|you['\u2019](?:re|ve|ll|d))\b", re.IGNORECASE)
_QUOTED_RE = re.compile(r"\"[^\"]*\"|\u201c[^\u201d]*\u201d")
#: 398's signature, the robot's own "don't" read back ("Ryan's back at the
#: desk and I'm not meant to greet him"): its guard, after this filter, refuses
#: it and retries. Held here it would never see it.
_DIRECTIVE_READ_BACK_RE = re.compile(
    r"\bI(?:['\u2019]m| am)\s+not\s+(?:meant|supposed|allowed)\s+to\b|"
    r"\bnot\s+(?:mine|my place|this thought['\u2019]s)\s+to\b", re.IGNORECASE)
_NARRATION_END_RE = re.compile(r"[.!?]+(?=\s)|\n|\s(?=\[)")
_NARRATION_END_FINAL_RE = re.compile(r"[.!?]+(?=\s|$)|\n|\s(?=\[)")


def listener_name(label: str | None) -> str:
    """BRIEF sixteen: the turn's listener for the filter. A bound name, else
    the household's (`DEFAULT_LISTENER`): a diarizer tag names nobody."""
    label = (label or "").strip()
    if not label or _DIARIZER_TAG_RE.match(label) or not re.match(r"^[A-Za-z][\w'-]*$", label):
        return DEFAULT_LISTENER
    return label


def _sentence_end(s: str, *, final: bool = False) -> int | None:
    """End of the first sentence of `s` (tags stripped), or None while it is
    open. Mid-stream a stop must be followed by space ("back..." is not yet
    "back."); at the stream's end, the end of the text is one too."""
    m = (_NARRATION_END_FINAL_RE if final else _NARRATION_END_RE).search(s)
    return m.end() if m else None


def _listener_start(s: str, listener: str) -> bool:
    """A head whose subject may be the listener: his name, or 515/670's
    listener subjects (`_LISTENER_HEAD_RE`). Read by sentences, not words."""
    return bool(_LISTENER_HEAD_RE.match(s) or re.match(
        r"^(?i:" + re.escape(listener) + r")(?:['\u2019]s)?(?=\s+[A-Za-z])", s))


def narrates(sentence: str, listener: str) -> bool:
    """BRIEF sixteen: is this whole head sentence narration of the listener --
    him in the third person as its subject, not address, not a vocative?"""
    s = sentence.strip()
    bare = _QUOTED_RE.sub("", s)
    if _ADDRESS_RE.search(bare) or _DIRECTIVE_READ_BACK_RE.search(s):
        return False
    m = re.match(r"^(?i:" + re.escape(listener) + r")(?P<poss>['\u2019]s)?\s+"
                 r"(?P<w>[a-z][\w'\u2019-]*)", s)
    if m is not None:
        if not m.group("poss"):
            return True  # "Ryan just sat down": a verb; a vocative never matches
        w = m.group("w").lower()
        if w in _CONTRACTION_WORDS or (w.endswith("ing") and w not in _ING_NOUNS):
            return True  # "Ryan's back", "Ryan's asking"
        return bool(_HIM_AGAIN_RE.search(bare[m.end():]))  # his thing, then him again
    p = _PRONOUN_NARRATION_RE.match(s)
    return p is not None and p.group("w").lower() not in _PRONOUN_SPEECH_WORDS


def filtered_trigger(trigger: str) -> bool:
    """Is this run's reply spoken, and therefore filtered? (515.)"""
    return trigger in SPOKEN_TRIGGERS


def is_reasoning_head(head: str) -> bool:
    """Does this head read as the model planning, not speaking? (515 step 0.)"""
    s = _LEADING_TAGS_RE.sub("", head or "", count=1)
    if not s.strip():
        return False
    return any(rx.search(s) for rx in _REASONING_HEAD)


def _head_state(head: str, listener: str | None = None) -> str:
    """'speech', 'hold' or 'decide' for a head not yet released."""
    s = _LEADING_TAGS_RE.sub("", head, count=1)
    if not s:
        return "hold"
    m = _FIRST_WORD_RE.match(s)
    if m is None:
        if s[0].isalpha():
            return "hold"  # the first word is not complete yet
        if s.startswith("<"):
            return "hold"
        return "speech"  # a quote, a digit, an ellipsis: not a planning head
    first = m.group(1).lower().replace("\u2019", "'")
    if first not in HEAD_STARTERS and not (
            listener and first in (listener.lower(), listener.lower() + "'s")):
        return "speech"
    if s[-1].isalpha():
        return "hold"  # never decide on half a word ("the us" is not "the user")
    if listener and _listener_start(s, listener):
        #: BRIEF sixteen: decided at its first sentence if that narrates him,
        #: else at its second (a plan shows there: none 263's "He's right ...
        #: I should engage"), `NARRATION_DECIDE_CHARS` or the stream's end.
        end = _sentence_end(s)
        if end is None:
            return "decide" if len(s) >= NARRATION_DECIDE_CHARS else "hold"
        if narrates(s[:end], listener) or len(s) >= NARRATION_DECIDE_CHARS:
            return "decide"
        rest = s[end:].lstrip()
        return "decide" if rest and _sentence_end(rest) is not None else "hold"
    words = len(s.split())
    if _OBLIGATION_HEAD_RE.match(s) or _LISTENER_HEAD_RE.match(s):
        return ("decide" if words >= HEAD_DECIDE_WORDS or len(s) >= HEAD_DECIDE_CHARS
                else "hold")
    if (_SENTENCE_END_RE.search(s) or words >= HEAD_DECIDE_WORDS
            or len(s) >= HEAD_DECIDE_CHARS
            or (words >= HEAD_CLAUSE_MIN_WORDS and _CLAUSE_MARK_RE.search(s))):
        return "decide"
    return "hold"


@dataclass
class ThinkFilter:
    """One reply's filter. `feed` returns what may be spoken; `flush` ends it.

    `feed_pieces` is the engine's door: a held head is released as the SAME
    pieces it arrived in, so an ordinary reply's `assistant_delta` frames are
    the deltas one for one (later by the hold, never re-cut).
    """

    #: BRIEF sixteen: the turn's listener by name (`listener_name`); None, the
    #: bare filter, reads no narration.
    listener: str | None = None
    thinking: list[str] = field(default_factory=list)
    forms: list[str] = field(default_factory=list)
    #: Text not yet scanned for a tag (a partial tag at the end of a feed).
    _carry: str = ""
    #: The head under classification, as the pieces it arrived in.
    _head: list[str] = field(default_factory=list)
    _head_done: bool = False
    _in_span: bool = False
    #: Thinking to the end of the reply (an untagged or prefixed head).
    _to_end: bool = False
    _spoken_any: bool = False
    #: BRIEF 676: where this pass's thinking starts in `thinking`.
    _pass_at: int = 0
    #: BRIEF sixteen: a narrating sentence was just dropped.
    _narrated: bool = False

    # -- the public surface ----------------------------------------------

    def feed(self, text: str) -> str:
        return "".join(self.feed_pieces(text))

    def feed_pieces(self, text: str) -> list[str]:
        if not text:
            return []
        return [p for p in self._scan(self._carry + text, final=False) if p]

    def release_head(self) -> list[str]:
        """A request ended: decide a held head on what it has (the next
        request continues from what was SPOKEN, so nothing may stay held
        across the boundary). A partial tag is kept; an open span stays open."""
        out: list[str] = []
        #: A dropped narrating sentence leaves a new head, decided in turn.
        while self._head and not self._head_done and not self._to_end:
            out += self._decide()
        return [p for p in out if p]

    def flush_pieces(self) -> list[str]:
        """End of the reply: release a held head, keep an open span as thinking."""
        out = self._scan(self._carry, final=True) if self._carry else []
        out += self.release_head()
        if self._in_span:
            self._note(FORM_UNCLOSED)
        return [p for p in out if p]

    def flush(self) -> str:
        return "".join(self.flush_pieces())

    def new_pass(self) -> None:
        """BRIEF 670: a pass the engine asked for itself opens a new head: it
        is classified again, as a reply's first is. What was spoken and the
        record stay; a partial tag or an open span of the last request ends
        with it (a request's text does not continue into the next)."""
        self._carry, self._head = "", []
        self._head_done = self._in_span = self._to_end = self._narrated = False
        self._pass_at = len(self.thinking)

    def restart(self) -> None:
        """A new attempt of the same run (398's retry): keep the record only."""
        self._carry, self._head = "", []
        self._head_done = self._in_span = self._to_end = self._spoken_any = False
        self._narrated = False
        self._pass_at = len(self.thinking)

    @property
    def thinking_text(self) -> str:
        return "".join(self.thinking)

    @property
    def pass_thinking(self) -> str:
        """BRIEF 676: the thinking of the current pass only (since `new_pass`)."""
        return "".join(self.thinking[self._pass_at:])

    @property
    def found(self) -> bool:
        return bool(self.forms)

    # -- the machinery ---------------------------------------------------

    def _scan(self, buf: str, *, final: bool) -> list[str]:
        self._carry = ""
        out: list[str] = []
        while buf:
            m = _TAG_RE.search(buf)
            if m is None:
                if not final:
                    tail = buf[-_PARTIAL_MAX:]
                    p = _PARTIAL_RE.search(tail)
                    if p is not None:
                        cut = len(buf) - len(tail) + p.start()
                        self._carry = buf[cut:]
                        buf = buf[:cut]
                out += self._plain(buf)
                break
            before, closing = buf[: m.start()], bool(m.group(1))
            buf = buf[m.end():]
            if self._in_span:
                self.thinking.append(before)
                if closing:
                    self._in_span = False
                continue
            if closing:
                # A `</think>` with no opener: what came before it was thinking,
                # if none of it has been spoken; otherwise only the tag goes.
                self._note(FORM_CLOSE_ONLY)
                if self._to_end or not self._spoken_any:
                    self.thinking.append("".join(self._head) + before)
                    self._head, self._head_done, self._to_end = [], False, False
                else:
                    out += self._plain(before)
                continue
            out += self._plain(before)
            self._note(FORM_TAG_PAIR)
            self._in_span = True
        if self._in_span and final:
            self._note(FORM_UNCLOSED)
        return out

    def _plain(self, text: str) -> list[str]:
        """Text outside any tag span: the head's classification, then speech."""
        if not text:
            return []
        if self._in_span or self._to_end:
            self.thinking.append(text)
            return []
        if self._head_done:
            self._spoken_any = True
            return [text]
        if self._narrated and not self._head:
            #: BRIEF sixteen: the space after a dropped sentence is not spoken.
            text = text.lstrip()
            if not text:
                return []
            self._narrated = False
        self._head.append(text)
        state = _head_state("".join(self._head), self.listener)
        if state == "hold":
            return []
        if state == "speech":
            head, self._head, self._head_done = self._head, [], True
            self._spoken_any = True
            return head
        return self._decide()

    def _decide(self) -> list[str]:
        pieces, self._head, self._head_done = self._head, [], True
        head = "".join(pieces)
        if is_reasoning_head(head):
            s = _LEADING_TAGS_RE.sub("", head, count=1).lower()
            self._note(FORM_PREFIX if re.match(r"(?:thinking|reasoning|thought|internal)", s)
                       else FORM_UNTAGGED)
            self._to_end = True
            self.thinking.append(head)
            return []
        if self.listener:
            lead = _LEADING_TAGS_RE.match(head).end()
            s = head[lead:]
            end = _sentence_end(s, final=True) or len(s)
            if _listener_start(s, self.listener) and narrates(s[:end], self.listener):
                #: BRIEF sixteen: the sentence narrates him: thinking. Its
                #: leading tags stay; what follows is a new head.
                self._note(FORM_NARRATION)
                self.thinking.append(s[:end])
                self._head_done, self._narrated = False, not head[:lead]
                rest = head[:lead] + s[end:].lstrip()
                return self._plain(rest) if rest else []
        self._spoken_any = self._spoken_any or bool(head)
        return pieces

    def _note(self, form: str) -> None:
        if form not in self.forms:
            self.forms.append(form)


__all__ = [
    "CLOSE_TAG", "DEFAULT_LISTENER", "FORM_CLOSE_ONLY", "FORM_NARRATION", "FORM_PREFIX",
    "FORM_TAG_PAIR", "FORM_UNCLOSED", "FORM_UNTAGGED", "HEAD_STARTERS", "OPEN_TAG",
    "SPOKEN_TRIGGERS", "THINKING_EVENT", "THINKING_ROW_MAX_CHARS", "ThinkFilter",
    "filtered_trigger", "is_reasoning_head", "listener_name", "narrates",
]
