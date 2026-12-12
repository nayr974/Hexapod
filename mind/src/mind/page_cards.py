"""Topic pages: the card, its levels and its versions (design 3.3, 3.7).

The `page_cards` leg, ORDER 62. For each page that gained a row, ONE model
call (`becoming.call_json`, `people.curate`'s shape) is shown the page's rows
with their standings and writes the card. Everything a reader could be misled
by is then done IN CODE:

* a known line that cites no row it was shown is refused and counted
  (`goals.cited`'s rule), and so is one resting only on `heard` or `thought`;
* each kept line is stamped with its standing and "not confirmed" from its
  refs (`stamp`), never by the model;
* the gist and the summary must name the known lines they rest on (BRIEF
  607: a number past the reply's lines is dropped on its own, `_from_why`);
* `short` is CUT from the card, the card's own lines verbatim (`cut_short`);
* a row the writer rules `not_about` is unfiled with its reason, filed as a
  candidate where it says it belongs, and the two pages held `apart`;
* a card that changed keeps its previous version on the ledger (`page.revised`).

Between nights a withdrawn row strikes the lines that cite it at once, with
no model call (`strike`, called by `pages.unfile`).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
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
from .residents import GAP_FILLED as _GAP_FILLED

log = logging.getLogger("mind.page_cards")

WRITER = pages.WRITER
PASS_EVENT = "page_cards.pass"
CONSUMER = "pages.card"

#: `people.MODEL_TIMEOUT_S`: the curator call's own floor. BRIEF 553: the
#: curator's `MODEL_MAX_TOKENS` 500 is gone from here; each call's ceiling is
#: its reply's own length (`card_ceiling`, `digest_ceiling`, below the sizes).
MODEL_TIMEOUT_S = 60.0
#: The pool's kill for ONE PASS of the leg (`becoming.FACULTY_TIMEOUT_S`),
#: and how long before it the pass stops STARTING calls (`turn_s`).
#: **BRIEF 570: THE TURN ENDS A PASS, NOT THE LEG.** On the 11-20 window the
#: 780 s wall ended the leg with 10 of 22 cards unreached and two hours forty
#: of the window unused. Inside a window a pass that runs out its turn with
#: pages still due YIELDS (`nightly.YIELD_KEY`) and the pool offers it again
#: after the other legs (`NightlyPool.run`), until nothing is due; the bound
#: is the window's end (`Digest.window_end`), past which no call is started
#: and the pages left stay due and go first the next night. Outside a window
#: (a hand run) there is no re-offer, and one turn is the run, as before.
FACULTY_TIMEOUT_S = 900.0
LEG_MARGIN_S = 120.0


def turn_s() -> float:
    """BRIEF 570: one pass's turn, read when asked (the two knobs above)."""
    return FACULTY_TIMEOUT_S - LEG_MARGIN_S


#: The leg's name on the pool, where its last pass's outcome is handed back.
FACULTY = "page_cards"

#: 3.3's sizes. Bounds on one card's text, not on behaviour.
KNOWN_MAX = 8
MISSING_MAX = 3
UNSURE_MAX = 3
LINE_CHARS = 200
SUMMARY_WORDS = 40
GIST_WORDS = 15
#: **BRIEF 972: THE SIZES ARE WHAT THE WRITER IS ASKED FOR, NOT WHERE CODE
#: CUTS.** Ryan's report from the Runa page (12-12): the gist read "Runa is a
#: name candidate I proposed, which Ryan is warming up to but has" (exactly
#: `GIST_WORDS`) and a known line ended "...Old Norse for 'secret lore' and
#: Japanese for" (at `LINE_CHARS`): the reply was hard-cut mid-sentence by
#: code, and the cut text is what the console and the robot's own context
#: read. Now a gist, a summary and a line (the digest's too) are KEPT WHOLE up
#: to a GUARD of `GUARD` times the asked size; past the guard the text is cut
#: at its last sentence end inside it, or failing one at its last whole word
#: with `CUT_MARK` (`kept_whole`), never mid-word and never silently: each cut
#: is counted (`cut` on the run, `card.cut` on the `page_cards.pass` row). The
#: reply ceiling is measured on the guard (`fullest_card`), so 553's parse
#: failures do not return.
GUARD = 2
LINE_GUARD = GUARD * LINE_CHARS
GIST_GUARD = GUARD * GIST_WORDS
SUMMARY_GUARD = GUARD * SUMMARY_WORDS
CUT_MARK = "…"
#: A sentence's end: its mark, any closing quote or bracket, then a space or
#: the text's end.
_SENTENCE_END = re.compile(r"[.!?][\"'’”)\]]*(?=\s|$)")
#: 3.9 (a): the writer's input bound, in tokens of rows (chars / 4 here:
#: `mind` has no tokenizer and the bound is a size, not a budget on a turn).
INPUT_TOKENS = 3000
#: 3.3's ladder: `short` is at most about 120 tokens, four known lines.
SHORT_TOKENS = 120
SHORT_KNOWN = 4

#: **BRIEF 553: A REPLY'S CEILING IS THE LENGTH ITS OWN BOUNDS ALLOW.** The
#: first live card pass (2026-11-18) lost 6 of 14 calls to replies that did
#: not parse, every one in a shape `json.loads` gives a schema'd reply CUT
#: SHORT, against a 500-token ceiling a card of 3.3's sizes passes twice
#: over. The ceiling is now MEASURED off the fullest reply the bounds allow
#: (`fullest_card`: every line at `LINE_CHARS`, the summary and the gist at
#: their word bounds, every list full; BRIEF 972: each at its GUARD, the
#: longest code keeps whole), in this module's own tokens
#: (`_tokens`, chars / 4, the input bound's measure). Two things 3.3 does not
#: bound are sized here, and say so: the refs a line cites (`REFS_SIZED`)
#: and how many rows one write rules `not_about` (BRIEF 572: the rows the
#: call is sent, up to `NOT_ABOUT_MAX`, below); a reply past them may still
#: be cut, and the retry (`PARSE_RETRIES`) tells the writer it was. A
#: proposed link adds one ruling's length each.
REFS_SIZED = 4
#: One retry, in the same night and inside the leg's wall, with the parse
#: error named to the model. Not a count across nights: a page whose second
#: reply fails too stays due with its want unspent and goes first the next
#: night (`card_failed_at`), and its own pressure carries it from there.
PARSE_RETRIES = 1

#: Which standing a line shows when its refs carry several: the strongest.
_STANDING_RANK = {pages.TOLD: 0, pages.FOUND: 1, pages.SEEN: 2, pages.HEARD: 3,
                  pages.THOUGHT: 4}
NOT_CONFIRMED = "not confirmed"

#: **BRIEF 575: THE GIST AND THE SUMMARY ARE REQUIRED NON-EMPTY, AND COME
#: FIRST.** 5 of the 11-21 window's 23 `page.revised` rows held a card with
#: gist and summary of 0 characters: the schema let either be "", and a
#: reply was stored whatever its gist. Now each is `minLength` 1 (the form
#: `goals`' schemas already send the engine), the two are the first members
#: the model writes, and a reply whose gist or summary is empty or blank,
#: or is refused in code (`read_reply`: resting on no known line kept), is
#: not a card (`card_refused`): a failed call, never stored.
CARD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "gist": {"type": "string", "minLength": 1},
        "summary": {"type": "string", "minLength": 1},
        "gist_from": {"type": "array", "items": {"type": "integer"}},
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
    "required": ["gist", "summary", "gist_from", "summary_from", "known", "missing",
                 "unsure", "not_about"],
}

#: **BRIEF 572: THE CEILING FOLLOWS WHAT THE CALL IS ASKED TO WRITE.** The
#: wingspan-game card (58 members) ended `finish_reason: length` twice on the
#: 11-20 window, at 3,910 and 3,366 characters, against a ceiling sized with
#: `not_about` for three rows and counted at four characters a token. The
#: ceiling is now the fixed parts (3.3's bounds, as 553 sized them), plus one
#: item of each field below that GROWS WITH THE ROWS SENT, per row sent up to
#: that field's cap, plus one ruling per proposed link (570), all counted at
#: `REPLY_CHARS_PER_TOKEN`.
#:
#: MEASURED, not assumed: the five card calls the gateway cut on that window
#: (11-20 08:49Z to 08:57Z) each spent `completion_tokens` 1,233 (the ceiling,
#: gx10-1's `ledger`, `source='model_gateway'`, `tags.consumer='pages.card'`)
#: on 4,113, 3,869, 3,910, 3,366 and 4,224 characters (555's WARNING in
#: `brain.log`): 19,482 characters over 6,165 tokens, 3.16 a token (per call
#: 2.73 to 3.43). That is the model's JSON as it writes it, whitespace and
#: all, which is why it sits under the four a token of prose; the input's
#: own measure (`_tokens`, `INPUT_TOKENS`) is a size and is not this.
REPLY_CHARS_PER_TOKEN = 3.16
#: `not_about`: one ruling a row, the row's token, the reason at `LINE_CHARS`
#: and the subject it belongs to at `GIST_WORDS`, the sizes 553 gave it.
#: BRIEF 572: what reads a ruling is `apply_reply` (it unfiles the row, files
#: it where it belongs and holds the two pages apart); no card line, level
#: or turn ever shows one. So a write rules on at most `NOT_ABOUT_MAX` rows,
#: the clearest first, and the rest wait for the page's next write: the card
#: the model may write stops growing with the page there. Working value: a
#: card's own list size (`KNOWN_MAX`).
NOT_ABOUT_MAX = 8
NOT_ABOUT_ITEM: dict[str, str] = {
    "ref": "r100", "reason": ("word " * LINE_CHARS)[:LINE_CHARS],
    "belongs_to": " ".join(["seven"] * GIST_WORDS)}
#: Every schema field that grows with the rows sent: `{field: (its fullest
#: item, the most a write may hold)}`. `fullest_card` puts one item per row
#: sent, up to the cap; a test fails for an array in the schema that is in
#: neither this nor `FIXED_FIELDS`.
PER_ROW_FIELDS: dict[str, tuple[Mapping[str, Any], int]] = {
    "not_about": (NOT_ABOUT_ITEM, NOT_ABOUT_MAX),
}
#: Every other array in the card's schema (and a link ruling's), with what
#: bounds it however many rows are sent. `names` is kept to `NAMES_MAX` in
#: code (`accept_names`) and is not in the fullest card, as before 572.
FIXED_FIELDS: dict[str, str] = {
    "gist_from": "KNOWN_MAX", "summary_from": "KNOWN_MAX", "known": "KNOWN_MAX",
    "known.refs": "REFS_SIZED", "missing": "MISSING_MAX", "unsure": "UNSURE_MAX",
    "unsure.refs": "REFS_SIZED", "names": "NAMES_MAX", "links": "a proposed link each",
    "links.refs": "REFS_SIZED",
}

SYSTEM = (
    "You keep one honest page on one subject, for yourself. You are shown the "
    "rows filed under it, each with a token like [r3], how it is known (told: "
    "he said it to me; found: I looked it up; seen: I saw it; thought: my own "
    "thinking) and whether it is a candidate (matched by a word, not yet "
    "checked). A said row names who said it and its local time.\n"
    #: BRIEF 961 (decision 410): overheard talk is never shown here; it is
    #: kept apart on the page, in a section of its own, by code.
    "Talk overheard in the room is not shown to you and is not what this page "
    "knows: never write that you were told, or that you discussed, anything "
    "the rows do not show was said to you or found or seen by you. "
    "A line said by someone, or by someone not known, is theirs, not his.\n"
    "Summaries of older rows and of days are shown as frame only: never cite "
    "them; cite rows.\n"
    "Write only what the rows say, in the first person.\n"
    f"known: at most {KNOWN_MAX} short lines, each citing in refs the tokens of "
    "the rows it rests on, one token an item (\"r3\"). Each cites at least one "
    "told, found or seen row: never rest a line on heard or thought rows alone.\n"
    #: BRIEF 697 A (3), 664's proposal 3: a gap is asked as ONE question to
    #: him (it is what reaches him), not a statement of what is not known.
    f"missing: at most {MISSING_MAX} things not known yet, each written as ONE "
    "plain question you could ask him, naming what it is about (\"Which shop "
    "did the blue mug come from?\"), never as a statement of what is not known.\n"
    "unsure: where two rows disagree, one line citing both, written as the one "
    "question to him that would settle it. Do not choose.\n"
    f"not_about: the rows that are not about this subject, at most {NOT_ABOUT_MAX}, "
    "the clearest first, each by its token, with the reason and, if you can "
    "say, the subject it belongs to. The rest wait for the next write.\n"
    f"gist: one line of at most {GIST_WORDS} words saying what this is, starting "
    "with its name; never a question, never empty. gist_from: the numbers of the "
    "known lines it rests on (1 is your first known line).\n"
    f"summary: at most {SUMMARY_WORDS} words, never empty. summary_from: the known "
    "lines it rests on.\n"
    "When no row is told, found or seen, write no known line, leave gist_from and "
    "summary_from empty, and let the gist and summary state nothing as fact: only "
    "what was thought or is not known, in those terms (\"I wonder whether\", "
    "\"I don't know yet\").\n"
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


def _fact_kind(ref: object) -> str:
    """The kind segment of a `fact.<who>.<kind>.<slug>` key, or ""."""
    parts = str(ref).split(".")
    return parts[2] if len(parts) >= 4 and parts[0] == "fact" else ""


def _half_life_d(refs: Sequence[object]) -> float:
    """BRIEF 546: the half-life a line ages by. ITS KIND OF FACT'S (3.9 (c)):
    the most durable kind among the FACTS it cites; a turn or a finding cited
    beside a passing state does not lend the state an event's 90 days. A line
    citing no fact ages as an `event`. 0.0 for a line citing nothing."""
    from . import people

    table = people.FACT_HALFLIFE_D
    kinds = [k for k in (_fact_kind(r) for r in refs) if k]
    if not refs:
        return 0.0
    if not kinds:
        return float(table[OTHER_ROW_KIND])
    return max(float(table.get(k, table[OTHER_ROW_KIND])) for k in kinds)


def fact_seen(store: StoreLike, page: Mapping[str, Any]) -> dict[str, str]:
    """BRIEF 546: `{fact ref: the day it was last seen}` for the page's fact
    members. A fact he says again keeps its key and moves its `last_seen`
    (the memory tool's upsert), files nothing new, and so would never be
    "seen again" by the member's filing date alone. Reads only; never raises."""
    out: dict[str, str] = {}
    for m in pages.members(page):
        if m.get("kind") != pages.K_FACT:
            continue
        payload = read_state_raw(store, str(m.get("ref")))
        seen = epoch((payload or {}).get("last_seen"))
        if seen is not None:
            out[str(m["ref"])] = iso(seen)[:10]
    return out


def age(page: dict[str, Any], *, now: float, seen: Mapping[str, str] | None = None) -> bool:
    """3.9 (c), IN CODE: lower what has not been seen again. A line carries
    its newest row's day (`as_of`; a restated fact's `last_seen` from `seen`
    counts). Past the half-life of its kind of fact it reads "as of <date>";
    past twice that it moves from `known` to `earlier` -- kept, read on
    request (`depth: history`), out of the `short` form. SEEN AGAIN, IT COMES
    BACK: an earlier line whose newest row is inside twice the half-life
    again returns to `known` (BRIEF 546; a rewrite citing it does the same).
    NOTHING IS DELETED. Returns whether a line moved or changed its reading.
    No model call."""
    if not has_card(page):
        return False
    seen = seen or {}
    known: list[dict[str, Any]] = []
    earlier: list[dict[str, Any]] = []
    changed = False

    def read(line: Mapping[str, Any]) -> tuple[dict[str, Any], float, float]:
        line = dict(line)
        days_seen = [d for d in (line.get("as_of"), *(seen.get(str(r)) for r in
                                                      (line.get("refs") or ()))) if d]
        newest = max(days_seen, default="")
        if newest and newest != line.get("as_of"):
            line["as_of"] = newest
        at = epoch(newest)
        return (line, _half_life_d(list(line.get("refs") or ())),
                (now - at) / 86400.0 if at is not None else 0.0)

    was_known = [k for k in (page.get("known") or ()) if isinstance(k, Mapping)]
    was_earlier = [k for k in (page.get("earlier") or ()) if isinstance(k, Mapping)]
    for old in was_known:
        line, half_life, days = read(old)
        if half_life and days > 2 * half_life:
            earlier.append({**line, "as_of_shown": True, "moved_at": iso(now)})
            changed = True
            continue
        line["as_of_shown"] = bool(half_life) and days > half_life
        changed = changed or line != dict(old)
        known.append(line)
    back = {k.get("id") for k in known}
    for old in was_earlier:
        if old.get("id") in back:
            changed = True
            continue
        line, half_life, days = read(old)
        if half_life and days <= 2 * half_life:
            line.pop("moved_at", None)
            line["as_of_shown"] = days > half_life
            known.append(line)
            back.add(line.get("id"))
            changed = True
            continue
        changed = changed or line != dict(old)
        earlier.append(line)
    if not changed:
        return False
    page["known"], page["earlier"] = known, earlier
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
    #: BRIEF 741 (2): how it is known, in words (`telling.STANDING_WORDS`).
    from .telling import STANDING_WORDS

    standing = str(line.get("standing") or "")
    marks = [STANDING_WORDS.get(standing, standing)]
    if str(page.get("kind") or "") == interests.KIND_PERSON and not line.get("confirmed"):
        marks.append(NOT_CONFIRMED)
    if line.get("as_of_shown"):
        marks.append(f"as of {line.get('as_of')}")
    return f"{line.get('text')} ({', '.join(m for m in marks if m)})"


#: BRIEF 576, planning's ruling (b), 569's rule on pages: a card with no
#: known line kept states nothing as fact. It carries, set IN CODE from the
#: rows it was built from (`card_standing`), how what it says is known --
#: `heard` when any of them was overheard, else `thought`, else
#: `NOTHING_KNOWN` -- never told, found or seen; and every level that
#: shows its gist or summary shows that mark (`standing_mark`).
CARD_STANDING = "card_standing"
NOTHING_KNOWN = "unknown"


def card_standing(page: Mapping[str, Any], shown: Sequence[Mapping[str, Any]]) -> str:
    """The standing of a card with no known line, from the page's rows that
    the call was shown (`heard`, `thought` or `NOTHING_KNOWN`). Pure."""
    on = {m.get("ref"): str(m.get("standing") or "") for m in pages.members(page)}
    had = {on[str(r["ref"])] for r in shown if str(r["ref"]) in on}
    return next((s for s in (pages.HEARD, pages.THOUGHT) if s in had), NOTHING_KNOWN)


def standing_mark(page: Mapping[str, Any]) -> str:
    """"" for a card resting on known lines; else how its gist and summary
    are known, for every level to show. Pure."""
    standing = str(page.get(CARD_STANDING) or "")
    if not standing or any(isinstance(k, Mapping) for k in (page.get("known") or ())):
        return ""
    return "nothing known" if standing == NOTHING_KNOWN else f"{standing}, nothing known"


def _marked(text: str, page: Mapping[str, Any]) -> str:
    mark = standing_mark(page)
    return f"{text} ({mark})" if text and mark else text


def gist_of(page: Mapping[str, Any]) -> str:
    """The page's one line. The written gist while it stands; when it is
    stale (a line it rested on was struck) or was never written, the first
    surviving known line; with no known line, the name alone. BRIEF 576: a
    gist resting on no known line carries its standing mark. Pure."""
    name = str(page.get("name") or page.get("id") or "")
    gist = " ".join(str(page.get("gist") or "").split())
    if gist and not (page.get("stale") or {}).get("gist"):
        return _marked(gist, page)
    known = [k for k in (page.get("known") or ()) if isinstance(k, Mapping)]
    return f"{name}: {known[0].get('text')}" if known else name


def summary_of(page: Mapping[str, Any]) -> str:
    if (page.get("stale") or {}).get("summary"):
        return ""
    return _marked(" ".join(str(page.get("summary") or "").split()), page)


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
            "standing": str(page.get(CARD_STANDING) or ""),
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


# ------------------------------------ BRIEF 961: what was only overheard

#: **BRIEF 961 (decision 410): AN OVERHEARD ROW IS NEVER PART OF WHAT A PAGE
#: KNOWS.** Ryan: "yes, unless it it's own section that clearly differentiates
#: it as unconfirmed and unreliable". 953's blind 30 (12-11): in 5 of 30
#: filings the summary framed overheard room talk as told to it. A member of
#: standing `heard` (set from its row's source, `pages.turn_standing` /
#: `fact_standing`, never from words) stays a member, and is: never shown to
#: the card writer (`rows_shown`, `digest_span`, the digest lines), so the
#: gist, summary and lines are cut from the other members alone; held in this
#: section, cut IN CODE from its rows (`cut_overheard`), newest first, each
#: item its row's words with its ref; and, wherever the page rides (a reply,
#: a mull, `recall_memory`), last, in room left over, under `OVERHEARD_MARK`
#: word for word. It proposes and grounds no link (`page_links`) and is no
#: independent mention (`pages.independent`).
OVERHEARD_MARK = "overheard in the room, unconfirmed"
OVERHEARD_FIELD = "overheard"
#: The form the section was cut in. A carded page holding a heard member and
#: no section of this form is due ONE re-cut (`overheard_owed`): the members
#: filed before 961 move into the section by their tag; nothing is unfiled.
OVERHEARD_CUT = "overheard_cut"
OVERHEARD_FORM = 961
#: "a short list": the newest few, each a short line. A bound on text.
OVERHEARD_MAX = 3
OVERHEARD_CHARS = 160


def is_heard(m: Mapping[str, Any]) -> bool:
    """Is this member overheard talk (its standing, from its row's source). Pure."""
    return str(m.get("standing") or "") == pages.HEARD


def heard_refs(page: Mapping[str, Any]) -> set[str]:
    return {str(m.get("ref")) for m in pages.members(page) if is_heard(m)}


def overheard_owed(page: Mapping[str, Any]) -> bool:
    """BRIEF 961 (d): the page holds a heard member and its section was not
    cut in this form, or a member was filed since (`dirty`). Pure."""
    if not heard_refs(page):
        return False
    return page.get(OVERHEARD_CUT) != OVERHEARD_FORM or bool(page.get("dirty"))


def cut_overheard(store: StoreLike, page: dict[str, Any], *, day: str | None = None) -> None:
    """BRIEF 961: the section, cut in code from the heard members' own rows
    (`pages.member_text`), newest first, at most `OVERHEARD_MAX`, each
    `{ref, when, text}`. Reads only; changes the page dict."""
    items = []
    for m in pages.members(page):
        if not is_heard(m):
            continue
        when, text = pages.member_text(store, m, day=day)
        if text:
            items.append({"ref": str(m["ref"]), "when": str(when or ""),
                          "text": truncate(" ".join(text.split()), OVERHEARD_CHARS)})
    items.sort(key=lambda x: x["when"], reverse=True)
    page[OVERHEARD_FIELD] = items[:OVERHEARD_MAX]
    page[OVERHEARD_CUT] = OVERHEARD_FORM


def overheard_lines(page: Mapping[str, Any]) -> list[str]:
    """The section as every level renders it: one line an item, each under
    the mark word for word. Pure."""
    return [f"({OVERHEARD_MARK}) {x.get('text')}"
            for x in (page.get(OVERHEARD_FIELD) or ())
            if isinstance(x, Mapping) and str(x.get("text") or "").strip()]


def render_card(page: Mapping[str, Any], *, overheard: bool = False) -> list[str]:
    """The `card` level as lines: the gist, the summary, each known line with
    how it is known, what is missing, what is unsure, what is open and being
    done. Pure; the card's own stored lines, never recomposed. BRIEF 548: no
    "Related:" line (the draft's): this is also what a goal's step and an
    inner-life pass are handed, and the related list comes back on request
    only (`recall_memory(about=)`, `tools.memory.recall_page_card`)."""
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
    lines = [line for line in lines if line]
    if overheard:
        #: BRIEF 961 (b): its own section, last; never in the card the
        #: writer or the sameness judge is shown (the default).
        lines += overheard_lines(page)
    return lines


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
        if digest.get("retired_at"):
            #: BRIEF 547: retired in code, no row left under it; kept.
            mark = " (every row under it was withdrawn)"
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
        #: BRIEF 961 (b): a mull is handed the overheard section, last.
        return "\n".join([header, *(f"  {line}" for line in render_card(page, overheard=True))])
    except Exception:  # noqa: BLE001 - a pass is never worth a failed read
        log.warning("page_cards: the card could not be read for a pass", exc_info=True)
        return ""


# ----------------------------------------------------------------- strikes


def strike(page: dict[str, Any], ref: str, *, now: float | None = None) -> bool:
    """A row left the page: strike it from every line that cites it, in
    code, at once. A known line with no knowable row left is retired; one
    with rows left is re-stamped. A gist or summary resting on a retired line
    is marked stale (`gist_of` then falls back to a surviving line). `short`
    is re-cut. Returns whether the card changed. No model call."""
    heard = [x for x in (page.get(OVERHEARD_FIELD) or ()) if isinstance(x, Mapping)]
    if any(str(x.get("ref")) == ref for x in heard):
        #: BRIEF 961: a row that left the page leaves its overheard section.
        page[OVERHEARD_FIELD] = [dict(x) for x in heard if str(x.get("ref")) != ref]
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
    #: 3.9 (a): a digest holding the row is marked stale in code (`restale`;
    #: this strike's own jump below is the want's one raise).
    at = time.time() if now is None else now
    changed = restale(page, now=at, raise_want=False) or changed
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
    #: 3.9 (b): a cited row withdrawn or replaced raises the want, stamped
    #: when it left (BRIEF 546: the draft stamped it with the card's own time).
    jump(page, "a cited row left the page", now=at)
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
#: one of whose rows is withdrawn is marked stale in code (`restale`, at
#: every save and every strike) and distilled again at the page's next write.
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


#: BRIEF 548: `digest_span`'s plan for a stale digest with nothing to show.
PLAN_RETIRE = "retire"


def _digests(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [d for d in (page.get("digests") or ()) if isinstance(d, dict)]


def live_digests(page: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The digests in force (not distilled into a longer one, not retired),
    oldest first."""
    found = [d for d in _digests(page) if not d.get("merged_into") and not d.get("retired_at")]
    return sorted(found, key=lambda d: (str(d.get("from") or ""), str(d.get("id") or "")))


def children(page: Mapping[str, Any], did: object) -> list[dict[str, Any]]:
    """BRIEF 547: the digests distilled into `did` (its layer below), oldest
    first; a retired one is not among them."""
    found = [d for d in _digests(page)
             if d.get("merged_into") == did and not d.get("retired_at")]
    return sorted(found, key=lambda d: (str(d.get("from") or ""), str(d.get("id") or "")))


def restale(page: dict[str, Any], *, now: float, raise_want: bool = True) -> bool:
    """BRIEF 547: A DIGEST'S ROWS ARE ROWS OF THE PAGE, checked in code at
    every save (`pages.save_page`) and on every strike. A row that left the
    page is cut from every digest that held it (and from its lines), at
    every layer, and each such digest is marked stale, to be distilled again
    (`digest_span`). A digest with no row left is retired (`retired_at`),
    with no model call. Kept, never deleted. A live digest marked stale
    raises the page's want (3.9 (b): a cited row withdrawn), once. Returns
    whether a digest changed. Pure but for the page dict."""
    if page.get("forgotten") or page.get("merged_into"):
        return False
    on_page = {str(m.get("ref")) for m in pages.members(page)}
    changed = newly_stale = False
    for digest in _digests(page):
        refs = [str(r) for r in (digest.get("refs") or ())]
        gone = {r for r in refs if r not in on_page}
        if not gone:
            continue
        changed = True
        digest["refs"] = [r for r in refs if r not in gone]
        digest["lines"] = [{**line, "refs": [r for r in (line.get("refs") or ())
                                             if str(r) not in gone]}
                           for line in (digest.get("lines") or ()) if isinstance(line, Mapping)]
        if not digest["refs"]:
            digest["stale"], digest["retired_at"] = False, digest.get("retired_at") or iso(now)
            continue
        if not digest.get("merged_into") and not digest.get("stale"):
            newly_stale = True
        digest["stale"] = True
    if newly_stale and raise_want and has_card(page):
        jump(page, "a row under a digest left the page", now=now)
    return changed


def digested_refs(page: Mapping[str, Any]) -> set[str]:
    return {str(r) for d in live_digests(page) for r in (d.get("refs") or ())}


def _token_of(digest: Mapping[str, Any], i: int) -> str:
    """BRIEF 547: a digest line's token is the DIGEST'S OWN NUMBER and the
    line's (`g7`'s second line is `d7.2`), never its place among the live
    ones: the reply is read on the page as it is after the call, and a place
    moves when a digest is retired or distilled meanwhile."""
    did = str(digest.get("id") or "")
    return f"d{did[1:] if did.startswith('g') else did}.{i}"


def digest_tokens(page: Mapping[str, Any]) -> dict[str, list[str]]:
    """`{token: the rows under it}` for every live digest line (`d2.1`): a
    card line that cites a digest line rests on that line's rows. Pure."""
    out: dict[str, list[str]] = {}
    heard = heard_refs(page)
    for digest in live_digests(page):
        for i, line in enumerate(digest.get("lines") or (), 1):
            if _digest_line_told(line, heard):
                out[_token_of(digest, i)] = [str(r) for r in line["refs"]]
    return out


def _digest_line_told(line: object, heard: set[str]) -> bool:
    """A digest line with rows under it, not every one of them overheard
    (BRIEF 961: a line distilled only from heard rows before 961 is never
    shown to the writer nor cited). Pure."""
    if not isinstance(line, Mapping) or not line.get("refs"):
        return False
    return not {str(r) for r in line["refs"]} <= heard


def digest_lines_shown(page: Mapping[str, Any]) -> list[str]:
    """The live digests as the card writer is shown them."""
    out: list[str] = []
    heard = heard_refs(page)
    for digest in live_digests(page):
        for i, line in enumerate(digest.get("lines") or (), 1):
            if isinstance(line, Mapping) and _digest_line_told(line, heard):
                out.append(f"[{_token_of(digest, i)}] (digest, {digest.get('from')} to "
                           f"{digest.get('to')}) {line.get('text')}")
    return out


def all_rows(store: StoreLike, page: Mapping[str, Any], *, day: str) -> list[dict[str, Any]]:
    """Every member that still renders, in filing order, each `{ref, kind,
    when, standing, held, text}`. Unbounded: the bound is the caller's."""
    rows = []
    labels: dict[str, str] | None = None
    for m in pages.members(page):
        when, text = pages.member_text(store, m, day=day)
        if text:
            who = ""
            if m.get("kind") == pages.K_TURN:
                if labels is None:
                    from .becoming import person_labels

                    labels = person_labels(store)
                who = turn_who(store, m["ref"], labels)
            rows.append({"ref": m["ref"], "kind": m.get("kind"), "when": when,
                         "standing": m.get("standing"), "who": who,
                         "held": m.get("held") or pages.HELD_KEPT,
                         "text": truncate(" ".join(text.split()), 400)})
    return rows


def turn_who(store: StoreLike, ref: object, labels: Mapping[str, str]) -> str:
    """BRIEF 952 (d): who said a turn row, as the digest resolves it (`me`
    for its own reply, `someone` for a speaker not known); "" unread."""
    from .becoming import speaker_name

    ref = str(ref or "")
    if not ref[1:].isdigit():
        return ""
    try:
        rows = store.query("turns", where={"id": int(ref[1:])}, limit=1)
    except Exception:  # noqa: BLE001 - one row never costs the page
        return ""
    if not rows:
        return ""
    return "me" if rows[0].get("role") == "assistant" else speaker_name(store, rows[0], labels)


def local_when(when: object, tz: str = DEFAULT_TZ) -> str:
    """BRIEF 952 (e): a row's time rendered once, LOCAL, from the row
    (`YYYY-MM-DD HH:MM`); a bare date stays a date; "" for none."""
    text = str(when or "")
    at = epoch(text) if len(text) > 10 else None
    if at is None:
        return text[:10]
    from zoneinfo import ZoneInfo

    return _dt.datetime.fromtimestamp(at, ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M")


def _row_cost(row: Mapping[str, Any]) -> int:
    return _tokens(str(row.get("text") or "")) + 8


def _lines_as_rows(digests: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Digests' lines as a call's rows, each with the row refs under it."""
    return [{"ref": f"{d.get('id')}#{i}", "kind": "digest", "standing": "",
             "held": pages.HELD_KEPT, "when": d.get("to"),
             "text": str(line.get("text") or ""), "refs": list(line.get("refs") or ())}
            for d in digests for i, line in enumerate(d.get("lines") or (), 1)
            if isinstance(line, Mapping) and line.get("refs")]


def digest_span(page: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
                ) -> dict[str, Any] | None:
    """What to distil tonight, or None. In order: a STALE digest, again; the
    oldest span of rows no digest holds, when those rows pass the bound; the
    two oldest digests, when the digests pass it. `{kind, rows, replaces,
    into}`: `rows` are what the call is shown, each with the row refs under
    it (`refs`); `into` is the longer digest the new one takes its place
    under (a stale digest of a lower layer), or None. Pure.

    BRIEF 547: a stale digest is distilled again A LAYER AT A TIME, the
    lowest stale one first: one of rows from its rows, one of digests from
    its own digests' lines. The draft showed a stale digest of digests every
    raw row under it, past the bound, in one call."""
    by_ref = {str(r["ref"]): r for r in rows}
    stale = [d for d in _digests(page) if d.get("stale") and not d.get("retired_at")
             and not any(c.get("stale") for c in children(page, d.get("id")))]
    stale.sort(key=lambda d: (str(d.get("from") or ""), str(d.get("id") or "")))
    for digest in stale:
        below = children(page, digest.get("id"))
        again = _lines_as_rows(below) if below else [
            dict(by_ref[r], refs=[r]) for r in (digest.get("refs") or ()) if r in by_ref]
        if again:
            return {"kind": "again", "rows": again, "replaces": [str(digest.get("id"))],
                    "into": digest.get("merged_into") or None}
        #: BRIEF 548 (planning's rider on 547): a stale digest with nothing
        #: left to show a call (its rows are members no longer rendered, its
        #: layer below all retired) cannot be distilled again, and its parent
        #: waits on it: it is RETIRED, in code, with no call.
        return {"kind": PLAN_RETIRE, "rows": [], "replaces": [str(digest.get("id"))],
                "into": digest.get("merged_into") or None}
    cited = {r for k in (page.get("known") or ()) if isinstance(k, Mapping)
             for r in (k.get("refs") or ())}
    held = digested_refs(page)
    #: BRIEF 961: an overheard row is never distilled for the writer.
    free = sorted((r for r in rows if r["ref"] not in held and r["ref"] not in cited
                   and r.get("held") != pages.HELD_CANDIDATE
                   and r.get("standing") != pages.HEARD),
                  key=lambda r: str(r["when"]))
    if sum(_row_cost(r) for r in free) > INPUT_TOKENS:
        span, spent = [], 0
        for row in free:
            if span and spent + _row_cost(row) > SPAN_TOKENS:
                break
            span.append(dict(row, refs=[row["ref"]]))
            spent += _row_cost(row)
        return {"kind": "rows", "rows": span, "replaces": [], "into": None}
    live = live_digests(page)
    lines = digest_lines_shown(page)
    if len(live) >= 2 and sum(_tokens(x) for x in lines) > INPUT_TOKENS:
        oldest = live[:2]
        return {"kind": "digests", "rows": _lines_as_rows(oldest),
                "replaces": [str(d.get("id")) for d in oldest], "into": None}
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


def plan_holds(page: Mapping[str, Any], plan: Mapping[str, Any]) -> bool:
    """BRIEF 547: is a plan made before the call still the page's, read after
    it: every digest it replaces still there, not retired, and still under
    the digest it was under. Pure."""
    by_id = {str(d.get("id")): d for d in _digests(page)}
    for did in plan.get("replaces") or ():
        digest = by_id.get(str(did))
        if digest is None or digest.get("retired_at") \
                or (digest.get("merged_into") or None) != (plan.get("into") or None):
            return False
    return True


def retire_planned(page: dict[str, Any], plan: Mapping[str, Any], *, now: float) -> bool:
    """BRIEF 548: a retirement plan (`digest_span`'s `retire`) applied to the
    page dict, when the page still holds it: the digest is retired, kept and
    never deleted, and is no longer stale, so the digest it was distilled
    into is redone from the layer that is left. Returns whether it changed."""
    if plan.get("kind") != PLAN_RETIRE or not plan_holds(page, plan):
        return False
    by_id = {str(d.get("id")): d for d in _digests(page)}
    changed = False
    for did in plan.get("replaces") or ():
        digest = by_id.get(str(did))
        if digest is not None and not digest.get("retired_at"):
            digest["stale"], digest["retired_at"] = False, iso(now)
            changed = True
    return changed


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
    refused = cut = 0
    for item in reply.get("lines") or ():
        if not isinstance(item, Mapping) or not str(item.get("text") or "").strip():
            continue
        refs = _cited(item.get("refs"), under)
        if not refs:
            refused += 1
            continue
        if len(lines) < DIGEST_LINES_MAX:
            #: BRIEF 972: kept whole to the guard, as a card's line.
            text, was_cut = kept_whole(item["text"], chars=LINE_GUARD)
            cut += int(was_cut)
            lines.append({"text": text, "refs": refs})
    if not lines:
        return {"lines": 0, "refused": refused, "cut": 0}
    days = sorted(d for d in (_day(row.get("when")) for row in span) if d)
    replaced = set(plan.get("replaces") or ())
    old = _digests(page)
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
    if plan.get("into"):
        #: BRIEF 547: a lower layer distilled again takes its place under the
        #: longer digest, which is then distilled again from its own layer.
        made["merged_into"] = str(plan["into"])
    for digest in spans:
        digest["merged_into"] = made["id"]
        digest["stale"] = False
    page["digests"] = [*old, made]
    page["digest_seq"] = seq
    return {"lines": len(lines), "refused": refused, "cut": cut}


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
    #: BRIEF 952 (d): a digest line is frame and never a source, so a row a
    #: digest holds is shown raw too, inside the same budget (newest first);
    #: a day's episode is a summary and is shown as frame (`card_messages`),
    #: never as a row.
    #: BRIEF 961 (a): an overheard row is NEVER shown to the writer: the
    #: card is cut from the other members alone (its section is `cut_overheard`).
    rows = [r for r in all_rows(store, page, day=day)
            if r.get("kind") != pages.K_DAY and r.get("standing") != pages.HEARD]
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
        #: BRIEF 952 (d, e): a turn row says who said it; the time is the
        #: row's, local, rendered once.
        when = local_when(row.get("when"))
        who = f"{row['who']}: " if row.get("who") else ""
        body.append(f"[{row['token']}] ({row['standing']}, {row['kind']}{mark}"
                    f"{', ' + when if when else ''}) {who}{row['text']}")
    body += list(extra)
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


# ---------------------------------------------------------- reading a reply


#: BRIEF 576: a token as the prompt shows it (`[r3]`, `[d7.2]`), found
#: anywhere inside one ref element.
_TOKEN_RE = re.compile(r"(?<![a-z0-9.])([rd]\d+(?:\.\d+)?)(?![a-z0-9]|\.\d)")


def _ref_items(raw: object) -> list[str]:
    if isinstance(raw, str):
        return [raw]
    return [str(t or "") for t in raw] if isinstance(raw, Sequence) else []


def _cited(raw: object, by_token: Mapping[str, Any]) -> list[str]:
    """`goals.cited`'s rule: only a token the call was SHOWN is a citation.
    A token stands for one row, or (a digest line's token) for the rows under
    that line. BRIEF 576: EVERY shown token inside an element is read
    ("r3, r4", "[r3][r4]", "row r3"): the prompt shows tokens bracketed and
    the checker read one key an element, so a line citing two rows in one
    string was refused as citing none. A token never shown, a bare number
    or a line's id still cites nothing."""
    out: list[str] = []
    for item in _ref_items(raw):
        for key in _TOKEN_RE.findall(item.lower()):
            found = by_token.get(key)
            for ref in ([found] if isinstance(found, str) else list(found or ())):
                if ref and ref not in out:
                    out.append(ref)
    return out


def _sentence_cut(text: str, limit: int) -> str:
    """The longest head of `text` that ends a sentence inside `limit`
    characters, "" when none does."""
    ends = [m.end() for m in _SENTENCE_END.finditer(text) if m.end() <= limit]
    return text[:ends[-1]] if ends else ""


def kept_whole(text: object, *, chars: int | None = None, words: int | None = None
               ) -> tuple[str, bool]:
    """BRIEF 972: a writer's text, its whitespace folded, KEPT WHOLE up to
    `chars` characters or `words` words (the guard); past it, cut at its
    last sentence end inside the guard, or failing one at its last whole
    word with `CUT_MARK`. Never mid-word (a single word longer than the
    guard is the one exception, marked). Returns `(text, cut)`. Pure."""
    flat = " ".join(str(text or "").split())
    if words is not None:
        split = flat.split(" ") if flat else []
        if len(split) <= words:
            return flat, False
        head = " ".join(split[:words])
        return (_sentence_cut(head, len(head))
                or head.rstrip(",;:-–— ") + CUT_MARK), True
    if chars is None or len(flat) <= chars:
        return flat, False
    whole = _sentence_cut(flat, chars)
    if whole:
        return whole, True
    room = chars - len(CUT_MARK)
    head = flat[:room]
    if flat[room] != " " and " " in head:
        head = head[:head.rfind(" ")]
    return head.rstrip(",;:-–— ") + CUT_MARK, True


def read_reply(page: Mapping[str, Any], reply: Mapping[str, Any],
               shown: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    """The reply as card fields, every rule applied in code, and the counts
    of what was refused. Pure; touches nothing."""
    card, counts, _ = _read(page, reply, shown)
    return card, counts


def _by_token(page: Mapping[str, Any], shown: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    #: BRIEF 952 (d): NO SUMMARY OF A SUMMARY AS A SOURCE. A card line cites
    #: rows; a digest line (an older span distilled) and a day's episode are
    #: shown as frame only and are never a citable token (3.9 (a) read
    #: "a card line cites rows or digest lines" until 952).
    del page
    return {str(r["token"]): str(r["ref"]) for r in shown}


def _standings(page: Mapping[str, Any], refs: Sequence[str]) -> list[str]:
    by_ref = {m["ref"]: m for m in pages.members(page)}
    return [str(by_ref[r].get("standing") or "") for r in refs if r in by_ref]


def _line_why(page: Mapping[str, Any], raw: object, refs: Sequence[str],
              by_token: Mapping[str, Any]) -> str:
    """BRIEF 576: why one known line was refused, as the retry and the log
    say it. Pure."""
    items = [i.strip() for i in _ref_items(raw) if i.strip()]
    if not items:
        return "cites no token"
    if not refs:
        return f"cites {', '.join(items)}, not a token shown for this page"
    keys = [k for i in items for k in _TOKEN_RE.findall(i.lower()) if k in by_token]
    marks = [f"{k} ({'/'.join(sorted(set(_standings(page, _cited([k], by_token))))) or 'gone'})"
             for k in dict.fromkeys(keys)]
    return (f"rests only on {', '.join(marks)}: heard and thought rows never hold a known "
            "line alone")


def _gone_why(page: Mapping[str, Any], refs: Sequence[str],
              by_token: Mapping[str, Any]) -> str:
    """BRIEF 603: which of a line's rows left the page (by this reply's own
    ruling, or retracted or superseded while the call ran). Pure."""
    on_page = {m["ref"] for m in pages.members(page)}
    tokens = [t for t, ref in by_token.items() if isinstance(ref, str) and ref in refs
              and ref not in on_page]
    return f"rests on {', '.join(tokens) or 'a row'}, no longer on this page"


def _from_why(member: str, named: Sequence[int], kept_from: Sequence[str],
              any_kept: bool, lines: Sequence[int] = (), gone: Sequence[int] = ()) -> str:
    """BRIEF 576: a gist's or summary's OWN check, given what it names.
    Sound ("") when it rests on a kept line, or when no line is kept and it
    names none (it says what this is and what is not known: a page of
    thoughts alone, like thai-food, has nothing to rest on). Refused when it
    names only lines that were refused (it carries what the card refused),
    or names none while lines are kept (3.3: it names what it rests on).

    **BRIEF 607: A CITATION OF A LINE THAT IS NOT THERE IS DROPPED ON ITS
    OWN.** 576's ruling (b) refused the whole sentence for naming a known
    line the reply did not write, whatever else it named: on 11-22 the
    the-briefing card lost its summary to "known line 5, 6, which does not
    exist" and went a night without a card. Now a number past the reply's
    lines (`lines`, the numbers it wrote) is read as no citation at all, and
    the sentence is judged on the real lines it names (`kept_from` is built
    from those alone). One that names ONLY lines not there rests on nothing:
    refused while lines are kept, and its why says which numbers were not
    there, for the one re-ask (`refusal_note`)."""
    absent = [n for n in named if n not in lines]
    real = [n for n in named if n in lines]
    if kept_from:
        return ""
    if real and any(n in gone for n in real):
        #: BRIEF 603: it rested on a line whose row left the page: not the
        #: reply's fault (`ROWS_GONE`), and the page is asked from what remains.
        return (f"the {member} rests on known lines {', '.join(map(str, real))}, whose "
                "rows left the page")
    if real:
        return (f"the {member} rests on known lines {', '.join(map(str, real))}, none of "
                "which was kept")
    if absent and any_kept:
        return (f"the {member} names known line {', '.join(map(str, absent))}, which does "
                "not exist, and no known line it rests on")
    if any_kept:
        return f"the {member} names no known line it rests on"
    return ""


def _read(page: Mapping[str, Any], reply: Mapping[str, Any],
          shown: Sequence[Mapping[str, Any]]
          ) -> tuple[dict[str, Any], dict[str, int], dict[str, Any]]:
    """`read_reply`, with WHY each part was refused (BRIEF 576): `{"lines":
    [(n, text, why)], "gist": why, "summary": why}`. Pure."""
    by_token = _by_token(page, shown)
    counts = {"lines_uncited": 0, "lines_unknowable": 0, "gist_refused": 0,
              "summary_refused": 0, "unsure_refused": 0, "cut": 0}

    def whole(raw: object, **guard: int) -> str:
        #: BRIEF 972: kept whole to the guard; a cut past it is counted.
        text, cut = kept_whole(raw, **guard)
        counts["cut"] += int(cut)
        return text

    notes: dict[str, Any] = {"lines": [], "gist": "", "summary": "", "gone": [],
                             "gist_gone": False, "summary_gone": False,
                             #: BRIEF 607: the numbers of the lines kept, and the
                             #: numbers each sentence named that were not there.
                             "kept": [], "gist_absent": [], "summary_absent": []}
    on_page = {m["ref"] for m in pages.members(page)}
    gone: list[int] = []
    known: list[dict[str, Any]] = []
    index: dict[int, str] = {}
    written: list[int] = []
    for n, item in enumerate(reply.get("known") or (), 1):
        if not isinstance(item, Mapping) or not str(item.get("text") or "").strip():
            continue
        written.append(n)
        refs = _cited(item.get("refs"), by_token)
        text = whole(item["text"], chars=LINE_GUARD)
        if not refs:
            counts["lines_uncited"] += 1
            notes["lines"].append((n, text, _line_why(page, item.get("refs"), refs, by_token)))
            continue
        line = stamp({"text": text, "refs": refs}, page)
        if line is None and any(r not in on_page for r in refs):
            #: BRIEF 603: a row it rests on left the page (this reply's own
            #: ruling, or retracted or superseded while the call ran): the
            #: line goes with its row, and is not the reply's error.
            gone.append(n)
            notes["gone"].append((n, text, _gone_why(page, refs, by_token)))
            continue
        if line is None:
            counts["lines_unknowable"] += 1
            notes["lines"].append((n, text, _line_why(page, item.get("refs"), refs, by_token)))
            continue
        if len(known) < KNOWN_MAX and line["id"] not in {k["id"] for k in known}:
            known.append(line)
            index[n] = line["id"]

    def named(raw: object) -> list[int]:
        out: list[int] = []
        for value in raw if isinstance(raw, Sequence) and not isinstance(raw, str) else ():
            try:
                out.append(int(value))
            except (TypeError, ValueError):
                continue
        return out

    def rests_on(raw: object) -> list[str]:
        out = []
        for value in named(raw):
            found = index.get(value)
            if found and found not in out:
                out.append(found)
        return out

    notes["kept"] = sorted(index)
    for member in ("gist", "summary"):
        notes[f"{member}_absent"] = [n for n in named(reply.get(f"{member}_from"))
                                     if n not in written]
    gist = whole(reply.get("gist"), words=GIST_GUARD)
    gist_from = rests_on(reply.get("gist_from"))
    why = _from_why("gist", named(reply.get("gist_from")), gist_from, bool(known), written,
                    gone)
    if gist and gist.endswith("?"):
        why = "the gist is a question"
    if gist and why:
        counts["gist_refused"] += 1
        notes["gist"] = why
        notes["gist_gone"] = why.endswith(_LEFT_THE_PAGE)
        gist, gist_from = "", []
    summary = whole(reply.get("summary"), words=SUMMARY_GUARD)
    summary_from = rests_on(reply.get("summary_from"))
    why = _from_why("summary", named(reply.get("summary_from")), summary_from, bool(known),
                    written, gone)
    if summary and why:
        counts["summary_refused"] += 1
        notes["summary"] = why
        notes["summary_gone"] = why.endswith(_LEFT_THE_PAGE)
        summary, summary_from = "", []
    unsure = []
    for item in reply.get("unsure") or ():
        refs = _cited(item.get("refs"), by_token) if isinstance(item, Mapping) else []
        if len(refs) < 2 or not str(item.get("text") or "").strip():
            counts["unsure_refused"] += 1
            continue
        if len(unsure) < UNSURE_MAX:
            unsure.append({"text": whole(item["text"], chars=LINE_GUARD), "refs": refs})
    #: BRIEF 726: a gap line he denied the premise of is retired; the writer
    #: never writes it back.
    gone = retired_ids(page)
    missing = [whole(m, chars=LINE_GUARD)
               for m in [m for m in (reply.get("missing") or ()) if str(m or "").strip()
                         and kid(" ".join(str(m).split())) not in gone][:MISSING_MAX]]
    return ({"gist": gist, "gist_from": gist_from, "summary": summary,
             "summary_from": summary_from, "known": known, "missing": missing,
             "unsure": unsure}, counts, notes)


#: BRIEF 575: the error class a refused card's try carries (`ask`, `card_failed`).
EMPTY_CARD = "EmptyCard"
#: BRIEF 603: the class of a reply that is no card ONLY because a row its gist
#: or summary rested on left the page (its own `not_about` ruling, or a fact
#: retracted or superseded while the call ran). Never a failed card: its
#: rulings are applied and the page is asked again from what remains, or is
#: not due when nothing remains (`apply_reply`, `nightly`).
ROWS_GONE = "RowsGone"
_LEFT_THE_PAGE = "whose rows left the page"


def _ruled_out(page: Mapping[str, Any], reply: Mapping[str, Any],
               by_token: Mapping[str, str]) -> set[str]:
    """The refs `apply_reply`'s rulings would unfile from this page: the
    first `NOT_ABOUT_MAX` `not_about` items naming a member not keyed to it.
    Pure."""
    out: set[str] = set()
    for item in list(reply.get("not_about") or ())[:NOT_ABOUT_MAX]:
        if not isinstance(item, Mapping):
            continue
        ref = next(iter(_cited([item.get("ref")], by_token)), "")
        m = pages.member(page, ref) if ref else None
        if m is not None and not keyed_to(page, m):
            out.add(ref)
    return out


def _left(page: Mapping[str, Any], reply: Mapping[str, Any],
          shown: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The page as the reply's own rulings leave it (`_ruled_out`). Pure."""
    gone = _ruled_out(page, reply, {str(r["token"]): str(r["ref"]) for r in shown})
    return {**page, "members": [m for m in pages.members(page) if m.get("ref") not in gone]}


def _refused_lines(notes: Mapping[str, Any]) -> str:
    return "; ".join(f"known line {n} ({why})" for n, _, why in notes["lines"])


def card_refused(page: Mapping[str, Any], reply: Mapping[str, Any],
                 shown: Sequence[Mapping[str, Any]]) -> str:
    """BRIEF 575: why this reply is NOT A CARD, or "" when it is one. A card
    has a gist and a summary: the reply's own are empty or blank, or each is
    refused in code as `read_reply` reads it over the rows the rulings
    leave (its own check, `_from_why`, or a question). Read before
    anything is applied, so a refused reply changes nothing. Pure.

    BRIEF 576: a gist and summary sound by their own check are a card with
    whatever lines were kept, none included; the why names each refused
    line and its reason, for 555's WARNING and the kept attempt."""
    for member in ("gist", "summary"):
        if not str(reply.get(member) or "").strip():
            return f"{EMPTY_CARD}: the reply's {member} is empty"
    card, _, notes = _read(_left(page, reply, shown), reply, shown)
    gone = [m for m in ("gist", "summary") if not card[m].strip() and notes[f"{m}_gone"]]
    for member in ("gist", "summary"):
        if not card[member].strip() and member not in gone:
            lines = _refused_lines(notes)
            return (f"{EMPTY_CARD}: the reply's {member} was refused "
                    f"({notes[member] or 'it rests on no known line kept'})"
                    + (f"; refused: {lines}" if lines else ""))
    if gone:
        #: BRIEF 603: the only thing wrong is a row that left the page.
        return (f"{ROWS_GONE}: " + "; ".join(notes[m] for m in gone) + "; gone: "
                + "; ".join(f"known line {n} ({why})" for n, _, why in notes["gone"]))
    return ""


def not_a_card(page: Mapping[str, Any], reply: Mapping[str, Any],
               shown: Sequence[Mapping[str, Any]]) -> str:
    """BRIEF 603: `ask`'s check. `card_refused`, except that a reply refused
    only for a row that left the page (`ROWS_GONE`) is an answer: it is not
    asked again, and its rulings are applied at the write. Pure."""
    why = card_refused(page, reply, shown)
    return "" if why.startswith(ROWS_GONE) else why


#: BRIEF 576: the error class of a reply that is a card but kept no known
#: line on a page that shows a row able to hold one: asked again (`ask`'s
#: `again`), and kept as the card when the retry is no better.
LINES_REFUSED = "LinesRefused"


def _knowable_tokens(page: Mapping[str, Any], shown: Sequence[Mapping[str, Any]]) -> list[str]:
    """The tokens shown whose rows can hold a known line (told, found or
    seen). BRIEF 952: rows only. Pure."""
    by_token = _by_token(page, shown)
    return [t for t in [str(r["token"]) for r in shown]
            if any(s in pages.KNOWABLE for s in _standings(page, _cited([t], by_token)))]


def lines_wanting(page: Mapping[str, Any], reply: Mapping[str, Any],
                  shown: Sequence[Mapping[str, Any]]) -> str:
    """BRIEF 576: why a reply that IS a card should be asked again, or "":
    it kept no known line while a row shown can hold one. Pure."""
    left = _left(page, reply, shown)
    card, _, notes = _read(left, reply, shown)
    if card["known"]:
        return ""
    can = _knowable_tokens(left, shown)
    if not can:
        return ""
    lines = _refused_lines(notes)
    return (f"{LINES_REFUSED}: no known line was kept, and {', '.join(can)} can hold one"
            + (f"; refused: {lines}" if lines else ""))


#: BRIEF 588: the error class of a reply that keeps a link on no row about
#: both pages: asked again once (`ask`'s `again`), told each refused pair.
LINKS_REFUSED = "LinksRefused"


def _refused_keeps(page: Mapping[str, Any], reply: Mapping[str, Any],
                   shown: Sequence[Mapping[str, Any]]) -> list[tuple[str, str, str]]:
    from . import page_links

    by_token = _by_token(page, shown)
    return page_links.refused_keeps(page, reply, lambda raw: _cited(raw, by_token))


def links_wanting(page: Mapping[str, Any], reply: Mapping[str, Any],
                  shown: Sequence[Mapping[str, Any]]) -> str:
    """BRIEF 588: why a reply should be asked again for its link keeps, or
    "": a keep it made rests on no row shown, or only on a roll-up. Pure."""
    bad = _refused_keeps(page, reply, shown)
    return (f"{LINKS_REFUSED}: " + "; ".join(f"the keep of {t} ({why})" for t, _, why in bad)
            if bad else "")


def wanting(page: Mapping[str, Any], reply: Mapping[str, Any],
            shown: Sequence[Mapping[str, Any]]) -> str:
    """576's `lines_wanting` and 588's `links_wanting`, as one retry's why."""
    return "; ".join(w for w in (lines_wanting(page, reply, shown),
                                 links_wanting(page, reply, shown)) if w)


def _span(tokens: Sequence[str]) -> str:
    rows = [t for t in tokens if t.startswith("r")]
    out = [f"r1 to r{len(rows)}"] if len(rows) > 1 else rows
    return ", ".join(out + [t for t in tokens if not t.startswith("r")])


def refusal_note(page: Mapping[str, Any], reply: Mapping[str, Any],
                 shown: Sequence[Mapping[str, Any]]) -> str:
    """BRIEF 576: what the retry is told beyond 553's note: each part of the
    last reply refused and why, every token shown for this page, and which
    of them can hold a known line (or that none can, and what the card is
    then). Pure."""
    left = _left(page, reply, shown)
    card, _, notes = _read(left, reply, shown)
    out = ["What was refused in your last reply:"]
    out += [f"- known line {n} (\"{text}\"): {why}." for n, text, why in notes["lines"]]
    out += [f"- {notes[m]}." for m in ("gist", "summary") if notes[m]]
    if len(out) == 1 and not card["known"]:
        out.append("- no known line was written.")
    #: BRIEF 588: each link keep refused for what it rests on, and why.
    out += [f"- the keep of link {t} (to page {other}): {why}. Keep it only "
            "citing in refs a row shown for this page that is about both pages, or refuse it."
            for t, other, why in _refused_keeps(page, reply, shown)]
    tokens = [str(r["token"]) for r in shown]
    out.append(f"The tokens shown for this page: {_span(tokens) or 'none'}. Cite each in "
               "refs as its own item, like \"r3\".")
    can = _knowable_tokens(left, shown)
    if can:
        out.append("The rows that can hold a known line (told, found or seen): "
                   f"{', '.join(can)}. A known line cites at least one of them; gist_from "
                   "and summary_from number the known lines you keep (1 is the first).")
    else:
        out.append("No row shown for this page is told, found or seen, so no known line can "
                   "be written: write known as [], gist_from and summary_from as [], and let "
                   "the gist and summary state nothing as fact: only what was thought "
                   "or is not known, in those terms (\"I wonder whether\", "
                   "\"I don't know yet\").")
    #: BRIEF 607: THE ONE RE-ASK STATES THE LINE NUMBERS THAT EXIST. Asked
    #: only when a sentence rested on no real line (`card_refused`); the
    #: numbers are those of the known lines kept from the reply it follows.
    absent = sorted({n for m in ("gist", "summary") if notes[m]
                     for n in notes[f"{m}_absent"]})
    if card["known"] and (absent or any(notes[m] for m in ("gist", "summary"))):
        valid = ", ".join(map(str, notes["kept"]))
        out.append(f"The known lines kept from your last reply are numbered {valid}, so "
                   f"gist_from and summary_from may name only {valid}"
                   + (f" (it named {', '.join(map(str, absent))}, which do not exist)"
                      if absent else "")
                   + ". If you write different known lines, number them from 1 as you "
                   "write them and name only those numbers.")
    return "\n".join(out)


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


def name_refs(name: object, shown: Sequence[Mapping[str, Any]]) -> list[str]:
    """BRIEF 550: the knowable rows the call was shown that hold every word of
    `name`: what an admitted alias rests on, so it is struck with them
    (`strike_names`) like any other line. Pure."""
    from . import subject as _subject

    mine = frozenset(_subject.words(name))
    return [str(r["ref"]) for r in shown if mine and r.get("standing") in pages.KNOWABLE
            and mine <= frozenset(_subject.words(r.get("text")))]


def strike_names(page: dict[str, Any], ref: str) -> bool:
    """BRIEF 550: a row left the page: a name resting on no row left is
    struck from the page's `names`, at once and in code, as a known line is
    (`strike`). The caller puts the page's names on its interest entry
    (`pages.sync_names`). Returns whether the names changed."""
    grounds = page.get("names_from")
    if not isinstance(grounds, Mapping) or not any(ref in (v or ()) for v in grounds.values()):
        return False
    left = {str(n): [r for r in (v or ()) if r != ref] for n, v in grounds.items()}
    page["names_from"] = {n: v for n, v in left.items() if v}
    page["names"] = [str(n) for n in (page.get("names") or ()) if left.get(str(n))]
    return True


def keyed_to(page: Mapping[str, Any], m: Mapping[str, Any]) -> bool:
    """Did this row come to this page by a key that NAMES the page (a
    `fact.<who>` row on `<who>`'s page, the person's own record)? Such a row
    stands until it is withdrawn (3.5); the writer cannot rule it out."""
    if m.get("kind") == pages.K_PERSON:
        return True
    return m.get("kind") == pages.K_FACT and pages.fact_who(m.get("ref")) == page.get("id")


# ------------------------------------------------- applying one page's reply


#: BRIEF 551: the writer's changes to the interests row, each a function of
#: the row, so `write_card` can put them on the row AS IT IS NOW when it moved
#: under the save (`interests.save_reapplied`) without re-applying the reply.
Ops = list[Callable[[dict[str, Any]], Any]]


def _hold_apart(state: dict[str, Any], a: str, b: str) -> bool:
    """The pair on the row's apart list; False when it is no pair or held. Pure."""
    pair = sorted((a, b))
    held = [sorted(str(x) for x in p) for p in (state.get(interests.APART_MEMBER) or ())
            if isinstance(p, (list, tuple))]
    if not all(pair) or pair[0] == pair[1] or pair in held:
        return False
    state[interests.APART_MEMBER] = [*held, pair]
    return True


def _apart(store: StoreLike, state: dict[str, Any], a: str, b: str, *, now: float,
           ops: Ops | None = None) -> bool:
    if not _hold_apart(state, a, b):
        return False
    if ops is not None:
        ops.append(lambda st: _hold_apart(st, a, b))
    pair = sorted((a, b))
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": pages.EV_APART, "page": pair[0], "other": pair[1],
        "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True


def ruled_subject(item: Mapping[str, Any]) -> tuple[str, bool]:
    """BRIEF 734: the subject a `not_about` ruling says its row belongs to,
    as `(name, is_a_person)`: the writer's `belongs_to` (a `person:` prefix,
    or its reason naming that same name after a person cue, makes it a
    person), else the subject its REASON names (`pages.named_subject`: "About
    identifying Jon Funk." is the person Jon Funk). `("", False)` when it
    names none. Pure."""
    belongs = " ".join(str(item.get("belongs_to") or "").split())
    said, person = pages.named_subject(item.get("reason"))
    if not belongs:
        return said, person
    if belongs.lower().startswith("person:"):
        return belongs.split(":", 1)[1].strip(), True
    return belongs, bool(person and said and pages.person_id(said) == pages.person_id(belongs))


def folded_here(state: Mapping[str, Any], here: str, belongs: object,
                lexicon: Any = None) -> str:
    """BRIEF 964 (b): the id of an entry merged into page `here` that the
    subject `belongs` names (the one matcher, `interests.same_subject`), or
    "". Such a subject IS this page. Pure."""
    if not str(belongs or "").strip() or not here:
        return ""
    for entry in interests.entries(state, status=None):
        if not entry.get(interests.MERGED_INTO_FIELD):
            continue
        target = interests._merged_target(state, entry)
        if str(target.get(interests.ID_FIELD) or "") == here and interests.same_subject(
                belongs, entry.get("topic"), lexicon):
            return str(entry.get(interests.ID_FIELD) or "")
    return ""


def _belongs(store: StoreLike, state: dict[str, Any], page: Mapping[str, Any],
             m: Mapping[str, Any], belongs: str, *, now: float, forgotten: set[str],
             lexicon: Any, ops: Ops | None = None,
             kind: str = interests.KIND_SUBJECT,
             seats: list[dict[str, Any]] | None = None) -> tuple[dict[str, Any] | None, bool]:
    """The interest entry a ruled-out row is said to belong to: an existing
    page's, or a new one minted under the usual refusal; none for an entry
    merged into this page (BRIEF 964 (b): it is this page, never revived
    here). `(entry, whether the interests row changed)`. BRIEF 734:
    a subject named as a person is minted as a person (`kind`), and only
    from a told, found or seen row (`pages.mint_refusal`)."""
    here = str(page.get("id") or "")
    if folded_here(state, here, belongs, lexicon):
        #: BRIEF 964 (b): THE SILENT UN-MERGE ENDS. A subject merged into
        #: this page IS this page: nothing is revived, no pair held apart
        #: (`apply_reply` keeps the row). An undo is a recorded act
        #: (`page_same.unmerge`, `tools/undo_page_merge.py`).
        return None, False
    entry = pages.resolve_entry(state, subject=belongs, lexicon=lexicon)
    if entry is not None and entry.get(pages.HELD_FIELD):
        #: BRIEF 922: a page set back to a candidate, named again: made a
        #: page when this row is an independent mention, else filed nowhere.
        cand = pages.candidate_for(store, entry_id=str(entry.get(interests.ID_FIELD) or ""))
        return _second(store, state, cand, m, now=now, forgotten=forgotten, ops=ops,
                       seats=seats)
    if entry is not None:
        return (None, False) if str(entry.get(interests.ID_FIELD) or "") == here \
            else (entry, False)
    if pages.is_read_ref(m.get("ref")):
        #: BRIEF 922: ONE STRAY READ DOES NOT START A SUBJECT. A page this
        #: read alone would start is held as a candidate (the read filed
        #: nowhere); a second, independent mention makes it the page.
        cand = pages.candidate_for(store, belongs, lexicon=lexicon)
        if cand is None:
            pages.hold_candidate(store, belongs, kind=kind, member_=m, from_page=here,
                                 now=now)
            return None, False
        return _second(store, state, cand, m, now=now, forgotten=forgotten, ops=ops,
                       seats=seats)
    made = pages.mint(store, state, belongs, kind=kind,
                      ref=str(m.get("ref")), now=now, standing=str(m.get("standing")),
                      forgotten=forgotten)
    if made is not None and ops is not None:
        ident, topic, ref = (str(made.get(interests.ID_FIELD) or ""), made.get("topic"),
                             str(m.get("ref")))

        def remint(st: dict[str, Any]) -> None:
            #: The same id the moved row was filed under, not a fresh mint.
            if interests.by_id(st, ident) is None:
                interests.touch(st, topic, source=interests.SOURCE_FILED, ref=ref, now=now,
                                ident=ident, kind=kind)
        ops.append(remint)
    return made, made is not None


def _second(store: StoreLike, state: dict[str, Any], cand: Mapping[str, Any] | None,
            m: Mapping[str, Any], *, now: float, forgotten: set[str], ops: Ops | None,
            seats: list[dict[str, Any]] | None) -> tuple[dict[str, Any] | None, bool]:
    """BRIEF 922: `m` names an open candidate: when it is an independent
    mention, the candidate is made a page (`pages.revive`; appended to
    `seats`, for `refile_ruled` to seat its read on the page beside `m`) and
    its entry returned for `m` to be filed on; else `(None, False)`, `m`
    filed nowhere."""
    if cand is None or not pages.independent(store, cand, m):
        return None, False
    ref = str(m.get("ref") or "")
    entry = pages.revive(store, state, cand, now=now, by_ref=ref, forgotten=forgotten)
    if entry is None:
        return None, False
    if ops is not None:
        ops.append(pages.revive_op(entry, ref=ref, now=now))
    if seats is not None:
        seats.append(dict(cand))
    return entry, True


def refile_ruled(store: StoreLike, state: dict[str, Any], page: Mapping[str, Any],
                 m: Mapping[str, Any], item: Mapping[str, Any], *, now: float,
                 forgotten: set[str], lexicon: Any = None, ops: Ops | None = None,
                 by_meaning: bool = True) -> tuple[str, dict[str, Any] | None, bool]:
    """BRIEF 734 (1), 560: a row ruled out of `page` by `item` (a `not_about`
    ruling: `reason`, and `belongs_to` if the writer said) is RE-FILED under
    the subject the ruling names (`ruled_subject`), found or minted (a person
    as `person:<name>`; a page only from a told, found or seen row), as a
    candidate there, and the two pages are held apart. Returns `(the page id
    it went to or "", that page's dict when the row was filed on it, whether
    the interests row changed)`: the caller saves the page and the interests
    row, and unfiles. `tools/repair_734.py` runs this too.

    BRIEF 932: an EXISTING page the subject names is only nominated
    (`pages.note_refile_due`; returned as `("", None, ...)`), judged by
    meaning in the brain's leg. `by_meaning=False` is the closed 734
    repair's, which re-files rulings already made as it always did."""
    belongs, person = ruled_subject(item)
    if not belongs:
        return "", None, False
    ref = str(m.get("ref") or "")
    seats: list[dict[str, Any]] = []
    entry, changed = _belongs(store, state, page, m, belongs, now=now, forgotten=forgotten,
                              lexicon=lexicon, ops=ops,
                              kind=interests.KIND_PERSON if person else interests.KIND_SUBJECT,
                              seats=seats)
    ident = str((entry or {}).get(interests.ID_FIELD) or "")
    if not ident or ident in forgotten:
        return "", None, changed
    if by_meaning and not changed and not seats:
        #: BRIEF 932: the subject's EXISTING page, found by its words, is only
        #: NOMINATED: the row waits for the judgement by meaning
        #: (`pages.due_matched`), never filed here by the word lookup. The
        #: pair is still held apart; a page minted for it is filed as before.
        pages.note_refile_due(store, m, from_page=str(page["id"]), nominee=ident, now=now)
        return "", None, _apart(store, state, str(page["id"]), ident, now=now, ops=ops)
    moved: dict[str, Any] | None = None
    other = pages.load_page(store, ident) or pages.empty_page(ident)
    other["name"] = str(entry.get("topic") or "")
    other["kind"] = interests.kind_of(entry)
    other["merged_into"] = ""
    for cand in seats:
        #: BRIEF 922: the candidate this row made a page: its read is filed
        #: on it first (the caller saves the page with `m` on it).
        if pages.seat(store, other, cand, now=now, by_ref=ref):
            moved = other
    if pages.file(store, other, ref, kind=str(m.get("kind")), via=pages.VIA_MATCHED,
                  standing=str(m.get("standing")), now=now, of=m.get("at"),
                  text=str(m.get("text") or ""), moved_from=str(page["id"])):
        moved = other
    if _apart(store, state, str(page["id"]), ident, now=now, ops=ops):
        changed = True
    return ident, moved, changed


def apply_reply(store: StoreLike, state: dict[str, Any], page: dict[str, Any],
                reply: Mapping[str, Any], shown: Sequence[Mapping[str, Any]], *,
                now: float, forgotten: set[str], lexicon: Any = None,
                ops: Ops | None = None, seen: Mapping[str, str] | None = None
                ) -> dict[str, Any]:
    """One page's reply, applied: rulings first (`not_about`, so the card is
    read against the rows that stay), then the card, the kept candidates, the
    version, the page row. Returns the page's run record. BRIEF 551: every
    change it makes to the interests row is also appended to `ops`.

    BRIEF 575: A REPLY THAT IS NOT A CARD IS REFUSED HERE (`card_refused`),
    before any ruling or line is applied: the page keeps the card it had,
    no `page.revised` is written, and the run is `{"refused": why}`.

    BRIEF 603: A REPLY THAT IS NO CARD ONLY BECAUSE A ROW LEFT THE PAGE
    (`ROWS_GONE`) has its rulings applied (a card line citing a row ruled
    out is struck, as any unfiling strikes it) and writes no card: the run
    is `{"gone": why}` and the page is left due, to be asked from what
    remains; with no row left it is not due at all (`wants_card`)."""
    refused_why = card_refused(page, reply, shown)
    gone = refused_why.startswith(ROWS_GONE)
    if refused_why and not gone:
        return {"at": iso(now), "refused": refused_why}
    by_token = {str(r["token"]): str(r["ref"]) for r in shown}
    run: dict[str, Any] = {"at": iso(now), "unfiled": 0, "not_about_refused": 0,
                           "moved": 0, "kept": 0, "interests_changed": False, "stays": 0}
    old = card_view(page) if has_card(page) else None
    #: BRIEF 572: at most `NOT_ABOUT_MAX` rulings a write; the rest wait.
    rulings: list[tuple[Mapping[str, Any], str, dict[str, Any]]] = []
    for item in list(reply.get("not_about") or ())[:NOT_ABOUT_MAX]:
        if not isinstance(item, Mapping):
            continue
        ref = next(iter(_cited([item.get("ref")], by_token)), "")
        m = pages.member(page, ref) if ref else None
        if m is None or keyed_to(page, m):
            run["not_about_refused"] += 1
            continue
        rulings.append((item, ref, m))
    #: BRIEF 734: a row that may start its subject's page (told, found,
    #: seen) is moved first, so a goal (thought) ruled out beside its own
    #: findings finds the page they started. Stable otherwise.
    rulings.sort(key=lambda r: str(r[2].get("standing")) not in pages.MINTING)
    for item, ref, m in rulings:
        if folded_here(state, str(page.get("id") or ""), ruled_subject(item)[0], lexicon):
            #: BRIEF 964 (b): the subject it names was merged into this
            #: page, so it IS this page: the row stays, nothing is revived,
            #: no pair is held apart.
            run["stays"] += 1
            continue
        #: BRIEF 734 (560): "unfiled and re-filed under the subject it names":
        #: the writer's `belongs_to`, else the subject its reason names.
        to, moved, changed = refile_ruled(store, state, page, m, item, now=now,
                                          forgotten=forgotten, lexicon=lexicon, ops=ops)
        if moved is not None:
            pages.save_page(store, moved, now=now)
            run["moved"] += 1
        run["interests_changed"] = run["interests_changed"] or changed
        #: `strike=False`: the card is rewritten just below from this reply
        #: (BRIEF 603: unless no card is, `gone`: its struck lines go now).
        if pages.unfile(store, page, ref, why=str(item.get("reason") or "not about this"),
                        now=now, to=to, strike=gone):
            run["unfiled"] += 1
    if gone:
        run["gone"] = refused_why
        page["dirty"] = True
        return run
    card, refused = read_reply(page, reply, shown)
    run.update(refused)
    #: 3.5: the names the rows use for this subject go on its interest entry
    #: (`names`), where the one matcher's alias rule reads them. BRIEF 550:
    #: each write's grounded names ARE the page's names, as its known lines
    #: are its card (the draft only ever added); each rests on the rows it
    #: was grounded in (`names_from`), and a reply that says nothing about
    #: names leaves them as they are.
    entry = interests.by_id(state, str(page["id"]))
    if entry is not None and "names" in reply:
        names, run["names_refused"] = accept_names(store, state, page, reply.get("names"),
                                                   shown, lexicon)
        page["names"] = names
        page["names_from"] = {n: name_refs(n, shown) for n in names}
        if names != list(entry.get(interests.NAMES_FIELD) or ()):
            pid = str(page["id"])

            def put_names(st: dict[str, Any], *, pid: str = pid,
                          names: tuple[str, ...] = tuple(names)) -> None:
                e = interests.by_id(st, pid)
                if e is not None:
                    e[interests.NAMES_FIELD] = list(names)

            put_names(state)
            #: BRIEF 550: on `ops` too, so a moved interests row under
            #: `write_card`'s save keeps them (the draft dropped them there).
            if ops is not None:
                ops.append(put_names)
            run["interests_changed"] = True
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
    #: BRIEF 576 (ruling b): no known line kept, so nothing on it is fact.
    if card["known"]:
        page.pop(CARD_STANDING, None)
    else:
        page[CARD_STANDING] = card_standing(page, shown)
    #: An earlier line known again leaves `earlier`; the rest are kept.
    again = {k["id"] for k in card["known"]}
    page["earlier"] = [dict(k) for k in (page.get("earlier") or ())
                       if isinstance(k, Mapping) and k.get("id") not in again]
    page["stale"] = {}
    page["short"] = cut_short(page)
    #: BRIEF 961 (a, d): the heard members held in their own section, cut in
    #: code at every write (the existing ones move in at the first).
    cut_overheard(store, page)
    age(page, now=now, seen=seen)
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


def empty_card(page: Mapping[str, Any]) -> bool:
    """BRIEF 575: a page carded with no gist or no summary (what the 11-21
    window stored before `card_refused`). Such a card is DUE, and goes with
    the never-written (`due_pages`), until a whole card is written: so every
    empty card the store holds is made due by the landing itself, read off
    the row on every listing, with no row rewritten or deleted. Pure."""
    return has_card(page) and not (str(page.get("gist") or "").strip()
                                   and str(page.get("summary") or "").strip())


#: BRIEF 955: the card attempt the cite check refused keeps the members it
#: was asked over (`card_failed`); the page is not asked again until it holds
#: a member that set did not. Cleared by the card a later call writes.
REFUSED_ON = "card_refused_on"
#: BRIEF 955: the events on an unchanged page that only its writer answers:
#: a proposed link to rule on (`page_links.PROPOSED_JUMP_WHY`, 772) and a
#: goal on the page closing (`pages._note_closed_goals`). Every other jump (a
#: cited row withdrawn, a row under a digest leaving, a linked page rewritten)
#: is answered in code or is no news to this page, and makes nothing due.
_GOAL_CLOSED_RE = re.compile(r"^goal .+ closed$")


def owed_answer(page: Mapping[str, Any]) -> bool:
    """BRIEF 955: does the page hold an event only its writer answers. Pure."""
    from .page_links import PROPOSED_JUMP_WHY

    for j in page.get("jumps") or ():
        why = str(j.get("why") or "") if isinstance(j, Mapping) else ""
        if why == PROPOSED_JUMP_WHY or _GOAL_CLOSED_RE.match(why):
            return True
    return False


def refused_unchanged(page: Mapping[str, Any]) -> bool:
    """BRIEF 955: the cite check refused this page's card on members it
    still holds, and it has gained none since. Pure."""
    on = page.get(REFUSED_ON)
    if not isinstance(on, list):
        return False
    return {str(m.get("ref")) for m in pages.members(page)} <= {str(r) for r in on}


def wants_card(page: Mapping[str, Any], now: float | None = None) -> bool:
    """Is this page due a write tonight: live (not forgotten, not merged
    away), holding rows, and never written (or an empty card, 575), or its
    page CHANGED since its card (BRIEF 955): it gained a member (`dirty`,
    3.3) or holds an event its writer answers (`owed_answer`).

    BRIEF 955: A CARD IS DUE ONLY WHEN ITS PAGE CHANGED. Two arms that cut a
    card again from the same members are gone: `digest_due` (547: the live
    nights of 12-09 to 12-11 cut a large page's card after every digest, 65
    rewrites of 18 pages in one window with no row filed between) is a
    digest owed, done without the card (`digest_owed`); and the want against
    its bar (546) was a schedule over unchanged members. A card the cite
    check refused is not asked again on the members it was refused on
    (`refused_unchanged`). `now` is kept for the callers' signature."""
    if page.get("forgotten") or page.get("merged_into") or not pages.members(page):
        return False
    if not writable(page):
        #: BRIEF 961: nothing but overheard talk (and day frames): no card
        #: is cut from it; due only to cut its section (`settle`).
        return overheard_owed(page)
    if refused_unchanged(page):
        return False
    if not has_card(page) or empty_card(page):
        return True
    #: BRIEF 961 (d): the one re-cut that moves the heard members apart.
    return bool(page.get("dirty")) or owed_answer(page) or overheard_owed(page)


def writable(page: Mapping[str, Any]) -> bool:
    """BRIEF 961: does the page hold a member a card may be cut from: one
    not overheard and not a day's frame (`rows_shown`'s rule). Pure."""
    return any(not is_heard(m) and m.get("kind") != pages.K_DAY
               for m in pages.members(page))


def digest_owed(page: Mapping[str, Any]) -> bool:
    """BRIEF 955: a carded page still over its bound (547's `digest_due`)
    and not due a card: its next span is distilled tonight, its card is not
    cut again. Pure."""
    return (bool(page.get("digest_due")) and not page.get("forgotten")
            and not page.get("merged_into") and bool(pages.members(page))
            and not wants_card(page))


def due_pages(store: StoreLike, *, now: float) -> list[dict[str, Any]]:
    """The pages to write tonight, in order: one the last night did not
    reach first, then one never written, then the strongest (3.9 (b):
    "strongest first, inside the leg's deadline")."""
    due = [p for p in pages.all_pages(store) if wants_card(p, now)]
    #: BRIEF 553: a page whose card reply failed to parse goes first too.
    return sorted(due, key=lambda p: (0 if p.get("unreached_at") or p.get("card_failed_at")
                                      else 1,
                                      0 if not has_card(p) or empty_card(p) else 1,
                                      -abs(float(p.get("charge") or 0.0)), str(p["id"])))


def run_clock() -> float:
    return interests.run_clock()


def turn_clock() -> float:
    """BRIEF 570: the clock a pass's turn is measured on. One seam."""
    return time.monotonic()


def window_clock() -> float:
    """BRIEF 570: the clock the window's end is read against (epoch). One seam."""
    return time.time()


def _prior_pass(digest: Any) -> dict[str, Any]:
    """BRIEF 570: this leg's own last pass in THIS window, when it yielded
    (the pool hands it back on `upstream`), else {}."""
    upstream = getattr(digest, "upstream", None) or {}
    prior = upstream.get(FACULTY) if isinstance(upstream, Mapping) else None
    from .nightly import YIELD_KEY

    return dict(prior) if isinstance(prior, Mapping) and prior.get(YIELD_KEY) else {}


def nightly(store: StoreLike, digest: Any, target_date: _date, *,
            tz: str = DEFAULT_TZ, now: float | None = None) -> dict[str, Any]:
    """The `page_cards` leg, ORDER 62: one model call per due page, inside
    the leg's deadline. A page it does not reach stays due. If no model ever
    answered, the outcome says so in the pool's own words (`ok: False` with
    the gateway's `why`), so the night is stamped deferred and offered again;
    everything this leg writes is idempotent, so a retry repeats nothing.

    543: NO WRITE RESTS ON A READ MADE BEFORE A CALL. The rows a call is
    shown are read outside any lock; the page and the interests row are read
    AGAIN after the call, under `interests.LOCK` (`write_card`), so a fact
    the memory tools filed while the model was answering is not dropped by
    this leg's save. The lock is never held across a call."""
    from . import subject as _subject
    from .becoming import ref_epoch
    from .nightly import HELD_WHY, YIELD_KEY, deferrable_why

    day = target_date.isoformat()
    now = max(run_clock() if now is None else float(now), ref_epoch(target_date, tz=tz))
    started = turn_clock()
    lex = _subject.lexicon(store, interests_state=interests.load(store))
    #: BRIEF 570: the window's end bounds the leg; a pass after a yield
    #: carries the window's tally on and does not ask a page that already
    #: failed tonight again (553: a failed page goes first the NEXT night).
    window_end = getattr(digest, "window_end", None)
    prior = _prior_pass(digest)
    prior_card = prior.get("card") if isinstance(prior.get("card"), Mapping) else {}
    tried ={str(k).split("#", 1)[0] for k in (prior.get("failed") or {})}
    out: dict[str, Any] = {"ok": True, "date": day, "due": 0,
                           "calls": int(prior.get("calls") or 0),
                           "written": list(dict.fromkeys(prior.get("written") or ())),
                           "failed": dict(prior.get("failed") or {}), "unreached": [],
                           "held": int(prior.get("held") or 0),
                           #: BRIEF 603: the pages a row left, with why.
                           "gone": dict(prior.get("gone") or {}),
                           #: BRIEF 607: each refused card reply, word for word.
                           "replies": {k: list(v) for k, v in
                                       (prior.get("replies") or {}).items()},
                           "passes": int(prior.get("passes") or 0) + 1,
                           "due_ids": [],
                           #: BRIEF 955: the pages distilled without a card.
                           "digested": list(dict.fromkeys(prior.get("digested") or ())),
                           "held_ids": list(dict.fromkeys(prior.get("held_ids") or ())),
                           #: BRIEF 972: the texts cut past their guard, cards'
                           #: (`cut`) and digests' lines (`digest_cut`), with the
                           #: pages they were on, carried over the window's passes.
                           "card": {"cut": int(prior_card.get("cut") or 0),
                                    "digest_cut": int(prior_card.get("digest_cut") or 0),
                                    "cut_ids": list(dict.fromkeys(
                                        prior_card.get("cut_ids") or ()))}}
    stop = ""

    def cut_tally(run: Mapping[str, Any] | None, pid: str, member: str) -> None:
        n = int((run or {}).get("cut") or 0) if isinstance(run, Mapping) else 0
        if n:
            out["card"][member] += n
            if pid not in out["card"]["cut_ids"]:
                out["card"]["cut_ids"].append(pid)
            log.info("page_cards: page %s: %d text(s) past the guard cut at a sentence or "
                     "word end (%s)", pid, n, member)

    deferred = False
    turned = False

    def closed() -> bool:
        return window_end is not None and window_clock() >= float(window_end)

    def waited(tries: Sequence[Mapping[str, Any]], pid: str) -> float:
        """BRIEF 561: count the holds and move the leg's wall past the waits.
        BRIEF 573: and name the page that met one, once for the night."""
        nonlocal started
        holds = sum(int(t.get("held") or 0) for t in tries)
        out["held"] += holds
        if holds and pid not in out["held_ids"]:
            out["held_ids"].append(pid)
        slept = sum(float(t.get("waited_s") or 0.0) for t in tries)
        started += slept
        return slept

    #: BRIEF 771: THE JUDGING RUNS FIRST, at the head of this leg, before
    #: any card (735 (2) put it after them, and on its first night the cards
    #: took the whole window: 0 judged). A merge changes which cards are due
    #: (two pages become one card), so the due list is read after it. One
    #: judgement a due pair, on this leg's tier, turn, hold and window, with
    #: 766's rules whole (`page_same.judge`); no cap on either: what the
    #: window does not reach stays due, oldest due first, and the cards take
    #: what is left.
    from . import page_same

    same = page_same.judge(store, digest, now=now, day=day, started=lambda: started,
                           closed=closed, waited=waited)
    prior_same = prior.get("same") or {}
    out["calls"] += same["calls"]
    out["same"] = {**same,
                   "judged": {**(prior_same.get("judged") or {}), **same["judged"]},
                   "merged": [*(prior_same.get("merged") or ()), *same["merged"]]}
    if same["stop"]:
        stop = same["stop"]
        deferred = deferred or bool(same["deferred"])
    #: The pass's turn ran out with pairs still due: no card is started, and
    #: the leg yields like a pass with pages unreached; the next pass judges
    #: the rest first.
    turned = turned or bool(same.get("turned"))
    due = [str(p["id"]) for p in due_pages(store, now=now) if str(p["id"]) not in tried]
    #: BRIEF 573: the night's DISTINCT pages. On 11-21 two passes reported
    #: written 33 against due 26: a page written in the first pass and due
    #: again in the second (written over by a fact filed mid-night) was
    #: appended again, and `due` was the first pass's count alone. Now `due`
    #: is every page any pass of the window found due, `written` lists a page
    #: once, and `night` counts distinct pages due, written, held, unreached
    #: and failed; `calls` (and `held`, the holds met) stay counts of calls.
    out["due_ids"] = list(dict.fromkeys([*(str(p) for p in prior.get("due_ids") or ()),
                                         *due]))
    out["due"] = len(out["due_ids"])

    for pid in due:
        elapsed = turn_clock() - started
        if not stop and elapsed > turn_s():
            turned = True
        if stop or turned or closed():
            out["unreached"].append(pid)
            #: It keeps its want and goes first the next night.
            mark_unreached(store, pid, now=now)
            continue
        page = pages.load_page(store, pid)
        #: BRIEF 546: re-checked with the clock, or a page due by its want
        #: alone (3.9 (b)) is dropped here and never revised.
        if page is None or not wants_card(page, now):
            continue
        #: 3.9 (a): at most one digest call for this page tonight, before its
        #: card, so the card is written over the digest and not the raw span.
        plan = digest_span(page, all_rows(store, page, day=day))
        #: BRIEF 548: a stale digest with nothing left to show is retired in
        #: code (no call), lowest first, until a plan with a call or none.
        for _ in range(len(page.get("digests") or ()) + 1):
            if plan is None or plan.get("kind") != PLAN_RETIRE:
                break
            write_digest(store, pid, None, plan, now=now, day=day)
            page = pages.load_page(store, pid)
            if page is None:
                break
            plan = digest_span(page, all_rows(store, page, day=day))
        if page is None:
            continue
        if plan is not None and plan.get("kind") == PLAN_RETIRE:
            plan = None
        if plan is None and page.get("digest_due"):
            #: Nothing left to distil: no longer due on that count alone.
            write_digest(store, pid, None, None, now=now, day=day)
            page = pages.load_page(store, pid)
            if page is None or not wants_card(page, now):
                continue
        if plan is not None:
            #: BRIEF 871: the one digest call, shared with the day's first card.
            made, why, tries = ask_digest(digest, page, plan, pid=pid, started=started)
            out["calls"] += len(tries)
            waited(tries, pid)
            if made is None and why == HELD_WHY:
                #: BRIEF 561: held to the window's end (or no signal): the
                #: page is as it was, and goes first the next night.
                out["unreached"].append(pid)
                mark_unreached(store, pid, now=now)
                stop, deferred = why, True
                continue
            if made is None:
                out["failed"][f"{pid}#digest"] = why
                if deferrable_why({"why": why}) or why.startswith("no gateway"):
                    #: Nothing answered: stop starting calls; the page stays due.
                    stop = why
                    deferred = deferred or bool(deferrable_why({"why": why}))
                    continue
            else:
                #: BRIEF 547: applied to the page AS IT IS NOW, in a guarded
                #: writer (the draft saved the page it read before the call).
                cut_tally(write_digest(store, pid, made, plan, now=now, day=day), pid,
                          "digest_cut")
            page = pages.load_page(store, pid)
            if page is None or not wants_card(page, now):
                continue
            elapsed = turn_clock() - started
            if elapsed > turn_s() or closed():
                turned = turned or elapsed > turn_s()
                out["unreached"].append(pid)
                mark_unreached(store, pid, now=now)
                continue
        shown = rows_shown(store, page, day=day)
        #: BRIEF 961: a digest line of overheard rows alone is no frame.
        if not shown and not digest_lines_shown(page):
            settle(store, pid, now=now)
            continue
        asked = frozenset(str(m.get("ref")) for m in pages.members(page))
        #: BRIEF 869: the one card call, shared with the day's first card.
        reply, why, tries = ask_card(store, digest, page, shown, pid=pid, started=started)
        out["calls"] += len(tries)
        waited(tries, pid)
        #: BRIEF 607: THE REPLY IS KEPT WITH THE LEG'S ROW. Every reply this
        #: page's calls got and refused (`ask`'s `check` or `again`) goes on
        #: the `page_cards.pass` row (`record_pass`, `replies`), with its
        #: call's number and why, so a failure is read and not guessed.
        kept_replies = [{"call": n, "why": str(t.get("why") or ""), "reply": t["reply"]}
                        for n, t in enumerate(tries, 1) if t.get("reply") is not None]
        if kept_replies:
            out["replies"].setdefault(pid, []).extend(kept_replies)
        if reply is None and why == HELD_WHY:
            #: BRIEF 561: a hold the window outlasted (or a gateway with no
            #: signal to wait on) leaves the page DUE AND UNCHANGED (no
            #: attempt kept: no model saw it) and first the next night, as
            #: 553 made a failed page; nothing more is started tonight.
            out["unreached"].append(pid)
            mark_unreached(store, pid, now=now)
            stop, deferred = why, True
            continue
        if reply is None:
            out["failed"][pid] = why
            gone = deferrable_why({"why": why}) or why.startswith("no gateway")
            #: The page is as it was; a reply that did not parse twice (or
            #: once, with no time left to ask again) goes first tomorrow.
            card_failed(store, pid, tries, now=now, first=bool(tries[-1].get("parse")),
                        asked=asked)
            if gone:
                #: Nothing answered: stop starting calls; the rest stay due.
                stop = why
                deferred = deferred or bool(deferrable_why({"why": why}))
            continue
        #: BRIEF 575: the reply in hand is applied here, whatever the clock
        #: says: the wall is read at the top of the loop, BETWEEN calls, never
        #: between a reply and its write.
        run = write_card(store, pid, reply, shown, asked=asked, now=now, lexicon=lex,
                         tries=tries)
        if run is not None and run.get("refused"):
            #: Not a card on the page as it is now (a row left it while the
            #: call ran): failed, the old card kept, the page still due.
            why = str(run["refused"])
            log.warning("page_cards: the card for page %s was refused at its write: %s",
                        pid, why)
            out["failed"][pid] = why
            out["replies"].setdefault(pid, []).append(
                {"call": len(tries), "why": why, "reply": reply, "at_write": True})
            card_failed(store, pid, [*tries, {"why": why, "error": EMPTY_CARD,
                                              "finish_reason": None, "reply_chars": None}],
                        now=now, first=True, asked=asked)
        elif run is not None and run.get("gone"):
            #: BRIEF 603: a row it rested on left the page. Never a failure:
            #: asked again, after the others, from what remains -- a page is
            #: asked again only once a row has left it, so at most once a row
            #: -- or, with nothing left, not due at all (`wants_card`).
            out["gone"][pid] = str(run["gone"])
            log.info("page_cards: page %s: a row left the page (%s); asked again from what "
                     "remains", pid, run["gone"])
            left = pages.load_page(store, pid)
            if left is not None and {str(r["ref"]) for r in shown} - {
                    str(m.get("ref")) for m in pages.members(left)}:
                due.append(pid)
        elif run is not None and pid not in out["written"]:
            out["written"].append(pid)
        if run is not None and not run.get("refused"):
            cut_tally(run, pid, "cut")
    #: BRIEF 955: a carded page still over its bound and not due a card has
    #: its next span distilled, once a night (`digested` is carried over the
    #: window's passes), WITHOUT its card being cut again: 547's progress
    #: kept, the card left for the night its page changes. After the cards,
    #: inside the same turn and window; what it does not reach waits.
    for pid in [str(p["id"]) for p in pages.all_pages(store) if digest_owed(p)]:
        #: A page due a card tonight had its one digest before its card.
        if pid in out["digested"] or pid in out["due_ids"] or pid in tried \
                or stop or turned or closed() \
                or turn_clock() - started > turn_s():
            continue
        page = pages.load_page(store, pid)
        if page is None or not digest_owed(page):
            continue
        out["digested"].append(pid)
        plan = digest_span(page, all_rows(store, page, day=day))
        for _ in range(len(page.get("digests") or ()) + 1):
            if plan is None or plan.get("kind") != PLAN_RETIRE:
                break
            write_digest(store, pid, None, plan, now=now, day=day)
            page = pages.load_page(store, pid)
            if page is None:
                break
            plan = digest_span(page, all_rows(store, page, day=day))
        if page is None:
            continue
        if plan is None or plan.get("kind") == PLAN_RETIRE:
            write_digest(store, pid, None, None, now=now, day=day)
            continue
        made, why, tries = ask_digest(digest, page, plan, pid=pid, started=started)
        out["calls"] += len(tries)
        waited(tries, pid)
        if made is None:
            out["failed"][f"{pid}#digest"] = why
            if why == HELD_WHY or deferrable_why({"why": why}) or why.startswith("no gateway"):
                stop = why
                deferred = deferred or why == HELD_WHY or bool(deferrable_why({"why": why}))
            continue
        cut_tally(write_digest(store, pid, made, plan, now=now, day=day), pid, "digest_cut")
    #: BRIEF 570: the turn ran out with pages due and the window still open:
    #: yield, and the pool offers this leg again after the others. The pass
    #: that ends the leg (nothing due, or the window closed) does the rest.
    out["night"] = night_counts(out)
    if turned and not stop and (out["unreached"] or (out.get("same") or {}).get("unreached")) \
            and window_end is not None and not closed():
        out[YIELD_KEY] = True
        log.info("page_cards: pass %d: %d written so far, %d still due; yielding",
                 out["passes"], len(out["written"]), len(out["unreached"]))
        record_pass(store, out, now=now)
        return out
    #: 3.9 (c): what has not been seen again is lowered, in code, on every
    #: carded page, whether or not it was rewritten tonight.
    out["aged"] = []
    for listed in pages.all_pages(store):
        if listed.get("forgotten") or not has_card(listed):
            continue
        try:
            if age_page(store, str(listed["id"]), now=now):
                out["aged"].append(str(listed["id"]))
        except Exception:  # noqa: BLE001 - an aging never costs the cards
            log.warning("page_cards: a page's lines were not aged", exc_info=True)
    #: 3.6: every live carded page's gaps, armed or re-armed. No model call,
    #: so it runs on a model-free night too.
    out["questions"] = {"armed": 0, "rearmed": 0, "asked": 0}
    for listed in pages.all_pages(store):
        if not arms(listed):
            continue
        try:
            for name, n in arm_page(store, str(listed["id"]), now=now).items():
                out["questions"][name] += n
        except Exception:  # noqa: BLE001 - a question never costs the cards
            log.warning("page_cards: a page's gaps were not armed", exc_info=True)
    #: BRIEF 561: one INFO line a pass with its holds (a hold is no WARNING).
    night = out["night"]
    log.info("page_cards: the night's pages: %d due, %d written, %d held, %d unreached, "
             "%d failed; %d calls over %d pass(es)", night["due"], night["written"],
             night["held"], night["unreached"], night["failed"], out["calls"], out["passes"])
    if stop:
        out["gap"] = stop
    if deferred and not out["written"] and not (out.get("same") or {}).get("judged"):
        #: The pool's deferred rule reads `ok: False` with the gateway's own
        #: word (`nightly.failed_outcome`): no model answered, offer the
        #: date again. A window run with no gateway at all is not that: it
        #: is a model-free night, and the pages simply stay due.
        out["ok"] = False
        out["why"] = stop
    record_pass(store, out, now=now)
    return out


def ask_digest(digest: Any, page: Mapping[str, Any], plan: Mapping[str, Any], *, pid: str,
               started: float) -> tuple[dict[str, Any] | None, str, list[dict[str, Any]]]:
    """THE DIGEST CALL for one page's planned span (`digest_span`), as the
    night leg makes it and as the day's first card makes it (BRIEF 871):
    `ask`'s `(reply, why, tries)`."""
    #: BRIEF 547: capped inside the leg's wall like the card's call (543).
    #: BRIEF 553: retried once on a reply that does not parse.
    return ask(
        digest, digest_messages(page, plan["rows"]), DIGEST_SCHEMA, schema_name="page_digest",
        max_tokens=digest_ceiling(), consumer=DIGEST_CONSUMER, pid=pid, started=started)


def _plan_key(plan: Mapping[str, Any]) -> tuple[Any, ...]:
    """What a plan would distil: its kind, the digests it replaces and the
    rows it shows. Two equal keys are the same span. Pure."""
    return (plan.get("kind"), tuple(plan.get("replaces") or ()),
            tuple(tuple(r.get("refs") or ()) for r in plan.get("rows") or ()))


def _stopped(digest: Any) -> bool:
    """BRIEF 871: the caller's context was cancelled (a shutdown): no call is
    started after it and a call it broke writes nothing."""
    return bool(getattr(digest, "stopped", False))


def digest_by_day(store: StoreLike, digest: Any, pid: str, *, now: float, day: str
                  ) -> dict[str, Any]:
    """BRIEF 871: A CARDLESS PAGE THAT NEEDS A DIGEST FIRST GETS IT BY DAY.
    The night leg's own digest call (`ask_digest`: `DIGEST_SCHEMA`,
    `pages.digest`) and write (`write_digest`), one span after another, until
    the page fits its bound (`digest_span` is None). THE RESUME POINT IS THE
    PAGE: each plan is read from the page as stored, after the last write, so
    a span written is never planned again and a run cut off (a shutdown, a
    failed call) is taken up where the page says, by the next kick or the
    night. A stale digest with nothing to show is retired in code, as the
    night does. No timer and no count: it stops when the page fits, when a
    call fails or is held (the page the night's), or when a write leaves the
    same span still to distil (a reply with no line kept). `{fits, made,
    calls, why}`."""
    from .nightly import HELD_WHY

    out: dict[str, Any] = {"fits": False, "made": 0, "calls": 0, "why": ""}
    last: tuple[Any, ...] | None = None
    while True:
        page = pages.load_page(store, pid)
        if page is None or page.get("forgotten") or page.get("merged_into"):
            out["why"] = "page gone"
            return out
        plan = digest_span(page, all_rows(store, page, day=day))
        if plan is None:
            if page.get("digest_due"):
                #: Nothing left to distil: no longer due on that count alone.
                write_digest(store, pid, None, None, now=now, day=day)
            out["fits"] = True
            return out
        key = _plan_key(plan)
        if key == last:
            out["why"] = "digest kept no line"
            return out
        last = key
        if plan.get("kind") == PLAN_RETIRE:
            write_digest(store, pid, None, plan, now=now, day=day)
            continue
        if _stopped(digest):
            out["why"] = "cancelled"
            return out
        made, why, tries = ask_digest(digest, page, plan, pid=pid, started=turn_clock())
        out["calls"] += len(tries)
        if made is None or _stopped(digest):
            #: A hold, a failed call or a shutdown: the page as it was, the
            #: night's (the night leg's own failed digest writes nothing).
            out["why"] = "cancelled" if _stopped(digest) else (why or HELD_WHY)
            return out
        #: Applied to the page AS IT IS NOW (547's guarded writer).
        write_digest(store, pid, made, plan, now=now, day=day)
        out["made"] += 1


def ask_card(store: StoreLike, digest: Any, page: Mapping[str, Any],
             shown: Sequence[Mapping[str, Any]], *, pid: str, started: float
             ) -> tuple[dict[str, Any] | None, str, list[dict[str, Any]]]:
    """THE CARD CALL for one page, as the night leg makes it and as the day's
    first card makes it (BRIEF 869): `ask`'s `(reply, why, tries)`."""
    messages = card_messages(page, shown, extra_lines(store, page))
    #: 543: a call's give-up stays inside the leg's wall (a KILL), so a
    #: call started late cannot turn the night's record into a timeout.
    #: BRIEF 553: a reply that does not parse is asked again once, with
    #: the parse error named, inside the same wall (`ask`).
    #: BRIEF 575: a reply that is not a card (`card_refused`) is a failed
    #: call, asked again once like one that did not parse.
    return ask(
        digest, messages, schema_for(page), schema_name="page_card",
        max_tokens=card_ceiling(page, sent=len(shown)), consumer=CONSUMER, pid=pid,
        started=started, check=lambda r: not_a_card(page, r, shown),
        #: BRIEF 576: a card with no line kept is asked again once, told
        #: each refused line's reason and the tokens valid on the page.
        #: BRIEF 588: and one keeping a link on no row about both pages.
        again=lambda r: wanting(page, r, shown),
        explain=lambda r: refusal_note(page, r, shown))


def first_card(store: StoreLike, digest: Any, pid: str, *, now: float,
               tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """BRIEF 869: A PAGE GETS ITS FIRST CARD BY DAY. The night leg's card call
    (`ask_card`) and write (`write_card`) for ONE page minted, or with no card
    and a new member, today (`pages.on_card_due`). `digest` is the caller's
    context (`.gateway`, `complete_json` as the pool's proxy has it); the
    brain's day job makes each call deferrable. Nothing else of the night
    runs here: a page with no member, one already carded (the night got
    there first), or one with no row to show gets NO call and stays the
    night's. A failed call is the night's failed card (`card_failed`); a hold
    leaves the page as it was. BRIEF 871: a page over its bound first gets the
    night's digest call(s) (`digest_by_day`), then the card; a page the
    digests did not bring under its bound gets no card call and is the
    night's. `{pid, called, written, why, digested}` (`digested`: the digest
    calls made). Never raises but a cancel."""
    from mind.reach_out import robot_day

    from . import subject as _subject
    from .nightly import HELD_WHY

    out: dict[str, Any] = {"pid": pid, "called": False, "written": False, "why": "",
                           "digested": 0}
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten") or page.get("merged_into") \
            or not pages.members(page):
        out["why"] = "no members"
        return out
    if has_card(page):
        out["why"] = "carded"
        return out
    day = robot_day(now, tz)
    if digest_span(page, all_rows(store, page, day=day)) is not None:
        made = digest_by_day(store, digest, pid, now=now, day=day)
        out["digested"] = made["calls"]
        if not made["fits"]:
            out["why"] = f"digest: {made['why']}"
            return out
        page = pages.load_page(store, pid)
        if page is None or has_card(page):
            out["why"] = "page gone" if page is None else "carded"
            return out
    shown = rows_shown(store, page, day=day)
    if not shown and not digest_lines_shown(page):
        out["why"] = "no rows"
        return out
    if _stopped(digest):
        out["why"] = "cancelled"
        return out
    lex = _subject.lexicon(store, interests_state=interests.load(store))
    asked = frozenset(str(m.get("ref")) for m in pages.members(page))
    reply, why, tries = ask_card(store, digest, page, shown, pid=pid, started=turn_clock())
    out["called"] = True
    if reply is None:
        out["why"] = "cancelled" if _stopped(digest) else why
        if why != HELD_WHY and not _stopped(digest):
            card_failed(store, pid, tries, now=now,
                        first=bool(tries and tries[-1].get("parse")), asked=asked)
        return out
    run = write_card(store, pid, reply, shown, asked=asked, now=now, lexicon=lex, tries=tries)
    if run is not None and run.get("refused"):
        out["why"] = str(run["refused"])
        card_failed(store, pid, [*tries, {"why": out["why"], "error": EMPTY_CARD,
                                          "finish_reason": None, "reply_chars": None}],
                    now=now, first=True, asked=asked)
    elif run is not None and run.get("gone"):
        out["why"] = f"gone: {run['gone']}"
    elif run is not None:
        out["written"] = True
    else:
        out["why"] = "page gone"
    return out


def night_counts(out: Mapping[str, Any]) -> dict[str, int]:
    """BRIEF 573: the night's distinct pages by what became of them, from a
    pass's outcome (which carries the window's earlier passes on). A page
    written tonight is not also unreached (a later pass found it due again
    and did not reach it: its card of tonight stands); a page failed on its
    digest and its card is one page failed."""
    written = set(out.get("written") or ())
    return {"due": len(set(out.get("due_ids") or ())), "written": len(written),
            "held": len(set(out.get("held_ids") or ())),
            "unreached": len(set(out.get("unreached") or ()) - written),
            "failed": len({str(k).split("#", 1)[0] for k in (out.get("failed") or {})})}


@interests.one_writer
def settle(store: StoreLike, pid: str, *, now: float) -> None:
    """A due page with no row left to show: no longer due. One writer.

    BRIEF 961: its overheard section is cut here (no model call), and a card
    on a page holding nothing a card may be cut from (only overheard talk,
    day frames) no longer stands: it was cut from what was overheard. Its
    lines are kept on the ledger as a version (`page.revised`), never
    deleted, and it rides nowhere."""
    page = pages.load_page(store, pid)
    if page is None:
        return
    changed = bool(page.get("dirty")) or overheard_owed(page)
    if heard_refs(page) or page.get(OVERHEARD_FIELD):
        cut_overheard(store, page)
    if has_card(page) and not writable(page):
        old = card_view(page)
        page.update({"gist": "", "gist_from": [], "summary": "", "summary_from": [],
                     "known": [], "missing": [], "unsure": [], "short": {}, "stale": {},
                     "card_at": None})
        page.pop(CARD_STANDING, None)
        record_version(store, page, old, now=now, why=OVERHEARD_RETIRED)
        changed = True
    if changed:
        page["dirty"] = False
        pages.save_page(store, page, now=now)


#: BRIEF 961: the version's why when a card cut only from overheard talk is
#: taken down (`settle`).
OVERHEARD_RETIRED = "rested only on overheard talk (961)"


@interests.one_writer
def mark_unreached(store: StoreLike, pid: str, *, now: float) -> None:
    """3.9 (b): a due page the leg's deadline did not reach keeps its want
    and goes first the next night (`due_pages`). One writer (BRIEF 546: the
    draft saved a page it had not read)."""
    page = pages.load_page(store, pid)
    if page is not None and not page.get("unreached_at"):
        page["unreached_at"] = iso(now)
        pages.save_page(store, page, now=now)


def attempt_of(tries: Sequence[Mapping[str, Any]], outcome: str, *, now: float
               ) -> dict[str, Any]:
    """BRIEF 553: one night's card attempt as the page row keeps it: when,
    how it ended (`written` or `failed`) and each call's reason, error class,
    `finish_reason` and reply length (None where the call had none). Pure."""
    keep = ("why", "error", "finish_reason", "reply_chars")
    return {"at": iso(now), "outcome": outcome,
            "tries": [{k: t.get(k) for k in keep} for t in tries]}


@interests.one_writer
def card_failed(store: StoreLike, pid: str, tries: Sequence[Mapping[str, Any]], *,
                now: float, first: bool, asked: frozenset[str] | None = None) -> None:
    """BRIEF 553: a card call that wrote no card. NOTHING OF THE CARD MOVES:
    not its lines, its version, `card_at`, `dirty` or the jumps, so the want
    is unspent and the page stays due. The attempt is kept for the review
    page and, when `first` (the reply did not parse), the page is marked to
    go first the next night (`card_failed_at`, read by `due_pages`). One
    writer, the page read here."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return
    page["card_try"] = attempt_of(tries, "failed", now=now)
    if first:
        page["card_failed_at"] = iso(now)
    if asked is not None and tries and tries[-1].get("error") == EMPTY_CARD:
        #: BRIEF 955: the cite check refused it over these members: not
        #: asked again until the page holds one they did not (`wants_card`).
        page[REFUSED_ON] = sorted(asked)
    pages.save_page(store, page, now=now)


@interests.one_writer
def age_page(store: StoreLike, pid: str, *, now: float) -> bool:
    """3.9 (c): one carded page's lines lowered (or brought back) by what has
    and has not been seen again, in code, the page read HERE (BRIEF 546: the
    draft saved from the leg's listing, outside any guarded writer). A
    changed card keeps its previous version. The save merges and never
    re-runs this writer, so the version row is written once."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten") or not has_card(page):
        return False
    old = card_view(page)
    back = len(page.get("earlier") or ())
    if not age(page, now=now, seen=fact_seen(store, page)):
        return False
    why = "seen again" if len(page.get("earlier") or ()) < back else "not seen again"
    record_version(store, page, old, now=now, why=why)
    pages.save_page(store, page, now=now)
    return True


@interests.one_writer
def write_digest(store: StoreLike, pid: str, reply: Mapping[str, Any] | None,
                 plan: Mapping[str, Any] | None, *, now: float, day: str
                 ) -> dict[str, Any] | None:
    """3.9 (a): one digest reply applied to the page AS IT IS NOW (read here,
    under `interests.LOCK`, never before the call), and whether more is left
    to distil (`digest_due`). A plan the page no longer holds (a digest it
    replaces was retired or distilled meanwhile) is not applied. No ledger
    row and no call, so a re-run from the read repeats nothing. One writer
    (BRIEF 547: the draft saved, outside any guarded writer, the page it had
    read before the call)."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten") or page.get("merged_into"):
        return None
    run: dict[str, Any] | None = None
    if plan is not None and plan.get("kind") == PLAN_RETIRE:
        if retire_planned(page, plan, now=now):
            run = {"at": iso(now), "kind": PLAN_RETIRE,
                   "retired": [str(d) for d in plan.get("replaces") or ()]}
            page["digest_run"] = run
    elif reply is not None and plan is not None:
        run = {"at": iso(now), "kind": plan.get("kind"), "lines": 0, "refused": 0}
        if plan_holds(page, plan):
            run.update(apply_digest(page, reply, plan, now=now))
        else:
            run["moved"] = True
        page["digest_run"] = run
    #: The rows a digest holds are the page's rows (`restale`), before the
    #: question of what is left is asked of them.
    restale(page, now=now)
    due = digest_span(page, all_rows(store, page, day=day)) is not None
    if run is None and bool(page.get("digest_due")) == due:
        return None
    page["digest_due"] = due
    pages.save_page(store, page, now=now)
    return run


@interests.one_writer
def write_card(store: StoreLike, pid: str, reply: Mapping[str, Any],
               shown: Sequence[Mapping[str, Any]], *, asked: frozenset[str], now: float,
               lexicon: Any = None, tries: Sequence[Mapping[str, Any]] = ()
               ) -> dict[str, Any] | None:
    """One page's reply, applied to the page and the interests row AS THEY
    ARE NOW (read here, under `interests.LOCK`, never before the call). A
    row filed while the call ran (not in `asked`) was not shown, so the page
    stays due. None when the page went (forgotten, or its row is gone).
    BRIEF 575: `{"refused": why}`, with nothing saved, when the reply is not
    a card (`apply_reply`)."""
    state = interests.load(store)
    forgotten = pages.forgotten_ids(store)
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten") or pid in forgotten:
        return None
    ops: Ops = []
    run = apply_reply(store, state, page, reply, shown, now=now, forgotten=forgotten,
                      lexicon=lexicon, ops=ops, seen=fact_seen(store, page))
    if run.get("refused"):
        #: BRIEF 575: not a card: nothing is saved (the caller marks it failed).
        return run
    if run.get("gone"):
        #: BRIEF 603: a row left the page: the rulings are saved, no card is
        #: written, and it is no failed night's mark.
        changed = bool(run.pop("interests_changed", False))
        page["card_try"] = attempt_of(tries, "gone", now=now)
        page.pop("card_failed_at", None)
        pages.save_page(store, page, now=now)
        if changed:
            interests.save_reapplied(store, state, ops, now=now)
        return run
    run["calls"] = 1
    changed = bool(run.pop("interests_changed", False))
    after_reply(store, state, page, reply, shown, now=now)
    page["open"], page["doing"] = open_and_doing(store, page)
    page["dirty"] = any(str(m.get("ref")) not in asked for m in pages.members(page))
    #: BRIEF 553: the last card attempt, for the review page; a written card
    #: answers a failed night's mark.
    page["card_try"] = attempt_of(tries, "written", now=now)
    page.pop("card_failed_at", None)
    page.pop(REFUSED_ON, None)
    pages.save_page(store, page, now=now)
    if changed:
        #: BRIEF 551: the page row and the reply's ledger rows have landed, so
        #: a moved interests row is NOT a re-run of this writer (that would
        #: apply the reply again to the page it already changed): the reply's
        #: interests changes (`ops`) are put on the row as it is now.
        interests.save_reapplied(store, state, ops, now=now)
    return run


def _full_line() -> str:
    """BRIEF 972: a line at its guard, the longest code keeps whole."""
    return ("word " * LINE_GUARD)[:LINE_GUARD]


def _cited_full() -> dict[str, Any]:
    return {"text": _full_line(), "refs": [f"r{100 + n}" for n in range(REFS_SIZED)]}


def _words_full(n: int) -> str:
    return " ".join(["seven"] * n)


def fullest_card(rulings: int = 0, *, sent: int = 0) -> dict[str, Any]:
    """BRIEF 553: the longest card reply 3.3's bounds allow, with `rulings`
    proposed links ruled on. What the ceiling is measured from. Pure.
    BRIEF 572: with each field that grows with the rows (`PER_ROW_FIELDS`)
    holding one item per row `sent`, up to its cap."""
    every = list(range(1, KNOWN_MAX + 1))
    card: dict[str, Any] = {
        #: BRIEF 972: the gist, the summary and every line at their guard.
        "gist": _words_full(GIST_GUARD), "gist_from": every,
        "summary": _words_full(SUMMARY_GUARD), "summary_from": every,
        "known": [_cited_full() for _ in range(KNOWN_MAX)],
        "missing": [_full_line() for _ in range(MISSING_MAX)],
        "unsure": [_cited_full() for _ in range(UNSURE_MAX)]}
    for field, (item, cap) in PER_ROW_FIELDS.items():
        card[field] = [dict(item) for _ in range(min(max(0, int(sent)), cap))]
    if rulings:
        card["links"] = [{"to": f"l{100 + n}", "keep": True, "why": _full_line(),
                          "refs": _cited_full()["refs"]} for n in range(rulings)]
    return card


def reply_tokens(text: str) -> int:
    """BRIEF 572: a reply's length in the model's own tokens, at the ratio
    measured off its cut replies (`REPLY_CHARS_PER_TOKEN`), rounded up."""
    return math.ceil(len(text) / REPLY_CHARS_PER_TOKEN)


def card_ceiling(page: Mapping[str, Any] | None = None, *, sent: int = 0) -> int:
    """BRIEF 553: the card call's `max_tokens`, the fullest card's length
    (`fullest_card`) with this page's proposed links (3.4) ruled on. BRIEF
    572: and with a ruling for each of the `sent` rows the call is shown, up
    to `NOT_ABOUT_MAX`, in the model's tokens (`reply_tokens`)."""
    from . import page_links

    rulings = len(page_links.ruling_tokens(page)) if page is not None else 0
    return reply_tokens(json.dumps(fullest_card(rulings, sent=sent)))


def digest_ceiling() -> int:
    """BRIEF 553: the digest call's `max_tokens`: `DIGEST_LINES_MAX` lines at
    `LINE_GUARD` (972: the longest kept whole), each citing `REFS_SIZED`
    rows (572: in the model's tokens)."""
    return reply_tokens(json.dumps({"lines": [_cited_full() for _ in range(DIGEST_LINES_MAX)]}))


def retry_note(why: str, detail: Mapping[str, Any]) -> str:
    """BRIEF 553: the parse error named to the model, and, for a reply its
    ceiling cut, that it was cut and how to fit."""
    if detail.get("error") == EMPTY_CARD:
        #: BRIEF 575: a reply that parsed and is not a card.
        return (f"Your last reply was not a card: {why.removeprefix(EMPTY_CARD + ': ')}. "
                "Every page has a gist and a summary, never empty, each resting on "
                "the known lines you keep, numbered in gist_from and summary_from (or "
                "on none, only when no known line can be written). Write "
                "the whole reply again as one JSON object that matches the schema.")
    if detail.get("error") == LINES_REFUSED:
        #: BRIEF 576: a card with no known line kept, on a page that can hold one.
        return ("Your last reply kept no known line, and this page has rows that can "
                "hold one. Write the whole reply again as one JSON object that matches "
                "the schema.")
    error = why.removeprefix("GatewayFailed: ")
    cut = (f" It was cut off at the length limit after {detail.get('reply_chars')} "
           "characters: keep to the bounds above, with fewer and shorter lines."
           if detail.get("finish_reason") == "length" else "")
    return (f"Your last reply could not be read as JSON: {error}.{cut} Write the whole "
            "reply again as one JSON object that matches the schema.")


def ask(digest: Any, messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any], *,
        schema_name: str, max_tokens: int, consumer: str, pid: str, started: float,
        check: Callable[[Mapping[str, Any]], str] | None = None,
        again: Callable[[Mapping[str, Any]], str] | None = None,
        explain: Callable[[Mapping[str, Any]], str] | None = None
        ) -> tuple[dict[str, Any] | None, str, list[dict[str, Any]]]:
    """BRIEF 553: one schema'd call for page `pid`, ASKED AGAIN ONCE
    (`PARSE_RETRIES`) when the reply does not parse, with the parse error
    named, and only while the leg still starts calls (543's wall: each
    call's give-up is capped inside it). Every failed call is ONE WARNING,
    `call_json`'s (BRIEF 555), with the page and the call's number on it.
    Returns `(reply, why, tries)`, one entry a call.

    BRIEF 575: `check`, when given, reads a reply that parsed and names why
    it is no answer ("" when it is one, `card_refused`); such a reply is a
    failed call like one that did not parse: one WARNING (555's line), asked
    again once with the reason named, and `(None, why, tries)` after.

    BRIEF 576: `again`, when given, reads a reply that IS an answer and
    names why it is worth asking again ("" when not, `lines_wanting`): it is
    asked again once like a refused one, and KEPT as the answer when the
    retry is no better (refused, failed or never started). `explain` gives
    what the retry is told beyond the note, from the reply it follows
    (`refusal_note`: each refused line with its reason, the valid tokens)."""
    from .becoming import _log_failed, call_json, sized_deadline_s

    asked = [dict(m) for m in messages]
    tries: list[dict[str, Any]] = []
    reply: dict[str, Any] | None = None
    kept: dict[str, Any] | None = None
    why = ""
    waited = 0.0
    for n in range(1 + PARSE_RETRIES):
        #: BRIEF 561: a wait for the gateway's hold is not the leg's work.
        elapsed = turn_clock() - started - waited
        if n and elapsed > turn_s():
            break
        detail: dict[str, Any] = {}
        #: BRIEF 561: a held call waits for the hold to lift and is asked
        #: again (`call_json(wait_held=True)`), until the window's end.
        reply, why = call_json(
            digest, asked, schema, schema_name=schema_name,
            deadline_s=sized_deadline_s(asked, max_tokens, floor=MODEL_TIMEOUT_S,
                                        cap_s=FACULTY_TIMEOUT_S - LEG_MARGIN_S / 2 - elapsed),
            max_tokens=max_tokens, consumer=consumer, detail=detail,
            about=f"page {pid}, call {n + 1}", wait_held=True)
        waited += float(detail.get("waited_s") or 0.0)
        got = reply
        bad = check(reply) if reply is not None and check is not None else ""
        if bad:
            #: BRIEF 607: the reply itself is kept on the try, for the leg's row.
            detail.update({"error": EMPTY_CARD, "reply_chars": len(json.dumps(reply)),
                           "parse": True, "reply": got})
            reply, why = None, bad
            _log_failed(consumer, f"page {pid}, call {n + 1}", why, detail)
        short = (again(reply) if reply is not None and again is not None
                 and n < PARSE_RETRIES else "")
        if short:
            #: BRIEF 576: an answer, kept, and asked again once with why.
            detail.update({"error": LINES_REFUSED, "reply_chars": len(json.dumps(reply)),
                           "parse": True, "reply": reply})
            kept, reply, why = reply, None, short
            log.warning("page_cards: page %s, call %d: %s; asked again", pid, n + 1, why)
        tries.append({"why": why, **detail})
        if reply is not None:
            break
        if not detail.get("parse"):
            break
        note = retry_note(why, detail)
        if explain is not None and got is not None:
            note = f"{note}\n{explain(got)}"
        asked = [*(dict(m) for m in messages), {"role": "user", "content": note}]
    if reply is None and kept is not None:
        return kept, "", tries
    return reply, why, tries


def schema_for(page: Mapping[str, Any]) -> dict[str, Any]:
    """The call's schema. One seam: a later part of the design (links, names)
    adds its own member here."""
    from . import page_links

    if not page_links.ruling_tokens(page):
        return CARD_SCHEMA
    #: 3.4: a page with a proposed link is asked to rule on it.
    return {**CARD_SCHEMA, "properties": {**CARD_SCHEMA["properties"],
                                          "links": page_links.LINKS_SCHEMA}}


#: BRIEF 952 (d): the newest day episodes filed on a page shown as frame.
EPISODES_FRAMED = 3


def extra_lines(store: StoreLike, page: Mapping[str, Any]) -> list[str]:
    """What the writer is shown besides the rows: the digests of the older
    spans (3.9 (a)). BRIEF 952 (d): as FRAME, never citable: a card line
    cites rows, and a summary is never a source."""
    from . import page_links

    digests = [line.split("] ", 1)[-1] for line in digest_lines_shown(page)]
    out = ["", "Earlier summaries of older rows (frame only: never cite them; cite rows):",
           *(f"- {line}" for line in digests)] if digests else []
    days = [m for m in pages.members(page) if m.get("kind") == pages.K_DAY][-EPISODES_FRAMED:]
    framed = []
    for m in days:
        when, text = pages.member_text(store, m)
        if text:
            framed.append(f"- {str(when)[:10]}: {truncate(' '.join(text.split()), 300)}")
    if framed:
        out += ["", "Its day summaries (frame only: never cite them; cite rows):", *framed]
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
#: BRIEF 568: why a page question whose gap is filled is archived
#: (`residents.DROP_KINDS` holds it, so its drop row has its own kind).
GAP_FILLED = _GAP_FILLED


def evicted(row: Mapping[str, Any] | None) -> bool:
    """BRIEF 568: was this row archived ONLY by a budget's count (an
    `over_cap:*` drop kind, `residents.drop_kind`)? Such a row was never
    asked, looked up or answered: its gap is still open by its key, and the
    page's next pass re-arms it on its own route. The durable class has no
    cap since 568, so on the live store these are the rows the old one
    archived (results 565 (d): 18 of them), brought back with no migration."""
    from . import residents

    if not isinstance(row, Mapping) or str(row.get("status") or "") != "archived":
        return False
    return residents.drop_kind(str(row.get("archived_why") or "")).startswith("over_cap:")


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
        page.get("name"), *(page.get("names") or ()))))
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


#: BRIEF 697 A (3): a page name that is an id, not words (`speaker_1`,
#: `my_curiosity`, `activity-talking-phone`: 664's system-word page cards).
_ID_NAME_RE = re.compile(r"^[a-z0-9]+(?:[_-][a-z0-9]+)+$")
_DIARIZER_NAME_RE = re.compile(r"^speaker[_-]\d+$")
_ACTIVITY_PREFIX = "activity-"


def display_name(page: Mapping[str, Any]) -> str:
    """BRIEF 697 A (3): the page's name as it would be said to him, never an
    id. A name in words is itself. An id is its first alias in words
    (`names`), else: a diarizer's tag is the house's word for a speaker not
    known (`becoming.UNATTRIBUTED`, "someone"), an activity page its phrase,
    and any other id its words without the joints. Pure."""
    name = " ".join(str(page.get("name") or "").split())
    if not _ID_NAME_RE.match(name):
        return name
    for raw in (page.get(interests.NAMES_FIELD) or ()):
        alias = " ".join(str(raw or "").split())
        if alias and not _ID_NAME_RE.match(alias) and alias.lower() != name.lower():
            return alias
    if _DIARIZER_NAME_RE.match(name):
        from .becoming import UNATTRIBUTED

        return UNATTRIBUTED
    if name.startswith(_ACTIVITY_PREFIX):
        name = name[len(_ACTIVITY_PREFIX):]
    return " ".join(re.split(r"[_-]+", name)).strip()


def question_for(page: Mapping[str, Any], line: object, *, to_him: bool = False) -> str:
    """The question a gap arms, in the page's own words. `to_him`: the one
    put to him after the lookup row closed (BRIEF 545: its own words, so its
    own row; the closed row is never written over).

    BRIEF 697 A (3): the page by its DISPLAY NAME (`display_name`), never
    its id, and a gap the writer wrote as one question to him (`SYSTEM`) is
    that question: looked up under the page's name, put to him alone. A gap
    written as a statement (a card from before) keeps the old frame."""
    from .pursuit import is_question

    said = " ".join(str(line or "").split())
    name = display_name(page)
    if is_question(said):
        if to_him:
            return truncate(said, 300)
        return truncate(f"About {name}: {said}", 300)
    if to_him:
        return truncate(f"To ask him about {name}: {said}", 300)
    return truncate(f"About {name}: {said}", 300)


def arms(page: Mapping[str, Any]) -> bool:
    """Has this page gaps to arm (or questions it armed to follow) tonight?"""
    return steers(page) and bool(page.get("missing") or page.get("unsure")
                                 or page.get("asks"))


#: BRIEF 726: a page's retired gap lines (`retire_gap`).
RETIRED_FIELD = "retired"


def retired_ids(page: Mapping[str, Any]) -> set[str]:
    """The ids (`kid`) of the gap lines retired from this page. Pure."""
    return {str(r.get("id")) for r in (page.get(RETIRED_FIELD) or ())
            if isinstance(r, Mapping) and r.get("id")}


@interests.one_writer
def retire_gap(store: StoreLike, pid: str, key: str, *, by: str, why: str,
               now: float) -> str:
    """BRIEF 726 ruling (1): HIS REPLY DENIED THE PREMISE of the question the
    gap line `key` armed. The line is RETIRED, not deleted: it leaves the
    page's `missing` and `unsure` for its `retired` list, with who retired it
    and why; its `asks` entry says so; the card's writer never writes it back
    (`_read`), so no question is minted from it again. Returns the line, or
    "" when the page armed no such line."""
    page = pages.load_page(store, pid)
    if page is None:
        return ""
    asks = dict(page.get("asks") or {})
    lid = next((i for i, a in asks.items()
                if isinstance(a, Mapping) and str(a.get("key") or "") == key), "")
    if not lid:
        return ""
    line = str(asks[lid].get("line") or "")
    if lid in retired_ids(page):
        return line
    flat = " ".join(line.split())
    page["missing"] = [m for m in (page.get("missing") or ())
                       if " ".join(str(m).split()) != flat]
    page["unsure"] = [u for u in (page.get("unsure") or ())
                      if not (isinstance(u, Mapping)
                              and " ".join(str(u.get("text") or "").split()) == flat)]
    page[RETIRED_FIELD] = [*(page.get(RETIRED_FIELD) or ()),
                           {"id": lid, "text": line, "by": str(by), "why": str(why),
                            "at": iso(now)}]
    asks[lid] = {**asks[lid], "status": RETIRED_FIELD, "retired_by": str(by)}
    page["asks"] = asks
    pages.save_page(store, page, now=now)
    return line


@interests.one_writer
def arm_page(store: StoreLike, pid: str, *, now: float) -> dict[str, int]:
    """BRIEF 545: one page's gaps armed (`arm_missing`), the page row read
    HERE and saved by `pages.save_page` inside this guarded writer (551): a
    row the brain filed to the page meanwhile is merged onto, never dropped,
    and the save merges rather than re-running, so no question is armed
    twice. {} for a page that no longer arms."""
    page = pages.load_page(store, pid)
    if page is None or not arms(page):
        return {}
    got = arm_missing(store, page, now=now)
    pages.save_page(store, page, now=now)
    return got


def arm_missing(store: StoreLike, page: dict[str, Any], *, now: float) -> dict[str, int]:
    """3.6: each missing line (and each unsure one, which counts as missing)
    becomes ONE question through `curiosity.add(origin="page")`, re-armed
    each night the gap is still there. A LOOKUP COMES FIRST: the question is
    armed on the search route; it is put to him (`asked`) only on a later
    night, once the lookup was tried (the row closed, or its pursuit log
    holds a step) and the line is still missing. No count: every armed
    question stays armed (568: no durable cap), competes by its want at the
    gate, and what he is asked rides the agenda's pressure.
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
        route, text = ROUTE_LOOKUP, question_for(page, line)
        if before is not None:
            #: BRIEF 697 A: A GAP ALREADY ARMED KEEPS ITS OWN WORDS. Its
            #: question is re-armed as it was minted, never re-spelled by a
            #: newer template onto a second row (nothing minted is rewritten).
            text = str(before.get("question") or text)
            row = read_state_raw(store, str(before.get("key") or ""))
            #: BRIEF 568: the route the question was armed on (a closed
            #: entry keeps it under `was_route`; its `route` is its status).
            prior = str(before.get("was_route") or before.get("route") or "")
            if row is not None and str(row.get("status") or "") == curiosity.RESOLVED \
                    and str(row.get("resolved_source") or "").strip():
                #: It was ANSWERED. The answer is filed to the page
                #: (`pages.collect_answers`) and the line is the writer's to
                #: retire; the answered row is never re-armed over.
                asks[lid] = {**before, "answered": True, "status": curiosity.RESOLVED}
                continue
            if evicted(row):
                #: BRIEF 568: archived by a budget's count alone, so never
                #: asked and never looked up: re-armed on its OWN route in its
                #: own words (the same key), whatever an older pass marked.
                route = prior if prior in (ROUTE_LOOKUP, ROUTE_ASK_HIM) else ROUTE_LOOKUP
                text = str(before.get("question") or text)
            elif row is not None and not curiosity.is_open(row) \
                    and (before.get("closed") or prior == ROUTE_ASK_HIM):
                #: BRIEF 545: the question PUT TO HIM closed with nothing
                #: sourced. One lookup and one question per gap: it is not
                #: asked again (the line stays for the writer to retire).
                #: BRIEF 568: and the page says so, in step with the row: it is
                #: no longer shown as `asked`, its `route` is the row's status.
                status = str(row.get("status") or "closed")
                asks[lid] = {**before, "closed": True, "status": status,
                             "route": status, "was_route": prior}
                continue
            tried = row is None or not curiosity.is_open(row) or bool(row.get("log"))
            if evicted(row):
                tried = False
            if tried or prior == ROUTE_ASK_HIM:
                route = ROUTE_ASK_HIM
                #: Its own words re-arm its own row (the question to him may
                #: be on a row of its own, below).
                text = str(before.get("question") or text)
                if row is not None and not curiosity.is_open(row) and not evicted(row):
                    #: BRIEF 545: the lookup row CLOSED with the line still
                    #: missing. The question to him is its own row; the
                    #: closed one is never written over (`curiosity.add`).
                    text = question_for(page, line, to_him=True)
        #: The draft's DRAFT-UNVERIFIED, resolved (545): a re-arm of the open
        #: row is `add`'s spike, and `spike`'s refractory branch needs an OPEN
        #: row marked `resolved_frivolous`, which no writer leaves, so a gap's
        #: re-arm is never cooled (run with the knob on in the 545 tests).
        made = curiosity.add(store, text, now=now, about=name if person else "",
                             resolve_via=route, origin=ASK_ORIGIN)
        key = str(made.get("key") or "")
        if not key:
            #: Dropped (every key of its words resolved): nothing is armed.
            if before is not None:
                asks[lid] = dict(before)
            continue
        if made.get("action") == "added":
            out["armed"] += 1
            out["asked"] += int(route == ROUTE_ASK_HIM)
        else:
            out["rearmed"] += 1
            if route == ROUTE_ASK_HIM and curiosity.reroute(store, key, ROUTE_ASK_HIM,
                                                            now=now):
                out["asked"] += 1
        pages.file(store, page, key, kind=pages.K_CURIOSITY, via=pages.VIA_KEY,
                   standing=pages.THOUGHT, now=now, dirty=False)
        asks[lid] = {"key": key, "route": route, "line": line, "question": text,
                     "at": iso(now), "status": "open",
                     "n": int((before or {}).get("n") or 0) + 1}
    retire_filled(store, was, asks, now=now)
    page["asks"] = asks
    return out


def retire_filled(store: StoreLike, was: Mapping[str, Any], asks: Mapping[str, Any], *,
                  now: float) -> int:
    """BRIEF 568: a question whose GAP WAS FILLED is retired. The writer no
    longer lists its line as missing or unsure (it is known now, or was
    struck), so the open row has nothing left to ask: it is archived as
    `GAP_FILLED` through `residents.drop_curiosity` (a compare-and-set, with
    its `curiosity.drop` row). Before 568 such a row stayed open and only the
    durable cap would ever have taken it. A row another gap still holds, or
    one already closed (save one the old budget archived, 570), is left
    alone. Returns how many it retired."""
    from . import curiosity, residents

    held = {str(a.get("key") or "") for a in asks.values() if isinstance(a, Mapping)}
    retired = 0
    for lid, entry in was.items():
        if lid in asks or not isinstance(entry, Mapping):
            continue
        key = str(entry.get("key") or "")
        if not key or key in held:
            continue
        row = read_state_raw(store, key)
        #: BRIEF 570: a row the old budget archived (`evicted`) whose line the
        #: writer no longer lists (reworded, filled or struck) is retired too:
        #: before, it was skipped as not open, fell out of `asks`, and kept a
        #: budget's reason that archives nothing (5 of the 18 on 11-20).
        if row is None or not (curiosity.is_open(row) or evicted(row)):
            continue
        residents.drop_curiosity(store, key, now, GAP_FILLED, over_cap=True)
        retired += 1
    return retired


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
    "ask_card", "first_card",
    "DIGEST_CONSUMER", "DIGEST_SCHEMA", "SPAN_TOKENS", "all_rows", "apply_digest",
    "digest_lines_shown", "digest_messages", "digest_span", "digest_tokens",
    "digested_refs", "live_digests", "children", "PLAN_RETIRE", "plan_holds", "restale",
    "retire_planned", "write_digest",
    "BAR_BASE", "BAR_HL_ACTIVE_S", "BAR_HL_QUIET_S", "BAR_RAISE", "JUMP", "WANT_PER_DAY",
    "FACULTY", "turn_s", "turn_clock", "window_clock",
    "age", "age_page", "bar", "fact_seen", "jump", "mark_unreached", "want", "history_lines",
    "ASK_ORIGIN", "GAP_FILLED", "ROUTE_ASK_HIM", "ROUTE_LOOKUP", "answers", "arm_missing",
    "arm_page", "evicted", "retire_filled",
    "arms",
    "question_for", "steers",
    "NAMES_MAX", "accept_names", "name_refs", "strike_names",
    "CARD_FOR_HEADER", "card_for",
    "CARD_SCHEMA", "CONSUMER", "INPUT_TOKENS", "KNOWN_MAX", "NOT_CONFIRMED", "PASS_EVENT",
    "SHORT_KNOWN", "SHORT_TOKENS", "apply_reply", "card_messages", "card_view", "changes",
    "cut_short", "due_pages", "gist_of", "has_card", "keyed_to", "kid", "known_line",
    "nightly", "open_and_doing", "read_reply", "record_version", "render_card",
    "rows_shown", "settle", "stamp", "strike", "summary_of", "versions", "wants_card",
    "REFUSED_ON", "digest_owed", "owed_answer", "refused_unchanged",
    "write_card",
    "PARSE_RETRIES", "REFS_SIZED", "ask", "attempt_of", "card_ceiling",
    "card_failed", "digest_ceiling", "fullest_card", "retry_note",
    "FIXED_FIELDS", "NOT_ABOUT_ITEM", "NOT_ABOUT_MAX", "PER_ROW_FIELDS",
    "REPLY_CHARS_PER_TOKEN", "reply_tokens",
    "CUT_MARK", "GIST_GUARD", "GUARD", "LINE_GUARD", "SUMMARY_GUARD", "kept_whole",
    "EMPTY_CARD", "card_refused", "empty_card",
    "ROWS_GONE", "not_a_card",
    "OVERHEARD_CHARS", "OVERHEARD_CUT", "OVERHEARD_FIELD", "OVERHEARD_FORM",
    "OVERHEARD_MARK", "OVERHEARD_MAX", "OVERHEARD_RETIRED", "cut_overheard", "heard_refs",
    "is_heard", "overheard_lines", "overheard_owed", "writable",
]
