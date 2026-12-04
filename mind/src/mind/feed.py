"""BRIEF 730 (2): FEED. What came up in the news feeds reaches the agenda.

Design `docs/research/what-it-brings-up-design-2026-12-01.md` 3.3, row `feed`,
and planning's rulings on 730 (12-02, three rounds, Ryan's word). His words on
news (answer 2): "Anything from the feeds, or that it's looked up itself".

THE ROWS. Each fetch appends one `feed_item` ledger row per NEW title (source
`integration`): the title's hash, the title, its source, topic, link and when
it was first seen; a title already seen writes nothing (`record_fetch`). They
give a story its link and its source.

THE STORIES ARE THE SUMMARISER'S (round 3 (1)). Every fetch is followed by the
briefing's summarise step (`brain.integrations.briefing.summarize_handler`),
which picks about five stories from the fetch's headlines, judged by what HE
would most want to hear, and writes a short paragraph about each; when a story
is chosen for a reason the headline does not show, it says in a clause why it
is for him. A feed item is made ONLY from a story the summariser chose, and no
model call is made here. A summarise run stores, in `state.briefing.summary`
(overwritten by each run): `at`, `for_date`, `text` (the whole reply), `stories`
(the paragraphs after "## Highlights", in the order written), `text_chars`,
`sha`, `items`, `sources`, `fetched_at`; its ledger row (`integration`,
`briefing_summarize`) holds the counts and the `sha`, never the text.

THE RANK (FEED rulings, round 5 (1)): news is offered as what it is, a story
from his feeds, every story at the feed floor (0.3: every feed is one of his),
in the summariser's own order, one standing at a time. Nothing judges a story
for him: no relating clause (a sentence of the paragraph that speaks of him is
not part of the story, `news_text`) and no nearness to a turn of his.
`value = BASE x HIS_FEED_FLOOR`, and x `GIVEN_W` for a story the briefing he was given
already carried (round 3 (5): it weighs little).

THE NOTE (round 3 (3)): the summariser's sentence or two for that story, with
its source and day; the article is read before it is due when a link exists.
The frame says he has not heard it, and the line names where it read it and
what happened, first (`brain.social.l4.NEWS_FRAME`, `l4.news_line`).

THE STORY ROWS (FEED rulings (1)). The summary row is overwritten by each
run, so each run's stories are kept as they are taken: one `feed_story` ledger
row per story (source `integration`): its paragraph, its order, the run's time
and `sha`, and the nearest feed row's title, source and
link (`record_stories`). The producer stands on the last day's rows
(`STORY_DAY_S`, `day_stories`), and a week's read is a read of these rows.

ONE STORY STANDS (round 1 (b)): the highest-valued unread story of the newest
summary is the one feed item on the agenda; a better one replaces it.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import agenda, cooling
from . import subject as subj
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    epoch,
    iso,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.feed")

ORIGIN = "feed"
WRITER = "mind.feed"
STATE = "mind.feed"
KEY_PREFIX = "feed."
GROUND_PREFIX = "feed:"
LEDGER_SOURCE = "integration"
EVENT = "feed_item"
#: FEED rulings (1): one row per story of a summarise run, kept as it lands.
STORY_EVENT = "feed_story"
#: The producer stands on the last day's story rows.
STORY_DAY_S = 86400.0
HASH_CHARS = 16
SEEN_KEEP_S = 14 * 86400.0
#: Design 3.4: off the list 36 h after first seen ("stale").
SHELF_S = 36 * 3600.0
#: Design 3.4's BASE for `feed`.
BASE = 8.0
#: Every feed is one of HIS feeds: the interest of a story with no relation.
HIS_FEED_FLOOR = 0.3
#: A story the briefing he was given already carried weighs little.
GIVEN_W = 0.3
#: The summary the stories come from (`brain.integrations.briefing.SUMMARY_KEY`).
SUMMARY_KEY = "briefing.summary"
HIGHLIGHTS = "## Highlights"
#: The same subject in meaning: 716's bar.
MEANING_BAR = subj.MEANING_BAR
#: FEED rulings, round 6 (2): a story whose TITLE is this near the title of one
#: already told or standing is the same story under a second title, and weighs
#: as little as one the briefing he was given carried (`GIVEN_W`; a weight,
#: never a veto). 716's same-subject bar, measured on the two live fetches'
#: real titles (bge-small, `embed_text`; bench/730/lines.md, round 6): the two
#: Warren Buffett titles 0.7843; other same-event pairs 0.7965 to 0.9321; the
#: nearest pairs of different events 0.7855 ("5 things to do in and around
#: Victoria" / "7 places to get the perfect Christmas tree"), 0.7579, 0.7437,
#: 0.7401. The bar sits between the Buffett pair and the next different pair
#: below it; the one different pair above it costs a weight, not a telling.
SAME_STORY_BAR = MEANING_BAR
#: A story's headline is the feed row nearest its paragraph at least this near.
HEADLINE_BAR = 0.6
#: The one agenda slot's subject: one feed item at a time.
SLOT_SUBJECT = "feed story"
TITLE_CHARS = 300
LEDE_CHARS = 300
NOTE_CHARS = 420
STORY_CHARS = 360
LEDE_MIN_WORDS = 8
SCAN = 400
KEPT = 40
#: The fewest words a story is, before a clause of him is cut from it.
NEWS_MIN_WORDS = 4
#: A sentence that speaks to him or of him: not part of the story.
_OF_HIM_RE = re.compile(r"\b(?:you|your|yours|yourself|ryan)\b", re.I)

def title_hash(title: Any) -> str:
    text = " ".join(str(title or "").lower().split())
    return hashlib.sha1(text.encode()).hexdigest()[:HASH_CHARS]


def empty_state() -> dict[str, Any]:
    return {"seen": {}, "cursor": None, "entries": [], "fetch": [], "standing": None,
            "told": {}}


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE) or {}
    return {"seen": dict(row.get("seen") or {}), "cursor": row.get("cursor"),
            "entries": [dict(e) for e in row.get("entries") or () if isinstance(e, Mapping)],
            "fetch": [str(h) for h in row.get("fetch") or ()],
            "standing": row.get("standing"),
            #: The summarise run (its `sha`) the current stories came from.
            "summary": row.get("summary"),
            #: BRIEF 766 (10): each story told, by its hash: kept apart from
            #: the entries' cap (`KEPT`), so a story rebuilt from its row is
            #: rebuilt told.
            "told": {str(h): float(at) for h, at in (row.get("told") or {}).items()
                     if isinstance(at, (int, float)) and not isinstance(at, bool)}}


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


#: BRIEF 763 (6): ONE LOCK over each load-change-save of `mind.feed` in this
#: process (the fetch's seen titles, a story told, the summary taken, an
#: article read), so one never saves a stale copy over another's change. The
#: fetch's ledger appends are made OUTSIDE it; only its merge of `seen` is in.
LOCK = threading.Lock()


# ------------------------------------------------------------------ the rows


def record_fetch(store: StoreLike, items: Iterable[Mapping[str, Any]], *,
                 now: float) -> list[int]:
    """One `feed_item` ledger row per NEW title of a fetch; none for a title
    seen in `SEEN_KEEP_S`. Returns the rows' ids. Never raises."""
    try:
        seen = {h: float(at) for h, at in load(store)["seen"].items()
                if isinstance(at, (int, float)) and now - float(at) < SEEN_KEEP_S}
        out: list[int] = []
        added: dict[str, float] = {}
        for it in items or ():
            if not isinstance(it, Mapping) or str(it.get("kind") or "") == "weather":
                continue
            title = " ".join(str(it.get("title") or "").split())
            if not title:
                continue
            h = title_hash(title)
            if h in seen:
                continue
            seen[h] = added[h] = float(now)
            row = append_ledger(store, LEDGER_SOURCE, {
                "event": EVENT, "hash": h, "title": title[:TITLE_CHARS],
                "source": str(it.get("source") or ""), "topic": str(it.get("topic") or ""),
                "link": str(it.get("link") or ""), "first_seen": iso(now)}, writer=WRITER)
            if row is not None:
                out.append(int(row))
        #: BRIEF 763 (6): the row as it is NOW, its `seen` merged with this
        #: fetch's; every other field (a story told meanwhile) is kept.
        with LOCK:
            state = load(store)
            merged = {h: float(at) for h, at in state["seen"].items()
                      if isinstance(at, (int, float)) and now - float(at) < SEEN_KEEP_S}
            merged.update(added)
            state["seen"] = merged
            save(store, state)
        return out
    except Exception:  # noqa: BLE001 - the fetch is worth more than the rows
        log.warning("feed: the fetch's rows were not written", exc_info=True)
        return []


def new_rows(store: StoreLike, cursor: Any, *, now: float) -> list[dict[str, Any]]:
    """The `feed_item` rows after `cursor` (inside the shelf on a first read)."""
    import json

    if cursor is None:
        #: BRIEF 763 (4): the NEWEST `SCAN` of the shelf (the summary is about
        #: the latest fetch), handed back oldest first.
        rows = list(reversed(store.read_sql(  # type: ignore[attr-defined]
            "SELECT id, ts, json FROM ledger WHERE source = ? AND "
            "json_extract(json, '$.event') = ? AND ts >= ? ORDER BY id DESC LIMIT ?",
            (LEDGER_SOURCE, EVENT, iso(now - SHELF_S), SCAN))))
    else:
        rows = store.read_sql(  # type: ignore[attr-defined]
            "SELECT id, ts, json FROM ledger WHERE source = ? AND "
            "json_extract(json, '$.event') = ? AND id > ? ORDER BY id LIMIT ?",
            (LEDGER_SOURCE, EVENT, int(cursor), SCAN))
    out = []
    for r in rows:
        d = dict(r)
        body = d["json"]
        payload = json.loads(body) if isinstance(body, str) else dict(body)
        payload["ledger_id"] = int(d["id"])
        out.append(payload)
    return out


# ----------------------------------------------------------------- the meaning


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


# ------------------------------------------------------------- the meaning


def embed_text(row: Mapping[str, Any]) -> str:
    """What a feed row is embedded as: its headline and its topic."""
    title = " ".join(str(row.get("title") or "").split())
    topic = str(row.get("topic") or "").strip()
    return f"{title} ({topic})" if topic else title


def carried(vector: Sequence[float] | None,
            given: Sequence[Sequence[float]] = ()) -> bool:
    """Did the briefing he was given carry this story (by meaning)? Pure."""
    return bool(vector) and any(cosine(vector, g) >= MEANING_BAR for g in given)


def retold(title_vector: Sequence[float] | None,
           told: Sequence[Sequence[float]] = ()) -> float:
    """FEED rulings, round 6 (2): THE SAME STORY UNDER A SECOND TITLE. The
    nearest cosine of this story's title to the title of a story already told
    or standing, when it is at `SAME_STORY_BAR`, else 0.0. Pure."""
    if not title_vector:
        return 0.0
    best = max((cosine(title_vector, t) for t in told if t), default=0.0)
    return best if best >= SAME_STORY_BAR else 0.0


# ------------------------------------------------------------- the stories


_SPLIT = re.compile(r"(?<=[.!?])\s+")


def summary(store: StoreLike) -> dict[str, Any]:
    """The newest summarise run's row (`state.briefing.summary`), or {}."""
    try:
        row = (store.get("state", SUMMARY_KEY) or {}).get("json") or {}
    except Exception:  # noqa: BLE001
        return {}
    return dict(row) if isinstance(row, Mapping) else {}


def stories_of(row: Mapping[str, Any]) -> list[str]:
    """The run's stories, in the order written: its `stories`, else the
    paragraphs after "## Highlights" in its `text`. Pure."""
    got = [" ".join(str(s).split()) for s in row.get("stories") or () if str(s).strip()]
    if got:
        return got
    _head, sep, tail = str(row.get("text") or "").partition(HIGHLIGHTS)
    return [" ".join(b.split()) for b in (tail if sep else "").split("\n\n") if b.strip()]


def news_text(paragraph: str) -> str:
    """The story as news: the paragraph without any sentence that speaks to
    him or of him (round 5 (1): no relating clause). Pure."""
    kept: list[str] = []
    for sentence in _SPLIT.split(" ".join(str(paragraph or "").split())):
        m = _OF_HIM_RE.search(sentence)
        if not sentence or m is None:
            if sentence:
                kept.append(sentence)
            continue
        #: "..., a topic relevant to your work": the story before the clause.
        cut = sentence.rfind(",", 0, m.start())
        head = sentence[:cut].rstrip(" ,;:—-") if cut > 0 else ""
        if len(head.split()) >= NEWS_MIN_WORDS:
            kept.append(head + ".")
    return " ".join(kept)


def story_hash(row: Mapping[str, Any], i: int, paragraph: str) -> str:
    text = f"{row.get('sha') or row.get('at')}:{i}:{paragraph}"
    return hashlib.sha1(text.encode()).hexdigest()[:HASH_CHARS]


def record_stories(store: StoreLike, entries: Sequence[Mapping[str, Any]], *,
                   run_at: float, sha: str) -> list[int]:
    """One `feed_story` ledger row per story of a summarise run. Returns the
    rows' ids. Never raises."""
    out: list[int] = []
    for e in entries:
        try:
            row = append_ledger(store, LEDGER_SOURCE, {
                "event": STORY_EVENT, "hash": str(e.get("hash") or ""),
                "paragraph": str(e.get("text") or ""), "order": int(e.get("order") or 0),
                "run_at": iso(run_at), "sha": sha, "for_date": str(e.get("for_date") or ""),
                "title": str(e.get("title") or ""), "source": str(e.get("source") or ""),
                "link": str(e.get("link") or "")}, writer=WRITER)
            if row is not None:
                out.append(int(row))
        except Exception:  # noqa: BLE001 - the story still stands in the state
            log.warning("feed: a story row was not written", exc_info=True)
    return out


def day_stories(store: StoreLike, *, now: float,
                span_s: float = STORY_DAY_S) -> list[dict[str, Any]]:
    """The `feed_story` rows of the last `span_s`, oldest first. Never raises."""
    return _day_rows(store, now=now, span_s=span_s) or []


def _day_rows(store: StoreLike, *, now: float,
              span_s: float = STORY_DAY_S) -> list[dict[str, Any]] | None:
    """`day_stories`, or None when the rows could not be read (BRIEF 766
    (10): a failed read is not an empty day). Never raises."""
    import json

    try:
        rows = store.read_sql(  # type: ignore[attr-defined]
            "SELECT id, ts, json FROM ledger WHERE source = ? AND "
            "json_extract(json, '$.event') = ? AND ts >= ? ORDER BY id LIMIT ?",
            (LEDGER_SOURCE, STORY_EVENT, iso(now - span_s), SCAN))
    except Exception:  # noqa: BLE001
        log.warning("feed: the story rows could not be read", exc_info=True)
        return None
    out = []
    for r in rows:
        d = dict(r)
        body = d["json"]
        payload = json.loads(body) if isinstance(body, str) else dict(body)
        payload["ledger_id"] = int(d["id"])
        out.append(payload)
    return out


def entry_of_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """A story row as a current story, when the state has lost its entry: its
    value is the feed floor's. Pure."""
    interest = HIS_FEED_FLOOR
    link = str(row.get("link") or "")
    return {"hash": str(row.get("hash") or ""),
            "text": news_text(str(row.get("paragraph") or "")),
            "order": int(row.get("order") or 0),
            "title": str(row.get("title") or ""), "source": str(row.get("source") or ""),
            "link": link, "first_seen": epoch(row.get("run_at")),
            "for_date": str(row.get("for_date") or ""), "interest": interest,
            "given": False, "value": round(BASE * interest, 4),
            "read": None if link else {"ok": False, "lede": "", "why": "no link"},
            "told_at": None}


def told_titles(state: Mapping[str, Any]) -> list[str]:
    """The title hashes (feed rows) of the stories told or standing. Pure."""
    return [str(e.get("title_hash")) for e in state.get("entries") or ()
            if e.get("title_hash") and (e.get("told_at")
                                        or e.get("hash") == state.get("standing"))]


def take_summary(store: StoreLike, *, now: float,
                 vectors: Mapping[str, Sequence[float]] | None = None,
                 headlines: Sequence[tuple[Mapping[str, Any], Sequence[float]]] = (),
                 given: Sequence[Sequence[float]] = (),
                 told: Sequence[Sequence[float]] = ()) -> dict[str, Any]:
    """The newest summary's stories as the current stories (once per run, by
    its `sha`): each its paragraph, its order, whether it relates to him, its
    headline's source and link (the feed row nearest it in meaning), its
    value; then the story that stands chosen. `vectors` are the paragraphs'
    (by index as text), `headlines` the fetch's feed rows with theirs, `told`
    the titles' vectors of the stories told or standing. Saves.
    Never raises."""
    with LOCK:
        return _take_summary(store, now=now, vectors=vectors, headlines=headlines,
                             given=given, told=told)


def _take_summary(store: StoreLike, *, now: float,
                  vectors: Mapping[str, Sequence[float]] | None,
                  headlines: Sequence[tuple[Mapping[str, Any], Sequence[float]]],
                  given: Sequence[Sequence[float]],
                  told: Sequence[Sequence[float]]) -> dict[str, Any]:
    state = load(store)
    try:
        row = summary(store)
        sha = str(row.get("sha") or row.get("at") or "")
        paragraphs = stories_of(row)
        if not paragraphs or not sha or state.get("summary") == sha:
            _stand_on_rows(store, state, now=now)
            save(store, state)
            return state
        at = epoch(row.get("at")) or now
        vectors = vectors or {}
        fresh: list[dict[str, Any]] = []
        for i, para in enumerate(paragraphs):
            if not news_text(para):
                #: A paragraph that is only of him is no story.
                continue
            vec = vectors.get(str(i))
            h = story_hash(row, i, para)
            near = max(((cosine(vec, v), r, v) for r, v in headlines),
                       default=(0.0, None, None),
                       key=lambda x: x[0]) if vec else (0.0, None, None)
            head = near[1] if near[0] >= HEADLINE_BAR else None
            #: Round 6 (2): the same story under a second title weighs as
            #: little as one the briefing he was given carried.
            same = retold(near[2] if head is not None else None, told)
            given_hit = carried(vec, given) or bool(same)
            #: Round 5 (1): every story at the feed floor; nothing judges it.
            interest = HIS_FEED_FLOOR
            value = BASE * interest * (GIVEN_W if given_hit else 1.0)
            state["entries"].append({
                "hash": h, "text": truncate(news_text(para), STORY_CHARS), "order": i,
                "title": str((head or {}).get("title") or ""),
                "source": str((head or {}).get("source") or ""),
                "link": str((head or {}).get("link") or ""),
                "headline_cos": round(near[0], 4),
                "title_hash": str((head or {}).get("hash") or ""), "retold_cos": round(same, 4),
                "first_seen": at, "for_date": str(row.get("for_date") or ""),
                "interest": interest, "given": given_hit, "value": round(value, 4),
                "read": None if (head or {}).get("link") else {"ok": False, "lede": "",
                                                               "why": "no link"},
                "told_at": None})
            fresh.append(state["entries"][-1])
        state["summary"] = sha
        record_stories(store, fresh, run_at=at, sha=sha)
        _stand_on_rows(store, state, now=now)
    except Exception:  # noqa: BLE001
        log.warning("feed: the summary's stories could not be taken", exc_info=True)
    save(store, state)
    return state


def _stand_on_rows(store: StoreLike, state: dict[str, Any], *, now: float) -> None:
    """The current stories are the last day's story rows (`day_stories`),
    each its entry in the state (made from the row when the state has lost
    it); then the story that stands chosen, and the rest let go. BRIEF 766
    (10): a story told is told whatever its entry (`state["told"]`), and a
    failed read of the rows lets nothing go."""
    told_map = state.setdefault("told", {})
    for h in [h for h, at in told_map.items() if now - float(at) > STORY_DAY_S + SHELF_S]:
        del told_map[h]
    for e in state.get("entries") or ():
        if not e.get("told_at") and e.get("hash") in told_map:
            e["told_at"] = told_map[e["hash"]]
    rows = _day_rows(store, now=now)
    if rows is None:
        choose(state, now=now)
        return
    by = {e.get("hash"): e for e in state.get("entries") or ()}
    fetch: list[str] = []
    for row in rows:
        h = str(row.get("hash") or "")
        if not h or h in fetch:
            continue
        if h not in by:
            by[h] = entry_of_row(row)
            if h in told_map:
                by[h]["told_at"] = told_map[h]
            state["entries"].append(by[h])
        fetch.append(h)
    state["fetch"] = fetch
    choose(state, now=now)
    keep = set(fetch) | {state.get("standing")}
    state["entries"] = [e for e in state["entries"] if e.get("hash") in keep][-KEPT:]


def valid(entry: Mapping[str, Any] | None, *, now: float) -> bool:
    """Unread (untold) and not stale. One the briefing he was given carried
    stays, and weighs little (`GIVEN_W`)."""
    return (isinstance(entry, Mapping) and not entry.get("told_at")
            and now - float(entry.get("first_seen") or now) < SHELF_S)


def choose(state: dict[str, Any], *, now: float) -> str | None:
    """The story that stands: the standing one while it is valid and no story
    of the day's is worth more; else the day's best (its value, then the
    newest run, then the summariser's own order)."""
    by = {e.get("hash"): e for e in state.get("entries") or ()}
    current = by.get(state.get("standing"))
    if not valid(current, now=now):
        current = None
    best = max((by[h] for h in state.get("fetch") or () if h in by and valid(by[h], now=now)),
               key=lambda e: (float(e.get("value") or 0.0), float(e.get("first_seen") or 0.0),
                              -int(e.get("order") or 0)),
               default=None)
    pick = current
    if best is not None and (current is None
                             or float(best["value"]) > float(current.get("value") or 0.0)):
        pick = best
    state["standing"] = pick.get("hash") if pick else None
    return state["standing"]


def standing(state: Mapping[str, Any], *, now: float) -> dict[str, Any] | None:
    h = state.get("standing")
    entry = next((e for e in state.get("entries") or () if e.get("hash") == h), None)
    return dict(entry) if valid(entry, now=now) else None


# ------------------------------------------------------------------- the read


_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def lede(text: str, title: str) -> str:
    """The article's first sentence on the headline's subject, or "". Pure."""
    about = subj.words(title)
    for line in str(text or "").split("\n"):
        for sentence in _SENTENCE.split(" ".join(line.split())):
            s = sentence.strip()
            if len(s.split()) < LEDE_MIN_WORDS or s[-1:] not in ".!?":
                continue
            if about & subj.words(s):
                return truncate(s, LEDE_CHARS)
    return ""


def to_read(state: Mapping[str, Any], *, now: float) -> list[dict[str, Any]]:
    """The story that stands, when its article is not read yet."""
    entry = standing(state, now=now)
    return [entry] if entry is not None and entry.get("read") is None else []


def note_read(store: StoreLike, h: str, page: Mapping[str, Any], *, now: float) -> bool:
    """Keep what the article read gave: its lede, or why it was not read."""
    with LOCK:
        return _note_read(store, h, page, now=now)


def _note_read(store: StoreLike, h: str, page: Mapping[str, Any], *, now: float) -> bool:
    state = load(store)
    for e in state["entries"]:
        if e.get("hash") != h:
            continue
        if page.get("aborted"):
            return False
        ok = bool(page.get("ok"))
        e["read"] = {"at": round(float(now), 3), "ok": ok,
                     "lede": lede(str(page.get("text") or ""), str(e.get("title"))) if ok else "",
                     "why": "" if ok else truncate(str(page.get("error") or ""), 160)}
        return save(store, state)
    return False


# ------------------------------------------------------------------- the item


def given_stories(store: StoreLike) -> list[str]:
    """The stories of the morning briefing he was given: the summary's
    stories when his briefing task was read to him after it. Never raises."""
    from . import intentions

    try:
        summary = (store.get("state", "briefing.summary") or {}).get("json") or {}
        tasks = (read_state(store, intentions.STATE) or {}).get("intentions") or ()
        task = next((t for t in tasks if isinstance(t, Mapping)
                     and t.get("id") == intentions.BRIEFING_TASK_ID), None)
        at = epoch(summary.get("at"))
        if not task or task.get("done_by") != intentions.BY_READ:
            return []
        if at is None or float(task.get("done_ts") or 0.0) < at:
            return []
        text = str(summary.get("text") or "")
        head, sep, tail = text.partition("## Highlights")
        return [b.strip() for b in (tail if sep else "").split("\n\n") if b.strip()]
    except Exception:  # noqa: BLE001
        return []


def by_key(store: StoreLike, key: str) -> dict[str, Any] | None:
    h = str(key or "").removeprefix(KEY_PREFIX)
    if not h or not str(key).startswith(KEY_PREFIX):
        return None
    return next((e for e in load(store)["entries"] if e.get("hash") == h), None)


def _host(link: str, source: str) -> str:
    from .telling import source_label

    return source_label(link or source) if (link or source) else "the news summary"


def note_of(entry: Mapping[str, Any]) -> str:
    """The summariser's sentence or two for the story, with its source and day
    (round 3 (3))."""
    from .telling import day_words

    host = _host(str(entry.get("link") or ""), str(entry.get("source") or ""))
    day = day_words(entry.get("first_seen"))
    where = ", ".join(x for x in (host, day) if x)
    return truncate(f"News ({where}): {entry.get('text') or ''}", NOTE_CHARS)


def note(store: StoreLike, key: str, *, now: float | None = None) -> str:
    """The note of the story that stands, from its one row; "" for any other."""
    import time

    state = load(store)
    entry = standing(state, now=time.time() if now is None else now)
    if not entry or f"{KEY_PREFIX}{entry.get('hash')}" != str(key):
        return ""
    return note_of(entry)


def grounds(store: StoreLike, key: str) -> list[Any]:
    """The summariser's paragraph as read (its source and day), the article's
    lede when it was read."""
    from .telling import FOUND, Ground

    entry = by_key(store, key)
    if not entry:
        return []
    source = str(entry.get("link") or entry.get("source") or "the news summary")
    out = [Ground(standing=FOUND, text=str(entry.get("text") or ""),
                  at=entry.get("first_seen"), source=source,
                  ref=f"{GROUND_PREFIX}{entry.get('hash')}")]
    lede_text = str((entry.get("read") or {}).get("lede") or "")
    if lede_text:
        out.append(Ground(standing=FOUND, text=lede_text, at=entry.get("first_seen"),
                          source=source))
    return out


def told(store: StoreLike, key: str, *, now: float) -> bool:
    with LOCK:
        return _told(store, key, now=now)


def _told(store: StoreLike, key: str, *, now: float) -> bool:
    state = load(store)
    h = str(key or "").removeprefix(KEY_PREFIX)
    hit = False
    for e in state["entries"]:
        if e.get("hash") == h and not e.get("told_at"):
            e["told_at"] = round(float(now), 3)
            state["told"][h] = e["told_at"]
            hit = True
    if hit:
        choose(state, now=now)
    return hit and save(store, state)


def item_for(entry: Mapping[str, Any], *, now: float, slot_created: float | None = None
             ) -> agenda.Item:
    """THE ONE SLOT: the story that stands, as one agenda item whose ident is
    the same for every story (`SLOT_SUBJECT`), so a better story REPLACES it
    on the agenda; its shelf ends with the story's own; its cooling key is the
    story's own (`topic_key`), so a story he passes on cools that story."""
    left = SHELF_S - (now - float(entry.get("first_seen") or now))
    held = max(0.0, now - float(slot_created)) if slot_created else 0.0
    touched = "simply from his feed"
    return agenda.Item(
        subject=SLOT_SUBJECT, origin=ORIGIN, best_moment=agenda.MOMENT_ANY,
        value_asked=max(float(entry.get("value") or 0.0), 0.01),
        shelf_life_s=max(60.0, held + left),
        why=truncate(f"the story that stands, {touched}; base {BASE:g} x interest "
                     f"{entry.get('interest')}", 240),
        store_key=f"{KEY_PREFIX}{entry['hash']}",
        topic_key=cooling.topic_key(str(entry.get("title") or entry.get("text") or "")))


def slot_ident() -> str:
    """The one slot's agenda id (`agenda.Item.ident` of an untargeted item
    whose subject is `SLOT_SUBJECT`), the same for every story."""
    from .common import slug

    return f"{ORIGIN}:-:{slug(SLOT_SUBJECT)[:agenda.SUBJECT_CHARS]}"


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """The agenda writer: the one story that stands, once its article was read
    (or could not be). The scoring and the reading are the preparation's
    (`brain.mind_loop.feed.prep`), before the collect."""
    del tz
    entry = standing(load(store), now=now)
    if entry is None or entry.get("read") is None:
        return []
    created = None
    try:
        ident = slot_ident()
        for r in agenda.load(store, now=now).get("items") or ():
            if r.get("id") == ident:
                created = float(r.get("created_ts") or 0.0) or None
    except Exception:  # noqa: BLE001 - a slot read never costs the item
        created = None
    return [item_for(entry, now=now, slot_created=created)]


__all__ = ["BASE", "EVENT", "STORY_DAY_S", "STORY_EVENT", "day_stories", "entry_of_row",
           "record_stories", "GIVEN_W", "HIS_FEED_FLOOR", "KEY_PREFIX",
           "MEANING_BAR", "ORIGIN", "SAME_STORY_BAR", "SLOT_SUBJECT", "STATE", "SUMMARY_KEY",
           "agenda_items", "retold", "told_titles",
           "by_key", "carried", "choose", "given_stories", "grounds",
           "item_for", "lede", "note", "note_of", "note_read", "news_text", "record_fetch",
           "slot_ident", "standing", "stories_of", "summary", "take_summary", "title_hash",
           "to_read", "told", "valid"]
