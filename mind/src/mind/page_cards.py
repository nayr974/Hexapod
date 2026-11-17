"""Topic pages: the card, its levels and its versions (design 3.3, 3.7).

The `page_cards` leg, ORDER 62. For each page that gained a row, ONE model
call (`becoming.call_json`, `people.curate`'s shape) is shown the page's rows
with their standings and writes the card. Everything a reader could be misled
by is then done IN CODE:

* a known line that cites no row it was shown is refused and counted
  (`goals.cited`'s rule), and so is one resting only on `heard` or `thought`;
* each kept line is stamped with its standing and "not confirmed" from its
  refs (`stamp`), never by the model;
* the gist and the summary must name the known lines they rest on;
* `short` is CUT from the card, the card's own lines verbatim (`cut_short`);
* a row the writer rules `not_about` is unfiled with its reason, filed as a
  candidate where it says it belongs, and the two pages held `apart`;
* a card that changed keeps its previous version on the ledger (`page.revised`).

Between nights a withdrawn row strikes the lines that cite it at once, with
no model call (`strike`, called by `pages.unfile`).
"""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Mapping, Sequence
from datetime import date as _date
from typing import Any

from . import interests, pages
from .common import (
    DEFAULT_TZ,
    StoreLike,
    append_ledger,
    epoch,
    half_life_scale,
    iso,
    read_state,
    truncate,
)
from .common import write_state as _write_state

log = logging.getLogger("mind.page_cards")

WRITER = pages.WRITER
PASS_EVENT = "page_cards.pass"
CONSUMER = "pages.card"

#: `people.MODEL_TIMEOUT_S` and `MODEL_MAX_TOKENS`: the curator call's own.
MODEL_TIMEOUT_S = 60.0
MODEL_MAX_TOKENS = 500
#: The leg's wall cap (`becoming.FACULTY_TIMEOUT_S`), and how long before it
#: the leg stops STARTING calls. Not a count of pages: the pages it does not
#: reach stay due and go first the next night.
FACULTY_TIMEOUT_S = 900.0
LEG_MARGIN_S = 120.0

#: 3.3's sizes. Bounds on one card's text, not on behaviour.
KNOWN_MAX = 8
MISSING_MAX = 3
UNSURE_MAX = 3
LINE_CHARS = 200
SUMMARY_WORDS = 40
GIST_WORDS = 15
#: 3.9 (a): the writer's input bound, in tokens of rows (chars / 4 here:
#: `mind` has no tokenizer and the bound is a size, not a budget on a turn).
INPUT_TOKENS = 3000
#: 3.3's ladder: `short` is at most about 120 tokens, four known lines.
SHORT_TOKENS = 120
SHORT_KNOWN = 4

#: Which standing a line shows when its refs carry several: the strongest.
_STANDING_RANK = {pages.TOLD: 0, pages.FOUND: 1, pages.SEEN: 2, pages.HEARD: 3,
                  pages.THOUGHT: 4}
NOT_CONFIRMED = "not confirmed"

CARD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "gist": {"type": "string"},
        "gist_from": {"type": "array", "items": {"type": "integer"}},
        "summary": {"type": "string"},
        "summary_from": {"type": "array", "items": {"type": "integer"}},
        "known": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "refs": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "refs"]}},
        "missing": {"type": "array", "items": {"type": "string"}},
        "unsure": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "refs": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "refs"]}},
        "not_about": {"type": "array", "items": {
            "type": "object",
            "properties": {"ref": {"type": "string"}, "reason": {"type": "string"},
                           "belongs_to": {"type": "string"}},
            "required": ["ref", "reason"]}},
        #: 3.3, 3.5: other words this subject goes by. Not required.
        "names": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["gist", "gist_from", "summary", "summary_from", "known", "missing",
                 "unsure", "not_about"],
}

SYSTEM = (
    "You keep one honest page on one subject, for yourself. You are shown the "
    "rows filed under it, each with a token like [r3], how it is known (told: "
    "he said it to me; found: I looked it up; seen: I saw it; heard: only "
    "overheard; thought: my own thinking) and whether it is a candidate (matched "
    "by a word, not yet checked).\n"
    "Write only what the rows say, in the first person.\n"
    f"known: at most {KNOWN_MAX} short lines, each citing in refs the tokens of "
    "the rows it rests on. Never rest a line on heard or thought rows alone.\n"
    f"missing: at most {MISSING_MAX} plain lines of what is not known yet.\n"
    "unsure: where two rows disagree, one line citing both. Do not choose.\n"
    "not_about: every row that is not about this subject, by its token, with "
    "the reason and, if you can say, the subject it belongs to.\n"
    f"summary: at most {SUMMARY_WORDS} words. summary_from: the numbers of the "
    "known lines it rests on (1 is your first known line).\n"
    f"gist: one line of at most {GIST_WORDS} words saying what this is, starting "
    "with its name; never a question. gist_from: the known lines it rests on.\n"
    "names: other words the rows themselves use for this same subject (a "
    "nickname, a short form), if any. Only words a row uses."
)


# ------------------------------------- revision: pressure, not a calendar

#: **3.9 (b): A PAGE NOBODY TOUCHED IS REVISED BY PRESSURE.** Each page has a
#: WANT to be revised and a BAR to clear. The want grows with the time since
#: its last rewrite, faster for a stronger page (its interest strength, its
#: open questions, its live goals), and jumps on an event (`jump`: a cited row
#: withdrawn, a goal on it closing, a proposed link, a linked page rewritten).
#: A rewrite raises the bar, and the raise halves over a week for an active
#: page and eight weeks for a quiet one. A page whose want clears its bar is
#: due. NO COUNT PER NIGHT AND NO WEEKLY JOB: the pool's deadline bounds the
#: night, and what is not reached keeps growing and goes first tomorrow.
#:
#: WORKING VALUES, not measurements. An untouched active page of ordinary
#: strength comes due about two weeks after a rewrite, a quiet one in about
#: four; one event brings an active page forward by several days.
WANT_PER_DAY = 0.1
WANT_PER_OPEN = 0.5
BAR_BASE = 1.0
BAR_RAISE = 2.0
BAR_HL_ACTIVE_S = 7 * 86400.0
BAR_HL_QUIET_S = 56 * 86400.0
JUMP = 1.0


def _quiet(page: Mapping[str, Any]) -> bool:
    return str(page.get("status") or interests.ACTIVE) != interests.ACTIVE


def want(page: Mapping[str, Any], now: float) -> float:
    """The page's want to be revised at `now`. 0.0 before its first card
    (that page is due by `wants_card`'s other arm). Pure."""
    at = epoch(page.get("card_at"))
    if at is None:
        return 0.0
    strength = (1.0 + abs(float(page.get("charge") or 0.0))
                + WANT_PER_OPEN * (len(page.get("open") or ()) + len(page.get("doing") or ())))
    grown = max(0.0, now - at) / 86400.0 * WANT_PER_DAY * strength
    return round(grown + sum(float(j.get("w") or 0.0) for j in (page.get("jumps") or ())
                             if isinstance(j, Mapping)), 4)


def bar(page: Mapping[str, Any], now: float) -> float:
    """The bar the want must clear: its base, plus the last rewrite's raise
    as it has halved since (a week active, eight weeks quiet). Pure."""
    at = epoch(page.get("card_at"))
    if at is None:
        return BAR_BASE
    half_life = BAR_HL_QUIET_S if _quiet(page) else BAR_HL_ACTIVE_S
    return round(BAR_BASE + BAR_RAISE * half_life_scale(half_life, max(0.0, now - at)), 4)


def jump(page: dict[str, Any], why: str, *, now: float, weight: float = JUMP) -> None:
    """An event raises the page's want (3.9 (b)). Kept on the row with its
    reason, so the review page can say why a page came due; cleared by the
    rewrite it brings about."""
    page["jumps"] = [*(j for j in (page.get("jumps") or ()) if isinstance(j, Mapping)),
                     {"at": iso(now), "why": str(why), "w": float(weight)}]


# ------------------------------- revision: what has not been seen again

#: 3.9 (c): a row's kind of fact has a half-life (`people.FACT_HALFLIFE_D`,
#: read from the fact's own key). A row that is not a fact (a turn, a
#: finding, a question's answer) ages as an `event`.
OTHER_ROW_KIND = "event"


def _half_life_d(ref: str) -> float:
    from . import people

    parts = str(ref).split(".")
    kind = parts[2] if len(parts) >= 4 and parts[0] == "fact" else OTHER_ROW_KIND
    return float(people.FACT_HALFLIFE_D.get(kind, people.FACT_HALFLIFE_D[OTHER_ROW_KIND]))


def age(page: dict[str, Any], *, now: float) -> bool:
    """3.9 (c), IN CODE: lower what has not been seen again. A known line
    carries its newest row's day (`as_of`). Past the half-life of its most
    durable row's kind it reads "as of <date>"; past twice that it moves from
    `known` to `earlier` -- kept, read on request (`depth: history`), out of
    the `short` form. A line that is known again (a rewrite cited a newer
    row) leaves `earlier`. NOTHING IS DELETED. Returns whether a line moved
    or changed its reading. No model call."""
    if not has_card(page):
        return False
    known: list[dict[str, Any]] = []
    earlier = [dict(k) for k in (page.get("earlier") or ()) if isinstance(k, Mapping)]
    changed = False
    for line in page.get("known") or ():
        if not isinstance(line, Mapping):
            continue
        line = dict(line)
        at = epoch(line.get("as_of"))
        half_life = max((_half_life_d(r) for r in (line.get("refs") or ())), default=0.0)
        days = (now - at) / 86400.0 if at is not None else 0.0
        shown = bool(half_life) and days > half_life
        if bool(half_life) and days > 2 * half_life:
            earlier.append({**line, "as_of_shown": True, "moved_at": iso(now)})
            changed = True
            continue
        if bool(line.get("as_of_shown")) != shown:
            line["as_of_shown"] = shown
            changed = True
        known.append(line)
    back = {k.get("id") for k in known}
    kept = [k for k in earlier if k.get("id") not in back]
    changed = changed or len(kept) != len(page.get("earlier") or ())
    if not changed:
        return False
    page["known"], page["earlier"] = known, kept
    live = {k.get("id") for k in known}
    stale = dict(page.get("stale") or {})
    if set(page.get("gist_from") or ()) - live:
        stale["gist"] = True
    if set(page.get("summary_from") or ()) - live:
        stale["summary"] = True
    page["stale"] = stale
    page["short"] = cut_short(page)
    return True


# ------------------------------------------------------------- pure pieces


def kid(text: object) -> str:
    """A known line's id: stable while its words are. Pure."""
    flat = " ".join(str(text or "").lower().split())
    return "k" + hashlib.sha256(flat.encode("utf-8")).hexdigest()[:8]


def _day(stamp: object) -> str:
    at = epoch(stamp)
    return iso(at)[:10] if at is not None else ""


def stamp(line: dict[str, Any], page: Mapping[str, Any]) -> dict[str, Any] | None:
    """Stamp one line from its refs, in code: the refs still on the page, the
    strongest standing among the knowable ones, `confirmed` (two independent
    knowable rows: another standing, or another day), and `as_of` (its newest
    row's day). None when no knowable row is left under it. Pure."""
    by_ref = {m["ref"]: m for m in pages.members(page)}
    refs = [r for r in (line.get("refs") or ()) if r in by_ref]
    knowable = [by_ref[r] for r in refs if by_ref[r].get("standing") in pages.KNOWABLE]
    if not knowable:
        return None
    sources = {(m.get("standing"), _day(m.get("at"))) for m in knowable}
    days = sorted(d for d in (_day(m.get("at")) for m in knowable) if d)
    return {"id": line.get("id") or kid(line.get("text")), "text": str(line.get("text") or ""),
            "refs": refs, "as_of_shown": bool(line.get("as_of_shown")),
            "standing": min((str(m.get("standing")) for m in knowable),
                            key=lambda s: _STANDING_RANK.get(s, 9)),
            "confirmed": len(sources) >= 2, "as_of": days[-1] if days else ""}


def known_line(line: Mapping[str, Any], page: Mapping[str, Any]) -> str:
    """One known line as every level renders it: its words, how it is known,
    and "not confirmed" for a single-source line about a person. The `short`
    form and the card both call this, so they cannot differ. Pure."""
    marks = [str(line.get("standing") or "")]
    if str(page.get("kind") or "") == interests.KIND_PERSON and not line.get("confirmed"):
        marks.append(NOT_CONFIRMED)
    if line.get("as_of_shown"):
        marks.append(f"as of {line.get('as_of')}")
    return f"{line.get('text')} ({', '.join(m for m in marks if m)})"


def gist_of(page: Mapping[str, Any]) -> str:
    """The page's one line. The written gist while it stands; when it is
    stale (a line it rested on was struck) or was never written, the first
    surviving known line; with no known line, the name alone. Pure."""
    name = str(page.get("name") or page.get("id") or "")
    gist = " ".join(str(page.get("gist") or "").split())
    if gist and not (page.get("stale") or {}).get("gist"):
        return gist
    known = [k for k in (page.get("known") or ()) if isinstance(k, Mapping)]
    return f"{name}: {known[0].get('text')}" if known else name


def summary_of(page: Mapping[str, Any]) -> str:
    if (page.get("stale") or {}).get("summary"):
        return ""
    return " ".join(str(page.get("summary") or "").split())


def _tokens(text: str) -> int:
    return (len(text) + 3) // 4


def cut_short(page: Mapping[str, Any]) -> dict[str, Any]:
    """The `short` level, CUT FROM THE CARD BY CODE: the summary, up to
    `SHORT_KNOWN` known lines and one missing line, each the card's own line
    verbatim, each added only while the whole stays inside `SHORT_TOKENS`.
    Pure."""
    out: dict[str, Any] = {"summary": "", "known": [], "missing": ""}
    spent = 0
    summary = summary_of(page)
    if summary and _tokens(summary) <= SHORT_TOKENS:
        out["summary"], spent = summary, _tokens(summary)
    for line in list(page.get("known") or ())[:SHORT_KNOWN]:
        text = known_line(line, page)
        if spent + _tokens(text) > SHORT_TOKENS:
            break
        out["known"].append(text)
        spent += _tokens(text)
    missing = [str(m) for m in (page.get("missing") or ()) if str(m).strip()]
    if missing and spent + _tokens(missing[0]) <= SHORT_TOKENS:
        out["missing"] = missing[0]
    return out


def card_view(page: Mapping[str, Any]) -> dict[str, Any]:
    """The card's own lines, as a version keeps them and as two cards are
    compared. Pure."""
    return {"gist": str(page.get("gist") or ""), "summary": str(page.get("summary") or ""),
            "known": [{"id": k.get("id"), "text": k.get("text"), "refs": list(k.get("refs") or ()),
                       "standing": k.get("standing"), "confirmed": bool(k.get("confirmed"))}
                      for k in (page.get("known") or ()) if isinstance(k, Mapping)],
            "missing": [str(m) for m in (page.get("missing") or ())],
            "unsure": [{"text": u.get("text"), "refs": list(u.get("refs") or ())}
                       for u in (page.get("unsure") or ()) if isinstance(u, Mapping)],
            "earlier": [{"text": k.get("text"), "refs": list(k.get("refs") or ())}
                        for k in (page.get("earlier") or ()) if isinstance(k, Mapping)]}


def changes(old: Mapping[str, Any], new: Mapping[str, Any]) -> dict[str, Any]:
    """The change list between two card views, computed in code. Empty when
    no line changed. Pure."""
    def texts(view: Mapping[str, Any], member: str) -> list[str]:
        return [str(x.get("text") if isinstance(x, Mapping) else x)
                for x in (view.get(member) or ())]

    out: dict[str, Any] = {}
    for member in ("known", "missing", "unsure", "earlier"):
        was, now = texts(old, member), texts(new, member)
        added = [t for t in now if t not in was]
        removed = [t for t in was if t not in now]
        if added:
            out[f"{member}_added"] = added
        if removed:
            out[f"{member}_removed"] = removed
    for member in ("gist", "summary"):
        if str(old.get(member) or "") != str(new.get(member) or ""):
            out[member] = {"was": old.get(member) or "", "now": new.get(member) or ""}
    was_marks = {k.get("id"): (k.get("standing"), k.get("confirmed"), tuple(k.get("refs") or ()))
                 for k in (old.get("known") or ())}
    restamped = [k.get("text") for k in (new.get("known") or ())
                 if k.get("id") in was_marks and was_marks[k.get("id")]
                 != (k.get("standing"), k.get("confirmed"), tuple(k.get("refs") or ()))]
    if restamped:
        out["restamped"] = restamped
    return out


def has_card(page: Mapping[str, Any]) -> bool:
    return bool(page.get("card_at"))


def render_card(page: Mapping[str, Any], *, related: bool = True) -> list[str]:
    """The `card` level as lines: the gist, the summary, each known line with
    how it is known, what is missing, what is unsure, what is open and being
    done, and up to three kept links as "name: reason" (3.4). Pure; the
    card's own stored lines, never recomposed."""
    lines = [gist_of(page)]
    summary = summary_of(page)
    if summary:
        lines.append(summary)
    known = [k for k in (page.get("known") or ()) if isinstance(k, Mapping)]
    lines += [f"Known: {known_line(k, page)}" for k in known]
    lines += [f"Not known yet: {m}" for m in (page.get("missing") or ()) if str(m).strip()]
    lines += [f"Unsure: {u.get('text')}" for u in (page.get("unsure") or ())
              if isinstance(u, Mapping)]
    lines += [f"Open: {o.get('text')}" for o in (page.get("open") or ())
              if isinstance(o, Mapping)]
    lines += [f"Doing: {d.get('text')}" for d in (page.get("doing") or ())
              if isinstance(d, Mapping)]
    if related:
        lines += [f"Related: {r.get('name')}: {r.get('why')}"
                  for r in (page.get("related") or ()) if isinstance(r, Mapping)]
    return [line for line in lines if line]


#: 3.3's ladder: the `history` level is up to about 3,000 tokens.
HISTORY_TOKENS = 3000


def history_lines(store: StoreLike, page: Mapping[str, Any], *, since: str | None = None,
                  budget: int = HISTORY_TOKENS) -> tuple[list[str], int]:
    """The `history` level: the earlier lines (what has not been seen again),
    the dated digests, and each version's change list, newest first, inside
    `budget` tokens. `(lines, how many the budget left out)`. Everything here
    is stored text: nothing is composed."""
    lines = [f"Earlier (as of {k.get('as_of')}): {k.get('text')}"
             for k in (page.get("earlier") or ()) if isinstance(k, Mapping)]
    for digest in reversed([d for d in (page.get("digests") or ()) if isinstance(d, Mapping)]):
        span = f"{digest.get('from')} to {digest.get('to')}"
        mark = " (a row it cites was withdrawn)" if digest.get("stale") else ""
        lines += [f"From {span}{mark}: {entry.get('text')}"
                  for entry in (digest.get("lines") or ()) if isinstance(entry, Mapping)]
    for version in versions(store, str(page.get("id")), since=since):
        when = str(version.get("ts") or "")[:10]
        diff = version.get("changes") if isinstance(version.get("changes"), Mapping) else {}
        for name, value in diff.items():
            if isinstance(value, list):
                lines += [f"Changed {when} ({name.replace('_', ' ')}): {text}"
                          for text in value]
            elif isinstance(value, Mapping):
                lines.append(f"Changed {when} ({name}): was \"{value.get('was')}\"")
    kept: list[str] = []
    spent = 0
    for line in lines:
        cost = _tokens(line)
        if spent + cost > budget:
            break
        kept.append(line)
        spent += cost
    return kept, len(lines) - len(kept)


CARD_FOR_HEADER = "What you already keep on it (your page):"


def card_for(store: StoreLike, subject: object, *, header: str = CARD_FOR_HEADER) -> str:
    """3.6: the card of the page `subject` is on, as text for a pass that is
    working on that subject (an inner-life mull, a goal's step), or "" when
    it is on no page, the page is a tombstone, or its card is not written.
    A READ of two or three state rows; never raises; call it off the loop."""
    try:
        page = pages.lookup(store, subject)
        if page is None or page.get("forgotten") or not has_card(page):
            return ""
        return "\n".join([header, *(f"  {line}" for line in render_card(page))])
    except Exception:  # noqa: BLE001 - a pass is never worth a failed read
        log.warning("page_cards: the card could not be read for a pass", exc_info=True)
        return ""


# ----------------------------------------------------------------- strikes


def strike(page: dict[str, Any], ref: str) -> bool:
    """A row left the page: strike it from every line that cites it, in
    code, at once. A known line with no knowable row left is retired; one
    with rows left is re-stamped. A gist or summary resting on a retired line
    is marked stale (`gist_of` then falls back to a surviving line). `short`
    is re-cut. Returns whether the card changed. No model call."""
    if not has_card(page):
        return False
    kept: list[dict[str, Any]] = []
    retired: list[str] = []
    changed = False
    for line in page.get("known") or ():
        if not isinstance(line, Mapping) or ref not in (line.get("refs") or ()):
            kept.append(dict(line))
            continue
        changed = True
        again = stamp({**line, "refs": [r for r in line["refs"] if r != ref]}, page)
        if again is None:
            retired.append(str(line.get("id") or ""))
        else:
            kept.append({**line, **again})
    unsure = [u for u in (page.get("unsure") or ())
              if isinstance(u, Mapping) and ref not in (u.get("refs") or ())]
    changed = changed or len(unsure) != len(page.get("unsure") or ())
    earlier = []
    for line in page.get("earlier") or ():
        if isinstance(line, Mapping) and ref in (line.get("refs") or ()):
            changed = True
            again = stamp({**line, "refs": [r for r in line["refs"] if r != ref]}, page)
            if again is not None:
                earlier.append({**line, **again, "as_of_shown": True})
        elif isinstance(line, Mapping):
            earlier.append(dict(line))
    for digest in page.get("digests") or ():
        if isinstance(digest, dict) and ref in (digest.get("refs") or ()):
            #: 3.9 (a): marked stale in code, distilled again at the next write.
            digest["refs"] = [r for r in digest["refs"] if r != ref]
            digest["lines"] = [{**line, "refs": [r for r in (line.get("refs") or ())
                                                 if r != ref]}
                               for line in (digest.get("lines") or ())
                               if isinstance(line, Mapping)]
            if not digest.get("merged_into"):
                digest["stale"] = True
                changed = True
    if not changed:
        return False
    page["known"], page["unsure"], page["earlier"] = kept, unsure, earlier
    stale = dict(page.get("stale") or {})
    if set(retired) & set(page.get("gist_from") or ()):
        stale["gist"] = True
    if set(retired) & set(page.get("summary_from") or ()):
        stale["summary"] = True
    page["stale"] = stale
    page["short"] = cut_short(page)
    #: 3.9 (b): a cited row withdrawn or replaced raises the want.
    jump(page, "a cited row left the page", now=epoch(page.get("card_at")) or 0.0)
    return True


def record_version(store: StoreLike, page: dict[str, Any], old: Mapping[str, Any], *,
                   now: float, why: str) -> bool:
    """A card that changed keeps its previous version: ONE `page.revised` row
    holding the card as it was, whole, and the change list. A rewrite that
    changed no line writes nothing."""
    diff = changes(old, card_view(page))
    if not diff:
        return False
    rev = int(page.get("rev") or 0)
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_REVISED, "page": str(page["id"]), "rev": rev, "why": why,
        "card": dict(old), "changes": diff, "at": round(float(now), 3), "ts": iso(now)},
        writer=WRITER)
    page["rev"] = rev + 1
    page["revised_at"] = iso(now)
    return True


def versions(store: StoreLike, pid: str, *, since: str | None = None,
             limit: int = 2000) -> list[dict[str, Any]]:
    """The page's `page.revised` rows, newest first, on or after `since`
    (a `YYYY-MM-DD` date). Never raises."""
    try:
        rows = store.query("ledger", where={"source": pages.LEDGER_SOURCE,
                                            "event": pages.EV_REVISED},
                           order="id desc", limit=limit)
    except Exception:  # noqa: BLE001
        log.warning("page_cards: the versions could not be read", exc_info=True)
        return []
    out = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("page") != pid:
            continue
        ts = str(payload.get("ts") or row.get("ts") or "")
        if since and ts[:10] < since:
            continue
        out.append({**payload, "ledger_id": row.get("id")})
    return out


# ------------------------------------------------ digests in layers (3.9 a)

#: **3.9 (a): MORE ROWS THAN ONE CALL CAN HOLD.** The writer's input has a
#: bound (`INPUT_TOKENS`). Past it, the OLDEST SPAN of rows is distilled once
#: into a dated digest kept on the page: one call shown that span's rows,
#: every line citing its rows, an uncited line refused. From then on the
#: writer is shown the digests, the rows newer than them, and the rows its
#: known lines cite. When the digests themselves pass the bound, the oldest
#: are distilled into one of a longer span, the same way. NO ROW IS DROPPED
#: AT ANY LAYER: a digested row is still a member of the page, still read at
#: `depth: rows`, and a digest line still names the rows under it. A digest
#: one of whose rows is withdrawn is marked stale in code (`strike`) and
#: distilled again at the page's next write.
DIGEST_CONSUMER = "pages.digest"
DIGEST_LINES_MAX = 8
#: One span is half the bound, so what is left after it fits one call.
SPAN_TOKENS = INPUT_TOKENS // 2

DIGEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"lines": {"type": "array", "items": {
        "type": "object",
        "properties": {"text": {"type": "string"},
                       "refs": {"type": "array", "items": {"type": "string"}}},
        "required": ["text", "refs"]}}},
    "required": ["lines"],
}

DIGEST_SYSTEM = (
    "You keep one honest page on one subject, for yourself. These are older "
    "rows filed under it, each with a token like [r3]. Distil them into at most "
    f"{DIGEST_LINES_MAX} short lines in the first person that keep what they say. "
    "Every line cites in refs the tokens of the rows it rests on. Add nothing "
    "the rows do not say. Where two rows disagree, keep both in one line."
)


def live_digests(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The digests in force (not distilled into a longer one), oldest first."""
    found = [d for d in (page.get("digests") or ())
             if isinstance(d, dict) and not d.get("merged_into")]
    return sorted(found, key=lambda d: (str(d.get("from") or ""), str(d.get("id") or "")))


def digested_refs(page: Mapping[str, Any]) -> set[str]:
    return {str(r) for d in live_digests(page) for r in (d.get("refs") or ())}


def digest_tokens(page: Mapping[str, Any]) -> dict[str, list[str]]:
    """`{token: the rows under it}` for every live digest line (`d2.1`): a
    card line that cites a digest line rests on that line's rows. Pure."""
    out: dict[str, list[str]] = {}
    for n, digest in enumerate(live_digests(page), 1):
        for i, line in enumerate(digest.get("lines") or (), 1):
            if isinstance(line, Mapping) and line.get("refs"):
                out[f"d{n}.{i}"] = [str(r) for r in line["refs"]]
    return out


def digest_lines_shown(page: Mapping[str, Any]) -> list[str]:
    """The live digests as the card writer is shown them."""
    out: list[str] = []
    for n, digest in enumerate(live_digests(page), 1):
        for i, line in enumerate(digest.get("lines") or (), 1):
            if isinstance(line, Mapping) and line.get("refs"):
                out.append(f"[d{n}.{i}] (digest, {digest.get('from')} to {digest.get('to')}) "
                           f"{line.get('text')}")
    return out


def all_rows(store: StoreLike, page: Mapping[str, Any], *, day: str) -> list[dict[str, Any]]:
    """Every member that still renders, in filing order, each `{ref, kind,
    when, standing, held, text}`. Unbounded: the bound is the caller's."""
    rows = []
    for m in pages.members(page):
        when, text = pages.member_text(store, m, day=day)
        if text:
            rows.append({"ref": m["ref"], "kind": m.get("kind"), "when": when,
                         "standing": m.get("standing"),
                         "held": m.get("held") or pages.HELD_KEPT,
                         "text": truncate(" ".join(text.split()), 400)})
    return rows


def _row_cost(row: Mapping[str, Any]) -> int:
    return _tokens(str(row.get("text") or "")) + 8


def digest_span(page: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
                ) -> dict[str, Any] | None:
    """What to distil tonight, or None. In order: a STALE digest (its rows,
    again); the oldest span of rows no digest holds, when those rows pass the
    bound; the two oldest digests, when the digests pass it. `{kind, rows,
    replaces}`: `rows` are what the call is shown, each with the row refs
    under it (`refs`). Pure."""
    by_ref = {str(r["ref"]): r for r in rows}
    live = live_digests(page)
    stale = next((d for d in live if d.get("stale")), None)
    if stale is not None:
        again = [dict(by_ref[r], refs=[r]) for r in (stale.get("refs") or ()) if r in by_ref]
        return {"kind": "again", "rows": again, "replaces": [str(stale.get("id"))]}
    cited = {r for k in (page.get("known") or ()) if isinstance(k, Mapping)
             for r in (k.get("refs") or ())}
    held = digested_refs(page)
    free = sorted((r for r in rows if r["ref"] not in held and r["ref"] not in cited
                   and r.get("held") != pages.HELD_CANDIDATE),
                  key=lambda r: str(r["when"]))
    if sum(_row_cost(r) for r in free) > INPUT_TOKENS:
        span, spent = [], 0
        for row in free:
            if span and spent + _row_cost(row) > SPAN_TOKENS:
                break
            span.append(dict(row, refs=[row["ref"]]))
            spent += _row_cost(row)
        return {"kind": "rows", "rows": span, "replaces": []}
    lines = digest_lines_shown(page)
    if len(live) >= 2 and sum(_tokens(x) for x in lines) > INPUT_TOKENS:
        oldest = live[:2]
        merged = [{"ref": f"{d.get('id')}#{i}", "kind": "digest", "standing": "",
                   "held": pages.HELD_KEPT, "when": d.get("to"),
                   "text": str(line.get("text") or ""), "refs": list(line.get("refs") or ())}
                  for d in oldest for i, line in enumerate(d.get("lines") or (), 1)
                  if isinstance(line, Mapping) and line.get("refs")]
        return {"kind": "digests", "rows": merged,
                "replaces": [str(d.get("id")) for d in oldest]}
    return None


def digest_messages(page: Mapping[str, Any], span: Sequence[Mapping[str, Any]]
                    ) -> list[dict[str, str]]:
    body = [f"Page: {page.get('name')} ({page.get('kind')})", "", "Rows:"]
    for n, row in enumerate(span, 1):
        mark = f"{row.get('standing')}, " if row.get("standing") else ""
        body.append(f"[r{n}] ({mark}{row.get('kind')}, {str(row.get('when') or '')[:10]}) "
                    f"{row.get('text')}")
    return [{"role": "system", "content": DIGEST_SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


def apply_digest(page: dict[str, Any], reply: Mapping[str, Any], plan: Mapping[str, Any], *,
                 now: float) -> dict[str, int]:
    """One digest reply, applied to the page dict: each line kept only when
    it cites a row it was shown (the rule at every layer), the digest dated
    by its rows, and the digests it replaces marked. No row is touched and
    none leaves the page. Returns `{lines, refused}`."""
    span = list(plan.get("rows") or ())
    under = {f"r{n}": [str(r) for r in (row.get("refs") or ())]
             for n, row in enumerate(span, 1)}
    lines: list[dict[str, Any]] = []
    refused = 0
    for item in reply.get("lines") or ():
        if not isinstance(item, Mapping) or not str(item.get("text") or "").strip():
            continue
        refs = _cited(item.get("refs"), under)
        if not refs:
            refused += 1
            continue
        if len(lines) < DIGEST_LINES_MAX:
            lines.append({"text": truncate(" ".join(str(item["text"]).split()), LINE_CHARS),
                          "refs": refs})
    if not lines:
        return {"lines": 0, "refused": refused}
    days = sorted(d for d in (_day(row.get("when")) for row in span) if d)
    replaced = set(plan.get("replaces") or ())
    old = [d for d in (page.get("digests") or ()) if isinstance(d, dict)]
    spans = [d for d in old if str(d.get("id")) in replaced]
    seq = int(page.get("digest_seq") or 0) + 1
    made = {"id": f"g{seq}", "at": iso(now), "lines": lines, "stale": False,
            "from": min([str(d.get("from")) for d in spans if d.get("from")] + days[:1],
                        default=""),
            "to": max([str(d.get("to")) for d in spans if d.get("to")] + days[-1:],
                      default=""),
            #: EVERY row of the span, cited by a line or not: none is dropped,
            #: and none is shown raw to the card writer again.
            "refs": sorted({r for row in span for r in (row.get("refs") or ())})}
    for digest in spans:
        digest["merged_into"] = made["id"]
        digest["stale"] = False
    page["digests"] = [*old, made]
    page["digest_seq"] = seq
    return {"lines": len(lines), "refused": refused}


# ------------------------------------------------------- what the call sees


def rows_shown(store: StoreLike, page: Mapping[str, Any], *, day: str
               ) -> list[dict[str, Any]]:
    """The page's rows as the writer is shown them: each `{token, ref, kind,
    standing, held, when, text}`, in filing order, tokens `r1`.. for this
    call. Inside `INPUT_TOKENS`: when the page holds more, the rows its
    current known lines cite are kept and the rest are taken newest first
    (3.9 (a); the older span is the digests', landing 7). A row that is gone
    or not in force is not shown."""
    cited = {r for k in (page.get("known") or ()) if isinstance(k, Mapping)
             for r in (k.get("refs") or ())}
    #: 3.9 (a): a row a digest holds is shown as its digest line, not raw,
    #: unless a known line cites it.
    held = digested_refs(page)
    rows = [r for r in all_rows(store, page, day=day)
            if r["ref"] in cited or r["ref"] not in held]
    budget = INPUT_TOKENS
    keep: set[str] = set()
    for row in [r for r in rows if r["ref"] in cited] + sorted(
            (r for r in rows if r["ref"] not in cited),
            key=lambda r: str(r["when"]), reverse=True):
        cost = _tokens(row["text"]) + 8
        if cost > budget and keep:
            continue
        keep.add(row["ref"])
        budget -= cost
    shown = [r for r in rows if r["ref"] in keep]
    for n, row in enumerate(shown, 1):
        row["token"] = f"r{n}"
    return shown


def card_messages(page: Mapping[str, Any], shown: Sequence[Mapping[str, Any]],
                  extra: Sequence[str] = ()) -> list[dict[str, str]]:
    """The one call's prompt. `extra` is what a later part of the design adds
    (digests, proposed links), already rendered."""
    body = [f"Page: {page.get('name')} ({page.get('kind')})"]
    if has_card(page):
        body += ["", "The card as it stands:", *(f"  {line}" for line in render_card(page))]
    body += ["", "Rows:"]
    for row in shown:
        mark = ", candidate" if row["held"] == pages.HELD_CANDIDATE else ""
        body.append(f"[{row['token']}] ({row['standing']}, {row['kind']}{mark}"
                    f"{', ' + str(row['when'])[:10] if row['when'] else ''}) {row['text']}")
    body += list(extra)
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


# ---------------------------------------------------------- reading a reply


def _cited(raw: object, by_token: Mapping[str, Any]) -> list[str]:
    """`goals.cited`'s rule: only a token the call was SHOWN is a citation.
    A token stands for one row, or (a digest line's token) for the rows under
    that line."""
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    out: list[str] = []
    for token in raw if isinstance(raw, Sequence) else ():
        key = str(token or "").strip().strip("[]()`'\"").lower()
        found = by_token.get(key)
        for ref in ([found] if isinstance(found, str) else list(found or ())):
            if ref and ref not in out:
                out.append(ref)
    return out


def _words(text: object, limit: int) -> str:
    return " ".join(" ".join(str(text or "").split()).split()[:limit])


def read_reply(page: Mapping[str, Any], reply: Mapping[str, Any],
               shown: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    """The reply as card fields, every rule applied in code, and the counts
    of what was refused. Pure; touches nothing."""
    by_token: dict[str, Any] = {str(r["token"]): str(r["ref"]) for r in shown}
    #: 3.9 (a): "a card line cites rows or digest lines".
    by_token.update(digest_tokens(page))
    counts = {"lines_uncited": 0, "lines_unknowable": 0, "gist_refused": 0,
              "summary_refused": 0, "unsure_refused": 0}
    known: list[dict[str, Any]] = []
    index: dict[int, str] = {}
    for n, item in enumerate(reply.get("known") or (), 1):
        if not isinstance(item, Mapping) or not str(item.get("text") or "").strip():
            continue
        refs = _cited(item.get("refs"), by_token)
        if not refs:
            counts["lines_uncited"] += 1
            continue
        text = truncate(" ".join(str(item["text"]).split()), LINE_CHARS)
        line = stamp({"text": text, "refs": refs}, page)
        if line is None:
            counts["lines_unknowable"] += 1
            continue
        if len(known) < KNOWN_MAX and line["id"] not in {k["id"] for k in known}:
            known.append(line)
            index[n] = line["id"]

    def rests_on(raw: object) -> list[str]:
        out = []
        for value in raw if isinstance(raw, Sequence) and not isinstance(raw, str) else ():
            try:
                found = index.get(int(value))
            except (TypeError, ValueError):
                continue
            if found and found not in out:
                out.append(found)
        return out

    gist, gist_from = _words(reply.get("gist"), GIST_WORDS), rests_on(reply.get("gist_from"))
    if gist and (not gist_from or gist.endswith("?")):
        counts["gist_refused"] += 1
        gist, gist_from = "", []
    summary = _words(reply.get("summary"), SUMMARY_WORDS)
    summary_from = rests_on(reply.get("summary_from"))
    if summary and not summary_from:
        counts["summary_refused"] += 1
        summary, summary_from = "", []
    unsure = []
    for item in reply.get("unsure") or ():
        refs = _cited(item.get("refs"), by_token) if isinstance(item, Mapping) else []
        if len(refs) < 2 or not str(item.get("text") or "").strip():
            counts["unsure_refused"] += 1
            continue
        if len(unsure) < UNSURE_MAX:
            unsure.append({"text": truncate(" ".join(str(item["text"]).split()), LINE_CHARS),
                           "refs": refs})
    missing = [truncate(" ".join(str(m).split()), LINE_CHARS)
               for m in (reply.get("missing") or ()) if str(m or "").strip()][:MISSING_MAX]
    return ({"gist": gist, "gist_from": gist_from, "summary": summary,
             "summary_from": summary_from, "known": known, "missing": missing,
             "unsure": unsure}, counts)


#: 3.5: how many other names one page keeps. A bound on a list of words.
NAMES_MAX = 4
NAME_WORDS = 4


def accept_names(store: StoreLike | None, state: Mapping[str, Any], page: Mapping[str, Any],
                 raw: object, shown: Sequence[Mapping[str, Any]],
                 lexicon: Any = None) -> tuple[list[str], int]:
    """The writer's `names` for this page, each admitted only when (a) it is
    a short name and not a sentence, a task, his own name or the robot's
    workings (`interests.is_subject`); (b) EVERY content word of it is in a
    knowable row the call was shown, so an alias rests on rows like every
    other line; (c) it is not the page's own name; and (d) no OTHER page
    already goes by it -- an alias must never join two pages. Aliases are the
    risk the design leaves for last (section 7): a name that fails any of
    these is refused and counted. `(names, refused)`. Pure but for (d)."""
    from . import subject as _subject

    said = _subject.union(*(_subject.words(r.get("text")) for r in shown
                            if r.get("standing") in pages.KNOWABLE))
    own = frozenset(_subject.words(page.get("name")))
    here = str(page.get("id") or "")
    kept: list[str] = []
    refused = 0
    for item in raw if isinstance(raw, Sequence) and not isinstance(raw, str) else ():
        name = " ".join(str(item or "").split())
        mine = frozenset(_subject.words(name))
        other = pages.resolve_entry(state, subject=name, lexicon=lexicon) if mine else None
        if (not mine or len(name.split()) > NAME_WORDS or not interests.is_subject(name)
                or mine == own or not mine <= frozenset(said)
                or (other is not None and str(other.get(interests.ID_FIELD) or "") != here)):
            refused += 1
            continue
        if name.lower() not in [k.lower() for k in kept] and len(kept) < NAMES_MAX:
            kept.append(name)
    del store
    return kept, refused


def keyed_to(page: Mapping[str, Any], m: Mapping[str, Any]) -> bool:
    """Did this row come to this page by a key that NAMES the page (a
    `fact.<who>` row on `<who>`'s page, the person's own record)? Such a row
    stands until it is withdrawn (3.5); the writer cannot rule it out."""
    if m.get("kind") == pages.K_PERSON:
        return True
    return m.get("kind") == pages.K_FACT and pages.fact_who(m.get("ref")) == page.get("id")


# ------------------------------------------------- applying one page's reply


def _apart(store: StoreLike, state: dict[str, Any], a: str, b: str, *, now: float) -> bool:
    pair = sorted((a, b))
    held = [sorted(str(x) for x in p) for p in (state.get(interests.APART_MEMBER) or ())
            if isinstance(p, (list, tuple))]
    if not all(pair) or pair[0] == pair[1] or pair in held:
        return False
    state[interests.APART_MEMBER] = [*held, pair]
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_APART, "page": pair[0], "other": pair[1],
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True


def _belongs(store: StoreLike, state: dict[str, Any], page: Mapping[str, Any],
             m: Mapping[str, Any], belongs: str, *, now: float, forgotten: set[str],
             lexicon: Any) -> tuple[dict[str, Any] | None, bool]:
    """The interest entry a ruled-out row is said to belong to: an existing
    page's, an entry wrongly merged into this page (un-merged: that is the
    one way a wrong merge is undone, 3.5), or a new one minted under the
    usual refusal. `(entry, whether the interests row changed)`."""
    here = str(page.get("id") or "")
    for entry in interests.entries(state, status=None):
        if not entry.get(interests.MERGED_INTO_FIELD):
            continue
        target = interests._merged_target(state, entry)
        if str(target.get(interests.ID_FIELD) or "") == here and interests.same_subject(
                belongs, entry.get("topic"), lexicon):
            for name in (interests.MERGED_INTO_FIELD, interests.MERGED_AT_FIELD,
                         interests.MERGED_ON_FIELD):
                entry.pop(name, None)
            #: Held apart BEFORE it is revived, so the save's merge cannot
            #: rejoin the pair it has just been ruled out of.
            _apart(store, state, here, str(entry.get(interests.ID_FIELD) or ""), now=now)
            interests.touch(state, entry.get("topic"), source=interests.SOURCE_FILED,
                            ref=str(m.get("ref")), now=now,
                            ident=str(entry.get(interests.ID_FIELD) or ""))
            return entry, True
    entry = pages.resolve_entry(state, subject=belongs, lexicon=lexicon)
    if entry is not None:
        return (None, False) if str(entry.get(interests.ID_FIELD) or "") == here \
            else (entry, False)
    made = pages.mint(store, state, belongs, kind=interests.KIND_SUBJECT,
                      ref=str(m.get("ref")), now=now, standing=str(m.get("standing")),
                      forgotten=forgotten)
    return made, made is not None


def apply_reply(store: StoreLike, state: dict[str, Any], page: dict[str, Any],
                reply: Mapping[str, Any], shown: Sequence[Mapping[str, Any]], *,
                now: float, forgotten: set[str], lexicon: Any = None) -> dict[str, Any]:
    """One page's reply, applied: rulings first (`not_about`, so the card is
    read against the rows that stay), then the card, the kept candidates, the
    version, the page row. Returns the page's run record."""
    by_token = {str(r["token"]): str(r["ref"]) for r in shown}
    run: dict[str, Any] = {"at": iso(now), "unfiled": 0, "not_about_refused": 0,
                           "moved": 0, "kept": 0, "interests_changed": False}
    old = card_view(page) if has_card(page) else None
    for item in reply.get("not_about") or ():
        if not isinstance(item, Mapping):
            continue
        ref = next(iter(_cited([item.get("ref")], by_token)), "")
        m = pages.member(page, ref) if ref else None
        if m is None or keyed_to(page, m):
            run["not_about_refused"] += 1
            continue
        belongs = " ".join(str(item.get("belongs_to") or "").split())
        to = ""
        if belongs:
            entry, changed = _belongs(store, state, page, m, belongs, now=now,
                                      forgotten=forgotten, lexicon=lexicon)
            run["interests_changed"] = run["interests_changed"] or changed
            ident = str((entry or {}).get(interests.ID_FIELD) or "")
            if ident and ident not in forgotten:
                other = pages.load_page(store, ident) or pages.empty_page(ident)
                other["name"] = str(entry.get("topic") or "")
                other["kind"] = interests.kind_of(entry)
                other["merged_into"] = ""
                if pages.file(store, other, ref, kind=str(m.get("kind")),
                              via=pages.VIA_MATCHED, standing=str(m.get("standing")),
                              now=now, of=m.get("at"), text=str(m.get("text") or ""),
                              moved_from=str(page["id"])):
                    pages.save_page(store, other, now=now)
                    run["moved"] += 1
                to = ident
                if _apart(store, state, str(page["id"]), ident, now=now):
                    run["interests_changed"] = True
        #: `strike=False`: the card is rewritten just below from this reply.
        if pages.unfile(store, page, ref, why=str(item.get("reason") or "not about this"),
                        now=now, to=to, strike=False):
            run["unfiled"] += 1
    card, refused = read_reply(page, reply, shown)
    run.update(refused)
    #: 3.5: the names the rows use for this subject go on its interest entry
    #: (`names`), where the one matcher's alias rule reads them.
    entry = interests.by_id(state, str(page["id"]))
    if entry is not None and "names" in reply:
        names, run["names_refused"] = accept_names(store, state, page, reply.get("names"),
                                                   shown, lexicon)
        merged = list(dict.fromkeys([*(str(n) for n in (entry.get(interests.NAMES_FIELD)
                                                         or ())), *names]))[-NAMES_MAX:]
        if merged != list(entry.get(interests.NAMES_FIELD) or ()):
            entry[interests.NAMES_FIELD] = merged
            run["interests_changed"] = True
        page["names"] = merged
    #: A candidate the writer was shown and did not rule out is KEPT.
    for row in shown:
        m = pages.member(page, str(row["ref"]))
        if m is not None and m.get("held") == pages.HELD_CANDIDATE \
                and pages.keep(store, page, m["ref"], now=now):
            run["kept"] += 1
    #: Re-stamp: a candidate just kept does not change a standing, but a row
    #: just unfiled may have been cited.
    card["known"] = [s for s in (stamp(k, page) for k in card["known"]) if s is not None]
    page.update(card)
    #: An earlier line known again leaves `earlier`; the rest are kept.
    again = {k["id"] for k in card["known"]}
    page["earlier"] = [dict(k) for k in (page.get("earlier") or ())
                       if isinstance(k, Mapping) and k.get("id") not in again]
    page["stale"] = {}
    page["short"] = cut_short(page)
    age(page, now=now)
    #: What brought it here, read BEFORE the rewrite spends it: the want, and
    #: the bar it cleared (a page written because it gained a row may not have).
    run["want"], run["bar"] = want(page, now), bar(page, now)
    page["card_at"] = iso(now)
    page["dirty"] = False
    #: The rewrite spends the want: the events that raised it are answered,
    #: and the bar is raised from here (`bar` reads `card_at`).
    page["jumps"] = []
    page.pop("unreached_at", None)
    run["known"] = len(card["known"])
    if old is None:
        page["rev"] = max(1, int(page.get("rev") or 0))
    else:
        run["revised"] = record_version(store, page, old, now=now, why="rewrite")
    page["run"] = run
    return run


def open_and_doing(store: StoreLike, page: Mapping[str, Any]
                   ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What needs no model (3.3): the open questions and goal steps on the
    page, and its live goals, each by ref. Reads the rows; never raises."""
    from . import curiosity, goals

    open_: list[dict[str, Any]] = []
    doing: list[dict[str, Any]] = []
    try:
        goals_state = goals.load(store)
        for m in pages.members(page):
            if m.get("kind") == pages.K_CURIOSITY:
                row = read_state_raw(store, str(m["ref"]))
                if row and curiosity.is_open(row) and str(row.get("question") or "").strip():
                    open_.append({"ref": m["ref"], "text": str(row["question"]).strip()})
            elif m.get("kind") == pages.K_GOAL:
                goal = goals.find(goals_state, m["ref"])
                if goal is None or str(goal.get("status") or "") not in goals.OPEN_STATUSES:
                    continue
                doing.append({"ref": m["ref"], "text": str(goal.get("title") or "")})
                step = " ".join(str(goal.get("next_step") or "").split())
                if step:
                    open_.append({"ref": m["ref"], "text": step})
    except Exception:  # noqa: BLE001 - the card stands without them
        log.warning("page_cards: open and doing could not be read", exc_info=True)
    return open_, doing


def read_state_raw(store: StoreLike, key: str) -> dict[str, Any] | None:
    """A `state` row that is not the mind's own (`curiosity.*`): the bare key."""
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return payload if isinstance(payload, dict) else None


# -------------------------------------------------------------- the leg


def wants_card(page: Mapping[str, Any], now: float | None = None) -> bool:
    """Is this page due a write tonight: live (not forgotten, not merged
    away), holding rows, and never written, touched since its card (3.3), or
    -- when `now` is given -- its want to be revised clears its bar (3.9)."""
    if page.get("forgotten") or page.get("merged_into") or not pages.members(page):
        return False
    if not has_card(page) or bool(page.get("dirty")):
        return True
    return now is not None and want(page, now) >= bar(page, now)


def due_pages(store: StoreLike, *, now: float) -> list[dict[str, Any]]:
    """The pages to write tonight, in order: one the last night did not
    reach first, then one never written, then the strongest (3.9 (b):
    "strongest first, inside the leg's deadline")."""
    due = [p for p in pages.all_pages(store) if wants_card(p, now)]
    return sorted(due, key=lambda p: (0 if p.get("unreached_at") else 1,
                                      0 if not has_card(p) else 1,
                                      -abs(float(p.get("charge") or 0.0)), str(p["id"])))


def run_clock() -> float:
    return interests.run_clock()


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """The `page_cards` leg, ORDER 62: one model call per due page, inside
    the leg's deadline. A page it does not reach stays due. If no model ever
    answered, the outcome says so in the pool's own words (`ok: False` with
    the gateway's `why`), so the night is stamped deferred and offered again;
    everything this leg writes is idempotent, so a retry repeats nothing."""
    from . import subject as _subject
    from .becoming import call_json, ref_epoch, sized_deadline_s
    from .nightly import deferrable_why

    day = target_date.isoformat()
    now = max(run_clock() if now is None else float(now), ref_epoch(target_date, tz=tz))
    started = time.monotonic()
    state = interests.load(store)
    forgotten = pages.forgotten_ids(store)
    lex = _subject.lexicon(store, interests_state=state)
    due = due_pages(store, now=now)
    out: dict[str, Any] = {"ok": True, "date": day, "due": len(due), "calls": 0,
                           "written": [], "failed": {}, "unreached": []}
    changed = False
    stop = ""
    deferred = False
    for page in due:
        pid = str(page["id"])
        #: Read again at its turn: an earlier page's write tonight (a link
        #: kept, a row moved here) may have changed this row since the list
        #: was made, and writing the older copy back would undo it.
        page = pages.load_page(store, pid) or page
        if stop or time.monotonic() - started > FACULTY_TIMEOUT_S - LEG_MARGIN_S:
            out["unreached"].append(pid)
            #: It keeps its want and goes first the next night.
            if not page.get("unreached_at"):
                page["unreached_at"] = iso(now)
                pages.save_page(store, page, now=now)
            continue
        #: 3.9 (a): at most one digest call for this page tonight, before its
        #: card, so the card is written over the digest and not the raw span.
        plan = digest_span(page, all_rows(store, page, day=day))
        if plan is not None and not plan["rows"]:
            #: A stale digest with no row left under it: nothing to distil.
            for old in live_digests(page):
                if str(old.get("id")) in plan["replaces"]:
                    old["stale"], old["merged_into"] = False, "empty"
        if plan is not None and plan["rows"]:
            asked = digest_messages(page, plan["rows"])
            made, why = call_json(
                digest, asked, DIGEST_SCHEMA, schema_name="page_digest",
                deadline_s=sized_deadline_s(asked, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
                max_tokens=MODEL_MAX_TOKENS, consumer=DIGEST_CONSUMER)
            out["calls"] += 1
            if made is None:
                out["failed"][f"{pid}#digest"] = why
                if deferrable_why({"why": why}) or why.startswith("no gateway"):
                    stop = why
                    deferred = deferred or bool(deferrable_why({"why": why}))
                    out["unreached"].append(pid)
                    continue
            else:
                page["digest_run"] = {"at": iso(now), "kind": plan["kind"],
                                      **apply_digest(page, made, plan, now=now)}
                pages.save_page(store, page, now=now)
        shown = rows_shown(store, page, day=day)
        if not shown and not live_digests(page):
            page["dirty"] = False
            pages.save_page(store, page, now=now)
            continue
        messages = card_messages(page, shown, extra_lines(store, page))
        reply, why = call_json(
            digest, messages, schema_for(page), schema_name="page_card",
            deadline_s=sized_deadline_s(messages, MODEL_MAX_TOKENS, floor=MODEL_TIMEOUT_S),
            max_tokens=MODEL_MAX_TOKENS, consumer=CONSUMER)
        out["calls"] += 1
        if reply is None:
            out["failed"][pid] = why
            if deferrable_why({"why": why}) or why.startswith("no gateway"):
                #: Nothing answered: stop starting calls; the rest stay due.
                stop = why
                deferred = deferred or bool(deferrable_why({"why": why}))
            continue
        run = apply_reply(store, state, page, reply, shown, now=now, forgotten=forgotten,
                          lexicon=lex)
        run["calls"] = 1
        changed = changed or bool(run.pop("interests_changed", False))
        after_reply(store, state, page, reply, shown, now=now)
        page["open"], page["doing"] = open_and_doing(store, page)
        pages.save_page(store, page, now=now)
        out["written"].append(pid)
    if changed:
        interests.enforce_cap(state, now)
        interests.save(store, state, now=now)
    #: 3.9 (c): what has not been seen again is lowered, in code, on every
    #: carded page, whether or not it was rewritten tonight.
    out["aged"] = []
    for page in pages.all_pages(store):
        if page.get("forgotten") or not has_card(page):
            continue
        old = card_view(page)
        if age(page, now=now):
            record_version(store, page, old, now=now, why="not seen again")
            pages.save_page(store, page, now=now)
            out["aged"].append(str(page["id"]))
    #: 3.6: every live carded page's gaps, armed or re-armed. No model call,
    #: so it runs on a model-free night too.
    out["questions"] = {"armed": 0, "rearmed": 0, "asked": 0}
    for page in pages.all_pages(store):
        if not steers(page) or not (page.get("missing") or page.get("unsure")
                                    or page.get("asks")):
            continue
        try:
            got = arm_missing(store, page, now=now)
            pages.save_page(store, page, now=now)
            for name, n in got.items():
                out["questions"][name] += n
        except Exception:  # noqa: BLE001 - a question never costs the cards
            log.warning("page_cards: a page's gaps were not armed", exc_info=True)
    if stop:
        out["gap"] = stop
    if deferred and not out["written"]:
        #: The pool's deferred rule reads `ok: False` with the gateway's own
        #: word (`nightly.failed_outcome`): no model answered, offer the
        #: date again. A window run with no gateway at all is not that: it
        #: is a model-free night, and the pages simply stay due.
        out["ok"] = False
        out["why"] = stop
    record_pass(store, out, now=now)
    return out


def schema_for(page: Mapping[str, Any]) -> dict[str, Any]:
    """The call's schema. One seam: a later part of the design (links, names)
    adds its own member here."""
    from . import page_links

    if not page_links.ruling_tokens(page):
        return CARD_SCHEMA
    #: 3.4: a page with a proposed link is asked to rule on it.
    return {**CARD_SCHEMA, "properties": {**CARD_SCHEMA["properties"],
                                          "links": page_links.LINKS_SCHEMA}}


def extra_lines(store: StoreLike, page: Mapping[str, Any]) -> list[str]:
    """What the writer is shown besides the rows: the digests of the older
    spans (3.9 (a)), each line citable by its token."""
    from . import page_links

    digests = digest_lines_shown(page)
    out = ["", "Digests of older rows (cite a line by its token):", *digests] \
        if digests else []
    #: 3.4: the proposed links, each with the other page's summary.
    return [*out, *page_links.ruling_lines(store, page)]


def after_reply(store: StoreLike, state: dict[str, Any], page: dict[str, Any],
                reply: Mapping[str, Any], shown: Sequence[Mapping[str, Any]], *,
                now: float) -> None:
    """The rest of the reply: the writer's rulings on the proposed links
    (3.4), and a nudge to the pages this one is linked to (3.9 (b): "a
    linked page rewritten")."""
    del state
    from . import page_links

    by_token: dict[str, Any] = {str(r["token"]): str(r["ref"]) for r in shown}
    by_token.update(digest_tokens(page))
    ruled = page_links.rule(store, page, reply, lambda raw: _cited(raw, by_token), now=now)
    ruled["linked_nudged"] = page_links.nudge_linked(store, page, now=now)
    page["run"] = {**(page.get("run") or {}), **ruled}


# ------------------------------------------------- steering (design 3.6)

#: `curiosity.add`'s origin for a question a page's gap armed.
ASK_ORIGIN = "page"
#: `pursuit.ROUTE_SEARCH` / `ROUTE_ASKED`, as `curiosity.add`'s `resolve_via`.
ROUTE_LOOKUP = "search"
ROUTE_ASK_HIM = "asked"


def answers(page: Mapping[str, Any], text: object, lexicon: Any = None) -> Any:
    """Does a known line of this page ALREADY ANSWER what `text` asks or sets
    out to look up? THE ONE MATCHER's own pieces (`subject.words`, its turn
    mode), over what the step says once the subject's own name is left out:
    every step about Allison names her, and so does every line of her page,
    so her name says nothing about WHICH thing is asked. A step that says
    nothing beyond the name ("find out who Allison is") is answered by any
    known line. The `subject.Match` (falsy: not answered). Pure."""
    from . import subject as _subject

    known = [k for k in (page.get("known") or ()) if isinstance(k, Mapping)]
    if not known:
        return _subject.Match()
    names = _subject.union(*(_subject.words(n) for n in (
        page.get("name"), *((page.get("names") or ())))))
    asked = frozenset(_subject.words(
        _subject._TIMING_RE.sub("", str(text or "")))) - frozenset(names)
    said = frozenset(_subject.words(text))
    if not asked:
        #: Nothing but the name: "who is she" is what the page is.
        return _subject.Match(tuple(sorted(said & frozenset(names))), "named") \
            if said & frozenset(names) else _subject.Match()
    for line in known:
        have = frozenset(_subject.words(line.get("text"))) - frozenset(names)
        found = _subject.turn_on_words(asked, have, lexicon) if have else None
        if found:
            return found
    return _subject.Match()


def question_for(page: Mapping[str, Any], line: object) -> str:
    """The question a gap arms, in the page's own words."""
    return truncate(f"About {page.get('name')}: {' '.join(str(line or '').split())}", 300)


def arm_missing(store: StoreLike, page: dict[str, Any], *, now: float) -> dict[str, int]:
    """3.6: each missing line (and each unsure one, which counts as missing)
    becomes ONE question through `curiosity.add(origin="page")`, re-armed
    each night the gap is still there. A LOOKUP COMES FIRST: the question is
    armed on the search route; it is put to him (`asked`) only on a later
    night, once the lookup was tried (the row closed, or its pursuit log
    holds a step) and the line is still missing. No count: room is the
    curiosity budgets' own, and what he is asked rides the agenda's pressure.
    The question is filed to the page; the page's `asks` remembers which
    question each gap armed. The caller saves the page."""
    from . import curiosity

    name = str(page.get("name") or "")
    person = str(page.get("kind") or "") == interests.KIND_PERSON
    lines = [str(m) for m in (page.get("missing") or ()) if str(m).strip()]
    lines += [str(u.get("text")) for u in (page.get("unsure") or ())
              if isinstance(u, Mapping) and str(u.get("text") or "").strip()]
    was = dict(page.get("asks") or {})
    asks: dict[str, Any] = {}
    out = {"armed": 0, "rearmed": 0, "asked": 0}
    for line in lines:
        lid = kid(line)
        before = was.get(lid) if isinstance(was.get(lid), Mapping) else None
        route = ROUTE_LOOKUP
        if before is not None:
            row = read_state_raw(store, str(before.get("key") or ""))
            if row is not None and str(row.get("status") or "") == "resolved"                     and str(row.get("resolved_source") or "").strip():
                #: It was ANSWERED. The answer is filed to the page
                #: (`pages.collect_answers`) and the line is the writer's to
                #: retire; the answered row is never re-armed over.
                asks[lid] = {**before, "answered": True}
                continue
            tried = row is None or not curiosity.is_open(row) or bool(row.get("log"))
            if tried or before.get("route") == ROUTE_ASK_HIM:
                route = ROUTE_ASK_HIM
        # DRAFT-UNVERIFIED: a re-arm of an open row is `curiosity.add`'s own spike;
        # `spike` has a refractory branch this draft did not read to the end.
        made = curiosity.add(store, question_for(page, line), now=now,
                             about=name if person else "", resolve_via=route,
                             origin=ASK_ORIGIN)
        key = str(made.get("key") or (before or {}).get("key") or "")
        if not key:
            continue
        out["armed" if made.get("action") == "added" else "rearmed"] += 1
        if route == ROUTE_ASK_HIM:
            curiosity.reroute(store, key, ROUTE_ASK_HIM, now=now)
            out["asked"] += 1
        pages.file(store, page, key, kind=pages.K_CURIOSITY, via=pages.VIA_KEY,
                   standing=pages.THOUGHT, now=now, dirty=False)
        asks[lid] = {"key": key, "route": route, "line": line, "at": iso(now),
                     "n": int((before or {}).get("n") or 0) + 1}
    page["asks"] = asks
    return out


def steers(page: Mapping[str, Any]) -> bool:
    """3.5: a quiet page stops steering goals and curiosity; a tombstone and
    a merged-away page never did."""
    return (has_card(page) and not page.get("forgotten") and not page.get("merged_into")
            and str(page.get("status") or interests.ACTIVE) == interests.ACTIVE)


def record_pass(store: StoreLike, out: Mapping[str, Any], *, now: float) -> None:
    try:
        row = dict(read_state(store, pages.PASS_STATE) or {})
        row["last_cards"] = {"at": iso(now), **out}
        _write_state(store, pages.PASS_STATE, row, writer=WRITER)
        append_ledger(store, pages.LEDGER_SOURCE, {"event": PASS_EVENT, "at": now,
                                                   "ts": iso(now), **out}, writer=WRITER)
    except Exception:  # noqa: BLE001 - the record never costs the pass
        log.warning("page_cards: the pass row was not written", exc_info=True)


__all__ = [
    "DIGEST_CONSUMER", "DIGEST_SCHEMA", "SPAN_TOKENS", "all_rows", "apply_digest",
    "digest_lines_shown", "digest_messages", "digest_span", "digest_tokens",
    "digested_refs", "live_digests",
    "BAR_BASE", "BAR_HL_ACTIVE_S", "BAR_HL_QUIET_S", "BAR_RAISE", "JUMP", "WANT_PER_DAY",
    "age", "bar", "jump", "want", "history_lines",
    "ASK_ORIGIN", "ROUTE_ASK_HIM", "ROUTE_LOOKUP", "answers", "arm_missing",
    "question_for", "steers",
    "NAMES_MAX", "accept_names",
    "CARD_FOR_HEADER", "card_for",
    "CARD_SCHEMA", "CONSUMER", "INPUT_TOKENS", "KNOWN_MAX", "NOT_CONFIRMED", "PASS_EVENT",
    "SHORT_KNOWN", "SHORT_TOKENS", "apply_reply", "card_messages", "card_view", "changes",
    "cut_short", "due_pages", "gist_of", "has_card", "keyed_to", "kid", "known_line",
    "nightly", "open_and_doing", "read_reply", "record_version", "render_card",
    "rows_shown", "stamp", "strike", "summary_of", "versions", "wants_card",
]
