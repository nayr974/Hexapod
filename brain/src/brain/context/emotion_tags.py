"""The one emotion-tag table the brain owns, and the action-tag strip.

`REWRITE-PLAN.md` 6.1: "Emotion and look tags are parsed once, in the brain,
from the assistant stream ... The tag vocabulary Tier A emits
(`[EMOTION:curious]` and its eleven siblings) must be the one the TTS
instruction table maps, or the tag survives the strip and carries no
direction; **the brain owns that single table**."

So this module is the single place where

1. the closed tag set lives (`EPISODE_TAGS`, eleven names,
   `docs/rules/voice-gateway.md` section 12: "the emotion-tag and mood
   vocabularies are the SAME set"),
2. the action-tag grammar the LLM emits is parsed and **stripped from the
   spoken text** (rules 12, "Action tag grammar": `[LOOK:x]`, `[EMOTION:x]`,
   `[DANCE:x]`, `[FACE_TRACKING:on/off]`, `[STOP]`; the strip moves from the
   Pi to the gateway per plan), and
3. a `(tag, register)` pair becomes the `instruct` string the TTS engine
   takes (`EmotionSpan` stepping, rules 12: the first sentence after a tag is
   `dramatic`, the second `subtle`, then back to the mood baseline).

Why the table is `(tag, register) -> natural language` and not the Fish
bracket wording it replaced: rules 12, discrepancy 12 -- "The `_EMOTION_TAG`
table is Fish-specific wording. Qwen3-TTS ... consumed a natural-language
prompt ... The 11-name closed set carries; the 22 strings do not." Decision 17
puts Qwen3-TTS back in the slot, and its `instruct` field is a
natural-language style direction (`bench/06/adapters/qwen3_tts_fq2.py`,
"`instruct` ... per-line delivery direction").

Provenance of every string below, so the two halves cannot drift:

* **carried** -- the phrasing is `TAG_INSTRUCTIONS` in
  `bench/05/adapters/qwen3_tts.py:242-273`, verbatim, reached through the Fish
  `(tag, register) -> [bracket wording]` map in `docs/rules/voice-gateway.md`
  section 12 (`streaming_tts.py:151-163`). Example: `(happy, dramatic)` ->
  Fish `[super happy]` -> "speak with bright, delighted happiness, energetic
  and warm".
* **derived** -- the Fish wording has no row in `TAG_INSTRUCTIONS`
  (`very excited`, `affectionate`, `sleepy`, `very sleepy`, `intensely
  focused`, `calm`, `confused`, `very confused`). Written here in the same
  voice as the carried rows and marked below. Nothing about them is measured.
"""

from __future__ import annotations

import dataclasses
import re
import threading
from collections.abc import Iterable

from mind.words import HeadLabels, words_for_him

__all__ = [
    "ACTION_TAG_RE",
    "BARE_CUE_WORDS",
    "BRACKET_COUNTS",
    "BRACKET_COUNTS_MAX_KEYS",
    "BRACKET_COUNTS_OTHER",
    "DEFAULT_REGISTER",
    "EPISODE_TAGS",
    "MAX_INSTRUCT_CHARS",
    "MOOD_INTENSITY_FLOOR",
    "REGISTERS",
    "SAY_PREFIX_RE",
    "SPAN_SENTENCES",
    "TAG_INSTRUCTIONS",
    "UNKNOWN_BRACKET_MAX_CHARS",
    "VOCABULARY_PROMPT_LINE",
    "ActionTag",
    "BracketCounts",
    "EmotionSpan",
    "TagMark",
    "instruct_for",
    "parse_delta",
    "parse_marks",
    "parse_reply",
    "parse_tags",
    "spoken_len",
    "strip_tags",
    "strip_unknown_brackets",
]

#: `brain/reachyd/turn/prosody.py:24-27` (`EPISODE_TAGS`) and
#: `robot/src/rrrobot/voice/tts_instructions.py:32-35` (`_TAGS`), verbatim:
#: "the emotion-tag and mood vocabularies are the SAME set ... Keep this set
#: in sync" (rules 12).
EPISODE_TAGS: tuple[str, ...] = (
    "excited",
    "happy",
    "surprised",
    "curious",
    "affectionate",
    "sad",
    "sleepy",
    "thinking",
    "focused",
    "confused",
    "angry",
)

#: `tts_instructions.py:1-5`: the `instructions` key is
#: `emotion:<tag>:<register>`, and there are two registers.
REGISTERS: tuple[str, str] = ("dramatic", "subtle")
DEFAULT_REGISTER = "subtle"

#: `tts_instructions.py:37-43`: "1st sentence after the tag `dramatic`, 2nd
#: `subtle`, then back to mood baseline".
SPAN_SENTENCES = 2

#: `tts_instructions.py:46-51`: the mood baseline is `emotion:<tag>:subtle`
#: only when mood intensity is at or above this; below it the field is empty
#: and the engine's own voice is used.
MOOD_INTENSITY_FLOOR = 0.35

#: `bench/05/adapters/qwen3_tts.py:217` (`MAX_INSTRUCTIONS`), carried.
MAX_INSTRUCT_CHARS = 500

#: The one table. `(tag, register) -> instruct`.
TAG_INSTRUCTIONS: dict[tuple[str, str], str] = {
    # carried: Fish [very excited] / [excited] -> TAG_INSTRUCTIONS["excited"]
    ("excited", "dramatic"): "excited, energetic, near breathless",  # derived
    ("excited", "subtle"): "excited, energetic",
    # carried: [super happy] / [happy]
    ("happy", "dramatic"): "speak with bright, delighted happiness, energetic and warm",
    ("happy", "subtle"): "speak happily, warm and bright",
    # carried: [shocked] / [surprised]
    ("surprised", "dramatic"): "sound shocked and startled, urgent",
    ("surprised", "subtle"): "sound surprised",
    # carried: [very curious] / [curious] (one phrasing for both in the table)
    ("curious", "dramatic"): "sound curious and inquisitive",
    ("curious", "subtle"): "sound curious and inquisitive",
    # carried: [very affectionate]; derived: [affectionate]
    ("affectionate", "dramatic"): "speak warmly and affectionately, gentle and close",
    ("affectionate", "subtle"): "speak warmly, gentle and close",  # derived
    # carried: [very sad] / [sad]
    ("sad", "dramatic"): "speak with deep sadness, heavy and quiet",
    ("sad", "subtle"): "speak sadly, subdued",
    # derived: [very sleepy] / [sleepy] have no row in the table
    ("sleepy", "dramatic"): "speak very sleepily, slow and drowsy",  # derived
    ("sleepy", "subtle"): "speak sleepily, slow and soft",  # derived
    # carried: [thoughtful] for both registers, as Fish had it
    ("thinking", "dramatic"): "speak thoughtfully, considered and unhurried",
    ("thinking", "subtle"): "speak thoughtfully, considered and unhurried",
    # derived: [intensely focused] / [calm]
    ("focused", "dramatic"): "speak with intense focus, deliberate and precise",  # derived
    ("focused", "subtle"): "speak calmly, steady and even",  # derived
    # derived: [very confused] / [confused]
    ("confused", "dramatic"): "sound very confused, hesitant and uncertain",  # derived
    ("confused", "subtle"): "sound confused, uncertain",  # derived
    # carried: [very angry] / [angry]
    ("angry", "dramatic"): "speak with sharp anger, hard and clipped",
    ("angry", "subtle"): "speak angrily, firm and clipped",
}

#: `robot/src/rrrobot/audio_segments.py:28-40`, verbatim: the strip regex is
#: exhaustive, and anything else in brackets is passthrough text (rules 12,
#: "Open bracketed-cue channel").
ACTION_TAG_RE = re.compile(
    r"\[(LOOK|EMOTION|DANCE|FACE_TRACKING):(\w+)\]|\[(STOP)\]"
)

#: The bare cues the carried prompts emit, and the whole closed set of them.
#:
#: Task 09 Part C's smoke (`bench/09/partC/smoke.txt`, finding 1) caught Tier
#: A on task 08's prompt opening a reply with a bare `[thinking]` -- not
#: `[EMOTION:thinking]`, which `ACTION_TAG_RE` strips -- and the words were
#: SPOKEN ALOUD by the TTS engine. `docs/rules/voice-gateway.md` section 12
#: names this the "open bracketed-cue channel" and says the new gateway "must
#: either close or specify" it. This closes it for the vocabulary the prompt
#: actually has, and only for that:
#:
#: * the eleven `EPISODE_TAGS` bare, i.e. an `[EMOTION:x]` that lost its
#:   label -- `prompts/AGENTS.md` calls those eleven "the COMPLETE AND ONLY
#:   valid set", so a bare one is a malformed emotion tag and nothing else;
#: * the five action labels bare, i.e. an action tag that lost its parameter.
#:
#: These keep their own branch (and their `stripped_cues` ledger row, which
#: `RunEngine` writes from `parse_reply`'s cue list). **BRIEF 400 closed the
#: rest of the channel**: `AGENTS.md` "Voice delivery" used to make every
#: other bracketed word a free-form voice cue that passed through to the TTS,
#: and on the Gemma 4 engine's first night (2026-11-08) 13 of 23 replies
#: opened with a spoken `[whisper]`. Every other bracket is now the
#: `unknown` branch of `_STRIP_RE` below: stripped, counted on
#: `/health.voice.unknown_tags`, and written to no ledger.
BARE_CUE_WORDS: tuple[str, ...] = (
    *EPISODE_TAGS,
    "look",
    "emotion",
    "dance",
    "face_tracking",
    "stop",
)

#: `prompts/AGENTS.md`, "How a wake turn works": a wake turn answers with
#: `SAY: <the words to speak>` and "only what follows `SAY:` reaches the
#: speaker"; the old Pi consumed the prefix. The smoke saw a literal `SAY: `
#: reach TTS. Anchored at the head, so an ordinary "I'll say: this"
#: mid-sentence is untouched.
#:
#: CASE-INSENSITIVE since 2026-09-06 (task 13 Part C ruling 4), which is a
#: deliberate change and is recorded as one in `docs/rules/brain-core.md`
#: section 4. It was uppercase-only, and the head-hold classifier that decides
#: whether the same cue is HELD folds case (`turn/gates.py:936-948`), so the
#: two disagreed: a lowercase `say:` was held as a possible decline and then
#: spoken verbatim. RRRobot had one behaviour --
#: `_LEADING_SAY_RE = re.compile(r"(?i)^say[ \t]*:[ \t]*")`,
#: `brain/reachyd/turn/engine.py:119` -- and this restores it. The old
#: argument for the asymmetry was that "a false positive eats a word"; the
#: anchor is what bounds that, and a reply that opens with the literal
#: characters "say:" is the cue, not a sentence.
#:
#: It is the only head-anchored cue this file strips. The other case rule in
#: the file is `_STRIP_RE`'s: the bare-cue branch already folds case
#: (`(?i:...)`), and the `[LOOK:...]`/`[STOP]` ACTION grammar stays
#: case-sensitive as carried -- those are executed, not spoken, and are
#: unchanged by this.
SAY_PREFIX_RE = re.compile(r"^[ \t\r\n]*(SAY[ \t]*:)[ \t]*", re.IGNORECASE)

#: BRIEF 400: the longest bracket CONTENT the unknown strip matches. The
#: bracket with its two ends is then 48 characters, which is
#: `gateway_voice.tts.OPEN_TAG_MAX_CHARS`: everything this strip can match is
#: also something the delta carry holds whole until its `]` arrives, so a
#: split `[whi` + `sper]` reaches the parser in one piece. Past this it is
#: prose (`test_400_...::test_nothing_the_strip_matches_outlives_the_carry_bound`).
UNKNOWN_BRACKET_MAX_CHARS = 46

#: BRIEF 400 (3): the one line of `prompts/AGENTS.md` that states the
#: vocabulary, here so the test can hold the prompt to it verbatim. It
#: REPLACES the "Voice delivery" line, which invited `[whisper]`.
#: BRIEF 718: the two the body ACTS on. `[FACE_TRACKING:x]` and `[STOP]` were
#: named here and send no frame (`body/emotion.py`: "It sends no frame for
#: `[DANCE:x]`, `[STOP]` or `[FACE_TRACKING:x]`"); the parser still strips them.
VOCABULARY_PROMPT_LINE = (
    "**Nothing else goes in brackets.** `[EMOTION:x]` and `[LOOK:x]` "
    "are the only tags there are. Never "
    "write a stage direction or a voice cue in square brackets: the driver "
    "deletes anything else in brackets before it is spoken, so say it in "
    "words or leave it out.")

#: `ACTION_TAG_RE` with the bare cues appended, in one pass, so a cue and a
#: tag in the same chunk are removed in the order they appear.
#:
#: BRIEF 400: and then ANY OTHER bracket that opens on a letter and holds no
#: bracket or line break -- `[whisper]`, `[long pause]`, `[inner-voice]`,
#: `[WORD:arg]` that is not one of the four labels' `\w+` shape -- as the
#: `unknown` branch, LAST, so every tag and every bare cue still matches
#: exactly as before. A known label with an unknown ARGUMENT
#: (`[EMOTION:wistful]`) matches the label branch, is lifted as a tag and is
#: the body's to drop, as it always was.
#:
#: THE ACTION ALTERNATIVES COME FIRST and are unchanged, so the tag half
#: behaves exactly as it did: `[STOP]` is the action tag, and only a
#: lower- or mixed-case `[stop]` -- which the carried regex never matched and
#: which no robot ever executed -- falls through to the cue branch. The cue
#: branch carries a SCOPED case-insensitive flag (`[Thinking]` is the same
#: mistake as `[thinking]`) while the action grammar stays case-sensitive as
#: carried.
_STRIP_RE = re.compile(
    r"\[(?P<label>LOOK|EMOTION|DANCE|FACE_TRACKING):(?P<param>\w+)\]"
    r"|\[(?P<stop>STOP)\]"
    r"|(?P<cue>(?i:\[(?:" + "|".join(BARE_CUE_WORDS) + r")\]))"
    r"|\[(?P<unknown>[A-Za-z][^\[\]\n]{0," + str(UNKNOWN_BRACKET_MAX_CHARS - 1) + r"})\]"
)

#: The whitespace a removed tag leaves behind. `parse_reply` has collapsed runs
#: of blanks since it was written ("a tag between two words leaves `a  b`"); it
#: is a named constant now because `parse_marks` has to collapse the SAME way
#: on a prefix, or the spoken offset it reports would not be an offset into the
#: text `parse_reply` returns.
_BLANK_RUN_RE = re.compile(r"[ \t]{2,}")

#: Sentence step for `EmotionSpan`: `tts_instructions.py:62-87`, "steps on
#: `[.!?](?=\s|$)` -- exactly where cortex cuts its frames".
_SENTENCE_END_RE = re.compile(r"[.!?](?=\s|$)")


@dataclasses.dataclass(frozen=True)
class ActionTag:
    """One `[LABEL:param]` the LLM emitted, stripped out of the speech."""

    label: str
    param: str = ""

    @property
    def is_emotion(self) -> bool:
        return self.label == "EMOTION"


@dataclasses.dataclass(frozen=True)
class TagMark:
    """One `[LABEL:param]` **and where in the spoken text it stood.**

    Task 44. `ActionTag` says WHAT the model asked for; this says WHEN, on the
    only axis the audio can be anchored to. `spoken_offset` is the number of
    characters of `parse_reply`'s own output that precede the tag -- exactly
    the boundary between the spoken characters before it and the spoken
    characters after it, which is what `docs/rules/body-audio.md` section 22
    means by "the tag becomes a positioned segment".

    A tag buys no audio, so its offset is a POINT and not a span: two tags
    with nothing spoken between them share one offset, which is right.
    """

    label: str
    param: str
    spoken_offset: int

    @property
    def is_emotion(self) -> bool:
        return self.label == "EMOTION"


def _bracket_key(inner: str) -> str:
    """`[Long  Pause]` -> `long pause`: the token a count is kept under."""
    return " ".join(inner.split()).lower()


def _scan(
    text: str, head: bool, labels: HeadLabels | None = None,
) -> tuple[list[str], list[ActionTag], list[str], list[int], list[str]]:
    """The ONE walk over a chunk of reply text, shared by both readers.

    Returns `(speech chunks, tags, cues, tag_at, brackets)`. `brackets` is
    every bracket removed that was NOT a tag -- a bare cue or an unknown one
    (brief 400) -- as its lowercased token, in order; `cues` is unchanged
    (the `SAY:` prefix and the bare cues, what the ledger row records). `tag_at[i]` is how many
    entries of the speech-chunk list precede tag *i* -- an INDEX, deliberately,
    and not the spoken offset itself: the offset costs a join and a collapse
    per tag and `parse_reply` is on the speech path of every delta, so only
    `parse_marks` pays for it.
    """
    cues: list[str] = []
    #: BRIEF 788: the cue goes through the one owner of the words that reach
    #: him -- at the head when `head`, and after every line break wherever it
    #: stands (`[spoke first, unprompted]\n\nSAY: ...` was spoken, turn 52192).
    #: BRIEF 792: and, given `labels` (the reply's head), the history's own
    #: labels there (`history.head_labels`, its one owner of the set).
    text = words_for_him(text or "", head=head, keep_tags=True, cues=cues,
                         head_labels=labels)
    tags: list[ActionTag] = []
    out: list[str] = []
    tag_at: list[int] = []
    brackets: list[str] = []
    pos = 0
    for match in _STRIP_RE.finditer(text):
        out.append(text[pos : match.start()])
        pos = match.end()
        if match.group("unknown") is not None:
            brackets.append(_bracket_key(match.group("unknown")))
        elif match.group("cue"):
            cues.append(match.group("cue"))
            brackets.append(_bracket_key(match.group("cue")[1:-1]))
        elif match.group("stop"):
            tag_at.append(len(out))
            tags.append(ActionTag("STOP"))
        else:
            tag_at.append(len(out))
            tags.append(ActionTag(match.group("label"), match.group("param")))
    out.append(text[pos:])
    return out, tags, cues, tag_at, brackets


def parse_marks(text: str, *, head: bool = False,
                labels: HeadLabels | None = None) -> list[TagMark]:
    """Every action tag in `text`, **with its offset into the spoken text.**

    Task 44, and the brain half of `docs/rules/body-audio.md` section 22. The
    old app recorded a character-offset mark per tag and fired it when playback
    reached that offset (`RRRobot/robot/src/rrrobot/audio_subprocess.py:669-713`);
    this is the mark. `brain/body/emotion.py` takes the offset from here and
    `gateway_voice/session.py` turns it into samples at the clause boundary.

    The offset is measured on `parse_reply`'s OWN output -- same strip, same
    blank-run collapse -- so it is an index into the text the cutter is fed and
    not into the model's raw text, in which a tag is 18 characters of nothing.

    Cost: one join and one collapse per tag, over the prefix. The caller holds
    at most `MAX_RUN_CHARS` of text and the most any real reply has carried is
    five tags (`brain/body/emotion.py`'s measurement), so this is bounded by
    construction; `parse_reply` is unchanged and pays none of it.
    """
    out, tags, _cues, tag_at, _brackets = _scan(text or "", head, labels)
    return [
        TagMark(tag.label, tag.param, len(_collapse("".join(out[:index]))))
        for tag, index in zip(tags, tag_at, strict=True)
    ]


def _collapse(text: str) -> str:
    """A tag between two words leaves `a  b`; keep one blank, keep the ends."""
    return _BLANK_RUN_RE.sub(" ", text)


def parse_reply(text: str, *, head: bool = False, labels: HeadLabels | None = None,
                ) -> tuple[str, list[ActionTag], list[str]]:
    """One chunk of reply text as `(speech, action tags, stripped cues)`.

    Two channels are removed, in this order:

    1. **The `SAY:` prefix**, and only at the head of the reply (`head=True`,
       which the caller sets for the first delta of a run and for a whole
       reply). `prompts/AGENTS.md` "How a wake turn works": a tagged wake turn
       answers with `SAY: <words>` on its own line and "only what follows
       `SAY:` reaches the speaker". Mid-sentence it is ordinary text -- "I'll
       say: nothing" must not lose its verb -- so it is anchored.
    2. **Bare cues**: `[thinking]` and the rest of `BARE_CUE_WORDS`, which
       are also reported in the cue list (the ledger's `stripped_cues` row).
    3. **Every other bracket** (brief 400): `[whisper]`, `[laughing]`,
       `[long pause]`, any `[word]` or `[WORD:arg]` that is not a tag. It used
       to pass through as a free-form voice cue; it is removed and is in no
       list this returns (`parse_delta` reports it, for the count).

    and the action tags of `ACTION_TAG_RE` are parsed out as before
    (`audio_segments.py:69-81`, "The tags will be executed and stripped before
    your words are spoken aloud"). Whitespace left by a removed tag is
    collapsed, but the leading and trailing spaces of the chunk are preserved,
    because the caller is reassembling a token stream and a lost space joins
    two words.

    A cue is **stripped and recorded, never executed**. A bare `[thinking]`
    does not arm an `EmotionSpan`: rules 12 is explicit that a tag outside the
    grammar "carries no direction", and inventing one here would make the
    brain's one table two. The record is what closes the loop -- the real fix
    is in the prompt that emitted it (task 09 Part C follow-ups).
    """
    out, tags, cues, _, _brackets = _scan(text, head, labels)
    # A tag between two words leaves "a  b"; a tag on its own line leaves the
    # newlines. Collapse runs of blanks but keep one, and keep the ends.
    return _collapse("".join(out)), tags, cues


def parse_delta(
    text: str, *, head: bool = False, labels: HeadLabels | None = None,
) -> tuple[str, list[ActionTag], list[str]]:
    """BRIEF 400: `(speech, action tags, stripped brackets)` for the speech path.

    `parse_reply` with the bracket tokens that were removed and were not tags
    -- the bare cues and every unknown bracket, lowercased, without their
    brackets (`[Whisper]` -> `whisper`) -- in place of the cue list, so the
    voice session can count them (`BRACKET_COUNTS`) on the one path that
    strips them from what Ryan hears. Same scan, same collapse.
    """
    out, tags, _cues, _, brackets = _scan(text, head, labels)
    return _collapse("".join(out)), tags, brackets


def strip_unknown_brackets(text: str) -> str:
    """BRIEF 400: `text` without its non-tag brackets, its TAGS KEPT.

    For the model's history line (`context/history.py:SessionHistory._entry`),
    which carries the reply as written -- `[EMOTION:x]` and `[LOOK:x]`
    included, because the model learns its tag habit from its own lines -- and
    must not carry the `[whisper]` it would then learn just as well. The
    `turns` row is not edited; this is a rendering of it.
    """
    def keep(match: re.Match[str]) -> str:
        if match.group("unknown") is not None or match.group("cue"):
            return ""
        return match.group(0)

    return _collapse(_STRIP_RE.sub(keep, text or ""))


#: BRIEF 400: at most this many distinct tokens are counted by name; the rest
#: fold into `BRACKET_COUNTS_OTHER`, so a model that invents a new bracket per
#: reply cannot grow `/health` without bound.
BRACKET_COUNTS_MAX_KEYS = 64
BRACKET_COUNTS_OTHER = "(other)"


class BracketCounts:
    """BRIEF 400: `/health.voice.unknown_tags` and `/health.voice.unknown_args`.

    `unknown_tags`: every non-tag bracket the speech path removed, by its
    lowercased token (`whisper: 7`), bare cues included. `unknown_args`: every
    `[EMOTION:x]` whose `x` is not one of `EPISODE_TAGS`, by `x` lowercased --
    lifted as a tag and left to `body/emotion.py` and the body, not stripped
    here. Process lifetime like every other `/health.voice` counter; nothing
    goes to the ledger; never raises; locked because the voice sockets and the
    `/health` reader are on different threads.
    """

    __slots__ = ("_args", "_lock", "_tags")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tags: dict[str, int] = {}
        self._args: dict[str, int] = {}

    @staticmethod
    def _bump(table: dict[str, int], key: str) -> None:
        if key not in table and len(table) >= BRACKET_COUNTS_MAX_KEYS:
            key = BRACKET_COUNTS_OTHER
        table[key] = table.get(key, 0) + 1

    def note(self, brackets: Iterable[str], tags: Iterable[ActionTag]) -> None:
        try:
            with self._lock:
                for token in brackets:
                    self._bump(self._tags, str(token))
                for tag in tags:
                    if tag.is_emotion:
                        value = str(tag.param or "").strip().lower()
                        if value and value not in EPISODE_TAGS:
                            self._bump(self._args, value)
        except Exception:  # noqa: BLE001 -- a counter never costs a reply
            pass

    def snapshot(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {"unknown_tags": dict(self._tags), "unknown_args": dict(self._args)}

    def clear(self) -> None:
        with self._lock:
            self._tags.clear()
            self._args.clear()


BRACKET_COUNTS = BracketCounts()


def parse_tags(text: str, *, head: bool = False) -> tuple[str, list[ActionTag]]:
    """`parse_reply` without the cue list, for the speech path."""
    speech, tags, _ = parse_reply(text, head=head)
    return speech, tags


def strip_tags(text: str, *, head: bool = False) -> str:
    """`parse_tags(text)[0]`, for callers that only want the speech."""
    return parse_reply(text, head=head)[0]


def spoken_len(text: str, *, head: bool = False) -> int:
    """How many characters of `text` the speaker will actually SAY.

    Results 29: the opening-clause floor was measured on raw model text and
    spent on stripped text. Run `r9823dacd9764` cut a head the turn engine
    counted at 78 characters and the speaker received 15 of -- 63 were tags
    and whitespace, 18 of them a single `[EMOTION:thinking]`. Tags buy no
    audio, so a floor that counts them buys none either, and the two cutters
    that decide an opening (`turn.pacing.cut_at_first_clause` and the voice
    session's `ClauseCutter`) both measure their candidate head with this.

    It is `strip_tags` plus the whitespace strip `ClauseCutter._cut` performs
    when it emits a clause (`self.buffer[: index + 1].strip()`), because the
    run of whitespace at a cut point is a cut point and not speech. `head` is
    the reply's head, which is what a FIRST boundary always is: the anchored
    `SAY:` prefix is not spoken either.
    """
    return len(strip_tags(text, head=head).strip())


def instruct_for(tag: str | None, register: str = DEFAULT_REGISTER) -> str | None:
    """The `instruct` string for one `(tag, register)`, or None.

    None means "send no `instruct`", which is the engine's own voice --
    `tts_instructions.py:46-51`, "Empty (-> cortex omits the field -> today's
    voice)". An unknown tag is None rather than an error: rules 12 records
    that an out-of-set tag "survives the strip and carries no direction", and
    the brain must not invent one.
    """
    if not tag:
        return None
    key = (tag.strip().lower(), register if register in REGISTERS else DEFAULT_REGISTER)
    value = TAG_INSTRUCTIONS.get(key)
    return None if value is None else value[:MAX_INSTRUCT_CHARS]


class EmotionSpan:
    """The register that a `[EMOTION:x]` tag holds over the next sentences.

    `tts_instructions.py:37-43`, carried: the first sentence after the tag is
    `dramatic`, the second `subtle`, and then the span expires back to the
    mood baseline. Stepping is per sentence, "so the style is stable WITHIN a
    sentence and only changes right after `. ! ?`".
    """

    __slots__ = ("tag", "sentences", "mood_tag", "mood_intensity")

    def __init__(self, *, mood_tag: str | None = None, mood_intensity: float = 0.0) -> None:
        self.tag: str | None = None
        self.sentences = 0
        self.mood_tag = mood_tag
        self.mood_intensity = float(mood_intensity)

    def arm(self, tag: str) -> None:
        """A `[EMOTION:tag]` was seen; the span restarts at `dramatic`."""
        if tag and tag.strip().lower() in EPISODE_TAGS:
            self.tag = tag.strip().lower()
            self.sentences = 0

    def instruct(self) -> str | None:
        """The `instruct` for the sentence about to be spoken."""
        if self.tag is not None and self.sentences < SPAN_SENTENCES:
            register = REGISTERS[0] if self.sentences == 0 else REGISTERS[1]
            return instruct_for(self.tag, register)
        return self.baseline()

    def baseline(self) -> str | None:
        """The mood baseline: `subtle`, and only above the intensity floor."""
        if self.mood_tag and self.mood_intensity >= MOOD_INTENSITY_FLOOR:
            return instruct_for(self.mood_tag, DEFAULT_REGISTER)
        return None

    def advance(self, spoken: str) -> None:
        """Step the span by however many sentences `spoken` completed."""
        if self.tag is None:
            return
        steps = len(_SENTENCE_END_RE.findall(spoken or ""))
        if steps <= 0:
            return
        self.sentences += steps
        if self.sentences >= SPAN_SENTENCES:
            self.tag = None
            self.sentences = 0

    def set_mood(self, tag: str | None, intensity: float) -> None:
        self.mood_tag = tag
        self.mood_intensity = float(intensity)
