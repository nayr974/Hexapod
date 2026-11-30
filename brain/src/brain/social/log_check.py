"""BRIEF 715 (c): CHALLENGED, THE FRAME CARRIES THE LOG SEARCH.

11-30 22:24Z, the live session: the robot's unprompted line said "I asked you
straight whether the head wobbles bother you ...". He asked "When did you ask
that?" and the reply named a time and an occasion the record never held ("Just
now, a few minutes ago. You'd just come back from the clinic."); "Show me the
line." got "I asked it out loud"; "There's absolutely nothing in the log about
that." got an answer about another matter (Jon Funk), because nothing in its
prompt said what "that" was or what the log held (brief 715 (d)).

THE RULE: when his turn asks when or where something was said, to be shown
the line, or says the log holds nothing of it (`challenged`), the turn's tail
carries ONE protected section, just above his words: what the robot's recent
lines claimed passed between them, and what the store's search of the live
log (`mind.recount.search`: his words, and its own spoken asking, on the live
session, all days, the transcript's variants read) returned for each, with
the found rows' own times and words. NOTHING FOUND is said as not found: it
cannot find it and may have imagined it; never a time or an occasion the
search did not return.

Read-only. Never raises: a read that fails is no section.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

#: His turn that challenges a recount: when/where was it said or asked, show
#: me the line, the log holds nothing of it, he never said it.
CHALLENGE_RE = re.compile(
    r"\b(?:when|where)\s+(?:did|was|were|have|had)\s+(?:you|I|we|that|this|it)\b"
    r"|\bwhen\s+was\s+that\b"
    r"|\bshow\s+me\s+(?:the|that|where|when)\b"
    r"|\b(?:nothing|no\s+record|not\s+anything)\s+(?:is\s+)?in\s+the\s+(?:log|record|transcript)\b"
    r"|\b(?:log|record|transcript)\s+(?:has|shows|says)\s+nothing\b"
    r"|\bI\s+(?:never|didn'?t|did\s+not)\s+(?:say|said|tell|told|ask|asked|mention)\b"
    r"|\bI\s+don'?t\s+remember\s+(?:saying|telling|asking|you\s+asking)\b"
    r"|\byou\s+never\s+asked\b",
    re.I)
#: How far back its own lines are read for what they claimed.
LINES_BACK = 4
WINDOW_S = 1800.0
FOUND_SHOWN = 2
HEAD = "## What the record holds (you were asked to show it)"
NOT_FOUND = ("NOT FOUND: the live log holds nothing that says this. Say plainly that "
             "you can't find it and may have imagined it. Never name a time, a day or "
             "an occasion for it: the search returned none.")
FOUND_RULE = ("Give only the times and words above; never a time, a day or an "
              "occasion the search did not return.")


def challenged(user_text: Any) -> bool:
    """Does his turn ask when or where something was said, to be shown it,
    or say the record holds nothing of it? PURE."""
    return bool(CHALLENGE_RE.search(str(user_text or "")))


def _recent_lines(store: Any, session_id: str, now: float | None) -> list[Mapping[str, Any]]:
    from mind.common import epoch

    rows = store.query("turns", where={"session_id": session_id, "role": "assistant"},
                       order="id desc", limit=LINES_BACK)
    out = []
    for row in rows or ():
        at = epoch(row.get("ts"))
        if now is not None and at is not None and now - at > WINDOW_S:
            break
        out.append(row)
    return out


def _stamp(row: Mapping[str, Any]) -> str:
    return str(row.get("ts") or "")[:16].replace("T", " ") + "Z"


def block(store: Any, *, session_id: str, user_text: str, now: float | None = None) -> str:
    """The section, or "" when his turn is no challenge, its recent lines
    claim nothing, or the session is not the live one. Never raises."""
    from mind import recount

    if not challenged(user_text) or str(session_id or "") != recount.LIVE_SESSION:
        return ""
    try:
        parts: list[str] = []
        seen: set[tuple[str, str]] = set()
        for row in _recent_lines(store, session_id, now):
            for claim in recount.claims(row.get("text")):
                if (claim.kind, claim.words) in seen:
                    continue
                seen.add((claim.kind, claim.words))
                whose = "he said" if claim.kind == recount.HIS else "you asked him"
                found = recount.search(store, claim, session=session_id, limit=FOUND_SHOWN)
                #: its own line that made the claim is not its ground
                found = [f for f in found if f.get("id") != row.get("id")]
                parts.append(f"Your line “{claim.sentence.strip()}” claims {whose}: "
                             f"“{claim.words}”.")
                if not found:
                    parts.append(NOT_FOUND)
                    continue
                for f in found:
                    who = "He" if claim.kind == recount.HIS else "You"
                    parts.append(f"FOUND, {_stamp(f)} (turn {f.get('id')}): {who} said "
                                 f"“{str(f.get('text') or '').strip()[:240]}”")
                parts.append(FOUND_RULE)
        if not parts:
            return ""
        return "\n".join([HEAD, *parts])
    except Exception:  # noqa: BLE001 - no section is the honest fallback
        log.warning("log_check: the record was not searched", exc_info=True)
        return ""


__all__ = ["CHALLENGE_RE", "HEAD", "NOT_FOUND", "block", "challenged"]
