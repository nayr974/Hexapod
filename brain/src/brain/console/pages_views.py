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
from collections.abc import Mapping
from typing import Any

from mind import interests as mind_interests
from mind import pages as mind_pages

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


def _summary(page: Mapping[str, Any]) -> dict[str, Any]:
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
    return {"view": "pages", "pages": [_summary(p) for p in rows], "last_pass": last,
            "missing": missing}


def _why(member: Mapping[str, Any]) -> str:
    why = WHY_VIA.get(str(member.get("via") or ""), str(member.get("via") or ""))
    words = [str(w) for w in (member.get("words") or ())]
    if words:
        why += " on: " + ", ".join(words)
    if member.get("via_page"):
        why += f" (filed to {member['via_page']}, merged into this page)"
    return why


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
                series.append({"id": led.get("id"), "ts": led.get("ts"), **payload})
                if len(series) >= SERIES_LIMIT:
                    break
    except Exception:  # noqa: BLE001
        log.warning("console: the page series could not be read", exc_info=True)
        missing.append("ledger page.*")
    return {
        "view": "page",
        "summary": _summary(row),
        "page": {k: v for k, v in row.items() if k not in ("members", "unfiled")},
        "members": members,
        "unfiled": [{"ref": ref, "why": why}
                    for ref, why in sorted((row.get("unfiled") or {}).items())],
        "series": series,
        "missing": missing,
    }


__all__ = ["SERIES_LIMIT", "WHY_VIA", "page", "page_state", "pages"]
