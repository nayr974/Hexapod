"""Brief 500: a subject it has just raised is harder to raise again.

Decision 189 (Ryan, 2026-11-16: "I do find it got fixated on one topic (magic
card sleeves) and kept bringing it up multiple times"). Step 0
(`bench/500/step0.md`): 17 lines on his sleeves since 2026-11-15 00:00Z,
offered by four different doors -- arrival greetings, curiosities and topics
about the sleeves, curiosities on OTHER things that the prompt steered onto
them, and the focus goal's own sleeve question in the prompt. No door priced
what another door had just said, so each one said it again.

THE MEASURE is the words a line says (`words`): content words of four letters
or more, a light stem (`sleeve`, `sleeves`, `sleeving` are one word), the
bracket tags (`[EMOTION:..]`) and his name out. Two texts are on one subject
when THE ONE MATCHER joins them (BRIEF 504: `match`); a turn of his is on a
subject by its one turn mode (BRIEF 508: `turn_on`); two questions for him
are one by it too (`same_question`).

THE RECORD is the conversation itself: every robot line in the live session
(`turns`, role `assistant`) and his turns there (`HIS_SOURCES`), read by
`lines_of` -- so a greeting, an unprompted remark and a reply all count, by
whatever door they came. A robot line is NOT the robot raising a subject when
the turn of his it answered was on it (`his_before`); his first turn after a
line, before the robot speaks again, is his TAKE-UP of it (`answered_at`);
any later turn of his on the subject is him raising it himself, and CLEARS
the line.

THE PRESSURE (`pressure_on`) is 477's shape for each line whose words meet an
offer's on the subject: `W_SUBJECT` at the line, halving every `SUBJECT_HL_S`
while he did not take it up and every `SUBJECT_ANSWERED_HL_S` from his
take-up; nothing from a cleared line. Decisions 83 and 187: no count and no
timer -- it is a term on the one gate's floor (`brain.social.moment.Gate.
decide`, held as `SUBJECT_BAR`), a strong want clears it, and an offer on a
different subject pays none, so the effect is variety and not silence.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from . import common as _common
from . import cooling
from .common import epoch
from .common import pressure as common_pressure

log = logging.getLogger("mind.subject")

#: WORKING VALUES (brief 500's DONE gives them). A fresh line on the subject
#: adds `W_SUBJECT` to the next spoken offer on it: over a finding's 9.0 plus
#: a full want's banked pressure against rung 4's floor, so it waits (at
#: 8.0; since 696 the floor is 5.0 and a full banked pressure, 8.656, just
#: clears it at gain 0). Ignored it
#: halves every 4 h (a sleeve line at 19:52Z still weighs 3 at 03:52Z);
#: taken up, every 30 min (477's said term falls the same way, 6x faster).
W_SUBJECT = 12.0
SUBJECT_HL_S = 4 * 3600.0
SUBJECT_ANSWERED_HL_S = 1800.0
#: A line's part under this is not read at all; the look-back is where a fresh
#: ignored line falls to it (about 32 h).
SUBJECT_PRUNE = 0.05
LOOKBACK_S = SUBJECT_HL_S * math.log2(W_SUBJECT / SUBJECT_PRUNE)
#: How many of the newest live-session turns one read takes (overheard rows
#: excluded by the query).
SCAN = 400
#: The term's name on the gate's decision (`held_by`, `subject_by`).
SUBJECT_BAR = "subject"
#: BRIEF 716: how much of a line `lines_of` keeps (the rule on his reply reads
#: it; the price row quotes it).
LINE_TEXT = 300

#: Whose turns are HIS: `common.HIS_SOURCES`, mind's half of
#: `brain.row_keys.HIS_TURN_SOURCES` (BRIEF 687: the one tuple, not a copy).
HIS_SOURCES: tuple[str, ...] = _common.HIS_SOURCES
ROLE_HIS = "user"
ROLE_ROBOT = "assistant"

#: BRIEF 504: a step's timing clause, which says when to ask and not what.
_TIMING_RE = re.compile(r"[,;]\s*(?:and\s+|but\s+|or\s+)?(?:when|once|next time)\b.*$",
                        re.I | re.S)
_TAG_RE = re.compile(r"\[[A-Z_]+:[^\]]*\]")
_WORD_RE = re.compile(r"[a-z][a-z0-9']+")
#: BRIEF 504: an acronym (VG, MTG), as `interests._ACRONYM_RE` reads one.
_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
_HIS_NAME_RE = re.compile(r"\bryan(?:'s|s)?\b", re.I)
#: Words that say nothing about WHAT is talked about: the curiosity and
#: cooling stop lists' kind, and the conversational filler a robot line is
#: full of. Kept to words of four letters or more (shorter ones never count).
_STOP = frozenset("""
about after again also always another anything around back been before being
better both came come comes coming could didn't does doesn't doing done down
each else even ever every find first from going gone good gotten have haven't
having here hey just keep kind know last like liked little look looked looking
made make many maybe mean more most much must need never next nice nothing
now okay once only other over pretty probably quite really right said same
says seem seems should since some something still such sure take tell than
that that's them then there these they thing things think this those though
time today tonight told very want wants wanted well went were what what's
when where which while will with without won't would yeah year years your
you're yours ask asks asked asking him his he's turn turns hold holds help
helps goes give gave show call start stop feel felt seen kept leave left move
used using bring brought talk talking mention found different identify
specific prefer prefers explore verify investigate engage learn check confirm
""".split())
#: BRIEF 504: short words a line may spell in capitals for emphasis, which are
#: not acronyms ("THE", "OK").
_SHORT_STOP = frozenset("""
an and are but can did for has her him his how its not now off our out she
the too was who why yes you ok oh no so to is it in on of at by or we me my
""".split())
_SUFFIXES = ("ings", "ing", "ies", "es", "ed", "s", "e")


def stem(word: str) -> str:
    """A light stem: `sleeves`, `sleeving`, `sleeve` -> `sleev`. Pure."""
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def words(text: object) -> frozenset[str]:
    """The stemmed content words of `text` (four letters or more, the bracket
    tags, his name and `_STOP` out). Pure.

    BRIEF 504: a possessive is its noun (`robot's` is `robot`), and an
    acronym the text spells (VG, MTG: a name a subject goes by) is a word
    however short, lowered, as interests' `content_words` keeps it."""
    raw = _HIS_NAME_RE.sub(" ", _TAG_RE.sub(" ", str(text or "")))
    out = {a.lower() for a in _ACRONYM_RE.findall(raw)}
    for found in _WORD_RE.findall(raw.lower()):
        w = found.removesuffix("'s").strip("'")
        if len(w) >= 4 and w not in _STOP:
            out.add(stem(w))
    kept = frozenset(w for w in out if w not in _STOP and w not in _SHORT_STOP)
    initials, phrases = _initials_of(raw, kept)
    return Words(kept, initials, phrases)


# ------------------------------------------ BRIEF 519: INITIALS ARE A NAME

#: **BRIEF 519: A SUBJECT AND ITS INITIALS ARE ONE SUBJECT.** "MTG" and
#: "Magic: The Gathering" are one subject by RULE, with no table of names. A
#: text's word set (`Words`) carries two things beside its words:
#:
#:   - `initials`: each token it spells that MAY be initials -- letters only,
#:     `INITIALS_MIN` letters or more (so two-letter chance matches are out),
#:     not a stop or short word ("THE", "AND"), and spelled in capitals
#:     ("MTG", a plural `s` dropped: "MTGs") or, in lowercase, with no vowel
#:     ("mtg"; a lowercase "matte" is a word and never initials);
#:   - `phrases`: for each run of CONSECUTIVE words in one sentence that
#:     begins and ends on a content word (`words`) and is `INITIALS_MIN` to
#:     `INITIALS_MAX` words long, its initials -- the first letter of EVERY
#:     word in the run, small words inside it counted ("Magic: The
#:     Gathering" is "mtg", since initialisms keep "the"; "Photos of Sunny
#:     Afternoons" is "posa", never "psa") -- and the run's content words.
#:
#: A token of one text that is the initials of a run of the other (and is not
#: itself a word of the other) joins them (`VIA_INITIALS`), on the token and
#: the run's content words. It is the matcher's LAST rule, so a pair any
#: earlier rule joined answers as before.
INITIALS_MIN = 3
INITIALS_MAX = 8
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9']*")
_SENTENCE_RE = re.compile(r"[.!?;\n]+")
#: A token in lowercase with a vowel (a, e, i, o, u, y) is a word ("matte"),
#: never initials.
_VOWEL_RE = re.compile(r"[aeiouy]", re.I)


class Words(frozenset):
    """BRIEF 519: a text's content words (a frozenset, compared and hashed as
    one) carrying the initials it spells and the initials of its runs
    (`_initials_of`). `union` keeps both; a plain set operation drops them,
    which costs only the initials rule."""

    initials: frozenset[str]
    phrases: Mapping[str, tuple[str, ...]]

    def __new__(cls, items: Iterable[str] = (), initials: Iterable[str] = (),
                phrases: Mapping[str, tuple[str, ...]] | None = None) -> Words:
        self = super().__new__(cls, items)
        self.initials = frozenset(initials)
        self.phrases = dict(phrases or {})
        return self

    def __reduce__(self) -> Any:
        return (Words, (frozenset(self), self.initials, self.phrases))


def _initials_of(raw: str, kept: frozenset[str]) -> tuple[frozenset[str],
                                                         dict[str, tuple[str, ...]]]:
    """BRIEF 519: the tokens of `raw` that may be initials, and the initials
    of its content-word runs (with each run's content words). Pure."""
    initials: set[str] = set()
    phrases: dict[str, tuple[str, ...]] = {}
    for sentence in _SENTENCE_RE.split(raw):
        tokens = [t.removesuffix("'s").strip("'") for t in _TOKEN_RE.findall(sentence)]
        tokens = [t for t in tokens if t]
        heads: list[str | None] = []
        for token in tokens:
            low = token.lower()
            bare = token[:-1] if token.endswith("s") and token[:-1].isupper() else token
            if (bare.isalpha() and len(bare) >= INITIALS_MIN
                    and bare.lower() not in _STOP and bare.lower() not in _SHORT_STOP
                    and (bare.isupper() or not _VOWEL_RE.search(bare))):
                initials.add(bare.lower())
            word = low if _ACRONYM_RE.fullmatch(token) else stem(low)
            heads.append(word if word in kept else None)
        for i, first in enumerate(heads):
            if first is None:
                continue
            for j in range(i + INITIALS_MIN - 1, min(len(tokens), i + INITIALS_MAX)):
                if heads[j] is None:
                    continue
                letters = "".join(t[0].lower() for t in tokens[i:j + 1])
                found = sorted({h for h in heads[i:j + 1] if h})
                phrases.setdefault(letters, tuple(found))
    return frozenset(initials), phrases


def union(*sets: Iterable[str]) -> Words:
    """BRIEF 519: the union of word sets, keeping each one's initials and
    runs (`Words`). Pure."""
    items: set[str] = set()
    initials: set[str] = set()
    phrases: dict[str, tuple[str, ...]] = {}
    for one in sets:
        items |= set(one)
        initials |= set(getattr(one, "initials", ()) or ())
        for letters, found in (getattr(one, "phrases", None) or {}).items():
            phrases.setdefault(letters, found)
    return Words(items, initials, phrases)


def _by_initials(x: Iterable[str], y: Iterable[str]) -> Match:
    """BRIEF 519: a token of one set that is the initials of a run of the
    other's, the token itself no word of the other. Pure."""
    for one, other in ((x, y), (y, x)):
        runs = getattr(other, "phrases", None) or {}
        for token in sorted(getattr(one, "initials", ()) or ()):
            if token in runs and token not in other:
                return Match(tuple(sorted({token, *runs[token]})), VIA_INITIALS)
    return Match()


def shared(a: Iterable[str], b: Iterable[str]) -> frozenset[str]:
    """The content words two word sets share. Pure."""
    return frozenset(a) & frozenset(b)


#: **BRIEF 506 (2): A SHORT ASSENT IS A TAKE-UP.** Decision 191 (Ryan: "When I
#: replied yeah it should have counted as engaging and the subject continue").
#: A turn of his that names nothing (no content word, `words`; his name and
#: the robot's are not words) and does not refuse -- "yeah", "mm-hm", "go on",
#: "why?", "what?", "okay" -- is him taking up the line before it: its
#: subject is the line's (`lines_of`), so the robot's answer to it is a reply
#: on the subject he took up and not a second raise.
_ROBOT_NAME_RE = re.compile(r"\breachy\b", re.I)
_REFUSE_RE = re.compile(r"\b(?:no|nope|nah|not|stop|enough|later|never|shut|quiet|"
                        r"don'?t|leave)\b", re.I)


def assents(text: object) -> bool:
    """BRIEF 506 (2): is `text` a short assent -- something said, naming
    nothing (`words` empty once the robot's name is out), refusing nothing?
    Pure."""
    raw = " ".join(str(text or "").split())
    if not raw or _REFUSE_RE.search(raw):
        return False
    return not words(_ROBOT_NAME_RE.sub(" ", raw))


def same_question(a: object, b: object, lexicon: Lexicon | None = None) -> Match:
    """BRIEF 500 (2) -> 504: two questions for him on one subject: `match`
    over what each asks, its timing clause (", when the conversation turns to
    ...") left out, so two questions that only wait for the same moment are
    not one. The match (falsy: two questions). Pure."""
    return match(_TIMING_RE.sub("", str(a or "")), _TIMING_RE.sub("", str(b or "")),
                 lexicon)


# ------------------------------------------ BRIEF 504: ONE SUBJECT MATCHER

#: **BRIEF 504: ONE FUNCTION SAYS WHETHER TWO TEXTS ARE ON ONE SUBJECT**
#: (`match`, over word sets `match_words`), and 479's cites
#: (`goals.matched_turn`), the interest merge and feed (`interests.
#: same_subject`, `subject_entry`), 500's pressure and `asked_by`
#: (`pressure_on`, `same_question`) and 502's grouping (`blocks._Sieve`) all
#: call it. It is stricter than one shared word, in this order:
#:
#:   1. the same words (`VIA_SAME`: "Roon" and "roon");
#:   2. `MATCH_MIN_SHARED` shared content words (`VIA_SHARED`);
#:   3. ONE shared word that is DISTINCTIVE for this store (`VIA_DISTINCT`,
#:      `Lexicon.distinctive`): carried by an interest or a recent subject
#:      (a name the store holds), and by no more than `DISTINCT_MAX` of the
#:      store's subjects (its live goals, live interests and recent subjects,
#:      each counted once). "card" on four of them spans subjects; "brand" and
#:      "robot" no interest names; his name is never a content word;
#:   4. an ALIAS the store holds (`VIA_ALIAS`): an interest's merged names
#:      (an entry faded `merged_into` it), one text carrying one of its names
#:      and the other another;
#:   5. INITIALS (`VIA_INITIALS`, BRIEF 519): a token of one text that is the
#:      initials of a run of the other's consecutive words ("MTG" and "Magic:
#:      The Gathering"), by rule (`Words`), never a table of names.
#:
#: Plural, possessive and case do not matter (`words`). It answers with the
#: words it matched on (`Match.words`), which each caller writes on its row.
#: No model call: it runs inside the gate.
MATCH_MIN_SHARED = 2
DISTINCT_MAX = 2
VIA_SAME = "same"
VIA_SHARED = "shared"
VIA_DISTINCT = "distinctive"
VIA_ALIAS = "alias"
#: BRIEF 519: rule 5, a token and the run of words it is the initials of.
VIA_INITIALS = "initials"
#: BRIEF 508: the turn mode's one extra rule -- every word of the shorter
#: text is in the longer (`turn_on_words`).
VIA_WITHIN = "within"
#: The state rows the store's lexicon is read from.
GOALS_STATE = "mind.goals"
INTERESTS_STATE = "mind.interests"
_OPEN_GOALS = ("active", "paused")


@dataclass(frozen=True)
class Match:
    """What `match` found: the words it joined on (empty: two subjects), how
    (`via`), and for an alias the interest whose names joined them."""

    words: tuple[str, ...] = ()
    via: str = ""
    alias: str = ""

    def __bool__(self) -> bool:
        return bool(self.words)

    def record(self) -> dict[str, Any]:
        """The match as a row member: `{words, via}` (and `alias`)."""
        out: dict[str, Any] = {"words": list(self.words), "via": self.via}
        if self.alias:
            out["alias"] = self.alias
        return out


@dataclass(frozen=True)
class Lexicon:
    """BRIEF 504: what this store says about its words. `carried`: how many of
    its subjects carry each word; `named`: the words an interest or a recent
    subject carries; `names`: `(topic, its names' word sets)` for each
    interest with a merged name. Built by `lexicon_from`; empty, it knows no
    distinctive word and no alias, so only rules 1 and 2 join."""

    carried: Mapping[str, int] = field(default_factory=dict)
    named: frozenset[str] = frozenset()
    names: tuple[tuple[str, tuple[frozenset[str], ...]], ...] = ()
    subjects: int = 0

    def distinctive(self, word: str) -> bool:
        return word in self.named and 1 <= int(self.carried.get(word, 0)) <= DISTINCT_MAX

    def record(self) -> dict[str, Any]:
        """The lexicon as plain data (a bench's or a row's)."""
        return {"subjects": self.subjects,
                "distinctive": sorted(w for w in self.named if self.distinctive(w)),
                "carried": dict(sorted(self.carried.items())),
                "aliases": {t: [sorted(n) for n in ns] for t, ns in self.names}}


EMPTY = Lexicon()


def lexicon_from(goals_state: Mapping[str, Any] | None = None,
                 interests_state: Mapping[str, Any] | None = None) -> Lexicon:
    """BRIEF 504: the store's lexicon from its `mind.goals` and
    `mind.interests` rows. Its subjects are each live (active or paused)
    goal's title with its `subject`, each live interest's topic (not one
    merged into another) and each recent subject (`themes`, the topics his
    turns carried in the last days), one count per distinct word set. Pure."""
    subjects: dict[frozenset[str], bool] = {}

    def _add(text: object, *, named: bool) -> None:
        got = words(text)
        if got:
            subjects[got] = subjects.get(got, False) or named

    goals_state = goals_state if isinstance(goals_state, Mapping) else {}
    for goal in goals_state.get("goals") or ():
        if not isinstance(goal, Mapping) or goal.get("enrichment"):
            continue
        if str(goal.get("status") or "active") not in _OPEN_GOALS:
            continue
        _add(f"{goal.get('title') or ''} {goal.get('subject') or ''}", named=False)
    interests_state = interests_state if isinstance(interests_state, Mapping) else {}
    entries = [e for e in (interests_state.get("interests") or ()) if isinstance(e, Mapping)]
    by_topic = {_key(e.get("topic")): e for e in entries if _key(e.get("topic"))}
    aliases: dict[str, list[frozenset[str]]] = {}
    for entry in entries:
        #: BRIEF 550: a forgotten person's entry (`interests.FORGOTTEN_FIELD`,
        #: spelled here because `subject` imports no engine) lends the
        #: matcher no alias, whatever is left on it.
        if entry.get("forgotten"):
            continue
        #: TOPIC PAGES (3.5): the other words a subject goes by, as its
        #: nightly card writer named them (`names`, each grounded in a row;
        #: `page_cards.accept_names`), feed the SAME alias rule as a merged
        #: name: "the stand-up" can reach "his work". One speller. BRIEF 550:
        #: a merged entry's names go to the page it was merged into.
        others = [w for w in (words(n) for n in (entry.get("names") or ())) if w]
        into = entry.get("merged_into")
        if into:
            target = _merged_end(by_topic, entry)
            mine = words(entry.get("topic"))
            if target is not None:
                held = aliases.setdefault(str(target.get("topic") or ""), [])
                held.extend([mine, *others] if mine else others)
            continue
        if str(entry.get("status") or "active") == "active":
            _add(entry.get("topic"), named=True)
        if others:
            aliases.setdefault(str(entry.get("topic") or ""), []).extend(others)
    for slot in (interests_state.get("themes") or {}).values():
        if isinstance(slot, Mapping):
            _add(slot.get("topic"), named=True)
    carried: dict[str, int] = {}
    named: set[str] = set()
    for got, is_named in subjects.items():
        for w in got:
            carried[w] = carried.get(w, 0) + 1
        if is_named:
            named |= got
    names = []
    for topic, extra in sorted(aliases.items()):
        own = words(topic)
        sets = tuple(dict.fromkeys(s for s in (own, *extra) if s))
        if len(sets) >= 2:
            names.append((topic, sets))
    return Lexicon(carried=carried, named=frozenset(named), names=tuple(names),
                   subjects=len(subjects))


def _key(topic: object) -> str:
    return " ".join(sorted(words(topic))) or " ".join(str(topic or "").lower().split())


def _merged_end(by_topic: Mapping[str, Mapping[str, Any]],
                entry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The entry `entry` was merged into, followed to the end (as
    `interests._merged_target`), or None when it is not held."""
    seen: set[int] = set()
    target: Mapping[str, Any] | None = None
    while entry.get("merged_into") and id(entry) not in seen:
        seen.add(id(entry))
        nxt = by_topic.get(_key(entry.get("merged_into")))
        if nxt is None or nxt is entry:
            break
        target = entry = nxt
    return target


def lexicon(store: Any, *, goals_state: Mapping[str, Any] | None = None,
            interests_state: Mapping[str, Any] | None = None) -> Lexicon:
    """BRIEF 504: the store's lexicon, its two rows read (`common.read_state`)
    unless handed. Never raises: a store that cannot be read knows no
    distinctive word, and only two shared words join."""
    from .common import read_state

    try:
        goals_row = goals_state if goals_state is not None else read_state(store, GOALS_STATE)
        interests_row = (interests_state if interests_state is not None
                         else read_state(store, INTERESTS_STATE))
        return lexicon_from(goals_row, interests_row)
    except Exception:  # noqa: BLE001 - a lexicon never costs a decision
        log.warning("subject: the store's lexicon could not be read", exc_info=True)
        return EMPTY


def as_lexicon(value: object) -> Lexicon:
    """A `Lexicon`, or `EMPTY` for anything else. Pure."""
    return value if isinstance(value, Lexicon) else EMPTY


def match_words(a: Iterable[str], b: Iterable[str],
                lexicon: Lexicon | None = None) -> Match:
    """BRIEF 504: are two word sets (`words`) on one subject? The rules
    above, in order; the words matched, or an empty `Match`. Pure."""
    if not isinstance(a, frozenset):
        a = frozenset(a)
    if not isinstance(b, frozenset):
        b = frozenset(b)
    x, y = frozenset(a), frozenset(b)
    if not x or not y:
        #: BRIEF 519: a text whose only word is a lowercase token ("mtg") is
        #: still its initials.
        return _by_initials(a, b) if (x or y) else Match()
    common = x & y
    if x == y:
        return Match(tuple(sorted(common)), VIA_SAME)
    if len(common) >= MATCH_MIN_SHARED:
        return Match(tuple(sorted(common)), VIA_SHARED)
    lex = lexicon if isinstance(lexicon, Lexicon) else EMPTY
    rare = tuple(sorted(w for w in common if lex.distinctive(w)))
    if rare:
        return Match(rare, VIA_DISTINCT)
    for topic, names in lex.names:
        in_x = [n for n in names if n <= x]
        in_y = [n for n in names if n <= y]
        if in_x and in_y and any(n != m for n in in_x for m in in_y):
            joined = frozenset().union(*in_x, *in_y)
            return Match(tuple(sorted(joined)), VIA_ALIAS, topic)
    return _by_initials(a, b)


def match(a: object, b: object, lexicon: Lexicon | None = None) -> Match:
    """BRIEF 504: THE ONE MATCHER. Are two short texts on one subject, and on
    what words? `match_words` over their `words`. Pure."""
    return match_words(words(a), words(b), lexicon)


# ------------------------------------- BRIEF 508: A TURN AGAINST A SUBJECT

#: **BRIEF 508: THE MATCHER'S ONE TURN MODE.** A turn of his (a long text)
#: against a subject (a short one: a goal's title and `subject`, a held item,
#: a line's words), or the other way round: `match_words`, or EVERY word of
#: the shorter is in the longer (`VIA_WITHIN`: "I was playing music through
#: Roon" is on "Roon", and "which plants are these?" on "Learn the names of
#: the plants", in a store where neither word is distinctive). 500's
#: pressure read his turns half this way (its `_his_on`: the subject inside
#: the turn); now it, 500 (3)'s goal line and 502's held tail (`turn_on`)
#: and 506's `own_line.carried` share it. Was, for `turn_on`: one shared
#: content word.


def turn_on_words(said: Iterable[str], about: Iterable[str],
                  lexicon: Lexicon | None = None) -> Match:
    """BRIEF 508: is a turn (its `words`) on a subject (its `words`)? The
    words matched, or an empty `Match`. Pure."""
    if not isinstance(said, frozenset):
        said = frozenset(said)
    if not isinstance(about, frozenset):
        about = frozenset(about)
    mine, subject = frozenset(said), frozenset(about)
    if not mine or not subject:
        return _by_initials(said, about) if (mine or subject) else Match()
    found = match_words(said, about, lexicon)
    if found:
        return found
    small, large = (subject, mine) if len(subject) <= len(mine) else (mine, subject)
    if small <= large:
        return Match(tuple(sorted(small)), VIA_WITHIN)
    return Match()


def turn_on(turn: object, *subjects: object, lexicon: Lexicon | None = None) -> Match:
    """BRIEF 500 (3) -> 508: is a turn on the subject named by `subjects` (a
    goal's title and its `subject`, a held item)? `turn_on_words` over their
    `words` with the store's `lexicon`. Pure."""
    if not subjects:
        return Match()
    return turn_on_words(words(turn), union(*(words(s) for s in subjects)), lexicon)


# ------------------------------------- BRIEF 870: A PAGE BY WHAT IT IS CALLED

#: **BRIEF 870: A WHOLE PHRASE, NOT A SHARED WORD.** A turn draws a page only
#: when it says one of the page's phrases WHOLE (its name, or a `said_as`
#: phrase its card wrote): the phrase's words, in order and next to each
#: other, in the turn. Both sides are keyed alike (`phrase_key`): lowercased,
#: a possessive its noun, the short function words (`_SHORT_STOP`: "the",
#: "of") out on both sides, each word stemmed to a fixed point (`stem` twice,
#: so "octopus" and "octopuses" key alike). Pure.
_PHRASE_RE = re.compile(r"[a-z0-9]+(?:['’][a-z]+)?")


def phrase_key(text: object) -> tuple[str, ...]:
    """BRIEF 870: `text`'s words as a phrase is matched on. Pure."""
    raw = _TAG_RE.sub(" ", str(text or "")).lower()
    out: list[str] = []
    for found in _PHRASE_RE.findall(raw):
        w = found.replace("’", "'").removesuffix("'s").strip("'")
        if not w or w in _SHORT_STOP:
            continue
        out.append(stem(stem(w)))
    return tuple(out)


def said_grams(turn: object, longest: int) -> frozenset[tuple[str, ...]]:
    """BRIEF 870: every run of up to `longest` consecutive keyed words of
    `turn` (`phrase_key`): a phrase is said whole when its key is one. Pure."""
    key = phrase_key(turn)
    n = max(0, int(longest))
    return frozenset(key[i:i + k] for k in range(1, n + 1) for i in range(len(key) - k + 1))


# ---------------------------------------------------------------- the lines


def lines_of(turns: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The robot's lines from a run of turns, oldest first, each `{at, words,
    his_before, answered_at, later, later_from}`. Pure.

    `turns` are `{ts|at, role, source, text}` in conversation order. A robot
    line keeps the words of the turn of his it answered (`his_before`, the
    newest turn of his before it with no robot line between) so the subjects
    HE raised are not counted against it; `answered_at` is his first turn
    after it before the robot speaks again; his turns after that
    (`later[later_from:]`, each `(at, words)`) are him raising it himself,
    and any one of them on the subject clears the line.
    """
    out: list[dict[str, Any]] = []
    #: His turns, in order, shared by every line: a line reads the ones from
    #: its own index on (`later_from`), so no list is copied per line.
    his: list[tuple[float, frozenset[str]]] = []
    his_open: frozenset[str] = frozenset()
    pending: dict[str, Any] | None = None
    for turn in turns:
        at = _at(turn)
        if at is None:
            continue
        role, source = str(turn.get("role") or ""), str(turn.get("source") or "")
        said = words(turn.get("text"))
        if role == ROLE_ROBOT:
            if not said:
                continue
            pending = {"at": at, "words": said, "his_before": his_open,
                       "answered_at": None, "later": his, "later_from": len(his),
                       #: BRIEF 716: the line's own id and words, for the
                       #: meaning table's join and the rule on his reply.
                       "id": turn.get("id"), "text": str(turn.get("text") or "")[:LINE_TEXT]}
            out.append(pending)
            his_open = frozenset()
            continue
        if role != ROLE_HIS or source not in HIS_SOURCES:
            continue
        #: **BRIEF 716 (b): A REBUKE IS NOT A TAKE-UP.** His challenge of the
        #: line ("When did you ask that?"), a denial, "you already said that",
        #: or a bare assent to a confession (`cooling.not_taken_up`) neither
        #: takes the line up (its weight keeps the ignored half-life) nor is
        #: him raising the subject himself (it clears nothing).
        if pending is not None and cooling.not_taken_up(turn.get("text"), pending["text"]):
            his_open = frozenset()
            continue
        his_open_before = his_open
        #: BRIEF 506 (2): a short assent says the line's subject back (and a
        #: second one keeps the first's), so what answers it is a reply.
        his_open = said
        if assents(turn.get("text")):
            his_open = pending["words"] if pending is not None else his_open_before
        if pending is not None:
            #: His take-up: not one of the turns that can clear it.
            pending["answered_at"] = at
            pending["later_from"] = len(his) + 1
        his.append((at, said))
        pending = None
    return out


def _at(turn: Mapping[str, Any]) -> float | None:
    raw = turn.get("at")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    return epoch(turn.get("ts"))


def pressure_on(lines: Sequence[Mapping[str, Any]], offer: Iterable[str], *,
                now: float, lexicon: Lexicon | None = None) -> tuple[float, list[str]]:
    """BRIEF 500 (1): `(pressure, the shared words)` that what it has said
    leaves on an offer whose content words are `offer`. Pure.

    A line counts when it is on the offer's subject (BRIEF 504: `match_words`
    with the store's `lexicon`); its subject is the words matched. It counts
    for nothing when the turn of his it answered was on that subject (he
    raised it) or when a turn of his after his take-up is (he raised it again
    himself), by the same matcher. Otherwise
    `common.pressure` at `W_SUBJECT`: `SUBJECT_HL_S` ignored,
    `SUBJECT_ANSWERED_HL_S` from his take-up.

    BRIEF 650: the two halves below, unchanged in what they answer: the
    MATCHING (`subject_matches`, every line against the offer, the cost) and
    the AGEING (`pressure_from`, arithmetic on what matched, at `now`).
    """
    want = offer if isinstance(offer, frozenset) else frozenset(offer)
    if not want:
        return 0.0, []
    return pressure_from(subject_matches(lines, want, lexicon=lexicon), now=now)


#: BRIEF 650: one matched line of `subject_matches`: `(at, answered_at,
#: subject, cleared_at)` -- the line's instant, his take-up's (or None), the
#: words it matched the offer on, and the first instant a later turn of his
#: raised that subject himself (or None).
SubjectMatch = tuple[float, float | None, frozenset[str], float | None]


def subject_matches(lines: Sequence[Mapping[str, Any]], offer: Iterable[str], *,
                    lexicon: Lexicon | None = None) -> list[SubjectMatch]:
    """BRIEF 650: the lines on the offer's subject that he did not raise, as
    `pressure_on` matches them, with no instant in them: each line's
    `SubjectMatch`, oldest first. Every line is matched (no cap, decisions 83
    and 187). Pure, and the same for any `now`, so the gate matches once per
    set of lines -- on the moment's worker thread, ahead of its tick
    (`brain.social.moment.Gate.ahead_of_tick`) -- and only ages it after."""
    want = offer if isinstance(offer, frozenset) else frozenset(offer)
    if not want:
        return []
    out: list[SubjectMatch] = []
    for line in lines:
        found = match_words(line.get("words") or (), want, lexicon)
        if not found:
            continue
        subject = frozenset(found.words)
        if turn_on_words(line.get("his_before") or (), subject, lexicon):
            continue
        later = (line.get("later") or [])[int(line.get("later_from") or 0):]
        cleared = min((float(at) for at, said in later
                       if turn_on_words(said, subject, lexicon)), default=None)
        answered = line.get("answered_at")
        out.append((float(line["at"]), float(answered) if answered is not None else None,
                    subject, cleared))
    return out


def pressure_from(matches: Iterable[SubjectMatch], *, now: float) -> tuple[float, list[str]]:
    """BRIEF 650: `pressure_on`'s answer at `now` from `subject_matches`: a
    line he raised again by `now` counts for nothing, his take-up counts from
    its instant once it is past. Arithmetic only: no word is matched. Pure."""
    total, named = 0.0, set()
    for at, answered, subject, cleared in matches:
        if cleared is not None and cleared <= now:
            continue
        part = common_pressure(at, now=now, weight=W_SUBJECT,
                               half_life=SUBJECT_HL_S,
                               answered_at=(answered if answered is not None
                                            and answered <= now else None),
                               answered_half_life=SUBJECT_ANSWERED_HL_S)
        if part < SUBJECT_PRUNE:
            continue
        total += part
        named |= subject
    return total, sorted(named)


# ------------------------------------------- BRIEF 716 (a): THE SUBJECT IS ITS MEANING
#
# 11-30 22:24Z the robot said "I asked you straight whether the head wobbles
# bother you" (an item of origin `connect`) and 12-01 01:09Z "I said a thing a
# while back about my head wobbling ... I made the whole thing up" (a
# curiosity of the asked route): two records, two cooling keys, two families,
# nothing joining them but what they were about. The words matcher above
# joins two texts on two shared content words; a line in other words on the
# same subject shares one or none. So a spoken line's subject is ALSO its
# meaning: 707's embedder (bge-small, in process) embeds each spoken line of
# the live session and each open agenda item's own line OFF THE VOICE PATH
# (`brain.mind_loop.said_meaning`, on the inner life's minute tick, beside
# 707's `taste_new`), and the pairs at or over `MEANING_BAR` are kept here by
# the item's ref. The gate reads them as subject matches of today's weight
# and half-lives (`meaning_matches`); the settle cools an open item near a
# rebuked line by them (`agenda.cool_neighbours`). No count, no cap.

MEANING_STATE = "mind.said_meaning"
MEANING_ITEMS_KEY = "items"
#: THE BAR, from a labelled sample of this week's repeats (bench/716,
#: `bar716.json`, `bar716.py.txt`): the 19 spoken raises of the three days to
#: 12-01 01:38Z, each against every robot line in the subject term's
#: look-back; the 105 pairs at cosine 0.70 or over (or joined by the words
#: matcher) labelled by hand, 15 the same subject. 0.78 has the fewest errors
#: (8 repeats missed, 0 different subjects joined); 697c's 0.87 misses 13 and
#: joins none. A line with no content word (`words` empty: "Hey Ryan.") is
#: never matched.
MEANING_BAR = 0.78


def offer_texts(store: Any, meta: Mapping[str, Any]) -> list[str]:
    """BRIEF 500 -> 716: the texts an offer would raise -- its subject, the
    event it is bound to, the note its record resolves to
    (`residents.note_for_key`) and, for a goal, the goal's title, subject and
    step. ONE speller: the gate (`moment.Gate._offer_texts`), the meaning
    tick and the neighbours' cooling read it. Never raises: an unread note is
    fewer words."""
    texts = [str(meta.get("subject") or ""), str(meta.get("event_text") or "")]
    try:
        store_key = str(meta.get("store_key") or "")
        if store_key:
            from . import residents

            texts.append(residents.note_for_key(store, store_key))
        if str(meta.get("origin") or "") == "goal":
            from . import goals

            state = goals.load(store)
            goal = (goals.find(state, goals.goal_of_key(store_key))
                    if goals.goal_of_key(store_key)
                    else goals.find(state, meta.get("subject")))
            if goal is not None:
                texts += [str(goal.get(f) or "") for f in ("title", "subject", "next_step")]
    except Exception:  # noqa: BLE001 - an unread note is fewer words, not a crash
        log.warning("subject: an offer's words could not be read", exc_info=True)
    return texts


def item_line(store: Any, row: Mapping[str, Any]) -> str:
    """BRIEF 716: an agenda item's OWN LINE, the text its meaning is read
    from: its record's note when it has one, else its event, else its
    subject. Never raises."""
    store_key = str(row.get("store_key") or "")
    note = ""
    if store_key:
        try:
            from . import residents

            note = residents.note_for_key(store, store_key)
        except Exception:  # noqa: BLE001 - an unread note is the subject
            log.warning("subject: an item's note could not be read", exc_info=True)
    return (note or str(row.get("event_text") or "") or str(row.get("subject") or "")).strip()


def meaning_ids(row: Mapping[str, Any] | None, ref: str) -> frozenset[int]:
    """The spoken lines' turn ids near item `ref` in meaning. Pure."""
    items = (row or {}).get(MEANING_ITEMS_KEY) if isinstance(row, Mapping) else None
    got = items.get(str(ref or "")) if isinstance(items, Mapping) else None
    out: set[int] = set()
    for value in got or ():
        try:
            out.add(int(value))
        except (TypeError, ValueError):
            continue
    return frozenset(out)


def meaning_matches(lines: Sequence[Mapping[str, Any]], ids: Iterable[int], *,
                    lexicon: Lexicon | None = None,
                    skip: Iterable[float] = ()) -> list[SubjectMatch]:
    """BRIEF 716 (a): the lines whose turn id is in `ids` (near the offer in
    meaning), as `subject_matches` would match them -- the subject is the
    line's own words; nothing from a line whose take-up turn was on it (he
    raised it), cleared once he raised it again himself -- less the lines
    already matched by words (`skip`, their instants). Pure."""
    want = {int(i) for i in ids}
    if not want:
        return []
    done = {float(a) for a in skip}
    out: list[SubjectMatch] = []
    for line in lines:
        try:
            ident = int(line.get("id"))
        except (TypeError, ValueError):
            continue
        if ident not in want or float(line["at"]) in done:
            continue
        mine = frozenset(line.get("words") or ())
        if not mine or turn_on_words(line.get("his_before") or (), mine, lexicon):
            continue
        later = (line.get("later") or [])[int(line.get("later_from") or 0):]
        cleared = min((float(at) for at, said in later
                       if turn_on_words(said, mine, lexicon)), default=None)
        answered = line.get("answered_at")
        out.append((float(line["at"]), float(answered) if answered is not None else None,
                    mine, cleared))
    return out


def said_lately(lines: Sequence[Mapping[str, Any]], matches: Iterable[SubjectMatch], *,
                now: float) -> dict[str, Any] | None:
    """BRIEF 716 (d): the matched line weighing most now, as the price row and
    Speaking up show it: `{minutes, line, weight}` ("said N min ago: <its
    line>"), or None. Pure."""
    best: tuple[float, float, frozenset[str]] | None = None
    for match in matches:
        part = pressure_from([match], now=now)[0]
        if part >= SUBJECT_PRUNE and (best is None or part > best[1]):
            best = (float(match[0]), part, frozenset(match[2]))
    if best is None:
        return None
    #: The line of that instant whose words hold the matched subject (two
    #: lines may share a stamp).
    said = next((str(line.get("text") or "") for line in lines
                 if float(line["at"]) == best[0]
                 and best[2] <= frozenset(line.get("words") or ())),
                next((str(line.get("text") or "") for line in lines
                      if float(line["at"]) == best[0]), ""))
    line = re.sub(r"\s+", " ", _TAG_RE.sub(" ", said)).strip()
    return {"minutes": int(max(0.0, float(now) - best[0]) // 60), "line": line[:160],
            "weight": round(best[1], 4)}


def said_lately_words(said: Mapping[str, Any] | None) -> str:
    """BRIEF 716 (d): "said N min ago: <its line>" (weight W). Pure."""
    if not isinstance(said, Mapping) or not said.get("line"):
        return ""
    return (f"said {int(said.get('minutes') or 0)} min ago: {said['line']} "
            f"(weight {float(said.get('weight') or 0.0):.1f})")


def read_turns(store: Any, *, now: float, session: str) -> list[dict[str, Any]]:
    """The live session's robot lines and his turns inside `LOOKBACK_S`,
    oldest first, at most `SCAN`. Raises on a store fault (the caller's
    reading never costs a decision)."""
    from .common import read_via

    since = now - LOOKBACK_S
    out = []
    #: BRIEF 557: through the read-ahead (the gate's `_subject_pressure`
    #: reads it in the social moment's tick, on the loop).
    for row in read_via(store, session_turns, session, tables=("turns",)):
        item = dict(row)
        at = epoch(item["ts"])
        if at is None or at < since:
            continue
        item["at"] = at
        out.append(item)
    out.reverse()
    return out


def session_turns(store: Any, session: str) -> list[dict[str, Any]]:
    """BRIEF 557: `read_turns`' one query, as plain dicts (`read_via`'s
    rule): the session's robot lines and his turns, newest first, `SCAN`."""
    marks = ",".join("?" for _ in HIS_SOURCES)
    #: BRIEF 687: his rows are kept only if they are his words
    #: (`common.is_his_words`): a line he talked past is in the merged row.
    rows = [{k: row[k] for k in ("id", "ts", "role", "source", "text",
                                 _common.TURN_SUPERSEDED_BY)}
            for row in store.read_sql(
                f"SELECT id, ts, role, source, text, {_common.TURN_SUPERSEDED_BY} "
                "FROM turns WHERE session_id = ? AND "
                f"(role = ? OR (role = ? AND source IN ({marks}))) "
                "ORDER BY id DESC LIMIT ?",
                (session, ROLE_ROBOT, ROLE_HIS, *HIS_SOURCES, SCAN))]
    return [r for r in rows if r["role"] == ROLE_ROBOT or _common.is_his_words(r)]


def newest_turn_id(store: Any, *, session: str = "") -> int | None:
    """The newest turn id of any session, the key a reader's cache is good
    for: `MAX(id)` is the rowid's own end, so no scan; a turn in another
    session costs one needless re-read. Raises on a store fault. BRIEF 557:
    through the read-ahead (`max_turn_id`)."""
    from .common import read_via

    del session  # any newer turn invalidates; the read below filters by session
    return read_via(store, max_turn_id, tables=("turns",))


def max_turn_id(store: Any) -> int | None:
    """BRIEF 557: `newest_turn_id`'s one query, a plain int or None."""
    rows = store.read_sql("SELECT MAX(id) FROM turns")
    value = rows[0][0] if rows else None
    return int(value) if value is not None else None


__all__ = ["DISTINCT_MAX", "EMPTY", "HIS_SOURCES", "LOOKBACK_S", "Lexicon",
           "MATCH_MIN_SHARED", "Match", "VIA_ALIAS", "VIA_DISTINCT", "VIA_SAME",
           "INITIALS_MAX", "INITIALS_MIN", "VIA_INITIALS", "VIA_SHARED", "VIA_WITHIN",
           "Words", "as_lexicon", "assents", "lexicon", "lexicon_from", "match", "match_words",
           "SCAN", "SUBJECT_ANSWERED_HL_S", "SUBJECT_BAR", "SUBJECT_HL_S", "SUBJECT_PRUNE",
           "W_SUBJECT", "SubjectMatch", "lines_of", "newest_turn_id", "pressure_from",
           "pressure_on", "subject_matches", "MEANING_BAR", "MEANING_ITEMS_KEY",
           "MEANING_STATE", "item_line", "meaning_ids", "meaning_matches", "offer_texts",
           "said_lately", "said_lately_words", "LINE_TEXT",
           "max_turn_id", "read_turns", "same_question", "session_turns", "shared", "stem",
           "turn_on", "turn_on_words", "union",
           "phrase_key", "said_grams",
           "words"]
