"""The topic pages' review page (topics-design-draft 3.8). READ ONLY.

For debugging, and nothing here changes anything (ruling 4): these two
functions read the page rows and the `page.*` ledger series and return what
is there. No function in this module writes, and the console registers GET
routes over it and nothing else (`tests/contract/test_console_pages.py`).

Each landing of the design adds the view of what it built; a key a later
landing fills is absent until then, never invented.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from typing import Any

from mind import interests as mind_interests
from mind import page_cards as mind_cards
from mind import page_links as mind_links
from mind import pages as mind_pages
from mind import position as mind_position
from mind import projects as mind_projects

log = logging.getLogger("brain.console.pages")

#: How a row came to its page, in plain words (3.8: "why each row is there").
WHY_VIA = {
    mind_pages.VIA_KEY: "by key",
    mind_pages.VIA_WRITER: "by the writer, as it was written",
    mind_pages.VIA_MATCHED: "by the matcher",
}
#: The newest rows of a page's own series the page view shows.
SERIES_LIMIT = 400


def page_state(page: Mapping[str, Any]) -> str:
    """`forgotten`, `merged into <id>`, `quiet` (the interest faded) or
    `active`."""
    if page.get("forgotten"):
        return "forgotten"
    if page.get("merged_into"):
        return f"merged into {page['merged_into']}"
    return "quiet" if str(page.get("status") or "") == mind_interests.FADED else "active"


#: BRIEF 561: the three states a page's tie to another can be in, in the
#: list's order, and the page row's member that holds each.
LINK_STATES = (("proposed", "proposals"), ("kept", "links"), ("refused", "refused_links"))
#: BRIEF 937: the states a tie the view does NOT draw as a link is in, in
#: the order one wins over the next: refused, withdrawn (935a's
#: `retracted_links`, or the twin withdrawn with its ground, or the other page
#: no longer live), then still proposed. Only `kept` is a link.
NOT_DRAWN = ("refused", "withdrawn", "proposed")
STANDING_STATES = ("kept", *NOT_DRAWN)


def _retracted(page: Mapping[str, Any], other: str) -> Mapping[str, Any] | None:
    """The newest of this page's `retracted_links` records to `other`."""
    gone = [x for x in (page.get("retracted_links") or ())
            if isinstance(x, Mapping) and str(x.get("to")) == other]
    return gone[-1] if gone else None


def _withdrawn_why(page: Mapping[str, Any], other: str) -> str:
    rec = _retracted(page, other)
    return str(rec.get("retracted_why") or "withdrawn") if rec else ""


def standing(page: Mapping[str, Any],
             others: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, dict[str, str]]:
    """BRIEF 937: `{state: {other page id: why}}` for one page row, each
    other page in ONE state (`STANDING_STATES`): `kept` only while the link
    stands (`page_links.still_linked`, when the other row is in `others`) and
    neither page refused it. Pure."""
    pid = str(page.get("id") or "")
    others = others or {}
    out: dict[str, dict[str, str]] = {state: {} for state in STANDING_STATES}

    def put(state: str, other: Any, why: str) -> None:
        if (isinstance(other, str) and other and other != pid
                and not any(other in found for found in out.values())):
            out[state][other] = why

    for other in page.get("refused_links") or ():
        put("refused", str(other), "refused")
    for oid, row in others.items():
        if pid in (row.get("refused_links") or ()) and mind_links.link_of(page, oid):
            put("refused", oid, f"refused on {oid}'s page")
    for link in page.get("links") or ():
        oid = str(link.get("to") or "") if isinstance(link, Mapping) else ""
        row = others.get(oid)
        if row is None or mind_links.still_linked(page, row):
            put("kept", oid, str(link.get("why") or ""))
        elif not mind_links.live(row):
            put("withdrawn", oid, f"{oid} is {page_state(row)}")
        else:
            put("withdrawn", oid, _withdrawn_why(row, pid) or "withdrawn on the other page")
    for x in page.get("retracted_links") or ():
        oid = str(x.get("to") or "") if isinstance(x, Mapping) else ""
        put("withdrawn", oid, _withdrawn_why(page, oid))
    for x in page.get("proposals") or ():
        if isinstance(x, Mapping):
            put("proposed", str(x.get("to") or ""),
                f"proposed ({x.get('score')}), waiting on the writer")
    return out


def link_counts(page: Mapping[str, Any],
                others: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int]:
    """BRIEF 561: this page's ties, counted. BRIEF 937: `kept` counts the
    links that stand only; proposed, refused and withdrawn are not links."""
    found = standing(page, others)
    return {state: len(found[state]) for state in ("proposed", "kept", "refused", "withdrawn")}


def link_totals(rows: Any) -> dict[str, int]:
    """BRIEF 561: the links over every page, counted as PAIRS: a link is on
    both its pages' rows (`page_links.keep_pair`, `propose_pair`,
    `refuse_pair`), and is one link. BRIEF 937: a pair is in ONE state, the
    first of refused, withdrawn, kept, proposed either page puts it in, so
    `kept` counts the links that stand only."""
    rows = list(rows)
    by_id = {str(p.get("id") or ""): p for p in rows}
    order = ("refused", "withdrawn", "kept", "proposed")
    pairs: dict[frozenset[str], int] = {}
    for page in rows:
        pid = str(page.get("id") or "")
        for state, ids in standing(page, by_id).items():
            for other in ids:
                pair = frozenset((pid, other))
                pairs[pair] = min(pairs.get(pair, len(order)), order.index(state))
    out = {state: 0 for state in ("proposed", "kept", "refused", "withdrawn")}
    for rank in pairs.values():
        out[order[rank]] += 1
    return out


def _summary(page: Mapping[str, Any],
             others: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    counts = dict(page.get("counts") or {})
    return {
        "id": page.get("id"),
        "name": page.get("name"),
        "kind": page.get("kind"),
        "state": page_state(page),
        "strength": page.get("charge"),
        "rows": {k: v for k, v in counts.items() if k != "candidates"},
        "candidates": counts.get("candidates", 0),
        "unfiled": len(page.get("unfiled") or {}),
        "last_touched": page.get("last_touched"),
        "written": page.get("at"),
        #: Landing 3: the card's version and when it was last rewritten.
        "rev": page.get("rev"),
        "card_at": page.get("card_at"),
        "due": mind_cards.wants_card(page, time.time()),
        #: Landing 6: the want to be revised against the bar it must clear,
        #: now, and the events that raised it.
        "want": mind_cards.want(page, time.time()),
        "bar": mind_cards.bar(page, time.time()),
        "jumps": list(page.get("jumps") or ()),
        #: BRIEF 553: the last card attempt: when, `written` or `failed`, and
        #: each call's reason, error, finish reason and reply length.
        "card_try": page.get("card_try"),
        #: Landing 10: the other names the page goes by (the matcher's aliases).
        "names": [str(n) for n in (page.get("names") or ())],
        #: BRIEF 561: the page's links, counted: proposed, kept and refused.
        #: BRIEF 937: kept counts the links that stand only.
        "links": link_counts(page, others),
    }


def pages(store: Any) -> dict[str, Any]:
    """The list: every page with its kind, strength, state and rows by kind,
    ordered by id, and the last filing pass's own outcome."""
    missing: list[str] = []
    rows = mind_pages.all_pages(store)
    if not rows:
        missing.append("mind.page.*")
    last: Any = None
    try:
        got = store.get("state", mind_pages.PASS_STATE)
        last = ((got or {}).get("json") or {}).get("last_pass")
    except Exception:  # noqa: BLE001 - a page shows what it can and says the rest
        log.warning("console: the pages pass row could not be read", exc_info=True)
    if last is None:
        missing.append(mind_pages.PASS_STATE)
    cards: Any = None
    try:
        cards = ((store.get("state", mind_pages.PASS_STATE) or {}).get("json") or {}
                 ).get("last_cards")
    except Exception:  # noqa: BLE001
        log.warning("console: the card pass row could not be read", exc_info=True)
    #: Landing 4: the index section AS IT WOULD BE SEALED NOW (the sealed one
    #: is the prelude's and moves only at boot, the 04:00 boundary and a
    #: re-seal a forget owes), and which pages have a short form for a turn.
    #: 544: through the prelude's own read (`prelude.pages_rows`), so a
    #: forgotten person is left out here exactly as the prefix leaves them out.
    from ..context import blocks as _blocks
    from ..context.prelude import pages_rows

    built = pages_rows(store) or {}
    index = _blocks.render_pages_index(built.get("pages"))
    on_turn = _blocks.pages_on_turn(built.get("pages"), built.get("names"))
    by_id = {str(p.get("id") or ""): p for p in rows}
    return {"view": "pages", "pages": [_summary(p, by_id) for p in rows], "last_pass": last,
            "index": {"text": index, "tokens": _blocks.approx_tokens(index) if index else 0,
                      "budget": _blocks.PAGES_INDEX_BUDGET_TOKENS,
                      "on_turn": [e["id"] for e in on_turn]},
            #: Landing 3: the card leg's own outcome: calls made, pages
            #: written, failed (with the reason) and not reached.
            "last_cards": cards,
            #: BRIEF 561: every page's links, as pairs: proposed, kept, refused.
            "links": link_totals(rows), "missing": missing}


#: The open statuses of a curiosity row (`mind.curiosity.OPEN_STATUSES`).
_ASK_OPEN = ("open", "pursuing")


def ask_statuses(store: Any, page: Mapping[str, Any]) -> dict[str, str]:
    """BRIEF 568: `{key: status}` of the curiosity row each of the page's
    asks armed, read now ("gone" for a row no longer there). A read that
    fails leaves that key out, and the entry shows its own stored status."""
    out: dict[str, str] = {}
    for ask in (page.get("asks") or {}).values():
        key = str((ask or {}).get("key") or "") if isinstance(ask, Mapping) else ""
        if not key:
            continue
        try:
            got = store.get("state", key)
        except Exception:  # noqa: BLE001
            log.warning("console: an asked question's row could not be read", exc_info=True)
            continue
        row = (got or {}).get("json") if isinstance(got, Mapping) else None
        out[key] = str(row.get("status") or "open") if isinstance(row, Mapping) else "gone"
    return out


def _ask_shown(ask: Mapping[str, Any], statuses: Mapping[str, str] | None) -> dict[str, Any]:
    """BRIEF 568: one ask as shown, in step with its row: a question whose
    row is no longer open is never shown on its route (`asked`); its route
    is the row's status."""
    out = dict(ask)
    status = (statuses or {}).get(str(ask.get("key") or "")) or ask.get("status")
    if status:
        out["status"] = status
        if status not in _ASK_OPEN:
            out["route"] = status
    return out


def levels(page: Mapping[str, Any], lines: Mapping[str, str],
           statuses: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Landing 3: the page at every level, with each line's PATH down to the
    rows it rests on. `lines` is `{ref: the row's own line}`. The gist and the
    summary name the known lines they rest on; each known line names its rows.
    `statuses` (brief 568, `ask_statuses`): each asked question's row status
    now, so an archived one is not shown as asked."""
    by_id = {k.get("id"): k for k in (page.get("known") or ()) if isinstance(k, Mapping)}

    def rows_of(refs: Any) -> list[dict[str, Any]]:
        return [{"ref": r, "line": lines.get(r, ""), "gone": not lines.get(r)}
                for r in (refs or ())]

    def lines_of(ids: Any) -> list[dict[str, Any]]:
        return [{"id": i, "text": (by_id.get(i) or {}).get("text"),
                 "struck": i not in by_id} for i in (ids or ())]

    stale = dict(page.get("stale") or {})
    return {
        "written": mind_cards.has_card(page),
        #: BRIEF 576 (ruling b): how a card with no known line is known.
        "standing": str(page.get(mind_cards.CARD_STANDING) or ""),
        "mark": mind_cards.standing_mark(page),
        "gist": {"text": mind_cards.gist_of(page), "as_written": page.get("gist"),
                 "stale": bool(stale.get("gist")), "from": lines_of(page.get("gist_from"))},
        "short": page.get("short") or {},
        "summary": {"text": mind_cards.summary_of(page) or page.get("summary"),
                    "stale": bool(stale.get("summary")),
                    "from": lines_of(page.get("summary_from"))},
        "known": [{"id": k.get("id"), "text": k.get("text"),
                   "line": mind_cards.known_line(k, page), "standing": k.get("standing"),
                   "confirmed": bool(k.get("confirmed")), "as_of": k.get("as_of"),
                   "rows": rows_of(k.get("refs"))}
                  for k in (page.get("known") or ()) if isinstance(k, Mapping)],
        "missing": list(page.get("missing") or ()),
        "unsure": [{"text": u.get("text"), "rows": rows_of(u.get("refs"))}
                   for u in (page.get("unsure") or ()) if isinstance(u, Mapping)],
        "earlier": [{"text": k.get("text"), "as_of": k.get("as_of"),
                     "rows": rows_of(k.get("refs"))}
                    for k in (page.get("earlier") or ()) if isinstance(k, Mapping)],
        "open": list(page.get("open") or ()),
        "doing": list(page.get("doing") or ()),
        #: Landing 7: the digests, each line with its path to its rows; a
        #: stale one says so, one distilled into a longer span says which, and
        #: one retired (no row left under it) says when.
        "digests": [{"id": d.get("id"), "from": d.get("from"), "to": d.get("to"),
                     "stale": bool(d.get("stale")), "merged_into": d.get("merged_into"),
                     #: BRIEF 547: a digest with no row left, retired in code.
                     "retired": d.get("retired_at"),
                     "rows": len(d.get("refs") or ()),
                     "lines": [{"text": line.get("text"), "rows": rows_of(line.get("refs"))}
                               for line in (d.get("lines") or ())
                               if isinstance(line, Mapping)]}
                    for d in (page.get("digests") or ()) if isinstance(d, Mapping)],
        #: Landing 5: the question each gap armed, its route (a lookup first,
        #: then asked of him) and how many nights it has been armed.
        "asks": [_ask_shown(a, statuses) for a in (page.get("asks") or {}).values()
                 if isinstance(a, Mapping)],
        "card": mind_cards.render_card(page) if mind_cards.has_card(page) else [],
        #: BRIEF 961 (e): what was only overheard, APART from the card: its
        #: mark, each item with its row, and how many heard members it holds.
        "overheard": {"mark": mind_cards.OVERHEARD_MARK,
                      "members": len(mind_cards.heard_refs(page)),
                      "cut": page.get(mind_cards.OVERHEARD_CUT) == mind_cards.OVERHEARD_FORM,
                      "items": [{"text": x.get("text"), "when": x.get("when"),
                                 "rows": rows_of([x.get("ref")])}
                                for x in (page.get(mind_cards.OVERHEARD_FIELD) or ())
                                if isinstance(x, Mapping)]},
        #: Landing 10: the other names the page goes by (the one matcher's
        #: aliases), each with the rows it rests on (struck with them).
        "names": [{"name": str(n), "rows": rows_of((page.get("names_from") or {}).get(n))}
                  for n in (page.get("names") or ())],
    }


#: BRIEF 550: what a forgotten page's series rows keep on the review page:
#: not the `ref` (a fact's key is the slug of its words), nor any text.
FORGOTTEN_SERIES_FIELDS = ("event", "page", "other", "at")


def _why(member: Mapping[str, Any]) -> str:
    why = WHY_VIA.get(str(member.get("via") or ""), str(member.get("via") or ""))
    words = [str(w) for w in (member.get("words") or ())]
    if words:
        why += " on: " + ", ".join(words)
    if member.get("via_page"):
        why += f" (filed to {member['via_page']}, merged into this page)"
    return why


def apart_from(store: Any, pid: str, missing: list[str]) -> list[str]:
    """The pages this one is held apart from (3.5), from the interests row's
    `apart` pairs. A read; a failed read is named in `missing`."""
    try:
        state = mind_interests.load(store)
    except Exception:  # noqa: BLE001
        log.warning("console: the interests row could not be read", exc_info=True)
        missing.append("state mind.interests")
        return []
    out = set()
    for pair in state.get(mind_interests.APART_MEMBER) or ():
        ids = [str(x) for x in pair] if isinstance(pair, (list, tuple)) else []
        if len(ids) == 2 and pid in ids:
            out.add(ids[1] if ids[0] == pid else ids[0])
    return sorted(out)


def linked_rows(store: Any, row: Mapping[str, Any], missing: list[str]
                ) -> dict[str, Mapping[str, Any]]:
    """BRIEF 937: the rows of the pages this one holds a link to, read now, so
    a link the other page withdrew is not drawn. A failed read is named in
    `missing` and that link is shown as held here."""
    out: dict[str, Mapping[str, Any]] = {}
    for link in row.get("links") or ():
        oid = str(link.get("to") or "") if isinstance(link, Mapping) else ""
        if not oid or oid in out:
            continue
        try:
            got = mind_pages.load_page(store, oid)
        except Exception:  # noqa: BLE001
            log.warning("console: a linked page could not be read", exc_info=True)
            missing.append(f"page {oid}")
            continue
        out[oid] = got if got is not None else {"id": oid, "forgotten": True}
    return out


def page(store: Any, pid: str) -> dict[str, Any] | None:
    """One page: its row as stored, each member with why it is there, whether
    it is kept or a candidate, its standing and its own line, every unfiling
    with its reason, and the page's own ledger rows. None when no such page."""
    from ..tools.memory import page_member_line

    row = mind_pages.load_page(store, pid)
    if row is None:
        return None
    missing: list[str] = []
    members = []
    for member in mind_pages.members(row):
        try:
            when, line = page_member_line(store, member)
        except Exception:  # noqa: BLE001
            log.warning("console: a page member could not be rendered", exc_info=True)
            when, line = "", ""
        members.append({
            "ref": member.get("ref"), "kind": member.get("kind"),
            "standing": member.get("standing"), "held": member.get("held"),
            "why": _why(member), "at": when or member.get("at"),
            "filed_at": member.get("filed_at"),
            #: "" is a row that is gone or no longer in force: listed, so a
            #: reader sees the page row still names it, and marked.
            "line": line, "gone": not line,
        })
    series: list[dict[str, Any]] = []
    try:
        found = store.query("ledger", where={"source": mind_pages.LEDGER_SOURCE,
                                             "event": list(mind_pages.REVIEW_EVENTS)},
                            order="id desc", limit=4000)
        for led in found:
            payload = led.get("json")
            if isinstance(payload, Mapping) and pid in (payload.get("page"),
                                                        payload.get("other")):
                if row.get("forgotten"):
                    #: BRIEF 550: a forgotten page's rows are listed by id and
                    #: event only: their words (a snapshot, a reason, a card)
                    #: are what he had forgotten.
                    payload = {k: payload.get(k) for k in FORGOTTEN_SERIES_FIELDS
                               if k in payload}
                series.append({"id": led.get("id"), "ts": led.get("ts"), **payload})
                if len(series) >= SERIES_LIMIT:
                    break
    except Exception:  # noqa: BLE001
        log.warning("console: the page series could not be read", exc_info=True)
        missing.append("ledger page.*")
    by_ref = {str(m["ref"]): str(m["line"]) for m in members}
    others = linked_rows(store, row, missing)
    ties = standing(row, others)
    #: BRIEF 937: a refusal's reason is its `page.link_refused` row's.
    when: dict[str, dict[str, Any]] = {}
    for led in series:
        if led.get("event") == mind_pages.EV_LINK_REFUSED and led.get("why"):
            other = led.get("other") if led.get("page") == pid else led.get("page")
            if ties["refused"].get(str(other)) == "refused":
                ties["refused"][str(other)] = f"refused: {led['why']}"
                when[str(other)] = {"rule": "", "at": led.get("ts")}
    for other in ties["withdrawn"]:
        rec = _retracted(row, other) or _retracted(others.get(other) or {}, pid) or {}
        when[other] = {"rule": rec.get("rule") or "", "at": rec.get("retracted_at")}
    #: BRIEF 958 (decision 403): the links that stand, split by the OTHER
    #: page: a person's page (`pages.is_person_page`) is listed apart from
    #: the subjects. Nothing is withdrawn by it: the two lists are the links
    #: that stand, as before. A link whose page could not be read stays a
    #: subject's (it is named in `missing`).
    standing_links = [{**dict(x), "strength_now": round(mind_links.strength(x, time.time()), 4)}
                      for x in (row.get("links") or ())
                      if isinstance(x, Mapping) and str(x.get("to")) in ties["kept"]]
    to_people = [x for x in standing_links
                 if mind_pages.is_person_page(others.get(str(x.get("to"))) or {})]
    page_row = {k: v for k, v in row.items() if k not in ("members", "unfiled")}
    #: BRIEF 937: the page's related list as it stands: kept links only.
    page_row["related"] = [x for x in (row.get("related") or ())
                           if isinstance(x, Mapping) and str(x.get("to")) in ties["kept"]]
    return {
        "view": "page",
        "summary": _summary(row, others),
        "page": page_row,
        #: Landing 3: every level with each line's path, the versions with
        #: their change lists, and this page's last nightly run.
        "levels": levels(row, by_ref, ask_statuses(store, row)),
        #: Landing 8: the links kept (with reason, source and strength now),
        #: and the pages this one is held apart from. BRIEF 937: `kept` is the
        #: links that STAND only (the diagram and the table draw it); a pair
        #: refused, withdrawn or still proposed is not drawn and is listed
        #: under `not_drawn` with its state and reason. BRIEF 958: `kept` is
        #: the links to subjects, `people` the links to people's pages.
        "links": {
            "kept": [x for x in standing_links if x not in to_people],
            "people": to_people,
            "not_drawn": [{"to": other, "state": state, "why": why,
                           "rule": (when.get(other) or {}).get("rule", ""),
                           "at": (when.get(other) or {}).get("at")}
                          for state in NOT_DRAWN for other, why in sorted(ties[state].items())],
            #: BRIEF 548: the interests row's own list (the draft read the
            #: page's newest series rows, which a busy page ran past).
            "apart": apart_from(store, pid, missing),
        },
        #: BRIEF 550: a forgotten page's earlier cards are not shown (each
        #: `page.revised` row holds one whole; nothing is deleted).
        "versions": [] if row.get("forgotten") else [
            {"rev": v.get("rev"), "ts": v.get("ts"), "why": v.get("why"),
             "changes": v.get("changes"), "card": v.get("card")}
            for v in mind_cards.versions(store, pid)],
        "run": row.get("run"),
        #: BRIEF 762 (O1): the position, its reasons with their rows' lines,
        #: and the last formation that wrote nothing.
        "position": mind_position.view(row, by_ref) if not row.get("forgotten") else None,
        #: BRIEF 911 (d): the projects' work on this page, under the card.
        "work": [] if row.get("forgotten") else mind_projects.work_view(row),
        "members": members,
        "unfiled": [{"ref": ref, "why": why}
                    for ref, why in sorted((row.get("unfiled") or {}).items())],
        "series": series,
        "missing": missing,
    }


__all__ = ["LINK_STATES", "NOT_DRAWN", "SERIES_LIMIT", "STANDING_STATES", "WHY_VIA", "levels",
           "link_counts", "link_totals", "linked_rows", "page", "page_state", "pages", "standing"]
