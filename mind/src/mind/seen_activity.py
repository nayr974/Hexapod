"""What is usual: the ledger of what HE is seen doing, so the unusual is known.

BRIEF 381 (decision 148), beside `rhythm.py` and `predict.py`. RRRobot's
`activity_novelty.py` (`workspace-engines/scripts/activity_novelty.py:2-10,
466-498`) kept an activity ledger over the gist's `doing`; nothing in Hexapod
scored an event against what is usual -- the SEV ring measures recency over
its last 40 events, and rhythm's deviations are presence and music only.

**THE SOURCE IS `state.room_now.doing`**: SEV's sustained state about the
person in the frame (`perception/sev.py:SevStage.fold`, `text`/`ts`/`actor`).
Hexapod's scene gist carries no free-text doing at all -- its `activity` is a
closed seven-word enum (`perception/gist.py:ACTIVITIES`), already confirmed by
two gists, and is the ROOM's, not a person's -- so the free-text phrase the old
organ ledgered is SEV's `DOING` line here. One OBSERVATION is one distinct
`doing.ts` (one describe), the role a distinct successful gist played there.

**NOT THE ROBOT'S ACTIVITIES.** `brain/mind_loop/activities.py` writes
`activity.start` / `activity.stop` under `source = "social"` and keeps
`state.mind.activity`: those are what the ROBOT does. Everything here is what
it SEES somebody do, so every name carries `seen_activity` and nothing can be
read as, or counted with, the robot's own rows.

The pieces, each the old organ's:

* **CONFIRMED BY TWO** (`:80`, `CONFIRM_COUNT`): a phrase must be seen on two
  distinct describes inside `PENDING_TTL_S` before it is a sighting at all.
* **KEYED ON A NORMALISED PHRASE AND THE TIME CELL**: the phrase is the doing's
  content words in order (`normalise`), the cell is rhythm's own coarse
  `wkdy|wknd:hour` (`rhythm.cell_key`), and a ledger entry is `phrase@cell`
  with `first_seen`, `count` and `last_seen`. Novelty and return are judged on
  the PHRASE across its cells; the cell is kept so "unusual at this hour" is
  answerable later without a re-read.
* **NOVEL BY A 3/3 VOTE** (`canon.confirm_new`): vote 1 at the FIRST sighting
  (no exact or near phrase known), votes 2 and 3 at the confirm against what is
  known THEN; any vote that finds a match vetoes. Precision over recall:
  unknown is never novel. The old votes were three Qwen calls; these are three
  lexical judges (`VOTES`), deterministic and model-free, at two bars and two
  tokenisations -- recorded as the difference, not hidden.
* **PRESSURE, NOT CAPS** (BRIEF 484 (5); were `:87-88`'s `EVENTS_PER_DAY` 8
  and `MINTS_PER_DAY` 4): each surfaced `seen_activity.novel` or
  `seen_activity.returning` leaves `EVENT_W` on the next, each curiosity mint
  (novel only, through `curiosity.add`) `MINT_W` on the next mint, decaying;
  a sighting surfaces or mints while its want clears it. Held, the ledger
  still learns.
* **RETURNING** (`:81-82`): a phrase unseen for more than `RETURNING_GAP_S`
  (14 days) with at least `RETURNING_MIN_COUNT` (3) prior sightings.
* **NOTHING DELETES A SIGHTING**: no eviction (the old `LEDGER_CAP` is not
  ported). A sighting moves from the day's bucket into the ledger at the fold
  and is dropped from the bucket only once the ledger carries it.

**TWO STATE ROWS, ONE WRITER EACH**, rhythm's split (`rhythm_baseline` /
`rhythm_now`) for its reason: the nightly faculty runs in a spawned process,
so a row both it and the minute tick rewrote would lose one side's writes.

* `mind.seen_activity_day` -- written by `tick` alone: the pending
  confirmations, the day's buckets of sightings, today's caps and counts.
* `mind.seen_activity` -- written by `nightly` alone: the ledger and the
  buckets it has folded.

A bucket is a local DATE; the tick only ever writes today's, so a past date's
bucket is closed and the fold reads it whole. The judgments read the ledger
plus every bucket the ledger has not folded, so a sighting is known from the
minute it is confirmed, not from the next night.

**BRIEF 396: A NULL OBSERVATION IS NOT AN ACTIVITY.** SEV's DOING line is
free text from the VLM and it says nothing happened in many words ("No
activity observed.", "NONE", "No specific activity is visible in the room.");
the normaliser drops "no" as a function word, so "No activity observed." became
the phrase "activity observed" and was minted NOVEL on 2026-11-07 (row
5145567), drove a wordless glance and stood as `last_bid_cause`. Perception has
no null class for DOING to refuse at its boundary, so this module is the one
place: `is_null` reads the doing's lowercased words BEFORE the phrase is made
and the lexical vote is asked, and a null doing is never pending, confirmed,
minted or returning -- it counts `today.null` and writes no row.

A row already written is RETRACTED, never deleted or edited (`retract_null`,
run from the tick, idempotent, versioned by `RETRACT_VERSION`): one
`seen_activity.retract` row names the row it supersedes, the curiosity it
minted is archived as `retracted` with `retracted_by`, and the phrase goes on
the day row's `retracted` list, which `known` reads so the usual-activity table
does not carry it. The sightings themselves stay in their buckets.

**BRIEF 397: THE DOING HAS A NULL CLASS, AND THE CAMERA IS NOT AN ACTOR.**
SEV's prompt now offers DOING the literal `NONE`, and its parser
(`perception/sev.py:classify_doing`) publishes a refused DOING as an EMPTY
`room_now.doing.text` with `class` `none` or `not_activity`; this module
refuses both BY CLASS first, so 396's text normalisation is the second line.
Camera narration ("Camera pans slowly across a room...", row 5047662, minted
novel) is `is_not_activity`: never pending, confirmed, minted or returning,
counted as `today.not_activity`. The retraction sweep covers it at
`RETRACT_VERSION` 2 (why `not an activity`); a not-activity row's phrase is
put on `retracted.phrases` only when the phrase itself is refused, because
the confirm may have counted it under a real phrase another describe pended
(5047662 was counted under "sitting room record collection").

**BRIEF 408: THE QUESTION IS ABOUT THE DOING, AND A DESCRIPTION IS NOT A
DOING.** `mint_question` wrote 277's OBJECT template ("What is it, and what is
it for?") for a doing, which has no "what for"; it now writes the one doing
template, `DOING_QUESTION`, with the subject spelled as the people record
spells it (`people.display_name`). And a DOING whose subject is a described
person ("a shirtless man with a beard", row 5068594's "A shirtless man with a
beard and glasses wearing headphones sits at a desk.") is `is_description`:
refused like 397's classes, counted as `today.refused_description` and on
`/health.mind.seen_activity.refused_description`. At `RETRACT_VERSION` 3 the
sweep supersedes a description row (why `a description, not a doing`) and
retires every activity curiosity still carrying the object template through
`curiosity.retire`, one `seen_activity.retire_question` row each; the readers
(`is_null_mint`) skip both shapes before the sweep has run.

Each judgment that surfaces writes ONE lifecycle row (`source = "rhythm"`,
the occurrence source -- `ledger.source` is CHECK-constrained -- event
`seen_activity.novel` or `seen_activity.returning`), and the inner life arms
380's `scene_change` trigger off that row with its reason
(`brain/mind_loop/inner_life.newest_activity_raise`).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from datetime import date as _date
from typing import Any

from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    epoch,
    iso,
    local_date,
    read_room,
    read_state,
    stamps_add,
    stamps_pressure,
    write_state,
)

log = logging.getLogger("mind.seen_activity")

WRITER = "mind.seen_activity"
#: The ledger (nightly writes it) and the day (the tick writes it).
LEDGER_STATE = "mind.seen_activity"
DAY_STATE = "mind.seen_activity_day"
STATE_VERSION = 1
#: `ledger.source` is CHECK-constrained (`store/schema.sql:157`); `rhythm` is
#: the occurrence source and its reader filters `event == "deviation"`
#: (`rhythm.read_occurrences`), so these rows never reach it.
LEDGER_SOURCE = "rhythm"
EVENT_NOVEL = "seen_activity.novel"
EVENT_RETURNING = "seen_activity.returning"
EVENTS = (EVENT_NOVEL, EVENT_RETURNING)
#: BRIEF 396: the row that supersedes a lifecycle row. NOT in `EVENTS`, so
#: nothing arms on it.
EVENT_RETRACT = "seen_activity.retract"
RETRACT_WHY_NULL = "null observation"
#: BRIEF 397: camera narration, the robot's own view narrated as an activity.
RETRACT_WHY_NOT_ACTIVITY = "not an activity"
#: BRIEF 408: a describer's sentence about a person, not a doing.
RETRACT_WHY_DESCRIPTION = "a description, not a doing"
#: BRIEF 408: the row that retires an activity curiosity minted with 277's
#: OBJECT template. NOT in `EVENTS`, so nothing arms on it; the lifecycle row
#: of a real doing is not retracted, only the question it minted.
EVENT_RETIRE_QUESTION = "seen_activity.retire_question"
RETIRE_WHY_OBJECT_QUESTION = "object question on an activity"
#: Bumped when `is_null` or `is_not_activity` learns a wording, so the sweep
#: runs once more. 2: brief 397's not-activity class. 3: brief 408's
#: description class and the object-question retirement.
RETRACT_VERSION = 3
#: The curiosity's archive reason (`residents.DROP_KINDS`).
RETRACT_DROP_KIND = "retracted"
#: The curiosity's origin (`curiosity.add(origin=...)`), the old `--origin
#: activity`.
MINT_ORIGIN = "activity"
MINT_SALIENCE = 0.5

#: `activity_novelty.py:80`: two distinct observations confirm a sighting.
CONFIRM_COUNT = 2
#: `:78-79` (review 3.1): a pending phrase not seen again inside this is
#: dropped before counting, so a re-sighting after a gap restarts at one.
PENDING_TTL_S = 630.0
#: `:74`'s freshness bound on the observation: a doing older than this is not
#: what he is doing now. `room_now.doing` is already withheld past SEV's own
#: 75 s liveness bound at publish; the row can be older by the time it is read.
DOING_FRESH_S = 120.0
#: `:81-82`.
RETURNING_MIN_COUNT = 3
RETURNING_GAP_S = 14 * 86400.0
#: **BRIEF 484 (5): THE DAY'S CAPS ARE PRESSURE** (decisions 83 and 187;
#: were `:87-88`'s `EVENTS_PER_DAY` 8 and `MINTS_PER_DAY` 4, keyed to the
#: local date). Each surfaced event adds `EVENT_W`, each mint `MINT_W`, both
#: halving every `SURFACE_HL_S`, kept as `[{at}]` on the day row
#: (`EVENT_STAMPS`, `MINT_STAMPS`; never reset at the date). A sighting's want
#: is its confirmed count (a novel one, 2 at the least), a return's its prior
#: count (3 at the least). WORKING VALUES: a burst of two-sighting novelties
#: surfaces seven or eight and mints about four before it is held, as the caps
#: did, and an hour or three later it can surface again; a return clears
#: sooner. Nobody takes a sighting up, so neither has an answered half-life.
EVENT_W = 0.3
MINT_W = 0.6
SURFACE_HL_S = 3 * 3600.0
EVENT_STAMPS = "event_stamps"
MINT_STAMPS = "mint_stamps"
#: The terms' names where a hold is returned.
EVENT_BAR = "event_pressure"
MINT_BAR = "mint_pressure"
#: The alias memory (`canon.py`'s LRU, `ALIAS_CAP` 128).
ALIAS_CAP = 128
#: A phrase is at most this many content words; SEV's doing is one clause.
PHRASE_WORDS_MAX = 8
#: Kept on a row and in a question: the doing as SEV said it, clamped.
TEXT_CHARS = 160

#: THE THREE BARS. `ALIAS_BAR` is vote 1 and the canonicaliser: a phrase whose
#: content words are this contained in a known phrase's (`topics.score`, at
#: least two shared) IS that phrase. `CONTAIN_BAR` is vote 2, the same measure
#: at a looser bar; `STEM_BAR` is vote 3, Jaccard over crude stems, which is
#: the one that catches "reads a book" against "reading books" and a
#: one-word phrase against its inflection.
ALIAS_BAR = 0.75
CONTAIN_BAR = 0.5
STEM_BAR = 0.5

#: Judgments, one word each, for `/health.mind.activity.today`.
NOVEL = "novel"
RETURNING = "returning"
ROUTINE = "routine"
VETOED = "vetoed"
HELD = "held"
#: BRIEF 396: a doing that says nothing happened. Counted, never observed.
NULL = "null"
#: BRIEF 397: a doing whose subject is the camera, the view or the robot.
NOT_ACTIVITY = "not_activity"
#: BRIEF 408: a doing that is a description of a person.
DESCRIPTION = "refused_description"
TODAY_COUNTS = ("observed", "confirmed", NOVEL, RETURNING, ROUTINE, VETOED,
                HELD, "minted", NULL, NOT_ACTIVITY, DESCRIPTION)
#: BRIEF 408: the day row's all-time count of refused descriptions, never
#: reset at the date (the `today` counts are).
DESCRIPTION_TOTAL = "refused_description_total"
#: `/health.mind.seen_activity`, in order.
SEEN_ACTIVITY_HEALTH_FIELDS = ("refused_description", "refused_description_today")
#: BRIEF 397: `room_now.doing.class` as `perception/sev.py:DOING_CLASSES`
#: spells it (the brain and the mind never import perception).
DOING_CLASS_NULL = "none"
DOING_CLASS_NOT_ACTIVITY = "not_activity"
#: `/health.mind.activity`, in order.
HEALTH_FIELDS = ("phrases", "keys", "sightings", "unfolded_days", "pending",
                 "last_fold", "today", "confirm_count", "event_pressure",
                 "mint_pressure", "returning_gap_days", "returning_min_count",
                 "retracted")

_WORD = re.compile(r"[a-z0-9']+")

#: BRIEF 396: THE NULL CLASS, matched as language on the lowercased words
#: (SEV's own lesson for EVENT, `sev._NON_EVENT`: "the sentinel value has to be
#: matched as language"). A whole doing that is one of these says nothing;
#: `unknown` is the gist vocabulary's own null (`perception/gist.py`).
NULL_SENTINELS = frozenset({
    "none", "n/a", "na", "nothing", "nobody", "no one", "noone", "null", "nil",
    "unknown", "empty", "nothing much", "nothing happening", "nothing visible",
})
_NULL_WORD = re.compile(r"[a-z0-9/]+")
_NULL_PATTERNS = (
    #: It OPENS with a negation: "No activity observed.", "Nothing much",
    #: "Nobody is at the desk.", "There is no one in the room".
    re.compile(r"^(there (is|are|was|were) |theres |i (can )?see )?"
               r"(no|none|nothing|nobody|noone|not|n/a)\b"),
    #: It says the activity is absent, anywhere: "a static room, no visible
    #: activity", "activity not observed".
    re.compile(r"\b(no|zero) (\w+ ){0,2}(activity|activities|action|actions|movement|"
               r"motion|change|changes)\b"),
    re.compile(r"\b(activity|action|movement|motion|anyone|anybody|person|people) "
               r"(is |are |was |were )?not (observed|visible|seen|detected|present|"
               r"discernible|apparent)\b"),
    #: The empty room: "The room is empty.", "An empty office".
    re.compile(r"\b(room|scene|frame|office|desk|space|view) (is|appears|seems) "
               r"(to be )?(\w+ )?empty\b"),
    re.compile(r"^(an |the )?empty (room|scene|frame|office|desk|chair|space)\b"),
)


def null_words(text: Any) -> str:
    """The doing's words, lowercased, function words KEPT (the "no" that
    `normalise` drops is the whole sentence here)."""
    return " ".join(_NULL_WORD.findall(str(text or "").lower().replace("'", "")))


def is_null(text: Any) -> bool:
    """BRIEF 396: does this doing say that nothing is happening? Empty text is
    null. Matched before the phrase is made and before any vote."""
    words = null_words(text)
    if not words or words in NULL_SENTINELS:
        return True
    return any(p.search(words) for p in _NULL_PATTERNS)


#: BRIEF 397: THE CAMERA IS NOT AN ACTOR. `perception/sev.py:
#: NOT_ACTIVITY_PATTERNS`, declared again here because the mind never imports
#: perception; `tests/rules/test_397_doing_has_a_null_class.py` holds the two
#: tuples equal. Matched on `not_activity_words`; the object of a person's
#: action ("looking at the camera", "walks into the frame") is not matched.
NOT_ACTIVITY_PATTERNS: tuple[str, ...] = (
    r"^(the |a |my |this |our )?(robots? )?(camera|camera view|cameras view|view|"
    r"viewpoint|frame|lens|footage|robot)\b(?! (vacuum|vac|mower|toy|arm)\b)",
    r"^(slowly |slow |a slow |gently )?(pan|pans|panning|panned)\b",
    r"^(recording|showing|filming|capturing) (a |the )?(static |still |fixed |wide )?"
    r"(view|shot|scene|image|footage)\b",
    r"^(a |the )?(static|still|fixed|wide|slow) (view|shot|image|frame)\b",
    r"^i (am |was )?(turn|turning|move|moving|look|looking|glance|glancing|pan|"
    r"panning|tilt|tilting|rotate|rotating|shift|shifting|swivel|swiveling|scan|"
    r"scanning)\b",
)
_NOT_ACTIVITY = tuple(re.compile(p) for p in NOT_ACTIVITY_PATTERNS)
_NOT_ACTIVITY_WORD = re.compile(r"[a-z0-9]+")


def not_activity_words(text: Any) -> str:
    """Lowercased, apostrophes dropped, one space between words; the same
    function as perception's."""
    raw = str(text or "").lower().replace("'", "").replace("\u2019", "")
    return " ".join(_NOT_ACTIVITY_WORD.findall(raw))


def is_not_activity(text: Any) -> bool:
    """BRIEF 397: is this doing the camera, the view or the robot narrated as
    if a person did it?"""
    words = not_activity_words(text)
    return bool(words) and any(p.search(words) for p in _NOT_ACTIVITY)


#: BRIEF 408: A DESCRIPTION IS NOT A DOING. THE RULE: the doing OPENS with a
#: person noun phrase -- an optional determiner, at most four modifier words
#: (appearance, age, build: never a function word and never an -ing verb, so
#: "reading a book about a man" cannot reach its "man"), then a person noun.
#: Its subject is a described person, so it is a describer's sentence; any
#: doing after it ("... sits at a desk") is the predicate of a sentence ABOUT
#: someone, not the doing SEV's line asks for, and precision is kept over
#: recall here (an unknown is never novel). The brief's "no verb of doing"
#: clause is widened on the live rows: both person-subject rows the robot
#: minted (5020309 "A man with a beard and headphones is sitting at a desk,
#: looking at a screen.", 5068594 "A shirtless man ... sits at a desk.") carry
#: a verb after the description.
#:
#: Refused:     "a shirtless man with a beard", "A man in a grey hoodie.",
#:              "Bearded man wearing glasses", "a young woman in a red dress"
#: Not refused: "reading at the desk", "Holding a silver travel mug",
#:              "Talking to a man on the phone", "Using a computer mouse while
#:              wearing headphones."
#:
#: Matched on `not_activity_words` (lowercased, apostrophes dropped, so "a
#: man's jacket" reads "a mans jacket" and is not matched). Pronouns and
#: "someone" are not person nouns here: they carry no appearance.
DESCRIPTION_DETERMINERS = ("a", "an", "the", "one", "this", "that", "some", "another")
DESCRIPTION_PERSON_NOUNS = (
    "man", "men", "woman", "women", "person", "guy", "guys", "boy", "girl", "lady",
    "gentleman", "child", "kid", "adult", "individual", "figure", "teenager", "teen",
    "male", "female",
)
#: Words a modifier is never: they start a doing or a clause, not a description.
_DESCRIPTION_NOT_MODIFIER = frozenset({
    "with", "in", "on", "at", "of", "to", "for", "from", "by", "about", "into", "and",
    "or", "while", "is", "are", "was", "were", "his", "her", "their", "a", "an", "the",
})
DESCRIPTION_MODIFIERS_MAX = 4


def is_description(text: Any) -> bool:
    """BRIEF 408: is this doing a description of a person (the rule above)?"""
    words = not_activity_words(text).split()
    if words and words[0] in DESCRIPTION_DETERMINERS:
        words = words[1:]
    for i, word in enumerate(words[:DESCRIPTION_MODIFIERS_MAX + 1]):
        if word in DESCRIPTION_PERSON_NOUNS:
            return True
        if (word in _DESCRIPTION_NOT_MODIFIER or word.endswith("ing")
                or i >= DESCRIPTION_MODIFIERS_MAX):
            return False
    return False


def refused_why(text: Any) -> str | None:
    """The retraction's `why` for a doing no ledger should carry, or None."""
    if is_null(text):
        return RETRACT_WHY_NULL
    if is_not_activity(text):
        return RETRACT_WHY_NOT_ACTIVITY
    if is_description(text):
        return RETRACT_WHY_DESCRIPTION
    return None


def is_refused(text: Any) -> bool:
    """BRIEF 396, 397 and 408: null, not an activity, or a description."""
    return refused_why(text) is not None


#: BRIEF 408: both templates, so a reader reads the doing off either: the
#: pre-408 "<who> was seen <doing> for the first time." and `DOING_QUESTION`.
_MINT_SEEN = re.compile(r"\bwas (?:seen )?(.*?) for the first time\b",
                        re.IGNORECASE | re.DOTALL)
#: BRIEF 408: 277's OBJECT template, which the pre-408 `mint_question` wrote
#: for a doing. Spelled here only to RECOGNISE the rows it wrote.
OBJECT_QUESTION = "What is it, and what is it for?"


def is_object_question_mint(row: Mapping[str, Any]) -> bool:
    """BRIEF 408: an activity curiosity carrying the object template."""
    return (isinstance(row, Mapping) and str(row.get("origin") or "") == MINT_ORIGIN
            and OBJECT_QUESTION.lower() in str(row.get("question") or "").lower())


def is_null_mint(row: Mapping[str, Any]) -> bool:
    """BRIEF 396: is this curiosity row one this ledger minted from a null
    doing? Read off the row alone (its `mint_question` and its `about`), so a
    reader needs no ledger query. False for every other origin. BRIEF 397:
    a mint from camera narration answers True too (`is_refused`). BRIEF 408:
    and a mint from a description, or one asked with the OBJECT template
    (`is_object_question_mint`): no reader carries either shape, whether or
    not the sweep has retired it yet."""
    if not isinstance(row, Mapping) or str(row.get("origin") or "") != MINT_ORIGIN:
        return False
    if row.get("retracted_by") is not None or is_object_question_mint(row):
        return True
    seen = _MINT_SEEN.search(str(row.get("question") or ""))
    if seen is not None and is_refused(seen.group(1)):
        return True
    about = str(row.get("about") or "")
    if about.startswith("activity-"):
        phrase = about[len("activity-"):].replace("-", " ").strip()
        return (not phrase or phrase in NULL_SENTINELS or is_not_activity(phrase)
                or is_description(phrase))
    return False


# ------------------------------------------------------------------ phrases


def _content(token: str) -> str:
    from . import topics

    word = (token[:-2] if token.endswith("'s") else token).replace("'", "")
    return word if word in topics.words(word) else ""


def normalise(text: Any, *, actor: Any = "") -> str:
    """The doing's content words, in order, once each, the actor's name out.

    "Sitting at the desk, typing on a keyboard." -> "sitting desk typing
    keyboard". Order is kept (it is a phrase, and a question is minted from
    it); the actor's name is dropped because "Ryan is drinking" and "a person
    is drinking" are one activity.
    """
    name = {w for w in (_content(t) for t in _WORD.findall(str(actor or "").lower())) if w}
    out: list[str] = []
    for token in _WORD.findall(str(text or "").lower()):
        word = _content(token)
        if word and word not in name and word not in out:
            out.append(word)
        if len(out) >= PHRASE_WORDS_MAX:
            break
    return " ".join(out)


def _stem(word: str) -> str:
    for suffix, keep in (("ing", 3), ("ies", 3), ("es", 3), ("ed", 3), ("s", 3)):
        if word.endswith(suffix) and len(word) - len(suffix) >= keep:
            return word[: -len(suffix)]
    return word


def stems(phrase: str) -> set[str]:
    return {_stem(w) for w in phrase.split() if w}


def contain(a: str, b: str) -> float:
    from . import topics

    return topics.score(set(a.split()), set(b.split()))


def stem_jaccard(a: str, b: str) -> float:
    left, right = stems(a), stems(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def vote_canon(phrase: str, known: Mapping[str, Any]) -> bool:
    """Vote 1, at the first sighting: NEW when nothing known is this phrase."""
    return phrase not in known and not any(contain(phrase, k) >= ALIAS_BAR for k in known)


def vote_contain(phrase: str, known: Mapping[str, Any]) -> bool:
    """Vote 2: NEW when no known phrase shares its content words at `CONTAIN_BAR`."""
    return not any(k != phrase and contain(phrase, k) >= CONTAIN_BAR for k in known)


def vote_stem(phrase: str, known: Mapping[str, Any]) -> bool:
    """Vote 3: NEW when no known phrase shares its stems at `STEM_BAR`."""
    return not any(k != phrase and stem_jaccard(phrase, k) >= STEM_BAR for k in known)


#: Votes 2 and 3, asked at the confirm. Vote 1 rode the pending entry.
VOTES: tuple[Callable[[str, Mapping[str, Any]], bool], ...] = (vote_contain, vote_stem)


def nearest(phrase: str, known: Mapping[str, Any]) -> str | None:
    """The known phrase most like this one, or None when none is like it at all."""
    best, score = None, 0.0
    for k in known:
        s = max(contain(phrase, k), stem_jaccard(phrase, k))
        if s > score:
            best, score = k, s
    return best


def canonical(phrase: str, known: Mapping[str, Any], aliases: Mapping[str, str]) -> str:
    """The phrase a sighting is counted under: itself if known, else a
    remembered alias, else a known phrase at `ALIAS_BAR`, else itself."""
    if phrase in known:
        return phrase
    alias = aliases.get(phrase)
    if isinstance(alias, str) and alias in known:
        return alias
    for k in known:
        if contain(phrase, k) >= ALIAS_BAR:
            return k
    return phrase


# ------------------------------------------------------------------- the day


def _empty_day() -> dict[str, Any]:
    return {"v": STATE_VERSION, "last_doing_ts": "", "pending": {}, "days": {},
            "aliases": {}, "today": {"date": ""}}


def _empty_ledger() -> dict[str, Any]:
    return {"v": STATE_VERSION, "activities": {}, "folded_days": [], "last_fold": ""}


def entry_key(phrase: str, cell: str) -> str:
    return f"{phrase}@{cell}"


def _merge(into: dict[str, Any], entry: Mapping[str, Any]) -> None:
    """Fold one entry's sightings into another. Counts only grow."""
    count = int(entry.get("count") or 0)
    into["count"] = int(into.get("count") or 0) + count
    first, last = entry.get("first_seen"), entry.get("last_seen")
    if isinstance(first, (int, float)):
        into["first_seen"] = min(float(into.get("first_seen") or first), float(first))
    if isinstance(last, (int, float)):
        into["last_seen"] = max(float(into.get("last_seen") or last), float(last))
    who = dict(into.get("who") or {})
    for name, n in dict(entry.get("who") or {}).items():
        who[name] = int(who.get(name) or 0) + int(n or 0)
    into["who"] = who


def known(ledger: Mapping[str, Any], day: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """`{phrase: {count, first_seen, last_seen}}` over the ledger AND every
    bucket the ledger has not folded. PURE."""
    folded = set(ledger.get("folded_days") or ())
    #: BRIEF 396: a retracted phrase is not part of what is usual. Its
    #: sightings stay where they are; this table does not carry them.
    retracted = set(dict(day.get("retracted") or {}).get("phrases") or ())
    out: dict[str, dict[str, Any]] = {}
    entries = list(dict(ledger.get("activities") or {}).values())
    for date, bucket in dict(day.get("days") or {}).items():
        if date in folded:
            continue
        entries.extend(dict(bucket or {}).values())
    for entry in entries:
        if not isinstance(entry, Mapping) or not entry.get("phrase"):
            continue
        if str(entry["phrase"]) in retracted:
            continue
        agg = out.setdefault(str(entry["phrase"]), {"count": 0})
        _merge(agg, {k: entry.get(k) for k in ("count", "first_seen", "last_seen")})
    return out


def _today(day: dict[str, Any], date: str) -> dict[str, Any]:
    today = dict(day.get("today") or {})
    if today.get("date") != date:
        today = {"date": date}
    for k in TODAY_COUNTS:
        today[k] = int(today.get(k) or 0)
    day["today"] = today
    return today


def _who(actor: Any) -> str:
    if isinstance(actor, Mapping):
        return str(actor.get("name") or "")
    return ""


def _record(day: dict[str, Any], *, phrase: str, cell: str, date: str, now: float,
            count: int, who: str) -> str:
    """One confirmed sighting into today's bucket. Returns its key."""
    days = dict(day.get("days") or {})
    bucket = dict(days.get(date) or {})
    key = entry_key(phrase, cell)
    entry = dict(bucket.get(key) or {"phrase": phrase, "cell": cell, "count": 0})
    _merge(entry, {"count": count, "first_seen": now, "last_seen": now,
                   "who": {who: count} if who else {}})
    bucket[key] = entry
    days[date] = bucket
    day["days"] = days
    return key


#: BRIEF 408: THE ONE ACTIVITY QUESTION, in the robot's voice, about the
#: doing. Its wording lives here and nowhere else.
DOING_QUESTION = "{subject} was {doing} for the first time I've seen. What was that about?"


def _doing_words(text: str) -> str:
    """The doing as a clause after "was": its stop dropped, its first letter
    lowered unless the first word is an acronym ("TV ...")."""
    doing = text.strip().rstrip(".!?;:,").strip()
    first = doing.split(" ", 1)[0]
    if first and not (len(first) > 1 and first.isupper()):
        doing = doing[:1].lower() + doing[1:]
    return doing


def mint_question(text: str, who: str) -> str:
    """BRIEF 408: the doing question (`DOING_QUESTION`), never 277's object
    template. `who` is the subject as the people record spells it."""
    return DOING_QUESTION.format(subject=who or "Someone", doing=_doing_words(text))


def _subject(store: StoreLike, who: str) -> str:
    """The subject's name as the people record spells it. Never raises."""
    if not who:
        return ""
    try:
        from .people import display_name

        return str(display_name(store, who) or who)
    except Exception:  # noqa: BLE001 - a spelling never costs the mint
        return who


def raise_text(event: str, text: str, who: str, *, gap_days: float | None = None) -> str:
    """The trigger's reason in words: what the pass is told happened."""
    subject = who or "Someone"
    doing = text.rstrip(".")
    if event == EVENT_RETURNING and gap_days is not None:
        return (f"{subject} is doing something not seen for {int(gap_days)} days: "
                f"{doing}")
    return f"{subject} is doing something never seen here before: {doing}"


def _bar(day: Mapping[str, Any], field: str, weight: float, now: float) -> float:
    """BRIEF 484 (5): the pressure of the stamps in `field` at `now`."""
    return stamps_pressure(day.get(field), now=now, weight=weight, half_life=SURFACE_HL_S)


def _stamp(day: dict[str, Any], field: str, weight: float, now: float) -> None:
    """BRIEF 484 (5): one more act in `field`, the decayed ones dropped."""
    day[field] = stamps_add(day.get(field), now, now=now, weight=weight,
                            half_life=SURFACE_HL_S)


def _mint(store: StoreLike, text: str, who: str, phrase: str, *, now: float) -> str:
    """The curiosity, through curiosity's own writer. Returns its key or ""."""
    from .curiosity import add as add_curiosity

    try:
        out = add_curiosity(store, mint_question(text, _subject(store, who)), now=now,
                            about=f"activity-{phrase.replace(' ', '-')}",
                            resolve_via="ask him or watch", salience=MINT_SALIENCE,
                            origin=MINT_ORIGIN)
    except Exception:  # noqa: BLE001 - a mint is garnish; the sighting stands
        return ""
    return str(out.get("key") or "") if out.get("action") == "added" else ""


def tick(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ,
         room: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One observation of `room_now.doing`: confirm, judge, record. Never raises
    for a reading; returns `{reason, ...}` with what it did.

    Reasons: `no_doing`, `stale`, `same_doing`, `unreadable`, `pending`, and
    on a confirm the judgment (`novel`, `returning`, `routine`, `vetoed`).
    """
    from .rhythm import cell_key

    #: BRIEF 396: the retraction sweep, before anything else and whether or
    #: not anyone is in frame. One state read once it has run.
    try:
        retract_null(store, now)
    except Exception:  # noqa: BLE001 - a failed sweep never costs the observation
        log.warning("seen_activity: the null retraction failed", exc_info=True)
    room = read_room(store) if room is None else room
    doing = (room or {}).get("doing") if isinstance(room, Mapping) else None
    if not isinstance(doing, Mapping):
        return {"reason": "no_doing"}
    stamp = str(doing.get("ts") or "")
    #: BRIEF 396: an EMPTY text from a live describe is the null class too; a
    #: doing with no stamp is no observation at all.
    if not stamp and not str(doing.get("text") or "").strip():
        return {"reason": "no_doing"}
    seen_at = epoch(stamp)
    if seen_at is None or not 0.0 <= now - seen_at <= DOING_FRESH_S:
        return {"reason": "stale"}
    day = dict(read_state(store, DAY_STATE) or _empty_day())
    if stamp == day.get("last_doing_ts"):
        return {"reason": "same_doing"}
    date = local_date(now, tz)
    today = _today(day, date)
    day["last_doing_ts"] = stamp
    text = str(doing.get("text") or "").strip()[:TEXT_CHARS]
    #: BRIEF 397: THE BOUNDARY'S CLASS FIRST. Perception publishes a refused
    #: DOING as an empty text with its class; the text checks after it are
    #: the second line, for a reply the parser let through.
    kind = str(doing.get("class") or "")
    if kind == DOING_CLASS_NOT_ACTIVITY or (kind != DOING_CLASS_NULL
                                            and is_not_activity(text)):
        today[NOT_ACTIVITY] += 1
        write_state(store, DAY_STATE, day, writer=WRITER)
        return {"reason": NOT_ACTIVITY}
    #: BRIEF 396: THE LEDGER REFUSES THE EMPTY GIST, before the phrase is made
    #: and before any vote: never pending, confirmed, minted or returning.
    if kind == DOING_CLASS_NULL or is_null(text):
        today[NULL] += 1
        write_state(store, DAY_STATE, day, writer=WRITER)
        return {"reason": NULL}
    #: BRIEF 408: A DESCRIPTION OF A PERSON IS NOT A DOING, the same refusal:
    #: never pending, confirmed, minted, raised or returning.
    if is_description(text):
        today[DESCRIPTION] += 1
        day[DESCRIPTION_TOTAL] = int(day.get(DESCRIPTION_TOTAL) or 0) + 1
        write_state(store, DAY_STATE, day, writer=WRITER)
        return {"reason": DESCRIPTION}
    who = _who(doing.get("actor"))
    phrase = normalise(text, actor=who)
    if not phrase:
        write_state(store, DAY_STATE, day, writer=WRITER)
        return {"reason": "unreadable"}
    today["observed"] += 1
    ledger = read_state(store, LEDGER_STATE) or _empty_ledger()
    folded = set(ledger.get("folded_days") or ())
    #: THE BUCKETS THE LEDGER NOW CARRIES leave the day here -- moved, never
    #: deleted: `known` reads the ledger's copy from now on.
    day["days"] = {d: b for d, b in dict(day.get("days") or {}).items() if d not in folded}
    have = known(ledger, day)
    aliases = dict(day.get("aliases") or {})
    canon = canonical(phrase, have, aliases)
    if canon != phrase:
        aliases.pop(phrase, None)
        aliases[phrase] = canon
        while len(aliases) > ALIAS_CAP:
            aliases.pop(next(iter(aliases)))
        day["aliases"] = aliases

    pending = {k: v for k, v in dict(day.get("pending") or {}).items()
               if isinstance(v, Mapping) and now - float(v.get("ts") or 0.0) <= PENDING_TTL_S}
    #: A phrase nothing known matches may still be the one already PENDING in
    #: other words ("sitting desk typing" and "sitting desk typing keyboard"):
    #: it is counted toward that one, or two wordings of one doing never meet.
    if canon not in have and canon not in pending:
        canon = canonical(canon, pending, {})
    entry = dict(pending.get(canon) or {})
    if not entry:
        entry = {"count": 0, "first_ts": now, "new": vote_canon(canon, have),
                 "text": text, "who": who}
    entry["count"] = int(entry.get("count") or 0) + 1
    entry["ts"] = now
    if entry["count"] < CONFIRM_COUNT:
        pending[canon] = entry
        day["pending"] = pending
        write_state(store, DAY_STATE, day, writer=WRITER)
        return {"reason": "pending", "phrase": canon, "count": entry["count"]}
    pending.pop(canon, None)
    day["pending"] = pending
    today["confirmed"] += 1
    n_sight = max(int(entry["count"]), CONFIRM_COUNT)
    #: Attribution fail-closed, the old organ's: the name only when the first
    #: sighting carried the same one.
    who = who if who and entry.get("who") == who else ""
    cell = cell_key(now, tz=tz)
    out: dict[str, Any] = {"phrase": canon, "count": n_sight, "cell": cell}

    if canon not in have:
        votes = [bool(entry.get("new"))] + [vote(canon, have) for vote in VOTES]
        if not all(votes):
            #: VETOED: not confirmably new. Counted under the phrase it is most
            #: like, so the sighting is kept and unknown is never novel.
            near = nearest(canon, have) or canon
            today[VETOED] += 1
            _record(day, phrase=near, cell=cell, date=date, now=now, count=n_sight, who=who)
            write_state(store, DAY_STATE, day, writer=WRITER)
            return {**out, "reason": VETOED, "votes": votes, "as": near}
        key = _record(day, phrase=canon, cell=cell, date=date, now=now, count=n_sight,
                      who=who)
        bar = _bar(day, EVENT_STAMPS, EVENT_W, now)
        if float(n_sight) <= bar:
            today[HELD] += 1
            write_state(store, DAY_STATE, day, writer=WRITER)
            return {**out, "reason": NOVEL, "surfaced": False, "held_by": EVENT_BAR,
                    "pressure": round(bar, 4)}
        today[NOVEL] += 1
        _stamp(day, EVENT_STAMPS, EVENT_W, now)
        minted = ""
        mint_bar = _bar(day, MINT_STAMPS, MINT_W, now)
        if float(n_sight) > mint_bar:
            minted = _mint(store, text, who, canon, now=now)
            if minted:
                today["minted"] += 1
                _stamp(day, MINT_STAMPS, MINT_W, now)
        write_state(store, DAY_STATE, day, writer=WRITER)
        row = {"event": EVENT_NOVEL, "at": round(now, 3), "ts": iso(now), "phrase": canon,
               "cell": cell, "key": key, "text": text, "who": who or None,
               "count": n_sight, "votes": len(votes), "today": today[NOVEL] + today[RETURNING],
               "pressure": round(bar, 4), "minted": minted or None,
               **({} if minted else {"mint_held_by": MINT_BAR,
                                     "mint_pressure": round(mint_bar, 4)}),
               "reason": raise_text(EVENT_NOVEL, text, who)}
        row_id = append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
        return {**out, "reason": NOVEL, "surfaced": True, "row": row_id, "minted": minted}

    prior = have[canon]
    last = prior.get("last_seen")
    gap = now - float(last) if isinstance(last, (int, float)) else 0.0
    key = _record(day, phrase=canon, cell=cell, date=date, now=now, count=n_sight, who=who)
    if int(prior.get("count") or 0) >= RETURNING_MIN_COUNT and gap > RETURNING_GAP_S:
        bar = _bar(day, EVENT_STAMPS, EVENT_W, now)
        if float(prior.get("count") or 0) <= bar:
            today[HELD] += 1
            write_state(store, DAY_STATE, day, writer=WRITER)
            return {**out, "reason": RETURNING, "surfaced": False, "held_by": EVENT_BAR,
                    "pressure": round(bar, 4)}
        today[RETURNING] += 1
        _stamp(day, EVENT_STAMPS, EVENT_W, now)
        write_state(store, DAY_STATE, day, writer=WRITER)
        gap_days = round(gap / 86400.0, 2)
        row = {"event": EVENT_RETURNING, "at": round(now, 3), "ts": iso(now),
               "phrase": canon, "cell": cell, "key": key, "text": text, "who": who or None,
               "count": n_sight, "prior_count": int(prior.get("count") or 0),
               "gap_days": gap_days, "last_seen": iso(float(last)),
               "today": today[NOVEL] + today[RETURNING], "pressure": round(bar, 4),
               "reason": raise_text(EVENT_RETURNING, text, who, gap_days=gap_days)}
        row_id = append_ledger(store, LEDGER_SOURCE, row, writer=WRITER)
        return {**out, "reason": RETURNING, "surfaced": True, "row": row_id,
                "gap_days": gap_days}
    today[ROUTINE] += 1
    write_state(store, DAY_STATE, day, writer=WRITER)
    return {**out, "reason": ROUTINE}


# ------------------------------------------------------------ the retraction


def _lifecycle_rows(store: StoreLike) -> list[tuple[int, dict[str, Any]]]:
    """Every row this module wrote under `LEDGER_SOURCE`, oldest first. The
    source holds rhythm's deduped deviations and these: about a hundred."""
    import json as _json

    out: list[tuple[int, dict[str, Any]]] = []
    for row in store.query("ledger", where={"source": LEDGER_SOURCE}, order="id asc") or ():
        if not isinstance(row, Mapping) or str(row.get("writer") or "") != WRITER:
            continue
        body = row.get("json")
        if isinstance(body, str):
            try:
                body = _json.loads(body)
            except ValueError:
                continue
        if isinstance(body, Mapping) and isinstance(row.get("id"), int):
            out.append((int(row["id"]), dict(body)))
    return out


def _retire_curiosity(store: StoreLike, key: str, *, by: int, now: float,
                      why: str = RETRACT_WHY_NULL) -> bool:
    """Archive a minted curiosity as `retracted`, stamped with the
    retraction's id, through curiosity's own retirement (`curiosity.retire`,
    brief 408; the body this function held since 396). Returns whether it
    acted."""
    from .curiosity import retire

    return retire(store, key, now=now, by=by, why=why, kind=RETRACT_DROP_KIND)


def _object_question_mints(store: StoreLike) -> list[str]:
    """BRIEF 408: every activity curiosity, open or closed, still carrying the
    object template and not yet stamped by a retirement. Oldest key first."""
    from .residents import read_curiosities

    return sorted(k for k, r in read_curiosities(store)
                  if is_object_question_mint(r) and r.get("retracted_by") is None)


def retract_null(store: StoreLike, now: float) -> dict[str, Any]:
    """BRIEF 396: supersede every lifecycle row whose doing was null. BRIEF
    397: and every one whose doing was not an activity (`refused_why`).

    IDEMPOTENT AND VERSIONED: the day row's `retracted.v` says the sweep for
    this `RETRACT_VERSION` is done, so a later tick costs one state read. A
    row already superseded (a `seen_activity.retract` naming it) gets no
    second one; its curiosity is retired if it is not yet. Nothing is deleted
    and no row is edited: the original stays, the retraction is a new row, the
    curiosity is archived through its own writer, and the phrase goes on the
    day row's `retracted.phrases`, which `known` reads.

    Run from the tick, so the day row has its one writer.
    """
    day = dict(read_state(store, DAY_STATE) or _empty_day())
    mark = dict(day.get("retracted") or {})
    if int(mark.get("v") or 0) >= RETRACT_VERSION:
        return {"ran": False}
    phrases = set(mark.get("phrases") or ())
    rows_done = {str(k): v for k, v in dict(mark.get("rows") or {}).items()}
    retired = int(mark.get("curiosities") or 0)
    lifecycle = _lifecycle_rows(store)
    superseded = {int(b["retracts"]): rid for rid, b in lifecycle
                  if b.get("event") == EVENT_RETRACT and isinstance(b.get("retracts"), int)}
    wrote = 0
    for rid, body in lifecycle:
        why = refused_why(body.get("text")) if body.get("event") in EVENTS else None
        if why is None:
            continue
        phrase = str(body.get("phrase") or "")
        minted = str(body.get("minted") or "")
        by = superseded.get(rid)
        if by is None:
            by = append_ledger(store, LEDGER_SOURCE, {
                "event": EVENT_RETRACT, "at": round(now, 3), "ts": iso(now),
                "retracts": rid, "retracted_event": body.get("event"),
                "retracted_ts": body.get("ts"), "phrase": phrase or None,
                "key": body.get("key"), "text": body.get("text"),
                "minted": minted or None, "why": why,
                "v": RETRACT_VERSION}, writer=WRITER)
            if not isinstance(by, int):
                #: Not written: the sweep is NOT marked done, so it runs again.
                return {"ran": True, "error": "retract row not written"}
            wrote += 1
        rows_done[str(rid)] = by
        #: BRIEF 397: a not-activity row's phrase is the one the confirm
        #: counted it under, which can be a real phrase another describe
        #: pended; it leaves the usual-activity table only when it is itself
        #: refused. A null row's phrase always does (396).
        if phrase and (why == RETRACT_WHY_NULL or is_refused(phrase)):
            phrases.add(phrase)
        if minted and _retire_curiosity(store, minted, by=by, now=now, why=why):
            retired += 1
    #: BRIEF 408: THE OBJECT QUESTION ON AN ACTIVITY, retired through
    #: curiosity's own retirement with ONE ledger row each, AFTER the rows
    #: above (a description's mint is stamped by its retract row, not here).
    #: The lifecycle row of a real doing stands: only its question was wrong.
    questions = int(mark.get("questions") or 0)
    for key in _object_question_mints(store):
        by = append_ledger(store, LEDGER_SOURCE, {
            "event": EVENT_RETIRE_QUESTION, "at": round(now, 3), "ts": iso(now),
            "curiosity": key, "why": RETIRE_WHY_OBJECT_QUESTION,
            "v": RETRACT_VERSION}, writer=WRITER)
        if not isinstance(by, int):
            return {"ran": True, "error": "retire row not written"}
        if _retire_curiosity(store, key, by=by, now=now, why=RETIRE_WHY_OBJECT_QUESTION):
            questions += 1
    #: The vocabulary's own null phrases, wherever a sighting put them.
    for _key, entry in _all_entries(store, day):
        phrase = str(entry.get("phrase") or "")
        if phrase and phrase in NULL_SENTINELS:
            phrases.add(phrase)
    #: A pending null or not-activity doing (written before the refusal) can
    #: never confirm.
    day["pending"] = {k: v for k, v in dict(day.get("pending") or {}).items()
                      if not (isinstance(v, Mapping) and is_refused(v.get("text")))}
    day["retracted"] = {"v": RETRACT_VERSION, "phrases": sorted(phrases),
                        "rows": rows_done, "curiosities": retired,
                        "questions": questions, "at": iso(now)}
    write_state(store, DAY_STATE, day, writer=WRITER)
    out = {"ran": True, "rows": len(rows_done), "wrote": wrote, "retired": retired,
           "questions": questions, "phrases": len(phrases)}
    #: BRIEF 408: the sweep's one line, at the run that does the work.
    log.info("seen_activity: retraction v%d rows=%d wrote=%d curiosities=%d "
             "questions=%d phrases=%d", RETRACT_VERSION, out["rows"], wrote, retired,
             questions, out["phrases"])
    return out


def _all_entries(store: StoreLike, day: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    ledger = read_state(store, LEDGER_STATE) or _empty_ledger()
    out = [(k, v) for k, v in dict(ledger.get("activities") or {}).items()
           if isinstance(v, Mapping)]
    for bucket in dict(day.get("days") or {}).values():
        out.extend((k, v) for k, v in dict(bucket or {}).items() if isinstance(v, Mapping))
    return out


# ----------------------------------------------------------------- the night


def fold(ledger: Mapping[str, Any], day: Mapping[str, Any], *, through: str,
         before: str) -> tuple[dict[str, Any], list[str]]:
    """Fold every CLOSED bucket (`date < before`) up to `through` into the
    ledger. PURE. Returns `(ledger, folded_dates)`."""
    out = {**_empty_ledger(), **dict(ledger)}
    activities = {k: dict(v) for k, v in dict(out.get("activities") or {}).items()}
    done = list(out.get("folded_days") or [])
    folded: list[str] = []
    for date in sorted(dict(day.get("days") or {})):
        if date in done or date > through or date >= before:
            continue
        for key, entry in dict(day["days"][date] or {}).items():
            if not isinstance(entry, Mapping):
                continue
            into = activities.setdefault(
                key, {"phrase": entry.get("phrase"), "cell": entry.get("cell"), "count": 0})
            _merge(into, entry)
        done.append(date)
        folded.append(date)
    out["activities"] = activities
    out["folded_days"] = sorted(done)
    if folded:
        out["last_fold"] = folded[-1]
    return out, folded


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """Fold the day in. Model-free and deterministic, rhythm's shape.

    Reads the day row and writes ONLY the ledger row: the tick owns the day,
    and drops a bucket from it once this row says the bucket is folded.
    """
    import time as _time

    del digest
    now = _time.time() if now is None else now
    ledger = read_state(store, LEDGER_STATE) or _empty_ledger()
    day = read_state(store, DAY_STATE) or _empty_day()
    out, folded = fold(ledger, day, through=target_date.isoformat(),
                       before=local_date(now, tz))
    if folded:
        write_state(store, LEDGER_STATE, out, writer=WRITER)
    return {"ok": True, "date": target_date.isoformat(), "folded": folded,
            "keys": len(out.get("activities") or {})}


def health(store: StoreLike, now: float, *, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """`/health.mind.activity`: the ledger's size, the unfolded days, today's counts."""
    ledger = read_state(store, LEDGER_STATE) or _empty_ledger()
    day = read_state(store, DAY_STATE) or _empty_day()
    have = known(ledger, day)
    folded = set(ledger.get("folded_days") or ())
    today = dict(day.get("today") or {})
    if today.get("date") != local_date(now, tz):
        today = {"date": local_date(now, tz)}
    keys = set(dict(ledger.get("activities") or {}))
    for date, bucket in dict(day.get("days") or {}).items():
        if date not in folded:
            keys |= set(dict(bucket or {}))
    return {"phrases": len(have), "keys": len(keys),
            "sightings": sum(int(v.get("count") or 0) for v in have.values()),
            "unfolded_days": sorted(d for d in dict(day.get("days") or {}) if d not in folded),
            "pending": len(dict(day.get("pending") or {})),
            "last_fold": str(ledger.get("last_fold") or "") or None,
            "today": {"date": today["date"],
                      **{k: int(today.get(k) or 0) for k in TODAY_COUNTS}},
            "confirm_count": CONFIRM_COUNT,
            #: BRIEF 484 (5): the pressures now, where the caps were.
            "event_pressure": round(_bar(day, EVENT_STAMPS, EVENT_W, now), 4),
            "mint_pressure": round(_bar(day, MINT_STAMPS, MINT_W, now), 4),
            "returning_gap_days": RETURNING_GAP_S / 86400.0,
            "returning_min_count": RETURNING_MIN_COUNT,
            #: BRIEF 396: what the sweep superseded. Counts, never phrases.
            "retracted": _retracted_health(day)}


def _retracted_health(day: Mapping[str, Any]) -> dict[str, Any]:
    mark = dict(day.get("retracted") or {})
    return {"rows": len(dict(mark.get("rows") or {})),
            "curiosities": int(mark.get("curiosities") or 0),
            #: BRIEF 408: object questions on an activity, retired.
            "questions": int(mark.get("questions") or 0),
            "phrases": len(list(mark.get("phrases") or ())),
            "v": int(mark.get("v") or 0) or None}


def seen_activity_health(store: StoreLike, now: float, *,
                         tz: str = DEFAULT_TZ) -> dict[str, int]:
    """BRIEF 408: `/health.mind.seen_activity`: the refused descriptions, all
    time and today, off the day row. Counts, never phrases."""
    day = read_state(store, DAY_STATE) or _empty_day()
    today = dict(day.get("today") or {})
    n_today = int(today.get(DESCRIPTION) or 0) if today.get("date") == local_date(now, tz) else 0
    return {"refused_description": int(day.get(DESCRIPTION_TOTAL) or 0),
            "refused_description_today": n_today}


def register_faculties() -> None:
    """The nightly fold, deterministic, beside rhythm's (ORDER 98)."""
    from .nightly import Faculty, register

    register(Faculty(name="seen_activity_fold", run=nightly, timeout_s=60.0,
                     deps=(), tier="a", priority=2, order=98))


__all__ = [
    "CONFIRM_COUNT", "DAY_STATE", "DESCRIPTION", "DOING_QUESTION",
    "EVENTS", "EVENT_BAR", "EVENT_STAMPS", "EVENT_W", "EVENT_NOVEL", "EVENT_RETIRE_QUESTION",
    "EVENT_RETRACT", "EVENT_RETURNING", "HEALTH_FIELDS", "LEDGER_SOURCE",
    "LEDGER_STATE", "MINT_BAR", "MINT_STAMPS", "MINT_W", "NOT_ACTIVITY", "NOT_ACTIVITY_PATTERNS",
    "NULL", "OBJECT_QUESTION", "RETIRE_WHY_OBJECT_QUESTION", "RETRACT_VERSION",
    "RETRACT_WHY_DESCRIPTION", "RETRACT_WHY_NOT_ACTIVITY", "RETURNING_GAP_S", "RETURNING_MIN_COUNT",
    "SEEN_ACTIVITY_HEALTH_FIELDS", "SURFACE_HL_S", "fold", "health", "is_description",
    "is_not_activity", "is_null", "is_null_mint", "is_object_question_mint",
    "is_refused", "known", "mint_question", "nightly",
    "normalise", "refused_why", "register_faculties", "retract_null",
    "seen_activity_health", "tick",
]
