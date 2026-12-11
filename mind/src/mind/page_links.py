"""Topic pages: how pages relate (design 3.4). No tree: links.

A link comes from one of two sources and is nothing until it is KEPT:

1. SHARED ROWS. Two pages that hold the same kept row are linked, and the
   reason is the row. Certain, no model (`shared`, called by the `pages` leg).
2. NEARNESS OF MEANING. The brain embeds each rebuilt card (one vector per
   page, `brain.context.page_vectors`: `mind` does not import `brain`) and
   hands the vectors to `propose`: a pair that STANDS OUT FOR BOTH PAGES
   (BRIEF 772: each among the other's three nearest) at or above the recall
   leg's own floor, not already linked, refused or pending, becomes a
   PROPOSED link.
   The nightly card writer rules on it at the page's next write (`rule`):
   kept with a reason, or refused. A refused pair is never proposed again.

VECTORS ONLY EVER PROPOSE A LINK. Nothing here files a row to a page or
merges two pages: a filing or a merge must be able to say on what words it
joined, and a vector cannot.

BRIEF 588: A LINK STANDS ON A ROW ABOUT BOTH. A kept link rests on a stored
ref to a row that is not a ROLL-UP (`ROLLUP_KINDS`): a turn, a moment, a fact,
a finding, a question filed under both counts; a day's row (`pages.K_DAY`,
the robot-day's episode, filed under every page that day touched) does not.
Eras are not page members, and a page's own digest line resolves to the rows
under it (`page_cards.digest_tokens`), so the day row is the one roll-up a
page holds. A shared row that is a roll-up links nothing; a writer's keep
whose cites resolve to nothing, or only to roll-ups, is a refusal with that
reason; a link already kept that rests on none is RETRACTED (`retract`):
moved, never deleted, and it may be proposed and kept again.

BRIEF 935a: A LINK FOLLOWS ITS GROUND. When a link's ground is unfiled from
a page (`pages.unfile` calls `ground_gone`), a link left with no ground is
withdrawn from that page by row (moved to `retracted_links`, ONE
`page.link_withdrawn` row with `GROUND_GONE_RULE`, nothing deleted), and the
other page's twin follows at the next link pass (`retract`). The links held
before 935a are cleared by `tools/catch_up_935a_links.py` (`settle_pair`).

BRIEF 935: A LINK EXISTS ONLY WHEN IT HAS BEEN JUDGED. A shared kept row and
a goal under a broad interest no longer link two pages: each PROPOSES the
pair (`shared`, `propose_held`) to the same writer the vector route uses
(`rule`), which keeps it only with a reason and a cited ground. BRIEF 935b:
the writer is asked whether the two pages' SUBJECTS connect, so that one
would naturally lead to the other; code checks only that the support it
cites exists (`keep_cites`, `judge_verdict`), never a word test the writer
was not told of (item #31). Hub pages get no special rule. A judged link
(`judged`) is the writer's whatever its route: its ground is a cited row on
either page (`ground_left`).

A kept link has a STRENGTH: set when kept, raised when another row is shared
or the writer keeps it again, halving over thirty days. No count: a faded
link is quiet, not gone, and returns on the next shared row.
"""

from __future__ import annotations

import logging
import math
import re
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
#: BRIEF 588: the member kinds that are ROLL-UPS: a row standing for a stretch
#: of the robot's life rather than one thing said, seen or found, and so filed
#: under every page that stretch touched. `pages` mints one: the day's episode.
ROLLUP_KINDS: frozenset[str] = frozenset({pages.K_DAY})
#: The ref a day row is filed by (`pages.day_texts`: `day:<robot-day>`), for a
#: stored ref whose member has since left the page.
ROLLUP_PREFIXES: tuple[str, ...] = tuple(f"{k}:" for k in sorted(ROLLUP_KINDS))
ROLLUP_WHY = "a day's digest, filed under every page that day touched"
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
#: BRIEF 935a: the rule a ground-gone `page.link_withdrawn` row names.
GROUND_GONE_RULE = "ground_unfiled"
#: BRIEF 935: the proposals one write rules on (the rest wait their turn), so
#: a hub page with a hundred shared rows is asked about a bounded few.
RULINGS_MAX = 8
#: BRIEF 935: the bound on a ruling's cites (`LINKS_SCHEMA`, `JUDGE_SCHEMA`).
CITES_MAX = 4
#: BRIEF 935b: the one ground a judged keep can lack: a row shown that exists.
NO_SUPPORT_WHY = "no cited ground is a row either page holds"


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


def rollup(ref: object, *pages_of: Mapping[str, Any]) -> bool:
    """BRIEF 588: is this ref a roll-up row (`ROLLUP_KINDS`)? Read from the
    member's kind on any page given that holds it, else from the ref's own
    spelling. Pure."""
    text = str(ref or "")
    for page in pages_of:
        m = pages.member(page, text)
        if m is not None and m.get("kind"):
            return str(m["kind"]) in ROLLUP_KINDS
    return text.startswith(ROLLUP_PREFIXES)


def unfounded(refs: Sequence[object], *pages_of: Mapping[str, Any]) -> str:
    """BRIEF 588: why a link on these stored refs does not stand, or "" when
    one of them is a row that is not a roll-up. Pure."""
    held = [str(r) for r in refs if str(r or "").strip()]
    if not held:
        return "it rests on no stored row"
    if all(rollup(r, *pages_of) for r in held):
        return f"it rests only on {', '.join(held)}: {ROLLUP_WHY}"
    return ""


def _drop_proposal(page: dict[str, Any], other: str) -> None:
    page["proposals"] = [p for p in (page.get("proposals") or ())
                         if isinstance(p, Mapping) and p.get("to") != other]


def keep_pair(store: StoreLike, a: dict[str, Any], b: dict[str, Any], *, why: str,
              refs: Sequence[str], source: str, now: float, judged: bool = False) -> bool:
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
    #: BRIEF 935: the writer's keep (any route) sets the reason and is judged.
    writer = judged or source == SOURCE_VECTOR
    if held is None and not writer:
        #: BRIEF 935: only the writer makes a link; a shared row only raises one.
        return False
    if held is not None and not writer and not fresh:
        return False
    was = strength(held, now) if held is not None else 0.0
    level = LINK_STRENGTH if held is None else min(LINK_MAX, was + LINK_RAISE)
    reason = truncate(" ".join(str(why or "").split()), WHY_CHARS)
    for page, other in ((a, b), (b, a)):
        mine = link_of(page, str(other["id"]))
        merged = [*((mine or {}).get("refs") or ()), *fresh][-12:]
        record = {"to": str(other["id"]), "name": str(other.get("name") or other["id"]),
                  #: The writer's reason outlives a later shared row's.
                  "why": reason if (writer or mine is None)
                  else str(mine.get("why") or reason),
                  "refs": merged, "strength": round(level, 4), "at": iso(now),
                  "source": source if mine is None else str(mine.get("source") or source)}
        if writer or (mine or {}).get("judged"):
            record["judged"] = True
        page["links"] = [*(x for x in (page.get("links") or ())
                           if isinstance(x, dict) and x.get("to") != record["to"]), record]
        _drop_proposal(page, record["to"])
    if held is None or writer:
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


def retract(store: StoreLike, held: Mapping[str, dict[str, Any]], *, now: float
            ) -> set[str]:
    """BRIEF 588: every kept link between two live pages whose stored refs
    rest on no row about both (`unfounded`) is RETRACTED: taken off both
    pages' `links` and kept whole under `retracted_links` with when and why,
    and ONE `page.link_retracted` row a pair with the reason. Nothing is
    deleted; the pair is no longer kept, refused or pending, so it may be
    proposed again and kept on real evidence. Returns the ids changed."""
    changed: set[str] = set()
    seen: set[tuple[str, str]] = set()
    for pid in sorted(held):
        page = held[pid]
        if not live(page):
            continue
        for link in list(page.get("links") or ()):
            oid = str(link.get("to")) if isinstance(link, Mapping) else ""
            if oid in held and twin_withdrawn(held[oid], pid, link):
                #: BRIEF 935a: the other page's side went with its ground
                #: (`ground_gone`, which wrote the pair's row): this side follows.
                gone = held[oid]["retracted_links"]
                why = next((str(x.get("retracted_why") or "") for x in reversed(gone)
                            if isinstance(x, Mapping) and str(x.get("to")) == pid), "")
                _withdraw_side(page, link, why=why, now=now)
                changed.add(pid)
        for link in list(page.get("links") or ()):
            oid = str(link.get("to")) if isinstance(link, Mapping) else ""
            other, pair = held.get(oid), (min(pid, oid), max(pid, oid))
            if other is None or not live(other) or pair in seen:
                continue
            seen.add(pair)
            twin = link_of(other, pid) or {}
            refs = list(dict.fromkeys(str(r) for r in (*(link.get("refs") or ()),
                                                       *(twin.get("refs") or ()))))
            why = unfounded(refs, page, other)
            if not why:
                continue
            for mine, them in ((page, other), (other, page)):
                record = link_of(mine, str(them["id"]))
                if record is None:
                    continue
                mine["links"] = [x for x in (mine.get("links") or ()) if x is not record]
                mine["retracted_links"] = [
                    *(x for x in (mine.get("retracted_links") or ()) if isinstance(x, Mapping)),
                    {**record, "retracted_at": iso(now), "retracted_why": why}]
            append_ledger(store, pages.LEDGER_SOURCE, {
                "event": pages.EV_LINK_RETRACTED, "page": pid, "other": str(other["id"]),
                "why": why, "refs": refs,
                "via": str(link.get("source") or ""), "at": round(float(now), 3),
                "ts": iso(now)}, writer=WRITER)
            changed |= {pid, str(other["id"])}
    return changed


def shared(store: StoreLike, held: Mapping[str, dict[str, Any]], *, now: float) -> set[str]:
    """Every two live pages that hold the same KEPT row (a candidate counts
    for nothing). `held` is `{page id: page dict}`; the dicts are changed in
    place and the ids that changed are returned for the caller to save.

    BRIEF 935: A SHARED ROW IS A PROPOSAL. A pair neither kept, refused nor
    pending is PROPOSED on both dicts (`via` shared, its `grounds` the rows),
    with ONE `page.link_proposed` row, and the writer rules on it at the
    page's next write (`rule`); a pair already kept is raised by a fresh
    shared row (`keep_pair`), never made. No model, no vector.

    BRIEF 588: a ROLL-UP row (a day's digest) proposes nothing; and first,
    every kept link that rests on no row about both is retracted, and one
    whose twin went with its ground is withdrawn (`retract`)."""
    changed = retract(store, held, now=now)
    by_ref: dict[str, list[str]] = {}
    for pid, page in held.items():
        if not live(page):
            continue
        for m in pages.members(page, held=pages.HELD_KEPT):
            if str(m.get("kind") or "") in ROLLUP_KINDS or rollup(m["ref"]):
                continue
            by_ref.setdefault(str(m["ref"]), []).append(pid)
    pairs: dict[tuple[str, str], list[str]] = {}
    for ref, holders in by_ref.items():
        ids = sorted(set(holders))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                pairs.setdefault((a, b), []).append(ref)
    for (a, b), refs in sorted(pairs.items()):
        if propose_held(store, held[a], held[b], via=SOURCE_SHARED, grounds=sorted(refs),
                        now=now):
            changed |= {a, b}
        elif (pair_state(held[a], b) == "kept" and keep_pair(
                store, held[a], held[b], why=SHARED_WHY, refs=sorted(refs),
                source=SOURCE_SHARED, now=now)):
            changed |= {a, b}
    return changed


def propose_held(store: StoreLike, a: dict[str, Any], b: dict[str, Any], *, via: str,
                 grounds: Sequence[str], now: float) -> bool:
    """BRIEF 935: the pair PROPOSED on both page dicts (the caller saves),
    when both are live and it is neither kept, refused nor pending on either:
    ONE `page.link_proposed` row with its route and grounds. Returns whether
    it was proposed."""
    ida, idb = str(a["id"]), str(b["id"])
    if ida == idb or not live(a) or not live(b):
        return False
    if pair_state(a, idb) or pair_state(b, ida):
        return False
    for page, other in ((a, idb), (b, ida)):
        _add_proposal(page, other, 0.0, now=now, via=via, grounds=grounds)
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_LINK_PROPOSED, "page": ida, "other": idb, "via": via,
        "refs": [str(g) for g in grounds], "at": round(float(now), 3), "ts": iso(now)},
        writer=WRITER)
    return True


# ----------------------------------------------- BRIEF 935a: a link's ground


def _withdraw_side(page: dict[str, Any], link: Mapping[str, Any], *, why: str,
                   now: float) -> None:
    """One page's side of a link moved to `retracted_links` (kept whole),
    and off its `related`. Nothing deleted."""
    to = str(link.get("to") or "")
    page["links"] = [x for x in (page.get("links") or ()) if x is not link]
    page["retracted_links"] = [
        *(x for x in (page.get("retracted_links") or ()) if isinstance(x, Mapping)),
        {**link, "retracted_at": iso(now), "retracted_why": why, "rule": GROUND_GONE_RULE}]
    page["related"] = [r for r in (page.get("related") or ())
                       if not (isinstance(r, Mapping) and str(r.get("to")) == to)]


def twin_withdrawn(other: Mapping[str, Any], pid: str, link: Mapping[str, Any]) -> bool:
    """BRIEF 935a: did `other` withdraw its side of the link to `pid` for its
    ground (`ground_gone`), after this side was last kept? Pure."""
    if link_of(other, pid) is not None:
        return False
    kept = epoch(link.get("at")) or 0.0
    return any(isinstance(x, Mapping) and str(x.get("to")) == pid
               and x.get("rule") == GROUND_GONE_RULE
               and (epoch(x.get("retracted_at")) or 0.0) >= kept
               for x in (other.get("retracted_links") or ()))


def still_linked(page: Mapping[str, Any], other: Mapping[str, Any] | None) -> bool:
    """BRIEF 935a: this page's link to `other` stands: it is held here and
    the other side was not withdrawn with its ground. Pure."""
    pid = str(page.get("id") or "")
    link = link_of(page, str((other or {}).get("id") or ""))
    return link is not None and live(other) and not twin_withdrawn(other or {}, pid, link)


@interests.one_writer
def ground_gone(store: StoreLike, page: dict[str, Any], ref: str, *, why: str,
                now: float) -> int:
    """BRIEF 935a: A LINK FOLLOWS ITS GROUND. `ref` was unfiled from `page`:
    each of its links citing it loses it, and one left resting on no row
    about both (`unfounded`) is WITHDRAWN from this page by row: moved to
    `retracted_links` (nothing deleted), ONE `page.link_withdrawn` row with
    `GROUND_GONE_RULE`. BRIEF 942 (rider): the other page's twin is withdrawn
    and saved in the same call (`retract` still catches a side left over by
    an older write). The caller saves this page. Returns the links withdrawn."""
    out = 0
    for link in list(page.get("links") or ()):
        if not isinstance(link, Mapping) or ref not in (link.get("refs") or ()):
            continue
        left = [str(r) for r in link.get("refs") or () if str(r) != ref
                and str(r) not in (page.get("unfiled") or {})]
        if unjudged_shared(link):
            #: A shared link stands only on a row this page still holds.
            left = [r for r in left if pages.member(page, r) is not None]
        if not unfounded(left, page):
            page["links"] = [{**x, "refs": left} if x is link else x
                             for x in (page.get("links") or ())]
            continue
        reason = truncate(f"its ground {ref} was unfiled: {' '.join(str(why).split())}", 200)
        _withdraw_side(page, link, why=reason, now=now)
        #: BRIEF 942 (rider): the other page's side goes IN THE SAME WRITE,
        #: not at the next link pass, so both lists hold the pairs that stand.
        oid, pid = str(link.get("to") or ""), str(page.get("id") or "")
        other = pages.load_page(store, oid) if oid and oid != pid else None
        twin = link_of(other, pid) if other is not None else None
        if twin is not None:
            _withdraw_side(other, twin, why=reason, now=now)
            pages.save_page(store, other, now=now)
        append_ledger(store, pages.LEDGER_SOURCE, {
            "event": pages.EV_LINK_WITHDRAWN, "page": str(page.get("id")),
            "other": str(link.get("to")), "refs": [str(r) for r in link.get("refs") or ()],
            "why": reason, "rule": GROUND_GONE_RULE, "via": str(link.get("source") or ""),
            "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
        out += 1
    return out


def unjudged_shared(link: Mapping[str, Any]) -> bool:
    """A SHARED link the writer never judged (made before 935): it stands
    only on a row both pages hold. A judged one is the writer's whatever its
    route (BRIEF 935: a shared row only proposes). Pure."""
    return str(link.get("source") or "") == SOURCE_SHARED and link.get("judged") is not True


def ground_left(link: Mapping[str, Any], a: Mapping[str, Any], b: Mapping[str, Any]
                ) -> list[str]:
    """BRIEF 935a: the refs a link between `a` and `b` still stands on: for a
    SHARED link not judged, a row (not a roll-up) still kept on both pages;
    for any other (the writer's, a goal's; BRIEF 935: any judged link), a
    cited row still on either page and unfiled from neither. [] when its
    ground is gone. Pure."""
    unfiled = {*(a.get("unfiled") or {}), *(b.get("unfiled") or {})}
    out = []
    for ref in (str(r) for r in link.get("refs") or ()):
        if ref in unfiled or rollup(ref, a, b):
            continue
        on = [p for p in (a, b) if pages.member(p, ref) is not None]
        if len(on) == 2 or (on and not unjudged_shared(link)):
            out.append(ref)
    return out


def names_subject(text: object, page: Mapping[str, Any]) -> bool:
    """BRIEF 935: does this row's text name the page's subject (its name or
    one of its names, as words)? Pure."""
    words = " ".join(str(text or "").split()).casefold()
    if not words:
        return False
    for name in [page.get("name"), *(page.get("names") or ())]:
        said = " ".join(str(name or "").split()).casefold()
        if said and re.search(rf"(?<!\w){re.escape(said)}(?!\w)", words):
            return True
    return False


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
        #: BRIEF 588: a retracted link keeps the other page's name and why too.
        gone = [x for x in (page.get("retracted_links") or ())
                if not (isinstance(x, Mapping) and str(x.get("to")) in forgotten)]
        if (links != list(page.get("links") or ()) or props != _pending(page)
                or refused != [str(x) for x in (page.get("refused_links") or ())]
                or gone != list(page.get("retracted_links") or ())):
            page["links"], page["proposals"], page["refused_links"] = links, props, refused
            if gone or page.get("retracted_links"):
                page["retracted_links"] = gone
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
            if twin_withdrawn(other, pid, link):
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


def _add_proposal(page: dict[str, Any], other: str, score: float, *, now: float,
                  via: str = SOURCE_VECTOR, grounds: Sequence[str] = ()) -> None:
    """One proposal on one page dict, with its OWN NUMBER (`link_seq`): the
    token the writer cites it by (`l<n>`) names the proposal, never its place
    among the pending ones, which moves when another is ruled on meanwhile."""
    from . import page_cards

    seq = int(page.get("link_seq") or 0) + 1
    page["link_seq"] = seq
    made: dict[str, Any] = {"to": other, "score": round(score, 4), "at": iso(now), "n": seq}
    if via != SOURCE_VECTOR:
        #: BRIEF 935: a shared row or a goal proposes; the rows it rests on.
        made["via"], made["grounds"] = via, [str(g) for g in grounds][-12:]
    page["proposals"] = [*_pending(page), made]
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


def nearest(vectors: Mapping[str, Sequence[float]], ids: Sequence[str]
            ) -> tuple[dict[tuple[str, str], float], dict[str, set[str]]]:
    """BRIEF 772: every pair's score (`(a, b)` with a < b, rounded as
    proposed) and each page's `RELATED_SHOWN` nearest, ranked by cosine over
    ALL the pages given, before any kept, refused or pending pair is set
    aside: a neighbour already ruled on still holds its place, so the next one
    down does not take it each night. Ties go by id. Pure."""
    ordered = sorted(ids)
    scores: dict[tuple[str, str], float] = {}
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            scores[(a, b)] = round(cosine(vectors[a], vectors[b]), 4)
    near: dict[str, set[str]] = {}
    for a in ordered:
        ranked = sorted((b for b in ordered if b != a),
                        key=lambda b: (-scores[(min(a, b), max(a, b))], b))
        near[a] = set(ranked[:RELATED_SHOWN])
    return scores, near


def stands_out(a: str, b: str, scores: Mapping[tuple[str, str], float],
               near: Mapping[str, set[str]]) -> bool:
    """BRIEF 772: A PAIR IS PROPOSED ONLY WHEN IT STANDS OUT FOR BOTH PAGES:
    each among the other's nearest (`nearest`), and the score at or above
    `LINK_FLOOR`, which stays the absolute lower bound. Pure."""
    score = scores.get((min(a, b), max(a, b)))
    return (score is not None and score >= LINK_FLOOR
            and b in near.get(a, ()) and a in near.get(b, ()))


#: BRIEF 772: the rule a `page.link_withdrawn` row names.
STANDS_OUT_RULE = (f"each page among the other's {RELATED_SHOWN} nearest by cosine over all "
                   f"live pages with a vector, and the score at or above {LINK_FLOOR}")


def drop_proposal_jump(page: dict[str, Any]) -> None:
    """BRIEF 772: a page left with no pending proposal loses the want its
    proposals raised (`PROPOSED_JUMP`, kept flat on `jumps` until a rewrite
    spends it, so it would never decay): the jumps are TAKEN BACK."""
    if _pending(page):
        return
    jumps = [j for j in (page.get("jumps") or ())
             if not (isinstance(j, Mapping) and j.get("why") == PROPOSED_JUMP_WHY)]
    if jumps != list(page.get("jumps") or ()):
        page["jumps"] = jumps


@interests.one_writer
def withdraw_from(store: StoreLike, pid: str, others: Sequence[str], *, now: float) -> bool:
    """BRIEF 772: these pending proposals taken off one page row AS IT IS NOW
    (read here, in a guarded writer). A withdrawal is not a refusal: nothing
    goes on `refused_links`, so the pair may be proposed again when it stands
    out. Returns whether the row changed."""
    page = pages.load_page(store, pid)
    if not page:
        return False
    before = (list(page.get("proposals") or ()), list(page.get("jumps") or ()))
    for other in others:
        _drop_proposal(page, str(other))
    drop_proposal_jump(page)
    if (list(page.get("proposals") or ()), list(page.get("jumps") or ())) == before:
        return False
    pages.save_page(store, page, now=now)
    return True


def _rescreened(store: StoreLike) -> bool:
    """BRIEF 772b: only the re-screen's OWN row (`STANDS_OUT_RULE`) makes it
    done; a nightly `NOT_LIVE_RULE` row is another rule's and does not."""
    rows = store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                        "event": pages.EV_LINK_WITHDRAWN})
    return any(isinstance(r.get("json"), Mapping)
               and r["json"].get("rule") == STANDS_OUT_RULE for r in rows)


def rescreen(store: StoreLike, listed: Mapping[str, Mapping[str, Any]],
             scores: Mapping[tuple[str, str], float], near: Mapping[str, set[str]], *,
             now: float) -> int | None:
    """BRIEF 772: THE PENDING ONES ARE RE-SCREENED ONCE by the proposing rule
    (`stands_out`): each pending pair between two pages with a vector that no
    longer qualifies is withdrawn from both rows (`withdraw_from`), and ONE
    `page.link_withdrawn` row carries the count and the rule; the
    `page.link_proposed` rows are left as they are. Once: it runs until that
    row exists, and writes it the first night it finds a pending pair. A
    qualifying pending pair keeps its place and its number (`n`). Returns the
    count withdrawn, or None when it did not run."""
    if _rescreened(store):
        return None
    pending: set[tuple[str, str]] = set()
    for pid, page in listed.items():
        for p in _pending(page):
            oid = str(p["to"])
            if oid in listed and oid != pid:
                pending.add((min(pid, oid), max(pid, oid)))
    if not pending:
        return None
    gone = sorted(pair for pair in pending if not stands_out(*pair, scores, near))
    drop: dict[str, list[str]] = {}
    for a, b in gone:
        drop.setdefault(a, []).append(b)
        drop.setdefault(b, []).append(a)
    for pid in sorted(drop):
        withdraw_from(store, pid, drop[pid], now=now)
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_LINK_WITHDRAWN, "count": len(gone),
        "kept": len(pending) - len(gone), "pages": len(drop), "rule": STANDS_OUT_RULE,
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return len(gone)


#: BRIEF 772b: the rule a nightly `page.link_withdrawn` row names when the
#: other page of a pending proposal is merged, forgotten or not in the store.
NOT_LIVE_RULE = "other_page_not_live"


def withdraw_not_live(store: StoreLike, *, now: float) -> int:
    """BRIEF 772b: EVERY NIGHT, not once. Each pending proposal whose other
    page is not `live` (merged, forgotten, or absent from the store) is
    withdrawn (`withdraw_from`) from the page that holds it, and from the
    other page's row where that row still exists. A withdrawal is not a
    refusal and deletes nothing; a pending pair between two live pages is
    left as it is. ONE `page.link_withdrawn` row when any was withdrawn, with
    the pairs before and after, the count, the pages and `NOT_LIVE_RULE`.
    Returns the pairs withdrawn. Never raises."""
    try:
        rows = {str(p["id"]): p for p in pages.all_pages(store)}
        pending: set[tuple[str, str]] = set()
        gone: set[tuple[str, str]] = set()
        drop: dict[str, set[str]] = {}
        for pid, page in rows.items():
            for p in _pending(page):
                oid = str(p["to"])
                if oid == pid:
                    continue
                pair = (min(pid, oid), max(pid, oid))
                pending.add(pair)
                if live(rows.get(oid)):
                    continue
                gone.add(pair)
                drop.setdefault(pid, set()).add(oid)
                if oid in rows:
                    drop.setdefault(oid, set()).add(pid)
        changed = sorted(pid for pid in sorted(drop)
                         if withdraw_from(store, pid, sorted(drop[pid]), now=now))
        if not changed:
            return 0
        append_ledger(store, pages.LEDGER_SOURCE, {
            "event": pages.EV_LINK_WITHDRAWN, "count": len(gone), "pending": len(pending),
            "left": len(pending) - len(gone), "pages": changed, "rule": NOT_LIVE_RULE,
            "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
        return len(gone)
    except Exception:  # noqa: BLE001 - a withdrawal never costs the night
        log.warning("page_links: the proposals to pages not live were not withdrawn",
                    exc_info=True)
        return 0


def propose(store: StoreLike, vectors: Mapping[str, Sequence[float]], *, now: float
            ) -> list[tuple[str, str, float]]:
    """From one vector per page, the pairs to PROPOSE: both pages live, the
    pair STANDING OUT FOR BOTH (BRIEF 772, `stands_out`: each among the
    other's `RELATED_SHOWN` nearest over all live pages with a vector, and at
    or above `LINK_FLOOR`), and not already kept, refused or pending. On 12-03
    the floor alone passed 89% of all pairs. Compared on a READ of
    the rows; the pending ones are first re-screened once by the same rule
    (`rescreen`); each new pair is then put on both rows by its own guarded
    writer (`propose_pair`), with ONE `page.link_proposed` row and a raise of
    both pages' want to be revised (`PROPOSED_JUMP`), so it is ruled on the
    next night. Files nothing; merges nothing. Never raises."""
    made: list[tuple[str, str, float]] = []
    try:
        listed = {str(p["id"]): p for p in pages.all_pages(store)
                  if live(p) and str(p["id"]) in vectors}
        scores, near = nearest(vectors, list(listed))
        if rescreen(store, listed, scores, near, now=now):
            listed = {str(p["id"]): p for p in pages.all_pages(store)
                      if live(p) and str(p["id"]) in vectors}
        for (a, b), score in sorted(scores.items()):
            if not stands_out(a, b, scores, near):
                continue
            if pair_state(listed[a], b) or pair_state(listed[b], a):
                continue
            if not propose_pair(store, a, b, score, now=now):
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

#: BRIEF 935: every field bounded (927's way, `position.cap_of`).
LINKS_SCHEMA: dict[str, Any] = {"type": "array", "maxItems": RULINGS_MAX, "items": {
    "type": "object",
    "properties": {"to": {"type": "string", "maxLength": 12}, "keep": {"type": "boolean"},
                   "why": {"type": "string", "maxLength": 200},
                   "refs": {"type": "array", "maxItems": CITES_MAX,
                            "items": {"type": "string", "maxLength": 12}}},
    "required": ["to", "keep", "why"]}}
#: BRIEF 588: a keep cites a row shown, or it is refused. BRIEF 935b: the
#: writer is asked what the bar measures, whether the two SUBJECTS connect,
#: with the row it cites as the support it names.
RULING_HEADER = ("Proposed links to other pages of mine. Rule on each in `links`: do this "
                 "page's subject and the other page's subject connect, so that one would "
                 "naturally lead to the other? Keep it only if the subjects connect, naming "
                 "the connection in one short clause and citing in refs the row shown above "
                 "that supports it (a day's digest is not support); otherwise refuse it. "
                 "Rule: a shared surface word, a hub page or a third subject in the row is "
                 "not a connection:")
#: BRIEF 944 (decision 394): told IN GENERAL TERMS, for any person's page and
#: not his by name (no hub list, no page named), where a person's page is
#: among those ruled on (`pages.is_person_page`): one line after the
#: proposals. The header stays 935b's, word for word.
PERSON_PAGE_MARK = "(a person's page)"
RULING_PERSON_RULE = ("Rule: that two pages concern the same person is not a connection "
                      "between their subjects. A link to or from a person's page (this "
                      f"page if it is one, or one marked {PERSON_PAGE_MARK}) is kept only "
                      "when the row says something about the PERSON beyond the thing being "
                      "theirs or done by them: what they are like, what they want, a "
                      "relation to someone, or a standing fact about them; a row that says "
                      "only that it is theirs is refused.")


def ruling_tokens(page: Mapping[str, Any]) -> dict[str, str]:
    """`{token: other page id}` for the proposals this write rules on. BRIEF
    548: the token is the PROPOSAL'S OWN NUMBER (`l<n>`, `_add_proposal`),
    read back on the page as it is after the call; the draft numbered the
    pending ones by place, so one ruled on by another page's write meanwhile
    moved every later token onto another pair."""
    out: dict[str, str] = {}
    for p in sorted(_pending(page), key=lambda p: (int(p.get("n") or 0), str(p["to"]))):
        if p.get("n") and len(out) < RULINGS_MAX:
            #: BRIEF 935: a bounded few a write; the rest wait their turn.
            out.setdefault(f"l{int(p['n'])}", str(p["to"]))
    return out


def ruling_lines(store: StoreLike, page: Mapping[str, Any]) -> list[str]:
    """The proposals as the writer is shown them: the other page's summary."""
    from . import page_cards

    out: list[str] = []
    person = pages.is_person_page(page)
    for token, other in ruling_tokens(page).items():
        that = pages.load_page(store, other)
        if not live(that):
            continue
        #: BRIEF 944: a person's page is marked so, whoever it is.
        mark = f" {PERSON_PAGE_MARK}" if pages.is_person_page(that) else ""
        person = person or bool(mark)
        out.append(f"[{token}] {that.get('name')}: "
                   f"{page_cards.summary_of(that) or page_cards.gist_of(that)}{mark}")
    tail = [RULING_PERSON_RULE] if person else []
    return ["", RULING_HEADER, *out, *tail] if out else []


def keep_cites(page: Mapping[str, Any], item: Mapping[str, Any], cited: Any
               ) -> tuple[list[str], str]:
    """BRIEF 588: a writer's keep, read for what it rests on: `(refs, why)`,
    `why` "" when it stands. Its cites are every token shown for this page in
    its refs AND in its reason (`cited`, 576's `_cited`: on 11-22 thirteen
    keeps named "r46" in the reason and stored nothing). It is refused when
    they resolve to nothing, or only to roll-ups. Pure."""
    from . import page_cards

    raw = [*page_cards._ref_items(item.get("refs")), str(item.get("why") or "")]
    refs = [str(r) for r in cited(raw)]
    if not refs:
        named = list(dict.fromkeys(
            [t for i in raw for t in page_cards._TOKEN_RE.findall(i.lower())]
            + [i.strip() for i in page_cards._ref_items(item.get("refs")) if i.strip()]))
        return [], (f"the keep cites {', '.join(named)}, not a row shown for this page"
                    if named else "the keep cites no row shown for this page")
    if all(rollup(r, page) for r in refs):
        return refs, f"the keep rests only on {', '.join(refs)}: {ROLLUP_WHY}"
    return refs, ""


def refused_keeps(page: Mapping[str, Any], reply: Mapping[str, Any], cited: Any
                  ) -> list[tuple[str, str, str]]:
    """BRIEF 588: the keeps in this reply `rule` would refuse for what they
    rest on, as `(token, other page id, why)`, for 576's one retry. Pure."""
    tokens = ruling_tokens(page)
    out: list[tuple[str, str, str]] = []
    for item in reply.get("links") or ():
        if not isinstance(item, Mapping) or item.get("keep") is not True \
                or not str(item.get("why") or "").strip():
            continue
        token = str(item.get("to") or "").strip().strip("[]").lower()
        if token not in tokens:
            continue
        _, why = keep_cites(page, item, cited)
        if why:
            out.append((token, tokens[token], why))
    return out


def _via_of(page: Mapping[str, Any], other: str) -> str:
    """The route that proposed this pair (`via`; vectors by default)."""
    return next((str(p.get("via") or SOURCE_VECTOR) for p in _pending(page)
                 if str(p["to"]) == other), SOURCE_VECTOR)


def _text_of(store: StoreLike) -> Any:
    """A member's words: its own row (`pages.member_text`), else the text
    stored when it was filed."""
    def text_of(m: Mapping[str, Any]) -> str:
        try:
            _when, text = pages.member_text(store, m)
        except Exception:  # noqa: BLE001 - the stored words stand in
            text = ""
        return str(text or m.get("text") or "")
    return text_of


@interests.one_writer
def rule(store: StoreLike, page: dict[str, Any], reply: Mapping[str, Any],
         cited: Any, *, now: float) -> dict[str, int]:
    """The writer's rulings, applied: each proposal it kept WITH A REASON is a
    kept link with that reason, each it refused is a refused pair; one it did
    not rule on, or kept with no reason, stays proposed for the next write
    (BRIEF 548: the draft refused a reasonless keep for good). A proposal
    whose other page is gone, forgotten or merged away is dropped, with no
    refusal written to that page. `cited` maps the reply's row tokens to refs
    (`page_cards._cited`'s rule); BRIEF 588: a keep is read for its cites by
    `keep_cites`, and one resting on no row or only a roll-up is refused with
    that reason. Saves the OTHER pages, read here; the caller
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
            #: BRIEF 935b: the writer judged the connection; `keep_cites`
            #: checks only that the support it cites exists.
            refs, unfit = keep_cites(page, item, cited)
            if unfit:
                #: BRIEF 588: a keep on no row, or only a roll-up, is refused.
                done = refuse_pair(store, page, other, why=unfit, now=now)
                out["links_refused"] += 1 if done else 0
            else:
                done = keep_pair(store, page, other, why=why, refs=refs,
                                 source=_via_of(page, other_id), now=now, judged=True)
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


# ------------------------------- BRIEF 935: one pair judged (the catch-up)

#: The pair judgement's reply, every field bounded (`position.cap_of`).
JUDGE_SCHEMA: dict[str, Any] = {"type": "object", "properties": {
    "keep": {"type": "boolean"}, "why": {"type": "string", "maxLength": 200},
    "refs": {"type": "array", "maxItems": CITES_MAX,
             "items": {"type": "string", "maxLength": 12}}},
    "required": ["keep", "why", "refs"]}
JUDGE_SYSTEM = ("You keep the topic pages of a robot's memory. Rule on one question: do "
                "the two pages' subjects connect, so that one would naturally lead to the "
                "other? Keep the pair only if the subjects connect, naming the connection in "
                "one short clause and citing in refs the ground shown below that supports "
                "it (a day's digest is not support). Rule: a shared surface word, a hub page "
                "or a third subject in the ground is not a connection. Otherwise refuse it "
                "(keep false). Reply as JSON.")
#: BRIEF 944 (decision 394): what a ground may say of a person beyond the
#: thing being theirs; the judge names which in `about`.
ABOUT_ONLY_THEIRS = "only that it is theirs"
PERSON_ABOUT: tuple[str, ...] = ("what they are like", "what they want",
                                 "a relation to someone", "a standing fact about them",
                                 ABOUT_ONLY_THEIRS)
#: A pair with a person's page: 935b's reply and `about`, bounded the same way.
JUDGE_PERSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {**JUDGE_SCHEMA["properties"],
                   "about": {"type": "string", "enum": list(PERSON_ABOUT)}},
    "required": [*JUDGE_SCHEMA["required"], "about"]}
#: BRIEF 944: told IN GENERAL TERMS, for any person's page and not his by name
#: (no hub list, no page named); added to `JUDGE_SYSTEM` only for a pair with
#: a person's page, so a pair without one is judged exactly as before.
JUDGE_PERSON_RULE = ("Rule: that two pages concern the same person is not a connection "
                     f"between their subjects. A page marked {PERSON_PAGE_MARK} is about "
                     "that person; a link to it is kept only when the ground says something "
                     "about the PERSON beyond the thing being theirs or done by them: what "
                     "they are like, what they want, a relation to someone, or a standing "
                     "fact about them. Name which in `about`; when the ground says only that "
                     f"the thing is theirs or was done by them, `about` is "
                     f"\"{ABOUT_ONLY_THEIRS}\" and keep is false.")
GROUND_CHARS = 300


def person_pair(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    """BRIEF 944: either page is a person's (`pages.is_person_page`). Pure."""
    return pages.is_person_page(a) or pages.is_person_page(b)


def judge_schema(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    """The pair judgement's schema: 944's with `about` for a person pair,
    else 935b's. Pure."""
    return JUDGE_PERSON_SCHEMA if person_pair(a, b) else JUDGE_SCHEMA


def judge_grounds(store: StoreLike, a: Mapping[str, Any], b: Mapping[str, Any],
                  refs: Sequence[str], *, naming: int = CITES_MAX) -> list[dict[str, Any]]:
    """The rows a pair's link or proposal rests on, as the judgement is shown
    them: `{token, ref, text, on: [page ids holding it]}`; then up to
    `naming` kept rows of each page whose stored words name the other's
    subject. Reads only."""
    text_of = _text_of(store)
    out: list[dict[str, Any]] = []
    named: list[str] = []
    for page, other in ((a, b), (b, a)):
        hits = [str(m["ref"]) for m in pages.members(page, held=pages.HELD_KEPT)
                if not rollup(m["ref"], page) and names_subject(m.get("text"), other)]
        named += hits[-naming:] if naming > 0 else []
    for ref in dict.fromkeys([*(str(r) for r in refs if str(r or "").strip()), *named]):
        on = [str(p["id"]) for p in (a, b) if pages.member(p, ref) is not None]
        m = pages.member(a, ref) or pages.member(b, ref)
        text = text_of(m) if m is not None else ""
        out.append({"token": f"g{len(out) + 1}", "ref": ref, "on": on,
                    "rollup": rollup(ref, a, b),
                    "text": " ".join(str(text).split())[:GROUND_CHARS]})
    return out


def _card_line(page: Mapping[str, Any]) -> str:
    from . import page_cards

    return (f"{page.get('name') or page.get('id')}: "
            f"{page_cards.summary_of(page) or page_cards.gist_of(page) or '(no card yet)'}")


def judge_messages(a: Mapping[str, Any], b: Mapping[str, Any],
                   grounds: Sequence[Mapping[str, Any]], *, card_a: str = "",
                   card_b: str = "") -> list[dict[str, str]]:
    """The pair judgement's prompt: both pages' cards and the grounds, each
    marked with the pages that hold it. Pure."""
    names = {str(a.get("id")): "A", str(b.get("id")): "B"}

    def mark(page: Mapping[str, Any]) -> str:
        return f" {PERSON_PAGE_MARK}" if pages.is_person_page(page) else ""

    body = [f"Page A{mark(a)}: {card_a or _card_line(a)}",
            f"Page B{mark(b)}: {card_b or _card_line(b)}", "", "Grounds:"]
    for g in grounds:
        on = " and ".join(names.get(str(p), str(p)) for p in g.get("on") or ()) or "neither"
        body.append(f"[{g['token']}] (on {on}) {g.get('text') or '(row gone)'}")
    #: BRIEF 944: the person rule before the closing "Reply as JSON." on a
    #: person pair only.
    system = (f"{JUDGE_SYSTEM.removesuffix(' Reply as JSON.')} {JUDGE_PERSON_RULE} "
              "Reply as JSON.") if person_pair(a, b) else JUDGE_SYSTEM
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(body)}]


def judge_verdict(reply: Any, a: Mapping[str, Any], b: Mapping[str, Any],
                  grounds: Sequence[Mapping[str, Any]]) -> tuple[bool, str, list[str]]:
    """The pair judgement's reply read by the writer's rule: `(survives, why,
    refs)`. It survives when kept WITH A REASON on a cited ground shown that
    either page holds (never a roll-up): the judge ruled on whether the
    subjects connect, and code checks only that the support exists (935b).
    Pure."""
    from . import page_cards

    if not isinstance(reply, Mapping):
        return False, "no reply", []
    why = " ".join(str(reply.get("why") or "").split())
    if reply.get("keep") is not True:
        return False, why or "refused", []
    if not why:
        return False, "kept with no reason", []
    if person_pair(a, b):
        #: BRIEF 944: a link to a person's page stands only on a ground that
        #: says something about the person beyond the thing being theirs.
        about = " ".join(str(reply.get("about") or "").split()).lower()
        if about not in PERSON_ABOUT[:-1]:
            return False, (f"kept ({why}) but its ground says {ABOUT_ONLY_THEIRS}"
                           if about == ABOUT_ONLY_THEIRS else
                           f"kept ({why}) naming nothing about the person"), []
    by_token = {str(g["token"]): g for g in grounds}
    raw = [*page_cards._ref_items(reply.get("refs")), why]
    cited = [by_token[t] for t in dict.fromkeys(
        t for i in raw for t in re.findall(r"g\d+", i.lower())) if t in by_token]
    if not cited:
        return False, f"kept ({why}) citing no ground shown", []
    ida, idb = str(a.get("id")), str(b.get("id"))
    for g in cited:
        #: BRIEF 935b: the writer judged that the subjects connect; the code
        #: checks only that the support it cites exists (a row held by
        #: either page, not a day's digest). Item #31: a keep on a ground of
        #: one page was dropped here by a word test the writer was not told of.
        if not g.get("rollup") and {str(p) for p in g.get("on") or ()} & {ida, idb}:
            return True, why, [str(g["ref"]) for g in cited]
    return False, f"kept ({why}) but {NO_SUPPORT_WHY}", [str(g["ref"]) for g in cited]


def stale_twins(held: Mapping[str, Mapping[str, Any]]) -> list[tuple[str, str]]:
    """BRIEF 942 (rider): every (page, other) whose side still holds a link
    the other page withdrew with its ground (`twin_withdrawn`): the sides a
    one-sided `ground_gone` left out of step. Pure."""
    out = []
    for pid in sorted(held):
        page = held[pid]
        if not live(page):
            continue
        for link in page.get("links") or ():
            oid = str(link.get("to")) if isinstance(link, Mapping) else ""
            if oid in held and twin_withdrawn(held[oid], pid, link):
                out.append((pid, oid))
    return out


@interests.one_writer
def withdraw_stale_twins(store: StoreLike, *, now: float) -> int:
    """BRIEF 942 (rider): the catch-up's write: each stale side
    (`stale_twins`) withdrawn as `retract` would at the next link pass, with
    the other side's reason, and its page saved. Returns the sides withdrawn."""
    held = {str(p["id"]): p for p in pages.all_pages(store)}
    done = 0
    for pid, oid in stale_twins(held):
        page, link = held[pid], link_of(held[pid], oid)
        if link is None:
            continue
        why = next((str(x.get("retracted_why") or "")
                    for x in reversed(held[oid].get("retracted_links") or ())
                    if isinstance(x, Mapping) and str(x.get("to")) == pid), "")
        _withdraw_side(page, link, why=why, now=now)
        pages.save_page(store, page, now=now)
        done += 1
    return done


@interests.one_writer
def settle_pair(store: StoreLike, a: str, b: str, *, keep: bool, why: str,
                refs: Sequence[str], rule: str, now: float) -> bool:
    """BRIEF 935 (c): one held link settled by the catch-up's judgement, on
    both page rows AS THEY ARE NOW. Withdrawn: each side moved to
    `retracted_links` (nothing deleted) and ONE `page.link_withdrawn` row with
    `rule`. Kept: each side marked judged with the reason and its cites, and
    ONE `page.link_kept` row. A pair no longer held on either row is
    skipped, so a second run changes nothing. Returns whether it changed."""
    held = {pid: pages.load_page(store, pid) for pid in (a, b)}
    sides = [(held[x], link_of(held[x], y)) for x, y in ((a, b), (b, a)) if held[x]]
    sides = [(page, link) for page, link in sides if link is not None]
    if not sides or (keep and all(link.get("judged") for _, link in sides)):
        return False
    reason = truncate(" ".join(str(why or "").split()), WHY_CHARS)
    for page, link in sides:
        if keep:
            page["links"] = [{**x, "judged": True, "why": reason,
                              "refs": [str(r) for r in refs] or list(x.get("refs") or ())}
                             if x is link else x for x in (page.get("links") or ())]
        else:
            _withdraw_side(page, link, why=reason, now=now)
            page["retracted_links"][-1]["rule"] = rule
        pages.save_page(store, page, now=now)
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_LINK_KEPT if keep else pages.EV_LINK_WITHDRAWN, "page": a,
        "other": b, "why": reason, "refs": [str(r) for r in refs], "rule": rule,
        "via": str(sides[0][1].get("source") or ""), "at": round(float(now), 3),
        "ts": iso(now)}, writer=WRITER)
    return True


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
        #: BRIEF 935a: only a page still linked: its side not gone with a ground.
        if link_of(other, str(page.get("id"))) is None:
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
    "LINK_QUIET_UNDER", "LINK_RAISE", "LINK_STRENGTH", "RELATED_SHOWN", "ROLLUP_KINDS",
    "ROLLUP_PREFIXES", "ROLLUP_WHY", "SHARED_WHY", "SOURCE_SHARED", "SOURCE_VECTOR",
    "cosine", "keep_cites", "keep_pair", "link_of", "live", "nudge_linked", "pair_state",
    "propose", "refresh_related", "refuse_pair", "refused_keeps", "retract", "rollup",
    "rule", "ruling_lines", "ruling_tokens", "shared", "strength", "unfounded",
    "STANDS_OUT_RULE", "drop_proposal_jump", "nearest", "rescreen", "stands_out",
    "withdraw_from", "NOT_LIVE_RULE", "withdraw_not_live",
    "GROUND_GONE_RULE", "ground_gone", "ground_left", "settle_pair", "still_linked",
    "twin_withdrawn", "unjudged_shared",
    "CITES_MAX", "JUDGE_SCHEMA", "NO_SUPPORT_WHY", "RULINGS_MAX",
    "judge_grounds", "judge_messages", "judge_verdict",
    "names_subject", "propose_held",
]
