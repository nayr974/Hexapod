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
* `</think>` alone: whatever before it is not yet released (the held head)
  was thinking and is discarded; what was released stays spoken (it cannot be
  recalled) and only the tag goes. Once a head is released nothing after it
  is held, so then the discard is empty: DeepSeek's `48273.</think>The
  calibration ...` (task 26) voices "48273." and the answer at every size.
  A pass the engine asked for (`new_pass`) holds a fresh head after speech:
  that head is discarded at the tag (BRIEF close tag).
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

BRIEF suspect (turn 46179, 2026-11-29T21:32:18Z, spoken whole but its first
sentence: "Given the mood and the recall, this is a direct question to me."
and a paragraph of planning before the answer). ONCE A HEAD SENTENCE HAS BEEN
DROPPED, what follows is read as SUSPECT, by paragraph, until speech to him:
a sentence that addresses him (second person, a vocative) is speech and so is
all after it; a sentence that talks about the turn itself (`_TURN_TALK_RE`, a
machinery noun, a plan, a listener-subject narration, his line read back as
"Ryan: ...") is dirty. Before the first address everything through the last
dirty sentence goes; a paragraph with no address and a dirty sentence goes
whole and the reader stays suspect; a clean one is speech and ends it.
A head whose subject is the robot's OWN MACHINERY -- a noun the prompt uses
and he does not (`MACHINERY_NOUNS`, from `prompts/` and the context's block
headers; bench/suspect/his_words.json) -- or its own thinking about his turn
("I'm thinking about what Ryan's question ...") is held to its sentence's end
and dropped as narration is, unless it addresses him. "The search came back
empty" is not one: he says "search", and the report may be owed him.

BRIEF tag (13110's stored text, dropped only when it arrived whole): a reply's
LEADING TAGS are held with its head, so every head rule reads the text after
them at any chunking; split at its "[" the tag was released as speech before
any rule read it. A dropped head takes its tags with it; a released head
releases them first, where they were. An unclosed "[" is held at most 41
characters ("[" and `_TAG_BODY_MAX`), to a newline or to the end, then
released as before.

BRIEF prefix (planning's ruling, 2026-11-30): the voice is a function of the
reply's text, never of how the stream cut it. Every head rule decides at its
DECISION POINT, the first character at which the head stops holding (where a
stream of one-character deltas decides), and reads the head to there only; the
suspect tail and a lone `</think>` likewise. A reply that arrived whole was
read to its end, so 670's tool identifier deep in his answer about its tools
(3498, 19661, 19667, 19728) was dropped whole and spoken split; it is spoken
at every size, and one AT the head ("I should call enrol_face", 7705) is
caught at every size. No hold is lengthened: one-character streams decide
where they did. The property is a test
(`tests/rules/test_a_head_is_decided_on_its_prefix_however_the_reply_splits.py`).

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

#: A tag's body: at most this many characters between "[" and "]", no newline.
_TAG_BODY_MAX = 40
_LEADING_TAGS_RE = re.compile(rf"^(?:\s*\[[^\]\n]{{0,{_TAG_BODY_MAX}}}\])*\s*")
#: BRIEF tag: a leading tag not yet closed ("[", "[EMOTION:thi"): held with
#: the head, so every head rule reads the text after it at any chunking. An
#: unclosed "[" is held at most "[" and `_TAG_BODY_MAX` characters, or to a
#: newline, the stream's or request's end; then it is not a tag, and is
#: released as before.
_OPEN_TAG_RE = re.compile(rf"^\[[^\]\n]{{0,{_TAG_BODY_MAX}}}$")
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

#: BRIEF suspect: the forms on the `reply_thinking` row.
FORM_MACHINERY = "machinery"
FORM_SUSPECT = "suspect"
#: BRIEF suspect (b): the robot's own machinery, as the PROMPT names it and HE
#: does not. Each is a block header or line label of the turn's context or a
#: noun of `prompts/AGENTS.md`/`TOOLS.md`; each is used 0 times in his 7,031
#: voice/web rows on gx10-1 (2026-11-30, `bench/suspect/his_words.json`)
#: except "prompt" (once: "Doesn't it tell you in your prompt ..."; the brief
#: names it). Left out because HE uses them: "search" (16), "the log" (1),
#: "context" (1), "conversation log" (he said it, row 6480).
MACHINERY_NOUNS: tuple[tuple[str, str], ...] = (
    ("room model", "blocks.py ROOM_HEADER '## Room model (live)'; AGENTS.md, TOOLS.md"),
    ("recall", "recall.py '## Recall'; AGENTS.md 'Recall runs for you automatically'"),
    ("mood line", "AGENTS.md 'your mood line'; Self block line 1 'Mood:' (mind/mood.py)"),
    ("the mood", "Self block line 1 'Mood: ...', read as the turn's mood"),
    ("stance", "Self block line 2 'Stance:' (self_block.py)"),
    ("wake", "AGENTS.md 'Arrival wake', 'tagged wake'"),
    ("camera-presence", "AGENTS.md '[camera-presence] <name> just arrived'"),
    ("prompt", "the brief; he has said it once"),
    ("open question", "AGENTS.md '## Curiosity' 'real open questions'; TOOLS.md"),
    ("block", "TOOLS.md 'Room model block'; blocks.py '## Now', '## Self (live)'"),
)
_MACHINERY_NOUN = (
    r"(?:room model|mood line|stance line|open questions?|"
    r"camera[- ]presence(?:\s+wake)?|(?:arrival|presence|tagged)\s+wake|prompt|"
    r"(?:now|self|live|recall|room model)\s+block)")
#: Anywhere in a suspect sentence (quotes removed).
_MACHINERY_ANY_RE = re.compile(
    r"\b" + _MACHINERY_NOUN + r"\b|\bthe\s+(?:recall|mood)\b(?!\s*_?memory)(?!\s+for\b)|"
    r"\b(?:the|a|this|that)\s+wake\b(?!\s+up)|\b(?:the|this|that)\s+block\b|"
    r"^mood\s*:", re.IGNORECASE)
#: As the head's subject: the noun first, after at most an article.
_MACHINERY_HEAD_RE = re.compile(
    r"^(?:(?:the|my|no|your)\s+)?(?:live\s+)?" + _MACHINERY_NOUN + r"\b|"
    r"^the\s+(?:recall|mood)\b(?!\s*_?memory)(?!\s+(?:for|to)\b)|"
    r"^mood\s*:|^recall\s+(?:shows|says|has|is|came)\b|"
    r"^the\s+wake\b(?!\s+up)", re.IGNORECASE)
#: A machinery head's possible first words: held a word or two to see.
_MACHINERY_LEADS: tuple[tuple[str, ...], ...] = (
    ("room", "model"), ("live", "room", "model"), ("mood",), ("stance",), ("recall",),
    ("open", "question"), ("open", "questions"), ("camera-presence",), ("camera", "presence"),
    ("arrival", "wake"), ("presence", "wake"), ("tagged", "wake"), ("prompt",),
    ("now", "block"), ("self", "block"))
#: Its own thinking about his turn ("I'm thinking about what Ryan's question
#: ..." none 77): the subject is the robot's deliberation over what he said.
_OWN_THINKING_RE = (
    r"^I(?:['\u2019]m| am) (?:thinking about|trying to (?:work out|figure out)|"
    r"working out|figuring out|wondering) (?:what|why|how|whether)\b[^.!?\n]{0,12}?"
    r"\b(?:{listener}|he|his|him|the user|just happened)\b")
#: Planning's exemption to (b): HIS question about the robot's own behaviour
#: ("why did you say it twice", gx10-1 13110; "what happened there", "how did
#: you know"). A machinery head answering it is the honest answer he asked for.
_HIS_WHY_RE = re.compile(
    r"\b(?:why|how)\b[^.!?\n]*\b(?:you|your|you['\u2019](?:re|ve|d))\b|"
    r"\bwhat\s+(?:just\s+)?happened\b|\bwhat\s+(?:did|were|was|are)\s+you\b",
    re.IGNORECASE)
#: BRIEF suspect (a): a sentence about THE TURN ITSELF: his question, the
#: reply, "to me", what to say, how to read him.
_TURN_TALK_RE = re.compile(
    r"\b(?:this|his|that|my|your)\s+question\b|"
    r"\b(?:a|the)\s+(?:direct\s+)?question\s+(?:to|for|at)\s+me\b|"
    r"\b(?:question|directed|addressed|aimed|talking|speaking)\b[^.!?\n]{0,30}\bto me\b|"
    r"\b(?:the|my|his|a|this)\s+(?:direct\s+)?(?:reply|response)\b|"
    r"\bwhat to (?:say|reply|answer)\b|\bhow to (?:reply|respond|answer|play)\b|"
    r"\bthe\s+(?:\w+\s+)?answer to\b|"
    r"\b(?:right|safest|best|honest|likeliest)\s+(?:interpretation|reading)\b|"
    r"\bkeep (?:it|this|things|my (?:reply|answer))\s+(?:short|brief|light|playful|warm|"
    r"simple|casual|quick|to one)\b|\bone (?:short )?sentence\b|"
    r"\bno tool (?:needed|call)\b|\bin character\b", re.IGNORECASE)
#: His line read back under his label (692's form, not at the head).
_LABEL_RE = r"^(?i:{listener})\s*:"
_MACHINERY_FIRST = frozenset(w for p in _MACHINERY_LEADS for w in p[:1]) | {"my", "no", "your"}
#: How long a suspect paragraph is held while it is read.
SUSPECT_DECIDE_CHARS = 480
_PARA_RE = re.compile(r"\n[ \t]*\n")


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


def _bare(sentence: str) -> str:
    """A sentence with its tags and quoted words taken out."""
    return _QUOTED_RE.sub(" ", re.sub(r"\[[^\]\n]{0,40}\]", " ", sentence)).strip()


def addresses(sentence: str, listener: str) -> bool:
    """BRIEF suspect: is this sentence said TO him -- second person outside
    quotes, or his name as a vocative ("Ryan, ...", "..., Ryan.")?"""
    bare = _bare(sentence)
    if _ADDRESS_RE.search(bare):
        return True
    return bool(re.search(r"\b(?i:" + re.escape(listener) + r")\b(?!['\u2019])"
                          r"(?=\s*(?:[,!?\u2014\u2013]|\.(?:\s|$)|$))", bare))


def his_why(asked: str | None) -> bool:
    """Planning's exemption: is his turn a question about the robot's own doing?"""
    return bool(asked and _HIS_WHY_RE.search(asked))


def machinery_head(sentence: str, listener: str, asked: str | None = None) -> bool:
    """BRIEF suspect (b): is this head sentence's subject the robot's own
    machinery (`MACHINERY_NOUNS`) or its own thinking about his turn, and
    not said to him? `asked`, his turn's words: a machinery noun answering
    his question about the robot's own doing (`his_why`) is not one; its
    own thinking always is."""
    s = _LEADING_TAGS_RE.sub("", sentence, count=1)
    own = re.compile(_OWN_THINKING_RE.replace("{listener}", re.escape(listener)), re.IGNORECASE)
    if not (own.match(s) or (_MACHINERY_HEAD_RE.match(s) and not his_why(asked))):
        return False
    return not addresses(s, listener)


def _machinery_lead(s: str) -> bool:
    """Could this head, word by word, still become a machinery head?"""
    words = re.findall(r"[a-z][a-z-]*", s.lower())
    if s[-1:].isalpha() and words:
        words = words[:-1]  # the last word is not complete yet
    if words and words[0] in ("the", "my", "no", "your"):
        words = words[1:]
    if not words:
        return True
    return any(tuple(words[:len(p)]) == p[:len(words)] and len(words) <= len(p)
               for p in _MACHINERY_LEADS)


def suspect_dirty(sentence: str, listener: str) -> bool:
    """BRIEF suspect (a): read after a dropped head, does this sentence talk
    about the turn itself, the machinery, or narrate him at its head?"""
    s = _LEADING_TAGS_RE.sub("", sentence, count=1).strip()
    if not s:
        return False
    bare = _bare(s)
    return bool(
        (_listener_start(s, listener) and narrates(s, listener))
        or re.match(_LABEL_RE.replace("{listener}", re.escape(listener)), s)
        or _MACHINERY_ANY_RE.search(bare) or _TURN_TALK_RE.search(bare)
        or machinery_head(s, listener))  # no exemption after a drop


def _open_quote(text: str) -> bool:
    """Is a double quote open at the end of `text`?"""
    return text.count('"') % 2 == 1 or text.count("\u201c") > text.count("\u201d")


def _sentences(para: str, *, final: bool) -> list[int]:
    """The ends of the complete sentences of `para`, in order."""
    ends, at = [], 0
    while at < len(para):
        end = _sentence_end(para[at:], final=final)
        if end is None:
            break
        if _open_quote(para[:at + end]) and at + end < len(para):
            at += end  # inside his quoted words ("Bacon and tomato. That's ..."): read on
            continue
        ends.append(at + end)
        at += end
    if final and (not ends or ends[-1] < len(para)) and para[ends[-1] if ends else 0:].strip():
        ends.append(len(para))
    return ends


def filtered_trigger(trigger: str) -> bool:
    """Is this run's reply spoken, and therefore filtered? (515.)"""
    return trigger in SPOKEN_TRIGGERS


def is_reasoning_head(head: str) -> bool:
    """Does this head read as the model planning, not speaking? (515 step 0.)"""
    s = _LEADING_TAGS_RE.sub("", head or "", count=1)
    if not s.strip():
        return False
    return any(rx.search(s) for rx in _REASONING_HEAD)


def _head_state(head: str, listener: str | None = None, asked: str | None = None) -> str:
    """'speech', 'hold' or 'decide' for a head not yet released."""
    s = _LEADING_TAGS_RE.sub("", head, count=1)
    if not s or _OPEN_TAG_RE.match(s):
        return "hold"  # BRIEF tag: a leading tag is held with its head
    m = _FIRST_WORD_RE.match(s)
    if m is None:
        if s[0].isalpha():
            return "hold"  # the first word is not complete yet
        if s.startswith("<"):
            return "hold"
        return "speech"  # a quote, a digit, an ellipsis: not a planning head
    first = m.group(1).lower().replace("\u2019", "'")
    if listener and machinery_head(s, listener, asked):
        #: BRIEF suspect (b): a machinery head is held to its sentence's end.
        end = _sentence_end(s)
        return "decide" if end is not None or len(s) >= NARRATION_DECIDE_CHARS else "hold"
    if (listener and first not in HEAD_STARTERS and first in _MACHINERY_FIRST
            and _machinery_lead(s)):
        return "hold"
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
    #: BRIEF suspect: his turn's words, as the engine holds them (`Turn.text`
    #: on his voice or web turn), for planning's exemption (`his_why`).
    asked: str | None = None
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
    #: BRIEF suspect: a head sentence was dropped; what follows is read as
    #: suspect, by paragraph, until speech to him (`_suspect_read`).
    _suspect: bool = False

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
            out += self._suspect_read(final=True) if self._suspect else self._decide()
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
        self._suspect = False
        self._pass_at = len(self.thinking)

    def restart(self) -> None:
        """A new attempt of the same run (398's retry): keep the record only."""
        self._carry, self._head = "", []
        self._head_done = self._in_span = self._to_end = self._spoken_any = False
        self._narrated = self._suspect = False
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
                # A `</think>` with no opener: what came before it and was NOT
                # yet released was thinking, and is discarded; what was released
                # stays spoken, and only the tag goes.
                #: BRIEF prefix: what came before it is read first, so a head
                #: past its decision point is spoken as a split stream speaks it.
                #: BRIEF close tag: "not yet released" is the held head
                #: (`not _head_done`), not "nothing spoken yet": a pass the
                #: engine asked for (`new_pass`) holds a fresh head after speech.
                self._note(FORM_CLOSE_ONLY)
                out += self._plain(before)
                if self._to_end or not self._head_done:
                    self.thinking.append("".join(self._head))
                    self._head, self._head_done, self._to_end = [], False, False
                    self._suspect = False  # what follows the tag is the answer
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
        if self._suspect:
            return self._suspect_feed(text)
        if self._narrated and not self._head:
            #: BRIEF sixteen: the space after a dropped sentence is not spoken.
            text = text.lstrip()
            if not text:
                return []
            self._narrated = False
        #: BRIEF prefix: the head is decided at its DECISION POINT, the first
        #: character at which it stops holding, whatever the piece around it
        #: (a live stream of one-character deltas decides there). The rules
        #: read the head to that point only; the piece is kept whole.
        held = "".join(self._head)
        for at in range(1, len(text) + 1):
            state = _head_state(held + text[:at], self.listener, self.asked)
            if state != "hold":
                break
        else:
            self._head.append(text)
            return []
        self._head.append(text)
        if state == "speech":
            head, self._head, self._head_done = self._head, [], True
            self._spoken_any = True
            return head
        return self._decide(len(held) + at)

    def _decide(self, point: int | None = None) -> list[str]:
        """Decide the held head on its text to `point` (its decision point;
        None, all of it: the request or reply ended)."""
        pieces, self._head, self._head_done = self._head, [], True
        whole = "".join(pieces)
        head = whole if point is None else whole[:point]
        if is_reasoning_head(head):
            s = _LEADING_TAGS_RE.sub("", head, count=1).lower()
            self._note(FORM_PREFIX if re.match(r"(?:thinking|reasoning|thought|internal)", s)
                       else FORM_UNTAGGED)
            self._to_end = True
            self.thinking.append(whole)
            return []
        if self.listener:
            lead = _LEADING_TAGS_RE.match(head).end()
            s = head[lead:]
            end = _sentence_end(s, final=True) or len(s)
            narration = _listener_start(s, self.listener) and narrates(s[:end], self.listener)
            if narration or machinery_head(s[:end], self.listener, self.asked):
                #: BRIEF sixteen: the sentence narrates him: thinking. BRIEF
                #: suspect (b): so is one whose subject is its own machinery.
                #: BRIEF tag: its leading tags go with it; what follows is
                #: read as suspect.
                self._note(FORM_NARRATION if narration else FORM_MACHINERY)
                self.thinking.append(head[:lead] + s[:end])
                self._head_done, self._narrated = False, True
                self._suspect = True
                rest = whole[lead + end:].lstrip()
                return self._plain(rest) if rest else []
        self._spoken_any = self._spoken_any or bool(whole)
        return pieces

    def _suspect_feed(self, text: str) -> list[str]:
        """BRIEF prefix: the suspect reading at its decision point too, one
        character at a time until it releases; the rest leaves as it came."""
        out: list[str] = []
        for at, ch in enumerate(text):
            if not self._suspect:
                return out + self._plain(text[at:])
            self._head.append(ch)
            out += self._suspect_read(final=False)
        return out

    def _suspect_read(self, *, final: bool) -> list[str]:
        """BRIEF suspect (a): the held text after a dropped head, read by
        paragraph. Released from the first sentence said to him (what is
        before it through its last dirty sentence goes), or a paragraph with
        nothing dirty; a paragraph with no address and something dirty goes
        whole and the reading goes on. `final`: the request or reply ended."""
        buf = "".join(self._head).lstrip()
        self._head = []
        while buf:
            m = _PARA_RE.search(buf)
            para = buf[:m.start()] if m else buf
            complete = m is not None or final
            ends = _sentences(para, final=complete)
            cut, at = 0, 0
            for end in ends:
                sentence = para[at:end]
                if is_reasoning_head(_LEADING_TAGS_RE.sub("", sentence, count=1)):
                    cut = end  # a plan, even one with "you" in it
                elif addresses(sentence, self.listener or DEFAULT_LISTENER):
                    return self._suspect_release(buf, cut)
                elif suspect_dirty(sentence, self.listener or DEFAULT_LISTENER):
                    cut = end
                at = end
            if not complete and (cut or len(para) < SUSPECT_DECIDE_CHARS):
                #: Held: the paragraph is still arriving. A clean one is
                #: released at `SUSPECT_DECIDE_CHARS`; a dirty one never is.
                self._head = [buf]
                return []
            if not cut:
                return self._suspect_release(buf, 0)
            self._suspect_drop(buf[:m.end()] if m else buf)
            buf = buf[m.end():] if m else ""
        return []

    def _suspect_drop(self, text: str) -> None:
        if text.strip():
            self._note(FORM_SUSPECT)
            self.thinking.append(text)

    def _suspect_release(self, buf: str, cut: int) -> list[str]:
        """Speech to him: the reading ends, and the rest leaves as it came."""
        if cut:
            self._suspect_drop(buf[:cut])
            buf = buf[cut:].lstrip()
        self._suspect, self._head, self._head_done = False, [], True
        self._spoken_any = self._spoken_any or bool(buf)
        return [buf] if buf else []

    def _note(self, form: str) -> None:
        if form not in self.forms:
            self.forms.append(form)


__all__ = [
    "CLOSE_TAG", "DEFAULT_LISTENER", "FORM_CLOSE_ONLY", "FORM_MACHINERY", "FORM_NARRATION",
    "FORM_PREFIX", "FORM_SUSPECT", "FORM_TAG_PAIR", "FORM_UNCLOSED", "FORM_UNTAGGED",
    "HEAD_STARTERS", "MACHINERY_NOUNS", "OPEN_TAG", "SPOKEN_TRIGGERS", "SUSPECT_DECIDE_CHARS",
    "THINKING_EVENT", "THINKING_ROW_MAX_CHARS", "ThinkFilter", "addresses", "filtered_trigger",
    "his_why", "is_reasoning_head", "listener_name", "machinery_head", "narrates", "suspect_dirty",
]
