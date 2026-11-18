"""Topic pages: how pages relate (design 3.4). No tree: links.

A link comes from one of two sources and is nothing until it is KEPT:

1. SHARED ROWS. Two pages that hold the same kept row are linked, and the
   reason is the row. Certain, no model (`shared`, called by the `pages` leg).
2. NEARNESS OF MEANING. The brain embeds each rebuilt card (one vector per
   page, `brain.context.page_vectors`: `mind` does not import `brain`) and
   hands the vectors to `propose`: a pair at or above the recall leg's own
   floor, not already linked, refused or pending, becomes a PROPOSED link.
   The nightly card writer rules on it at the page's next write (`rule`):
   kept with a reason, or refused. A refused pair is never proposed again.

VECTORS ONLY EVER PROPOSE A LINK. Nothing here files a row to a page or
merges two pages: a filing or a merge must be able to say on what words it
joined, and a vector cannot.

A kept link has a STRENGTH: set when kept, raised when another row is shared
or the writer keeps it again, halving over thirty days. No count: a faded
link is quiet, not gone, and returns on the next shared row.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping, Sequence
from typing import Any

from . import interests, pages
from .common import StoreLike, append_ledger, epoch, half_life_scale, iso, truncate

log = logging.getLogger("mind.page_links")

WRITER = pages.WRITER
#: `brain.context.recall.MIN_SCORE`, respelled (`mind` does not import
#: `brain`; a test holds the two equal): "the recall leg's own floor".
LINK_FLOOR = 0.35
LINK_STRENGTH = 1.0
LINK_RAISE = 0.5
LINK_MAX = 2.0
LINK_HL_S = 30 * 86400.0
#: Under this a link is quiet: kept on the row, not shown on the card.
LINK_QUIET_UNDER = 0.1
#: 3.4: "the card shows up to three, strongest first".
RELATED_SHOWN = 3
SOURCE_SHARED = "shared"
SOURCE_VECTOR = "vector"
SHARED_WHY = "the same row is filed under both"
WHY_CHARS = 120
PROPOSED_JUMP_WHY = "a proposed link"
#: BRIEF 548: 3.4's "a proposal adds to the page's want to be revised, so it
#: is ruled on within a night or two". The draft's jump was one event (1.0),
#: which against a bar of up to `BAR_BASE + BAR_RAISE` (3.0) left a page
#: carded that day undue for about nine days. A proposal's jump is the whole
#: of the highest bar, so the page clears it the next night.
PROPOSED_JUMP = 3.0
LINKED_JUMP_WHY = "a linked page was rewritten"
#: A linked page's rewrite nudges this one, by a quarter of an event: enough
#: to bring a revision forward, too little for two pages to keep each other due.
LINKED_JUMP = 0.25


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity in plain code (tens to hundreds of pages need no
    index). 0.0 for a missing or mismatched vector. Pure."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def live(page: Mapping[str, Any] | None) -> bool:
    return bool(page) and not page.get("forgotten") and not page.get("merged_into")


def link_of(page: Mapping[str, Any], other: str) -> dict[str, Any] | None:
    return next((x for x in (page.get("links") or ())
                 if isinstance(x, dict) and x.get("to") == other), None)


def strength(link: Mapping[str, Any], now: float) -> float:
    """A kept link's strength at `now`: what it was set to, halved every
    thirty days since. Pure."""
    at = epoch(link.get("at"))
    held = float(link.get("strength") or 0.0)
    return held if at is None else held * half_life_scale(LINK_HL_S, max(0.0, now - at))


def pair_state(page: Mapping[str, Any], other: str) -> str:
    """`kept`, `refused`, `proposed` or "" for this page's tie to `other`."""
    if link_of(page, other) is not None:
        return "kept"
    if other in (page.get("refused_links") or ()):
        return "refused"
    if any(isinstance(p, Mapping) and p.get("to") == other
           for p in (page.get("proposals") or ())):
        return "proposed"
    return ""


def _drop_proposal(page: dict[str, Any], other: str) -> None:
    page["proposals"] = [p for p in (page.get("proposals") or ())
                         if isinstance(p, Mapping) and p.get("to") != other]


def keep_pair(store: StoreLike, a: dict[str, Any], b: dict[str, Any], *, why: str,
              refs: Sequence[str], source: str, now: float) -> bool:
    """Keep the link between two pages, on both page dicts (the caller saves
    them): set it at `LINK_STRENGTH`, or raise one already kept. ONE
    `page.link_kept` row when it is new or kept again by the writer. Returns
    whether either dict changed."""
    ida, idb = str(a["id"]), str(b["id"])
    if ida == idb or not live(a) or not live(b):
        return False
    new_refs = [str(r) for r in refs if str(r).strip()]
    held = link_of(a, idb)
    fresh = [r for r in new_refs if r not in ((held or {}).get("refs") or ())]
    if held is not None and source == SOURCE_SHARED and not fresh:
        return False
    was = strength(held, now) if held is not None else 0.0
    level = LINK_STRENGTH if held is None else min(LINK_MAX, was + LINK_RAISE)
    reason = truncate(" ".join(str(why or "").split()), WHY_CHARS)
    for page, other in ((a, b), (b, a)):
        mine = link_of(page, str(other["id"]))
        merged = [*((mine or {}).get("refs") or ()), *fresh][-12:]
        record = {"to": str(other["id"]), "name": str(other.get("name") or other["id"]),
                  #: The writer's reason outlives a later shared row's.
                  "why": reason if (source == SOURCE_VECTOR or mine is None)
                  else str(mine.get("why") or reason),
                  "refs": merged, "strength": round(level, 4), "at": iso(now),
                  "source": source if mine is None else str(mine.get("source") or source)}
        page["links"] = [*(x for x in (page.get("links") or ())
                           if isinstance(x, dict) and x.get("to") != record["to"]), record]
        _drop_proposal(page, record["to"])
    if held is None or source == SOURCE_VECTOR:
        append_ledger(store, pages.LEDGER_SOURCE, {
            "event": pages.EV_LINK_KEPT, "page": ida, "other": idb, "why": reason,
            "refs": new_refs, "via": source, "at": round(float(now), 3), "ts": iso(now)},
            writer=WRITER)
    return True


def refuse_pair(store: StoreLike, a: dict[str, Any], b: dict[str, Any], *, why: str,
                now: float) -> bool:
    """Refuse a proposed link, on both page dicts: ONE `page.link_refused`
    row, and vectors never offer the pair again (a shared row may still link
    them). The caller saves."""
    ida, idb = str(a["id"]), str(b["id"])
    if ida == idb or idb in (a.get("refused_links") or ()):
        return False
    for page, other in ((a, idb), (b, ida)):
        page["refused_links"] = sorted({*(str(x) for x in (page.get("refused_links") or ())),
                                        other})
        _drop_proposal(page, other)
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_LINK_REFUSED, "page": ida, "other": idb,
        "why": truncate(" ".join(str(why or "").split()), WHY_CHARS),
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True


# ------------------------------------------------------- source 1: shared rows


def shared(store: StoreLike, held: Mapping[str, dict[str, Any]], *, now: float) -> set[str]:
    """Link every two live pages that hold the same KEPT row (a candidate
    counts for nothing). `held` is `{page id: page dict}`; the dicts are
    changed in place and the ids that changed are returned for the caller to
    save. No model, no vector."""
    by_ref: dict[str, list[str]] = {}
    for pid, page in held.items():
        if not live(page):
            continue
        for m in pages.members(page, held=pages.HELD_KEPT):
            by_ref.setdefault(str(m["ref"]), []).append(pid)
    pairs: dict[tuple[str, str], list[str]] = {}
    for ref, holders in by_ref.items():
        ids = sorted(set(holders))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                pairs.setdefault((a, b), []).append(ref)
    changed: set[str] = set()
    for (a, b), refs in sorted(pairs.items()):
        if keep_pair(store, held[a], held[b], why=SHARED_WHY, refs=sorted(refs),
                     source=SOURCE_SHARED, now=now):
            changed |= {a, b}
    return changed


def drop_forgotten(held: Mapping[str, dict[str, Any]], forgotten: set[str]) -> set[str]:
    """BRIEF 548, 3.5: forgetting is durable, and a forgotten page's tombstone
    holds no content, but the draft left its name on every page linked to it
    (a kept link's `name` and `why`, a proposal, a refusal). Each tie to a
    forgotten page is dropped from the pages that hold it (the ledger series
    is left as it is). Returns the ids changed, for the caller to save."""
    changed: set[str] = set()
    for pid, page in held.items():
        if not live(page):
            continue
        links = [x for x in (page.get("links") or ())
                 if not (isinstance(x, Mapping) and str(x.get("to")) in forgotten)]
        props = [p for p in _pending(page) if str(p["to"]) not in forgotten]
        refused = [str(x) for x in (page.get("refused_links") or ()) if str(x) not in forgotten]
        if (links != list(page.get("links") or ()) or props != _pending(page)
                or refused != [str(x) for x in (page.get("refused_links") or ())]):
            page["links"], page["proposals"], page["refused_links"] = links, props, refused
            changed.add(pid)
    return changed


def refresh_related(held: Mapping[str, dict[str, Any]], *, now: float) -> set[str]:
    """Each page's `related`: its kept links that are not quiet, strongest
    first, at most `RELATED_SHOWN`, each with the other page's name and gist
    as they stand tonight. Returns the ids whose `related` changed."""
    from . import page_cards

    changed: set[str] = set()
    for pid, page in held.items():
        rows = []
        for link in page.get("links") or ():
            other = held.get(str(link.get("to"))) if isinstance(link, Mapping) else None
            level = strength(link, now) if other is not None else 0.0
            if other is None or not live(other) or level < LINK_QUIET_UNDER:
                continue
            rows.append({"to": link["to"], "name": str(other.get("name") or link["to"]),
                         "why": str(link.get("why") or ""), "gist": page_cards.gist_of(other),
                         "strength": round(level, 4)})
        rows.sort(key=lambda r: (-r["strength"], r["to"]))
        rows = rows[:RELATED_SHOWN]
        if rows != list(page.get("related") or ()):
            page["related"] = rows
            changed.add(pid)
    return changed


# -------------------------------------------- source 2: nearness of meaning


def _pending(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [p for p in (page.get("proposals") or ()) if isinstance(p, Mapping) and p.get("to")]


def _add_proposal(page: dict[str, Any], other: str, score: float, *, now: float) -> None:
    """One proposal on one page dict, with its OWN NUMBER (`link_seq`): the
    token the writer cites it by (`l<n>`) names the proposal, never its place
    among the pending ones, which moves when another is ruled on meanwhile."""
    from . import page_cards

    seq = int(page.get("link_seq") or 0) + 1
    page["link_seq"] = seq
    page["proposals"] = [*_pending(page), {"to": other, "score": round(score, 4),
                                           "at": iso(now), "n": seq}]
    page_cards.jump(page, PROPOSED_JUMP_WHY, now=now, weight=PROPOSED_JUMP)


@interests.one_writer
def propose_pair(store: StoreLike, a: str, b: str, score: float, *, now: float) -> bool:
    """BRIEF 548: one proposed pair put on both page rows AS THEY ARE NOW (read
    here, in a guarded writer: the draft saved every page dict of a listing
    it read outside any writer, a plain set over whatever the memory tools
    filed meanwhile). Both pages live, carded, and the pair neither kept,
    refused nor pending on either. No ledger row (the caller's), so a re-run
    from the read repeats nothing. Returns whether it was proposed."""
    from . import page_cards

    held = {pid: pages.load_page(store, pid) for pid in (a, b)}
    if a == b or not all(live(p) and page_cards.has_card(p) for p in held.values()):
        return False
    if pair_state(held[a], b) or pair_state(held[b], a):
        return False
    for page, other in ((held[a], b), (held[b], a)):
        _add_proposal(page, other, score, now=now)
    for pid in (a, b):
        pages.save_page(store, held[pid], now=now)
    return True


def propose(store: StoreLike, vectors: Mapping[str, Sequence[float]], *, now: float
            ) -> list[tuple[str, str, float]]:
    """From one vector per page, the pairs to PROPOSE: both pages live, at or
    above `LINK_FLOOR`, and not already kept, refused or pending. Compared on
    a READ of the rows; each pair is then put on both rows by its own guarded
    writer (`propose_pair`), with ONE `page.link_proposed` row and a raise of
    both pages' want to be revised (`PROPOSED_JUMP`), so it is ruled on the
    next night. Files nothing; merges nothing. Never raises."""
    made: list[tuple[str, str, float]] = []
    try:
        listed = {str(p["id"]): p for p in pages.all_pages(store)
                  if live(p) and str(p["id"]) in vectors}
        ids = sorted(listed)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if pair_state(listed[a], b) or pair_state(listed[b], a):
                    continue
                score = round(cosine(vectors[a], vectors[b]), 4)
                if score < LINK_FLOOR or not propose_pair(store, a, b, score, now=now):
                    continue
                append_ledger(store, pages.LEDGER_SOURCE, {
                    "event": pages.EV_LINK_PROPOSED, "page": a, "other": b,
                    "score": score, "at": round(float(now), 3), "ts": iso(now)},
                    writer=WRITER)
                made.append((a, b, score))
    except Exception:  # noqa: BLE001 - a proposal never costs the night
        log.warning("page_links: the proposals could not be made", exc_info=True)
    return made


# ------------------------------------------------- the writer rules on them

LINKS_SCHEMA: dict[str, Any] = {"type": "array", "items": {
    "type": "object",
    "properties": {"to": {"type": "string"}, "keep": {"type": "boolean"},
                   "why": {"type": "string"},
                   "refs": {"type": "array", "items": {"type": "string"}}},
    "required": ["to", "keep", "why"]}}
RULING_HEADER = ("Proposed links to other pages of mine. Rule on each in `links`: keep it "
                 "with a reason in one short clause (cite rows in refs where you can), "
                 "or refuse it:")


def ruling_tokens(page: Mapping[str, Any]) -> dict[str, str]:
    """`{token: other page id}` for the proposals this write rules on. BRIEF
    548: the token is the PROPOSAL'S OWN NUMBER (`l<n>`, `_add_proposal`),
    read back on the page as it is after the call; the draft numbered the
    pending ones by place, so one ruled on by another page's write meanwhile
    moved every later token onto another pair."""
    out: dict[str, str] = {}
    for p in sorted(_pending(page), key=lambda p: (int(p.get("n") or 0), str(p["to"]))):
        if p.get("n"):
            out.setdefault(f"l{int(p['n'])}", str(p["to"]))
    return out


def ruling_lines(store: StoreLike, page: Mapping[str, Any]) -> list[str]:
    """The proposals as the writer is shown them: the other page's summary."""
    from . import page_cards

    out: list[str] = []
    for token, other in ruling_tokens(page).items():
        that = pages.load_page(store, other)
        if not live(that):
            continue
        out.append(f"[{token}] {that.get('name')}: "
                   f"{page_cards.summary_of(that) or page_cards.gist_of(that)}")
    return ["", RULING_HEADER, *out] if out else []


@interests.one_writer
def rule(store: StoreLike, page: dict[str, Any], reply: Mapping[str, Any],
         cited: Any, *, now: float) -> dict[str, int]:
    """The writer's rulings, applied: each proposal it kept WITH A REASON is a
    kept link with that reason, each it refused is a refused pair; one it did
    not rule on, or kept with no reason, stays proposed for the next write
    (BRIEF 548: the draft refused a reasonless keep for good). A proposal
    whose other page is gone, forgotten or merged away is dropped, with no
    refusal written to that page. `cited` maps the reply's row tokens to refs
    (`page_cards._cited`'s rule). Saves the OTHER pages, read here; the caller
    (`page_cards.write_card`, whose run this shares) saves `page`."""
    tokens = ruling_tokens(page)
    out = {"links_kept": 0, "links_refused": 0, "links_unruled": 0}
    for item in reply.get("links") or ():
        if not isinstance(item, Mapping):
            continue
        other_id = tokens.pop(str(item.get("to") or "").strip().strip("[]").lower(), None)
        if other_id is None or pair_state(page, other_id) != "proposed":
            continue
        other = pages.load_page(store, other_id)
        if not live(other):
            _drop_proposal(page, other_id)
            continue
        why = " ".join(str(item.get("why") or "").split())
        if item.get("keep") is True:
            if not why:
                out["links_unruled"] += 1
                continue
            done = keep_pair(store, page, other, why=why, refs=cited(item.get("refs")),
                             source=SOURCE_VECTOR, now=now)
            out["links_kept"] += 1 if done else 0
        elif item.get("keep") is False:
            done = refuse_pair(store, page, other, why=why or "refused", now=now)
            out["links_refused"] += 1 if done else 0
        else:
            out["links_unruled"] += 1
            continue
        if done:
            pages.save_page(store, other, now=now)
    return out


@interests.one_writer
def nudge_linked(store: StoreLike, page: Mapping[str, Any], *, now: float) -> int:
    """3.9 (b): "a linked page rewritten" raises the want of the pages it is
    linked to, a little. Returns how many were nudged."""
    from . import page_cards

    nudged = 0
    for link in page.get("links") or ():
        other = pages.load_page(store, str(link.get("to"))) if isinstance(link, Mapping) \
            else None
        if not live(other) or not page_cards.has_card(other):
            continue
        #: A faded link is quiet (3.4): it does not keep the other page due.
        if strength(link, now) < LINK_QUIET_UNDER:
            continue
        if any(isinstance(j, Mapping) and j.get("why") == LINKED_JUMP_WHY
               for j in (other.get("jumps") or ())):
            continue
        page_cards.jump(other, LINKED_JUMP_WHY, now=now, weight=LINKED_JUMP)
        pages.save_page(store, other, now=now)
        nudged += 1
    return nudged


__all__ = [
    "PROPOSED_JUMP", "drop_forgotten", "propose_pair",
    "LINKED_JUMP", "LINKS_SCHEMA", "LINK_FLOOR", "LINK_HL_S", "LINK_MAX",
    "LINK_QUIET_UNDER", "LINK_RAISE", "LINK_STRENGTH", "RELATED_SHOWN", "SHARED_WHY",
    "SOURCE_SHARED", "SOURCE_VECTOR", "cosine", "keep_pair", "link_of", "live",
    "nudge_linked", "pair_state", "propose", "refresh_related", "refuse_pair", "rule",
    "ruling_lines", "ruling_tokens", "shared", "strength",
]
