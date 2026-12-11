"""The robot's own findings: what it looked up for itself, searchable on request.

BRIEF 566 (personality.md 7.2). What the robot learned by its own research is
written as ledger rows the automatic recall never reads, and it stays that way:
the turn's prelude leaves them out (`recall.LEDGER_SOURCES`, and the turn's
vector leg reads `embeddings`, where no finding is). Only `recall_memory`, the
tool the model calls when it chooses to look, searches them, by FTS and by
vector, and returns them under their own heading (`HEADING`) with the day, so a
finding of its own is never read as something he told it.

WHAT A FINDING IS. Two ledger events, each carrying its words in `finding`:

* `goals.lookup` (source `becoming`, `mind.goals.record_lookup`): a step of a
  goal that looked something up on the web, one row per finding. A row with
  `found: 0` (the lookup reached nothing) carries no `finding` and is no
  finding.
* `curiosity.finding` (source `route`, the inner life's own lane): a sourced
  DETAIL the inner life's research added to an open question
  (`inner_life._detail_curiosity`, `record_curiosity_finding`). The DETAILs
  kept on a question before this brief are written as these rows by the
  nightly backfill (`materialize_curiosity`), once each, at their own stamp.

Nothing else is: the inner life's session turns, its thought rows
(`mind.inner_life`), its moments, its IDEAs and its `inner_life.detailed`
accounting row are thoughts and bookkeeping, not findings, and are not
searched. A goal's enrichment readings (`goals.enrich.read`) and an own-hand
task's reading (513, `mind.intentions`) carry no words on a ledger row and are
not findings here either.

THE INDEXES (migration 0026). `finding_fts` holds the words of every finding
row (rowid = the ledger id), filled by triggers; `finding_vectors` is
`embeddings`' twin, written at the finding's write (`embed_rows`, from the
writer's async caller, off the turn) and, for the rows that have none, by the
nightly backfill (`backfill`, run after the window beside the page vectors,
`scheduler.nightly._finding_vectors`). Neither is read by the turn.

RETRACTED IS NEVER RETURNED. A question retired (`curiosity.retire`'s
`retracted_by`) or archived as retracted or forgotten takes its findings with
it; a goal finding stamped `retracted_by` (or its goal) likewise; and a finding
kept on a page that was forgotten on request is not returned.

A FINDING A PAGE CARRIES IS RETURNED ONCE, BY THE PAGE: when `recall_memory`
answers from a page, the page's own line is the finding and this leg leaves
it out; when it answers a query, the one line names the page that keeps it.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..store.holders import HolderStopped

log = logging.getLogger("brain.context.findings")

WRITER = "brain.context.findings"
FTS = "finding_fts"
VECTORS = "finding_vectors"
#: BRIEF 943 (c1), migration 0037: the STANDING findings' twins of the two,
#: rowid the ledger id, which the search reads (`search`); kept by `settle`.
STANDING_FTS = "standing_finding_fts"
STANDING_VECTORS = "standing_finding_vectors"
#: The two finding events and their sources (migration 0026's condition, held
#: equal by test).
LOOKUP_EVENT = "goals.lookup"
CURIOSITY_EVENT = "curiosity.finding"
FINDING_EVENTS = (LOOKUP_EVENT, CURIOSITY_EVENT)
LOOKUP_SOURCE = "becoming"
CURIOSITY_SOURCE = "route"
FINDING_SOURCES = (LOOKUP_SOURCE, CURIOSITY_SOURCE)
TEXT_FIELD = "finding"

#: The heading the tool's findings sit under, said plainly.
HEADING = ("Things I looked up or worked out myself (my own research, not "
           "something he told me):")

#: Consumers on the gateway's `embed` row.
CONSUMER_WRITE = "findings.write"
CONSUMER_BACKFILL = "findings.backfill"
CONSUMER_QUERY = "recall_memory.findings"
#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
PRIORITY_QUERY = 0
PRIORITY_WRITE = 1
PRIORITY_BACKFILL = 2
#: bge-small is about 3 ms a text in process; these bound a wedged embedder.
EMBED_BATCH = 64
EMBED_DEADLINE_S = 30.0
QUERY_EMBED_DEADLINE_S = 0.15

#: The retraction stamp (`curiosity.retire`'s) and the archive reasons that
#: withdraw a question's findings with it.
RETRACTED_FIELD = "retracted_by"
WITHDRAWN_WHY = frozenset({"retracted", "forgotten"})

_WORD = re.compile(r"[A-Za-z0-9_]+")


@dataclass(frozen=True)
class Finding:
    """One finding found: its ledger row, where it came from, and its line."""

    row_id: int
    event: str
    ref: str
    day: str
    text: str
    about: str = ""
    score: float = 0.0
    legs: tuple[str, ...] = ()
    page: str = ""
    page_id: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def available(store: Any) -> bool:
    """True when the store carries migration 0026's index."""
    return FTS in (getattr(store, "tables", None) or ())


def standing_available(store: Any) -> bool:
    """True when the store carries migration 0037's standing indexes."""
    tables = getattr(store, "tables", None) or ()
    return STANDING_FTS in tables and STANDING_VECTORS in tables


# -------------------------------------------------------------- the writers


def record_curiosity_finding(store: Any, key: str, *, question: str, text: str,
                             source: str, at: float, writer: str) -> int | None:
    """One `curiosity.finding` row: a sourced DETAIL on the question `key`.
    Returns the row's id, or None if it did not land. Never raises."""
    words = " ".join(str(text or "").split())
    if not words:
        return None
    try:
        return int(store.append("ledger", {"source": CURIOSITY_SOURCE, "json": {
            "event": CURIOSITY_EVENT, "key": str(key), "question": str(question or ""),
            TEXT_FIELD: words, "source_url": str(source or ""), "at": float(at)}},
            writer=writer))
    except Exception:  # noqa: BLE001 - the detail is kept on its row either way
        log.warning("findings: the curiosity finding row was not written", exc_info=True)
        return None


def materialize_curiosity(store: Any, *, writer: str = WRITER) -> int:
    """BRIEF 566's backfill, its first half: every DETAIL already kept on a
    question with no `curiosity.finding` row is written as one, at its own
    stamp, once (the pair `(key, ts)` is the identity). Returns how many."""
    from mind import residents

    have = {(str(p.get("key") or ""), round(float(p.get("at") or 0.0), 3))
            for p in _payloads(store.query("ledger", where={
                "source": CURIOSITY_SOURCE, "event": CURIOSITY_EVENT}))}
    wrote = 0
    for key, row in residents.read_curiosities(store):
        for detail in row.get("details") or ():
            if not isinstance(detail, Mapping) or not str(detail.get("text") or "").strip():
                continue
            try:
                ts = round(float(detail.get("ts") or 0.0), 3)
            except (TypeError, ValueError):
                continue
            if (key, ts) in have:
                continue
            if record_curiosity_finding(store, key, question=str(row.get("question") or ""),
                                        text=str(detail.get("text")),
                                        source=str(detail.get("source") or ""), at=ts,
                                        writer=writer) is not None:
                have.add((key, ts))
                wrote += 1
    return wrote


def _payloads(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        payload = row.get("json")
        if isinstance(payload, Mapping):
            out.append({**payload, "_id": int(row["id"]), "_source": row.get("source"),
                        "_ts": row.get("ts")})
    return out


def is_finding(source: Any, payload: Mapping[str, Any]) -> bool:
    """Migration 0026's condition, in Python."""
    return (str(source or "") in FINDING_SOURCES
            and payload.get("event") in FINDING_EVENTS
            and isinstance(payload.get(TEXT_FIELD), str))


def embed_text(payload: Mapping[str, Any]) -> str:
    """What is embedded: the finding's words and what it was looked up for."""
    parts = (payload.get(TEXT_FIELD), payload.get("step"), payload.get("question"))
    return " ".join(" ".join(str(p or "").split()) for p in parts if p).strip()


def missing_vector_ids(store: Any) -> list[int]:
    """The STANDING finding rows with no vector yet, oldest first. BRIEF 943
    (c1): a withdrawn finding is never embedded (the night's work follows
    what stands)."""
    if not available(store):
        return []
    rows = store.query("ledger", where={"source": list(FINDING_SOURCES),
                                        "event": list(FINDING_EVENTS)}, order="id")
    payloads = [p for p in _payloads(rows) if is_finding(p["_source"], p)]
    if not payloads:
        return []
    held = {int(r.get("source_id") or 0) for r in store.query(VECTORS, where={
        "source_table": "ledger"})}
    lacking = [p for p in payloads if p["_id"] not in held]
    if not lacking:
        return []
    alive = _standing_of(store, lacking)
    return [p["_id"] for p in lacking if p["_id"] in alive]


# ------------------------------------------------- the standing indexes (943)


def _standing_of(store: Any, payloads: Sequence[Mapping[str, Any]]) -> set[int]:
    """The ids of `payloads` (finding rows as `_payloads` gives them) that
    STAND by the one rule `search` keeps (`_finding`, and a page forgotten on
    request that keeps it with no live page beside)."""
    if not payloads:
        return set()
    goals_state = _goals(store)
    pages = _page_index(store)
    out: set[int] = set()
    for p in payloads:
        if not is_finding(p.get("_source"), p):
            continue
        found = _finding(store, p, goals_state)
        if found is None:
            continue
        page = pages.get(found.ref)
        if page is not None and not page[2]:
            continue
        out.add(int(p["_id"]))
    return out


def standing(store: Any, ids: Iterable[int]) -> set[int]:
    """BRIEF 943 (c1): which of the finding rows `ids` stand."""
    want = sorted({int(i) for i in ids})
    if not want:
        return set()
    return _standing_of(store, _payloads(store.query("ledger", where={"id": want})))


def _ref_parts(refs: Iterable[str]) -> tuple[set[str], set[str], set[int]]:
    """A finding ref as the goal it is of, the question key, or the ledger id
    (`_finding`'s three spellings)."""
    from mind import goals as mind_goals

    goal_ids, keys, ids = set(), set(), set()
    for ref in refs:
        name = str(ref or "")
        if not name:
            continue
        if "@" in name:
            keys.add(name.rpartition("@")[0])
        elif re.fullmatch(r"l\d+", name):
            ids.add(int(name[1:]))
        else:
            ident = mind_goals.goal_of_key(name)
            if ident:
                goal_ids.add(str(ident).strip())
    return goal_ids, keys, ids


def finding_ids(store: Any, *, goals: Iterable[str] = (), keys: Iterable[str] = (),
                refs: Iterable[str] = ()) -> set[int]:
    """The ledger ids of the findings of the goals `goals`, of the questions
    `keys`, and of the refs `refs`."""
    goal_ids, key_set, out = _ref_parts(refs)
    goal_ids |= {str(g).strip() for g in goals if str(g or "").strip()}
    key_set |= {str(k) for k in keys if k}
    if goal_ids:
        for p in _payloads(store.query("ledger", where={"source": LOOKUP_SOURCE,
                                                        "event": LOOKUP_EVENT})):
            if str(p.get("goal") or "").strip() in goal_ids:
                out.add(int(p["_id"]))
    if key_set:
        for p in _payloads(store.query("ledger", where={"source": CURIOSITY_SOURCE,
                                                        "event": CURIOSITY_EVENT})):
            if str(p.get("key") or "") in key_set:
                out.add(int(p["_id"]))
    return out


def settle(store: Any, *, ids: Iterable[int] = (), goals: Iterable[str] = (),
           keys: Iterable[str] = (), refs: Iterable[str] = (),
           writer: str = WRITER) -> dict[str, int]:
    """BRIEF 943 (c1): the standing indexes made to match the findings named:
    the withdrawn ones taken out, the ones that stand put back where they are
    missing (a page woken). `Store.settle_findings`' body; never on a turn.
    Returns `{"named", "standing", "dropped", "stood"}`."""
    out = {"named": 0, "standing": 0, "dropped": 0, "stood": 0}
    if not standing_available(store):
        return out
    named = {int(i) for i in ids} | finding_ids(store, goals=goals, keys=keys, refs=refs)
    if not named:
        return out
    alive = standing(store, named)
    out["named"], out["standing"] = len(named), len(alive)
    out["dropped"] = int(store.drop_findings(sorted(named - alive)) or 0)
    if alive:
        out["stood"] = int(store.stand_findings(sorted(alive), writer=writer) or 0)
    return out


async def embed_rows(store: Any, gateway: Any, ids: Sequence[int], *,
                     consumer: str = CONSUMER_WRITE, priority: int = PRIORITY_WRITE) -> int:
    """One vector per finding row in `ids` that has none, through the
    gateway's `embed` (the one `recall.embed_turn` and the page vectors call),
    in batches. Every store read and write is off the loop. Returns how many
    were written. Never raises: a vector missed is the backfill's next night."""
    import asyncio

    embed = getattr(gateway, "embed", None)
    if embed is None or not ids or not available(store):
        return 0
    wrote = 0
    try:
        rows = await asyncio.to_thread(_rows_to_embed, store, list(ids))
        from ..scheduler.hold import embed_deferrable

        for start in range(0, len(rows), EMBED_BATCH):
            batch = rows[start:start + EMBED_BATCH]
            #: BRIEF 599 (decision 216): a batch does not start while a reply
            #: is coming or being spoken. BRIEF 600: and one in flight is split
            #: at the hold, the vectors made kept and the rest made after the
            #: reply (`embed_deferrable`): the nightly backfill's 64-text batch
            #: ran 4.8 s at p50 on gx10-1 (`findings.backfill`, n=5 since 11-09).
            vectors = await embed_deferrable(
                gateway, [text for _, text in batch], f"embed:{consumer}",
                deadline_s=EMBED_DEADLINE_S, priority=priority, tags={"consumer": consumer})
            wrote += await asyncio.to_thread(_write_vectors, store, batch, list(vectors))
            #: BRIEF 943 (c1): the vector of a finding that stands joins the
            #: standing index (a withdrawn one's is kept in the record only).
            await asyncio.to_thread(_stand_written, store, [rid for rid, _ in batch])
    except HolderStopped:
        #: BRIEF 938: the job's stop ended the encode at a batch's edge; the
        #: batches written are kept, the rest have no vector and are the
        #: next pass's (`_rows_to_embed` skips the held ones).
        log.info("findings: %d vector(s) written before the stop; the rest are the "
                 "next pass's", wrote)
    except Exception as exc:  # noqa: BLE001 - a vector is garnish on a kept row
        log.warning("findings: vectors not written (%s: %s)", type(exc).__name__, exc)
    return wrote


def _rows_to_embed(store: Any, ids: list[int]) -> list[tuple[int, str]]:
    held = {int(r.get("source_id") or 0) for r in store.query(VECTORS, where={
        "source_table": "ledger", "source_id": ids})}
    out = []
    for p in _payloads(store.query("ledger", where={"id": ids}, order="id")):
        text = embed_text(p)
        if p["_id"] not in held and is_finding(p["_source"], p) and text:
            out.append((p["_id"], text))
    return out


def _write_vectors(store: Any, batch: Sequence[tuple[int, str]],
                   vectors: Sequence[Sequence[float]]) -> int:
    wrote = 0
    for (row_id, text), vector in zip(batch, vectors, strict=False):
        store.append(VECTORS, {"embedding": list(vector), "source_table": "ledger",
                               "source_id": int(row_id), "text": text}, writer=WRITER)
        wrote += 1
    return wrote


def _stand_written(store: Any, ids: Sequence[int]) -> None:
    if not standing_available(store) or not callable(getattr(store, "stand_findings", None)):
        return
    alive = standing(store, ids)
    if alive:
        store.stand_findings(sorted(alive), writer=WRITER)


def newest_curiosity_finding(store: Any) -> int:
    """The newest `curiosity.finding` row's id (0 for none): the mark an
    inner-life pass takes before it applies its lines, so the vectors made
    after it are for the rows that pass wrote."""
    rows = store.query("ledger", where={"source": CURIOSITY_SOURCE,
                                        "event": CURIOSITY_EVENT}, order="id desc", limit=1)
    return int(rows[0]["id"]) if rows else 0


def curiosity_findings_after(store: Any, mark: int) -> list[int]:
    rows = store.query("ledger", where={"source": CURIOSITY_SOURCE, "event": CURIOSITY_EVENT,
                                        "id": {">": int(mark)}}, order="id")
    return [int(r["id"]) for r in rows]


async def backfill(store: Any, gateway: Any, *, now: float) -> dict[str, Any]:
    """THE NIGHTLY LEG (`finding_vectors`, after the window): the questions'
    DETAILs written as finding rows once, then a vector for every finding row
    that has none. Never raises; never on a turn."""
    import asyncio

    del now
    out: dict[str, Any] = {"materialized": 0, "embedded": 0, "missing": 0, "error": None}
    try:
        if not available(store):
            out["error"] = "no finding index (migration 0026)"
            return out
        out["materialized"] = await asyncio.to_thread(materialize_curiosity, store)
        ids = await asyncio.to_thread(missing_vector_ids, store)
        out["missing"] = len(ids)
        if ids and gateway is not None:
            out["embedded"] = await embed_rows(store, gateway, ids,
                                               consumer=CONSUMER_BACKFILL,
                                               priority=PRIORITY_BACKFILL)
    except Exception as exc:  # noqa: BLE001 - never worth the window
        out["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("findings: the backfill did not finish (%s)", exc)
    return out


# ------------------------------------------------------------- the reader


def match_query(query: str) -> str:
    """The query's subject words as an FTS5 OR of quoted prefixes: the words
    that name nothing (`memory._NO_SUBJECT`) are dropped, and each word is its
    stem as a prefix, so "drinking" finds "drinks"."""
    from ..tools.memory import _NO_SUBJECT, _stem

    words = [w.lower() for w in _WORD.findall(str(query or ""))]
    kept = [w for w in words if len(w) > 2 and w not in _NO_SUBJECT and not w.isdigit()]
    stems = list(dict.fromkeys(_stem(w) for w in kept))[:32]
    return " OR ".join(f'"{s}"*' for s in stems)


def search(store: Any, query: str, *, vector: Sequence[float] | None = None,
           k: int = 20, carried: Iterable[str] = ()) -> list[Finding]:
    """The findings for `query`, best first: the FTS leg and the vector leg
    over the findings' own indexes, merged as `recall._merge` merges (a row
    both legs found scores a little higher), then the retracted left out, the
    ones a page keeps named by it (and those in `carried`, which the page
    answering already shows, left out), and one line per finding."""
    from . import recall

    if not available(store) or k <= 0:
        return []
    #: BRIEF 943 (c1, decision 393): the STANDING findings' indexes (0037),
    #: so the k is k standing rows and no withdrawn one is read; the whole
    #: indexes only on a store without them, and the whole vectors while the
    #: standing ones are empty (before the catch-up's first run).
    fts, vectors = FTS, VECTORS
    if standing_available(store):
        fts = STANDING_FTS
        if store.query(STANDING_VECTORS, limit=1):
            vectors = STANDING_VECTORS
    scores: dict[int, tuple[float, tuple[str, ...]]] = {}
    match = match_query(query)
    if match:
        for i, row in enumerate(store.query(fts, where={fts: match}, order="rank", limit=k)):
            scores[int(row["id"])] = (recall.FTS_BASE - i * recall.FTS_STEP, ("fts",))
    if vector is not None:
        for row in store.query(vectors, where={"embedding": list(vector)}, limit=k):
            score = 1.0 - float(row.get("distance") or 0.0)
            if score < recall.MIN_SCORE:
                continue
            rid = int(row.get("source_id") or 0)
            held = scores.get(rid)
            if held is None:
                scores[rid] = (score, ("vec",))
            else:
                scores[rid] = (max(held[0], score) + recall.BOTH_BONUS, (*held[1], "vec"))
    if not scores:
        return []
    payloads = {p["_id"]: p for p in _payloads(store.query("ledger", where={"id": sorted(scores)}))}
    pages = _page_index(store)
    #: BRIEF 943 (d): the turn's search reads the goals' STANDING row; a
    #: retracted finding is already off the side tables it searched (943 c1).
    goals_state = _goals(store, standing=True)
    skip = set(carried)
    seen: set[str] = set()
    out: list[Finding] = []
    for rid, (score, legs) in sorted(scores.items(), key=lambda kv: (-kv[1][0], -kv[0])):
        p = payloads.get(rid)
        if p is None or not is_finding(p["_source"], p):
            continue
        found = _finding(store, p, goals_state)
        if found is None or found.ref in seen or found.ref in skip:
            continue
        page = pages.get(found.ref)
        if page is not None and not page[2]:
            #: Kept on a page forgotten on request: nothing is kept about that.
            continue
        seen.add(found.ref)
        out.append(Finding(**{**found.__dict__, "score": score, "legs": legs,
                              "page": page[1] if page else "",
                              "page_id": page[0] if page else ""}))
    return out


def _goals(store: Any, *, standing: bool = False) -> dict[str, Mapping[str, Any]]:
    """The goals by id: the whole row (open and archived) off the turn, the
    standing row (open goals only) on it."""
    from mind import goals

    try:
        state = goals.load_standing(store) if standing else goals.load(store)
    except Exception:  # noqa: BLE001 - a goal unread is a finding without its goal
        log.warning("findings: the goals row could not be read", exc_info=True)
        return {}
    return {str(g.get("id")): g for g in (*(state.get("goals") or ()),
                                          *(state.get("archived") or ()))
            if isinstance(g, Mapping) and g.get("id")}


def _page_index(store: Any) -> dict[str, tuple[str, str, bool]]:
    """Each finding ref a page keeps: `(page id, page name, live)`. A live page
    wins over a forgotten one that still lists the ref. BRIEF 941: off the
    pages' INDEX rows (`pages.page_index`: a forgotten page's row keeps the
    finding refs it names), never the page rows with their history."""
    from mind import pages as mind_pages

    out: dict[str, tuple[str, str, bool]] = {}
    for row in mind_pages.page_index(store):
        if row.get("merged_into"):
            continue
        live = not row.get("forgotten")
        name = str(row.get("name") or row.get("id") or "")
        for held in row.get("findings") or ():
            ref = str(held or "")
            if ref and (ref not in out or (live and not out[ref][2])):
                out[ref] = (str(row.get("id") or ""), name, live)
    return out


def _day(at: Any) -> str:
    from mind.common import epoch

    from mind import reach_out

    stamp = epoch(at)
    return reach_out.robot_day(stamp) if stamp is not None else ""


def _finding(store: Any, p: Mapping[str, Any],
             goals_state: Mapping[str, Mapping[str, Any]]) -> Finding | None:
    """The finding a row is, or None when it was retracted."""
    from mind import goals

    text = " ".join(str(p.get(TEXT_FIELD) or "").split())
    day = _day(p.get("at") if p.get("at") is not None else p.get("_ts"))
    if p.get("event") == LOOKUP_EVENT:
        goal_id, n = str(p.get("goal") or ""), p.get("n")
        ref = goals.finding_key(goal_id, int(n)) if isinstance(n, int) else f"l{p['_id']}"
        goal = goals_state.get(goal_id) or {}
        if goal.get(RETRACTED_FIELD) is not None:
            return None
        kept = next((f for f in (goal.get(goals.FINDINGS_FIELD) or ())
                     if isinstance(f, Mapping) and f.get("n") == n), None)
        if kept is not None and kept.get(RETRACTED_FIELD) is not None:
            return None
        about = " ".join(str(p.get("step") or goal.get("title") or "").split())
        return Finding(row_id=int(p["_id"]), event=LOOKUP_EVENT, ref=ref, day=day,
                       text=text, about=about)
    key = str(p.get("key") or "")
    try:
        row = (store.get("state", key) or {}).get("json") if key else None
    except Exception:  # noqa: BLE001 - an unread question withdraws nothing
        row = None
    if isinstance(row, Mapping) and (row.get(RETRACTED_FIELD) is not None
                                     or str(row.get("archived_why") or "") in WITHDRAWN_WHY):
        return None
    question = " ".join(str(p.get("question") or (row or {}).get("question") or "").split())
    return Finding(row_id=int(p["_id"]), event=CURIOSITY_EVENT,
                   ref=f"{key}@{round(float(p.get('at') or 0.0), 3)}", day=day,
                   text=text, about=question,
                   extra={"source": str(p.get("source_url") or "")})


def line(found: Finding) -> str:
    """One finding as the tool's line: the day first, then plainly that the
    robot looked it up itself, what for, and the words."""
    if found.event == LOOKUP_EVENT:
        what = f"I looked it up myself ({found.about})" if found.about \
            else "I looked it up myself"
    else:
        what = (f"I looked into my own question \"{found.about}\"" if found.about
                else "I looked into a question of my own")
        src = found.extra.get("source")
        text = found.text + (f" (source: {src})" if src else "")
        found = Finding(**{**found.__dict__, "text": text})
    tail = f" [kept on my page about {found.page}]" if found.page else ""
    return " · ".join(p for p in (found.day, f"{what}: {found.text}{tail}") if p)


def carried_by(page: Mapping[str, Any]) -> set[str]:
    """The finding refs a page keeps: what the page answering already shows."""
    from mind import pages as mind_pages

    return {str(m.get("ref") or "") for m in mind_pages.members(page)
            if str(m.get("kind") or "") == mind_pages.K_FINDING}


__all__ = [
    "CONSUMER_BACKFILL", "CONSUMER_QUERY", "CONSUMER_WRITE", "CURIOSITY_EVENT",
    "CURIOSITY_SOURCE", "FINDING_EVENTS", "FINDING_SOURCES", "FTS", "HEADING",
    "LOOKUP_EVENT", "LOOKUP_SOURCE", "VECTORS", "Finding", "available", "backfill",
    "carried_by", "curiosity_findings_after", "embed_rows", "embed_text", "is_finding",
    "line", "match_query", "materialize_curiosity", "missing_vector_ids",
    "newest_curiosity_finding", "record_curiosity_finding", "search",
]
