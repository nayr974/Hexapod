"""BRIEF 715: IT NEVER RECOUNTS AN EXCHANGE THAT DID NOT HAPPEN.

The live instance (11-30 22:24Z, session 'reachy'): an unprompted remark
"I asked you straight whether the head wobbles bother you or you like them,
and you gave me the name of the thing instead of an answer". No such question
was ever put to him. Asked "When did you ask that?" it named a time and an
occasion ("Just now, a few minutes ago. You'd just come back from the
clinic."), and asked to be shown the line it said it had asked aloud.

THIS MODULE IS THE ONE READING OF A RECOUNT, and every door asks it:

* `claims(text)` -- what a line says happened between them: that HE said,
  asked, told, called, mentioned ... something (`HIS`), or that the robot
  ASKED or told HIM something (`MINE`). A question that checks ("Did you say
  ...?") claims nothing; it asks.
* `search(store, claim)` -- the store's search for that claim over the LIVE
  session ('reachy') alone: his words are `common.is_his_words` rows there
  (source voice or web, never a line he talked past); the robot's asking is
  one of its own SPOKEN lines there that asks it (a sentence ending "?" that
  is not itself a recount). No other session is ever his words (the inner
  voice's `reachy-iv`, a bench session). Matching reads the transcript's
  VARIANTS: words are compared by a skeleton (case, apostrophes and a plural
  s off, an h after the first letter dropped, doubled letters single, five
  letters kept), so "Jon Funk" finds "It's a John Funk." and "wobbles" finds
  "wobble".
* `rests_on(store, text, shown=...)` -- the turn ids every claim of a line
  rests on, from `shown` (the turns the pass was shown) when given, or None
  when one claim rests on nothing. A line with no claim is not a recount.

A search that finds nothing is "I can't find it", never "it was not said":
the transcriber drops and garbles words, and the record is not his memory.
`NOT_FOUND_WORDS` is that sentence, for every reader that reports a miss.

`mind` imports nothing (`mind/pyproject.toml`): the store is duck-typed
(`query`). Never raises: a read that fails finds nothing.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import robot_name
from .common import HIS_SOURCES, TURN_ROLE_HIS, is_his_words

log = logging.getLogger(__name__)

#: The live session, the only one whose turns are his words
#: (`interests.DEFAULT_SESSION`, the tools' `DEFAULT_SESSION_ID`).
LIVE_SESSION = "reachy"
ROBOT_ROLE = "assistant"
SPOKEN = "spoken"

HIS = "his"
MINE = "mine"
#: BRIEF 730: a recount in "we" ("we left it at ...", "we got to ...", "we
#: talked about ..."): something that passed between them, said of both.
WE = "we"

#: BRIEF 715 (i), THE STATED SPAN: one claim's search reads at most this many
#: candidate rows from the store's FTS index (`turns_fts`), best-ranked
#: first, over the live session's whole record (all days). Never a scan.
SEARCH_ROWS = 400
#: A claim with no quoted phrase rests on a row holding this share of its
#: content words (by skeleton), and at least one. At 0.6 the instance's
#: claim ({head, wobble, bother}) rested on "do you actually see it wobble"
#: (two of three); three of four is the least that holds the claim's subject.
SHARE = 0.75
#: The sentence for a search that found nothing (brief 715's ruling).
NOT_FOUND_WORDS = ("I can't find it in the record -- which is not the same as it "
                   "not having been said: the transcriber drops and garbles words.")

#: HIS: "you said ...", "you told me ...", "he asked ...", "you'd mentioned".
_HIS_VERB = (r"(?:said|says|told\s+me|asked(?:\s+me)?|called|mentioned|threw|"
             r"gave\s+me|answered|described|explained|brought\s+up|showed\s+me|"
             r"played\s+me|corrected\s+me|talked\s+about|were\s+saying|"
             r"kept\s+saying|put\s+it|used\s+the\s+word)")
_ADVERB = r"(?:(?:also|just|once|already|earlier|then|even|actually|first)\s+)?"
HIS_RE = re.compile(
    rf"\b(?:you|you'd|you’d|you've|you’ve|he|he'd|ryan)\s+{_ADVERB}{_HIS_VERB}\b",
    re.I)
#: MINE: "I asked you ...", "I told you ...", "I'd asked him ...".
MINE_RE = re.compile(
    rf"\bI(?:'d|’d|'ve|’ve)?\s+{_ADVERB}(?:asked|told|showed|put\s+it\s+to)\s+"
    r"(?:you|him|ryan|it|that|this)\b", re.I)
#: WE (BRIEF 730, planning's ruling on the follow-ups' bench): "then we got
#: to butterbot and I forgot to ask", "we left it at headphones or a gift
#: card" -- an exchange recounted as both of theirs.
_WE_VERB = (r"(?:left\s+it|got\s+to|got\s+onto|got\s+into|talked\s+about|talked|"
            r"were\s+talking\s+about|were\s+on|said|decided|settled\s+on|agreed|"
            r"went\s+over|discussed|ended\s+up|landed\s+on|figured|came\s+up\s+with)")
WE_RE = re.compile(
    rf"\bwe(?:'d|’d|'ve|’ve)?\s+{_ADVERB}{_WE_VERB}\b", re.I)
#: A question that CHECKS asks; it claims nothing ("Did you say ...?",
#: "Have you ever told me ...?", "do you remember saying ...").
_CHECK_RE = re.compile(r"^\s*(?:did|have|has|had|do|does|were|was|are)\b", re.I)
_SENTENCE_RE = re.compile(r"[^.?!]+[.?!]?")
_QUOTED_RE = re.compile(r"[\"“]([^\"”]+)[\"”]|(?<!\w)'([^']+)'(?!\w)")
_TAIL_CUT_RE = re.compile(r",|;|\s—\s|\s-\s|\s(?:and|but)\s+(?:I|you|he|it|that)\b", re.I)
_TAG_RE = re.compile(r"\[[A-Z]+:[^\]]*\]")
_WORD_RE = re.compile(r"[a-z0-9'’]+")
#: Words that carry no subject of a claim (the recount's own frame words).
STOP = frozenset({
    "the", "and", "for", "that", "this", "with", "you", "your", "him", "her", "they",
    "are", "was", "has", "have", "but", "not", "his", "she", "about", "just", "now",
    "said", "say", "says", "told", "tell", "asked", "ask", "called", "mentioned",
    "whether", "what", "when", "where", "which", "who", "why", "how", "one", "thing",
    "things", "something", "there", "then", "than", "them", "their", "its", "it's",
    "i'm", "i've", "i'd", "you'd", "you've", "you're", "me", "my", "our", "out",
    "all", "any", "some", "too", "very", "really", "also", "once", "earlier",
    "already", "before", "ago", "minutes", "minute", "few", "today", "yesterday",
    "morning", "tonight", "last", "time", "would", "could", "should", "will", "did",
    "does", "don't", "didn't", "if", "of", "to", "in", "on", "at", "a", "an", "or",
    "is", "be", "been", "were", "so", "like", "got", "get", "let", "back", "word",
    "words", "line", "phrase", "straight", "instead", "answer", "name",
    "remember", "remembered", "remembering", "twice", "again", "hey",
    "who's", "what's", "that's", "there's", "here's", "recall", "heard", "aloud", "loud",
    "ryan", "robot", *robot_name.NAMES_LOWER,
})


@dataclass(frozen=True)
class Claim:
    """One thing a line says happened between them: whose (`HIS`/`MINE`),
    the sentence it is in, and the words to look for (a quoted phrase is
    looked for whole)."""

    kind: str
    sentence: str
    words: str
    quoted: tuple[str, ...] = ()


def skeleton(word: str) -> str:
    """The transcript-variant form of one word ("John" and "Jon", "wobbles"
    and "wobble" are one). PURE."""
    w = str(word or "").lower().replace("'", "").replace("’", "")
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 1:
        w = w[0] + w[1:].replace("h", "")
    w = re.sub(r"(.)\1+", r"\1", w)
    return w[:5]


def content(text: str) -> set[str]:
    """The skeletons of a text's subject words (three letters or more, the
    frame's words out). PURE."""
    out = set()
    for w in _WORD_RE.findall(_TAG_RE.sub(" ", str(text or "")).lower()):
        bare = w.strip("'’")
        if len(bare) >= 3 and bare not in STOP and not bare.isdigit():
            out.add(skeleton(bare))
    return out


def _sentences(text: str) -> list[str]:
    plain = _TAG_RE.sub(" ", str(text or ""))
    return [s.strip() for s in _SENTENCE_RE.findall(plain) if s.strip()]


def is_check(sentence: str) -> bool:
    """A question that checks a phrase or an event ("Did you say ...?") claims
    nothing. PURE."""
    return sentence.rstrip().endswith("?") and bool(_CHECK_RE.match(sentence))


def claims(text: Any) -> list[Claim]:
    """Every claim of `text` that something passed between them. PURE."""
    out: list[Claim] = []
    for sentence in _sentences(str(text or "")):
        if is_check(sentence):
            continue
        quoted = tuple(a or b for a, b in _QUOTED_RE.findall(sentence) if (a or b).strip())
        for kind, rx in ((MINE, MINE_RE), (HIS, HIS_RE), (WE, WE_RE)):
            for m in rx.finditer(sentence):
                if quoted:
                    words = " ".join(quoted)
                else:
                    tail = sentence[m.end():]
                    cut = _TAIL_CUT_RE.search(tail)
                    words = (tail[:cut.start()] if cut else tail).strip(" .?!")
                    if not content(words):
                        #: "who's this John Funk you asked if I remembered?":
                        #: the subject is before the verb, in its own clause.
                        head = sentence[:m.start()]
                        cuts = list(_TAIL_CUT_RE.finditer(head))
                        words = (head[cuts[-1].end():] if cuts else head).strip(" ,.?!")
                #: A claim with no subject words ("..., and you gave me the
                #: name of the thing instead of an answer") cannot be found: it
                #: rests on nothing (`_holds`).
                out.append(Claim(kind, sentence, words, quoted))
    return out


def is_recount(text: Any) -> bool:
    """Does `text` say something passed between them? PURE."""
    return bool(claims(text))


# --------------------------------------------- BRIEF 716: its own error, said

#: **BRIEF 716 (b, c): A LINE ABOUT THE ROBOT'S OWN ERROR.** 12-01 01:09Z it
#: said to him "I said a thing a while back about my head wobbling ... Turns
#: out I made the whole thing up. There was no question, and you never
#: answered one." -- from a curiosity whose question was "did you actually say
#: it, or did I invent it?" and whose finding was "What I invented was the
#: day". 697 B keeps its own errors as thoughts; THIS is the one reading of
#: one, shared by the line-to-him gate on the agenda's asked route
#: (`pursuit.agenda_items`), the finding quoted to him (`residents.
#: note_for_key`) and the settle that closes a heard confession as told
#: (`cooling.reading`). First person, an error verb or an error noun of its
#: own; a question to him about HIS making something up ("did you make that
#: up?") is not one.
_OWN_ERROR_RE = re.compile(
    r"\b(?:did|do|have|had)\s+i\s+(?:just\s+)?(?:invent|imagine|coin|make\s+(?:\w+\s+){0,3}up|"
    r"mishear|misread|mix\s+up|confuse|get\s+(?:\w+\s+){0,2}wrong)\b"
    r"|\bi(?:'ve|\s+have|\s+had)?\s+(?:just\s+|actually\s+|probably\s+)?"
    r"(?:invented|imagined|coined|misheard|misread|mixed\s+up|confused|"
    r"made\s+(?:\w+\s+){0,3}up|got\s+(?:\w+\s+){0,2}wrong|was\s+wrong|had\s+it\s+wrong)\b"
    r"|\bwhat\s+i\s+invented\b|\bi\s+made\s+it\s+up\b"
    r"|\bmy\s+own\s+(?:mistake|error|invention|confusion|line|writing|guess|note)\b"
    r"|\bmy\s+(?:mistake|error|invention)\b|\bthat'?s\s+on\s+me\b"
    r"|\bthere\s+was\s+no\s+question\b|\bwas\s+never\s+(?:his|yours|said|asked)\b"
    r"|\bnever\s+happened\b",
    re.I)


def own_error(text: Any) -> bool:
    """BRIEF 716: is this line (or question, or finding) about the robot's
    own error -- something it made up, misheard or got wrong? PURE."""
    plain = _TAG_RE.sub(" ", str(text or "")).replace("’", "'")
    return bool(_OWN_ERROR_RE.search(plain))


def _fts_terms(words: str) -> str:
    """The FTS5 query for a claim's words: each subject word's first letters
    AND its skeleton's, as prefixes, OR'd ("Jon" asks `"jon"*` and `"jo"*`,
    so "John" is a candidate). The candidates are verified by `_holds` /
    `_asks`; the ranking (bm25) puts the rows holding most of them first."""
    terms: set[str] = set()
    for w in _WORD_RE.findall(_TAG_RE.sub(" ", str(words or "")).lower()):
        bare = w.strip("'\u2019").replace("'", "").replace("\u2019", "")
        if len(bare) < 3 or bare in STOP or bare.isdigit():
            continue
        terms.add(bare[:3])
        terms.add(skeleton(bare)[:2])
    return " OR ".join(f'"{t}"*' for t in sorted(terms) if t.isalnum())


def _candidates(store: Any, claim: Claim, *, session: str, role: str,
                ids: Iterable[int] | None) -> list[Mapping[str, Any]]:
    """**BRIEF 715 (i): THE STORE'S OWN SEARCH, BOUNDED.** The turns of
    `session` and `role` that may hold the claim: through `turns_fts` (the
    store's FTS5 index over `turns.text`), at most `SEARCH_ROWS` by rank --
    never a scan of the session. With `ids` (the turns a pass was shown) those
    rows alone, read by id. A store with no `read_sql`, or a read that fails,
    finds nothing. Blocking: every caller runs it on a worker thread."""
    cols = ("t.id, t.ts, t.session_id, t.role, t.source, t.speech_outcome, "
            "t.superseded_by, t.text")
    try:
        if ids is not None:
            keep = [int(i) for i in ids][:SEARCH_ROWS]
            if not keep:
                return []
            marks = ",".join("?" * len(keep))
            rows = store.read_sql(
                f"SELECT {cols} FROM turns t WHERE t.id IN ({marks}) "
                "AND t.session_id = ? AND t.role = ?", (*keep, session, role))
        else:
            match = _fts_terms(" ".join(claim.quoted) or claim.words)
            if not match:
                return []
            rows = store.read_sql(
                f"SELECT {cols} FROM turns_fts JOIN turns t ON t.id = turns_fts.rowid "
                "WHERE turns_fts MATCH ? AND t.session_id = ? AND t.role = ? "
                "ORDER BY rank LIMIT ?", (match, session, role, SEARCH_ROWS))
    except Exception:  # noqa: BLE001 - a read that fails finds nothing
        log.warning("recount: the turns could not be searched", exc_info=True)
        return []
    return [dict(r) for r in rows or ()]


def his_rows(store: Any, claim: Claim, *, session: str = LIVE_SESSION,
             ids: Iterable[int] | None = None) -> list[Mapping[str, Any]]:
    """His words on the live session that may hold `claim` (`is_his_words`).
    Another session is never his words."""
    if str(session) != LIVE_SESSION:
        return []
    return [r for r in _candidates(store, claim, session=session, role=TURN_ROLE_HIS,
                                   ids=ids)
            if is_his_words(r) and str(r.get("source") or "") in HIS_SOURCES]


def asking_rows(store: Any, claim: Claim, *, session: str = LIVE_SESSION,
                ids: Iterable[int] | None = None) -> list[Mapping[str, Any]]:
    """The robot's own SPOKEN lines on the live session that may hold it."""
    if str(session) != LIVE_SESSION:
        return []
    return [r for r in _candidates(store, claim, session=session, role=ROBOT_ROLE, ids=ids)
            if str(r.get("speech_outcome") or "") == SPOKEN]


def _holds(claim: Claim, text: str) -> bool:
    have = content(text)
    if claim.quoted:
        return all(content(q) and content(q) <= have for q in claim.quoted)
    want = content(claim.words)
    if not want:
        return False
    need = max(1, -(-int(len(want) * SHARE * 100) // 100))
    return len(want & have) >= need


def _asks(claim: Claim, text: str) -> bool:
    """A spoken line of its own that ASKS what the claim says it asked: a
    sentence ending "?" that is not itself a recount and holds the words."""
    for sentence in _sentences(text):
        if sentence.endswith("?") and not claims(sentence) and _holds(claim, sentence):
            return True
    return False


def search(store: Any, claim: Claim, *, session: str = LIVE_SESSION,
           ids: Iterable[int] | None = None, limit: int = 5) -> list[Mapping[str, Any]]:
    """The live-session rows `claim` rests on, newest first (at most `limit`):
    his words for a `HIS` claim, its own spoken asking for a `MINE` one."""
    out: list[Mapping[str, Any]] = []
    if claim.kind == WE:
        #: BRIEF 730: a "we" recount rests on his words or its own spoken
        #: lines holding it, either one.
        for row in [*his_rows(store, claim, session=session, ids=ids),
                    *asking_rows(store, claim, session=session, ids=ids)]:
            if _holds(claim, str(row.get("text") or "")):
                out.append(row)
                if len(out) >= limit:
                    break
        return out
    if claim.kind == MINE:
        for row in asking_rows(store, claim, session=session, ids=ids):
            if _asks(claim, str(row.get("text") or "")):
                out.append(row)
                if len(out) >= limit:
                    break
        return out
    for row in his_rows(store, claim, session=session, ids=ids):
        if _holds(claim, str(row.get("text") or "")):
            out.append(row)
            if len(out) >= limit:
                break
    return out


def rests_on(store: Any, text: Any, *, shown: Sequence[int] | None = None,
             session: str = LIVE_SESSION,
             grounds: Sequence[str] | None = None) -> list[int] | None:
    """The turn ids `text`'s claims rest on (`[]` for a line with no claim),
    or None when ANY claim rests on nothing. `shown`: only the turns the pass
    was shown may ground it; None searches the live session whole.

    BRIEF 730: `grounds`, the texts a line was handed as where it comes from
    (a follow-up's quoted turns of his): a "we" recount is measured against
    THEM, not the session, and rests on nothing unless one holds it (its id
    is 0, a ground, not a turn)."""
    got: list[int] = []
    for claim in claims(text):
        if claim.kind == WE and grounds is not None:
            if not any(_holds(claim, str(g or "")) for g in grounds):
                return None
            got.append(0)
            continue
        rows = search(store, claim, session=session, ids=shown, limit=1)
        if not rows:
            return None
        got.append(int(rows[0].get("id") or 0))
    return got


def shown_turn_ids(beat_ids: Iterable[Any]) -> list[int]:
    """The turn ids among a pass's beat ids (`t<id>`)."""
    out = []
    for b in beat_ids or ():
        text = str(b or "").strip()
        if len(text) > 1 and text[0] == "t" and text[1:].isdigit():
            out.append(int(text[1:]))
    return out


#: The reason a line that recounts with nothing under it is refused.
WHY_UNGROUNDED = "a recount with no live turn of his under it"


def gate_line(store: Any, line: str, *, shown: Sequence[int] | None) -> tuple[str, list[int], str]:
    """BRIEF 715 (a): `(line, rests_on, why)` for a faculty's line to him. A
    line that recounts carries the turn ids it rests on, from what the pass
    was shown; with none it is refused ("" and `WHY_UNGROUNDED`) and stays a
    thought. A line that recounts nothing passes with no ids."""
    if not line or not is_recount(line):
        return line, [], ""
    ids = rests_on(store, line, shown=list(shown or ()))
    if not ids:
        return "", [], WHY_UNGROUNDED
    return line, ids, ""


#: How many of a question's subject words a line that raises it holds, at
#: least (or all of them, when the question has fewer).
RAISE_SHARED = 2


def raises(question: str, text: str) -> bool:
    """BRIEF 715 (6): does the robot's line `text` put `question` to him? It
    claims no asking of its own ("I asked you ...", "I asked it out loud":
    a recount is not an asking) and holds `RAISE_SHARED` of the question's
    subject words: a raise words its question its own way ("that little
    green thing ... on your desk" for "the small object ... on the desk").
    PURE."""
    if any(c.kind == MINE for c in claims(text)):
        return False
    want = content(question)
    return bool(want) and len(want & content(text)) >= min(RAISE_SHARED, len(want))


def asked_in_heard_turn(store: Any, question: str, his_turn: int, *,
                        session: str = LIVE_SESSION) -> int | None:
    """BRIEF 715 (6): the id of the robot's own turn that ASKED `question` and
    that he HEARD, when `his_turn` is his reply to it; else None.

    His turn is his words on the live session (`is_his_words`); the robot's
    turn is the last one of its own before it there, spoken to its end
    (`speech_outcome` spoken), and it raises the question (`raises`); no
    other turn of his stands between the two. Never raises."""
    try:
        rows = store.query("turns", where={"id": int(his_turn)}, limit=1)
        his = rows[0] if rows else None
        if not isinstance(his, Mapping) or not is_his_words(his) \
                or str(his.get("session_id") or "") != session or session != LIVE_SESSION:
            return None
        before = store.query("turns", where={"session_id": session,
                                             "id": {"<": int(his_turn)}},
                             order="id desc", limit=40)
        for row in before or ():
            if row.get("role") == TURN_ROLE_HIS:
                if is_his_words(row):
                    return None
                continue
            if row.get("role") != ROBOT_ROLE:
                continue
            if str(row.get("speech_outcome") or "") != SPOKEN:
                return None
            text = str(row.get("text") or "")
            return int(row.get("id") or 0) if raises(question, text) else None
    except Exception:  # noqa: BLE001 - an unread turn asked nothing
        log.warning("recount: the asking turn was not read", exc_info=True)
    return None


#: The field a minted row carries its ground in (brief 715 (a)).
RESTS_ON_FIELD = "rests_on"
WRITER = "mind.recount"


def stamp_rests_on(store: Any, key: str, ids: Sequence[int]) -> bool:
    """BRIEF 715 (a): the turn ids a minted line rests on, on its row
    (`rests_on`, `t<id>` each), a compare-and-set. Never raises."""
    if not key or not ids:
        return False
    from .common import cas_row

    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {**row, RESTS_ON_FIELD: [f"t{int(i)}" for i in ids]}

    try:
        return cas_row(store, key, change, writer=WRITER) is not None
    except Exception:  # noqa: BLE001 - the line stands; its ground is unstamped
        log.warning("recount: the ground of %s was not stamped", key, exc_info=True)
        return False


__all__ = [
    "RESTS_ON_FIELD",
    "asked_in_heard_turn",
    "raises",
    "stamp_rests_on",
    "HIS",
    "LIVE_SESSION",
    "MINE",
    "NOT_FOUND_WORDS",
    "WHY_UNGROUNDED",
    "Claim",
    "asking_rows",
    "claims",
    "content",
    "gate_line",
    "his_rows",
    "is_check",
    "is_recount",
    "own_error",
    "rests_on",
    "search",
    "shown_turn_ids",
    "skeleton",
]
