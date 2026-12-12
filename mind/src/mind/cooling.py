"""TASK 310: a topic he does not answer cools off -- and what makes two wants
one topic in the first place.

Ryan, 2026-10-29 23:41Z (decision 119): *"can we reduce pressure when a topic
is raised but not responded to? it's fine to bubble back up later if it decides
it's still interested in it, but if I don't respond to it I probably don't care
about that topic very much."*

**WHY THE KEY IS A TOKEN HASH AND NOT A SLUG, WHICH IS WHAT THE BRIEF ASKED
FOR FIRST.** Brief 310's steps 2 and 4 keyed the cooling on `slug(subject)`, on
the premise that the repetition Ryan hears is one topic in two PHRASINGS.
Results 309 (gx10-1, 7e2cef0f) measured it and the premise is wrong in a way
that would have made a subject key inert: `loom.agenda_items` sets
`subject=key`, so the stored subject of every repeating item is the curiosity's
STORE KEY (`curiosity.loom-1a181bd2ecf`), already an opaque minted id.  Two
phrasings cannot collide even in principle, and neither can two arms whose text
is identical.  So the key here is 309's option 5: a hash of the REFERENT TOKENS
of the curiosity's own `question`, which is the one string that says what the
topic is.  22 of 23 raises in 309's 48 h window were two topics under eleven
idents; this is what makes them two keys.

**WHERE THE TOKENISER CAME FROM, AND WHY IT MOVED HERE.** `tokens` and `STOP`
were `brain/mind_loop/deliver.py`'s, written for the spool's anti-double-action
dedup (`ivp:235-244`), and results 309 section 5 names them as the thing to
reuse rather than re-spell.  `mind/` cannot import `brain/`, so a reader here
would have had to copy them -- and two tokenisers over one corpus is how a
dedup silently stops matching.  They live here now and `deliver` imports them;
there is still exactly one `STOP` list and one `tokens` in the tree.

**THE TABLE IS ONE OWNER WITH TWO READERS.** `agenda.due` and
`agenda.to_candidate` both scale an item's value by `factor()`, and neither
holds a second copy of the arithmetic -- the fault the agenda's own header
warns about ("two mechanisms for one rule").  The state lives in the agenda's
`state` row beside `items` and `raised`, because the cooling is a fact about
the same wants and a second `state` row would be a second thing to sweep.

**AN OBLIGATION IS NEVER COOLED, and that is a ruling and not an omission**
(brief 310 step 6 asks for it either way).  A must-by is a promise: design 3.5
prices it at 30 "to clear any availability short of a hard gate" and
`agenda.due` already exempts it from the same-day rule for the same reason.
Cooling a promise because he did not answer it the first time is the one case
where "he probably does not care" is not a safe reading -- he may not have
heard it.  `agenda.cooling_factor` returns 1.0 for an obligation and
`note_raise` records no pending check for one, so an obligation never enters
this table at all.
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from . import robot_name
from .common import DEFAULT_TZ, append_ledger, as_float, as_int, epoch, local_date

log = logging.getLogger(__name__)

WRITER = "mind.cooling"
#: The agenda's own ledger source, because these rows are about agenda items
#: and a census of one want's life reads one series. Spelled through
#: `agenda.LEDGER_SOURCE` at the call sites; this module writes its rows
#: through `log_cooling` below with the source handed in, so it does not import
#: the agenda (which imports it).
LEDGER_SOURCE = "social"

# ------------------------------------------------------------- the topic key

#: `ivp:235`, moved from `brain/mind_loop/deliver.py` VERBATIM. Not re-chosen
#: here: it is the live list the spool's dedup has always used, and changing it
#: in the same commit that moved it would make a later bisect ambiguous.
STOP = {
    "the", "and", "for", "that", "this", "with", "you", "your", "him", "her", "they",
    "are", "was", "has", "have", "but", "not", "his", "she", "about", "just", "now",
}

_WORD = re.compile(r"[a-z0-9']+")


def tokens(text: str) -> set[str]:
    """`ivp:235`: three characters or more, stop words out."""
    return {
        w
        for w in _WORD.findall((text or "").lower())
        if len(w) >= 3 and w not in STOP
    }


#: The hash's length, the same 16 hex characters `candidates.REF_CHARS` uses
#: for `agenda_ref`, so the two opaque ids on a `social` row read as the same
#: kind of thing and neither is mistaken for the other's.
KEY_CHARS = 16


def topic_key(text: str) -> str:
    """One topic's identity: the sha256 of its referent tokens, sorted.

    SORTED, so word order is not part of the identity -- "the dozing and waking
    cycle" and "waking and dozing, that cycle" are one topic and 309's two
    sibling arms differ by exactly that kind of re-ordering.

    `""` WHEN THERE ARE NO TOKENS, and the callers read that as "this want has
    no topic identity" rather than as a key.  An item whose text is punctuation
    or stop words would otherwise share one key with every other such item, and
    cooling one would cool them all.
    """
    words = tokens(text)
    if not words:
        return ""
    return hashlib.sha256(" ".join(sorted(words)).encode("utf-8")).hexdigest()[:KEY_CHARS]


def containment(a: set[str], b: set[str]) -> float:
    """|a & b| / |smaller|. `curiosity.containment`'s rule, and its reason: a
    short realization fully inside a longer one is a duplicate of it, and
    Jaccard would score that pair low for the length difference alone.

    Re-spelled here rather than imported from `mind/curiosity.py` because that
    module imports `residents`, which `loom` -- this function's one caller --
    already imports; the import is legal but the cycle it opens is not worth a
    four-line function.  Held equal to curiosity's by
    `test_310_a_topic_he_does_not_answer_cools_off.py`.
    """
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


#: **RESULTS 309 OPTION 1's THRESHOLD, A STARTING VALUE.** 0.6 containment of
#: referent tokens: three fifths of the shorter realization's content words are
#: in the longer one.  Chosen and not measured, like every other section 7
#: starting value, and the number to move first if the arm cap fills with
#: near-duplicates again or a genuinely new thought is refused.  What it is
#: sized against: 309 section 3's two sibling arms, armed 15 and 30 minutes
#: apart from one evening's material, "say the same thing in different words".
NEAR_DUPLICATE = 0.6
#: `loom.apply`'s refusal reason for one. A ledger vocabulary word, not prose.
WHY_NEAR_DUPLICATE = "near duplicate"


def near_duplicate(text: str, others: Mapping[str, str],
                   *, threshold: float = NEAR_DUPLICATE) -> tuple[str, float] | None:
    """The live arm this realization duplicates, and by how much. `None` if new.

    `others` is `{key: question}` -- the faculty's own live arms, which is the
    population 309 found the duplicates inside (four runs in an hour over one
    evening's material).  The HIGHEST-scoring match is returned, not the first,
    so the row names the arm a reader would name.
    """
    mine = tokens(text)
    if not mine:
        return None
    best: tuple[str, float] | None = None
    for key, question in (others or {}).items():
        score = containment(mine, tokens(str(question or "")))
        if score < threshold:
            continue
        if best is None or score > best[1]:
            best = (str(key), score)
    return best


# ---------------------------------------------------------------- the cooling

#: The multiplier floor. A want cooled twice is worth a quarter of what it was
#: and no less: design 3.5's cooling is "it probably does not matter much", not
#: "it is gone", and a floor of 0 would make the want unreachable for ever
#: through the one path (its value) that could ever bring it back.
FLOOR = 0.25
#: Halved per unanswered raise, which is Ryan's own word for it.
STEP = 0.5
#: **THE RECOVERY IS MULTIPLICATIVE, THE MIRROR OF THE COOLING**: the stored
#: factor DOUBLES every half-life until it reaches 1.0, so one unanswered raise
#: is fully forgiven after a day and two after two.  The alternative shape --
#: decaying the DEFICIT back toward 1.0 with the same half-life -- leaves 0.875
#: after two days from a single cool, which is neither "decayed back to full
#: over about a day" nor within brief 310 step 6's 5 %.  Symmetry is also what
#: makes it legible: the robot forgets a snub at exactly the rate it took it.
HALFLIFE_S = 86400.0

STATE_KEY = "cooling"
PENDING_KEY = "cooling_pending"
#: Pending checks are bounded like every other list in this family. One per
#: raise with words, each settled within a `collect` of its window's close, so
#: 64 is a ceiling on a wiring fault rather than a cut on the real traffic
#: (309 measured 23 raises in 48 h).
PENDING_CAP = 64

#: The window a reply has to arrive in. `residents.OUTCOME_HORIZON_S`'s 180 s,
#: the voiced-curiosity horizon already in the tree -- RE-SPELLED and not
#: imported, because `mind/residents.py` is a 1,600-line module that imports
#: half of `mind/` and this one is read by `agenda`, which it imports.  Held
#: equal to it by this task's test, the bargain `brain/row_keys.py` and
#: `perception/row_keys.py` strike.
#:
#: **IT IS A STARTING VALUE AND 309 DID NOT MEASURE THE GAP IT IS FOR.** Brief
#: 310's design says to re-set it from 309's measured gap distribution; 309's
#: amendment replaced that step with the four option builds and took no such
#: distribution, so this stays at the horizon the tree already had.  The read
#: that would move it: the gap from an `agenda.raised` row to his next
#: `source IN ('voice','web')` turn, over the raises this build now logs.
WINDOW_S = 180.0

#: BRIEF 440: his reply inside this many seconds of a raise that named a
#: curiosity by its key answers that curiosity (`settle`'s `asked`). Inside
#: `WINDOW_S`, so the check that judges the reply is the one that carries it.
ASKED_WINDOW_S = 60.0

EVENT_COOLED = "agenda.cooled"
EVENT_ANSWERED = "agenda.answered"
#: BRIEF 654 (3): his reply inside the window that did not recognise the
#: subject or would not take it (`declined`): cooled as an unanswered raise is,
#: and the curiosity the raise named is closed as not his to answer.
EVENT_NOT_HIS = "agenda.not_his"
#: BRIEF 716 (b): a raise confessing its own error that he heard: told once.
EVENT_TOLD = "agenda.told"

# ------------------------------------------- BRIEF 654 (3): "what?" is not an answer
#
# 2026-11-26 22:41:59Z the robot raised `curiosity.whether-the-recall-tool-s`
# (a WONDER its token bound had cut off) and he said, 27 s later, "I don't
# know what you're talking about." That was read as his answer: the question
# resolved, a `fact.*` row written as his words ('Asked "Whether the recall
# tool's", he said: "I don't know..."'), the family taken up. A reply that does
# not recognise the subject or will not take it is its own outcome. Lexical
# and small, on the reply's own words: PHRASES anywhere in it, and SHORT
# replies that are the whole of what he said (a bare "what?" or "no idea").
# A deferral ("not now") is not one: he may take it later.
NOT_HIS_PHRASES: tuple[str, ...] = (
    "what are you talking about", "what you're talking about",
    "what you are talking about", "what do you mean", "no idea what you",
    "not sure what you mean", "don't know what you mean", "do not know what you mean",
    "i never said", "i didn't say", "i did not say", "never said that",
    "don't remember saying", "do not remember saying", "not something i said",
    "doesn't ring a bell", "does not ring a bell", "don't recognise", "don't recognize",
    "i don't care", "i do not care", "not interested", "who cares", "stop asking",
    "that wasn't me", "that was not me",
    #: BRIEF 688: 654's rule, four more shapes of the same refusal, each from a
    #: reply of his it took for an answer (bench/664/raises.json). CALLING THE
    #: QUESTION NONSENSE: "Now you're talking nonsense, Regina." (turn 44755,
    #: run r830fe9661878, 2026-11-27T21:59:52Z).
    "talking nonsense", "that's nonsense", "that is nonsense", "what nonsense",
    "talking gibberish", "making no sense", "not making sense", "not making any sense",
    "that makes no sense", "that doesn't make sense", "that does not make sense",
    #: CALLING IT VAGUE: "It's a pretty vague question, robot." (turn 44772, and
    #: its overheard twin 44771 "That's a pretty vague question, Rijit.", run
    #: r50107df9538a, 2026-11-27T22:19Z).
    "vague question", "question is vague", "question's vague", "that's vague",
    "that is vague", "too vague", "so vague",
    #: ASKING WHAT IT IS TALKING ABOUT, with a word between: "There's no green
    #: lamp on my desk. What are you actually talking about?" (turn 40857) and
    #: "Bunch of things. What are you talking about?" (turn 44774).
    "what are you actually talking about", "what are you even talking about",
    "what are you really talking about", "what're you talking about",
    "what are you on about",
    #: TELLING IT TO LOOK FOR ITSELF: "You can look yourself." (turn 44776).
    "look yourself", "look for yourself", "see for yourself", "look at it yourself",
    "check for yourself", "find out yourself", "figure it out yourself",
    #: A WAVE-OFF: "Don't worry about that robot." (turn 38562, run
    #: r2963469fbb00, 2026-11-22T19:56:30Z). A bare "don't worry" opens an
    #: answer as often as not ("Don't worry, it's the charger.") and is not one.
    "don't worry about that", "don't worry about it", "do not worry about that",
    "do not worry about it", "never mind that", "forget it", "forget about it",
    #: A DOUBT THAT IT WAS EVER SAID: "I'm not sure we ever talked about that."
    #: (turn 43587, run rc634f6875fe3, 2026-11-26T22:04:01Z). "I never said"
    #: is above; "we talked about that" alone is his answer.
    "not sure we ever talked about", "not sure we talked about",
    "don't think we ever talked about", "don't think we talked about",
    "do not think we ever talked about", "do not think we talked about",
    "we never talked about",
)
#: **BRIEF 716 (b): HIS CHALLENGE OF WHAT IT SAID, AND "YOU ALREADY SAID
#: THAT".** 11-30 22:24Z it told him "I asked you straight whether the head
#: wobbles bother you" (never asked) and he said "When did you ask that?",
#: "Show me the line." and "There's absolutely nothing in the log about
#: that." -- each read as his answer: the cooling cleared, the line counted as
#: taken up, two questions closed with the last as their answer. A reply that
#: asks for the line's ground, says the record has none, or says it was said
#: already is a refusal of the line, by the same rule as a denial.
REBUKE_PHRASES: tuple[str, ...] = (
    "when did you ask", "when did you say", "when did you tell", "when did i ask",
    "when did i say", "when did i tell", "when was that", "show me the line",
    "show me where", "show me that line", "where did i say", "where did you get that",
    "where did you hear that", "nothing in the log", "not in the log", "no record of",
    "isn't in the log", "is not in the log", "no such line", "that never happened",
    "you made that up", "you made it up", "you're making that up", "you are making that up",
    "you already said", "you already asked", "you already told", "you've already said",
    "you've already asked", "you've already told", "you said that already",
    "you asked that already", "you asked me that already", "you told me that already",
    "you said that before", "you asked me that before", "you keep saying",
    "you keep asking", "you keep bringing", "same thing again", "heard that already",
    "i heard you the first time", "we've been over this", "we went over this",
)
NOT_HIS_WHOLE: tuple[str, ...] = (
    "what", "huh", "pardon", "sorry", "excuse me", "what's that", "what is that",
    "i don't know", "i do not know", "dunno", "no idea", "i have no idea", "no clue",
    "drop it", "leave it", "never mind", "nevermind",
)
#: Words that may open or close a whole-reply phrase without changing it.
_FILLER = ("um", "uh", "er", "oh", "hmm", "okay", "ok", "well", "just", "please",
           "robot", *robot_name.NAMES_LOWER)
_APOS = re.compile(r"[\u2018\u2019`]")


def _plain(text: Any) -> str:
    said = _TAG.sub(" ", _APOS.sub("'", str(text or ""))).lower()
    return " ".join(re.findall(r"[a-z0-9']+", said))


#: BRIEF 774 (step 3): HIS ANSWER TO A CHECK LINE ("have you got a moment?")
#: THAT HOLDS THE THING: all he said (less a filler word at either end) ...
HOLD_OFF_WHOLE: tuple[str, ...] = (
    "no", "nope", "nah", "no thanks", "no thank you", "not really", "not now",
    "not right now", "not at the moment", "not yet", "later", "maybe later",
    "busy", "i'm busy", "im busy", "a bit busy", "kind of busy", "sorry no",
    "hang on", "one sec", "one second", "just a sec", "give me a minute",
    "give me a sec", "in a minute", "in a bit", "can't right now", "cant right now",
    "a sec", "a second", "a minute",
)
#: ... or anywhere in it.
HOLD_OFF_PHRASES: tuple[str, ...] = (
    "not now", "not right now", "not at the moment", "maybe later", "i'm busy",
    "i am busy", "im busy", "in the middle of", "can't right now", "cant right now",
    "can't talk", "cant talk", "another time",
)


def holds_off(text: Any) -> bool:
    """BRIEF 774: is this his "not now" or no to a line that asked whether he
    has a moment? Pure: `HOLD_OFF_PHRASES` anywhere, `HOLD_OFF_WHOLE` as all
    he said, or `declined`."""
    plain = _plain(text)
    if not plain:
        return False
    padded = f" {plain} "
    if any(f" {p} " in padded for p in HOLD_OFF_PHRASES):
        return True
    words = plain.split()
    while words and words[0] in _FILLER:
        words.pop(0)
    while words and words[-1] in _FILLER:
        words.pop()
    return " ".join(words) in HOLD_OFF_WHOLE or declined(text)


def declined(text: Any) -> bool:
    """BRIEF 654 (3): did this reply not recognise the subject or refuse it?
    Pure: `NOT_HIS_PHRASES` anywhere, or `NOT_HIS_WHOLE` as all he said
    (less a filler word at either end)."""
    plain = _plain(text)
    if not plain:
        return False
    padded = f" {plain} "
    if any(f" {p} " in padded for p in (*NOT_HIS_PHRASES, *REBUKE_PHRASES)):
        return True
    words = plain.split()
    while words and words[0] in _FILLER:
        words.pop(0)
    while words and words[-1] in _FILLER:
        words.pop()
    return " ".join(words) in NOT_HIS_WHOLE


#: BRIEF 716 (b): a bare assent, all he said (less a filler word at either
#: end). After a line confessing its own error it is his hearing of it, not
#: an answer: 12-01 01:09Z "Turns out I made the whole thing up." -- "That is
#: true." closed the confession's curiosity with "That is true." as its answer.
ASSENT_WHOLE: tuple[str, ...] = (
    "yes", "yeah", "yep", "yup", "true", "that is true", "that's true", "it is true",
    "right", "that's right", "that is right", "correct", "that's correct", "exactly",
    "i know", "sure", "mm hmm", "mm-hmm", "uh huh", "uh-huh", "indeed", "it is",
    "you did", "fair", "fair enough", "i figured", "i know you did", "agreed",
)


def bare_assent(text: Any) -> bool:
    """BRIEF 716: is this reply a bare assent and nothing more? Pure."""
    words = _plain(text).split()
    while words and words[0] in _FILLER:
        words.pop(0)
    while words and words[-1] in _FILLER:
        words.pop()
    return " ".join(words) in ASSENT_WHOLE


#: BRIEF 716 (b): what his reply made of a line of the robot's -- ONE stated
#: rule on his words together with what the line was.
READ_REFUSED = "refused"
READ_TOLD = "told"
READ_ANSWERED = "answered"
READ_SILENT = "silent"


def reading(reply_text: Any, line_text: Any = "", *, heard: bool = False,
            replied: bool = True) -> str:
    """BRIEF 716 (b): THE RULE. Pure.

    * A line confessing the robot's own error (`recount.own_error`) that he
      HEARD to its end is TOLD: his hearing it once closes it, whatever he
      said back (decision: a confession is told, not asked).
    * Otherwise his rebuff, denial, challenge or "you already said that"
      (`declined`) is REFUSED.
    * A bare assent after a confession he did not hear whole is TOLD too.
    * Any other reply is ANSWERED; no reply is SILENT.

    Not a take-up, not an answer and not a win: REFUSED and TOLD."""
    from .recount import own_error

    confession = own_error(line_text)
    if confession and heard:
        return READ_TOLD
    if not replied:
        return READ_SILENT
    if declined(reply_text):
        return READ_REFUSED
    if confession and bare_assent(reply_text):
        return READ_TOLD
    return READ_ANSWERED


def not_taken_up(reply_text: Any, line_text: Any = "") -> bool:
    """BRIEF 716 (b): his turn after a line is NOT his take-up of it (the
    subject term's `lines_of`, the answer judgement): a refusal, or a bare
    assent to a confession. Pure."""
    return reading(reply_text, line_text, heard=False) in (READ_REFUSED, READ_TOLD)


# ------------------------------- BRIEF 828: HE ASKS AGAIN, ONE TEST FOR BOTH
#
# Moved here from `brain.social.own_line` (733b, 767 (7) and (9)) so `mind`
# reads his "what?" by the same test the brain does: `agenda.resolve_asked`
# does not mark an ask answered by a reply that asks again (827 left any reply
# in the window marking it). ONE DEFINITION: `own_line` re-exports these
# names, unchanged.
#
#: BRIEF 733b: HE ASKS WHAT IT SAID. Live 12-02 18:02:17Z "Had your volume
#: down. I didn't hear you if you asked it what orange is. What did you say?"
#: carried three content words the matcher did not join to the line, and the
#: reply was built without the line it was asked to repeat. A turn of his that
#: asks for the line again continues it, whatever its words.
#: 767 (9): ANCHORED to what the robot said ("you", "that"/"it" closing the
#: phrase) or to a short turn. Unanchored it read "I didn't catch the game
#: last night", "What was that noise?" and "I missed that meeting" as asking
#: again, and a stale line rode the turn.
_END = r"(?=\s*(?:[.,!?;:]|$))"
ASKS_AGAIN = re.compile(
    r"\b(?:what\s+did\s+you\s+(?:just\s+)?(?:say|ask|mean)"
    r"|what\s+were\s+you\s+saying"
    r"|did(?:n'?t|n’t|\s+not)\s+(?:hear|catch)\s+(?:you|what\s+you)\b"
    r"|did(?:n'?t|n’t|\s+not)\s+(?:hear|catch)\s+(?:that|it)" + _END +
    r"|(?:say|ask)\s+(?:that|it)\s+again|come\s+again" + _END +
    r"|repeat\s+(?:that|it|yourself)" + _END +
    r"|missed\s+what\s+you\s+said"
    r"|missed\s+(?:that|it)" + _END +
    r"|what\s+was\s+(?:that|it)" + _END + r")", re.I)
#: 767 (7): a bare "What?", "Pardon?", "Sorry?" asks him to hear the line
#: again: no reading of it yet; his next turn is the one read.
CLARIFY = re.compile(r"^\W*(?:what|pardon|sorry|huh|eh|come\s+again)\W*$", re.I)


def _one(text: Any) -> str:
    return " ".join(str(text or "").split())


def clarifies(text: Any) -> bool:
    """767 (7): is his turn a bare request to hear the line again? Pure."""
    return bool(CLARIFY.match(_one(text)))


def asks_again(text: Any) -> bool:
    """BRIEF 733b: does his turn ask the robot to repeat or recall what it
    said? 767 (9): anchored, see `ASKS_AGAIN`; or a bare "What?" (the short
    turn, `clarifies`). Pure."""
    return bool(ASKS_AGAIN.search(_one(text))) or clarifies(text)


def non_answer(text: Any) -> bool:
    """BRIEF 828: his reply answers nothing it was asked: it asks again
    (`asks_again`) or does not take the subject (`declined`: "what are you
    talking about?"). Pure."""
    return asks_again(text) or declined(text)


def _rows(state: Mapping[str, Any]) -> dict[str, Any]:
    table = state.get(STATE_KEY)
    return dict(table) if isinstance(table, Mapping) else {}


def factor(state: Mapping[str, Any], key: str, *, now: float) -> float:
    """This topic's multiplier NOW: 1.0 when nothing is cooling it.

    The stored factor is what the last cooling wrote; this is that factor
    recovered to `now`.  Readers never use the stored number -- the agenda's
    two readers and any census have to agree with what the next cooling will
    write, which is `curiosity.effective_salience`'s rule in a second place.
    """
    if not key:
        return 1.0
    row = _rows(state).get(key)
    if not isinstance(row, Mapping):
        return 1.0
    stored = min(max(as_float(row.get("factor"), 1.0), FLOOR), 1.0)
    if stored >= 1.0:
        return 1.0
    dt = max(0.0, float(now) - as_float(row.get("cooled_ts"), float(now)))
    return min(1.0, stored * 2.0 ** (dt / HALFLIFE_S))


def unanswered(state: Mapping[str, Any], key: str) -> int:
    """How many raises of this topic went unanswered, for a frame and a row."""
    row = _rows(state).get(key)
    return as_int(row.get("unanswered")) if isinstance(row, Mapping) else 0


def raised_today(state: Mapping[str, Any], key: str, *, now: float,
                 tz: str = DEFAULT_TZ) -> int:
    """How many times this topic was raised in words today. A COUNT, step 5's.

    The day comes from `now`'s stamp and not from `date.today()`, the same rule
    `agenda.mark_raised` follows and for the same reason: a test that asked the
    clock would fail for seven hours a day on this box.
    """
    row = _rows(state).get(key)
    if not isinstance(row, Mapping) or row.get("day") != local_date(now, tz):
        return 0
    return as_int(row.get("raises"))


def _put(state: dict[str, Any], key: str, row: Mapping[str, Any]) -> dict[str, Any]:
    table = _rows(state)
    table[key] = dict(row)
    state[STATE_KEY] = table
    return state


def cool(state: dict[str, Any], key: str, *, now: float) -> dict[str, Any]:
    """Halve this topic's factor, floored, and count the unanswered raise.

    Halving the STORED factor and not the recovered one: the recovery has
    already been credited by the time this is called (the raise that went
    unanswered happened after it), so compounding the two would cool a topic
    twice for one silence.
    """
    old = _rows(state).get(key)
    old = old if isinstance(old, Mapping) else {}
    row = {
        **old,
        "factor": round(max(FLOOR, as_float(old.get("factor"), 1.0) * STEP), 6),
        "unanswered": as_int(old.get("unanswered")) + 1,
        "cooled_ts": round(float(now), 3),
    }
    _put(state, key, row)
    return row


def clear(state: dict[str, Any], key: str, *, now: float) -> dict[str, Any]:
    """A reply inside the window: the cooling for this topic is gone AT ONCE.

    Not decayed back and not halved the other way -- design 3.5's clause is
    "a reply from him within the response window clears the cooling for that
    subject at once", and a topic he just took up is not a topic he is cool on.
    The day's raise count SURVIVES, because it is a different fact (step 5's
    frame asks "what did you already say today", not "what is cool").
    """
    old = _rows(state).get(key)
    old = old if isinstance(old, Mapping) else {}
    row = {**old, "factor": 1.0, "unanswered": 0, "cooled_ts": round(float(now), 3)}
    _put(state, key, row)
    return row


# ------------------------------------------------------- the response watcher


def _pending(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    got = state.get(PENDING_KEY)
    return [dict(p) for p in got if isinstance(p, Mapping)] if isinstance(got, list) else []


def _turn_cursor(store: Any) -> int:
    """The newest `turns` id, so the watcher reads FORWARD from the raise.

    An id cursor and not a timestamp range: `turns.ts` is an ISO string and
    `store.query`'s `where` compares scalars, so a range read would be a second
    date parser; the mining path next door (`brain/mind_loop/residents.py`)
    takes the same cursor for the same reason.  The window is still applied, on
    each row's own `ts`, below.
    """
    try:
        rows = store.query("turns", order="id desc", limit=1)
    except Exception:  # noqa: BLE001 - the watcher never costs the raise
        log.warning("cooling: the turn cursor could not be read", exc_info=True)
        return 0
    return as_int(rows[0].get("id")) if rows else 0


def note_raise(store: Any, state: dict[str, Any], *, key: str, ident: str,
               origin: str = "", session_id: str = "", now: float,
               window_s: float = WINDOW_S, tz: str = DEFAULT_TZ,
               family: str = "", curiosity: str = "",
               goal: str = "", spoken: bool = True,
               run_id: str = "", first: bool = False) -> dict[str, Any] | None:
    """A want was raised IN WORDS: count the day's raise and arm one check.

    Returns the pending check, or `None` when there is nothing to watch (no
    topic key).  Called from the one site that already knows the robot spoke --
    `social/perform.py`'s `_mark_raised`, gated on `spoke` -- so a remark that
    was admitted and then answered `STAY_SILENT` arms nothing, which is the
    same bargain 213 struck for the same-day mark.
    """
    if not key:
        return None
    row = _rows(state).get(key)
    row = dict(row) if isinstance(row, Mapping) else {}
    today = local_date(now, tz)
    if not first:
        row["raises"] = (as_int(row.get("raises")) + 1) if row.get("day") == today else 1
        row["day"] = today
    else:
        #: BRIEF 774: a check line raised nothing; the day's count stands.
        row.setdefault("raises", 0)
        row.setdefault("day", today)
    row.setdefault("factor", 1.0)
    row.setdefault("unanswered", 0)
    _put(state, key, row)
    check = {
        "key": key,
        "ident": str(ident or ""),
        "origin": str(origin or ""),
        "session_id": str(session_id or ""),
        "raised_ts": round(float(now), 3),
        "due_ts": round(float(now) + float(window_s), 3),
        "window_s": round(float(window_s), 1),
        "cursor": _turn_cursor(store),
        #: BRIEF 571 (a): whether the act put words to him, so room speech
        #: may answer it (`is_reply`). A raise is words; an attention act is
        #: words only on a spoken rung (`attention.note_act`). A check armed
        #: before 571 has no field and is read as not spoken.
        "spoken": bool(spoken),
    }
    #: BRIEF 368: the subject family the agenda moves when this settles.
    if family:
        check["family"] = str(family)
    #: BRIEF 440: the curiosity the raise named by its key, so his reply can
    #: answer it. Only a `curiosity.<slug>` key: any other store key is not a
    #: question that can close.
    curiosity = str(curiosity or "")
    if curiosity.startswith("curiosity."):
        check["curiosity"] = curiosity
    #: BRIEF 441: the goal the raise named by its id, so his reply reaches its
    #: log through this same join.
    goal = str(goal or "").strip()
    if goal:
        check["goal"] = goal
    #: BRIEF 725 (C2): the run of the line that raised it, so the settle reads
    #: what that line ASKED (`mind.voiced`) before anything is closed.
    if run_id:
        check["run_id"] = str(run_id)
    #: BRIEF 774: the line asked whether he has a moment; "not now" or a no
    #: to it is read as no reply (`holds_off`).
    if first:
        check["first"] = True
    pending = [p for p in _pending(state) if p.get("key") != key]
    pending.append(check)
    state[PENDING_KEY] = pending[-PENDING_CAP:]
    return check


#: How far back a settle reads. One window's worth of his turns cannot plausibly
#: be more than this, and the cursor already bounds the read from below.
SETTLE_SCAN = 200

# ------------------------------------------- BRIEF 571: "he replied to this act"
#
# On 11-17 the robot asked "Who's Allison?" and he answered "She's my partner."
# sixteen seconds later; the turn was filed `overheard`, the question's settle
# read only `voice`/`web`, and the raise was cooled as unanswered. Every reader
# that decided whether he took up something the robot did had the same blind
# spot wherever it filtered by source. So ONE predicate decides it, here (569
# already reused this module's join for the people repair), and every reader of
# take-up goes through it: the question settle (`settle`, and through it
# `agenda.resolve_asked` and `goal_heard`; `attention.settle`), the social
# outcome's reply branch and the receptivity counts it feeds
# (`brain.social.decide.first_utterance_in_window`), and the bid cause slot's
# take-up, which the empty-bid run's reset reads (`brain.social.last_bid`).
#
# * HIS REPLY is a turn of `role='user'` whose source is one of his channels or
#   room speech (`REPLY_SOURCES`), on the act's session, inside the act's own
#   reply window. The window is the reader's, as it always was.
# * NEVER THE ROBOT'S OWN ROWS: `social`, `inner_life`, `presence` and an
#   unlabelled row are its own impulses and wakes, and an assistant row is its
#   own speech.
# * NOR ITS OWN SPEECH HEARD BACK: a room-speech turn whose words are a run of
#   the robot's own line in view (`heard_back`) is its voice through the mic.
# * An overheard turn OUTSIDE an act's window gets no new standing: this is the
#   only place it counts, and only inside a window.
# * PLANNING'S RULING ON 571, (a): ROOM SPEECH COUNTS ONLY FOR WORDS. Ruling
#   (b) was to count an overheard turn only when the store attributes it to
#   him, and to fall back to (a) when no voice enrolment ties the label to
#   him. None does: `turns.speaker` is the diarizer's positional index,
#   renumbered on every STT socket (`brain/gateway_voice/stt.py:449`, minted
#   per connection; `diarization.py:20-40`, "across an utterance boundary
#   they cannot be relied on"), and `speaker_bindings.name` is the FACE in
#   front of the camera for one turn (`brain/turn/binder.py`), not his voice.
#   gx10-1, seven days to 2026-11-20: 6534 overheard rows `speaker_1`, 227
#   `speaker_2`, 2759 none, across 135 epochs; 4461 carry a binding named
#   Ryan, and 29631 itself has no binding. So an overheard turn is a reply
#   only to an act that PUT WORDS TO HIM (`spoken`): a spoken question or
#   line's own window (the settle, the asked join, the spoken outcome).
#   Never to a wordless bid, a glance, or 556's cause line.

#: Whose turns are a reply: his channels (`brain.row_keys.HIS_TURN_SOURCES`,
#: respelled because `mind` does not import `brain`; held equal by test) and
#: room speech (`pages.OVERHEARD_SOURCE`).
HIS_CHANNELS: tuple[str, ...] = ("voice", "web")
OVERHEARD_SOURCE = "overheard"
REPLY_SOURCES: tuple[str, ...] = (*HIS_CHANNELS, OVERHEARD_SOURCE)
REPLY_ROLE = "user"
ROBOT_ROLE = "assistant"
#: A room-speech turn is the robot's own line heard back when it is at least
#: this many words and they run, in order, inside one of its own lines in view.
#: Shorter, and a reply that repeats a word of the question ("Allison?") would
#: be taken for an echo.
HEARD_BACK_WORDS = 3
#: How many of the robot's own lines before a candidate are read for the echo
#: test by a reader that has not already got them in its rows.
OWN_LINES = 4

_TAG = re.compile(r"\[[A-Z_]+(?::[^\]]*)?\]")


def _words(text: Any) -> list[str]:
    return _WORD.findall(_TAG.sub(" ", str(text or "")).lower())


def heard_back(text: Any, own: Sequence[Any]) -> bool:
    """Are these words a run of one of the robot's own lines? Pure."""
    mine = _words(text)
    if len(mine) < HEARD_BACK_WORDS:
        return False
    run = " " + " ".join(mine) + " "
    return any(run in " " + " ".join(_words(line)) + " " for line in own)


def is_reply(row: Mapping[str, Any], *, start: float, end: float, spoken: bool,
             session: str = "", own: Sequence[Any] = ()) -> bool:
    """THE ONE DECISION: is this `turns` row his reply to an act whose reply
    window is `[start, end]` on `session`? `spoken` is whether the act put
    words to him (ruling (a): room speech answers only words). `own` is the
    robot's own lines in view, for the heard-back test. Pure."""
    if row.get("role") != REPLY_ROLE or row.get("source") not in REPLY_SOURCES:
        return False
    if row.get("source") == OVERHEARD_SOURCE and spoken is not True:
        return False
    if session and str(row.get("session_id") or session) != session:
        return False
    at = epoch(row.get("ts"))
    if at is None or at < float(start) or at > float(end):
        return False
    return not (row.get("source") == OVERHEARD_SOURCE and heard_back(row.get("text"), own))


def first_reply(rows: Sequence[Mapping[str, Any]], *, start: float, end: float,
                spoken: bool, session: str = "",
                own: Sequence[Any] = ()) -> Mapping[str, Any] | None:
    """His first reply among `rows` (any `turns` rows, any order), or None.
    The robot's own lines among them join `own`. Earliest by stamp, then id."""
    mine = [*own, *(r.get("text") for r in rows if r.get("role") == ROBOT_ROLE)]
    got = [r for r in rows if is_reply(r, start=start, end=end, spoken=spoken,
                                       session=session, own=mine)]
    if not got:
        return None
    return min(got, key=lambda r: (epoch(r.get("ts")) or 0.0, as_int(r.get("id"))))


def own_lines(store: Any, *, session: str, before_id: int) -> list[str]:
    """The robot's own last lines on `session` before turn `before_id`, for a
    reader whose rows do not carry them. Never raises: unread is none."""
    try:
        rows = store.query("turns", where={"session_id": session, "role": ROBOT_ROLE,
                                           "id": {"<": int(before_id)}},
                           order="id desc", limit=OWN_LINES)
    except Exception:  # noqa: BLE001 - an unread line is no echo
        log.warning("cooling: the robot's own lines could not be read", exc_info=True)
        return []
    return [str(r.get("text") or "") for r in rows]


def reply(store: Any, check: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """His first reply inside this check's window (`raised_ts` to `due_ts`, on
    the raise's session, after its turn `cursor`), by `is_reply`, or None.

    **THE POPULATION IS `is_reply`'s, NOT THE CALLER'S** (571). Until 571 the
    pair was handed in (`his_sources`) and was `('voice','web')`, so his answer
    filed as overheard was read as silence and the raise cooled.

    **THE DECISION ENGINE'S "DID THAT REPLY LAND" IS NOT CONSULTED**, by brief
    310 step 3: a reply is a reply.
    """
    session = str(check.get("session_id") or "")
    cursor = as_int(check.get("cursor"))
    try:
        rows = store.query("turns", where={"id": {">": cursor}},
                           order="id asc", limit=SETTLE_SCAN)
    except Exception:  # noqa: BLE001 - a failed read is not an answer
        log.warning("cooling: the window could not be read", exc_info=True)
        return None
    if session:
        rows = [r for r in rows if str(r.get("session_id") or "") == session]
    own: list[str] = []
    if any(r.get("source") == OVERHEARD_SOURCE for r in rows) and session:
        own = own_lines(store, session=session, before_id=cursor + 1)
    return first_reply(rows, start=as_float(check.get("raised_ts")),
                       end=as_float(check.get("due_ts")),
                       spoken=check.get("spoken") is True, session=session, own=own)


def _answered(store: Any, check: Mapping[str, Any]) -> bool:
    """Did he reply inside this check's window? (`reply`, as a bool.)"""
    return reply(store, check) is not None


#: BRIEF 716: a line he heard to its end (`turns.speech_outcome`).
HEARD_OUTCOME = "spoken"
#: BRIEF 725 (C5): a line that never reached the room (`turns.speech_outcome`):
#: it raised nothing, so its check neither cools nor clears nor closes.
UNSPOKEN_OUTCOMES = ("silent", "cancelled")
EVENT_UNSPOKEN = "agenda.unspoken"
#: BRIEF 716: how much of the line and his reply a settled check carries.
LINE_CHARS = 300


#: BRIEF 725: how long before the raise's stamp its own line may have been
#: written. The raise is marked AFTER the words are said (`perform`'s `spoke`
#: gate), so the line's row is usually at or before the check's cursor: live
#: 11-26 to 12-01 the line preceded the stamp by 0.1 s to 13 s.
LINE_BEFORE_S = 30.0


def raised_line(store: Any, check: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """BRIEF 716: the robot's line this raise spoke. BRIEF 725: the line of
    the raise's own run when the check names it; else its own row at or just
    before the check's cursor (`LINE_BEFORE_S`), the order the speech path
    writes them in; else its first own row after the cursor inside the
    window. None when it cannot be read. Never raises."""
    session = str(check.get("session_id") or "")
    cursor = as_int(check.get("cursor"))
    run_id = str(check.get("run_id") or "")
    try:
        if run_id:
            rows = store.query("turns", where={"run_id": run_id, "role": ROBOT_ROLE},
                               order="id asc", limit=1)
            if rows and str(rows[0].get("text") or "").strip():
                return rows[0]
        if cursor:
            where_before: dict[str, Any] = {"id": {"<=": cursor}, "role": ROBOT_ROLE}
            if session:
                where_before["session_id"] = session
            rows = store.query("turns", where=where_before, order="id desc", limit=1)
            at = epoch(rows[0].get("ts")) if rows else None
            raised = as_float(check.get("raised_ts"))
            if rows and at is not None and raised and \
                    at >= raised - LINE_BEFORE_S and \
                    str(rows[0].get("text") or "").strip():
                return rows[0]
    except Exception:  # noqa: BLE001 - an unread line is read the old way
        log.warning("cooling: the raise's own line could not be read", exc_info=True)
    where: dict[str, Any] = {"id": {">": cursor}, "role": ROBOT_ROLE}
    if session:
        where["session_id"] = session
    try:
        rows = store.query("turns", where=where, order="id asc", limit=4)
    except Exception:  # noqa: BLE001 - an unread line is no confession
        log.warning("cooling: the raised line could not be read", exc_info=True)
        return None
    end = as_float(check.get("due_ts"))
    for row in rows:
        at = epoch(row.get("ts"))
        if at is not None and end and at > end:
            return None
        if str(row.get("text") or "").strip():
            return row
    return None


def _asked(check: Mapping[str, Any], reply: Mapping[str, Any] | None) -> dict[str, Any]:
    """BRIEF 440: the curiosity his reply answered, or {}.

    Only when the raise named a curiosity and his first turn after it landed
    inside `ASKED_WINDOW_S`; the words and the turn id are what the agenda
    resolves it with.

    BRIEF 441: ONE JOIN, TWO LEDGERS. A raise that named a goal gets the same
    reading under `goal`, with the reply's own instant (`at`) for its log
    entry; `curiosity` is present only when the raise named one, so
    `agenda.resolve_asked` reads exactly what it read before.
    """
    key = str(check.get("curiosity") or "")
    goal = str(check.get("goal") or "")
    if not (key or goal) or reply is None:
        return {}
    at = epoch(reply.get("ts"))
    if at is None or at - as_float(check.get("raised_ts")) > ASKED_WINDOW_S:
        return {}
    out: dict[str, Any] = {"turn_id": as_int(reply.get("id")),
                           "text": str(reply.get("text") or "")}
    if key:
        out["curiosity"] = key
    if goal:
        out["goal"] = goal
        out["at"] = round(float(at), 3)
    return out


def log_cooling(store: Any, event: str, *, source: str, key: str, factor: float,
                unanswered_n: int, window_s: float, origin: str = "",
                now: float) -> None:
    """One ledger row per settled check. Never raises, never the words.

    `key` is the referent-token hash and carries no text, which is why it may
    go on a `social` row at all -- the same bargain `agenda_ref` strikes.
    """
    row: dict[str, Any] = {
        "event": event,
        "topic_key": str(key),
        "factor": round(float(factor), 6),
        "unanswered": int(unanswered_n),
        "window_s": round(float(window_s), 1),
        "at": round(float(now), 3),
    }
    if origin:
        row["origin"] = origin
    try:
        append_ledger(store, source, row, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the cooling
        log.warning("cooling: the %s row was not written", event, exc_info=True)


def settle(store: Any, state: dict[str, Any], *, now: float,
           ledger_source: str = LEDGER_SOURCE) -> list[dict[str, Any]]:
    """Every check whose window has closed, judged. Returns what it settled.

    A check whose window is still open STAYS PENDING, so a collect that runs
    inside the window neither cools nor clears.  Whose turn answers is
    `reply`'s (571), never handed in.
    """
    pending = _pending(state)
    if not pending:
        return []
    keep: list[dict[str, Any]] = []
    settled: list[dict[str, Any]] = []
    for check in pending:
        if float(now) < as_float(check.get("due_ts")):
            keep.append(check)
            continue
        key = str(check.get("key") or "")
        if not key:
            continue
        window = as_float(check.get("window_s"), WINDOW_S)
        got = reply(store, check)
        #: BRIEF 716 (b): THE LINE IT RAISED, read beside his reply, so the
        #: one rule (`reading`) judges his words together with what it said.
        line = raised_line(store, check)
        line_text = str((line or {}).get("text") or "")
        heard = str((line or {}).get("speech_outcome") or "") == HEARD_OUTCOME
        if str((line or {}).get("speech_outcome") or "") in UNSPOKEN_OUTCOMES:
            #: BRIEF 725 (C5): 11-30 19:46Z and 19:52Z the robot's raises went
            #: unspoken (`silent`) and his next words closed their rows. A
            #: line nobody heard books no raise: nothing cools, clears or closes.
            log_cooling(store, EVENT_UNSPOKEN, source=ledger_source, key=key,
                        factor=as_float((_rows(state).get(key) or {}).get("factor"), 1.0),
                        unanswered_n=unanswered(state, key), window_s=window,
                        origin=str(check.get("origin") or ""), now=now)
            continue
        read = reading((got or {}).get("text"), line_text, heard=heard,
                       replied=got is not None)
        if check.get("first") and got is not None and holds_off(got.get("text")):
            #: BRIEF 774: "not now" or a no to a check line holds the want
            #: as no reply does: it cools, once.
            got, read = None, READ_SILENT
        asked = _asked(check, got)
        if read == READ_TOLD and not asked and str(check.get("curiosity") or ""):
            #: A confession he heard is closed by his hearing it, reply or none.
            asked = {"curiosity": str(check["curiosity"]),
                     "turn_id": as_int((line or {}).get("id")), "text": ""}
        if read == READ_REFUSED:
            #: BRIEF 654 (3), 716: a reply that did not take the subject cools
            #: it as silence does, and says so on its own row.
            row = cool(state, key, now=now)
            event = EVENT_NOT_HIS
            if asked:
                asked["declined"] = True
        elif read == READ_TOLD:
            #: BRIEF 716: told once, not answered and not to be said again.
            row = cool(state, key, now=now)
            event = EVENT_TOLD
            if asked:
                asked["told"] = True
                asked["line_turn"] = as_int((line or {}).get("id"))
                asked.pop("goal", None)
        elif got is not None:
            row = clear(state, key, now=now)
            event = EVENT_ANSWERED
        else:
            row = cool(state, key, now=now)
            event = EVENT_COOLED
        log_cooling(store, event, source=ledger_source, key=key,
                    factor=as_float(row.get("factor"), 1.0),
                    unanswered_n=as_int(row.get("unanswered")),
                    window_s=window, origin=str(check.get("origin") or ""), now=now)
        settled.append({"event": event, "key": key, **row,
                        #: BRIEF 368: what `agenda.apply_settled` reads.
                        "family": str(check.get("family") or ""),
                        "raised_ts": as_float(check.get("raised_ts")),
                        #: BRIEF 654 (3): what `agenda.apply_settled` cools.
                        "declined": read == READ_REFUSED,
                        #: BRIEF 716: told, and the line and his words, for
                        #: the neighbours' cooling and the Wanting page.
                        "told": read == READ_TOLD,
                        "line_turn": as_int((line or {}).get("id")),
                        "line_text": line_text[:LINE_CHARS],
                        "reply_turn": as_int((got or {}).get("id")),
                        "reply_text": str((got or {}).get("text") or "")[:LINE_CHARS],
                        #: BRIEF 725 (C2): the run of the line it raised, whose
                        #: booking (`mind.voiced`) says what it asked.
                        "line_run": str((line or {}).get("run_id") or check.get("run_id") or ""),
                        #: BRIEF 440: what `agenda.resolve_asked` reads.
                        "asked": asked})
    state[PENDING_KEY] = keep
    return settled


def prune(state: dict[str, Any], keys: Sequence[str]) -> dict[str, Any]:
    """Keep only the topics in `keys` (plus anything still pending).

    The agenda's sweep calls this with the keys its live items hold, so the
    table cannot grow for the life of the store.  A topic whose factor is back
    at 1.0 and whose day is not today holds nothing worth keeping, and dropping
    it is the same thing as holding it: `factor` answers 1.0 either way.
    """
    live = {str(k) for k in keys if k}
    live |= {str(p.get("key")) for p in _pending(state) if p.get("key")}
    table = {k: v for k, v in _rows(state).items() if k in live}
    state[STATE_KEY] = table
    return state


__all__ = [
    "ASKS_AGAIN",
    "CLARIFY",
    "asks_again",
    "clarifies",
    "non_answer",
    "HOLD_OFF_PHRASES",
    "HOLD_OFF_WHOLE",
    "holds_off",
    "EVENT_ANSWERED",
    "EVENT_COOLED",
    "EVENT_NOT_HIS",
    "EVENT_TOLD",
    "ASSENT_WHOLE",
    "REBUKE_PHRASES",
    "READ_ANSWERED",
    "READ_REFUSED",
    "READ_SILENT",
    "READ_TOLD",
    "bare_assent",
    "not_taken_up",
    "raised_line",
    "reading",
    "NOT_HIS_PHRASES",
    "NOT_HIS_WHOLE",
    "FLOOR",
    "HALFLIFE_S",
    "HEARD_BACK_WORDS",
    "HIS_CHANNELS",
    "KEY_CHARS",
    "NEAR_DUPLICATE",
    "PENDING_CAP",
    "PENDING_KEY",
    "REPLY_ROLE",
    "REPLY_SOURCES",
    "ROBOT_ROLE",
    "STATE_KEY",
    "STEP",
    "STOP",
    "WHY_NEAR_DUPLICATE",
    "WINDOW_S",
    "clear",
    "containment",
    "cool",
    "declined",
    "factor",
    "first_reply",
    "heard_back",
    "is_reply",
    "log_cooling",
    "near_duplicate",
    "note_raise",
    "own_lines",
    "prune",
    "raised_today",
    "reply",
    "settle",
    "tokens",
    "topic_key",
    "unanswered",
]
