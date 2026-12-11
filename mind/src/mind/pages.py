"""Topic pages: one page per subject the robot knows about.

`docs/architecture/topics-design-draft.md` (decision 201). A page is an
INTEREST ENTRY GIVEN A BODY: the entry (`mind.interests`) stays the index and
keeps the strength; the page (`state.mind.page.<id>`) holds what is filed
under it. Nothing here is a second list of subjects, a second matcher or a
second ledger.

THE TRUTH IS THE LEDGER SERIES. Belonging is an appended row (`page.filed`,
`page.kept`, `page.unfiled`, source `becoming`); no raw row is touched and
none is deleted. The page row is a VIEW rebuilt from the series
(`membership`), so losing a page row loses nothing.

FILING IS THE SYSTEM'S OWN (ruling 3): by key (`collect_keyed`), by the
writer when it writes (`file_written`), by the one matcher as a candidate
(`collect_matched`). There is no route by voice or by hand.

STANDING (`told`, `found`, `seen`, `heard`, `thought`) is computed here from
a row's origin, never by a model. What the microphone only overheard is
`heard`: never his words, never mints a page, never a known line.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date as _date
from datetime import timedelta as _timedelta
from typing import Any

from . import interests
from .common import (
    DEFAULT_TZ,
    REFLECTIVE_SOURCES,
    ROW_ATTEMPTS,
    RowMoved,
    StoreLike,
    append_ledger,
    base_of,
    cas_row,
    cas_state,
    epoch,
    is_superseded,
    iso,
    note_read,
    read_state,
    rebase,
    settle_findings,
    slug,
    truncate,
    write_state,
)

log = logging.getLogger("mind.pages")

WRITER = "mind.pages"
#: A page's row is `state.mind.page.<id>`.
STATE_PREFIX = "mind.page."
#: The interests' own source (`ledger.source` is CHECK-constrained).
LEDGER_SOURCE = interests.LEDGER_SOURCE
PASS_EVENT = "pages.pass"
PASS_STATE = "mind.pages"

EV_FILED = "page.filed"
#: A candidate the nightly writer kept (3.2 route 3). The design names no
#: event for it; without one the page row could not be rebuilt from the series.
EV_KEPT = "page.kept"
EV_UNFILED = "page.unfiled"
EV_APART = "page.apart"
EV_REVISED = "page.revised"
EV_LINK_PROPOSED = "page.link_proposed"
EV_LINK_KEPT = "page.link_kept"
EV_LINK_REFUSED = "page.link_refused"
#: BRIEF 588: a kept link whose stored refs rest on no row about both pages,
#: taken off `links` (kept whole under `retracted_links`), with its reason.
EV_LINK_RETRACTED = "page.link_retracted"
#: BRIEF 772: ONE row for the once-only re-screen of the pending proposals
#: (`page_links.rescreen`): how many pairs no longer stood out, and the rule.
EV_LINK_WITHDRAWN = "page.link_withdrawn"
#: BRIEF 762 (reasoned opinions, O1): a position formed, tested or left
#: untested on a page (`mind.position`). Its own event, never a member event:
#: it files nothing and the card never reads it.
EV_POSITION = "page.position"
#: BRIEF 911 (projects, P1): one step's entry in a project's work on its
#: subject's page (`mind.projects`). Its own event, as a position's is: it
#: files nothing and the card never reads it.
EV_WORK = "page.work"
MEMBER_EVENTS: tuple[str, ...] = (EV_FILED, EV_KEPT, EV_UNFILED)
#: Every event of the series, for the console's review page.
REVIEW_EVENTS: tuple[str, ...] = (*MEMBER_EVENTS, EV_APART, EV_REVISED, EV_LINK_PROPOSED,
                                  EV_LINK_KEPT, EV_LINK_REFUSED, EV_LINK_RETRACTED,
                                  EV_LINK_WITHDRAWN, EV_POSITION, EV_WORK)

VIA_KEY = "key"
VIA_WRITER = "writer"
VIA_MATCHED = "matched"

HELD_KEPT = "kept"
HELD_CANDIDATE = "candidate"

TOLD = "told"
FOUND = "found"
SEEN = "seen"
HEARD = "heard"
THOUGHT = "thought"
STANDINGS: tuple[str, ...] = (TOLD, FOUND, SEEN, HEARD, THOUGHT)
#: Ruling 1: a page is minted from what he tells it, what it sees and what it
#: looked up; never from overheard speech, never from its own inner life.
MINTING: frozenset[str] = frozenset({TOLD, FOUND, SEEN})
#: 3.2: what may stand behind a known line. `heard` and `thought` are listed
#: apart and never "known".
KNOWABLE: frozenset[str] = frozenset({TOLD, FOUND, SEEN})

K_FACT = "fact"
K_CURIOSITY = "curiosity"
K_GOAL = "goal"
K_FINDING = "finding"
K_PERSON = "person"
K_TURN = "turn"
K_MOMENT = "moment"
K_DAY = "day"
K_NOTE = "note"
#: BRIEF 863b2: a web read the robot made (a `tool_calls` row of
#: `web_search` or `web_fetch` that came back), ref `tool_calls:<id>`.
K_READ = "read"
KINDS: tuple[str, ...] = (K_FACT, K_CURIOSITY, K_GOAL, K_FINDING, K_PERSON, K_TURN,
                          K_MOMENT, K_DAY, K_NOTE, K_READ)

#: Whose turns are HIS (`brain.row_keys.HIS_TURN_SOURCES`, respelled: `mind`
#: does not import `brain`; `interests.HIS_SOURCES` is the same pair).
HIS_SOURCES = interests.HIS_SOURCES
OVERHEARD_SOURCE = "overheard"
#: `mind.people.PRIMARY`. BRIEF 669 (Ryan: "shouldn't a person have a
#: page?"): he has a page, minted like any person's of standing, and it is a
#: PROFILE, NOT A PILE (`HIS_PAGE_KINDS`): his life stays under its subjects.
PRIMARY = "ryan"
#: BRIEF 669, THE FILING RULE FOR HIS PAGE: it takes only rows about him as
#: a person, and those are facts: the ones keyed to him (`fact.<him>.*`, by
#: key and as written), and a fact the one matcher puts there as a candidate
#: for the card writer to keep or not under the usual rules. Never a turn he
#: spoke, a moment he was in, a day, a goal, a finding, a question or his
#: people record: `pages.file` refuses every other kind for him, whatever
#: route offers it, so his page cannot become every row with him in it.
HIS_PAGE_KINDS: frozenset[str] = frozenset({K_FACT})
#: BRIEF 669: the one backfill of the `fact.<him>.*` rows kept before he had
#: a page. Its done-row, and its ledger event (logged once, with its count).
BACKFILL_STATE = "mind.pages.primary_backfill"
BACKFILL_EVENT = "page.primary_backfill"
PEOPLE_REF_PREFIX = "mind.people:"
FACT_PREFIX = "fact."
#: `fact_key`'s bound on `<who>` (`people.fact_key`: `key_slug(who, limit=24)`).
PERSON_ID_CHARS = 24
REFUSED_FORGOTTEN = "forgotten"
REFUSED_NOT_MINTING = "this standing mints no page"
REFUSED_NO_NAME = "no name"
REFUSED_NO_PAGE = "no page"
WHY_WITHDRAWN = "withdrawn"
#: 551 (planning's ruling, from 543's finding): a turn filed as a candidate
#: before the fact it told was forgotten, and tied to the page by nothing else.
WHY_FORGOTTEN_TOLD = "its only tie to this page is a fact he had forgotten"
#: 541: the one unfiling that is not a ruling. A row withdrawn (forgotten,
#: superseded, past its `valid_until`) leaves every page; told again under the
#: same key it is in force again and is filed again. Every other reason (a
#: tombstone, and landing 3's `not_about`) is final for that page.
#: BRIEF 735: a row a judged merge moved onto the page that kept its key, and
#: an undo moved off again (`page_same.unmerge`), is no ruling on the row: a
#: later merge of the same two pages files it there again.
WHY_UNMERGED = "unmerged: the two pages were made two again"
#: BRIEF 922: a page set back to a candidate (`tools/catch_up_922_stray_pages.py`)
#: had its rows unfiled with this reason; they may be filed again when it is
#: made a page on a second mention.
WHY_SET_BACK = "set back to a candidate (922)"
REFILED_AFTER: frozenset[str] = frozenset({WHY_WITHDRAWN, WHY_UNMERGED, WHY_SET_BACK})
#: A filed row's snapshot of a source row that does not last (a goal keeps
#: its newest four findings only).
TEXT_CHARS = 600
TIMEOUT_S = 120.0
#: How many of a person record's own facts its page member shows.
RECORD_FACTS = 6
#: BRIEF 548: a page's vector is its own state row, outside `mind.page.`'s
#: prefix (`brain.context.page_vectors` writes it; it reads this name).
VECTOR_PREFIX = "mind.page_vector."

_NOT_SLUG = re.compile(r"[^a-z0-9]+")
#: BRIEF 762: a URL, the one shape a row "resolves to a URL" by (the
#: spelling `telling._URL` and `telling.source_standing` read).
_URL = re.compile(r"https?://[^\s\]\[<>\"')]+", re.I)
_PAGE_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


# ------------------------------------------------------------------- names


def person_id(name: object) -> str:
    """A person page's id: the `<who>` of `fact.<who>`, by the ONE speller
    (`people.key_slug`, which `brain.tools.memory.slug` is since brief 540).
    "" for no name (where `key_slug` says "x"). Pure."""
    from .people import key_slug

    text = str(name or "").strip()
    if not _NOT_SLUG.sub("", text.lower()):
        return ""
    return key_slug(text, limit=PERSON_ID_CHARS)


#: BRIEF 734: the words that name what follows them as a PERSON ("identify
#: Jon Funk", "who is Jon Funk"): a subject named after one of these is a
#: person and is minted as one (`person:<name>`, 669's page).
_PERSON_CUE = re.compile(
    r"\b(?:identifying|identified|identify|who\s+is|who's|who\s+was|"
    r"find\s+out\s+who)\b\s*(?:the\s+|a\s+|an\s+)?|\bperson:\s*", re.I)
#: "Jon/John Funk" is read as its first spelling, "Jon Funk".
_ALTERNATE = re.compile(r"\b([A-Z][A-Za-z'\u2019-]*)/[A-Z][A-Za-z'\u2019-]*")
_NAME_TOKEN = re.compile(r"[A-Za-z][A-Za-z'\u2019.-]*|[^\sA-Za-z]")
#: A capitalised word that starts a reason or a title and names nothing.
_NOT_A_NAME = frozenset({
    "a", "about", "an", "and", "as", "at", "but", "by", "find", "finding", "for", "from",
    "goal", "he", "her", "his", "how", "i", "identify", "identifying", "in", "is", "it",
    "its", "learn", "look", "my", "not", "of", "on", "or", "question", "row", "she", "that",
    "the", "their", "they", "this", "to", "was", "what", "when", "where", "who", "why",
    "with"})


def _name_runs(text: str) -> list[str]:
    """Runs of capitalised words, a possessive ending its run ("Jon Funk's"
    is "Jon Funk"), a leading word that names nothing dropped. Pure."""
    runs: list[list[str]] = [[]]
    for tok in _NAME_TOKEN.findall(text):
        word = tok.rstrip(".")
        possessive = word.lower().endswith(("'s", "\u2019s"))
        if possessive:
            word = word[:-2]
        #: A quoted name ("'Grumpy Allison'") is the name without its quotes.
        word = word.strip("'\u2019")
        if not word:
            continue
        if word.lower() == PRIMARY:
            #: Him: never part of another's name ("the Jon Funk Ryan asked").
            if runs[-1]:
                runs.append([])
            continue
        if word[:1].isupper() and word[:1].isalpha() and not (
                not runs[-1] and word.lower() in _NOT_A_NAME):
            runs[-1].append(word)
            if possessive or tok.endswith("."):
                runs.append([])
        elif runs[-1]:
            runs.append([])
    return [" ".join(r) for r in runs if r]


def is_a_name(text: object) -> bool:
    """BRIEF 734: does `text` read as a name -- a capitalised word that names
    something, not him, a pronoun or a perception handle
    ("activity-holding-...")? Only a name may START a person's page from a
    question's `about` or a goal's. Pure."""
    words = " ".join(str(text or "").split())
    return bool(words) and person_id(words) != PRIMARY and _name_runs(words) == [words]


#: BRIEF 766 (6): words that make a run an OFFICE or a title, not a person.
_OFFICE = frozenset({
    "ambassador", "bishop", "captain", "ceo", "chair", "chairman", "chancellor", "chief",
    "commissioner", "councillor", "director", "duke", "emperor", "general", "governor",
    "judge", "justice", "king", "manager", "mayor", "minister", "pope", "premier",
    "president", "prime", "prince", "princess", "queen", "secretary", "senator",
    "sheriff"})
#: BRIEF 766 (6): a lower-case word that may follow a name where the name
#: ends its phrase ("Jon Funk and how", "Jon Funk from the photo"); any other
#: continues the phrase the run is the head of ("Star Trek starter set").
_PHRASE_ENDS = frozenset({
    "about", "after", "and", "as", "asked", "at", "before", "but", "by", "did", "does",
    "for", "from", "had", "has", "he", "her", "him", "his", "if", "in", "is", "it",
    "mentioned", "my", "not", "on", "or", "our", "said", "she", "that", "their", "them",
    "they", "to", "told", "was", "we", "when", "where", "which", "who", "whom", "whose",
    "with", "you", "your"})


def _looks_like_a_name(run: str) -> bool:
    """BRIEF 766 (6): every word Capitalised (an initial may be one letter),
    none an acronym ("MTG") or an office ("Prime Minister"). Pure."""
    for word in run.split():
        bare = word.strip(".'\u2019-")
        if not bare[:1].isupper() or bare.lower() in _OFFICE:
            return False
        if len(bare) > 1 and bare.isupper():
            return False
    return True


def _ends_phrase(after: str) -> bool:
    """BRIEF 766 (6): does the text after a run end the phrase: nothing, a
    mark, a capitalised word (another name breaks the run: "Jon Funk Ryan
    asked"), or a word that starts the next clause? Pure."""
    if not after or not after[0].isspace():
        return True
    nxt = after.split()[0]
    if not nxt[:1].isalpha():
        return True
    return nxt[:1].isupper() or nxt.lower().strip(".,;:!?") in _PHRASE_ENDS


def named_subject(text: object) -> tuple[str, bool]:
    """BRIEF 734: the subject a reason, a goal or a question NAMES, as
    `(name, is_a_person)`, or `("", False)`. A name after a person cue
    (`_PERSON_CUE`: "identify", "who is", `person:`) is a person; else the
    first run of two or more capitalised words is a named subject. Never
    him (`PRIMARY`). No model: a reason that names nothing names nothing.
    Pure."""
    words = _ALTERNATE.sub(r"\1", " ".join(str(text or "").split()))
    if not words:
        return "", False
    for cue in _PERSON_CUE.finditer(words):
        rest = words[cue.end():].lstrip()
        runs = _name_runs(rest)
        first = runs[0] if runs else ""
        if not first or not rest.startswith(first.split()[0]) or person_id(first) == PRIMARY:
            continue
        #: One capitalised word is a name only where the phrase ends with it
        #: ("identify Allison", "Allison's"), never the head of a longer one
        #: ("identify Chinese barbecue pork buns").
        after = rest[len(first):]
        if len(first.split()) >= 2:
            #: BRIEF 766 (6): two capitalised words are a person only where
            #: they LOOK LIKE A NAME and END THE PHRASE: never a title, a
            #: product or an office ("Identify the Star Trek MTG starter set
            #: contents", "Who is the Prime Minister of Canada").
            if _looks_like_a_name(first) and _ends_phrase(after):
                return first, True
        elif not after or not after[0].isspace() or not after.strip()[:1].isalpha():
            return first, True
    for run in _name_runs(words):
        if len(run.split()) >= 2 and person_id(run.split()[0]) != PRIMARY:
            return run, False
    return "", False


def is_page_id(text: object) -> bool:
    return isinstance(text, str) and 0 < len(text) <= 64 and bool(_PAGE_ID.match(text))


def page_key(pid: str) -> str:
    return f"{STATE_PREFIX}{pid}"


def vector_key(pid: str) -> str:
    return f"{VECTOR_PREFIX}{pid}"


def fact_who(key: object) -> str:
    """The `<who>` of a `fact.<who>.<kind>.<slug>` key, or ""."""
    parts = str(key or "").split(".")
    return parts[1] if len(parts) >= 4 and parts[0] == "fact" else ""


def hosts_in(value: object) -> list[str]:
    """BRIEF 762: the distinct hosts of the URLs in a source slot (a string,
    or a list of them), first-seen order, lower case, a leading `www.`
    dropped (`telling.source_label`'s rule). A web lookup named without a
    URL (`web_search`) is no host. Pure."""
    from urllib.parse import urlparse

    items = value if isinstance(value, (list, tuple, set, frozenset)) else [value]
    out: list[str] = []
    for item in items:
        for url in _URL.findall(str(item or "")):
            try:
                host = (urlparse(url).hostname or "").lower()
            except ValueError:
                continue
            host = host[4:] if host.startswith("www.") else host
            if host and "." in host and host not in out:
                out.append(host)
    return out


def given_hosts(value: Iterable[object]) -> list[str]:
    """BRIEF 863 (b): the hosts a filing route hands `file`, each a URL or a
    host already read off one (`hosts_in`'s spelling), distinct, in order.
    Before 863 `file` read them with `hosts_in` alone, which finds hosts only
    inside URLs: the bare hosts route 1 handed it for a goal's finding and a
    searched answer (`hosts_in(...)` already) were dropped at filing, and
    only a finding filed with none given (`row_hosts`) kept its host. Pure."""
    out: list[str] = []
    for item in value:
        text = str(item or "").strip().lower()
        got = hosts_in(text) if "://" in text else (
            [text[4:] if text.startswith("www.") else text]
            if text and "." in text and not re.search(r"[\s/]", text) else [])
        out += [h for h in got if h not in out]
    return out


def row_hosts(store: StoreLike, ref: object, kind: object) -> list[str]:
    """BRIEF 762: the hosts a row was read from, read off the row itself: a
    goal's finding by its sources (`goals.finding_sources`). Every other row
    is given its hosts by the route that files it (`_filing(hosts=)`), or
    has none. Reads one state row; never raises."""
    if str(kind or "") != K_FINDING:
        return []
    try:
        from . import goals

        name = str(ref or "")
        ident = goals.goal_of_key(name)
        n = int(name.rpartition("#")[2])
        state = goals.load(store)
        for goal in [*(state.get("goals") or ()), *(state.get("archived") or ())]:
            if not isinstance(goal, Mapping) or str(goal.get("id") or "").strip() != ident:
                continue
            for f in goal.get(goals.FINDINGS_FIELD) or ():
                if isinstance(f, Mapping) and f.get("n") == n:
                    return hosts_in(goals.finding_sources(f))
    except Exception:  # noqa: BLE001 - a row with no readable source has no host
        log.debug("pages: the hosts of %s could not be read", ref, exc_info=True)
    return []


# ------------------------------------------------------------------ the row


def empty_page(pid: str, *, name: str = "", kind: str = interests.KIND_SUBJECT
               ) -> dict[str, Any]:
    """The page row's shape (design section 4), declared in one place."""
    return {"id": pid, "name": name, "kind": kind, "version": 1,
            "members": [], "unfiled": {}, "counts": {}, "last_touched": None,
            "merged_into": "", "forgotten": False,
            #: The card (`page_cards`): written at night, never on a turn.
            "gist": "", "gist_from": [], "summary": "", "summary_from": [],
            "known": [], "missing": [], "unsure": [], "earlier": [], "open": [],
            "doing": [], "short": {}, "stale": {}, "rev": 0, "card_at": None,
            #: Touched since its card was written: due a write tonight.
            "dirty": False}


def load_page(store: StoreLike, pid: str) -> dict[str, Any] | None:
    """The page row as stored (not followed through a merge), or None."""
    row = read_state(store, page_key(pid))
    note_read(page_key(pid), row)  # BRIEF 551: a guarded writer's base
    if not isinstance(row, Mapping):
        return None
    page = empty_page(pid)
    page.update(row)
    return page


#: BRIEF 869: A PAGE GETS ITS FIRST CARD BY DAY. `file` marks a page with no
#: card that gained a member (a mint is its first member); `save_page` takes
#: the mark off before the write and, once the row has landed, hands the page
#: id to the hook (`on_card_due`): the brain's day card job
#: (`brain.context.page_reads.CardDayJob.kick`, safe from any thread). No
#: hook (a spawned nightly child, a test) is a no-op; the night's card leg
#: still writes every card the day did not.
CARD_DUE_MARK = "_card_due"
_CARD_DUE: dict[str, Callable[[str], Any] | None] = {"hook": None}


def on_card_due(hook: Callable[[str], Any] | None) -> None:
    """Install (or, with None, remove) the hook a page due its first card
    is handed to."""
    _CARD_DUE["hook"] = hook


def _card_due(page: Mapping[str, Any]) -> None:
    """The saved page has members and no card: kick the hook. Never raises."""
    from . import page_cards

    hook = _CARD_DUE["hook"]
    if hook is None or page.get("forgotten") or page.get("merged_into") \
            or not members(page) or page_cards.has_card(page):
        return
    try:
        hook(str(page["id"]))
    except Exception:  # noqa: BLE001 - a kick never costs the write
        log.warning("pages: the day card's kick failed", exc_info=True)


def save_page(store: StoreLike, page: dict[str, Any], *, now: float) -> bool:
    """Write the page row. BRIEF 551: inside a guarded writer
    (`interests.one_writer`) it is a compare-and-set against the row as this
    writer read it; when another process (or thread) wrote the row since,
    this writer's change is MERGED onto that row (`merge_page`) and set
    again, at most `ROW_ATTEMPTS` times, never re-running the writer (whose
    `page.*` ledger rows are already appended). Giving up is an ERROR with
    the row's key, and the row keeps the other writer's value."""
    from . import page_cards

    key = page_key(str(page["id"]))
    #: BRIEF 869: never stored; read once the row has landed.
    due = bool(page.pop(CARD_DUE_MARK, False))
    for _ in range(ROW_ATTEMPTS):
        #: BRIEF 547: a digest's rows are the page's rows at every save, so a
        #: merge that kept this writer's digests over another's withdrawal
        #: (or a withdrawal from a page with no card) still marks it stale.
        page_cards.restale(page, now=now)
        page["counts"] = counts_of(page)
        page["ts"] = now
        page["at"] = iso(now)
        wrote = cas_state(store, key, page, writer=WRITER)
        if wrote is not None:
            if wrote:
                #: BRIEF 941: the index row follows the page as it landed.
                write_index(store, page)
            if wrote and due:
                _card_due(page)
            return wrote
        theirs = read_state(store, key)
        merged = merge_page(base_of(key)[1], page, theirs)
        rebase(key, theirs)
        page.clear()
        page.update(merged)
    log.error("pages: state %s moved under its writer on all %d attempts; gave up, the "
              "row keeps the other writer's value", key, ROW_ATTEMPTS)
    return False


def _by_ref(page: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {str(m.get("ref")): m for m in members(page or {})}


#: BRIEF 546: the page fields `merge_page` merges item by item, not whole.
#: BRIEF 911: a project's work (`mind.projects.WORK_FIELD`) is merged by its
#: entries too, so two writers' steps both stand.
LIST_MERGED = ("jumps", "closed_goals", "work")


def merge_page(base: Mapping[str, Any] | None, mine: Mapping[str, Any],
               theirs: Mapping[str, Any] | None) -> dict[str, Any]:
    """BRIEF 551: a three-way merge of one page row. `base` is the row this
    writer read, `mine` what it would write, `theirs` the row as it is now.
    Theirs is kept and this writer's CHANGES are put on it: a field it
    changed is its; a member it filed or changed is added, one it dropped is
    dropped; an unfiling it made is made. A member the other writer filed is
    kept unless this one unfiled it. A tombstone (3.5) is never merged into:
    either side's stands whole. Pure."""
    if not isinstance(theirs, Mapping) or mine.get("forgotten"):
        return dict(mine)
    base = base if isinstance(base, Mapping) else {}
    if theirs.get("forgotten") and mine.get("forgotten") == base.get("forgotten"):
        return dict(theirs)
    out = dict(theirs)
    for k, v in mine.items():
        if k not in ("members", "unfiled", *LIST_MERGED) \
                and (k not in base or base[k] != v):
            out[k] = v
    #: BRIEF 546: an event list is merged by its items, so a jump the brain
    #: appended (a withdrawn row, `pages.withdraw`) while the night's leg added
    #: its own (a goal closing) keeps both; one this writer spent (a rewrite
    #: clears the jumps it answered) is dropped.
    for k in LIST_MERGED:
        if k not in mine or base.get(k) == mine.get(k):
            continue
        was, have = list(base.get(k) or ()), list(mine.get(k) or ())
        held_list = [x for x in (theirs.get(k) or ()) if x in have or x not in was]
        out[k] = [*held_list, *(x for x in have if x not in was and x not in held_list)]
    b_unf, m_unf = dict(base.get("unfiled") or {}), dict(mine.get("unfiled") or {})
    unf = dict(theirs.get("unfiled") or {})
    unf.update({r: why for r, why in m_unf.items() if b_unf.get(r) != why})
    for r in b_unf:
        if r not in m_unf:
            unf.pop(r, None)
    b_m, m_m, held = _by_ref(base), _by_ref(mine), _by_ref(theirs)
    held.update({r: m for r, m in m_m.items() if b_m.get(r) != m})
    for r in b_m:
        if r not in m_m:
            held.pop(r, None)
    out["members"] = [m for r, m in held.items() if r not in unf]
    out["unfiled"] = unf
    return out


def all_pages(store: StoreLike) -> list[dict[str, Any]]:
    """Every page row, ordered by id. Never raises."""
    try:
        #: BRIEF 940: a key RANGE on `state.key`'s index, not `LIKE` (a scan
        #: of every `state` row: 795's finding; keys are written lower case,
        #: 807's pin), so the read costs the pages and not the whole table.
        rows = store.query("state", where={"key": {
            ">=": STATE_PREFIX, "<": STATE_PREFIX[:-1] + chr(ord(STATE_PREFIX[-1]) + 1)}},
            order="key")
    except Exception:  # noqa: BLE001 - a read never costs the caller
        log.warning("pages: the page rows could not be read", exc_info=True)
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        key = str(row.get("key") or "")
        if isinstance(payload, Mapping) and key.startswith(STATE_PREFIX):
            note_read(key, payload)  # BRIEF 551: `withdraw`'s base
            page = empty_page(key[len(STATE_PREFIX):])
            page.update(payload)
            out.append(page)
    return out


# ------------------------------------------------------------- the index row

#: BRIEF 941 (decision 393, the page split): THE TURN READS A PAGE BY ITS
#: INDEX ROW, NEVER WHOLE. A page row carries its link list, its unfiled
#: members, its refused and retracted lists, its jumps and work: 940 read 354
#: rows as 10.3 MB of JSON (the largest 349 KB) and the turn-side callers
#: (`brain.tools.memory.his_subject_cards`, `brain.context.findings.
#: _page_index`) decoded all of it, ~110 ms inside a `recall_memory` call.
#: Beside each page row the page's one writer (`save_page`, under
#: `interests.one_writer`) keeps `mind.page_index.<id>`: the id, the name, the
#: kind, the card line, the vector key, the refs of its finding members. Its
#: size is the page's standing face, not its history. The page row stays the
#: whole record, read only off the turn (`all_pages`, `load_page`); nothing is
#: deleted. A dead page's index row is a mark only (merged: its target;
#: forgotten: the finding refs a forgotten page still names, so a finding
#: kept there is still kept back), and `standing_index` leaves it out.
INDEX_PREFIX = "mind.page_index."


def index_key(pid: str) -> str:
    return f"{INDEX_PREFIX}{pid}"


def finding_refs(page: Mapping[str, Any]) -> list[str]:
    """The refs of the page's finding members, in order. Pure."""
    return [str(m.get("ref")) for m in members(page)
            if str(m.get("kind") or "") == K_FINDING and m.get("ref")]


def index_row(page: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 941: the page's index row: what a turn-side reader needs and
    nothing of its history. Pure."""
    from . import page_cards

    pid = str(page.get("id") or "")
    row: dict[str, Any] = {"id": pid, "vector_key": vector_key(pid), "page_ts": page.get("ts")}
    if page.get("merged_into"):
        return {**row, "merged_into": str(page.get("merged_into"))}
    if page.get("forgotten"):
        return {**row, "forgotten": True, "findings": finding_refs(page)}
    carded = page_cards.has_card(page)
    return {**row, "name": str(page.get("name") or ""), "kind": str(page.get("kind") or ""),
            "card": page_cards.gist_of(page) if carded else "",
            "summary": " ".join(str(page.get("summary") or "").split()) if carded else "",
            "charge": float(page.get("charge") or 0.0), "findings": finding_refs(page)}


def _later(held: object, mine: object) -> bool:
    try:
        return float(held) > float(mine)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def write_index(store: StoreLike, page: Mapping[str, Any]) -> bool:
    """Write the page's index row from the page as it landed. A row written
    from a LATER save of the page (another process's) is kept. Never raises."""
    key = index_key(str(page.get("id") or ""))
    row = index_row(page)
    held = read_state(store, key)
    if isinstance(held, Mapping) and _later(held.get("page_ts"), row.get("page_ts")):
        return False
    wrote = write_state(store, key, row, writer=WRITER)
    #: BRIEF 943 (c1): a page forgotten (or woken) settles the findings it
    #: keeps in the standing findings' index, by the page's one writer.
    was = bool(held.get("forgotten")) if isinstance(held, Mapping) else False
    if wrote and was != bool(row.get("forgotten")):
        refs = {*(row.get("findings") or ()),
                *((held.get("findings") or ()) if isinstance(held, Mapping) else ())}
        settle_findings(store, writer=WRITER, refs=sorted(str(r) for r in refs if r))
    return wrote


def page_index(store: StoreLike) -> list[dict[str, Any]]:
    """Every index row (dead marks too), ordered by page id, by a key range.
    The turn-side read. Never raises."""
    try:
        rows = store.query("state", where={"key": {
            ">=": INDEX_PREFIX, "<": INDEX_PREFIX[:-1] + chr(ord(INDEX_PREFIX[-1]) + 1)}},
            order="key")
    except Exception:  # noqa: BLE001 - a read never costs the caller
        log.warning("pages: the page index could not be read", exc_info=True)
        return []
    return [dict(row["json"]) for row in rows
            if isinstance(row.get("json"), Mapping)
            and str(row.get("key") or "").startswith(INDEX_PREFIX)]


def standing_index(store: StoreLike) -> list[dict[str, Any]]:
    """The index rows of the pages that stand: no merged, no forgotten."""
    return [r for r in page_index(store)
            if not r.get("merged_into") and not r.get("forgotten")]


def members(page: Mapping[str, Any], *, held: str | None = None) -> list[dict[str, Any]]:
    return [m for m in (page.get("members") or ()) if isinstance(m, dict)
            and (held is None or str(m.get("held") or HELD_KEPT) == held)]


def member(page: Mapping[str, Any], ref: str) -> dict[str, Any] | None:
    return next((m for m in members(page) if m.get("ref") == ref), None)


def counts_of(page: Mapping[str, Any]) -> dict[str, int]:
    """Members by kind, with the candidates counted apart."""
    out: dict[str, int] = {}
    for m in members(page):
        if str(m.get("held") or HELD_KEPT) == HELD_CANDIDATE:
            out["candidates"] = out.get("candidates", 0) + 1
            continue
        kind = str(m.get("kind") or "")
        out[kind] = out.get(kind, 0) + 1
    return out


def forgotten_ids(store: StoreLike) -> set[str]:
    """The page ids `people.forget` tombstoned (`mind.people.forgotten`),
    and, BRIEF 922, the pages set back to a candidate (`held_ids`): neither
    is filed to, carded or shown until it is a page again."""
    from . import people

    try:
        gone = {person_id(n) for n in (people.load(store).get("forgotten") or ())} - {""}
    except Exception:  # noqa: BLE001
        log.warning("pages: the forgotten list could not be read", exc_info=True)
        gone = set()
    return gone | held_ids(store)


def held_ids(store: StoreLike) -> set[str]:
    """BRIEF 922: the interest entries set back to a candidate (`HELD_FIELD`).
    Never raises (an unread row holds none back)."""
    try:
        state = interests.load(store)
    except Exception:  # noqa: BLE001
        log.warning("pages: the held candidates could not be read", exc_info=True)
        return set()
    return {str(e.get(interests.ID_FIELD) or "") for e in interests.entries(state, status=None)
            if e.get(HELD_FIELD)} - {""}


# ------------------------------------------------------------ the standing


def run_source(store: StoreLike, run_id: object, cache: dict[str, str] | None = None) -> str:
    """The `turns.source` of the turn of his a run answered, or "" when the
    run has no such turn (a robot-started pass) or cannot be read."""
    rid = str(run_id or "").strip()
    if not rid:
        return ""
    if cache is not None and rid in cache:
        return cache[rid]
    found = ""
    try:
        rows = store.query("turns", where={"run_id": rid, "role": "user"}, limit=1)
        found = str((rows[0].get("source") if rows else "") or "")
    except Exception:  # noqa: BLE001
        log.warning("pages: a run's turn could not be read", exc_info=True)
    if cache is not None:
        cache[rid] = found
    return found


def fact_standing(payload: Mapping[str, Any], turn_source: str = "") -> str:
    """A fact's standing from its origin. An overheard turn is `heard`
    whatever provenance the model wrote; a pass that is not a turn of his is
    `thought`; else `stated` is told and `observed` is seen. Pure.

    BRIEF 597: a row whose standing was set to `thought` in code (an
    inner-life pass's inference) is a thought, whoever reads it."""
    if str(payload.get("standing") or "") == THOUGHT:
        return THOUGHT
    if turn_source == OVERHEARD_SOURCE:
        return HEARD
    if turn_source and turn_source not in HIS_SOURCES:
        return THOUGHT
    provenance = str(payload.get("provenance") or "stated").strip().lower()
    if provenance == "stated":
        return TOLD
    if provenance == "observed":
        return SEEN
    return THOUGHT


def turn_standing(source: object) -> str:
    """A turn's standing: his (voice, web) is told, overheard is heard,
    anything else is the robot's own. Pure."""
    src = str(source or "")
    if src in HIS_SOURCES:
        return TOLD
    return HEARD if src == OVERHEARD_SOURCE else THOUGHT


def ledger_standing(source: object) -> str:
    """A ledger row's standing by its source: a reflective source is thought
    (the firewall, `common.REFLECTIVE_SOURCES`), perception is seen, and the
    rest is thought too -- a marked moment is the robot's own note. Pure."""
    src = str(source or "")
    if src in REFLECTIVE_SOURCES:
        return THOUGHT
    return SEEN if src == "perception" else THOUGHT


# -------------------------------------------------------------- the series


def series(store: StoreLike, events: Sequence[str] = MEMBER_EVENTS) -> list[dict[str, Any]]:
    """The `page.*` rows, oldest first, through the `(source, event, id)`
    index. Raises on a store fault: a pass that cannot read the truth must
    not rebuild a view from nothing."""
    rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": list(events)},
                       order="id")
    out = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, Mapping) and payload.get("event") in events:
            out.append({**payload, "_id": row.get("id")})
    return out


def membership(rows: Iterable[Mapping[str, Any]]
               ) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, dict[str, str]]]:
    """Fold the series into `(members, unfiled)`: `members[page][ref]` is the
    member as last filed, `unfiled[page][ref]` the reason it was ruled out.
    An unfiled ref is never a member again (3.3: "never offered to this page
    again"). Pure."""
    held: dict[str, dict[str, dict[str, Any]]] = {}
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        pid, ref = str(row.get("page") or ""), str(row.get("ref") or "")
        if not pid or not ref:
            continue
        event = row.get("event")
        if event == EV_UNFILED:
            held.get(pid, {}).pop(ref, None)
            out.setdefault(pid, {})[ref] = str(row.get("why") or "")
        elif event == EV_FILED and out.get(pid, {}).get(ref) in REFILED_AFTER:
            out[pid].pop(ref)
            held.setdefault(pid, {})[ref] = _member_of(row)
        elif ref in out.get(pid, {}):
            continue
        elif event == EV_FILED:
            if ref not in held.get(pid, {}):
                held.setdefault(pid, {})[ref] = _member_of(row)
        elif event == EV_KEPT and ref in held.get(pid, {}):
            held[pid][ref]["held"] = HELD_KEPT
    return held, out


def _member_of(row: Mapping[str, Any]) -> dict[str, Any]:
    via = str(row.get("via") or VIA_KEY)
    out = {"ref": str(row.get("ref") or ""), "kind": str(row.get("kind") or ""),
           "via": via, "words": [str(w) for w in (row.get("words") or ())],
           "standing": str(row.get("standing") or THOUGHT),
           "held": HELD_CANDIDATE if via == VIA_MATCHED else HELD_KEPT,
           "at": row.get("of") or row.get("ts"), "filed_at": row.get("ts")}
    if row.get("text"):
        out["text"] = str(row["text"])
    if row.get("hosts"):
        #: BRIEF 762: the hosts it was read from, stored when it was filed.
        out["hosts"] = [str(h) for h in row["hosts"]]
    return out


# ------------------------------------------------------------ the one filer

#: **BRIEF 738 (1): A THOUGHT IS NEVER FILED AS A FACT ABOUT A PERSON.** 737's
#: audit: 103 `fact.ryan.*` rows of standing thought were filed on his page,
#: which is a profile of what he is (669), because the one filer had no
#: standing check. A fact of standing thought or heard is not filed on a
#: person's page, his or anyone's, whatever route offers it; it stays the
#: robot's own thought, held beside his facts (597). Kept on a subject page.
NOT_ABOUT_A_PERSON: frozenset[str] = frozenset({THOUGHT, HEARD})
#: The reason a repaired filing leaves a person's page (`tools/repair_738_thoughts.py`).
WHY_NOT_ABOUT_A_PERSON = "a thought is not a fact about a person (738)"


def is_person_page(page: Mapping[str, Any]) -> bool:
    """His page, or a page of kind person. Pure."""
    return (str(page.get("id") or "") == PRIMARY
            or str(page.get("kind") or "") == interests.KIND_PERSON)



def file(store: StoreLike, page: dict[str, Any], ref: str, *, kind: str, via: str,
         standing: str, now: float, words: Sequence[str] = (), of: object = None,
         text: str = "", moved_from: str = "", dirty: bool = True,
         hosts: Sequence[str] | None = None) -> bool:
    """File one row to one page: ONE `page.filed` ledger row, and the member
    on the page dict (the caller saves the row). False, and nothing written,
    when the ref is already a member, was unfiled from this page, or the page
    is a tombstone. The raw row is never touched.

    BRIEF 762: THE HOST IS STORED WHEN THE ROW IS FILED. `hosts` is what the
    filing route read the row from; None reads it off the row (`row_hosts`).
    A row with a host is one that resolves to a URL (a position's source)."""
    ref = str(ref or "").strip()
    ruled = page.get("unfiled") or {}
    if str(page.get("id") or "") == PRIMARY and kind not in HIS_PAGE_KINDS:
        return False  # BRIEF 669: his page is a profile (`HIS_PAGE_KINDS`)
    if kind == K_FACT and standing in NOT_ABOUT_A_PERSON and is_person_page(page):
        return False  # BRIEF 738 (1): a thought (or heard) is no fact about a person
    if not ref or page.get("forgotten") or member(page, ref) is not None \
            or (ref in ruled and ruled[ref] not in REFILED_AFTER):
        return False
    row = {"event": EV_FILED, "page": str(page["id"]), "ref": ref, "kind": kind,
           "via": via, "words": [str(w) for w in words],
           "standing": standing if standing in STANDINGS else THOUGHT,
           "at": round(float(now), 3), "ts": iso(now)}
    stamp = epoch(of)
    if stamp is not None:
        row["of"] = iso(stamp)
    if text:
        row["text"] = truncate(" ".join(str(text).split()), TEXT_CHARS)
    if moved_from:
        #: The nightly writer ruled it out of that page and named this one.
        row["from"] = moved_from
    got_hosts = given_hosts(hosts) if hosts is not None else row_hosts(store, ref, kind)
    if got_hosts:
        row["hosts"] = got_hosts
    if append_ledger(store, LEDGER_SOURCE, row, writer=WRITER) is None:
        return False
    page["members"] = [*members(page), _member_of(row)]
    page["unfiled"] = {k: v for k, v in ruled.items() if k != ref}
    page["last_touched"] = iso(now)
    #: `dirty=False`: the page's own question about a gap is not news to it.
    page["dirty"] = bool(page.get("dirty")) or dirty
    #: BRIEF 869: a page with no card that gained a member is due its first
    #: card by day, kicked when this page is saved (`save_page`).
    from . import page_cards

    if not page_cards.has_card(page):
        page[CARD_DUE_MARK] = True
    return True


def keep(store: StoreLike, page: dict[str, Any], ref: str, *, now: float) -> bool:
    """The nightly writer was shown a candidate and did not rule it out: ONE
    `page.kept` row, and the member counts from here on."""
    found = member(page, ref)
    if found is None or found.get("held") != HELD_CANDIDATE:
        return False
    if append_ledger(store, LEDGER_SOURCE, {
            "event": EV_KEPT, "page": str(page["id"]), "ref": ref,
            "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER) is None:
        return False
    found["held"] = HELD_KEPT
    return True


def unfile(store: StoreLike, page: dict[str, Any], ref: str, *, why: str, now: float,
           to: str = "", strike: bool = True) -> bool:
    """Rule a row out of a page: ONE `page.unfiled` row with its reason; the
    member leaves the view and is never offered to this page again. The card
    lines that cite it are struck at once, in code (`page_cards.strike`), and
    a card that changed keeps its previous version."""
    ref = str(ref or "").strip()
    if not ref or ref in (page.get("unfiled") or {}):
        return False
    row = {"event": EV_UNFILED, "page": str(page["id"]), "ref": ref,
           "why": truncate(" ".join(str(why or "").split()), 200),
           "at": round(float(now), 3), "ts": iso(now)}
    if to:
        row["to"] = to
    if append_ledger(store, LEDGER_SOURCE, row, writer=WRITER) is None:
        return False
    page["members"] = [m for m in members(page) if m.get("ref") != ref]
    page["unfiled"] = {**(page.get("unfiled") or {}), ref: row["why"]}
    #: BRIEF 935a: a link follows its ground: one resting on this row goes.
    from . import page_links

    page_links.ground_gone(store, page, ref, why=row["why"], now=now)
    if strike:
        from . import page_cards

        old = page_cards.card_view(page) if page_cards.has_card(page) else None
        if old is not None and page_cards.strike(page, ref, now=now):
            page_cards.record_version(store, page, old, now=now, why=row["why"])
        #: BRIEF 550: an alias resting on this row alone goes with it.
        page_cards.strike_names(page, ref)
    return True


def sync_names(state: dict[str, Any], pages_: Iterable[Mapping[str, Any]]) -> bool:
    """BRIEF 550: each page's `names` (struck at once with their rows) put on
    its interest entry, where the one matcher reads them. Only a page whose
    names the card writer set (`names_from`) is read. Returns whether the
    interests row changed (the caller saves it). Pure."""
    changed = False
    for page in pages_:
        if "names_from" not in page or page.get("forgotten"):
            continue
        entry = interests.by_id(state, str(page.get("id") or ""))
        names = [str(n) for n in (page.get("names") or ())]
        if entry is not None and list(entry.get(interests.NAMES_FIELD) or ()) != names:
            entry[interests.NAMES_FIELD] = names
            changed = True
    return changed


# -------------------------------------------------- which page a row goes to


def mint_refusal(store: StoreLike | None, name: object, *, kind: str, standing: str,
                 forgotten: Iterable[str] = ()) -> str:
    """Why no page may be minted for `name`, or "". Ruling 1 (standing),
    `interests.minted_refusal` (a subject, never a task, a goal's title or the
    robot's own workings), 3.5 (a forgotten person). BRIEF 669: he is minted
    like anyone else; 3.1's refusal of his page is gone."""
    from . import people

    text = " ".join(str(name or "").split())
    if standing not in MINTING:
        return REFUSED_NOT_MINTING
    if kind == interests.KIND_PERSON:
        pid = person_id(text)
        if not pid:
            return REFUSED_NO_NAME
        if pid in set(forgotten):
            return REFUSED_FORGOTTEN
        if people.is_stranger_key(text):
            return "a stranger's handle is not a person"
        #: BRIEF 734 (4): a person's name is never a goal's title, though a
        #: goal's title may hold it ("identify Jon Funk"): a task or a
        #: non-subject is still refused, the goal-title rule is not read.
        return interests.minted_refusal(text, None)
    return interests.minted_refusal(text, store)


def resolve_entry(state: Mapping[str, Any], *, pid: str = "", subject: object = "",
                  lexicon: Any = None) -> dict[str, Any] | None:
    """The interest entry a row belongs to, followed through a merge: by id
    when `pid` is given (a person's slug), else a person page that goes by
    the subject's own slug, else the one matcher's entry
    (`interests.subject_entry`). None when no entry holds it. Pure."""
    if pid:
        entry = interests.by_id(state, pid)
        return interests._merged_target(state, entry) if entry is not None else None
    words = " ".join(str(subject or "").split())
    if not words:
        return None
    named = interests.by_id(state, person_id(words))
    if named is not None and interests.kind_of(named) == interests.KIND_PERSON:
        return interests._merged_target(state, named)
    return interests.subject_entry(state, words, lexicon)


def mint(store: StoreLike, state: dict[str, Any], name: object, *, kind: str, ref: str,
         now: float, standing: str, forgotten: Iterable[str] = ()) -> dict[str, Any] | None:
    """Mint the interest entry a filed row needs, at the weak `filed`
    increment, through the one writer (`interests.touch`). None when refused
    (`mint_refusal`). The caller saves the interests row."""
    text = truncate(" ".join(str(name or "").split()), interests.TOPIC_CHARS)
    if mint_refusal(store, text, kind=kind, standing=standing, forgotten=forgotten):
        return None
    ident = person_id(text) if kind == interests.KIND_PERSON else interests.new_id(state, text)
    if interests.by_id(state, ident) is not None:
        #: BRIEF 735: an id already held is never minted again: `touch` by
        #: id would feed the entry that holds it (another subject, under
        #: this name), and two entries under one id make `by_id` ambiguous.
        log.info("pages: no page minted for %r: its id %r is already held", text, ident)
        return None
    got = interests.touch(state, text, source=interests.SOURCE_FILED, ref=ref, now=now,
                          ident=ident, kind=kind)
    if got in (interests.REFUSED, interests.META_REFUSED):
        return None
    return interests.by_id(state, ident)


# ------------------------------------------- BRIEF 922: a held candidate

#: **BRIEF 922: ONE STRAY READ DOES NOT START A SUBJECT.** A page proposed by
#: a card writer's `not_about` re-file (`page_cards.refile_ruled`) whose only
#: member would be a search or fetch read is HELD AS A CANDIDATE: ONE
#: `EV_CANDIDATE` row (the proposal: its subject, the read, the read's run
#: and query), the read filed to no page, no interest entry, so no card and
#: no page-born curiosity. It becomes a page (`EV_CANDIDATE_MADE`) on a
#: second, INDEPENDENT mention of the same subject (`independent`: another
#: row, not of the read's run, not the same query): another read or a
#: route-1 row the meaning leg (863b2, `brain.context.page_reads`) judges onto
#: it (`read_plan_inputs` offers each open candidate as a target), another
#: read re-filed to it, or an entry minted as now (his turn, a lookup made on
#: purpose) that the one matcher finds it under (`nightly`). Nothing else
#: about minting changes.
EV_CANDIDATE = "page.candidate"
EV_CANDIDATE_MADE = "page.candidate_made"
CANDIDATE_PREFIX = "candidate:"
#: On an interest entry set back to a candidate (922's catch-up): its page is
#: a tombstone (`forgotten_ids`), its entry faded and touched by nothing
#: (`interests.touch`) until a second mention makes it a page again.
HELD_FIELD = interests.HELD_FIELD


def is_read_ref(ref: object) -> bool:
    """Is this a web read's ref (`tool_calls:<id>`)? Pure."""
    return str(ref or "").startswith(READ_PREFIX)


def candidate_id(subject: object) -> str:
    """The candidate's id: `candidate:<the subject's slug>`. Pure."""
    return CANDIDATE_PREFIX + (interests.id_slug(subject) or "subject")


def read_facts(store: StoreLike, ref: object) -> dict[str, Any]:
    """`{run, query}` of a read's `tool_calls` row (`read_of`), or {} for
    any other ref or an unread row. Never raises."""
    if not is_read_ref(ref):
        return {}
    try:
        rid = int(str(ref)[len(READ_PREFIX):])
        row = next(iter(store.query("tool_calls", where={"id": rid})), None)
    except Exception:  # noqa: BLE001 - an unread read is judged by its ref alone
        return {}
    read = read_of(dict(row)) if row is not None else None
    return {"run": read["run"], "query": read["query"]} if read else {}


def open_candidates(store: StoreLike) -> list[dict[str, Any]]:
    """Every candidate proposed and not yet made a page, oldest first (the
    first proposal of each id is the one kept). Raises on a store fault."""
    rows = store.query("ledger", where={"source": LEDGER_SOURCE,
                                        "event": [EV_CANDIDATE, EV_CANDIDATE_MADE]},
                       order="id")
    held: dict[str, dict[str, Any]] = {}
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        cid = str(payload.get("candidate") or "")
        if not cid:
            continue
        if payload.get("event") == EV_CANDIDATE_MADE:
            held.pop(cid, None)
        elif cid not in held:
            held[cid] = dict(payload)
    return list(held.values())


def candidate_for(store: StoreLike, subject: object = "", *, lexicon: Any = None,
                  entry_id: str = "", cid: str = "") -> dict[str, Any] | None:
    """The open candidate for `subject` (its id, or the one matcher), for the
    entry set back as `entry_id`, or by its own id `cid`; else None."""
    want = cid or (candidate_id(subject) if subject else "")
    for cand in open_candidates(store):
        if (want and cand.get("candidate") == want) \
                or (entry_id and cand.get("entry") == entry_id) \
                or (subject and not cid and interests.same_subject(
                    cand.get("subject"), subject, lexicon)):
            return cand
    return None


def independent(store: StoreLike, cand: Mapping[str, Any], item: Mapping[str, Any]) -> bool:
    """Is `item` (a member, a read, a route-1 row) a mention of the
    candidate's subject that is not the read it came from: another ref, not
    of the read's own run, not a read for the same query? Reads only.

    BRIEF 961 (c): an overheard row is no mention: a subject heard only in
    room talk has no page until something said to it, found or seen names it."""
    ref = str(item.get("ref") or "")
    if not ref or ref == str(cand.get("ref") or ""):
        return False
    if str(item.get("standing") or "") == HEARD:
        return False
    facts = read_facts(store, ref) if not item.get("query") else {}
    run = str(item.get("run") or facts.get("run") or "")
    if run and run == str(cand.get("run") or ""):
        return False
    query = _phrase(item.get("query") or facts.get("query"))
    return not (is_read_ref(ref) and query and query == _phrase(cand.get("query")))


def hold_candidate(store: StoreLike, subject: object, *, kind: str, member_: Mapping[str, Any],
                   from_page: str, now: float, entry: str = "") -> dict[str, Any] | None:
    """ONE `EV_CANDIDATE` row: the proposal kept, the read filed nowhere.
    `entry` names an interest entry set back (922's catch-up). Returns the
    row, or None when it was not written."""
    text = truncate(" ".join(str(subject or "").split()), interests.TOPIC_CHARS)
    ref = str(member_.get("ref") or "")
    facts = read_facts(store, ref)
    row = {"event": EV_CANDIDATE, "candidate": candidate_id(text), "subject": text,
           "kind": kind, "ref": ref, "row_kind": str(member_.get("kind") or K_READ),
           "run": str(facts.get("run") or ""), "query": str(facts.get("query") or ""),
           "from": from_page, "standing": str(member_.get("standing") or FOUND),
           "at": round(float(now), 3), "ts": iso(now)}
    if entry:
        row["entry"] = entry
    if member_.get("at"):
        row["of"] = str(member_.get("at"))
    if member_.get("text"):
        row["text"] = truncate(" ".join(str(member_["text"]).split()), TEXT_CHARS)
    if member_.get("hosts"):
        row["hosts"] = [str(h) for h in member_["hosts"]]
    return row if append_ledger(store, LEDGER_SOURCE, row, writer=WRITER) is not None else None


def revive(store: StoreLike, state: dict[str, Any], cand: Mapping[str, Any], *, now: float,
           by_ref: str, forgotten: set[str] | None = None) -> dict[str, Any] | None:
    """The interest entry a candidate becomes, ON `state` ONLY (the caller
    saves it): the entry set back, un-held and touched by `by_ref`, or one
    minted under the usual refusal (`mint`, from the read: found). None when
    refused."""
    ident = str(cand.get("entry") or "")
    entry = interests.by_id(state, ident) if ident else None
    if entry is not None:
        entry.pop(HELD_FIELD, None)
        entry["status"] = interests.ACTIVE
        entry.pop("faded_at", None)
        interests.touch(state, entry.get("topic"), source=interests.SOURCE_FILED,
                        ref=by_ref, now=now, ident=ident)
    else:
        entry = mint(store, state, cand.get("subject"),
                     kind=str(cand.get("kind") or interests.KIND_SUBJECT),
                     ref=str(cand.get("ref") or by_ref), now=now,
                     standing=FOUND, forgotten=forgotten or ())
    if entry is not None and forgotten is not None:
        forgotten.discard(str(entry.get(interests.ID_FIELD) or ""))
    return entry


def revive_op(entry: Mapping[str, Any], *, ref: str, now: float
              ) -> Callable[[dict[str, Any]], None]:
    """BRIEF 551: `revive`'s change, re-applied to a re-read interests row."""
    ident, topic = str(entry.get(interests.ID_FIELD) or ""), entry.get("topic")
    kind = interests.kind_of(entry)

    def again(st: dict[str, Any]) -> None:
        got = interests.by_id(st, ident)
        if got is None:
            interests.touch(st, topic, source=interests.SOURCE_FILED, ref=ref, now=now,
                            ident=ident, kind=kind)
        elif got.get(HELD_FIELD):
            got.pop(HELD_FIELD, None)
            got["status"] = interests.ACTIVE
            got.pop("faded_at", None)
    return again


def seat(store: StoreLike, page: dict[str, Any], cand: Mapping[str, Any], *, now: float,
         by_ref: str) -> bool:
    """The candidate made a page: its read filed on `page` (the caller saves
    it) and ONE `EV_CANDIDATE_MADE` row. Returns whether the row was written."""
    page["forgotten"] = False
    page.pop("candidate", None)
    ref = str(cand.get("ref") or "")
    if ref:
        file(store, page, ref, kind=str(cand.get("row_kind") or K_READ), via=VIA_MEANING,
             standing=str(cand.get("standing") or FOUND), now=now, of=cand.get("of"),
             text=str(cand.get("text") or ""),
             hosts=list(cand["hosts"]) if cand.get("hosts") else None)
    return append_ledger(store, LEDGER_SOURCE, {
        "event": EV_CANDIDATE_MADE, "candidate": str(cand.get("candidate") or ""),
        "subject": str(cand.get("subject") or ""), "page": str(page["id"]), "ref": by_ref,
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER) is not None


def candidate_page(store: StoreLike, entry: Mapping[str, Any]) -> dict[str, Any]:
    """The page row a revived candidate's entry is seated on."""
    pid = str(entry.get(interests.ID_FIELD) or "")
    page = load_page(store, pid) or empty_page(pid)
    page["name"] = str(entry.get("topic") or "")
    page["kind"] = interests.kind_of(entry)
    page["merged_into"] = ""
    return page


def candidate_targets(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 922: each open candidate as a meaning-leg target (`read_targets`'
    shape), its id `candidate:<slug>`. Raises on a store fault."""
    out = []
    for cand in open_candidates(store):
        name = " ".join(str(cand.get("subject") or "").split())
        if name:
            out.append({"id": str(cand["candidate"]), "name": name, "card": "",
                        "embed": name, "phrases": [p for p in [_phrase(name)] if p]})
    return out


def _make_candidate_page(store: StoreLike, item: Mapping[str, Any], cid: str, *, now: float
             ) -> dict[str, Any] | None:
    """The meaning leg named a candidate for `item`: when it is an
    independent mention, the candidate is made a page (the interests row
    saved FIRST, so a moved row re-runs the writer before any page row is
    written) and its page returned, its read on it; else None."""
    cand = candidate_for(store, cid=cid)
    if cand is None or not independent(store, cand, item):
        return None
    state = interests.load(store)
    entry = revive(store, state, cand, now=now, by_ref=str(item.get("ref") or ""))
    if entry is None:
        return None
    interests.save(store, state, now=now)
    page = candidate_page(store, entry)
    seat(store, page, cand, now=now, by_ref=str(item.get("ref") or ""))
    save_page(store, page, now=now)
    return page


# ---------------------------------------------------- route 1: by key (3.2)


def _filing(*, ref: str, kind: str, standing: str, of: object = None, text: str = "",
            pid: str = "", subject: str = "", name: str = "",
            page_kind: str = interests.KIND_SUBJECT, may_mint: bool = False,
            via: str = VIA_KEY, words: Sequence[str] = (), fallback: str = "",
            link_to: str = "", hosts: Sequence[str] | None = None,
            by_meaning: bool = False) -> dict[str, Any]:
    return {"ref": ref, "kind": kind, "standing": standing, "of": of, "text": text,
            "pid": pid, "subject": subject, "name": name or subject,
            "page_kind": page_kind, "may_mint": may_mint, "via": via,
            "words": [str(w) for w in words], "fallback": fallback, "link_to": link_to,
            #: BRIEF 762: what the row was read from; None, read off the row.
            "hosts": None if hosts is None else list(hosts),
            #: BRIEF 864: on a subject page only by its meaning (`deferred`).
            "by_meaning": bool(by_meaning)}


#: BRIEF 734 (3): a question's research is `brain.context.findings`'s
#: `curiosity.finding` row (source `route`), respelled: `mind` does not import
#: `brain` (a test holds the two equal). One carrying a `source_url` is a
#: finding from a source: the question it answers stands as `found`.
CURIOSITY_FINDING_EVENT = "curiosity.finding"
CURIOSITY_FINDING_SOURCE = "route"
#: BRIEF 734 (2): the link a goal's own subject page keeps to the broad
#: interest the goal was under (`page_links.keep_pair`'s source).
GOAL_LINK_SOURCE = "goal"


#: BRIEF 734 (3): a `source_url` that is a URL or a web lookup. The field is
#: the inner life's own words for where a detail came from, and most name a
#: camera look, a turn or a recall: those are not a finding from a source.
_WEB_SOURCE = re.compile(
    r"https?://|\bweb_(?:fetch|search)\b|\b[a-z0-9-]+\.(?:com|org|net|ca|io|gov|edu|uk|info)"
    r"(?:/|\b)", re.I)


def sourced_curiosities(store: StoreLike) -> set[str]:
    """BRIEF 734 (3): the question keys with a `curiosity.finding` row whose
    `source_url` carries a URL or a web lookup (`_WEB_SOURCE`). Raises on a
    store fault, as the rest of route 1 does."""
    #: BRIEF 798b (7): the one event as an equality, so the read seeks
    #: `ledger_source_event_id`; an `IN` list walks the source on the live plan.
    rows = store.query("ledger", where={"source": CURIOSITY_FINDING_SOURCE,
                                        "event": CURIOSITY_FINDING_EVENT}, order="id")
    out: set[str] = set()
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, Mapping) and payload.get("event") == CURIOSITY_FINDING_EVENT \
                and _WEB_SOURCE.search(str(payload.get("source_url") or "")):
            out.add(str(payload.get("key") or ""))
    return out


def goal_named(goal: Mapping[str, Any]) -> tuple[str, bool]:
    """BRIEF 734 (2): the person, thing or place a goal NAMES as what it is
    about, `(name, is_a_person)`, or `("", False)`: its `about` (a person, as
    a question's is), a name its title or its own subject puts after a person
    cue ("identify Jon Funk"), else a name its own subject holds ("Jon Funk's
    identity and role ..."). Pure."""
    about = " ".join(str(goal.get("about") or "").split())
    if about and is_a_name(about):
        return about, True
    title = named_subject(goal.get("title"))
    if title[1]:
        return title
    own = named_subject(goal.get("subject"))
    if own[0]:
        return own
    #: A title is a task, never a subject (498): only a person cue in it names one.
    return "", False


def goal_broad(goal: Mapping[str, Any]) -> str:
    """BRIEF 734 (2): the broad interest a goal sits under: its `interest`
    (the one its findings fed), else the interest it cites. Pure."""
    from . import goals

    held = " ".join(str(goal.get(goals.INTEREST_FIELD) or "").split())
    if held:
        return held
    for src in (goal.get(goals.FROM_FIELD) or ()):
        if isinstance(src, Mapping) and src.get("kind") == goals.CITE_INTEREST:
            return " ".join(str(src.get("ref") or "").split())
    return ""


#: BRIEF 807: the page rows and the fact rows, each as ONE ROW (a JSON array
#: of `[key, json]`), over a range of `state`'s key index. Many rows stepped
#: one at a time let go of the GIL at each, and beside the brain's busy
#: threads each waits its turn back (799c); the collect's look read the 203
#: pages twice and the 567 facts once FOR EACH ITEM it looked at. The range
#: is the prefix's (`/` follows `.`), which the index seeks where `LIKE` scans.
_ONE_READ_SQL = ("SELECT json_group_array(json_array(key, json(json))) FROM state "
                 "WHERE key >= ? AND key < ?")
PAGES_ONE_READ: tuple[str, tuple[str, str]] = (
    _ONE_READ_SQL, (STATE_PREFIX, STATE_PREFIX[:-1] + "/"))
FACTS_ONE_READ: tuple[str, tuple[str, str]] = (
    _ONE_READ_SQL, (FACT_PREFIX, FACT_PREFIX[:-1] + "/"))


def _one_read(store: StoreLike, read: tuple[str, tuple[str, str]]
              ) -> list[tuple[str, Any]] | None:
    """`[(key, payload)]` by key, in one row; None when the store cannot
    (no `read_sql`, or a row whose json is not JSON), for the caller's
    many-row read."""
    read_sql = getattr(store, "read_sql", None)
    if read_sql is None:
        return None
    try:
        rows = read_sql(*read)
        raw = rows[0][0] if rows else "[]"
        pairs = json.loads(raw or "[]")
    except Exception:  # noqa: BLE001 - the many-row read is the way back
        return None
    return sorted(((str(k), v) for k, v in pairs), key=lambda kv: kv[0])


def pages_one_read(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 807: `all_pages` in one row (`PAGES_ONE_READ`): the same pages
    in the same order. Never raises."""
    got = _one_read(store, PAGES_ONE_READ)
    if got is None:
        return all_pages(store)
    out = []
    for key, payload in got:
        if isinstance(payload, Mapping) and key.startswith(STATE_PREFIX):
            note_read(key, payload)  # BRIEF 551: `withdraw`'s base
            page = empty_page(key[len(STATE_PREFIX):])
            page.update(payload)
            out.append(page)
    return out


def fact_rows_one_read(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    """BRIEF 807: `_fact_rows` in one row (`FACTS_ONE_READ`). Raises as
    `_fact_rows` does on a store fault."""
    got = _one_read(store, FACTS_ONE_READ)
    if got is None:
        return _fact_rows(store)
    return [(key, payload) for key, payload in got
            if isinstance(payload, dict) and fact_who(key)]


def _fact_rows(store: StoreLike) -> list[tuple[str, dict[str, Any]]]:
    rows = store.query("state", where={"key": {"like": f"{FACT_PREFIX}%"}}, order="key")
    return [(str(r.get("key") or ""), r["json"]) for r in rows
            if isinstance(r.get("json"), dict) and fact_who(r.get("key"))]


def collect_keyed(store: StoreLike, state: Mapping[str, Any], *, day: str
                  ) -> tuple[list[dict[str, Any]], set[str]]:
    """Route 1: every row that names its page by key. Returns `(filings,
    withdrawn)`: what to file, and the fact keys no longer in force (which
    leave every page). Reads only; raises on a store fault."""
    from . import goals, people, residents

    out: list[dict[str, Any]] = []
    withdrawn: set[str] = set()
    sources: dict[str, str] = {}
    for key, payload in _fact_rows(store):
        if not payload.get("fact"):
            continue
        if not people.tool_fact_in_force(payload, date=day):
            withdrawn.add(key)
            continue
        who = fact_who(key)
        standing = fact_standing(payload, run_source(store, payload.get("run_id"), sources))
        #: BRIEF 669: his facts are his page's by key, and still reach the
        #: subjects they name by the matcher (route 3, `own` skips his page).
        if who != PRIMARY and not _keys_a_person(store, payload):
            #: 541: brief 540 keys his answer under the question's `topic`
            #: when it names no person (`people.told_about`), so that
            #: `<who>` is a subject: its page is found by the one matcher and
            #: minted as a subject, never as a person.
            out.append(_filing(ref=key, kind=K_FACT, standing=standing,
                               of=payload.get("last_seen") or payload.get("first_seen"),
                               subject=str(payload.get("who") or who), may_mint=True,
                               by_meaning=True))
            continue
        out.append(_filing(ref=key, kind=K_FACT, standing=standing,
                           of=payload.get("last_seen") or payload.get("first_seen"),
                           pid=who, name=str(payload.get("who") or who),
                           page_kind=interests.KIND_PERSON, may_mint=True))
    for key, record in (people.load(store).get("people") or {}).items():
        if not isinstance(record, Mapping) or slug(key) == PRIMARY:
            continue
        name = str(record.get("display") or key)
        out.append(_filing(ref=f"{PEOPLE_REF_PREFIX}{key}", kind=K_PERSON, standing=SEEN,
                           of=record.get("first_met"), pid=person_id(key), name=name,
                           page_kind=interests.KIND_PERSON, may_mint=True))
    researched = sourced_curiosities(store)
    for key, row in residents.read_curiosities(store):
        question = str(row.get("question") or row.get("text") or "").strip()
        if not question or residents.is_arm(key, row):
            continue
        #: BRIEF 790 (2): a question he had taken back leaves every page and
        #: is never filed again (`curiosity.take_back`, the mark it leaves).
        if row.get(TAKEN_BACK_FIELD):
            withdrawn.update((key, f"{key}{ANSWER_SUFFIX}"))
            continue
        topic = str(row.get("topic") or "").strip()
        about = str(row.get("about") or "").strip()
        sourced = bool(str(row.get("resolved_source") or "").strip())
        #: BRIEF 734 (3): researched from a source (a `curiosity.finding`
        #: with its `source_url`) it was FOUND; answered from a source, it
        #: stands as its answer does (`answer_standing`: searched is found,
        #: looked is seen, his turn is told) when its topic is a NAME. Such a
        #: question may start its subject's page; one of thought cannot.
        standing = FOUND if key in researched else (
            answer_standing(store, row) if sourced and is_a_name(topic) else THOUGHT)
        base = {"ref": key, "kind": K_CURIOSITY, "standing": FOUND if sourced else THOUGHT,
                "of": row.get("last_seen") or row.get("created") or row.get("first_seen")}
        if standing in MINTING:
            base["standing"] = standing
        said, person = named_subject(question)
        if topic.lower().startswith("person:"):
            who = topic.split(":", 1)[1].strip()
            out.append(_filing(**base, pid=person_id(who), name=who,
                               page_kind=interests.KIND_PERSON,
                               may_mint=standing in MINTING and is_a_name(who)))
        elif about and person_id(about) != PRIMARY:
            out.append(_filing(**base, pid=person_id(about), name=about,
                               page_kind=interests.KIND_PERSON,
                               may_mint=standing in MINTING and is_a_name(about)))
            out.append(_filing(**base, subject=about, by_meaning=True))
        elif topic and person and person_id(said) == person_id(topic):
            #: BRIEF 734 (4): "Who is the Jon/John Funk ..." under the topic
            #: "Jon Funk" names a person: `person:<name>`, 669's page.
            out.append(_filing(**base, pid=person_id(topic), name=topic,
                               page_kind=interests.KIND_PERSON,
                               may_mint=standing in MINTING))
        elif topic:
            out.append(_filing(**base, subject=topic,
                               may_mint=standing in MINTING, by_meaning=True))
    goals_state = goals.load(store)
    by_name: set[str] = set()
    for goal in (*goals_state.get("goals", ()), *goals_state.get("archived", ())):
        if not isinstance(goal, Mapping) or goals.is_enrichment(goal):
            continue
        ident = str(goal.get("id") or "").strip()
        subject = goals.goal_subject(goal) or " ".join(
            str(goal.get(goals.INTEREST_FIELD) or "").split())
        if not ident or not subject:
            continue
        #: BRIEF 734 (2): A GOAL'S FINDING IS FILED BY WHAT THE GOAL IS ABOUT.
        #: A goal that names its subject files itself and its findings under
        #: that subject first (a person as `person:<name>`), its broad interest
        #: reached by a link (`nightly`, `GOAL_LINK_SOURCE`), and the subject
        #: it was filed by before only when the named one has no page.
        named, person = goal_named(goal)
        where: dict[str, Any] = {"subject": subject}
        if named:
            where = {"subject": named, "name": named, "fallback": subject,
                     "link_to": goal_broad(goal) or subject}
            if person:
                where.update(pid=person_id(named), page_kind=interests.KIND_PERSON)
        mean = "pid" not in where
        out.append(_filing(ref=ident, kind=K_GOAL, standing=THOUGHT, of=goal.get("created"),
                           text=str(goal.get("title") or ""), by_meaning=mean, **where))
        for finding in goal.get(goals.FINDINGS_FIELD) or ():
            if isinstance(finding, Mapping) and isinstance(finding.get("n"), int):
                ref = goals.finding_key(ident, finding["n"])
                if named:
                    by_name.add(ref)
                out.append(_filing(ref=ref, kind=K_FINDING,
                                   standing=FOUND, of=finding.get("at"),
                                   text=str(finding.get("text") or ""), may_mint=True,
                                   hosts=hosts_in(goals.finding_sources(finding)),
                                   by_meaning=mean, **where))
    for entry in interests.entries(state, status=None):
        if entry.get(interests.MERGED_INTO_FIELD):
            continue
        for raw in entry.get("evidence") or ():
            got = evidence_ref(raw)
            if got is not None and got[0] in by_name:
                #: BRIEF 734 (2): a named goal's finding fed its broad interest
                #: too; it is filed by its goal's subject, not on that evidence.
                continue
            if got is not None:
                #: BRIEF 864: a question or a finding is evidence of the entry
                #: its words matched (`interests.touch`): filed by meaning.
                #: BRIEF 932: a turn or moment kept as a theme's evidence by
                #: the same words is judged by its meaning too (`due_matched`).
                out.append(_filing(ref=got[0], kind=got[1], standing=got[2],
                                   pid=str(entry.get(interests.ID_FIELD) or ""),
                                   by_meaning=got[1] in (K_CURIOSITY, K_FINDING,
                                                         *EVIDENCE_KINDS)))
    return out, withdrawn


def _keys_a_person(store: StoreLike, payload: Mapping[str, Any]) -> bool:
    """Is a fact's `<who>` a person? Yes, unless it is brief 540's answer to a
    question whose row names no person: no `about` and no `person:` topic
    (`people.told_about`'s order). A question that cannot be read is taken by
    key, as the design's route 1 says."""
    asked = str(payload.get("curiosity") or "").strip()
    if not asked:
        return True
    try:
        row = (store.get("state", asked) or {}).get("json")
    except Exception:  # noqa: BLE001 - by key when the question cannot be read
        log.warning("pages: the question behind a told fact could not be read",
                    exc_info=True)
        return True
    if not isinstance(row, Mapping):
        return True
    from .people import PERSON_TOPIC_PREFIX

    return bool(str(row.get("about") or "").strip()) or str(
        row.get("topic") or "").strip().lower().startswith(PERSON_TOPIC_PREFIX)


def evidence_ref(raw: object) -> tuple[str, str, str] | None:
    """An interest entry's evidence ref as `(page ref, kind, standing)`:
    `turn:<id>` (a turn of his, `interests.theme_evidence`), `ledger:<id>`
    (music the robot chose), a finding's key, `<curiosity key>@<day>` or a
    curiosity key. None for anything else. Pure."""
    text = str(raw or "").strip()
    if text.startswith("turn:") and text[5:].isdigit():
        return f"t{text[5:]}", K_TURN, TOLD
    if text.startswith("ledger:") and text[7:].isdigit():
        return f"l{text[7:]}", K_MOMENT, THOUGHT
    if text.startswith("mind.goals.finding:"):
        return text, K_FINDING, FOUND
    if text.startswith("curiosity."):
        return text.split("@", 1)[0], K_CURIOSITY, THOUGHT
    return None


#: BRIEF 790 (2): `curiosity.TAKEN_BACK_FIELD`, held equal by test (pages
#: reads it without importing curiosity at module load).
TAKEN_BACK_FIELD = "taken_back"
#: 3.6: a resolved question's ANSWER is its own member, beside the question,
#: with the standing of how it was answered.
ANSWER_SUFFIX = "#answer"


def answer_standing(store: StoreLike, row: Mapping[str, Any]) -> str:
    """How a resolved question was answered. Asked of him: the standing of
    the turn it cites (his turn is told, an overheard one is heard, none
    readable is thought). Searched: found. Looked or observed: seen. The
    night's own resolution, or no source at all: thought. Never by a model."""
    via = str(row.get("resolve_via") or "").strip().lower()
    source = str(row.get("resolved_source") or "").strip()
    if not source:
        return THOUGHT
    if via == "asked":
        if source.startswith("turn:") and source[5:].isdigit():
            try:
                rows = store.query("turns", where={"id": int(source[5:])}, limit=1)
            except Exception:  # noqa: BLE001
                rows = []
            return turn_standing(rows[0].get("source")) if rows else THOUGHT
        return THOUGHT
    if via == "search":
        return FOUND
    return SEEN if via in ("look", "observe") else THOUGHT


def collect_answers(store: StoreLike,
                    held: Mapping[str, Mapping[str, Mapping[str, Any]]]
                    ) -> list[dict[str, Any]]:
    """3.6: "an answer is filed to the page". For every question a page
    holds that has since been resolved with a source, the answer as a member
    of that same page. Reads the question rows; never raises."""
    out: list[dict[str, Any]] = []
    for pid, by_ref in held.items():
        for ref, m in by_ref.items():
            if m.get("kind") != K_CURIOSITY or ref.endswith(ANSWER_SUFFIX) \
                    or f"{ref}{ANSWER_SUFFIX}" in by_ref:
                continue
            try:
                got = store.get("state", ref)
            except Exception:  # noqa: BLE001
                continue
            row = (got or {}).get("json")
            if not isinstance(row, Mapping) or str(row.get("status") or "") != "resolved":
                continue
            answer = " ".join(str(row.get("answer") or "").split())
            if not answer or not str(row.get("resolved_source") or "").strip():
                continue
            searched = str(row.get("resolve_via") or "").strip().lower() == "search"
            out.append(_filing(ref=f"{ref}{ANSWER_SUFFIX}", kind=K_CURIOSITY,
                               standing=answer_standing(store, row),
                               of=row.get("resolved_at"), pid=pid,
                               #: BRIEF 762: a searched answer's host.
                               hosts=hosts_in(row.get("resolved_source")) if searched else [],
                               text=f"{str(row.get('question') or '').strip()} "
                                    f"Answer: {answer}"))
    return out


# ------------------------------------------ BRIEF 863b2: the web reads

#: **BRIEF 863b2: A READ FILES BY MEANING, AND THE CODE HOLDS THE VERDICT.**
#: A web read (the `tool_calls` row every reader writes: a mull, a goal step,
#: an ask's pass, a reply's lookup) was a row no route collected. 863b's word
#: and alias rules filed 15% of a sample wrong. Now, for each read:
#:   * ITS CANDIDATES are the `READ_NEAREST` subject pages nearest to it by
#:     the embedder the store already keeps (the read's query and title
#:     against each page's name and card's first lines), plus the page its
#:     producing pass names (the goal its run's finding was written to, the
#:     curiosity its mull was working), shown with NO PRIORITY over the
#:     others (the candidates go to the model in id order);
#:   * ONE Tier B call (the nightly's, `brain.context.page_reads`) is shown
#:     the read's query, title and first `READ_SHOW_CHARS` characters and the
#:     candidates' names with their card's first lines, and answers the one
#:     page the read is about, or `NONE`;
#:   * THE CODE HOLDS IT (`read_verdict`): an answer that is not one of the
#:     candidates' ids files nowhere; a parse failure, a timeout or a cancel
#:     files nowhere AND WRITES NOTHING, so the read is due again the next
#:     night (`due_reads`); a `NONE` is one `EV_READ_NOWHERE` row.
#: Never mints; never a page named for a speaker (`position.is_vague`), a
#: person's page, his page, a merged or forgotten one (`read_targets`). Kept,
#: found, hosts stored at filing (863's `given_hosts`). A position pass's own
#: search for the other side is no read.
READ_PREFIX = "tool_calls:"
WEB_READS: tuple[str, ...] = ("web_search", "web_fetch")
#: `position.opposing_query`'s tail, respelled (position imports pages).
READ_OPPOSING = "criticism and the case against"
READ_TITLE_CHARS = 200
#: What the call is shown of the read's own body.
READ_SHOW_CHARS = 300
#: What the call is shown of a candidate's card.
CARD_SHOW_CHARS = 240
#: How many nearest pages are candidates (the pass's own link is added).
READ_NEAREST = 3
#: RECALL: at most this many more candidates, nominated by a page's full
#: name or alias occurring as a phrase in the read's query or title
#: (`phrase_nominees`). A read is shown at most 3 + 3 + its link.
PHRASE_NOMINEES_MAX = 3
#: A read is due on its note-day's night and, unjudged, the next nights to
#: this many days back (a failed call is asked again; then it rests).
READ_LOOKBACK_DAYS = 3
#: The read's member `via`: filed by the verdict on its meaning (kept).
VIA_MEANING = "meaning"
#: One row per read the call answered `NONE` for: judged, filed nowhere.
EV_READ_NOWHERE = "page.read_nowhere"
NONE = "none"
_HIT_URL = re.compile(r"\[(https?://[^\]\s]+)\]")
_HIT_TITLE = re.compile(r"^-\s*(.+?)(?::\s|\s\[https?://|$)")
_RUN_WHY = re.compile(r"^(working|look|goal)\s+(.+)$", re.I)
_NOT_WORD = re.compile(r"[^a-z0-9]+")


def _read_json(value: object) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str) and value.strip():
        try:
            got = json.loads(value)
        except ValueError:
            return {}
        return got if isinstance(got, dict) else {}
    return {}


def _phrase(text: object) -> str:
    return " ".join(_NOT_WORD.sub(" ", str(text or "").lower()).split())


def read_of(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 863b2: one `tool_calls` row as a read, or None when it is not a
    web read that came back with a host: `{ref, run, query, title, show,
    hosts, of, text}`. A search's query is its query and its title its first
    hit's; a fetch's query is its URL and its title its text's first line.
    `show` is the body's first `READ_SHOW_CHARS` characters. Pure."""
    name = str(row.get("name") or "")
    if name not in WEB_READS or row.get("id") is None:
        return None
    args, result = _read_json(row.get("arguments")), _read_json(row.get("result"))
    if result.get("ok") is not True:
        return None
    body = str(result.get("text") or "")
    if name == "web_search":
        query = " ".join(str(args.get("query") or result.get("query") or "").split())
        if not query or query.lower().endswith(READ_OPPOSING):
            return None
        hosts = hosts_in(_HIT_URL.findall(body))
        lines = [x.strip() for x in body.splitlines()[1:] if x.strip()]
        hit = next((_HIT_TITLE.match(x) for x in lines if x.startswith("-")), None)
        title = " ".join(hit.group(1).split()) if hit else ""
        said = " ".join(x.strip(" -") for x in lines)
        text = f"I searched for {query}: {said}"
    else:
        query = str(args.get("url") or result.get("url") or "").strip()
        hosts = hosts_in(query)
        first = next((x.strip() for x in body.splitlines() if x.strip()), "")
        title = " ".join(first.split())
        said = " ".join(body.split())
        text = f"I read {query}: {said}"
    if not hosts or not query:
        return None
    return {"ref": f"{READ_PREFIX}{row['id']}", "run": str(row.get("run_id") or ""),
            "query": query, "title": truncate(title, READ_TITLE_CHARS),
            "show": truncate(" ".join(said.split()), READ_SHOW_CHARS),
            "hosts": hosts, "of": row.get("ts"),
            "text": truncate(" ".join(text.split()), TEXT_CHARS)}


def read_rows(store: StoreLike, *, start: float | None = None, end: float | None = None
              ) -> list[dict[str, Any]]:
    """The web reads' `tool_calls` rows stamped in `[start, end)` (all, for
    None), oldest first. Raises on a store fault."""
    where: dict[str, Any] = {"name": list(WEB_READS)}
    span: dict[str, str] = {}
    if start is not None:
        span[">="] = iso(start)
    if end is not None:
        span["<"] = iso(end)
    if span:
        where["ts"] = span
    return [dict(r) for r in store.query("tool_calls", where=where, order="id")]


def read_embed_text(read: Mapping[str, Any]) -> str:
    """What a read is embedded by: its query and its title."""
    return " ".join(f"{read.get('query') or ''}. {read.get('title') or ''}".split())


def card_lines(page: Mapping[str, Any]) -> str:
    """A page's card's first lines (its summary, else its gist), or ""."""
    from . import page_cards

    card = page_cards.summary_of(page) or page_cards.gist_of(page)
    return truncate(" ".join(str(card or "").split()), CARD_SHOW_CHARS)


def is_read_target(page: Mapping[str, Any]) -> bool:
    """May a read file here? A live SUBJECT page (not his, not a person's,
    not merged or forgotten), never one named for a speaker. Pure."""
    from . import position

    return (bool(str(page.get("id") or ""))
            and str(page.get("id")) != PRIMARY
            and str(page.get("kind") or interests.KIND_SUBJECT) == interests.KIND_SUBJECT
            and not page.get("merged_into") and not page.get("forgotten")
            and not position.is_vague(page))


def read_targets(pages_: Iterable[Mapping[str, Any]],
                 state: Mapping[str, Any] | None = None, *,
                 allow: Any = None) -> list[dict[str, Any]]:
    """Every page a read may file to, as `{id, name, card, embed, phrases}`:
    `phrases` are its full name and its aliases (`page_names` of its
    interests entry, from `state`), normalised (`_phrase`). Pure."""
    names: dict[str, list[str]] = {}
    for entry in interests.entries(state or {}, status=None):
        pid = str(entry.get(interests.ID_FIELD) or "")
        if pid:
            names[pid] = page_names(entry)
    out = []
    for page in pages_:
        if not (allow or is_read_target)(page):
            continue
        name = " ".join(str(page.get("name") or page.get("id")).split())
        card = card_lines(page)
        said = [p for p in dict.fromkeys(_phrase(n) for n in [name, *names.get(
            str(page["id"]), ())]) if p]
        out.append({"id": str(page["id"]), "name": name, "card": card,
                    "embed": f"{name}. {card}" if card else name, "phrases": said})
    return sorted(out, key=lambda t: t["id"])


def phrase_nominees(read: Mapping[str, Any], targets: Iterable[Mapping[str, Any]], *,
                    cap: int = PHRASE_NOMINEES_MAX) -> list[str]:
    """BRIEF 863b2 RECALL: the targets whose full name or an alias occurs
    WHOLE, as a phrase, in the read's query or title, longest phrase first
    (ties by id), at most `cap`. The old matcher's rule, used ONLY TO
    NOMINATE: a nominee is one more candidate for the call, never a filing.
    Pure."""
    said = f" {_phrase(f'{read.get("query") or ""} {read.get("title") or ""}')} "
    hits: list[tuple[int, str]] = []
    for t in targets:
        best = max((len(p) for p in t.get("phrases") or () if f" {p} " in said), default=0)
        if best:
            hits.append((-best, str(t["id"])))
    return [pid for _n, pid in sorted(hits)[:max(0, int(cap))]]


def nearest(vector: Sequence[float], vectors: Mapping[str, Sequence[float]],
            k: int = READ_NEAREST) -> list[str]:
    """The `k` ids whose unit vectors are nearest `vector` (cosine), nearest
    first, ties by id. Pure."""
    scored = sorted(((-sum(a * b for a, b in zip(vector, v, strict=False)), pid)
                     for pid, v in vectors.items()), key=lambda t: (t[0], t[1]))
    return [pid for _s, pid in scored[:max(0, int(k))]]


def run_links(store: StoreLike, runs: Iterable[str], *, start: float | None = None
              ) -> dict[str, list[str]]:
    """BRIEF 863b2: `{run id: [row refs the pass was working]}`: the goal
    whose finding the run wrote (`goals` findings' `run_id`), and the mull's
    own row's `why` ("working <curiosity key>", "look <key>", "goal
    <title>"). Reads only; raises on a store fault."""
    from . import goals

    want = {r for r in runs if r}
    out: dict[str, list[str]] = {}
    if not want:
        return out
    state = goals.load(store)
    every = [g for g in [*(state.get("goals") or ()), *(state.get("archived") or ())]
             if isinstance(g, Mapping) and str(g.get("id") or "").strip()]
    by_title = {_phrase(g.get("title")): str(g["id"]).strip() for g in every
                if _phrase(g.get("title"))}
    for goal in every:
        for f in goal.get(goals.FINDINGS_FIELD) or ():
            run = str((f or {}).get("run_id") or "") if isinstance(f, Mapping) else ""
            if run in want:
                out.setdefault(run, []).append(str(goal["id"]).strip())
    where: dict[str, Any] = {"source": "route", "event": "mind.inner_life"}
    if start is not None:
        where["ts"] = {">=": iso(start)}
    for row in store.query("ledger", where=where, order="id"):
        payload = row.get("json")
        if not isinstance(payload, Mapping) or str(payload.get("run_id") or "") not in want:
            continue
        found = _RUN_WHY.match(" ".join(str(payload.get("why") or "").split()))
        if not found:
            continue
        verb, what = found.group(1).lower(), found.group(2).strip()
        ref = by_title.get(_phrase(what), "") if verb == "goal" else what
        if ref:
            out.setdefault(str(payload["run_id"]), []).append(ref)
    return out


def linked_targets(refs: Iterable[str], pages_: Iterable[Mapping[str, Any]],
                   targets: Iterable[str]) -> list[str]:
    """The target pages holding (kept) one of the pass's linked rows, in id
    order. Pure."""
    want, allowed = {str(r) for r in refs if r}, set(targets)
    out = set()
    for page in pages_:
        pid = str(page.get("id") or "")
        if pid in allowed and any(str(m.get("ref") or "") in want
                                  for m in members(page, held=HELD_KEPT)):
            out.add(pid)
    return sorted(out)


def read_candidates(near: Sequence[str], linked: Sequence[str],
                    targets: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The nearest pages and the others nominated (the pass's own link, the
    phrase nominees), each a target, ONCE, IN ID ORDER: a nominee is one
    candidate among the others, never first by how it came. Pure."""
    ids = sorted({p for p in [*near, *linked] if p in targets})
    return [dict(targets[p]) for p in ids]


def verdict_messages(read: Mapping[str, Any], candidates: Sequence[Mapping[str, Any]]
                     ) -> list[dict[str, str]]:
    """The one call's messages: the read's query, title and first characters;
    each candidate's id, name and card's first lines. BRIEF 864: a row of
    route 1's (`keyed_item`: a question, a goal, a finding, a fact) is shown
    as what it is, by the subject it was keyed under and its own words. Pure."""
    if str(read.get("kind") or K_READ) != K_READ:
        return _keyed_messages(read, candidates)
    system = (
        "You file a web page the robot read onto ONE of its topic pages, or onto "
        "none. A read belongs on a page only when the page's subject is what the "
        "read is about. Sharing a word, a place, a company, a person's first name "
        "or a general area is NOT enough: a read about a game's rules does not "
        "belong on a page about games in general, and a read about history does "
        "not belong on a page about the person who asked. When no candidate is "
        f"plainly about the same thing, answer \"{NONE}\". Answer only "
        "{\"page\": \"<candidate id>\"} or {\"page\": \"none\"}.")
    lines = [f"QUERY: {read.get('query') or ''}",
             f"TITLE: {read.get('title') or ''}",
             f"TEXT: {read.get('show') or ''}", "", "CANDIDATE PAGES:"]
    for c in candidates:
        lines.append(f"- id: {c['id']} | name: {c['name']}"
                     + (f" | card: {c['card']}" if c.get("card") else ""))
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)}]


#: BRIEF 864: how route 1's kinds are named to the call.
KEYED_WHAT = {K_CURIOSITY: "a question the robot asked itself", K_GOAL: "a goal the robot set",
              K_FINDING: "something the robot found out working on a goal",
              K_FACT: "a note the robot kept"}


def _keyed_messages(item: Mapping[str, Any], candidates: Sequence[Mapping[str, Any]]
                    ) -> list[dict[str, str]]:
    what = KEYED_WHAT.get(str(item.get("kind") or ""), "a row the robot kept")
    system = (
        f"You file one row the robot holds ({what}) onto ONE of its topic pages, or "
        "onto none. A row belongs on a page only when the page's subject is what the "
        "row is about. Sharing a word, a place, a company, a person's first name or a "
        "general area is NOT enough: a question about one story belongs on that "
        "story's page, not on a broader page that happens to share its words, and a "
        "row naming its own subject belongs on that subject's page or none. KEYED "
        "UNDER, when shown, is the subject the row was written about: that subject's "
        "own page, when it is a candidate, is its page unless the row is plainly about "
        "something else. When no candidate is "
        f"plainly about the same thing, answer \"{NONE}\". Answer only "
        "{\"page\": \"<candidate id>\"} or {\"page\": \"none\"}.")
    lines = []
    if item.get("query"):
        lines.append(f"KEYED UNDER: {item.get('query')}")
    lines += [f"ROW: {item.get('show') or item.get('title') or ''}", "", "CANDIDATE PAGES:"]
    for c in candidates:
        lines.append(f"- id: {c['id']} | name: {c['name']}"
                     + (f" | card: {c['card']}" if c.get("card") else ""))
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)}]


def verdict_schema(candidates: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The reply's shape: one page id from the candidates, or `NONE`."""
    return {"type": "object", "additionalProperties": False, "required": ["page"],
            "properties": {"page": {"type": "string",
                                    "enum": [*(str(c["id"]) for c in candidates), NONE]}}}


def read_verdict(reply: object, candidates: Sequence[Mapping[str, Any]]) -> str:
    """THE CODE HOLDS IT: the page id the reply names when it is one of the
    candidates' ids, else "" (files nowhere): `NONE`, any other id, a page
    named rather than its id, or a reply with no `page`. Pure."""
    if not isinstance(reply, Mapping):
        return ""
    said = str(reply.get("page") or "").strip()
    return said if said in {str(c["id"]) for c in candidates} else ""


def judged_refs(store: StoreLike, *, prefix: str = READ_PREFIX) -> set[str]:
    """Reads already judged: filed on a page, or answered `NONE`. BRIEF 864:
    `prefix=""` is every row judged by its meaning (a read, or route 1's
    rows: filed `VIA_MEANING`, or answered `NONE`). Raises on a store
    fault."""
    rows = store.query("ledger", where={"source": LEDGER_SOURCE,
                                        "event": [EV_FILED, EV_READ_NOWHERE]}, order="id")
    out: set[str] = set()
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        ref = str(payload.get("ref") or "")
        if prefix and ref.startswith(prefix):
            out.add(ref)
        elif not prefix and ref and (payload.get("event") == EV_READ_NOWHERE
                                     or payload.get("via") == VIA_MEANING):
            out.add(ref)
    return out


def due_reads(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ
              ) -> list[dict[str, Any]]:
    """The night's reads: those of the target note-day and the
    `READ_LOOKBACK_DAYS - 1` before, not yet judged (a failed call wrote
    nothing, so its read is here again). Raises on a store fault."""
    from . import daynotes

    start, _ = daynotes.note_day_bounds(
        target_date - _timedelta(days=READ_LOOKBACK_DAYS - 1), tz)
    _, end = daynotes.note_day_bounds(target_date, tz)
    done = judged_refs(store)
    return [r for r in (read_of(x) for x in read_rows(store, start=start, end=end))
            if r and r["ref"] not in done]


def read_plan_inputs(store: StoreLike, reads: Sequence[Mapping[str, Any]]
                     ) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """`(targets, {read ref: nominated target ids})` for `reads`: the pass's
    own link, the phrase nominees (`phrase_nominees`) and, BRIEF 864, a
    route-1 row's `nominees` (the page its old word rule named, or holds it:
    one more candidate, no priority). One read of the
    pages, the interests row and the passes' links. Raises on a store
    fault."""
    pages_ = all_pages(store)
    #: BRIEF 922: each open candidate is one more target; a read or row
    #: judged onto it is its second mention (`file_read`, `file_keyed`).
    targets = read_targets(pages_, interests.load(store)) + candidate_targets(store)
    ids = [t["id"] for t in targets]
    stamps = [epoch(r.get("of")) for r in reads]
    first = min((s for s in stamps if s is not None), default=None)
    links = run_links(store, {str(r.get("run") or "") for r in reads},
                      start=None if first is None else first - 86400.0)
    linked = {str(r["ref"]): sorted({*linked_targets([*links.get(str(r.get("run") or ""), ()),
                                                      *(r.get("links") or ())],
                                                     pages_, ids),
                                     *(p for p in r.get("nominees") or () if p in ids),
                                     *phrase_nominees(r, targets)}) for r in reads}
    return targets, linked


@interests.one_writer
def file_read(store: StoreLike, read: Mapping[str, Any], pid: str, *, now: float) -> bool:
    """File one judged read on its page through the one filer: kept, found,
    its hosts stored at filing. Refused (False) when the page is gone or no
    longer a target. Never mints, but BRIEF 922: a read judged onto a
    CANDIDATE is its second mention when independent (`_make_candidate_page`): the
    candidate is made a page and the read filed on it with the first."""
    if pid.startswith(CANDIDATE_PREFIX):
        page = _make_candidate_page(store, read, pid, now=now)
        if page is None:
            return False
    else:
        page = load_page(store, pid)
        if page is None or not is_read_target(page):
            return False
    if not file(store, page, str(read["ref"]), kind=K_READ, via=VIA_MEANING,
                standing=FOUND, now=now, of=read.get("of"), text=str(read.get("text") or ""),
                hosts=list(read.get("hosts") or ())):
        return False
    save_page(store, page, now=now)
    return True


def note_nowhere(store: StoreLike, read: Mapping[str, Any],
                 candidates: Sequence[Mapping[str, Any]], *, now: float) -> bool:
    """The call answered `NONE` (or a non-candidate): one `EV_READ_NOWHERE`
    row, so the read is judged and not asked again."""
    return append_ledger(store, LEDGER_SOURCE, {
        "event": EV_READ_NOWHERE, "ref": str(read["ref"]),
        "candidates": [str(c["id"]) for c in candidates],
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER) is not None


# --------------------------------------- BRIEF 864: route 1 by its meaning

#: **BRIEF 864: ROUTE 1 FILES BY MEANING TOO.** `resolve_entry`'s one shared
#: word (`interests.subject_entry`, and the evidence `interests.touch` kept
#: by the same matcher) put 10 of a sample of 50 questions, goals, findings
#: and notes on the wrong subject page. Such a row (`by_meaning`, marked in
#: `collect_keyed`) that would reach an EXISTING subject page is no longer
#: filed there by the nightly pass or by its writer (`file_written`): it is
#: judged by 863b2's mechanism in the brain's leg (`brain.context.page_reads`:
#: the nearest pages, the phrase nominees and its pass's own link; ONE Tier B
#: call; the code holds it; NEVER MINTS; never a speaker-marked page). Its own
#: subject's page may still be minted where none matched, and a person's page
#: is still found by key. A question's answer follows its question (3.6).
KEYED_KINDS: frozenset[str] = frozenset({K_CURIOSITY, K_GOAL, K_FINDING, K_FACT})
#: BRIEF 932: a theme's evidence (`interests.touch` by its words) of these
#: kinds is judged by `due_matched`, not `due_keyed`.
EVIDENCE_KINDS: frozenset[str] = frozenset({K_TURN, K_MOMENT})


def deferred(item: Mapping[str, Any], entry: Mapping[str, Any] | None) -> bool:
    """Is this filing left to the meaning leg? A `by_meaning` row of route
    1's kinds whose page would be an existing SUBJECT page. Pure."""
    return (bool(item.get("by_meaning"))
            and str(item.get("kind") or "") in KEYED_KINDS | EVIDENCE_KINDS
            and entry is not None and interests.kind_of(entry) == interests.KIND_SUBJECT)


_ABOUT = re.compile(r"^about\s+(.+?):\s", re.I)


def _own_words(store: StoreLike, ref: str, kind: str) -> tuple[str, str]:
    """`(subject, words)` a row carries itself: a question's own question
    (and its answer) under its `topic`, its `about`, or the "About <page>:"
    its page's card wrote it with; a note's `who`; a goal's subject. ("", "")
    when none is read. Reads only; never raises."""
    from . import goals

    try:
        if kind == K_CURIOSITY:
            row = (store.get("state", ref) or {}).get("json")
            if not isinstance(row, Mapping):
                return "", ""
            question = " ".join(str(row.get("question") or row.get("text") or "").split())
            said = _ABOUT.match(question)
            subject = (str(row.get("topic") or "").strip() or str(row.get("about") or "").strip()
                       or (said.group(1) if said else ""))
            answer = " ".join(str(row.get("answer") or "").split())
            return subject, question + (f" Answer: {answer}" if answer else "")
        if kind == K_FACT:
            row = (store.get("state", ref) or {}).get("json")
            return (str(row.get("who") or "").strip(), "") if isinstance(row, Mapping) else ("", "")
        if kind in (K_GOAL, K_FINDING):
            ident = ref[len("mind.goals.finding:"):].rsplit("#", 1)[0] if kind == K_FINDING \
                else ref
            state = goals.load(store)
            goal = goals.find(state, ident) or next(
                (g for g in state.get("archived") or () if isinstance(g, Mapping)
                 and str(g.get("id") or "") == ident), None)
            return (goals.goal_subject(goal) if goal else ""), ""
    except Exception:  # noqa: BLE001 - an unread row is judged by its text alone
        log.warning("pages: route 1 row %s could not be read", ref, exc_info=True)
    return "", ""


def keyed_item(store: StoreLike, filing: Mapping[str, Any]) -> dict[str, Any] | None:
    """One route-1 row as the mechanism's item: `{ref, kind, standing, of,
    query (the subject it was keyed under, else the one it carries itself),
    title, show (a question's own words, else the member's), text, hosts,
    links (its pass's own rows: a finding's goal)}`. None when its row cannot
    be read. Reads only."""
    ref, kind = str(filing.get("ref") or ""), str(filing.get("kind") or "")
    own_subject, own = _own_words(store, ref, kind)
    _when, said = member_text(store, {"ref": ref, "kind": kind,
                                      "text": filing.get("text") or ""})
    said = " ".join(str(own or said or filing.get("text") or "").split())
    if not ref or not said:
        return None
    links = []
    if kind == K_FINDING and ref.startswith("mind.goals.finding:"):
        links.append(ref[len("mind.goals.finding:"):].rsplit("#", 1)[0])
    subject = " ".join(str(filing.get("subject") or own_subject or "").split())
    return {"ref": ref, "kind": kind, "standing": str(filing.get("standing") or THOUGHT),
            "of": filing.get("of"), "query": subject, "run": "",
            "title": truncate(said, READ_TITLE_CHARS), "show": truncate(said, READ_SHOW_CHARS),
            "text": truncate(" ".join(str(filing.get("text") or "").split()), TEXT_CHARS),
            "hosts": filing.get("hosts"), "links": links}


def keyed_filings(store: StoreLike, *, day: str) -> list[dict[str, Any]]:
    """Every `by_meaning` filing of route 1, once per ref (first kept).
    Reads only; raises on a store fault."""
    filings, _withdrawn = collect_keyed(store, interests.load(store), day=day)
    out: dict[str, dict[str, Any]] = {}
    for f in filings:
        if f.get("by_meaning") and f["kind"] in KEYED_KINDS and f["ref"] not in out:
            out[f["ref"]] = f
    return list(out.values())


def due_keyed(store: StoreLike, target_date: _date) -> list[dict[str, Any]]:
    """The night's route-1 rows for the meaning leg: `by_meaning`, on NO
    page, never judged (filed `VIA_MEANING` or answered `NONE`). A failed
    call writes nothing, so the row is here again the next night. Reads
    only; raises on a store fault."""
    from . import subject as _subject

    held = {str(m.get("ref") or "") for p in all_pages(store) for m in members(p)}
    done = judged_refs(store, prefix="")
    state = interests.load(store)
    lex = None
    out = []
    for f in keyed_filings(store, day=target_date.isoformat()):
        if f["ref"] in held or f["ref"] in done:
            continue
        item = keyed_item(store, f)
        if item is None:
            continue
        if lex is None:
            lex = _subject.lexicon(store, interests_state=state)
        #: The old rule's page, ONLY NOMINATED: one candidate among the others.
        entry = resolve_entry(state, pid=f["pid"], subject=f["subject"], lexicon=lex) or (
            resolve_entry(state, subject=f["fallback"], lexicon=lex) if f.get("fallback")
            else None)
        if entry is not None:
            item["nominees"] = [str(entry.get(interests.ID_FIELD) or "")]
        out.append(item)
    return out


@interests.one_writer
def file_keyed(store: StoreLike, item: Mapping[str, Any], pid: str, *, now: float,
               moved_from: str = "") -> bool:
    """File one judged route-1 row on its page through the one filer, its
    kind and standing its own, `VIA_MEANING` (kept). Refused (False) when the
    page is gone or no target. Never mints, but BRIEF 922: a row judged onto
    a CANDIDATE makes it a page when independent (`_make_candidate_page`)."""
    if pid.startswith(CANDIDATE_PREFIX):
        page = _make_candidate_page(store, item, pid, now=now)
        if page is None:
            return False
    else:
        page = load_page(store, pid)
        if page is None or not is_read_target(page):
            return False
    hosts = item.get("hosts")
    if not file(store, page, str(item["ref"]), kind=str(item["kind"]), via=VIA_MEANING,
                standing=str(item.get("standing") or THOUGHT), now=now, of=item.get("of"),
                text=str(item.get("text") or ""), moved_from=moved_from,
                hosts=None if hosts is None else list(hosts)):
        return False
    save_page(store, page, now=now)
    return True


# ---------------------------------------------------------- the nightly pass


def _page_for(pages: dict[str, dict[str, Any]], entry: Mapping[str, Any],
              held: Mapping[str, Mapping[str, dict[str, Any]]],
              out: Mapping[str, Mapping[str, str]], store: StoreLike) -> dict[str, Any]:
    """The page dict for an entry, its members taken from the series (the
    truth) and every other field kept from the stored row. BRIEF 551: a
    member the row holds that the series as read knows nothing of (neither
    held nor ruled out) was filed after the read, by another process's
    writer (`file_written` on a tool thread), and is kept, not dropped by a
    view rebuilt from the older read. A carried member (`via_page`) is the
    pass's own and is rebuilt below, as before."""
    pid = str(entry.get(interests.ID_FIELD) or "")
    if pid in pages:
        return pages[pid]
    page = load_page(store, pid) or empty_page(pid)
    page["name"] = str(entry.get("topic") or "")
    page["kind"] = interests.kind_of(entry)
    mine, ruled = held.get(pid, {}), out.get(pid, {})
    later = [m for m in members(page) if m.get("ref") not in mine
             and m.get("ref") not in ruled and not m.get("via_page")]
    page["members"] = [*mine.values(), *later]
    page["unfiled"] = dict(out.get(pid, {}))
    #: The mark is the forgotten list's, re-read every night: a tombstone
    #: `people.note` lifted is lifted here too.
    page["forgotten"] = False
    pages[pid] = page
    return page


def _wake_held(store: StoreLike, state: dict[str, Any], entry: dict[str, Any],
               item: Mapping[str, Any], forgotten: set[str], *, now: float
               ) -> dict[str, Any] | None:
    """BRIEF 922: an entry set back to a candidate, named by `item` (a row
    of standing filed by key or matched), is revived when `item` is an
    independent mention made AFTER it was set back (its own findings, kept,
    do not wake it). Returns the candidate, or None. Changes `state` and
    `forgotten` only."""
    pid = str(entry.get(interests.ID_FIELD) or "")
    cand = candidate_for(store, entry_id=pid)
    stamp = epoch(item.get("of"))
    if cand is None or stamp is None or stamp <= float(cand.get("at") or 0.0) \
            or not independent(store, cand, item):
        return None
    return cand if revive(store, state, cand, now=now, by_ref=str(item["ref"]),
                          forgotten=forgotten) is not None else None


def _adopted(store: StoreLike, state: Mapping[str, Any], forgotten: set[str]
             ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """BRIEF 922: `(candidate, entry)` for each open candidate (not one set
    back) whose subject a live entry now holds by the one matcher, the
    entry minted by something other than its read. Reads only."""
    from . import subject as _subject

    out = []
    cands = [c for c in open_candidates(store) if not c.get("entry")]
    if not cands:
        return out
    lex = _subject.lexicon(store, interests_state=state)
    for cand in cands:
        entry = resolve_entry(state, subject=cand.get("subject"), lexicon=lex)
        pid = str((entry or {}).get(interests.ID_FIELD) or "")
        if entry is None or not pid or pid in forgotten or entry.get(HELD_FIELD):
            continue
        if any(str(r) != str(cand.get("ref") or "") for r in entry.get("evidence") or ()):
            out.append((cand, entry))
    return out


def run_clock() -> float:
    """The run's own clock: one seam (`interests.run_clock`)."""
    return interests.run_clock()


@interests.one_writer
def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """The `pages` leg, ORDER 45, NO MODEL CALL: give every interest entry
    its id and its page, file by key, drop what was withdrawn, and rewrite
    each page row from the series. A re-run files nothing twice."""
    from . import page_cards
    from .becoming import ref_epoch

    day = target_date.isoformat()
    now = max(run_clock() if now is None else float(now), ref_epoch(target_date, tz=tz))
    state = interests.load(store)
    interests.assign_ids(state)
    forgotten = forgotten_ids(store)
    for entry in interests.entries(state, status=None):
        #: 3.5: a tombstone `people.note` lifted is lifted on the entry too
        #: (`forget_page` set the mark; `interests.touch` refuses it while set).
        if entry.get(interests.FORGOTTEN_FIELD) \
                and str(entry.get(interests.ID_FIELD) or "") not in forgotten:
            entry.pop(interests.FORGOTTEN_FIELD, None)
    held, out = membership(series(store))
    filings, withdrawn = collect_keyed(store, state, day=day)
    #: 541: what may mint a page goes first, so a row that cannot mint (a
    #: heard fact, a question) still finds the page a row after it mints in
    #: the same pass, whatever order the keys sort in. Stable otherwise.
    filings.sort(key=lambda f: not (f["may_mint"] and f["standing"] in MINTING))
    counts = {"filed": 0, "candidates": 0, "minted": 0, "unfiled": 0, "refused": 0,
              "no_page": 0, "by_meaning": 0}
    pages: dict[str, dict[str, Any]] = {}
    #: BRIEF 734 (2): `(page id, broad interest, ref)` a named goal's page
    #: is linked to.
    owed: list[tuple[str, str, str]] = []

    def apply(items: Sequence[Mapping[str, Any]]) -> None:
        from . import subject as _subject

        lex = None
        for item in items:
            if lex is None:
                lex = _subject.lexicon(store, interests_state=state)
            entry = resolve_entry(state, pid=item["pid"], subject=item["subject"],
                                  lexicon=lex)
            if item["pid"] in forgotten:
                counts["refused"] += 1
                continue
            minted = False
            if entry is None and item["may_mint"]:
                entry = mint(store, state, item["name"], kind=item["page_kind"],
                             ref=item["ref"], now=now, standing=item["standing"],
                             forgotten=forgotten)
                minted = entry is not None
                counts["minted"] += 1 if minted else 0
                lex = None
            fell = entry is None and bool(item.get("fallback"))
            if fell:
                #: BRIEF 734 (2): no page for what the goal names, and none may
                #: be started: the subject it was filed by before.
                entry = resolve_entry(state, subject=item["fallback"], lexicon=lex)
            if not minted and deferred(item, entry):
                #: BRIEF 864: a subject page it would reach by a shared word is
                #: judged by its meaning in the brain's leg (`page_reads`).
                counts["by_meaning"] += 1
                continue
            if not fell and entry is not None and item.get("link_to"):
                owed.append((str(entry.get(interests.ID_FIELD) or ""), item["link_to"],
                             item["ref"]))
            if entry is None:
                counts["no_page"] += 1
                continue
            if (item["page_kind"] == interests.KIND_PERSON
                    and item["kind"] in (K_FACT, K_PERSON, K_GOAL, K_FINDING, K_CURIOSITY)
                    and str(entry.get(interests.ID_FIELD) or "") == item["pid"]):
                #: A finding can mint the subject "Allison" (`interests.feed`)
                #: before any fact names her; the entry under her slug is hers.
                entry[interests.KIND_FIELD] = interests.KIND_PERSON
            if entry.get(HELD_FIELD) and item["standing"] in MINTING:
                #: BRIEF 922: a page set back to a candidate is named again by a
                #: row of standing, after it was set back and not its own read.
                woke = _wake_held(store, state, entry, item, forgotten, now=now)
                if woke is not None:
                    seat(store, _page_for(pages, entry, held, out, store), woke, now=now,
                         by_ref=str(item["ref"]))
                    counts["candidates_made"] = counts.get("candidates_made", 0) + 1
            if str(entry.get(interests.ID_FIELD) or "") in forgotten:
                counts["refused"] += 1
                continue
            page = _page_for(pages, entry, held, out, store)
            via = item.get("via") or VIA_KEY
            if file(store, page, item["ref"], kind=item["kind"], via=via,
                    standing=item["standing"], now=now, of=item["of"], text=item["text"],
                    words=item.get("words") or (), hosts=item.get("hosts")):
                counts["candidates" if via == VIA_MATCHED else "filed"] += 1

    apply(filings)
    #: 3.6: the answers to the questions the pages already hold.
    apply(collect_answers(store, held))
    #: BRIEF 932: route 3 (and a theme's evidence turn) files by its MEANING
    #: in the brain's leg (`due_matched`, `page_reads.file_matched_rows`),
    #: after this pass, so a page minted tonight is a candidate tonight.
    #: BRIEF 922: a candidate whose subject an entry minted as now (his turn,
    #: a lookup on purpose) now names is made that page, its read on it.
    for cand, entry in _adopted(store, state, forgotten):
        if seat(store, _page_for(pages, entry, held, out, store), cand, now=now,
                by_ref=f"{interests.STATE}:{entry.get(interests.ID_FIELD)}"):
            counts["candidates_made"] = counts.get("candidates_made", 0) + 1
    #: BRIEF 590: a page minted tonight cuts no interest (the cap is gone).
    interests.save(store, state, now=now)
    written = 0
    for entry in interests.entries(state, status=None):
        page = _page_for(pages, entry, held, out, store)
        pid = str(page["id"])
        for ref in [m["ref"] for m in members(page) if m["ref"] in withdrawn]:
            counts["unfiled"] += 1 if unfile(store, page, ref, why=WHY_WITHDRAWN, now=now) else 0
        merged = entry.get(interests.MERGED_INTO_FIELD)
        target = interests._merged_target(state, entry) if merged else entry
        page["merged_into"] = str(target.get(interests.ID_FIELD) or "") if merged else ""
        page["status"] = str(entry.get("status") or interests.ACTIVE)
        page["charge"] = round(interests.decayed_charge(entry, now), 4)
        #: 3.9 (d): this leg computes each page's want, with no model. A goal
        #: on the page that has closed since last night raises it.
        _note_closed_goals(store, page, now=now)
        page["want"], page["bar"] = page_cards.want(page, now), page_cards.bar(page, now)
        if pid in forgotten:
            #: 3.5: forgetting is durable. Every member is ruled out (appended
            #: rows; nothing deleted), so a lifted tombstone starts empty.
            for ref in [m["ref"] for m in members(page)]:
                unfile(store, page, ref, why=REFUSED_FORGOTTEN, now=now)
            page = pages[pid] = tombstone(page)
        written += 1 if save_page(store, page, now=now) else 0
    #: BRIEF 550: an alias struck tonight with its row (a withdrawn row, the
    #: backstop for `withdraw`) leaves the matcher with it.
    if sync_names(state, pages.values()):
        interests.save(store, state, now=now)
    #: A merged entry's filings are read by the page it was merged into: the
    #: next rebuild of that page takes both (3.5). Nothing is rewritten.
    for entry in interests.entries(state, status=None):
        if not entry.get(interests.MERGED_INTO_FIELD):
            continue
        target = interests._merged_target(state, entry)
        if target is entry:
            continue
        into = pages[str(target.get(interests.ID_FIELD))]
        mine = pages[str(entry.get(interests.ID_FIELD))]
        have = {m["ref"] for m in members(into)}
        carried = [dict(m, via_page=str(mine["id"])) for m in members(mine)
                   if m["ref"] not in have and m["ref"] not in (into.get("unfiled") or {})]
        if carried and not into.get("forgotten"):
            into["members"] = [*members(into), *carried]
            save_page(store, into, now=now)
    #: 3.4 source 1: two pages holding the same kept row are PROPOSED (BRIEF
    #: 935: the writer judges them); then each page's `related` (its kept
    #: links, strongest first).
    from . import page_links

    relinked = page_links.drop_forgotten(pages, forgotten)
    relinked |= page_links.shared(store, pages, now=now)
    relinked |= _link_goal_pages(store, state, pages, owed, now=now)
    relinked |= page_links.refresh_related(pages, now=now)
    for pid in sorted(relinked):
        if not pages[pid].get("forgotten"):
            save_page(store, pages[pid], now=now)
    counts["linked"] = len(relinked)
    #: BRIEF 735 (1): the pairs of pages that may be one, NO MODEL CALL; the
    #: card leg judges them first, before its cards (`page_same.judge`, 771).
    from . import page_same

    due: list[dict[str, Any]] | None = None
    try:
        due = page_same.candidates(store, state, pages)
        counts["same_due"] = len(due)
    except Exception:  # noqa: BLE001 - a candidate list never costs the filing
        log.warning("pages: the pairs that may be one page were not found", exc_info=True)
    outcome = {"ok": True, "date": day, **counts, "pages": written,
               "forgotten": len(forgotten & set(pages))}
    try:
        row = dict(read_state(store, PASS_STATE) or {})
        row["last_pass"] = {"at": iso(now), **outcome}
        if due is not None:
            page_same.note_due(row, due, now=now)
        write_state(store, PASS_STATE, row, writer=WRITER)
        append_ledger(store, LEDGER_SOURCE, {"event": PASS_EVENT, "at": now, "ts": iso(now),
                                             **outcome}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the pass
        log.warning("pages: the pass row was not written", exc_info=True)
    return outcome


def _link_goal_pages(store: StoreLike, state: Mapping[str, Any],
                     held: Mapping[str, dict[str, Any]], owed: Sequence[tuple[str, str, str]],
                     *, now: float) -> set[str]:
    """BRIEF 734 (2): a named goal's page and the broad interest it was
    under, on the goal and its findings. BRIEF 935: the pair is PROPOSED
    (`page_links.propose_held`, via `GOAL_LINK_SOURCE`) and linked only when
    the writer keeps it on a ground about both. A pair already kept, refused
    or pending is left as it is. Returns the page ids changed."""
    from . import page_links

    refs: dict[tuple[str, str], list[str]] = {}
    for pid, broad, ref in owed:
        entry = resolve_entry(state, subject=broad)
        other = str((entry or {}).get(interests.ID_FIELD) or "")
        if pid and other and other != pid:
            refs.setdefault((pid, other), []).append(ref)
    changed: set[str] = set()
    for (a, b), cited in sorted(refs.items()):
        if a not in held or b not in held:
            continue
        if page_links.propose_held(store, held[a], held[b], via=GOAL_LINK_SOURCE,
                                   grounds=sorted(set(cited)), now=now):
            changed |= {a, b}
    return changed


def member_text(store: StoreLike, m: Mapping[str, Any], *, day: str | None = None
                ) -> tuple[str, str]:
    """A member's own row as `(when, text)`: the fact's words, the question,
    the goal's title, the finding (`goals.finding_note`), the person record,
    the turn, the moment, the day. ("", "") when the row is gone or, for a
    fact, not in force on `day` (the robot's day now when not given). THE ONE
    RESOLVER: the tool's lines, the card writer's input and the review page
    all read a member through this. Reads only; never raises."""
    from . import episodic, goals, people, reach_out, residents

    ref, kind = str(m.get("ref") or ""), str(m.get("kind") or "")
    when = str(m.get("at") or "")
    snapshot = str(m.get("text") or "")
    if ref.endswith(ANSWER_SUFFIX):
        #: A question's answer: its words as they were when it was resolved.
        return (when, snapshot) if snapshot else ("", "")
    try:
        if kind == K_FACT:
            row = store.get("state", ref)
            payload = (row or {}).get("json")
            today = day or reach_out.robot_day(time.time())
            if isinstance(payload, Mapping) and payload.get("fact") \
                    and people.tool_fact_in_force(payload, date=today):
                #: 541: the row's own stamp (`updated_at`); a told fact's
                #: `last_seen` is an epoch float, not a time to show.
                return (str(payload.get("at") or (row or {}).get("updated_at") or when),
                        str(payload["fact"]))
            return "", ""
        if kind == K_CURIOSITY:
            question = residents.note_for_key(store, ref)
            return (when, f"a question of mine: {question}") if question else ("", "")
        if kind == K_GOAL:
            goal = goals.find(goals.load(store), ref)
            if goal is None:
                archived = goals.load(store).get("archived") or ()
                goal = next((g for g in archived if isinstance(g, Mapping)
                             and str(g.get("id") or "") == ref), None)
            if goal is not None:
                step = " ".join(str(goal.get("next_step") or "").split())
                return when, (f"a goal of mine ({goal.get('status') or 'active'}): "
                              f"{goal.get('title')}" + (f"; next: {step}" if step else ""))
            return (when, f"a goal of mine (closed): {snapshot}") if snapshot else ("", "")
        if kind == K_FINDING:
            #: BRIEF 940 (decision 393): a retracted finding is no member's
            #: line, not even its snapshot; the record keeps it.
            if goals.finding_withdrawn(store, ref):
                return "", ""
            note = goals.finding_note(store, ref)
            return when, note or (f"What I found out: {snapshot}" if snapshot else "")
        if kind == K_PERSON:
            record = (people.load(store).get("people") or {}).get(ref[len(PEOPLE_REF_PREFIX):])
            if not isinstance(record, Mapping):
                return "", ""
            summary = " ".join(str(record.get("summary") or "").split())
            #: 3.4: the page READS the record's facts rather than copying
            #: them; what the curator wrote there is shown beside the summary.
            facts = [" ".join(str(f.get("text") or "").split())
                     for f in (record.get("facts") or ())
                     if isinstance(f, Mapping) and not f.get("withdrawn")
                     and str(f.get("source") or "") != "remember_fact"][:RECORD_FACTS]
            if people.is_faceless(record):
                #: BRIEF 567: a person he named and no face: nothing of
                #: having met or seen them, the relation in his words.
                relation = " ".join(str(record.get(people.RELATION_FIELD) or "").split())
                return when, (f"someone he has told me about (since {record.get('first_met')})"
                              + (f', in his words "{relation}"' if relation else "")
                              + ("; on the record: " + "; ".join(f for f in facts if f)
                                 if any(facts) else ""))
            return when, (f"someone I have met (first {record.get('first_met')}, last seen "
                          f"{record.get('last_seen')})" + (f": {summary}" if summary else "")
                          + ("; on the record: " + "; ".join(f for f in facts if f)
                             if any(facts) else ""))
        if kind in (K_TURN, K_MOMENT) and ref[1:].isdigit():
            rows = store.query("turns" if kind == K_TURN else "ledger",
                               where={"id": int(ref[1:])}, limit=1)
            if not rows:
                return "", ""
            when = str(rows[0].get("ts") or when)
            if kind == K_TURN:
                return when, " ".join(str(rows[0].get("text") or "").split())
            payload = rows[0].get("json")
            content = payload.get("content") if isinstance(payload, Mapping) else None
            text = (payload.get("moment") or payload.get("text") or (
                content.get("query") if isinstance(content, Mapping) else "")
                    ) if isinstance(payload, Mapping) else ""
            return when, " ".join(str(text or "").split())
        if kind == K_DAY:
            episode = episodic.episode_for(episodic.load(store), ref.split(":", 1)[-1])
            if isinstance(episode, Mapping):
                #: 542: the one speller of a day's text (`day_texts` files by it).
                return ref.split(":", 1)[-1], " ".join(episodic.episode_text(episode).split())
    except Exception:  # noqa: BLE001 - one row never costs the page
        log.warning("pages: member %s could not be read", ref, exc_info=True)
        #: BRIEF 940: an unread row's snapshot may be words since withdrawn;
        #: a read that failed shows nothing rather than them.
        return "", ""
    return (when, snapshot) if snapshot else ("", "")


def _note_closed_goals(store: StoreLike, page: dict[str, Any], *, now: float) -> None:
    """3.9 (b): "a goal on it closing" raises the page's want, once per goal."""
    from . import goals, page_cards

    refs = [m["ref"] for m in members(page) if m.get("kind") == K_GOAL]
    if not refs or not page_cards.has_card(page):
        return
    try:
        state = goals.load(store)
    except Exception:  # noqa: BLE001
        return
    open_ids = {str(g.get("id") or "") for g in state.get("goals", ())
                if isinstance(g, Mapping)
                and str(g.get("status") or goals.ACTIVE) in goals.OPEN_STATUSES}
    seen = [str(x) for x in (page.get("closed_goals") or ())]
    for ref in refs:
        if ref not in open_ids and ref not in seen:
            seen.append(ref)
            page_cards.jump(page, f"goal {ref} closed", now=now)
    page["closed_goals"] = seen


@interests.one_writer
def forget_page(store: StoreLike, name: object, *, now: float) -> dict[str, Any]:
    """3.5: forgetting a person covers their PAGE, record or no record, and
    AT ONCE, leaving no trace a reader can reach. Called by `people.forget`
    AFTER its own guarded run has put the name on the forgotten list (BRIEF
    550: inside that run a moved interests row re-ran the whole forget).

    * every member is ruled out (one `page.unfiled` row each; nothing
      deleted) and the row becomes a tombstone (no card, digest, name or
      link left on it);
    * every other page drops its tie to this one (`links`, `proposals`,
      `refused_links`, and `related`, which carries the name and gist);
    * the page's vector is cleared from its row;
    * each open question on the page, or about the person, is archived
      (`residents.drop_curiosity`, a compare-and-set: one he answered
      meanwhile keeps its answer);
    * the interest entry goes quiet and is MARKED (`FORGOTTEN_FIELD`), so it
      leaves the Self line, steers nothing and no later touch revives it, and
      its `names` leave the one matcher.

    One guarded writer (`interests.one_writer`): the page rows are saved by
    `save_page` (merged onto, never re-run), the interests row last, and a
    re-run from its read finds the tombstone and the closed questions and
    repeats no ledger row. Returns what it did."""
    from . import page_links, residents

    pid = person_id(name)
    out: dict[str, Any] = {"page": False, "questions": [], "unlinked": [], "vector": False}
    if not pid or pid == PRIMARY:
        return out
    page = load_page(store, pid)
    out["page"] = page is not None
    asked = [str(m["ref"]) for m in members(page or {}) if m.get("kind") == K_CURIOSITY]
    if page is not None and not page.get("forgotten"):
        for ref in [m["ref"] for m in members(page)]:
            unfile(store, page, ref, why=REFUSED_FORGOTTEN, now=now, strike=False)
        save_page(store, tombstone(page), now=now)
    #: The ties other pages hold to this one, dropped now (the nightly's
    #: `drop_forgotten` is the backstop for a page this missed).
    others = {str(p["id"]): p for p in all_pages(store) if str(p["id"]) != pid}
    tied = page_links.drop_forgotten(others, {pid})
    page_links.refresh_related(others, now=now)
    for other in sorted(tied):
        save_page(store, others[other], now=now)
    out["unlinked"] = sorted(tied)
    #: Its questions: those filed to it and those that name the person.
    #: BRIEF 648: only a live one is dropped, so the live rows are read.
    for key, row in residents.read_live_curiosities(store):
        topic = str(row.get("topic") or "")
        about = topic.split(":", 1)[1] if topic.lower().startswith("person:") \
            else str(row.get("about") or "")
        if key in asked or (about.strip() and person_id(about) == pid):
            if str(row.get("status") or "") not in residents.CURIOSITY_CLOSED:
                residents.drop_curiosity(store, key, now, REFUSED_FORGOTTEN)
                out["questions"].append(key)

    def clear(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or row.get("vector") is None:
            return None
        return {"page": pid, "card_at": None, "at": now, "vector": None,
                "cleared": REFUSED_FORGOTTEN}

    out["vector"] = cas_row(store, vector_key(pid), clear, writer=WRITER) is not None
    state = interests.load(store)
    entry = interests.by_id(state, pid)
    if entry is not None:
        before = dict(entry)
        if str(entry.get("status") or "") != interests.FADED:
            entry["status"] = interests.FADED
            entry["faded_at"] = iso(now)
        entry[interests.FORGOTTEN_FIELD] = True
        entry.pop(interests.NAMES_FIELD, None)
        if entry != before:
            interests.save(store, state, now=now)
    return out


def tombstone(page: Mapping[str, Any]) -> dict[str, Any]:
    """3.5: a forgotten person's page row: the id and the mark, no content.
    The ledger series is left as it is (nothing is deleted)."""
    stone = empty_page(str(page["id"]), kind=str(page.get("kind") or interests.KIND_PERSON))
    stone["forgotten"] = True
    return stone


# ------------------------------------------- route 3: by the one matcher (3.2)

#: The ledger source and event of a marked moment (`residents.MEMORY_SOURCE`,
#: `MOMENT_EVENT`): the memory tool's and `residents.admit_moment`'s.
MOMENT_SCAN = 500


def moment_standing(payload: Mapping[str, Any], turn_source: str = "") -> str:
    """A marked moment's standing. One the microphone's overheard turn
    prompted is `heard`; every other is `thought`: an inner-life note by the
    firewall (`REFLECTIVE_SOURCES`), and a moment marked on a turn of his
    because its words are the robot's, not his. Pure."""
    if turn_source == OVERHEARD_SOURCE:
        return HEARD
    return ledger_standing(payload.get("source") or "memory")


def day_texts(store: StoreLike, digest: Any, target_date: _date, *,
              tz: str = DEFAULT_TZ) -> list[dict[str, Any]]:
    """The day's rows that have words and no key to a page: his turns and the
    overheard ones (`source IN voice, web, overheard`, the live session),
    marked moments and the robot's own notes, the day's episode, and every
    fact in force (a `fact.ryan.*` row may name another subject). Each
    `{ref, kind, standing, of, text, own}`; `own` is the page a fact already
    belongs to by key. Reads only; never raises."""
    from . import daynotes, episodic, people

    day = target_date.isoformat()
    out: list[dict[str, Any]] = []
    session = str(getattr(digest, "session_id", "") or "")
    for row in interests.his_turns(store, target_date, tz=tz, session_id=session,
                                   sources=(*HIS_SOURCES, OVERHEARD_SOURCE)):
        out.append({"ref": f"t{row.get('id')}", "kind": K_TURN,
                    "standing": turn_standing(row.get("source")), "of": row.get("ts"),
                    "text": str(row.get("text") or ""), "own": ""})
    try:
        start, end = daynotes.note_day_bounds(target_date, tz)
        sources: dict[str, str] = {}
        for row in store.query("ledger", where={"source": "memory", "event": "mark_moment"},
                               order="id desc", limit=MOMENT_SCAN):
            payload = row.get("json")
            at = epoch(row.get("ts"))
            if not isinstance(payload, Mapping) or at is None or not start <= at < end:
                continue
            text = str(payload.get("moment") or "").strip()
            if text:
                out.append({"ref": f"l{row.get('id')}", "kind": K_MOMENT, "of": row.get("ts"),
                            "standing": moment_standing(
                                payload, run_source(store, payload.get("run_id"), sources)),
                            "text": text, "own": ""})
        #: 542: the episode is `mind.episodic`'s `episodes[]` entry for a
        #: robot-day (`{date, summary, beats, digest_text, ...}`, written by
        #: `episodic.integrate`), and its text is `episodic.episode_text`, the
        #: one speller recall's day legs use. This leg runs at ORDER 45 and
        #: `episodic` at 56, so the day before's episode is the newest one
        #: written; the target day's is there only on a re-run. A ref already
        #: on a page files nothing twice.
        episodes = episodic.load(store)
        for when in (target_date - _timedelta(days=1), target_date):
            episode = episodic.episode_for(episodes, when.isoformat())
            if not isinstance(episode, Mapping):
                continue
            text = " ".join(episodic.episode_text(episode).split())
            if text:
                out.append({"ref": f"day:{when.isoformat()}", "kind": K_DAY,
                            "standing": THOUGHT, "of": None, "text": text, "own": ""})
        for key, payload in _fact_rows(store):
            if payload.get("fact") and people.tool_fact_in_force(payload, date=day):
                out.append({"ref": key, "kind": K_FACT, "of": payload.get("last_seen"),
                            "standing": fact_standing(
                                payload, run_source(store, payload.get("run_id"), sources)),
                            "text": str(payload.get("fact")), "own": fact_who(key)})
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("pages: the day's rows could not all be read", exc_info=True)
    return out


def page_names(entry: Mapping[str, Any]) -> list[str]:
    """What a page goes by: its topic and its `names` (3.5, aliases)."""
    names = [str(entry.get("topic") or ""),
             *(str(n) for n in (entry.get(interests.NAMES_FIELD) or ()))]
    return [n for n in dict.fromkeys(" ".join(n.split()) for n in names) if n]


def match_page(text: object, entry: Mapping[str, Any], lexicon: Any = None) -> Any:
    """Is a text on this page's subject? THE ONE MATCHER's turn mode
    (`subject.turn_on`) against each name the page goes by, one name at a
    time. The `subject.Match` (falsy: not on it). Pure."""
    return match_prepared(prepare_text(text), prepare_page(entry), lexicon)


#: **BRIEF 954: A TEXT'S WORDS ARE READ ONCE PER RUN.** `collect_matched`
#: matched every row against every page by `match_page`, which spelled the
#: row's words (`subject.words`: stems, initials, runs) again for each page
#: and each page's names again for each row: live 12-11, 3,906 rows due, 1.1
#: million `match_page` calls, 2.8 million `subject.words`, 66 s of held GIL
#: beside his turn in the day's job. Now each row is prepared once
#: (`prepare_text`) and each page once (`prepare_page`), then matched
#: (`match_prepared`), the same rule on the same word sets: `turn_on` is
#: `turn_on_words(words(text), union(words(name)))` and the union of one set
#: is that set, its initials and runs kept.


def prepare_text(text: object) -> Any:
    """A row's words (`subject.words`), spelled once per run. Pure."""
    from . import subject as _subject

    return _subject.words(text)


def prepare_page(entry: Mapping[str, Any]) -> tuple[Any, ...]:
    """The words of each name a page goes by (`page_names`, in order),
    spelled once per run. Pure."""
    from . import subject as _subject

    return tuple(_subject.words(name) for name in page_names(entry))


def match_prepared(said: Any, names: Sequence[Any], lexicon: Any = None) -> Any:
    """`match_page` over prepared words: the row's (`prepare_text`) against
    each of the page's names (`prepare_page`), one at a time. Pure."""
    from . import subject as _subject

    for about in names:
        found = _subject.turn_on_words(said, about, lexicon)
        if found:
            return found
    return _subject.Match()


#: `forget_fact`'s mark on a fact row (`brain.tools.memory.FACT_RETRACTED`,
#: held equal by test): he had it forgotten. A replaced fact is not this.
FACT_FORGOTTEN = "retracted"
#: How many of his turns one run answered are read for a forgotten fact.
TOLD_IN_TURNS = 4


def forgotten_told(store: StoreLike) -> dict[str, frozenset[str]]:
    """543: `{turn ref: the words of the forgotten facts it told}`. A fact's
    `run_id` is the run that answered the turn he told it in. Reads only;
    never raises (an unread fact keeps the turn a plain candidate)."""
    from . import subject as _subject

    out: dict[str, frozenset[str]] = {}
    try:
        for _key, payload in _fact_rows(store):
            rid = str(payload.get("run_id") or "").strip()
            if payload.get("status") != FACT_FORGOTTEN or not rid:
                continue
            gone = frozenset(_subject.words(payload.get("fact")))
            for row in store.query("turns", where={"run_id": rid, "role": "user"},
                                   limit=TOLD_IN_TURNS):
                ref = f"t{row.get('id')}"
                out[ref] = out.get(ref, frozenset()) | gone
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("pages: the forgotten facts' turns could not be read", exc_info=True)
    return out


def match_page_without(text: object, gone: frozenset[str], entry: Mapping[str, Any],
                       lexicon: Any = None) -> Any:
    """`match_page` with the words in `gone` taken out of the text first (its
    initials and runs that rest on them too): is the text on the page by its
    OWN words, not a forgotten fact's? Pure."""
    return match_prepared_without(prepare_text(text), gone, prepare_page(entry), lexicon)


def match_prepared_without(said: Any, gone: frozenset[str], names: Sequence[Any],
                           lexicon: Any = None) -> Any:
    """BRIEF 954: `match_page_without` over prepared words. Pure."""
    from . import subject as _subject

    left = _subject.Words(
        frozenset(said) - gone, said.initials - gone,
        {k: v for k, v in said.phrases.items() if k not in gone and not set(v) & gone})
    return match_prepared(left, names, lexicon)


class MatchMemo:
    """BRIEF 954: what one `collect_matched` run found, kept for the next
    (the day's job holds one, `page_reads.DayJob`). `pages`: what the match
    read of the pages (`_pages_key`: the lexicon, every entry's id, topic,
    names and merge, the held-apart pairs); `rows`: `{row key: [(pid,
    words)]}` for each row matched under it. A row whose key is held is not
    matched again while the pages are unchanged; a changed page clears it.
    One run at a time (the day's job runs one)."""

    def __init__(self) -> None:
        self.pages: Any = None
        self.rows: dict[tuple[Any, ...], list[tuple[str, tuple[str, ...]]]] = {}


def _pages_key(state: Mapping[str, Any], lex: Any) -> tuple[Any, ...]:
    """BRIEF 954: everything `collect_matched` reads of the pages, compared
    whole (`MatchMemo`). Pure."""
    held = tuple((str(e.get(interests.ID_FIELD) or ""), str(e.get("topic") or ""),
                  repr(e.get(interests.NAMES_FIELD)),
                  str(e.get(interests.MERGED_INTO_FIELD) or ""))
                 for e in interests.entries(state, status=None))
    return (lex, held, repr(state.get(interests.APART_MEMBER)))


def collect_matched(store: StoreLike, state: Mapping[str, Any], digest: Any,
                    target_date: _date, *, tz: str = DEFAULT_TZ,
                    texts: Sequence[Mapping[str, Any]] | None = None,
                    memo: MatchMemo | None = None) -> list[dict[str, Any]]:
    """Route 3: the day's rows the one matcher puts on a page, as CANDIDATES
    (`via: matched`, the words matched on the row). A candidate is listed and
    counts for nothing until the nightly card writer keeps it; it never mints
    a page, whatever its standing.

    BRIEF 932: NO LONGER A FILING. The nightly pass files none of these; they
    are the pages the row's words NOMINATE (`due_matched`), one candidate
    each among the nearest by embedding, judged by meaning in the brain's leg."""
    from . import subject as _subject

    texts = day_texts(store, digest, target_date, tz=tz) if texts is None else texts
    if not texts:
        return []
    lex = _subject.lexicon(store, interests_state=state)
    live = [e for e in interests.entries(state, status=None)
            if not e.get(interests.MERGED_INTO_FIELD) and e.get(interests.ID_FIELD)]
    #: 543 (planning's ruling): a turn whose only tie to a page is a fact he
    #: has since had forgotten is no candidate for it, so the card writer
    #: cannot bring the fact back through its turn. Nothing is unfiled.
    told = forgotten_told(store)
    #: BRIEF 954: the memo holds while the pages are what it was made under.
    memo = memo if memo is not None else MatchMemo()
    key = _pages_key(state, lex)
    if memo.pages != key:
        memo.pages, memo.rows = key, {}
    kept: dict[tuple[Any, ...], list[tuple[str, tuple[str, ...]]]] = {}
    #: Each page's names prepared once, the first time a row is matched.
    prepared: list[tuple[str, Mapping[str, Any], tuple[Any, ...]]] | None = None
    out: list[dict[str, Any]] = []
    for row in texts:
        gone = told.get(row["ref"]) if row["kind"] == K_TURN else None
        row_key = (row["ref"], row["kind"], row["text"], row["own"], gone)
        found_on = memo.rows.get(row_key)
        if found_on is None:
            if prepared is None:
                prepared = [(str(e[interests.ID_FIELD]), e, prepare_page(e)) for e in live]
            found_on = []
            said = prepare_text(row["text"])
            for pid, entry, names in prepared:
                if pid == row["own"]:
                    continue
                found = match_prepared(said, names, lex)
                if found and gone is not None:
                    found = match_prepared_without(said, gone, names, lex)
                if found and interests.parted(state, row["text"], entry):
                    #: BRIEF 560: a row on the side of a held-apart pair it
                    #: names is no candidate for the other side.
                    continue
                if found:
                    found_on.append((pid, tuple(found.words)))
        kept[row_key] = found_on
        for pid, words in found_on:
            #: 542: a day's episode is rewritten each night and pruned after
            #: 21 days, so its filing keeps the text it matched (as a goal's
            #: finding does); every other row is read back.
            out.append(_filing(ref=row["ref"], kind=row["kind"], standing=row["standing"],
                               of=row["of"], pid=pid, via=VIA_MATCHED, words=words,
                               text=row["text"] if row["kind"] == K_DAY else ""))
    #: Only this run's rows are held (a judged row is never due again).
    memo.rows = kept
    return out


# ---------------------------------------- BRIEF 932: route 3 by its meaning

#: **BRIEF 932: WHAT GOES ON A PAGE IS JUDGED BY MEANING.** Route 3 (his
#: turns, marked moments, the day's episode, facts in force), a theme's
#: evidence turn or moment (`interests.touch`, route 1's key) and the card
#: writer's RE-FILE target to an existing page no longer file by a shared
#: word. Each row is judged by 863b2's mechanism in the brain's leg
#: (`brain.context.page_reads.file_matched_rows`): the candidates are the
#: pages NEAREST it by embedding plus the pages its words NOMINATE
#: (`collect_matched`, the ruled subject's page, the evidence's page); a turn
#: is shown WITH ITS NEIGHBOURS (his turns just before it and the robot's line
#: it answers); ONE Tier B call per row answers which candidates it is about,
#: none or several, each with the words it rests on; THE CODE HOLDS THE
#: ANSWER to the candidates (`match_verdict`). Route 3 and the re-file still
#: file as a CANDIDATE (the card writer's keep check stands); evidence is
#: kept, as 864's is. NEVER MINTS.
MATCH_KINDS: frozenset[str] = frozenset({K_TURN, K_MOMENT, K_DAY, K_FACT})
#: His turns shown before a turn (the robot's line it answers is shown too).
MATCH_BEFORE = 2
#: Turns read back from a turn for its neighbours.
MATCH_SCAN = 8
#: What the call is shown of each neighbour, and of the row itself.
MATCH_LINE_CHARS = 200
MATCH_SHOW_CHARS = 400
#: At most this many word-nominated pages per row (most words first).
MATCH_NOMINEES_MAX = 4
#: The reply's bounds (927's way: every field bounded, `position.cap_of`).
MATCH_PAGES_MAX = 4
MATCH_WORDS_CHARS = 80
#: The words a filing rests on, stored as the member's `words`.
MATCH_WORDS_MAX = 12
#: One row per row judged (filed on its pages, or on none): not asked again.
EV_MATCH_JUDGED = "page.match_judged"
#: The card writer ruled a row out and named an EXISTING page: judged here.
EV_REFILE_DUE = "page.refile_due"
#: How each kind is named to the call.
MATCH_WHAT = {K_TURN: "a line Ryan said to the robot", K_MOMENT: "a moment the robot marked",
              K_DAY: "the robot's account of its day", K_FACT: "a fact the robot holds"}


def is_match_target(page: Mapping[str, Any]) -> bool:
    """May a judged row file here? A live subject OR PERSON page (not his,
    not merged or forgotten, never one named for a speaker). Pure."""
    from . import position

    kind = str(page.get("kind") or interests.KIND_SUBJECT)
    return (bool(str(page.get("id") or "")) and str(page.get("id")) != PRIMARY
            and kind in (interests.KIND_SUBJECT, interests.KIND_PERSON)
            and not page.get("merged_into") and not page.get("forgotten")
            and not position.is_vague(page))


def match_targets(pages_: Iterable[Mapping[str, Any]],
                  state: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """`read_targets`' shape over `is_match_target`'s pages. Pure."""
    return read_targets(pages_, state, allow=is_match_target)


def match_plan_inputs(store: StoreLike) -> list[dict[str, Any]]:
    """The targets a judged row may file to. Raises on a store fault."""
    return match_targets(all_pages(store), interests.load(store))


def turn_context(store: StoreLike, ref: str) -> dict[str, Any]:
    """A turn's neighbours: `{before: [his turns just before it, oldest
    first], answers: the robot's line it answers}` (the newest robot line
    before it). Empty when unread. Reads only; never raises."""
    out: dict[str, Any] = {"before": [], "answers": ""}
    if not (ref.startswith("t") and ref[1:].isdigit()):
        return out
    try:
        tid = int(ref[1:])
        own = list(store.query("turns", where={"id": tid}, limit=1))
        if not own:
            return out
        session = str(own[0].get("session_id") or "")
        rows = store.query("turns", where={"session_id": session, "id": {"<": tid}},
                           order="id desc", limit=MATCH_SCAN)
        before: list[str] = []
        for row in rows:
            text = truncate(" ".join(str(row.get("text") or "").split()), MATCH_LINE_CHARS)
            if not text or is_superseded(row):
                continue
            if str(row.get("role") or "") == "assistant":
                out["answers"] = out["answers"] or text
            elif len(before) < MATCH_BEFORE:
                before.append(text)
            if out["answers"] and len(before) >= MATCH_BEFORE:
                break
        out["before"] = before[::-1]
    except Exception:  # noqa: BLE001 - a turn is judged alone when its neighbours are unread
        log.warning("pages: turn %s's neighbours could not be read", ref, exc_info=True)
    return out


def match_item(store: StoreLike, row: Mapping[str, Any], *, key: str, via: str,
               nominees: Sequence[str] = (), barred: Sequence[str] = (),
               moved_from: str = "") -> dict[str, Any]:
    """One row as the judgement's item: `{key, ref, kind, standing, of, text
    (a day's snapshot only), show, before, answers, nominees, barred, via,
    from, many}`. A turn carries its neighbours (`turn_context`)."""
    ref, kind = str(row["ref"]), str(row["kind"])
    said = " ".join(str(row.get("text") or "").split())
    near = turn_context(store, ref) if kind == K_TURN else {"before": [], "answers": ""}
    return {"key": key, "ref": ref, "kind": kind, "standing": str(row.get("standing") or THOUGHT),
            "of": row.get("of"), "text": said if kind == K_DAY else "",
            "show": truncate(said, MATCH_SHOW_CHARS), "before": near["before"],
            "answers": near["answers"], "nominees": [p for p in nominees if p],
            "barred": sorted({p for p in barred if p}), "via": via, "from": moved_from,
            "many": True, "nominated_by": {}}


def match_embed_text(item: Mapping[str, Any]) -> str:
    """What a judged row is embedded by: the line it answers, then its own."""
    return " ".join(f"{item.get('answers') or ''} {item.get('show') or ''}".split())


def judged_keys(store: StoreLike) -> set[str]:
    """The keys `note_matched` recorded. Raises on a store fault."""
    rows = store.query("ledger", where={"source": LEDGER_SOURCE, "event": EV_MATCH_JUDGED},
                       order="id")
    return {str(r["json"].get("key") or "") for r in rows if isinstance(r.get("json"), Mapping)}


def due_matched(store: StoreLike, target_date: _date, *, tz: str = DEFAULT_TZ,
                session: str = "", memo: MatchMemo | None = None) -> list[dict[str, Any]]:
    """The rows due a judgement by meaning, never judged (`judged_keys`): the
    day's route-3 rows (`day_texts`, the target note-day and the
    `READ_LOOKBACK_DAYS - 1` before: a failed call writes nothing, so its row
    is here again), a theme's evidence turn or moment not yet on its page, and
    the card writer's re-files (`EV_REFILE_DUE`). Reads only; raises on a
    store fault."""
    from types import SimpleNamespace

    state = interests.load(store)
    digest = SimpleNamespace(session_id=session)
    done = judged_keys(store)
    out: list[dict[str, Any]] = []
    texts: dict[str, dict[str, Any]] = {}
    for back in range(READ_LOOKBACK_DAYS - 1, -1, -1):
        for row in day_texts(store, digest, target_date - _timedelta(days=back), tz=tz):
            texts[str(row["ref"])] = dict(row)
    rows = [r for r in texts.values() if r["ref"] not in done and r["kind"] in MATCH_KINDS]
    nominated: dict[str, list[tuple[int, str]]] = {}
    said_by: dict[str, dict[str, list[str]]] = {}
    for f in collect_matched(store, state, digest, target_date, tz=tz, texts=rows,
                             memo=memo):
        nominated.setdefault(str(f["ref"]), []).append((-len(f.get("words") or ()), f["pid"]))
        said_by.setdefault(str(f["ref"]), {})[f["pid"]] = [str(w) for w in f.get("words") or ()]
    for row in rows:
        named = [pid for _n, pid in sorted(nominated.get(row["ref"], ()))[:MATCH_NOMINEES_MAX]]
        item = match_item(store, row, key=row["ref"], via=VIA_MATCHED, nominees=named,
                          barred=[row.get("own") or ""])
        #: The words each nominee was named by (a record; never shown the call).
        item["nominated_by"] = {p: said_by[row["ref"]][p] for p in named}
        out.append(item)
    held: dict[str, set[str]] = {}
    for page in all_pages(store):
        for m in members(page):
            held.setdefault(str(m.get("ref") or ""), set()).add(str(page.get("id") or ""))
    filings, _withdrawn = collect_keyed(store, state, day=target_date.isoformat())
    for f in filings:
        key = f"{f['ref']}@{f['pid']}"
        if not f.get("by_meaning") or f["kind"] not in EVIDENCE_KINDS or key in done \
                or f["pid"] in held.get(f["ref"], ()):
            continue
        _when, said = member_text(store, {"ref": f["ref"], "kind": f["kind"]})
        if said:
            out.append(match_item(store, {**f, "text": said}, key=key, via=VIA_MEANING,
                                  nominees=[f["pid"]]))
    for row in store.query("ledger", where={"source": LEDGER_SOURCE, "event": EV_REFILE_DUE},
                           order="id"):
        payload = row.get("json")
        key = f"{(payload or {}).get('ref')}^{row.get('id')}"
        if not isinstance(payload, Mapping) or key in done:
            continue
        _when, said = member_text(store, payload)
        said = said or str(payload.get("text") or "")
        if said:
            out.append(match_item(
                store, {**payload, "text": said, "of": payload.get("of")}, key=key,
                via=VIA_MATCHED, nominees=[str(payload.get("nominee") or "")],
                barred=[str(payload.get("from") or "")], moved_from=str(payload.get("from") or "")))
    return out


def match_messages(item: Mapping[str, Any], candidates: Sequence[Mapping[str, Any]]
                   ) -> list[dict[str, str]]:
    """The one call's messages: the row as what it is, a turn with the
    robot's line it answers and his turns before it; each candidate's id,
    name and card's first lines. Pure."""
    system = (
        "You decide which of the robot's topic pages a row of its day is about: none, "
        "one, or several. A row is about a page only when the page's subject is what "
        "the row talks about. Sharing a word is NOT enough: \"This is going to work.\" "
        "is not about a page on someone's job, and a greeting, a filler or a remark to "
        "the robot (\"Uh robot.\") is about no page. A short line means what it "
        "answers: read it with the robot's line before it and the turns before it, "
        "which are shown for that and are never themselves filed. A row about two "
        "subjects is on both pages. For each page, give the few words (of the row, or "
        "of what it answers) the filing rests on. Answer only "
        "{\"pages\": [{\"page\": \"<candidate id>\", \"words\": \"<the words>\"}]}, "
        "with an empty list when it is about none of them.")
    lines = [f"ROW ({MATCH_WHAT.get(str(item.get('kind') or ''), 'a row the robot holds')}):"
             f" {item.get('show') or ''}"]
    if item.get("before") or item.get("answers"):
        lines[:0] = [*(f"BEFORE (Ryan): {b}" for b in item.get("before") or ()),
                     *([f"BEFORE (the robot, which the row answers): {item['answers']}"]
                       if item.get("answers") else [])]
    lines += ["", "CANDIDATE PAGES:"]
    for c in candidates:
        lines.append(f"- id: {c['id']} | name: {c['name']}"
                     + (f" | card: {c['card']}" if c.get("card") else ""))
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)}]


def match_schema(candidates: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The reply's shape, every field bounded: a list of `{page, words}`,
    each page one of the candidates' ids."""
    ids = [str(c["id"]) for c in candidates] or [NONE]
    return {"type": "object", "additionalProperties": False, "required": ["pages"],
            "properties": {"pages": {
                "type": "array", "maxItems": min(MATCH_PAGES_MAX, len(ids)),
                "items": {"type": "object", "additionalProperties": False,
                          "required": ["page", "words"],
                          "properties": {"page": {"type": "string", "enum": ids},
                                         "words": {"type": "string",
                                                   "maxLength": MATCH_WORDS_CHARS}}}}}}


def match_verdict(reply: object, candidates: Sequence[Mapping[str, Any]]
                  ) -> list[tuple[str, str]]:
    """THE CODE HOLDS IT: `[(page id, words)]` for each answered page that is
    one of the candidates', once, at most `MATCH_PAGES_MAX`; any other id, a
    page named rather than its id, or no `pages` files nowhere. Pure."""
    if not isinstance(reply, Mapping) or not isinstance(reply.get("pages"), list):
        return []
    allowed = {str(c["id"]) for c in candidates}
    out: dict[str, str] = {}
    for got in reply["pages"]:
        if not isinstance(got, Mapping):
            continue
        pid = str(got.get("page") or "").strip()
        if pid in allowed and pid not in out:
            out[pid] = truncate(" ".join(str(got.get("words") or "").split()),
                                MATCH_WORDS_CHARS)
    return list(out.items())[:MATCH_PAGES_MAX]


def match_candidates(item: Mapping[str, Any], near: Sequence[str],
                     targets: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """`read_candidates` over the nearest and the nominees, less the row's
    barred pages (the page a fact is keyed to, the page a ruling took it
    off). Pure."""
    barred = set(item.get("barred") or ())
    return [c for c in read_candidates(near, list(item.get("nominees") or ()), targets)
            if c["id"] not in barred]


@interests.one_writer
def file_matched(store: StoreLike, item: Mapping[str, Any], pid: str, *, words: str,
                 now: float) -> bool:
    """File one judged row on one answered page through the one filer, as
    its route files (`via`: a CANDIDATE for route 3 and a re-file, kept for
    evidence), the words it rests on as its `words`. NEVER MINTS. Refused
    (False) when the page is gone, no target, barred, or held apart from the
    side the row names (BRIEF 560)."""
    page = load_page(store, pid)
    if page is None or not is_match_target(page) or pid in set(item.get("barred") or ()):
        return False
    state = interests.load(store)
    entry = interests.by_id(state, pid)
    #: A re-file's ruling named this side itself (and held the pair apart).
    if entry is not None and item.get("show") and not item.get("from") \
            and interests.parted(state, item["show"], entry):
        return False
    rests = list(dict.fromkeys(_phrase(words).split()))[:MATCH_WORDS_MAX]
    if not file(store, page, str(item["ref"]), kind=str(item["kind"]), via=str(item["via"]),
                standing=str(item.get("standing") or THOUGHT), now=now, words=rests,
                of=item.get("of"), text=str(item.get("text") or ""),
                moved_from=str(item.get("from") or "")):
        return False
    save_page(store, page, now=now)
    return True


def note_matched(store: StoreLike, item: Mapping[str, Any], answered: Sequence[str],
                 candidates: Sequence[str], *, now: float) -> bool:
    """One `EV_MATCH_JUDGED` row: the row was judged (onto `answered`, or
    none), so it is not asked again."""
    return append_ledger(store, LEDGER_SOURCE, {
        "event": EV_MATCH_JUDGED, "key": str(item["key"]), "ref": str(item["ref"]),
        "pages": list(answered), "candidates": list(candidates),
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER) is not None


def note_refile_due(store: StoreLike, m: Mapping[str, Any], *, from_page: str,
                    nominee: str, now: float) -> bool:
    """BRIEF 932: a row the card writer ruled off `from_page`, naming an
    EXISTING page (`nominee`), waits for the judgement (`due_matched`)."""
    return append_ledger(store, LEDGER_SOURCE, {
        "event": EV_REFILE_DUE, "ref": str(m.get("ref") or ""), "kind": str(m.get("kind") or ""),
        "standing": str(m.get("standing") or THOUGHT), "of": m.get("at"),
        "text": truncate(" ".join(str(m.get("text") or "").split()), TEXT_CHARS),
        "from": from_page, "nominee": nominee,
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER) is not None


# ------------------------------------ route 2: by the writer, as it writes


@interests.one_writer
def file_written(store: StoreLike, ref: str, *, kind: str, standing: str, now: float,
                 pid: str = "", subject: str = "", name: str = "",
                 page_kind: str = interests.KIND_SUBJECT, may_mint: bool = False,
                 of: object = None, text: str = "", by_meaning: bool = False) -> str:
    """Route 2: file a row its writer just wrote, on the writer's own worker
    thread. Returns the page id, or "" when no page takes it (no page and no
    mint, a tombstone, already there). Never raises: filing never costs the
    write, and the nightly catch-up files what this missed.

    BRIEF 864: a row `by_meaning` (a subject-keyed question or fact) that
    would reach an EXISTING subject page by a shared word is NOT filed here:
    no Tier B call runs on a tool thread during his turn, so the row waits
    for the nightly leg (`brain.context.page_reads`), which judges it by its
    meaning. Its own subject's page may still be minted here, as before."""
    try:
        if pid and pid in forgotten_ids(store):
            return ""
        state = interests.load(store)
        lex = None
        if subject and not pid:
            from . import subject as _subject

            lex = _subject.lexicon(store, interests_state=state)
        entry = resolve_entry(state, pid=pid, subject=subject, lexicon=lex)
        if deferred({"by_meaning": by_meaning, "kind": kind}, entry):
            return ""
        changed = False
        if entry is None and may_mint:
            entry = mint(store, state, name or subject, kind=page_kind, ref=ref, now=now,
                         standing=standing, forgotten=forgotten_ids(store))
            changed = entry is not None
        if entry is None:
            return ""
        if (page_kind == interests.KIND_PERSON and kind == K_FACT
                and str(entry.get(interests.ID_FIELD) or "") == pid
                and interests.kind_of(entry) != interests.KIND_PERSON):
            entry[interests.KIND_FIELD] = interests.KIND_PERSON
            changed = True
        if changed:
            interests.save(store, state, now=now)
            entry = interests._merged_target(state, entry)
        ident = str(entry.get(interests.ID_FIELD) or "")
        if not ident or ident in forgotten_ids(store):
            return ""
        page = load_page(store, ident) or empty_page(ident)
        if page.get("forgotten"):
            return ""
        page["name"] = str(entry.get("topic") or "")
        page["kind"] = interests.kind_of(entry)
        if not file(store, page, ref, kind=kind, via=VIA_WRITER, standing=standing, now=now,
                    of=of, text=text):
            return ""
        save_page(store, page, now=now)
        return ident
    except RowMoved:  # BRIEF 551: `one_writer` runs it again from its read
        return ""
    except Exception:  # noqa: BLE001 - filing never costs the write
        log.warning("pages: a written row was not filed", exc_info=True)
        return ""


def file_fact(store: StoreLike, key: str, payload: Mapping[str, Any], *, now: float,
              turn_source: str | None = None) -> str:
    """`remember_fact`'s row, on its person's page the same minute. BRIEF 669:
    a fact about him goes to his page too; the matcher still finds the
    subjects it names at night. `turn_source` is the asking turn's
    (`ToolContext.turn_source`); unknown, the run's turn is read."""
    who = fact_who(key)
    if not who or not payload.get("fact"):
        return ""
    source = str(turn_source or "") or run_source(store, payload.get("run_id"))
    standing = fact_standing(payload, source)
    of = payload.get("last_seen") or payload.get("first_seen")
    if who != PRIMARY and not _keys_a_person(store, payload):
        #: 542: route 1's rule (541, brief 540): a `<who>` keyed under a
        #: question's subject topic is a subject, never a person.
        return file_written(store, key, kind=K_FACT, standing=standing, now=now,
                            subject=str(payload.get("who") or who), may_mint=True, of=of,
                            by_meaning=True)
    return file_written(store, key, kind=K_FACT, standing=standing,
                        now=now, pid=who, name=str(payload.get("who") or who),
                        page_kind=interests.KIND_PERSON, may_mint=True, of=of)


def backfill_primary(store: StoreLike, *, now: float) -> dict[str, Any]:
    """BRIEF 669: ONE backfill of the `fact.<him>.*` rows kept before he had a
    page, each filed to it by the writer's own route (`file_written`). Runs
    once on the brain's own store (`app`, at start): a done-row
    (`BACKFILL_STATE`) is written after the pass with its count, and the
    count is logged once (`BACKFILL_EVENT`). Idempotent twice over: the
    done-row stops a second pass, and `file` never files a member twice.
    Nothing is moved or deleted: a fact row is read, never written. Never
    raises."""
    from . import people

    try:
        if read_state(store, BACKFILL_STATE):
            return {"ok": True, "filed": 0, "done": True}
        day = _date.fromtimestamp(float(now)).isoformat()
        rows = [(k, p) for k, p in _fact_rows(store)
                if fact_who(k) == PRIMARY and p.get("fact")
                and people.tool_fact_in_force(p, date=day)]
        sources: dict[str, str] = {}
        offered = [(k, p, fact_standing(p, run_source(store, p.get("run_id"), sources)))
                   for k, p in rows]
        #: What may mint his page first, as the nightly pass orders it.
        offered.sort(key=lambda item: item[2] not in MINTING)
        filed = 0
        for key, payload, standing in offered:
            got = file_written(store, key, kind=K_FACT, standing=standing, now=now,
                               pid=PRIMARY, name=str(payload.get("who") or "Ryan"),
                               page_kind=interests.KIND_PERSON, may_mint=True,
                               of=payload.get("last_seen") or payload.get("first_seen"))
            filed += 1 if got else 0
        outcome = {"filed": filed, "facts": len(rows), "at": iso(now)}
        write_state(store, BACKFILL_STATE, outcome, writer=WRITER)
        append_ledger(store, LEDGER_SOURCE, {"event": BACKFILL_EVENT, "ts": iso(now),
                                             **outcome}, writer=WRITER)
        log.info("pages: his page backfilled with %d of %d facts", filed, len(rows))
        return {"ok": True, "filed": filed, "done": False}
    except Exception:  # noqa: BLE001 - the backfill never costs a start
        log.warning("pages: his page was not backfilled", exc_info=True)
        return {"ok": False, "filed": 0, "done": False}


def file_question(store: StoreLike, key: str, payload: Mapping[str, Any], *,
                  now: float) -> str:
    """`note_curiosity`'s row, on the page its own `topic` names
    (`person:<name>`, or a subject a page already holds). A question is the
    robot's own (`thought`) and mints nothing."""
    topic = " ".join(str(payload.get("topic") or "").split())
    if not topic:
        return ""
    if topic.lower().startswith("person:"):
        who = topic.split(":", 1)[1].strip()
        return file_written(store, key, kind=K_CURIOSITY, standing=THOUGHT, now=now,
                            pid=person_id(who), name=who, page_kind=interests.KIND_PERSON)
    return file_written(store, key, kind=K_CURIOSITY, standing=THOUGHT, now=now,
                        subject=topic, by_meaning=True)


@interests.one_writer
def withdraw(store: StoreLike, ref: str, *, now: float, why: str = WHY_WITHDRAWN) -> list[str]:
    """3.5: a withdrawn or replaced row leaves EVERY page at once, in code
    (one `page.unfiled` row per page that held it). Returns those page ids.
    Never raises."""
    left: list[str] = []
    try:
        told = _told_by(store, ref)
        held = all_pages(store)
        for page in held:
            changed = member(page, ref) is not None and unfile(store, page, ref, why=why,
                                                               now=now)
            changed = _unfile_told(store, page, told, now=now) or changed
            if changed:
                save_page(store, page, now=now)
                left.append(str(page["id"]))
        #: BRIEF 550: an alias struck with the row leaves the matcher now.
        #: Read from the pages as saved, so a re-run (the interests row
        #: moved) still puts them on the entry.
        state = interests.load(store)
        if sync_names(state, held):
            interests.save(store, state, now=now)
    except Exception:  # noqa: BLE001 - the withdrawal itself stands (a `RowMoved`
        #: swallowed here is still re-run: `mark_moved` flagged the run)
        log.warning("pages: a withdrawn row was not unfiled", exc_info=True)
    return left


def _told_by(store: StoreLike, ref: str) -> dict[str, frozenset[str]]:
    """551: when `ref` is a FORGOTTEN fact, `{turn ref: the forgotten facts'
    words}` for the turns of the run it was told in (`forgotten_told`, 543's
    one reading of it); else nothing. Reads only."""
    try:
        row = store.get("state", ref)
    except Exception:  # noqa: BLE001
        return {}
    payload = (row or {}).get("json")
    if not isinstance(payload, Mapping) or payload.get("status") != FACT_FORGOTTEN:
        return {}
    rid = str(payload.get("run_id") or "").strip()
    if not rid:
        return {}
    mine = {f"t{r.get('id')}" for r in store.query(
        "turns", where={"run_id": rid, "role": "user"}, limit=TOLD_IN_TURNS)}
    return {k: v for k, v in forgotten_told(store).items() if k in mine}


def _unfile_told(store: StoreLike, page: dict[str, Any], told: Mapping[str, frozenset[str]],
                 *, now: float) -> bool:
    """551: unfile from `page` each CANDIDATE turn (route 3, `via: matched`)
    that told a forgotten fact and does not name the page on its own words
    (`match_page_without`, the rule 543 put on new candidates). One
    `page.unfiled` row each, with the reason; nothing deleted. Pure of the
    page row save (the caller saves)."""
    if not told or page.get("forgotten"):
        return False
    gone = [m for m in members(page) if m.get("ref") in told and m.get("kind") == K_TURN
            and m.get("via") == VIA_MATCHED]
    if not gone:
        return False
    from . import subject as _subject

    state = interests.load(store)
    entry = interests.by_id(state, str(page.get("id") or "")) or {
        "topic": page.get("name") or ""}
    lex = _subject.lexicon(store, interests_state=state)
    changed = False
    for m in gone:
        ref = str(m["ref"])
        rows = store.query("turns", where={"id": int(ref[1:])}, limit=1) \
            if ref[1:].isdigit() else []
        text = str((rows[0] if rows else {}).get("text") or m.get("text") or "")
        if match_page_without(text, told[ref], entry, lex):
            continue  # it names the page on its own words: it stays
        changed = unfile(store, page, ref, why=WHY_FORGOTTEN_TOLD, now=now) or changed
    return changed


# --------------------------------------------------------------- the readers


def lookup(store: StoreLike, about: object) -> dict[str, Any] | None:
    """The page `about` names, followed through a merge: by id (a person's
    slug, a page id), else by the one matcher over the entries. None when no
    page answers. A tombstone is returned AS a tombstone (`forgotten`): the
    caller refuses to render it. Reads two or three state rows; never raises."""
    words = " ".join(str(about or "").split())
    if not words:
        return None
    try:
        if person_id(words) == PRIMARY:
            #: BRIEF 669: his page by its id, never a subject named like him.
            return load_page(store, PRIMARY)
        if person_id(words) in forgotten_ids(store):
            return tombstone(empty_page(person_id(words), kind=interests.KIND_PERSON))
        state = interests.load(store)
        entry = interests.by_id(state, words) if is_page_id(words) else None
        if entry is None:
            #: BRIEF 584: a person by the one resolution (a record's key or a
            #: name it goes by: the face's enrolled alias) is their page.
            from . import people

            record_key = people.resolve_key(people.load(store).get("people") or {}, words)
            if record_key:
                entry = interests.by_id(state, person_id(record_key))
        if entry is not None:
            entry = interests._merged_target(state, entry)
        else:
            from . import subject as _subject

            entry = resolve_entry(state, subject=words,
                                  lexicon=_subject.lexicon(store, interests_state=state))
        if entry is None:
            return None
        return load_page(store, str(entry.get(interests.ID_FIELD) or ""))
    except Exception:  # noqa: BLE001 - a read never costs the turn
        log.warning("pages: the page could not be looked up", exc_info=True)
        return None


def register_faculties() -> None:
    """The `pages` slot, ORDER 45: after `interests` (44), whose row it reads,
    and before `goals` (46). No model call, so the short cap."""
    from .faculties import ORDER
    from .nightly import Faculty, register

    register(Faculty(name="pages", run=nightly, deps=("interests",),
                     timeout_s=TIMEOUT_S, order=ORDER["pages"]))
    #: The card writer, ORDER 62: after `self_intentions` (60), before the
    #: nightly note (70), so no model call of this design stands in front of
    #: goals (46). It reads what `pages`, `people` and `episodic` wrote.
    from . import page_cards

    register(Faculty(name="page_cards", run=page_cards.nightly,
                     deps=("pages", "people", "episodic"), tier="a", priority=2,
                     timeout_s=page_cards.FACULTY_TIMEOUT_S, order=ORDER["page_cards"]))


__all__ = [
    "FACTS_ONE_READ", "PAGES_ONE_READ", "fact_rows_one_read", "pages_one_read",
    "CARD_DUE_MARK", "on_card_due",
    "EV_APART", "EV_FILED", "EV_KEPT", "EV_REVISED", "EV_UNFILED", "FOUND", "HEARD",
    "EV_LINK_KEPT", "EV_LINK_PROPOSED", "EV_LINK_REFUSED", "EV_LINK_RETRACTED",
    "EV_LINK_WITHDRAWN", "REVIEW_EVENTS",
    "HELD_CANDIDATE", "HELD_KEPT", "KINDS", "KNOWABLE", "LEDGER_SOURCE", "MINTING",
    "PASS_EVENT", "PASS_STATE", "SEEN", "STANDINGS", "STATE_PREFIX", "THOUGHT", "TOLD",
    "VIA_KEY", "VIA_MATCHED", "VIA_WRITER", "WHY_UNMERGED", "all_pages", "collect_keyed",
    "counts_of",
    "forget_page",
    "ANSWER_SUFFIX", "answer_standing", "collect_answers",
    "collect_matched", "day_texts", "file_fact", "file_question", "file_written",
    "EV_MATCH_JUDGED", "EV_REFILE_DUE", "EVIDENCE_KINDS", "MATCH_KINDS", "due_matched",
    "file_matched", "is_match_target", "match_candidates", "match_embed_text", "match_item",
    "match_messages", "match_plan_inputs", "match_schema", "match_targets", "match_verdict",
    "note_matched", "note_refile_due", "turn_context",
    "MatchMemo", "match_page", "match_prepared", "match_prepared_without",
    "moment_standing", "prepare_page", "prepare_text", "page_names", "withdraw",
    "keep", "member_text", "FACT_FORGOTTEN", "forgotten_told", "match_page_without",
    "empty_page", "evidence_ref", "fact_standing", "fact_who", "file", "forgotten_ids",
    "is_page_id", "ledger_standing", "load_page", "lookup", "member", "members",
    "membership", "mint", "mint_refusal", "nightly", "page_key", "person_id",
    "register_faculties", "resolve_entry", "run_source", "save_page", "series",
    "tombstone", "turn_standing", "unfile",
    "EV_POSITION", "hosts_in", "row_hosts",
    "given_hosts",
    "CARD_SHOW_CHARS", "EV_READ_NOWHERE", "K_READ", "NONE", "READ_LOOKBACK_DAYS",
    "READ_NEAREST", "READ_OPPOSING", "READ_PREFIX", "READ_SHOW_CHARS", "VIA_MEANING",
    "WEB_READS", "card_lines", "due_reads", "file_read", "is_read_target",
    "judged_refs", "linked_targets", "nearest", "note_nowhere", "read_candidates",
    "read_embed_text", "read_of", "read_plan_inputs", "read_rows", "read_targets",
    "read_verdict", "run_links", "verdict_messages", "verdict_schema",
    "PHRASE_NOMINEES_MAX", "phrase_nominees",
]
