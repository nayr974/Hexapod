"""Interests: what the robot keeps coming back to, by a rule and not a model.

BRIEF 450, serving `personality.md` 6.2 (the interest engine) and section 7
(becoming), on decision 170: "I'd hope for a richer variety of goals and
interests that it actively pursues". `docs/rules/mind-faculties.md` s13 is the
old rule; this reverses decision 167's "no interest engine".

WHAT LIVES HERE. One row (`state.mind.interests`) of active and faded
entries `{topic, charge, last, evidence[]}` with a signed charge, and the
nightly pass that writes it, ORDER 44. **DETERMINISTIC, NO MODEL CALL.** The
pass reads FOUR SOURCES ONLY, each adding a fixed increment (`INCREMENTS`) and
one evidence ref (a row id):

* `topic`     -- a topic worked on `TOPIC_NIGHTS` or more nights (`topics`'
                 `work` ring on the curiosity row);
* `curiosity` -- a curiosity resolved via search or look WITH a source
                 (`resolve_via`, `resolved_source`);
* `music`     -- music the robot itself chose (relief's MUSIC rows on the
                 ledger, `event='mind.relief'`);
* `theme`     -- a subject HIS turns (`HIS_SOURCES`, the live session)
                 carried on a robot-day: the digest names the day's SUBJECTS
                 (BRIEF 471: its `subjects`, short noun phrases, not its
                 sentence `themes`), and one counts for a day only when his
                 own turns of that day carry it. BRIEF 478: ONE such day mints
                 a weak interest (`INCREMENTS[theme]`, under a 4-day half-life
                 it fades in about a week), each further day it returns adds
                 again, and a subject that does not return fades. There is no
                 count of days as a bar: 11-13's "Magic: The Gathering" was
                 carried by his turn 24392 and recorded under `themes` with
                 days ["2026-11-13"], and the old three-day bar
                 (`THEME_DAYS`) kept it from the interests (`from_theme` 0).

THE DECAY IS s13's: |charge| >= `CORE_AT` is core and halves over
`CORE_HALF_LIFE_D`, the rest over `HALF_LIFE_D`, sign preserved, from the
entry's own `last`. An entry under `FADE_UNDER` is archived IN PLACE (`status:
faded`) and never deleted; a later piece of evidence revives it (s13: "dormant
entries revive on touch"). META CAP: at most `META_CAP` active entries about
the robot itself, its memory or its code; a third is refused.

WHAT IS DELIBERATELY NOT HERE (a draft's list, recorded in its commit).

* **No crowding pressure.** s13 divides the half-life by positive cores past
  nine; brief 450 names only the two half-lives and the cap.
* **No taste write-through, no tiers, no distinctness warning.** s13 rows the
  brief does not carry.
* **No goals wiring.** "the nightly goals pass may read interests as a mint
  source (451 does the wiring)".

THE `/health` COUNT is `health()`, nested under `/health.mind.interests`
(`row_keys.HEALTH_MIND_INTERESTS_KEYS`); `HEALTH_WRITES` is a top-level set
and gains nothing.

QUIET (459) needs nothing here: the pass and the Self line are inward, and
relief's READ is an activity, which `activities.AVAILABLE[READ]` already holds
behind `asleep` -- the mind loop's door, bound to `RestScalar.quiet`.

THE LEDGER SOURCE IS `becoming`, for `goals.py`'s reason: `ledger.source` is
CHECK-constrained and `interests` is not one of its values.
"""

from __future__ import annotations

import functools
import logging
import re
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import common as _common
from . import robot_name as _robot_name
from .common import (
    DEFAULT_TZ,
    RowMoved,
    StoreLike,
    append_ledger,
    as_float,
    cas_state,
    clamp,
    clear_moved,
    decay,
    epoch,
    iso,
    local_date,
    mark_moved,
    note_read,
    read_state,
    rebase,
    run_guarded,
    slug,
    truncate,
)

log = logging.getLogger("mind.interests")

WRITER = "mind.interests"
#: Brief 450: "STATE `mind.interests`".
STATE = "mind.interests"
#: See the module docstring: `goals.py`'s precedent.
LEDGER_SOURCE = "becoming"
PASS_EVENT = "interests.pass"
ITEMS_MEMBER = "interests"

#: BRIEF 590: brief 450's "up to 16 entries" (`CAP`, "the 17th entry evicts
#: the lowest |charge|") is gone (decisions 83 and 187). It faded an interest
#: the robot still held by count: live 2026-11-19 to 11-22, 11 evicted, 19 of
#: the row's 21 faded entries were faded that way, and 20 of them still above
#: `FADE_UNDER` on 11-22. An entry leaves by its own rule -- its charge decays
#: under `FADE_UNDER` (`decay_entries`) -- and a reader that shows only some
#: takes the highest charge first (`top`).
#: Brief 450 (3): "at most two entries about the robot itself, its memory or
#: its code". s13's reason: "the list drifts self-referential because the
#: Becoming digest over-weights its own system events".
META_CAP = 2
#: **BRIEF 486 (counts): THE META CAP IS WHERE COMPETITION BEGINS.** A third
#: self-referential entry was refused on the count. Now, at `META_CAP`
#: active meta entries, the newcomer's charge (what this touch would leave
#: it: its decayed charge plus the source's increment) competes with the
#: weakest meta entry's |decayed charge|; a stronger newcomer is admitted and
#: the weakest is faded in place (`evicted`, `displaced_by`), as
#: the old count's eviction faded; one no stronger is `meta_refused` as before.
DISPLACED_BY_FIELD = "displaced_by"

#: s13, Charge model: "|charge| >= 0.5 = core (half-life 56 d), else 4 d; sign
#: preserved".
CORE_AT = 0.5
CORE_HALF_LIFE_D = 56.0
HALF_LIFE_D = 4.0
#: Brief 450 (3): "entries under 0.05 are archived in place".
FADE_UNDER = 0.05
CHARGE_MAX = 1.0

ACTIVE = "active"
FADED = "faded"

SOURCE_TOPIC = "topic"
SOURCE_CURIOSITY = "curiosity"
SOURCE_MUSIC = "music"
SOURCE_THEME = "theme"
#: BRIEF 495 (2): a finding stored against a goal (`goals.record_lookup`):
#: the interest its subject belongs to is raised, or a weak one is minted at
#: 478's theme increment. The ref is the finding's `store_key`.
SOURCE_FINDING = "finding"
#: Brief 450 (2): "each source adds a fixed increment named in a constant".
#: Each is inside s13's own bound ("adjust delta clamped +-0.2"). A worked
#: topic is the strongest because it is three nights of the robot's own work.
INCREMENTS: dict[str, float] = {
    SOURCE_TOPIC: 0.2,
    SOURCE_CURIOSITY: 0.15,
    SOURCE_MUSIC: 0.1,
    SOURCE_THEME: 0.15,
    SOURCE_FINDING: 0.15,
}
#: TOPIC PAGES (topics-design-draft 3.1): a row filed to a subject with no
#: entry mints one at the theme increment (weak: it fades in about a week
#: unless it returns). The ref is the filed row's own name.
SOURCE_FILED = "filed"
INCREMENTS[SOURCE_FILED] = INCREMENTS[SOURCE_THEME]
#: BRIEF 928 (b): AN INTEREST IT CHOSE. Something an exploring pass read and
#: wanted more of (`explore.take`) is minted at the theme increment and marked
#: by its ORIGIN, `own` (it chose it, nobody asked); the existing `source`
#: values keep their meaning. Its first finding and that finding's source
#: are kept under it (`FIRST_FINDING_FIELD`: `{text, source, ground, at}`).
SOURCE_EXPLORE = "explore"
INCREMENTS[SOURCE_EXPLORE] = INCREMENTS[SOURCE_THEME]
ORIGIN_FIELD = "origin"
ORIGIN_OWN = "own"
FIRST_FINDING_FIELD = "first_finding"
OWN_EVENT = "interests.own"
FINDING_CHARS = 600
#: TOPIC PAGES (3.1): every entry carries a stable `id` (its page is
#: `state.mind.page.<id>`) and a `kind`. A person entry's id is the person's
#: slug as `fact.<who>` spells it (`pages.person_id`). `names` are the other
#: words the subject goes by (the nightly card writer's, landing 10).
ID_FIELD = "id"
KIND_FIELD = "kind"
NAMES_FIELD = "names"
KIND_SUBJECT = "subject"
KIND_PERSON = "person"
KINDS: tuple[str, ...] = (KIND_SUBJECT, KIND_PERSON)
ID_CHARS = 48
#: TOPIC PAGES (3.5): pairs of entry ids the nightly writer ruled two
#: subjects (`pages` writes it, with a `page.apart` ledger row); the merge
#: never joins such a pair again.
APART_MEMBER = "apart"
#: TOPIC PAGES (3.5): set on a forgotten person's entry by
#: `pages.forget_page`, cleared by the `pages` leg once the name is off
#: `mind.people`'s forgotten list. While set, `touch` raises nothing on it.
FORGOTTEN_FIELD = "forgotten"
#: BRIEF 922: an entry SET BACK TO A CANDIDATE (`mind.pages.HELD_FIELD`): one
#: stray read started its page. Faded, and touched by nothing until a second
#: mention makes it a page again (`mind.pages.revive` lifts the mark).
HELD_FIELD = "held_candidate"
#: BRIEF 495 (1): when a touch last RAISED the entry's charge. The mull reads
#: it as an interest whose charge has risen (`goals.risen_interest`).
RISEN_AT_FIELD = "risen_at"
#: BRIEF 495 (2): the ledger row a finding's feeding writes.
FED_EVENT = "interests.fed"

#: Brief 450 (2): "a topic worked on three or more nights".
TOPIC_NIGHTS = 3
#: How far back a theme's days are remembered on the row (`themes`). BRIEF
#: 478: the days are a record of when it came up, not a bar to pass.
THEME_WINDOW_D = 14
#: The bound on the theme memory. The row is one `state` value.
THEMES_KEEP = 64
#: Whose turns a theme must recur in: HIS (`common.HIS_SOURCES`, mind's half
#: of `brain.row_keys.HIS_TURN_SOURCES`; BRIEF 687 made this the one tuple
#: rather than a copy), in the robot's live conversation and never a bench
#: session.
HIS_SOURCES: tuple[str, ...] = _common.HIS_SOURCES
#: The live session's env name and the brain's own default for it
#: (`brain.app.Config`, `MindConfig.from_env`). A nightly faculty runs in a
#: spawned child with no config handed in, and inherits the brain's environ.
SESSION_ENV = "BRAIN_SESSION_ID"
DEFAULT_SESSION = "reachy"
#: How many of the newest user turns of the live session one night scans.
TURN_SCAN = 4000
#: The share of a theme's content words his turns of the day must carry for
#: the theme to count as his that day ("bird migration" needs one of two).
THEME_CARRIED = 0.5
#: Brief 450 (2): "a curiosity resolved via search or look with a source".
SOURCED_ROUTES: tuple[str, ...] = ("search", "look")
#: The relief deliberation's ledger event and the choice that is music. The
#: event is `brain.mind_loop.activities.EVENT_RELIEF`, respelled because
#: `mind` does not import `brain`; the test file holds the two equal.
RELIEF_EVENT = "mind.relief"
RELIEF_SOURCE = "social"
MUSIC_CHOICE = "music"
#: How many of the newest `social` ledger rows one night scans for music.
MUSIC_SCAN = 2000

#: The faculty's kill. No rule: the pass is model-free arithmetic over one
#: row and three bounded scans (curiosities, `MUSIC_SCAN` ledger rows,
#: `TURN_SCAN` turns), so it takes `predict`'s short cap, not a model's.
TIMEOUT_S = 120.0
#: The first pass has no `last_pass` to read from, so it reads one day back.
FIRST_WINDOW_S = 86400.0

EVIDENCE_KEEP = 12
TOPIC_CHARS = 80
#: Brief 450 (5): "the top three by charge".
SELF_TOP = 3
LINE_PREFIX = "Interests: "

#: s13's `_META_TERMS`, in this stack's words: the robot itself, its memory,
#: its code.
_META_RE = re.compile(
    r"\b(myself|my own (mind|memory|memories|code|self|thoughts?|mood|state|prompts?)|"
    r"my (memory|memories|code|codebase|prompts?|logs?|ledger|faculties|architecture)|"
    r"robot'?s? (memory|code|mind|self)|being a robot|self[- ]?(model|reflection|"
    r"awareness|knowledge|improvement)|source code|codebase|inner (voice|life)|"
    r"introspection|consciousness|sentience|language models?|llm)\b",
    re.I,
)


#: BRIEF 471 (2): a subject is a SHORT noun phrase ("a record", "his meeting");
#: a longer string is a sentence, which is what the themes were.
SUBJECT_WORDS = 5
#: BRIEF 471 (2): "never the robot's own workings, memory, search or
#: perception". `_META_RE` reads the robot itself; this reads its machinery.
#: BRIEF 971: the FORMER name only, as before the rename. This is a PAGE and
#: goal SUBJECT filter, not an address list: the robot's new name is the
#: subject of his name page (`runa`, the name candidate he chose), which must
#: keep being carded, so "Runa" is a subject here.
_WORKINGS_RE = re.compile(
    rf"\b(robot'?s?|{re.escape(_robot_name.FORMER_NAME.lower())}|memory|memories|recall|"
    r"search(es|ing)?|"
    r"retrieval|lookup|"
    r"perception|perceive|camera|microphone|mic|sensors?|tools?|prompts?|logs?|"
    r"ledger|database|audit)\b", re.I)


def is_meta(topic: object) -> bool:
    """Is this topic about the robot itself, its memory or its code?"""
    return bool(_META_RE.search(str(topic or "")))


# ------------------------------------------------------------------- the row


def empty_state() -> dict[str, Any]:
    """The row's shape, declared in one place. `line` is the Self block's
    string, rendered by its writer -- `goals.goal_line`'s bargain."""
    return {ITEMS_MEMBER: [], "themes": {}, "line": "", "last_pass": None, "version": 1}


def load(store: StoreLike) -> dict[str, Any]:
    """The row, with every key present. Never raises."""
    row = read_state(store, STATE)
    note_read(STATE, row)  # BRIEF 551: a guarded writer's base (else a no-op)
    return load_row(row)


def load_row(row: object) -> dict[str, Any]:
    """`load`'s shape, from a payload already read. Pure."""
    state = empty_state()
    if isinstance(row, Mapping):
        state.update(row)
    if not isinstance(state.get(ITEMS_MEMBER), list):
        state[ITEMS_MEMBER] = []
    if not isinstance(state.get("themes"), dict):
        state["themes"] = {}
    return state


#: BRIEF 542 -> 551: ONE READ-MODIFY-WRITE OF THE ROW AT A TIME. Every
#: writer loads the whole row, changes it and saves it whole, so two
#: interleaved lose the first one's update. The writers, and where each runs:
#: `feed` (a goal's finding: the brain, an `asyncio.to_thread` worker of the
#: reflective jobs), `pages.file_written` and `pages.withdraw` (the brain, a
#: memory tool's `to_thread` worker), `nightly` (leg 44) and `pages.nightly`
#: (leg 45), and 543's `page_cards.write_card` and `settle` (leg 62, after
#: each model call, never across one), which run in SPAWNED CHILD PROCESSES (`mind.nightly`; in the
#: brain on a thread only under the inline fallback).
#:
#: 542's guard was this lock alone, which a child process cannot see. 551's
#: is the store's compare-and-set (`common.run_guarded`, `save` through
#: `common.cas_state`): a save lands only if the row is what the writer read,
#: else the writer runs again from its read. THE LOCK STAYS for the brain's
#: own threads: two of them would otherwise burn re-runs on each other (a
#: re-run of a filing re-reads the lexicon and the forgotten list); it is
#: never taken on the event loop, and no writer holds it across a model call.
#: Re-entrant, so a writer called under another never waits on itself.
LOCK = threading.RLock()


def one_writer(fn: Callable[..., Any]) -> Callable[..., Any]:
    """BRIEF 542 -> 551: run `fn` holding `LOCK` (read at call time), as one
    guarded run (`common.run_guarded`): re-run from its read when its save
    found the row moved by another process, at most `ROW_ATTEMPTS` times."""
    @functools.wraps(fn)
    def held(*args: Any, **kwargs: Any) -> Any:
        with LOCK:
            return run_guarded(fn, *args, **kwargs)
    return held


def save(store: StoreLike, state: dict[str, Any], *, now: float) -> bool:
    """Re-render the line, write. The ONE write path. BRIEF 498 (4): two
    entries on one subject are merged first (`merge_duplicates`)."""
    from . import subject

    merged = merge_duplicates(state, now, subject.lexicon(store, interests_state=state))
    assign_ids(state)
    state["line"] = render_line(state)
    state["ts"] = now
    state["at"] = iso(now)
    state["version"] = 1
    #: BRIEF 551: a compare-and-set inside a guarded writer; the row having
    #: moved is raised (`RowMoved`) so the writer is run again from its read.
    wrote = cas_state(store, STATE, state, writer=WRITER)
    if wrote is None:
        raise mark_moved(STATE)
    if merged:
        try:
            append_ledger(store, LEDGER_SOURCE, {"event": MERGED_EVENT,
                                                 "at": round(float(now), 3), "ts": iso(now),
                                                 "merged": merged}, writer=WRITER)
        except Exception:  # noqa: BLE001 - the row is the account, not the merge
            log.warning("interests: the merge was not recorded", exc_info=True)
    return wrote


def save_reapplied(store: StoreLike, state: dict[str, Any],
                   ops: Sequence[Callable[[dict[str, Any]], Any]], *, now: float) -> bool:
    """BRIEF 551: save a writer's change WITHOUT RE-RUNNING THE WRITER. For a
    writer whose other effects (ledger rows, a page row) have already landed
    by the time it saves this row (`page_cards.write_card`): when the row
    moved, it is read again as it is now and the writer's own change, held
    as `ops` (each one a function of the row), is applied to that, then set
    again, at most `ROW_ATTEMPTS` times. Giving up is an ERROR with the key;
    the row keeps the other writer's value. Inside a guarded run only."""
    from .common import ROW_ATTEMPTS

    for _ in range(ROW_ATTEMPTS):
        try:
            return save(store, state, now=now)
        except RowMoved:
            clear_moved()
        row = read_state(store, STATE)
        rebase(STATE, row)
        state = load_row(row)
        for op in ops:
            op(state)
    log.error("interests: state %s moved under its writer on all %d attempts; gave up, the "
              "row keeps the other writer's value", STATE, ROW_ATTEMPTS)
    return False


def entries(state: Mapping[str, Any], *, status: str | None = ACTIVE) -> list[dict[str, Any]]:
    """The entries with this status (None: all of them), in row order."""
    return [e for e in (state.get(ITEMS_MEMBER) or []) if isinstance(e, dict)
            and (status is None or str(e.get("status") or ACTIVE) == status)]


_NOT_ID = re.compile(r"[^a-z0-9]+")


def id_slug(text: object) -> str:
    """TOPIC PAGES: a key-safe slug (lowercase, hyphenated, bounded). Pure."""
    return _NOT_ID.sub("-", str(text or "").strip().lower()).strip("-")[:ID_CHARS].strip("-")


def by_id(state: Mapping[str, Any], ident: object) -> dict[str, Any] | None:
    """TOPIC PAGES: the entry (active or faded) with this `id`, or None. The
    entry itself, NOT followed through a merge (`_merged_target` does that)."""
    want = str(ident or "").strip()
    if not want:
        return None
    return next((e for e in entries(state, status=None)
                 if str(e.get(ID_FIELD) or "") == want), None)


def new_id(state: Mapping[str, Any], topic: object) -> str:
    """TOPIC PAGES: an id no entry holds, from the topic's words."""
    base = id_slug(topic) or "page"
    ident, n = base, 2
    while by_id(state, ident) is not None:
        ident, n = f"{base}-{n}", n + 1
    return ident


def assign_ids(state: dict[str, Any]) -> int:
    """TOPIC PAGES: give every entry without one a stable `id` and a `kind`.
    An id once given is never changed. Returns how many were given."""
    given = 0
    for entry in entries(state, status=None):
        if not str(entry.get(ID_FIELD) or "").strip():
            entry[ID_FIELD] = new_id(state, entry.get("topic"))
            given += 1
        if entry.get(KIND_FIELD) not in KINDS:
            entry[KIND_FIELD] = KIND_SUBJECT
    return given


def kind_of(entry: Mapping[str, Any]) -> str:
    kind = str(entry.get(KIND_FIELD) or "")
    return kind if kind in KINDS else KIND_SUBJECT


def apart_pairs(state: Mapping[str, Any]) -> frozenset[tuple[str, ...]]:
    """BRIEF 798 (5): every pair held apart (`APART_MEMBER`), each sorted, as
    one set. Pure."""
    return frozenset(tuple(sorted(str(x) for x in p))
                     for p in (state.get(APART_MEMBER) or ()) if isinstance(p, (list, tuple)))


def held_apart(state: Mapping[str, Any], a: Mapping[str, Any], b: Mapping[str, Any], *,
               pairs: frozenset[tuple[str, ...]] | None = None) -> bool:
    """TOPIC PAGES (3.5): were these two entries ruled two subjects?
    BRIEF 798 (5): `pairs` is `apart_pairs(state)`, taken once by a caller
    that asks of every pair (`merge_duplicates`): a set lookup, where the scan
    of the whole list once per pair held the loop 1.0 to 3.4 s (00:54:31Z
    and 01:06:33Z 12-05, under `feed_finding`)."""
    pair = tuple(sorted((str(a.get(ID_FIELD) or ""), str(b.get(ID_FIELD) or ""))))
    if not all(pair):
        return False
    return pair in (apart_pairs(state) if pairs is None else pairs)


def parted(state: Mapping[str, Any], text: object, entry: Mapping[str, Any] | None) -> bool:
    """BRIEF 560: is `text` held apart from `entry`? True when an entry held
    apart from it (`held_apart`, the very member `merge_duplicates` reads) is
    the text's own side: the text is its name (the slug of its topic or of
    one of its `names`), or carries every word of it (`subject.words`) and
    more of the text's words than `entry`'s; or no entry holds the other
    side's id and that id is the text's own (`id_slug`), so the text is
    minted as a stranger's would be. Never when the text is `entry`'s own
    name. With no pair it is False, and every lookup answers as 559 left it.
    Reads the row handed in only. Pure."""
    pairs = state.get(APART_MEMBER) if isinstance(state, Mapping) else None
    if not pairs or not isinstance(entry, Mapping):
        return False
    mine = str(entry.get(ID_FIELD) or "")
    others = {str(x) for p in pairs if isinstance(p, (list, tuple))
              and mine in {str(y) for y in p} for x in p} - {mine}
    if not mine or not others:
        return False
    from . import subject

    said = " ".join(str(text or "").split())
    key = slug(said)
    if key and key in {slug(n) for n in _names_of(entry)}:
        return False
    held = {str(o.get(ID_FIELD) or ""): o for o in entries(state, status=None)}
    if id_slug(said) in others and id_slug(said) not in held:
        return True
    words = subject.words(said)
    theirs = len(words & subject.words(entry.get("topic")))
    for ident in others:
        other = held.get(ident)
        if other is None:
            continue
        if key and key in {slug(n) for n in _names_of(other)}:
            return True
        side = subject.words(other.get("topic"))
        if side and side <= words and len(side) > theirs:
            return True
    return False


def _names_of(entry: Mapping[str, Any]) -> list[str]:
    """An entry's topic and the other words it goes by (`names`)."""
    return [str(entry.get("topic") or ""),
            *(str(n) for n in (entry.get(NAMES_FIELD) or ()) if isinstance(n, str))]


def _same(a: str, b: str, lexicon: Any = None) -> bool:
    """One topic or two? The slug, else THE ONE MATCHER (`same_subject`, with
    `lexicon`; None knows no distinctive word and no alias, so a pair it joins
    the night's `merge_duplicates` joins too).

    BRIEF 559: was the slug, else `topics.score` >= `topics.similarity_bar()`
    (words over two letters, no stem, containment 0.6), which made "card
    sleeves" / "card sleeving" two and "tea pot" / "tea pot lid" one (558,
    claim 6)."""
    if slug(a) == slug(b):
        return True
    return bool(same_subject(a, b, lexicon))


def find(state: Mapping[str, Any], topic: str,
         lexicon: Any = None) -> dict[str, Any] | None:
    """The entry this topic belongs to, active or faded, or None. BRIEF 498
    (4): a merged entry answers with the one it was merged into. BRIEF 559:
    belongs is `_same`, the one matcher, with `lexicon`. BRIEF 560: an
    entry the text is held apart from (`parted`) is passed over, so "teapot
    lid" is its own entry, not the "teapot" it was parted from."""
    for entry in entries(state, status=None):
        if _same(str(entry.get("topic") or ""), topic, lexicon):
            target = _merged_target(state, entry)
            #: BRIEF 560: never the side of a held-apart pair it is not.
            if parted(state, topic, entry) or parted(state, topic, target):
                continue
            return target
    return None


def _merged_target(state: Mapping[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """BRIEF 498 (4): the entry `entry` was merged into (followed to the end),
    or `entry` itself."""
    seen: set[int] = set()
    while entry.get(MERGED_INTO_FIELD) and id(entry) not in seen:
        seen.add(id(entry))
        into = slug(str(entry.get(MERGED_INTO_FIELD) or ""))
        nxt = next((e for e in entries(state, status=None)
                    if slug(str(e.get("topic") or "")) == into and e is not entry), None)
        if nxt is None:
            break
        entry = nxt
    return entry


# ------------------------------------------- BRIEF 498 (4): one subject, one entry

#: **BRIEF 498 (4): AN INTEREST IS A SUBJECT, MATCHED BY CONTENT WORDS, AND NOT
#: DOUBLED.** Live 05:18Z 2026-11-16: two VG interests said the same thing,
#: and one interest was a goal's title ("Engage with the unboxed Star Trek MTG
#: starter set", fed from the goal's finding when the goal named no subject).
#: Now (a) a newcomer is matched against the live entries by content words as
#: 479 matches cites (`content_match`: at least `MATCH_MIN_SHARED` of its
#: stemmed content words, and at least `MATCH_BAR` of them, in the entry; his
#: name is not a content word, an acronym like VG is) and feeds the match;
#: (b) what is minted is a SUBJECT (`is_subject`), never a goal's title nor a
#: task (`minted_refusal`); (c) two live entries on one subject are merged on
#: every write (`merge_duplicates`): the weaker is retired INTO the stronger
#: (faded, `merged_into`, its evidence and charge carried over), and no entry
#: is ever deleted.
#:
#: **BRIEF 499: THE MERGE IS GENERAL.** 498 named the live VG pair
#: (`KNOWN_SAME`) because they share only "abbreviation" and "VG". The rule
#: that covers them, and any pair like them, is the content words' own: two
#: entries that share at least `MATCH_MIN_SHARED` content words, one of them an
#: acronym both spell (VG, MTG: a name the subject goes by), are one subject
#: (`named_match`). One shared acronym alone is not ("MTG deck building" and
#: "MTG tournament prices" stay two). No pair is named.
MATCH_BAR = 0.5
MATCH_MIN_SHARED = 2
MERGED_INTO_FIELD = "merged_into"
MERGED_AT_FIELD = "merged_at"
#: BRIEF 504: the words the one matcher joined a merged entry on.
MERGED_ON_FIELD = "merged_on"
MERGED_EVENT = "interests.merged"
REFUSED_GOAL_TITLE = "a goal's title is not an interest"
REFUSED_TASK = "a task is not an interest"
REFUSED_NOT_SUBJECT = "not a subject"
_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,5}\b")
_HIS_NAME_RE = re.compile(r"\bryan(?:'s|s)?\b", re.I)
#: A task opens on what to do; a subject names a thing.
_TASK_RE = re.compile(
    r"^\s*(?:to\s+)?(?:engage|explore|find|identify|learn|look|ask|check|work\s+out|"
    r"figure|research|help|get|make|try|read|watch|recall|tell|discover|determine|"
    r"understand|track|follow|keep|build|start|finish|plan|practi[cs]e|study|"
    r"investigate|confirm|verify|compare|choose|pick|decide|organi[sz]e|sort)\b", re.I)


def content_words(text: object) -> set[str]:
    """BRIEF 498 (4): the stemmed content words a match reads: `_stems` with
    his name left out and acronyms (VG, MTG) kept."""
    words = str(text or "")
    return _stems(_HIS_NAME_RE.sub(" ", words)) | acronyms(words)


def content_match(newcomer: object, entry: object) -> bool:
    """BRIEF 498 (4): 479's cite match: at least `MATCH_MIN_SHARED` of the
    newcomer's content words, and at least `MATCH_BAR` of them, are the
    entry's. Pure."""
    have = content_words(newcomer)
    if len(have) < MATCH_MIN_SHARED:
        return False
    shared = have & content_words(entry)
    return len(shared) >= MATCH_MIN_SHARED and len(shared) / len(have) >= MATCH_BAR


def acronyms(text: object) -> set[str]:
    """BRIEF 499: the acronyms a text spells (VG, MTG), lowered. Pure."""
    return {a.lower() for a in _ACRONYM_RE.findall(str(text or ""))}


def named_match(a: object, b: object) -> bool:
    """BRIEF 499: two texts on one named subject: at least `MATCH_MIN_SHARED`
    shared content words, one of them an acronym both spell. Pure."""
    shared = content_words(a) & content_words(b)
    return len(shared) >= MATCH_MIN_SHARED and bool(shared & acronyms(a) & acronyms(b))


def same_subject(a: object, b: object, lexicon: Any = None) -> Any:
    """BRIEF 498 (4) -> 499 -> 504: do two entries name one subject? THE ONE
    MATCHER (`subject.match`, with the store's `lexicon`: two shared content
    words, or one distinctive for this store, or a merged name the store
    holds). The `subject.Match` (falsy: two subjects), whose words the merge
    writes. Pure."""
    from . import subject

    return subject.match(" ".join(str(a or "").split()), " ".join(str(b or "").split()),
                         lexicon)


def merge_duplicates(state: dict[str, Any], now: float,
                     lexicon: Any = None) -> list[dict[str, Any]]:
    """BRIEF 498 (4): retire the weaker of every two live entries on one
    subject INTO the stronger: the weaker faded in place with `merged_into`,
    its evidence and its (decayed) charge carried onto the stronger. Never
    deletes. Returns `[{merged, into, on, via}]`.

    BRIEF 504: one subject is `same_subject`'s answer with the store's
    `lexicon` (None: this row's own, `subject.lexicon_from`); the words it
    matched on are the weaker's `merged_on` and the record's `on`."""
    from . import subject

    lex = lexicon if lexicon is not None else subject.lexicon_from(None, state)
    done: list[dict[str, Any]] = []
    #: BRIEF 798 (5): read once; a merge never changes which pairs are apart.
    apart = apart_pairs(state)
    while True:
        live = [e for e in entries(state) if not e.get(MERGED_INTO_FIELD)]
        #: TOPIC PAGES: a person and a subject are never one entry (a person
        #: page's id is the person's slug), nor is a pair held `apart`.
        #: BRIEF 735: nor are two people: "John" and "John Smith" share a word
        #: and may be two. People are made one only on a judgement shown the
        #: evidence (`page_same`), never on their names.
        pair, found = next((((a, b), m) for i, a in enumerate(live) for b in live[i + 1:]
                            if kind_of(a) == kind_of(b) != KIND_PERSON
                            and not held_apart(state, a, b, pairs=apart)
                            and (m := same_subject(a.get("topic"), b.get("topic"), lex))),
                           (None, None))
        if pair is None:
            return done
        strong, weak = sorted(pair, key=lambda e: (-abs(decayed_charge(e, now)),
                                                   str(e.get("created") or e.get("last")
                                                       or "")))
        retire_into(strong, weak, now, on=list(found.words))
        done.append({"merged": str(weak.get("topic") or ""),
                     "into": str(strong.get("topic") or ""),
                     "on": list(found.words), "via": found.via})


def retire_into(strong: dict[str, Any], weak: dict[str, Any], now: float, *,
                on: Sequence[str] = ()) -> dict[str, Any]:
    """BRIEF 498 (4), as `merge_duplicates` does it: `weak` retired INTO
    `strong` -- faded in place with `merged_into`, its evidence and its
    (decayed) charge carried onto `strong`. Never deletes. BRIEF 735: the
    judged merge (`page_same`) retires the same way; returns what moved
    (`carried` charge, `added` evidence), which its ledger row keeps so the
    merge can be undone."""
    _commit_decay(strong, now)
    _commit_decay(weak, now)
    carried = as_float(weak.get("charge"))
    strong["charge"] = round(clamp(as_float(strong.get("charge")) + carried,
                                   -CHARGE_MAX, CHARGE_MAX), 6)
    had = [*(strong.get("evidence") or [])]
    merged = [*had]
    merged.extend(r for r in (weak.get("evidence") or []) if r not in merged)
    strong["evidence"] = merged[-EVIDENCE_KEEP:]
    weak["status"] = FADED
    weak["faded_at"] = iso(now)
    weak[MERGED_INTO_FIELD] = str(strong.get("topic") or "")
    weak[MERGED_AT_FIELD] = iso(now)
    weak[MERGED_ON_FIELD] = list(on)
    return {"carried": carried, "added": [r for r in strong["evidence"] if r not in had]}


def _goal_titles(store: StoreLike) -> list[str]:
    try:
        from . import goals

        state = goals.load(store)
    except Exception:  # noqa: BLE001 - no goals row, no titles
        return []
    return [str(g.get("title") or "") for member in ("goals", "archived")
            for g in (state.get(member) or ()) if isinstance(g, Mapping)]


def minted_refusal(topic: object, store: StoreLike | None = None, *,
                   titles: Sequence[str] = ()) -> str:
    """BRIEF 498 (4): why `topic` may not be minted as an interest, or "": a
    goal's title (the store's goals, or `titles`), a task, or anything that is
    not a subject (`is_subject`)."""
    text = " ".join(str(topic or "").split())
    every = [*titles, *(_goal_titles(store) if store is not None else [])]
    if any(slug(text) == slug(t) or (content_match(text, t) and content_match(t, text))
           for t in every if str(t).strip()):
        return REFUSED_GOAL_TITLE
    if _TASK_RE.match(text):
        return REFUSED_TASK
    if not is_subject(text):
        return REFUSED_NOT_SUBJECT
    return ""


# ------------------------------------------------------------------ the decay


def half_life_d(charge: float) -> float:
    """s13: core halves over 56 d, the rest over 4 d."""
    return CORE_HALF_LIFE_D if abs(charge) >= CORE_AT else HALF_LIFE_D


def decayed_charge(entry: Mapping[str, Any], now: float) -> float:
    """The charge as of `now`, decayed FROM THE ENTRY'S OWN `last`.

    The half-life is the one the charge had at `last`, for the whole interval,
    and the sign is preserved (the decay is toward zero). An entry with no
    stamp does not decay: a missing stamp is not evidence of age.
    """
    charge = as_float(entry.get("charge"))
    last = epoch(entry.get("last"))
    if last is None:
        return charge
    return decay(charge, 0.0, half_life_d(charge) * 86400.0, now - last)


def _commit_decay(entry: dict[str, Any], now: float) -> None:
    entry["charge"] = round(decayed_charge(entry, now), 6)
    entry["last"] = iso(now)


def decay_entries(state: dict[str, Any], now: float) -> dict[str, int]:
    """Decay every active entry to `now`, then fade what fell under the bar.

    Faded IN PLACE: `status: faded`, the entry kept with its evidence. Brief
    450: "never deleted".
    """
    counts = {"faded": 0}
    for entry in entries(state):
        _commit_decay(entry, now)
        if abs(as_float(entry.get("charge"))) < FADE_UNDER:
            entry["status"] = FADED
            entry["faded_at"] = iso(now)
            counts["faded"] += 1
    return counts


# ------------------------------------------------------------- the one writer

ADDED = "added"
REINFORCED = "reinforced"
REVIVED = "revived"
SEEN = "seen"
META_REFUSED = "meta_refused"
REFUSED = "refused"


def touch(state: dict[str, Any], topic: object, *, source: str, ref: object,
          now: float, ident: str = "", kind: str = "") -> str:
    """One piece of evidence for one topic. The ONE way a charge rises.

    Returns `added`, `reinforced`, `revived`, `seen` (this ref is already on
    the entry: nothing added), `meta_refused` (a third self-referential entry)
    or `refused` (no topic, no ref, or a source that is not one of the four).

    BRIEF 590: no count cuts the row (`CAP` is gone; `META_CAP` below is
    486's competition, not a cut of the row).

    TOPIC PAGES: with `ident` the entry is found BY ITS ID and by nothing
    else (a person's page is named by the person's slug, never by a fuzzy
    match on the name), and a new entry takes that id and `kind`.
    """
    topic = truncate(" ".join(str(topic or "").split()), TOPIC_CHARS)
    ref = str(ref or "").strip()
    if not topic or not ref or source not in INCREMENTS:
        return REFUSED
    if ident:
        entry = by_id(state, ident)
        entry = _merged_target(state, entry) if entry is not None else None
    else:
        entry = find(state, topic)
    if entry is not None and entry.get(FORGOTTEN_FIELD) or entry is not None \
            and entry.get(HELD_FIELD):
        #: TOPIC PAGES (3.5): a forgotten person's entry is not revived by a
        #: later touch; only lifting the tombstone clears the mark.
        #: BRIEF 922: nor is an entry held back as a candidate.
        return REFUSED
    if entry is not None and ref in (entry.get("evidence") or ()):
        return SEEN
    meta = is_meta(topic)
    reviving = entry is not None and str(entry.get("status") or ACTIVE) == FADED
    if (entry is None or reviving) and (meta or bool((entry or {}).get("meta"))):
        metas = [e for e in entries(state) if e.get("meta")]
        if len(metas) >= META_CAP:
            #: BRIEF 486: the newcomer competes with the weakest meta entry.
            mine = abs(decayed_charge(entry, now)) if entry is not None else 0.0
            newcomer = mine + INCREMENTS[source]
            weakest = min(metas, key=lambda e: (abs(decayed_charge(e, now)),
                                                epoch(e.get("last")) or 0.0))
            if newcomer <= abs(decayed_charge(weakest, now)):
                return META_REFUSED
            weakest["status"] = FADED
            weakest["faded_at"] = iso(now)
            weakest["evicted"] = True
            weakest[DISPLACED_BY_FIELD] = topic
    if entry is None:
        entry = {"topic": topic, "charge": 0.0, "last": iso(now), "evidence": [],
                 "status": ACTIVE, "meta": meta, "source": source, "created": iso(now),
                 ID_FIELD: ident or new_id(state, topic),
                 KIND_FIELD: kind if kind in KINDS else KIND_SUBJECT}
        state[ITEMS_MEMBER] = [*(state.get(ITEMS_MEMBER) or []), entry]
        result = ADDED
    else:
        _commit_decay(entry, now)
        result = REVIVED if reviving else REINFORCED
        entry["status"] = ACTIVE
        entry.pop("faded_at", None)
        entry.pop("evicted", None)
    entry["charge"] = round(clamp(as_float(entry.get("charge")) + INCREMENTS[source],
                                  -CHARGE_MAX, CHARGE_MAX), 6)
    entry["last"] = iso(now)
    entry[RISEN_AT_FIELD] = iso(now)
    entry["evidence"] = [*(entry.get("evidence") or []), ref][-EVIDENCE_KEEP:]
    return result


def subject_entry(state: Mapping[str, Any], text: object,
                  lexicon: Any = None) -> dict[str, Any] | None:
    """BRIEF 495 (2): the entry (active or faded) whose subject `text` is
    about: the same topic (`find`), else the strongest entry whose topic
    `text` is on by the one matcher's turn mode (`subject.turn_on`: the
    merge's own rule, or every word of the shorter is in the longer). None
    when no entry is its subject. PURE.

    BRIEF 559: both tests are the one matcher's. The second was "at least
    `THEME_CARRIED` of the entry's `_stems` carried" (words over two letters,
    half of them), which filed "tea pot lid" on "tea pot" and "Common Land
    card" on "Tribble card"."""
    from . import subject

    words = " ".join(str(text or "").split())
    if not words:
        return None
    same = find(state, words, lexicon)
    if same is not None:
        return same
    best: dict[str, Any] | None = None
    for entry in entries(state, status=None):
        if entry.get(MERGED_INTO_FIELD):
            continue
        if not subject.turn_on(words, entry.get("topic"), lexicon=lexicon):
            continue
        if parted(state, words, entry):  # BRIEF 560: not the side it was parted from
            continue
        key = (str(entry.get("status") or ACTIVE) == ACTIVE, abs(as_float(entry.get("charge"))))
        if best is None or key > (str(best.get("status") or ACTIVE) == ACTIVE,
                                  abs(as_float(best.get("charge")))):
            best = entry
    return best


@one_writer
def feed(store: StoreLike, subject: object, *, ref: object, now: float,
         about: object = "", goal: str = "", ident: str = "", kind: str = "") -> dict[str, Any]:
    """BRIEF 495 (2): a finding raises the charge of the interest its subject
    belongs to, or mints a weak one (`INCREMENTS[SOURCE_FINDING]`) when none
    does. `subject` is the goal's subject (its own, or the interest it
    cites); `about` (its title) is read when the subject names no entry. The
    one writer is still `touch`. One
    `interests.fed` row. Never raises.

    BRIEF 498 (4): the entries are matched by content words too
    (`subject_entry`), and a topic no entry holds is minted only when it is
    a subject, not a goal's title nor a task (`minted_refusal`): else the row
    says `refused` and why.

    BRIEF 734 (2): with `ident` (a person's page slug) the entry is that one,
    by id, and one minted takes the id and `kind`."""
    topic = truncate(" ".join(str(subject or "").split()), TOPIC_CHARS)
    try:
        state = load(store)
        from . import subject

        lex = subject.lexicon(store, interests_state=state)
        held = by_id(state, ident) if ident else None
        entry = (_merged_target(state, held) if held is not None
                 else None if ident else subject_entry(state, topic, lex) if topic else None)
        if entry is None and str(about or "").strip():
            entry = subject_entry(state, about, lex)
        if entry is not None:
            topic = str(entry.get("topic") or topic)
        if not topic:
            return {"result": REFUSED, "topic": ""}
        #: BRIEF 734 (4): a person's name is no goal title (`pages.mint_refusal`).
        person = kind == KIND_PERSON
        why = "" if entry is not None else minted_refusal(
            topic, None if person else store,
            titles=[str(about or "")] if goal and not person else ())
        if why:
            #: BRIEF 498 (4): nothing to feed, and this is no subject to mint.
            out = {"result": REFUSED, "topic": topic, "why": why}
            append_ledger(store, LEDGER_SOURCE, {"event": FED_EVENT,
                                                 "at": round(float(now), 3), "ts": iso(now),
                                                 "goal": str(goal or ""),
                                                 "ref": str(ref or ""), **out},
                          writer=WRITER)
            return out
        result = touch(state, topic, source=SOURCE_FINDING, ref=ref, now=now,
                       ident=ident, kind=kind)
        save(store, state, now=now)
        fed = (by_id(state, ident) if ident else None) or find(state, topic, lex) or {}
        out = {"result": result, "topic": str(fed.get("topic") or topic),
               "charge": round(as_float(fed.get("charge")), 4)}
        append_ledger(store, LEDGER_SOURCE, {"event": FED_EVENT, "at": round(float(now), 3),
                                             "ts": iso(now), "goal": str(goal or ""),
                                             "ref": str(ref or ""), **out}, writer=WRITER)
        return out
    except RowMoved:  # BRIEF 551: `one_writer` runs it again from its read
        return {"result": REFUSED, "topic": topic}
    except Exception:  # noqa: BLE001 - feeding an interest never costs the finding
        log.warning("interests: the finding did not feed an interest", exc_info=True)
        return {"result": REFUSED, "topic": topic}


@one_writer
def mint_own(store: StoreLike, topic: object, *, finding: str, source: str, ground: str,
             ref: object, now: float) -> dict[str, Any]:
    """BRIEF 928 (b): something an exploring pass read and wants more of. A
    topic no entry holds is minted (`touch`, `SOURCE_EXPLORE`) with origin
    `own` and its first finding and source; an entry already held (from his
    talk, a goal) is reinforced and keeps its own origin. A topic that is no
    subject is refused (`minted_refusal`). One `interests.own` row. Never
    raises."""
    topic = truncate(" ".join(str(topic or "").split()), TOPIC_CHARS)
    try:
        state = load(store)
        held = find(state, topic) if topic else None
        why = "" if held is not None else minted_refusal(topic, store)
        if not topic or why:
            out = {"result": REFUSED, "topic": topic, "why": why or "no topic"}
        else:
            result = touch(state, topic, source=SOURCE_EXPLORE, ref=ref, now=now)
            entry = find(state, topic) or {}
            if result == ADDED:
                entry[ORIGIN_FIELD] = ORIGIN_OWN
            if entry.get(ORIGIN_FIELD) == ORIGIN_OWN and not entry.get(FIRST_FINDING_FIELD):
                entry[FIRST_FINDING_FIELD] = {
                    "text": truncate(" ".join(str(finding or "").split()), FINDING_CHARS),
                    "source": str(source or "")[:300], "ground": str(ground or ""),
                    "at": iso(now)}
            save(store, state, now=now)
            out = {"result": result, "topic": str(entry.get("topic") or topic),
                   "origin": str(entry.get(ORIGIN_FIELD) or ""),
                   "charge": round(as_float(entry.get("charge")), 4)}
        append_ledger(store, LEDGER_SOURCE, {"event": OWN_EVENT, "at": round(float(now), 3),
                                             "ts": iso(now), "ref": str(ref or ""), **out},
                      writer=WRITER)
        return out
    except RowMoved:  # BRIEF 551: `one_writer` runs it again from its read
        return {"result": REFUSED, "topic": topic}
    except Exception:  # noqa: BLE001 - minting never costs the pass
        log.warning("interests: the own interest was not minted", exc_info=True)
        return {"result": REFUSED, "topic": topic}


# ------------------------------------------------------------- the readers


def top(state: Mapping[str, Any], n: int | None = SELF_TOP) -> list[dict[str, Any]]:
    """The top `n` active entries by charge (None: every one), positive only:
    a dislike is not an interest to name or to read about. BRIEF 590: the
    view every reader takes; the row itself is cut by no count."""
    liked = sorted((e for e in entries(state) if as_float(e.get("charge")) > 0),
                   key=lambda e: -as_float(e.get("charge")))
    return liked if n is None else liked[:max(0, n)]


def render_line(state: Mapping[str, Any]) -> str:
    """Brief 450 (5): `Interests: a, b, c`, the top three by charge; "" when
    there is none."""
    names = [str(e.get("topic") or "").strip() for e in top(state)]
    names = [n for n in names if n]
    return LINE_PREFIX + ", ".join(names) if names else ""


def top_interest(store: StoreLike | None) -> str:
    """Brief 450 (4): the highest-charge interest WITH EVIDENCE, as relief's
    READ subject. "" when there is none or the row cannot be read. Never
    raises."""
    if store is None:
        return ""
    try:
        for entry in top(load(store), None):
            if entry.get("evidence") and str(entry.get("topic") or "").strip():
                return str(entry["topic"]).strip()
    except Exception:  # noqa: BLE001 - a read never costs the deliberation
        log.warning("interests: the top interest could not be read", exc_info=True)
    return ""


#: BRIEF 450 (6): the keys `/health.mind.interests` carries
#: (`brain.row_keys.HEALTH_MIND_INTERESTS_KEYS`, held equal by test).
HEALTH_KEYS: tuple[str, ...] = ("active", "faded", "meta", "top", "last_pass")


def health(store: StoreLike | None) -> dict[str, Any]:
    """`/health.mind.interests`: the counts, the top three and the last pass's
    date. A row that cannot be read reads as `None` counts, never as zero."""
    out: dict[str, Any] = dict.fromkeys(HEALTH_KEYS)
    if store is None:
        return out
    try:
        state = load(store)
    except Exception:  # noqa: BLE001 - a health read never costs /health
        log.warning("interests: the row could not be read for /health", exc_info=True)
        return out
    live = entries(state)
    last = state.get("last_pass") if isinstance(state.get("last_pass"), Mapping) else {}
    out.update(active=len(live), faded=len(entries(state, status=FADED)),
               meta=sum(1 for e in live if e.get("meta")),
               top=[str(e.get("topic") or "") for e in top(state)],
               last_pass=last.get("date") if last else None)
    return out


# -------------------------------------------------------- the four sources


def _in_window(at: float | None, since: float, now: float) -> bool:
    return at is not None and since < at <= now


def topic_evidence(store: StoreLike, *, since: float, now: float,
                   tz: str = DEFAULT_TZ) -> list[tuple[str, str]]:
    """`(topic, ref)` for each topic worked on `TOPIC_NIGHTS` or more local
    days whose latest work is inside the window.

    The ref is `<curiosity key>@<day>`, so a topic still being worked adds
    once per further night and a re-run of one night adds nothing.
    """
    from . import residents, topics

    out: list[tuple[str, str]] = []
    for key, row in residents.read_curiosities(store):
        if row.get(topics.MERGED_INTO_FIELD):
            continue
        stamps = [epoch(p.get("ts")) for p in (row.get(topics.WORK_FIELD) or ())
                  if isinstance(p, Mapping)]
        stamps = [s for s in stamps if s is not None and s <= now]
        days = {local_date(s, tz) for s in stamps}
        question = str(row.get("question") or row.get("text") or "").strip()
        if len(days) < TOPIC_NIGHTS or not question:
            continue
        latest = max(stamps)
        if _in_window(latest, since, now):
            out.append((question, f"{key}@{local_date(latest, tz)}"))
    return out


def curiosity_evidence(store: StoreLike, *, since: float, now: float
                       ) -> list[tuple[str, str]]:
    """`(topic, ref)` for each curiosity resolved via search or look WITH a
    source inside the window. The ref is the row's key.

    BRIEF 449 DEPENDENCY, READ DEFENSIVELY: `resolve_via` and
    `resolved_source` are written by `curiosity.resolve` (brief 440's fields);
    449 is what makes search and look resolutions carry them. A row without
    either field is no evidence, so before 449 lands this source is silent
    rather than wrong.
    """
    from . import residents

    out: list[tuple[str, str]] = []
    #: BRIEF 648: the resolved rows, not the whole ledger.
    for key, row in residents.read_resolved_curiosities(store):
        if str(row.get("status") or "") != "resolved":
            continue
        via = str(row.get("resolve_via") or "").strip().lower()
        source = str(row.get("resolved_source") or row.get("source") or "").strip()
        question = str(row.get("question") or row.get("text") or "").strip()
        if via not in SOURCED_ROUTES or not source or not question:
            continue
        if _in_window(epoch(row.get("resolved_at")), since, now):
            out.append((question, key))
    return out


def music_evidence(store: StoreLike, *, since: float, now: float
                   ) -> list[tuple[str, str]]:
    """`(topic, ref)` for each piece of music the robot itself chose inside
    the window: a `mind.relief` row whose choice is music, that named what to
    play and was not declined. The ref is `ledger:<id>`.
    """
    try:
        rows = store.query("ledger", where={"source": RELIEF_SOURCE},
                           order="id desc", limit=MUSIC_SCAN)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("interests: the relief rows could not be read", exc_info=True)
        return []
    out: list[tuple[str, str]] = []
    for row in reversed(list(rows)):
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("event") != RELIEF_EVENT:
            continue
        if payload.get("choice") != MUSIC_CHOICE or payload.get("declined"):
            continue
        content = payload.get("content")
        query = str(content.get("query") or "").strip() if isinstance(content, Mapping) else ""
        if not query or not _in_window(epoch(row.get("ts")), since, now):
            continue
        out.append((query, f"ledger:{row.get('id')}"))
    return out


def live_session(env: Mapping[str, str] | None = None) -> str:
    """The robot's live conversation, read from the brain's own env name."""
    import os

    source = os.environ if env is None else env
    return str(source.get(SESSION_ENV) or "").strip() or DEFAULT_SESSION


def _stems(text: object) -> set[str]:
    from . import curiosity, residents

    return {residents.stem(w) for w in curiosity.keywords(str(text or ""))}


def his_turns(store: StoreLike, day: _date, *, tz: str = DEFAULT_TZ,
              session_id: str = "",
              sources: Sequence[str] = HIS_SOURCES) -> list[dict[str, Any]]:
    """HIS turns of the robot-day `day` (`daynotes.note_day_bounds`), oldest
    first: role user, `source IN HIS_SOURCES`, the live session only.

    TOPIC PAGES: `sources` widens the read for the one caller that files
    overheard rows too (`pages.collect_matched`, which marks them `heard`);
    the default is his and nothing else."""
    from . import daynotes

    start, end = daynotes.note_day_bounds(day, tz)
    session = session_id or live_session()
    try:
        rows = store.query("turns", where={"role": "user", "session_id": session},
                           order="id desc", limit=TURN_SCAN)
    except Exception:  # noqa: BLE001 - a read never costs the pass
        log.warning("interests: his turns could not be read", exc_info=True)
        return []
    out = []
    for row in rows:
        #: BRIEF 687: a line he talked past is not his words (the merge's
        #: joined row carries them); the widened `sources` keep that rule.
        if _common.is_superseded(row) or str(row.get("source") or "") not in sources:
            continue
        if str(row.get("session_id") or session) != session:
            continue
        at = epoch(row.get("ts"))
        if at is None or not start <= at < end or not str(row.get("text") or "").strip():
            continue
        out.append(dict(row))
    out.reverse()
    return out


def carried_by(theme: str, turns: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """The newest of HIS turns that carries this theme, or None.

    Carried: at least `THEME_CARRIED` of the theme's content words (stemmed,
    `residents.stem`) appear in the turns of the day taken together, and the
    turn returned is the newest holding one of them -- the evidence ref.
    """
    wanted = _stems(theme)
    if not wanted:
        return None
    said: set[str] = set()
    newest: Mapping[str, Any] | None = None
    for row in turns:
        words = _stems(row.get("text"))
        if words & wanted:
            newest = row
        said |= words
    if newest is None or len(said & wanted) / len(wanted) < THEME_CARRIED:
        return None
    return newest


def best_carrier(theme: str, turns: Sequence[Mapping[str, Any]]
                 ) -> Mapping[str, Any] | None:
    """BRIEF 479 (2): the ONE turn of his that best carries `theme`, or None.

    The day must carry it first (`carried_by`, the same measure); the turn
    returned is then the one holding the most of its content words, the newest
    on a tie -- a citation names the turn the words came from, not merely the
    last one that shared a word.
    """
    if carried_by(theme, turns) is None:
        return None
    wanted = _stems(theme)
    best: Mapping[str, Any] | None = None
    most = 0
    for row in turns:
        held = len(_stems(row.get("text")) & wanted)
        if held and held >= most:
            best, most = row, held
    return best


def theme_evidence(state: dict[str, Any], themes: Sequence[object], day: str,
                   turns: Sequence[Mapping[str, Any]] = ()) -> list[tuple[str, str]]:
    """Record under `day` each of tonight's themes HIS turns carried; return
    `(topic, ref)` for EACH ONE carried (BRIEF 478: one day is enough; the
    interest is weak and `touch` strengthens it each day it returns).

    The digest names the day's themes over the whole day (the robot's inner
    life and a bench included); a theme counts for `day` ONLY when `turns`
    -- his own, `his_turns` -- carry it (`carried_by`). The memory is on this
    row (`themes`: slug -> `{topic, days[]}`), because the digest row holds
    one day. The ref is `turn:<id>`, the newest of his turns that carried it,
    so a re-run of one night is `seen` by `touch` and adds nothing twice.
    """
    memory = {str(k): dict(v) for k, v in (state.get("themes") or {}).items()
              if isinstance(v, Mapping)}
    try:
        floor = _date.fromisoformat(day).toordinal() - THEME_WINDOW_D
    except ValueError:
        return []

    def _recent(d: object) -> bool:
        try:
            return _date.fromisoformat(str(d)).toordinal() > floor
        except ValueError:
            return False

    out: list[tuple[str, str]] = []
    for raw in themes:
        theme = truncate(" ".join(str(raw or "").split()), TOPIC_CHARS)
        key = slug(theme)
        turn = carried_by(theme, turns) if key else None
        if turn is None:
            continue
        #: BRIEF 560: a slot on the side of a held-apart pair the theme is
        #: not does not take it.
        match = next((k for k, v in memory.items()
                      if k == key or (_same(str(v.get("topic") or ""), theme)
                                      and not parted(state, theme,
                                                     find(state, str(v.get("topic") or ""))))),
                     key)
        slot = memory.setdefault(match, {"topic": theme, "days": []})
        days = sorted({str(d) for d in (slot.get("days") or []) if _recent(d)} | {day})
        slot["days"] = days
        #: BRIEF 478: NO COUNT OF DAYS AS A BAR. The pre-478 test was `fresh
        #: and len(days) >= THEME_DAYS` (3), so a re-run of a recorded day
        #: and any subject on its first or second day added nothing.
        out.append((str(slot.get("topic") or theme), f"turn:{turn.get('id')}"))
    for slot in memory.values():
        slot["days"] = [d for d in (slot.get("days") or []) if _recent(d)]
    kept = sorted(((k, v) for k, v in memory.items() if v.get("days")),
                  key=lambda kv: kv[1]["days"][-1])[-THEMES_KEEP:]
    state["themes"] = dict(kept)
    return out


# ---------------------------------------------------------- the nightly pass


def is_subject(phrase: object) -> bool:
    """BRIEF 471 (2): is this a SUBJECT -- a short noun phrase for a thing in
    the world -- and not a sentence, nor the robot's own workings?

    At most `SUBJECT_WORDS` words, no sentence end, and nothing `_WORKINGS_RE`
    or `is_meta` reads as the robot, its memory, its search or its perception.
    """
    text = " ".join(str(phrase or "").split())
    if not text or len(text.split()) > SUBJECT_WORDS or text.endswith((".", "!", "?")):
        return False
    return not is_workings(text)


def is_workings(text: object) -> bool:
    """Is this about the robot itself, its memory, its search, its tools or its
    perception (`is_meta` or `_WORKINGS_RE`)? BRIEF 479 reads it for goals too."""
    words = str(text or "")
    return bool(is_meta(words) or _WORKINGS_RE.search(words))


def subject_evidence(state: dict[str, Any], subjects: Sequence[object], day: str,
                     turns: Sequence[Mapping[str, Any]] = ()) -> list[tuple[str, str]]:
    """BRIEF 471 (2): the theme source, read from the digest's `subjects`.

    Only a phrase `is_subject` passes goes on to `theme_evidence`, whose
    carried-by-his-turns test is unchanged (BRIEF 478: one day is enough); the
    digest's sentence `themes` are no longer read here (they stay for mood and
    goals, which they already feed).
    """
    return theme_evidence(state, [s for s in subjects if is_subject(s)], day, turns)


def run_clock() -> float:
    """The run's own clock. One seam, so a test can say what time the night ran."""
    return time.time()


def _gap_of(digest: Any, read_gaps: Sequence[str]) -> str:
    """BRIEF 471 (3): what this pass could not read, "" on a whole night.

    The pool's dependency gaps (`Digest.gaps`: becoming failed, timed out or
    never ran) and the pass's own failed reads, so a night that could not see
    its sources never reads as a quiet one.
    """
    parts = [f"{k}: {v}" for k, v in sorted(dict(getattr(digest, "gaps", None) or {}).items())]
    return "; ".join([*parts, *read_gaps])


@one_writer
def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """s4.4's `interests` slot, ORDER 44: decay, the four sources, the cap.

    No model call. **BRIEF 471 (1): THE WINDOW IS `(last pass, the run's own
    clock]`.** It was `(last pass, the target day's noon]`, so the evening of
    the robot-day being closed (462 B: an `inner_life.resolved` at 07:01Z)
    fell after it and counted only a night late. Now the pass reads the whole
    robot-day up to the moment it runs, and the next night starts where this
    one ended: no row counted twice, none skipped. A first pass reads from the
    robot-day's start (or a day back, whichever is earlier). The clock is
    never earlier than the target day's noon, the anchor every other faculty
    reads.
    """
    from . import daynotes
    from .becoming import Digest, ref_epoch

    day = target_date.isoformat()
    now = max(run_clock() if now is None else float(now), ref_epoch(target_date, tz=tz))
    state = load(store)
    last = state.get("last_pass") if isinstance(state.get("last_pass"), Mapping) else {}
    since = epoch(last.get("at"))
    if since is None or since > now:
        since = min(daynotes.note_day_bounds(target_date, tz)[0], now - FIRST_WINDOW_S)

    counts: dict[str, int] = {ADDED: 0, REINFORCED: 0, REVIVED: 0, SEEN: 0,
                              META_REFUSED: 0, REFUSED: 0}
    counts.update(decay_entries(state, now))

    read_gaps: list[str] = []
    subjects: Sequence[object] = ()
    try:
        made = Digest.of(store, digest, target_date)
        subjects = list(made.subjects or ())
        if made.empty:
            read_gaps.append(f"no digest for {day}")
    except Exception as exc:  # noqa: BLE001 - a night with no digest still decays
        log.warning("interests: the digest's subjects could not be read", exc_info=True)
        read_gaps.append(f"digest unreadable: {type(exc).__name__}")
    by_source: dict[str, list[tuple[str, str]]] = {
        SOURCE_TOPIC: topic_evidence(store, since=since, now=now, tz=tz),
        SOURCE_CURIOSITY: curiosity_evidence(store, since=since, now=now),
        SOURCE_MUSIC: music_evidence(store, since=since, now=now),
        SOURCE_THEME: subject_evidence(state, subjects, day,
                                       his_turns(store, target_date, tz=tz)),
    }
    for source, found in by_source.items():
        for topic, ref in found:
            counts[touch(state, topic, source=source, ref=ref, now=now)] += 1
    #: BRIEF 590: nothing is evicted by count; the key stays (0) so the
    #: `interests.pass` series reads on across the change.
    counts["evicted"] = 0

    found_counts = {f"from_{s}": len(f) for s, f in by_source.items()}
    gap = _gap_of(digest, read_gaps)
    state["last_pass"] = {"at": iso(now), "date": day, "since": iso(since), "gap": gap,
                          **counts, **found_counts}
    save(store, state, now=now)
    out = {"ok": True, "date": day, "gap": gap, **counts, **found_counts,
           "active": len(entries(state)),
           "faded_total": len(entries(state, status=FADED))}
    try:
        append_ledger(store, LEDGER_SOURCE, {"event": PASS_EVENT, "at": now,
                                             "ts": iso(now), "since": iso(since), **out},
                      writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the pass
        log.warning("interests: the pass row was not written", exc_info=True)
    return out


def register_faculties() -> None:
    """s4.4's `interests` slot: the reserved ORDER 44, before `goals` at 46
    ("interests before goals (goals reads A2)").

    `deps=("becoming",)` because the theme source reads the digest. Tier A's
    default priority is kept and never used: the pass makes no model call.
    """
    from .faculties import ORDER
    from .nightly import Faculty, register

    register(Faculty(name="interests", run=nightly, deps=("becoming",),
                     timeout_s=TIMEOUT_S, order=ORDER["interests"]))


# ------------------------------------------------- BRIEF 752: the interest producer

#: Design 3.3 row D, section 7 row D: A TOP INTEREST OR A STRONG TASTE WITH
#: EVIDENCE IN THE LAST SEVEN DAYS yields one agenda item, code only, its
#: grounds the entry's own evidence refs, told as something it has been into.
#: One with no evidence this week yields nothing. Priced by design 3.4
#: (`BASE x interest x fresh x new x grounded x link`), its BASE the console's
#: `price.base.interest` (`prices.BASE`). Told once per piece of evidence: the
#: act marks it told (`reach.TOLD_ONCE`), and a newer piece of evidence lets it
#: be told again.
ORIGIN = "interest"
KEY_PREFIX = "interest."
TASTE_PREFIX = "taste."
#: The row the told marks live on, apart from the nightly pass's own row.
TOLD_STATE = "mind.interests.told"
#: "evidence in the last seven days".
EVIDENCE_WINDOW_S = 7 * 86400.0
#: "a top interest": one the Self line names (`SELF_TOP`).
PRODUCER_TOP = SELF_TOP
#: "a strong taste": an opinion of its own (`subject` reachy) whose taste
#: (`spent.opinion_taste`) is at least this; `becoming`'s promotion bar.
STRONG_TASTE = 0.5
TASTE_SUBJECT = "reachy"
#: Design 3.4: `fresh`'s half-life for `interest` is 2 days, from the newest
#: evidence; the item's shelf is the evidence window that is left.
FRESH_H_S = 2 * 86400.0
#: How many of the entry's refs (newest first) are its grounds.
GROUND_REFS = 3
NOTE_CHARS = 300
_TURN_REF_RE = re.compile(r"^(?:turn:|t)(\d+)$")


def _taste_entries(store: StoreLike, *, now: float, bar: float = STRONG_TASTE
                   ) -> list[dict[str, Any]]:
    """The strong tastes of its own with evidence this week, as entries
    `{id, topic, charge, at, evidence, kind: taste, summary}`. BRIEF 967:
    `bar` is what MINTS (`STRONG_TASTE`); the note's resolver passes 0, so a
    taste that still stands keeps its note, and a retired one (not `active`)
    or one turned to a dislike does not."""
    from .spent import opinion_taste

    row = read_state(store, "mind.opinions") or {}
    out = []
    for key, o in (row.get("opinions") or {}).items():
        if not isinstance(o, Mapping) or str(o.get("status") or "active") != ACTIVE:
            continue
        if str(o.get("subject") or "") != TASTE_SUBJECT:
            continue
        taste = opinion_taste(o)
        refs = [str(e) for e in (o.get("evidence") or ()) if e is not None and str(e)]
        at = epoch(f"{o.get('last_seen')}T12:00:00Z") if o.get("last_seen") else None
        if taste < bar or taste <= 0.0 or not refs or at is None:
            continue
        #: `last_seen` is a day: its noon, never later than now.
        at = min(at, now)
        out.append({"id": f"{TASTE_PREFIX}{id_slug(key)}", "kind": "taste",
                    "topic": str(o.get("target") or key), "charge": taste, "at": at,
                    "evidence": refs, "summary": str(o.get("summary") or "")})
    return out


def _entry_view(e: Mapping[str, Any]) -> dict[str, Any]:
    """One interest entry as the producer's entry `{id, kind, topic, charge,
    at, evidence[, first]}`. Pure."""
    refs = [str(r) for r in (e.get("evidence") or ()) if str(r or "").strip()]
    first = e.get(FIRST_FINDING_FIELD)
    own = e.get(ORIGIN_FIELD) == ORIGIN_OWN and isinstance(first, Mapping)
    return {"id": str(e.get(ID_FIELD) or id_slug(e.get("topic"))),
            "kind": ORIGIN_OWN if own else "interest",
            "topic": str(e.get("topic") or ""),
            "charge": min(1.0, as_float(e.get("charge"))), "at": epoch(e.get(RISEN_AT_FIELD)),
            "evidence": refs, **({"first": dict(first)} if own else {})}


def standing_entries(store: StoreLike) -> list[dict[str, Any]]:
    """BRIEF 967: EVERY INTEREST THAT STILL STANDS, as producer entries: active
    (not faded, so not retired into another by a merge), not forgotten, and
    liked (`top`'s positive charge; a dislike is no interest). What an item's
    note resolves against. `PRODUCER_TOP` and the seven-day window decide what
    MINTS an item (`producer_entries`), never whether a minted item still has
    its note; one retired, refuted or expired does not resolve (decision 393).
    Never raises."""
    try:
        return [v for v in (_entry_view(e) for e in top(load(store), None)
                            if not e.get(FORGOTTEN_FIELD))
                if v["topic"].strip()]
    except Exception:  # noqa: BLE001 - a read never costs the note
        log.warning("interests: the standing interests could not be read", exc_info=True)
        return []


def producer_entries(store: StoreLike, *, now: float, tastes: bool = True
                     ) -> list[dict[str, Any]]:
    """Every top interest and strong taste WITH EVIDENCE IN THE LAST SEVEN DAYS
    (its newest evidence, `risen_at` or the opinion's `last_seen`, inside the
    window). Never raises."""
    out: list[dict[str, Any]] = []
    try:
        state = load(store)
        #: BRIEF 928 (e): an interest of its own choosing with its first
        #: finding is told as its own reading whether or not it is a top one.
        mine = [e for e in top(state, None) if e.get(ORIGIN_FIELD) == ORIGIN_OWN
                and isinstance(e.get(FIRST_FINDING_FIELD), Mapping)]
        listed = top(state, PRODUCER_TOP)
        for e in listed + [e for e in mine if e not in listed]:
            got = _entry_view(e)
            at = got["at"]
            if not got["evidence"] or at is None or not 0 <= now - at <= EVIDENCE_WINDOW_S:
                continue
            out.append(got)
    except Exception:  # noqa: BLE001 - a read never costs the agenda
        log.warning("interests: the producer's interests could not be read", exc_info=True)
    try:
        out += [t for t in (_taste_entries(store, now=now) if tastes else ())
                if 0 <= now - t["at"] <= EVIDENCE_WINDOW_S]
    except Exception:  # noqa: BLE001
        log.warning("interests: the producer's tastes could not be read", exc_info=True)
    return [e for e in out if e["topic"].strip()]


def _told(store: StoreLike) -> dict[str, float]:
    row = read_state(store, TOLD_STATE) or {}
    return {str(k): float(v) for k, v in (row.get("told") or {}).items()
            if isinstance(v, (int, float))}


def note_of(entry: Mapping[str, Any]) -> str:
    """Told as something it has been into, its own first person."""
    topic = str(entry.get("topic") or "").strip()
    if entry.get("kind") == "taste":
        summary = str(entry.get("summary") or "").strip()
        tail = f": {summary}" if summary else ""
        return truncate(f"Something I've been into lately, a taste of my own: {topic}{tail}",
                        NOTE_CHARS)
    if entry.get("kind") == ORIGIN_OWN:
        #: BRIEF 928 (e): its own reading, never dressed as his interest.
        first = entry.get("first") if isinstance(entry.get("first"), Mapping) else {}
        ground = str(first.get("ground") or "").strip()
        found = " ".join(str(first.get("text") or "").split())
        return truncate("Something I found exploring on my own"
                        + (f", reading out from {ground}" if ground else "")
                        + f": {topic}" + (f". What I read: {found}" if found else ""),
                        NOTE_CHARS)
    return truncate(f"Something I've been into lately: {topic}", NOTE_CHARS)


def by_key(store: StoreLike, key: str, *, now: float | None = None) -> dict[str, Any] | None:
    ident = str(key or "").removeprefix(KEY_PREFIX)
    if not ident or not str(key).startswith(KEY_PREFIX):
        return None
    at = time.time() if now is None else now
    #: One row read: a taste's key names the opinions row, an interest's ours
    #: (both held ahead of the tick, `reach.NOTE_ROWS`).
    #: BRIEF 967: AGAINST EVERY ONE THAT STANDS, NOT THE PRODUCER'S POOL. Live
    #: 12-11: 19 of 27 interest items resolved to "" because their entry had
    #: left the top three (or its week) after the item was minted, and each
    #: reached the words call as `NO_WANT_FRAME`.
    if ident.startswith(TASTE_PREFIX):
        pool = _taste_entries(store, now=at, bar=0.0)
    else:
        pool = standing_entries(store)
    return next((e for e in pool if e["id"] == ident), None)


def note(store: StoreLike, key: str) -> str:
    """The item's note (`residents.note_for_key`)."""
    entry = by_key(store, key)
    return note_of(entry) if entry else ""


def ref_ground(store: StoreLike, ref: str, topic: str) -> Any:
    """One evidence ref as a ground, by its standing: his turn told, room
    speech overheard, a goal's finding as `telling` words it, a resolved
    curiosity found (a URL source) or its own thought, anything else (a mull
    run, a worked topic, a music choice) its own thought on the topic."""
    from . import goals, telling

    m = _TURN_REF_RE.match(ref)
    if m:
        return telling.his_turn(store, m.group(1)) or telling.heard_turn(store, m.group(1))
    if ref.startswith(goals.FINDING_KEY_PREFIX):
        found = telling._finding_grounds(store, ref)
        return found[0] if found else None
    key = ref.split("@", 1)[0]
    if key.startswith("curiosity."):
        row = telling._state(store, key) or {}
        question = str(row.get("question") or "").strip()
        source = str(row.get("resolved_source") or "")
        if question:
            return telling.Ground(standing=telling.source_standing(source) if source
                                  else telling.THOUGHT, text=question, source=source,
                                  at=epoch(row.get("resolved_at")), ref=ref)
    return telling.Ground(standing=telling.THOUGHT,
                          text=f"I kept coming back to {topic} in my own thinking", ref=ref)


def grounds(store: StoreLike, key: str) -> list[Any]:
    """BRIEF 752: the entry's own evidence refs, newest first, as grounds
    (`telling.grounds`)."""
    entry = by_key(store, key)
    if not entry:
        return []
    out = []
    first = entry.get("first") if isinstance(entry.get("first"), Mapping) else None
    if first and str(first.get("text") or "").strip():
        #: BRIEF 928 (e): the first finding of an interest it chose, read by it.
        from . import telling

        source = str(first.get("source") or "")
        out.append(telling.Ground(
            standing=telling.source_standing(source) if source else telling.THOUGHT,
            text=str(first["text"]), source=source, at=epoch(first.get("at")),
            ref=f"{KEY_PREFIX}{entry['id']}"))
    for ref in reversed(entry["evidence"]):
        if ref.startswith(f"{SOURCE_EXPLORE}:"):
            continue
        try:
            g = ref_ground(store, ref, entry["topic"])
        except Exception:  # noqa: BLE001 - one unreadable ref is left out
            g = None
        if g is not None and g not in out:
            out.append(g)
        if len(out) >= GROUND_REFS:
            break
    return out


def told(store: StoreLike, key: str, *, now: float) -> bool:
    """The entry behind `key` was spoken: not offered again until newer evidence."""
    from .common import write_state

    ident = str(key or "").removeprefix(KEY_PREFIX)
    if not ident:
        return False
    marks = _told(store)
    marks[ident] = round(float(now), 3)
    return write_state(store, TOLD_STATE, {"told": marks}, writer=WRITER)


def item_for(store: StoreLike, entry: Mapping[str, Any], ctx: Any, *, now: float) -> Any:
    """The agenda item an entry is, priced by design 3.4 at the default BASE
    (the candidate rescales it by `price.base.interest`)."""
    from . import agenda, reach, telling

    about = (str(entry["topic"]),)
    x = max(reach.his_of(ctx, *about), float(entry.get("charge") or 0.0))
    note_text = note_of(entry)
    found = grounds(store, f"{KEY_PREFIX}{entry['id']}")
    standing = "found" if any(g.standing in (telling.TOLD, telling.FOUND) for g in found) \
        else "thought"
    age = max(0.0, now - float(entry["at"]))
    terms = {"base": agenda.VALUE_BY_ORIGIN[ORIGIN], "interest": reach.interest(x),
             "fresh": reach.fresh(age, FRESH_H_S), "new": reach.new_of(ctx, note_text),
             "grounded": reach.GROUNDED.get(standing, 0.5),
             "link": reach.link_of(ctx, *about)}
    value = 1.0
    for t in terms.values():
        value *= t
    return agenda.Item(
        subject=f"{entry['id']} {entry['topic']}", origin=ORIGIN,
        best_moment=agenda.MOMENT_ANY, value_asked=max(round(value, 4), 0.01),
        shelf_life_s=max(60.0, EVIDENCE_WINDOW_S - age),
        why=truncate(f"a {entry.get('kind')} of its own with evidence this week; "
                     f"{reach.terms_words({k: round(v, 4) for k, v in terms.items()})}", 240),
        store_key=f"{KEY_PREFIX}{entry['id']}")


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[Any]:
    """BRIEF 752: the agenda writer. One item per top interest or strong taste
    with evidence this week that was not told since that evidence. Code only.
    Never raises."""
    from . import reach

    del tz
    live = producer_entries(store, now=now)
    marks = _told(store)
    live = [e for e in live if marks.get(e["id"], -1.0) < float(e["at"])]
    if not live:
        return []
    ctx = reach.context(store, now=now)
    out = []
    for e in live:
        try:
            out.append(item_for(store, e, ctx, now=now))
        except Exception:  # noqa: BLE001 - one entry never costs the others
            log.warning("interests: entry %s made no item", e.get("id"), exc_info=True)
    return out


__all__ = [
    "APART_MEMBER", "FORGOTTEN_FIELD", "HELD_FIELD", "ID_FIELD", "KINDS", "KIND_FIELD",
    "KIND_PERSON", "KIND_SUBJECT",
    "NAMES_FIELD", "SOURCE_FILED", "apart_pairs", "assign_ids", "by_id", "held_apart", "id_slug",
    "parted",
    "kind_of", "new_id",
    "ACTIVE", "ADDED", "CORE_AT", "CORE_HALF_LIFE_D", "FADED", "FADE_UNDER",
    "HALF_LIFE_D", "HEALTH_KEYS", "HIS_SOURCES", "INCREMENTS", "ITEMS_MEMBER",
    "LINE_PREFIX", "META_CAP", "DISPLACED_BY_FIELD", "META_REFUSED", "PASS_EVENT", "REINFORCED",
    "FED_EVENT", "RISEN_AT_FIELD", "SOURCE_FINDING", "feed", "subject_entry",
    "RELIEF_EVENT", "REVIVED", "SEEN", "SELF_TOP", "SOURCED_ROUTES", "SOURCE_CURIOSITY",
    "SOURCE_MUSIC", "SOURCE_THEME", "SOURCE_TOPIC", "STATE",
    "TOPIC_NIGHTS", "best_carrier", "carried_by", "curiosity_evidence", "decay_entries",
    "decayed_charge", "empty_state", "entries", "find", "half_life_d",
    "health", "his_turns", "is_meta", "live_session", "load", "music_evidence",
    "is_subject", "is_workings", "nightly", "register_faculties", "render_line",
    "retire_into", "run_clock", "save",
    "subject_evidence", "theme_evidence", "top",
    "top_interest", "topic_evidence", "touch",
    "EVIDENCE_WINDOW_S", "KEY_PREFIX", "ORIGIN", "STRONG_TASTE", "TOLD_STATE", "agenda_items",
    "by_key", "grounds", "item_for", "note", "note_of", "producer_entries", "ref_ground",
    "told",
    "FIRST_FINDING_FIELD", "ORIGIN_FIELD", "ORIGIN_OWN", "OWN_EVENT", "SOURCE_EXPLORE",
    "mint_own",
]
