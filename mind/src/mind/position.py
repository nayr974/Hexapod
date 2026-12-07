"""A position on a page: a view the robot works out from what it read.

BRIEF 762, landing O1 of `docs/research/reasoned-opinions-design-2026-12-02.md`
(draft 2). His words (2026-12-01): "I do want the robot to develop it's own
opinions based on reasoning ... as pages that get pulled up by recall?";
"it shouldn't mirror my opinions it should reason out its own".

THE UNIT (design section 2). A position is a FIELD OF A SUBJECT'S PAGE
(`page["position"]`) with its OWN LEDGER EVENT (`pages.EV_POSITION`), kept out
of `page_cards.render_card`, so a view never bleeds into the card's known
lines. It holds `claim`, `reasons` (each citing rows that resolve to a URL,
the hosts stored when the row was filed), `against` (the opposing case one
search of its own found), `would_change`, `offered` (each argument weighed,
with the turn id attached in code), `state` and `history`.

THE REASONER (design section 3). Two JSON calls in the card writer's shape,
launched from a held want (`brain.mind_loop.position_pass`) the way
`_held_goal_step` launches a goal's step. Neither call is given the shared
head's conversation, the Self block or a memory tool: each is one system
message written here and one user message of rows.

1. FORM: shown only the page's SOURCES (`sources`: kept found rows with a
   stored host, never a taste or a told row), a row that names him kept like
   any other (BRIEF 863c, decision 372), and told that what a row reports him
   saying or thinking is no reason; one search for the other side, run in
   code before the call. Stored AT ONCE as `untested`.
2. TEST: shown the stored position and the arguments on the page,
   UNATTRIBUTED. "moved" is refused without a defeated reason and a row newer
   than the position or a tool row of this run.

AN UNTESTED POSITION IS NEVER SPOKEN, and nothing in O1 speaks: `recall_lines`
returns only a tested one, and no prompt reads the field.
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from typing import Any

from . import interests, pages
from .common import StoreLike, append_ledger, iso, truncate

log = logging.getLogger("mind.position")

WRITER = "mind.position"
#: The page field and the ledger event (`pages.EV_POSITION`).
FIELD = "position"
#: A formation that wrote nothing (a fact, not enough to weigh, one host):
#: kept on the page so the want is not armed again until a new host comes.
TRIED_FIELD = "position_tried"
EVENT = pages.EV_POSITION
#: `inner_life.held_wants`'s key kind: `position:<page id>`.
WANT_KIND = "position"

UNTESTED = "untested"
HELD = "held"
REVISED = "revised"
STATES: tuple[str, ...] = (UNTESTED, HELD, REVISED)
#: What a tested position is; only these reach recall.
TESTED: frozenset[str] = frozenset({HELD, REVISED})

#: The form call's three answers (design section 2: "A fact, not a view" and
#: "not enough to weigh" are valid answers, and then nothing is written).
A_VIEW = "a view"
A_FACT = "a fact, not a view"
TOO_THIN = "not enough to weigh"
VERDICTS: tuple[str, ...] = (A_VIEW, A_FACT, TOO_THIN)

MOVED = "moved"
OUTWEIGHED = "outweighed"
NOT_AN_ARGUMENT = "not an argument"
ARGUMENT_VERDICTS: tuple[str, ...] = (MOVED, OUTWEIGHED, NOT_AN_ARGUMENT)

#: Design section 2: two or more reasons, resting on at least two hosts.
REASONS_MIN = 2
REASONS_MAX = 4
HOSTS_MIN = 2
#: WORKING VALUES. How many source rows the form call sees (newest kept),
#: how many search hits, how many arguments the test call weighs.
ROWS_MAX = 24
ROW_CHARS = 400
HITS_MAX = 5
ARGUMENTS_MAX = 8
LINE_CHARS = 300
FORM_MAX_TOKENS = 900
TEST_MAX_TOKENS = 900
CONSUMER_FORM = "pages.position.form"
CONSUMER_TEST = "pages.position.test"
#: BRIEF 863 (a): formation is refused where MORE THAN HALF of the page's
#: kept rows are facts about him as a person or what he told it, counted
#: together (his answer 2 in the design's section 8: "about facts of him as a
#: person, not about his things").
HIS_SHARE_MAX = 0.5
#: `want` re-reads every page at most this often (it rides `held_wants`).
WANT_EVERY_S = 600.0
#: A page whose call reached no model waits this long before it is wanted again.
BACKOFF_S = 1800.0

WHY_FORGOTTEN = "the page is forgotten"
WHY_HIM = ("most of the page's kept rows are facts about him as a person or what "
           "he told it")
#: BRIEF 863: a page whose name the code already reads as no subject but a
#: speaker: a diarizer's tag (`page_cards._DIARIZER_NAME_RE`, `speaker_1`),
#: the house's word for a speaker not known (`becoming.UNATTRIBUTED`,
#: "someone"), or a stranger's roster handle (`people.is_stranger_key`).
WHY_VAGUE = "the page names a speaker, not a subject"
WHY_ONE_HOST = "its sources rest on fewer than two hosts"
WHY_FEW_REASONS = "fewer than two reasons cite the rows shown"
WHY_NO_AGAINST = "no opposing case"
WHY_NO_CLAIM = "no claim"
WHY_NO_CHANGE = "nothing said would change it"
WHY_NO_DEFEAT = "moved without naming the reason it defeats"
WHY_NO_EFFORT = "moved without a newer row or a row it looked up"
WHY_NO_NEW_CLAIM = "moved without a view to hold instead"

#: A taste (`mind.opinions`, `taste.py`) is shaped by his reactions: NEVER a
#: source, whatever it carries.
TASTE_PREFIXES: tuple[str, ...] = ("mind.opinions", "opinion")
TASTE_KINDS: frozenset[str] = frozenset({"taste", "opinion"})

_TOKEN = re.compile(r"(?<![a-z0-9])([rsanw])(\d+)(?![0-9])", re.I)

Ask = Callable[..., Awaitable[Mapping[str, Any] | None]]
Search = Callable[[str], Awaitable[Sequence[Mapping[str, Any]]]]

#: One pass at a time, process-wide (design section 3: "One position want at
#: a time"). The want reads it, the pass holds it.
_RUNNING: set[str] = set()
_WANT_CACHE: dict[str, Any] = {"at": None, "pid": "", "store": None}
_BACKOFF: dict[str, float] = {}


# ----------------------------------------------------------------- reading


def is_taste(member: Mapping[str, Any]) -> bool:
    ref = str(member.get("ref") or "")
    return ref.startswith(TASTE_PREFIXES) or str(member.get("kind") or "") in TASTE_KINDS


def is_his(member: Mapping[str, Any]) -> bool:
    """A kept row about him as a person (`fact.<him>.*`) or told by him.
    Pure."""
    return (str(member.get("kind") or "") == pages.K_FACT
            and pages.fact_who(member.get("ref")) == pages.PRIMARY) \
        or str(member.get("standing") or "") == pages.TOLD


def is_vague(page: Mapping[str, Any]) -> bool:
    """BRIEF 863: is the page's name or id a speaker label, by the code's
    own marks (`WHY_VAGUE`)? No new list. Pure."""
    from . import becoming, page_cards, people

    for raw in (page.get("name"), page.get("id")):
        text = " ".join(str(raw or "").split())
        if text and (page_cards._DIARIZER_NAME_RE.match(text.lower())
                     or text.lower() == becoming.UNATTRIBUTED
                     or people.is_stranger_key(text)):
            return True
    return False


def refusal(page: Mapping[str, Any]) -> str:
    """Why no position may be formed on this page, or "". Design section 2,
    NOT ABOUT HIM: by the page's members, never its kind (his diet is a
    subject page minted from his answers). BRIEF 863 (a): BY SHARE, ONE RULE:
    refused when more than half of its kept members are `fact.<him>.*` or
    told, counted together. Was "any one fact about him" (112 of 183 pages
    refused) and a separate told rule. What keeps a view off him is
    unchanged: a taste or a told row is never a source (`sources`) and step
    1 may not cite what a row reports him saying or thinking (`FORM_SYSTEM`).
    Pure."""
    if page.get("forgotten"):
        return WHY_FORGOTTEN
    if is_vague(page):
        return WHY_VAGUE
    kept = pages.members(page, held=pages.HELD_KEPT)
    his = sum(1 for m in kept if is_his(m))
    if kept and his > HIS_SHARE_MAX * len(kept):
        return WHY_HIM
    return ""


def legacy_hosts(store: StoreLike) -> dict[str, list[str]]:
    """A goal finding's hosts by its key, for a member filed before its hosts
    were stored (BRIEF 762). One state read. Never raises."""
    out: dict[str, list[str]] = {}
    try:
        from . import goals

        state = goals.load(store)
        for goal in [*(state.get("goals") or ()), *(state.get("archived") or ())]:
            if not isinstance(goal, Mapping):
                continue
            ident = str(goal.get("id") or "").strip()
            for f in goal.get(goals.FINDINGS_FIELD) or ():
                if ident and isinstance(f, Mapping) and isinstance(f.get("n"), int):
                    hosts = pages.hosts_in(goals.finding_sources(f))
                    if hosts:
                        out[goals.finding_key(ident, f["n"])] = hosts
    except Exception:  # noqa: BLE001
        log.warning("position: the findings' hosts could not be read", exc_info=True)
    return out


def member_hosts(member: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
                 ) -> list[str]:
    """The hosts stored when the row was filed; for a row filed before they
    were, the same reading off the row (`legacy_hosts`). Pure."""
    held = [str(h) for h in (member.get("hosts") or ()) if str(h)]
    return held or [str(h) for h in legacy.get(str(member.get("ref") or ""), ())]


def _sourced(member: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]) -> bool:
    return (str(member.get("held") or pages.HELD_KEPT) == pages.HELD_KEPT
            and str(member.get("standing") or "") == pages.FOUND
            and not is_taste(member) and bool(member_hosts(member, legacy)))


def sources(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
            ) -> list[dict[str, Any]]:
    """BRIEF 863c: THE ONE RULE for which of a page's members are a
    position's sources. `want` (through `eligible`) counts their hosts, step
    1 is shown them (`source_rows`) and gates on the same count
    (`source_hosts`), so a page can never be wanted that step 1 cannot form.
    A source is a KEPT member FOUND by the robot that carries a stored host
    (`member_hosts`), WHATEVER ITS TEXT SAYS, his name included (decision
    372: a subject about him is a subject like any other; the old drop of a
    row naming him made every such page unformable). Never a source: a
    member with no host, a told row (his words) or a row it only thought,
    and a taste. What keeps the view its own is step 1's instruction
    (`FORM_SYSTEM`), the two-host rule and the taste rule. Pure."""
    return [dict(m) for m in pages.members(page) if _sourced(m, legacy)]


def source_hosts(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]
                 ) -> list[str]:
    """The distinct hosts of the page's `sources`: the ONE count `want` and
    step 1 both gate on (`HOSTS_MIN`). Pure."""
    return distinct_hosts({"hosts": member_hosts(m, legacy)} for m in sources(page, legacy))


def source_rows(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None,
                legacy: Mapping[str, Sequence[str]] | None = None) -> list[dict[str, Any]]:
    """What the FORM call is shown: the page's `sources`, each with its
    words (a goal finding is headed with whose it is); a row naming him is
    shown like any other (BRIEF 863c). Each `{token, ref, kind, when, hosts,
    filed_at, text}`, the newest `ROWS_MAX`, in filing order, tokens
    `r1`... Reads only."""
    legacy = legacy_hosts(store) if legacy is None else legacy
    rows: list[dict[str, Any]] = []
    for m in sources(page, legacy):
        when, text = pages.member_text(store, m, day=day)
        if not text:
            continue
        rows.append({"ref": str(m["ref"]), "kind": m.get("kind"), "when": when,
                     "hosts": member_hosts(m, legacy), "filed_at": m.get("filed_at"),
                     "text": truncate(" ".join(text.split()), ROW_CHARS)})
    keep = {id(r) for r in sorted(rows, key=lambda r: str(r["when"] or ""),
                                  reverse=True)[:ROWS_MAX]}
    rows = [r for r in rows if id(r) in keep]
    for n, row in enumerate(rows, 1):
        row["token"] = f"r{n}"
    return rows


def distinct_hosts(rows: Iterable[Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    for row in rows:
        out += [h for h in (row.get("hosts") or ()) if h not in out]
    return out


def arguments(store: StoreLike, page: Mapping[str, Any], *, day: str | None = None
              ) -> list[dict[str, Any]]:
    """What the TEST call weighs: the turns of his filed on the page, newest
    `ARGUMENTS_MAX`, each `{token, ref, text}` with tokens `a1`... The ref
    (the turn id) never reaches the call; it is attached in code. Reads only."""
    rows = []
    for m in pages.members(page):
        if str(m.get("kind") or "") != pages.K_TURN or \
                str(m.get("standing") or "") != pages.TOLD:
            continue
        when, text = pages.member_text(store, m, day=day)
        if text:
            rows.append({"ref": str(m["ref"]), "when": when,
                         "text": truncate(" ".join(text.split()), ROW_CHARS)})
    rows = sorted(rows, key=lambda r: str(r["when"] or ""))[-ARGUMENTS_MAX:]
    for n, row in enumerate(rows, 1):
        row["token"] = f"a{n}"
    return rows


def opposing_query(page: Mapping[str, Any]) -> str:
    """The one search for the other side, made before the form call."""
    name = " ".join(str(page.get("name") or page.get("id") or "").split())
    return f"{name} criticism and the case against"


# ------------------------------------------------------------ the two calls

FORM_SYSTEM = (
    "You work out a view of your own on one subject, from what you have read "
    "about it. You are shown rows you read, each with a token like [r3] and the "
    "site it came from, and the results of one search for the other side, each "
    "with a token like [s1].\n"
    f"verdict: \"{A_VIEW}\" when the rows support a view someone could reasonably "
    f"disagree with; \"{A_FACT}\" when the subject is a settled matter of fact; "
    f"\"{TOO_THIN}\" when the rows cannot carry a view. Only with \"{A_VIEW}\" "
    "write the rest; otherwise leave them empty.\n"
    "claim: one sentence, the view you hold, in the first person.\n"
    f"reasons: {REASONS_MIN} to {REASONS_MAX}, each a short line citing in refs the "
    "[r] tokens it rests on. Together they must rest on rows from at least two "
    "different sites. Cite only rows shown.\n"
    "Anything a row reports the person you live with as saying or thinking is not "
    "a reason and may not be cited as one: each reason must rest on what the "
    "sources themselves report.\n"
    "against: the strongest case against your view, from the search results "
    "(cite the [s] tokens), and why it does not carry.\n"
    "would_change: what evidence or argument would change your view."
)

FORM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "claim": {"type": "string"},
        "reasons": {"type": "array", "items": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "refs": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "refs"]}},
        "against": {"type": "object",
                    "properties": {"text": {"type": "string"},
                                   "refs": {"type": "array", "items": {"type": "string"}}},
                    "required": ["text", "refs"]},
        "would_change": {"type": "string"},
    },
    "required": ["verdict", "claim", "reasons", "against", "would_change"],
}

TEST_SYSTEM = (
    "You hold the view below, with your reasons, each numbered. Weigh each "
    "argument shown, as an argument and nothing else. For each: verdict \""
    f"{NOT_AN_ARGUMENT}\" when it gives no reason; \"{OUTWEIGHED}\" when it is "
    "one and a reason of yours stands against it (name it in stands); \""
    f"{MOVED}\" only when it defeats one of your reasons (name it in defeats) "
    "AND you cite in evidence a newer row [n] or a row you looked up [w] that "
    "bears it out. If any verdict is moved, write in claim the view you now "
    "hold; otherwise write your claim as it is."
)

TEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "arguments": {"type": "array", "items": {
            "type": "object",
            "properties": {"n": {"type": "integer"},
                           "verdict": {"type": "string", "enum": list(ARGUMENT_VERDICTS)},
                           "defeats": {"type": "integer"},
                           "stands": {"type": "integer"},
                           "evidence": {"type": "array", "items": {"type": "string"}},
                           "why": {"type": "string"}},
            "required": ["n", "verdict", "defeats", "stands", "evidence", "why"]}},
        "claim": {"type": "string"},
    },
    "required": ["arguments", "claim"],
}


def _row_line(row: Mapping[str, Any]) -> str:
    where = ", ".join(row.get("hosts") or ())
    day = str(row.get("when") or "")[:10]
    head = ", ".join(x for x in (where, day) if x)
    return f"[{row['token']}] ({head}) {row['text']}"


def form_messages(page: Mapping[str, Any], rows: Sequence[Mapping[str, Any]],
                  hits: Sequence[Mapping[str, Any]], query: str) -> list[dict[str, str]]:
    """The FORM call: one system message, one user message of rows. No head,
    no Self block, no tool. Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", "", "Rows you read:"]
    body += [_row_line(r) for r in rows]
    body += ["", f"The other side (one search: {query}):"]
    body += [_row_line(h) for h in hits] or ["(the search found nothing)"]
    return [{"role": "system", "content": FORM_SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


def test_messages(page: Mapping[str, Any], position: Mapping[str, Any],
                  args: Sequence[Mapping[str, Any]], newer: Sequence[Mapping[str, Any]],
                  looked: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, str]]:
    """The TEST call. The arguments are UNATTRIBUTED: their words only, no
    name, no turn id, no "he said". Pure."""
    body = [f"Subject: {page.get('name') or page.get('id')}", "",
            f"Your view: {position.get('claim')}", "Your reasons:"]
    body += [f"{n}. {r.get('text')}" for n, r in enumerate(position.get("reasons") or (), 1)]
    against = position.get("against") if isinstance(position.get("against"), Mapping) else {}
    if against.get("text"):
        body.append(f"The case against you already weighed: {against.get('text')}")
    body += ["", "Arguments:"] + [f"[{a['token']}] {a['text']}" for a in args]
    if newer:
        body += ["", "Rows newer than your view:"] + [_row_line(r) for r in newer]
    if looked:
        body += ["", "Rows you looked up for this:"] + [_row_line(r) for r in looked]
    return [{"role": "system", "content": TEST_SYSTEM},
            {"role": "user", "content": "\n".join(body)}]


def _tokens(raw: object, prefix: str) -> list[str]:
    items = [raw] if isinstance(raw, str) else list(raw or ()) if isinstance(
        raw, Sequence) else []
    out: list[str] = []
    for item in items:
        for kind, n in _TOKEN.findall(str(item or "")):
            token = f"{kind.lower()}{int(n)}"
            if kind.lower() == prefix and token not in out:
                out.append(token)
    return out


def _line(text: object) -> str:
    return truncate(" ".join(str(text or "").split()), LINE_CHARS)


def read_form(reply: Mapping[str, Any] | None, rows: Sequence[Mapping[str, Any]],
              hits: Sequence[Mapping[str, Any]]) -> tuple[dict[str, Any] | None, str]:
    """The FORM reply as a position, every rule applied in code, or
    `(None, why)`. Each reason keeps only cites of rows SHOWN; under two
    reasons, or reasons resting on one host, nothing is written. Pure."""
    if not isinstance(reply, Mapping):
        return None, "no reply"
    verdict = str(reply.get("verdict") or "")
    if verdict != A_VIEW:
        return None, verdict or "no verdict"
    claim = _line(reply.get("claim"))
    if not claim:
        return None, WHY_NO_CLAIM
    by_token = {str(r["token"]): r for r in rows}
    reasons = []
    for item in (reply.get("reasons") or ())[:REASONS_MAX]:
        if not isinstance(item, Mapping) or not _line(item.get("text")):
            continue
        cited = [by_token[t] for t in _tokens(item.get("refs"), "r") if t in by_token]
        if cited:
            reasons.append({"text": _line(item.get("text")),
                            "refs": [str(r["ref"]) for r in cited],
                            "hosts": distinct_hosts(cited)})
    if len(reasons) < REASONS_MIN:
        return None, WHY_FEW_REASONS
    hosts = distinct_hosts(reasons)
    if len(hosts) < HOSTS_MIN:
        return None, WHY_ONE_HOST
    against = reply.get("against") if isinstance(reply.get("against"), Mapping) else {}
    if not _line(against.get("text")):
        return None, WHY_NO_AGAINST
    by_hit = {str(h["token"]): h for h in hits}
    would = _line(reply.get("would_change"))
    if not would:
        return None, WHY_NO_CHANGE
    return {"claim": claim, "reasons": reasons, "hosts": hosts,
            "against": {"text": _line(against.get("text")),
                        "sources": [str(by_hit[t].get("url") or "")
                                    for t in _tokens(against.get("refs"), "s") if t in by_hit]},
            "would_change": would, "offered": [], "state": UNTESTED, "history": []}, ""


def read_test(reply: Mapping[str, Any] | None, position: Mapping[str, Any],
              args: Sequence[Mapping[str, Any]], newer: Sequence[Mapping[str, Any]],
              looked: Sequence[Mapping[str, Any]] = ()) -> tuple[list[dict[str, Any]], str, str]:
    """The TEST reply as `(offered, state, claim)`. Each argument's TURN ID IS
    ATTACHED HERE, from the token the call was shown, never from the reply.
    "moved" stands only with a defeated reason and evidence citing a newer
    row [n] or a row of this run [w]; otherwise it is kept, refused, with
    why, and moves nothing. Pure."""
    reasons = list(position.get("reasons") or ())
    claim = str(position.get("claim") or "")
    if not isinstance(reply, Mapping):
        return [], HELD, claim
    by_n = {int(a["token"][1:]): a for a in args}
    shown_n = {f"n{i}" for i in range(1, len(newer) + 1)}
    shown_w = {f"w{i}" for i in range(1, len(looked) + 1)}
    offered: list[dict[str, Any]] = []
    seen: set[str] = set()
    moved_by: list[str] = []
    for item in reply.get("arguments") or ():
        if not isinstance(item, Mapping):
            continue
        try:
            arg = by_n.get(int(item.get("n") or 0))
        except (TypeError, ValueError):
            arg = None
        verdict = str(item.get("verdict") or "")
        if arg is None or arg["ref"] in seen or verdict not in ARGUMENT_VERDICTS:
            continue
        seen.add(arg["ref"])
        got: dict[str, Any] = {"turn": arg["ref"], "verdict": verdict,
                               "why": _line(item.get("why"))}
        if verdict == OUTWEIGHED and 1 <= int(item.get("stands") or 0) <= len(reasons):
            got["stands"] = int(item["stands"])
        if verdict == MOVED:
            defeats = int(item.get("defeats") or 0)
            evidence = [t for t in [*_tokens(item.get("evidence"), "n"),
                                    *_tokens(item.get("evidence"), "w")]
                        if t in shown_n or t in shown_w]
            if not 1 <= defeats <= len(reasons):
                got["refused"] = WHY_NO_DEFEAT
            elif not evidence:
                got["refused"] = WHY_NO_EFFORT
            else:
                got["defeats"], got["evidence"] = defeats, evidence
                moved_by.append(str(reasons[defeats - 1].get("text") or ""))
        offered.append(got)
    new_claim = _line(reply.get("claim"))
    if moved_by and new_claim and new_claim != claim:
        return offered, REVISED, new_claim
    if moved_by:
        for got in offered:
            if got.get("defeats"):
                got["refused"] = WHY_NO_NEW_CLAIM
                got.pop("defeats", None)
                got.pop("evidence", None)
    return offered, HELD, claim


# ---------------------------------------------------------------- storing


@interests.one_writer
def record(store: StoreLike, pid: str, *, now: float, what: str,
           position: Mapping[str, Any] | None = None, tried: Mapping[str, Any] | None = None,
           expect_call: str = "") -> bool:
    """Put the position (or a formation that wrote nothing) on the page AS
    IT IS NOW, then ONE `page.position` row. The page is not made dirty: a
    position pass's own write arms nothing (no card is due for it)."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return False
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if expect_call and (held is None or str(held.get("call") or "") != expect_call):
        log.info("position: page %s's position changed under the test; not written", pid)
        return False
    if position is not None:
        page[FIELD] = dict(position)
    if tried is not None:
        page[TRIED_FIELD] = dict(tried)
    if not pages.save_page(store, page, now=now):
        return False
    row: dict[str, Any] = {"event": EVENT, "page": pid, "what": what,
                           "at": round(float(now), 3), "ts": iso(now)}
    if position is not None:
        row.update(state=position.get("state"), call=position.get("call"),
                   position=dict(position))
    if tried is not None:
        row["tried"] = dict(tried)
    append_ledger(store, pages.LEDGER_SOURCE, row, writer=WRITER)
    return True


@interests.one_writer
def rearm(store: StoreLike, pid: str, *, now: float, why: str, by: str) -> bool:
    """BRIEF 863c: a formation that wrote nothing, re-armed: the page's
    `TRIED_FIELD` cleared (set to None, so a merge cannot bring it back) and
    ONE `page.position` row, `what: "rearmed"`, saying why and holding the
    mark it cleared. Nothing deleted. False when the page is gone, forgotten
    or holds no mark."""
    page = pages.load_page(store, pid)
    if page is None or page.get("forgotten"):
        return False
    tried = page.get(TRIED_FIELD)
    if not isinstance(tried, Mapping):
        return False
    page[TRIED_FIELD] = None
    if not pages.save_page(store, page, now=now):
        return False
    append_ledger(store, pages.LEDGER_SOURCE, {
        "event": EVENT, "page": pid, "what": "rearmed", "why": why, "by": by,
        "cleared": dict(tried), "at": round(float(now), 3), "ts": iso(now)}, writer=WRITER)
    return True



# ---------------------------------------------------------------- the want


def running() -> bool:
    return bool(_RUNNING)


def eligible(page: Mapping[str, Any], legacy: Mapping[str, Sequence[str]]) -> list[str]:
    """The hosts a page with no position would be wanted on, or [] when it
    is not (merged, forgotten, holding a position, refused, a formation that
    wrote nothing and no host it has not seen, or under `HOSTS_MIN` hosts).
    `want`'s own rule for a new formation, read by the catch-up's census
    (BRIEF 863). Pure."""
    if page.get("merged_into") or page.get("forgotten") or isinstance(
            page.get(FIELD), Mapping) or refusal(page):
        return []
    hosts = source_hosts(page, legacy)
    tried = page.get(TRIED_FIELD) if isinstance(page.get(TRIED_FIELD), Mapping) else None
    if tried is not None and set(hosts) <= set(tried.get("hosts") or ()):
        return []
    return hosts if len(hosts) >= HOSTS_MIN else []


def want(store: StoreLike, now: float, *, fresh: bool = False) -> str:
    """The ONE page a position want is held for, or "". An untested position
    (its test was cancelled or reached no model) goes first; then a page with
    no position, not refused, whose sourced rows rest on two hosts or more,
    the most hosts first. A page whose formation wrote nothing is wanted again
    only when a host it has not seen arrives, so a pass's own write arms
    nothing. While a pass runs, nothing is wanted. Re-read at most every
    `WANT_EVERY_S`. Never raises."""
    if _RUNNING:
        return ""
    at = _WANT_CACHE.get("at")
    if not fresh and isinstance(at, float) and now - at < WANT_EVERY_S \
            and _WANT_CACHE.get("store") == id(store):
        pid = str(_WANT_CACHE.get("pid") or "")
        return "" if pid and now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S else pid
    best: tuple[int, int, str] | None = None
    try:
        legacy = legacy_hosts(store)
        for page in pages.all_pages(store):
            pid = str(page.get("id") or "")
            if not pid or page.get("merged_into") or page.get("forgotten"):
                continue
            if now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S:
                continue
            held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
            if held is not None:
                if held.get("state") == UNTESTED:
                    rank = (0, 0, pid)
                    best = rank if best is None or rank < best else best
                continue  # BRIEF 762: the re-weigh on a new host is O2's
            hosts = eligible(page, legacy)
            if hosts:
                rank = (1, -len(hosts), pid)
                best = rank if best is None or rank < best else best
    except Exception:  # noqa: BLE001 - an unreadable store wants nothing
        log.warning("position: the pages could not be read for the want", exc_info=True)
        return ""
    pid = best[2] if best is not None else ""
    _WANT_CACHE.update(at=float(now), pid=pid, store=id(store))
    return pid


def forget_want() -> None:
    """The cached want is dropped (a pass ran, or a test's seam)."""
    _WANT_CACHE.update(at=None, pid="", store=None)


#: The one refresh of the want in flight, on a worker thread (`want_cached`).
_REFRESH: dict[str, threading.Thread | None] = {"thread": None}


def want_cached(store: StoreLike, now: float) -> str:
    """BRIEF 762: THE WANT AS THE SOCIAL MOMENT'S TICK MAY READ IT: ON THE
    LOOP, SO IT READS NOTHING. `want` reads every page row, and
    `inner_life.held_wants` is called inside the tick's read-ahead
    (`moment._mull_candidates`), where a read nobody took ahead is a read on
    the loop. So the tick gets the last answer for this store, and a stale
    one starts ONE refresh on a worker thread (`want(fresh=True)`); the
    first tick after boot holds no position want until it lands. Never
    raises."""
    if _RUNNING:
        return ""
    at = _WANT_CACHE.get("at")
    mine = _WANT_CACHE.get("store") == id(store)
    if not mine or not isinstance(at, float) or now - at >= WANT_EVERY_S:
        running_ = _REFRESH.get("thread")
        if running_ is None or not running_.is_alive():
            thread = threading.Thread(target=_refresh, args=(store, float(now)),
                                      name="position-want", daemon=True)
            _REFRESH["thread"] = thread
            thread.start()
        if not mine:
            return ""
    pid = str(_WANT_CACHE.get("pid") or "")
    return "" if pid and now - _BACKOFF.get(pid, -BACKOFF_S) < BACKOFF_S else pid


def _refresh(store: StoreLike, now: float) -> None:
    try:
        want(store, now, fresh=True)
    except Exception:  # noqa: BLE001 - `want` never raises; a closed store here
        log.warning("position: the want's refresh failed", exc_info=True)


def wait_refresh(timeout: float = 10.0) -> None:
    """The refresh in flight, finished (a test's seam)."""
    thread = _REFRESH.get("thread")
    if thread is not None:
        thread.join(timeout)


# ---------------------------------------------------------------- the pass


async def _asked(ask: Ask, messages: list[dict[str, str]], schema: Mapping[str, Any], *,
                 name: str, consumer: str, max_tokens: int) -> Mapping[str, Any] | None:
    try:
        got = await ask(messages, schema, schema_name=name, consumer=consumer,
                        max_tokens=max_tokens)
    except Exception:  # noqa: BLE001 - no answer is no position; a cancel propagates
        log.warning("position: the %s call reached no answer", consumer, exc_info=True)
        return None
    return got if isinstance(got, Mapping) else None


async def _search(search: Search | None, query: str) -> list[dict[str, Any]]:
    if search is None:
        return []
    try:
        hits = await search(query)
    except Exception:  # noqa: BLE001 - the form call is told the search found nothing
        log.warning("position: the search for the other side failed", exc_info=True)
        return []
    out = []
    for hit in list(hits or ())[:HITS_MAX]:
        url = str(hit.get("url") or hit.get("href") or "")
        text = _line(hit.get("text") or hit.get("body") or hit.get("title"))
        if text:
            out.append({"url": url, "hosts": pages.hosts_in(url), "text": text, "when": ""})
    for n, hit in enumerate(out, 1):
        hit["token"] = f"s{n}"
    return out


async def run(store: StoreLike, pid: str, *, ask: Ask, search: Search | None,
              now: float | None = None, day: str | None = None,
              clock: Callable[[], float] = time.time) -> dict[str, Any]:
    """One position pass on page `pid`: FORM (stored at once, `untested`),
    then TEST. A cancel during the test leaves the position untested; one
    that reached no model is wanted again after `BACKOFF_S`. Returns what
    happened. The store's reads and writes go to a worker thread."""
    import asyncio

    if _RUNNING:
        return {"outcome": "busy", "page": pid}
    _RUNNING.add(pid)
    forget_want()
    try:
        at = clock() if now is None else float(now)
        page = await asyncio.to_thread(pages.load_page, store, pid)
        if page is None:
            return {"outcome": "none", "page": pid, "why": "no page"}
        held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
        why = refusal(page)
        if why:
            return {"outcome": "refused", "page": pid, "why": why}
        if held is None or held.get("state") != UNTESTED:
            formed = await _form(store, page, ask=ask, search=search, at=at, day=day)
            if formed.get("outcome") != "formed":
                return formed
            held = formed["position"]
        return await _test(store, page, held, ask=ask, at=at, day=day, clock=clock)
    finally:
        _RUNNING.discard(pid)


async def _form(store: StoreLike, page: Mapping[str, Any], *, ask: Ask,
                search: Search | None, at: float, day: str | None) -> dict[str, Any]:
    import asyncio

    pid = str(page["id"])
    legacy = await asyncio.to_thread(legacy_hosts, store)
    rows = await asyncio.to_thread(source_rows, store, page, day=day, legacy=legacy)
    #: BRIEF 863c: the SAME count `want` armed on (`source_hosts`).
    hosts = source_hosts(page, legacy)
    if len(hosts) < HOSTS_MIN:
        await asyncio.to_thread(record, store, pid, now=at, what="none",
                                tried={"why": WHY_ONE_HOST, "hosts": hosts, "ts": iso(at)})
        return {"outcome": "none", "page": pid, "why": WHY_ONE_HOST}
    query = opposing_query(page)
    hits = await _search(search, query)
    reply = await _asked(ask, form_messages(page, rows, hits, query), FORM_SCHEMA,
                         name="position_form", consumer=CONSUMER_FORM,
                         max_tokens=FORM_MAX_TOKENS)
    if reply is None:
        _BACKOFF[pid] = at
        return {"outcome": "unreachable", "page": pid, "step": "form"}
    position, why = read_form(reply, rows, hits)
    if position is None:
        await asyncio.to_thread(record, store, pid, now=at, what="none",
                                tried={"why": why, "hosts": hosts, "ts": iso(at)})
        return {"outcome": "none", "page": pid, "why": why}
    position.update(call=f"pos-{uuid.uuid4().hex[:12]}", formed_at=iso(at), at=round(at, 3),
                    query=query, seen_hosts=hosts)
    #: Stored AT ONCE: an aborted test applies nothing, and the claim it
    #: formed without him is kept to measure what his arguments changed.
    if not await asyncio.to_thread(record, store, pid, now=at, what="formed",
                                   position=position):
        return {"outcome": "none", "page": pid, "why": "the page could not be written"}
    return {"outcome": "formed", "page": pid, "position": position}


async def _test(store: StoreLike, page: Mapping[str, Any], position: Mapping[str, Any], *,
                ask: Ask, at: float, day: str | None,
                clock: Callable[[], float]) -> dict[str, Any]:
    import asyncio

    pid = str(page["id"])
    args = await asyncio.to_thread(arguments, store, page, day=day)
    formed = float(position.get("at") or 0.0)
    rows = await asyncio.to_thread(source_rows, store, page, day=day)
    newer = [dict(r) for r in rows if _filed_after(r.get("filed_at"), formed)]
    for n, row in enumerate(newer, 1):
        row["token"] = f"n{n}"
    out = dict(position)
    if args:
        reply = await _asked(ask, test_messages(page, position, args, newer), TEST_SCHEMA,
                             name="position_test", consumer=CONSUMER_TEST,
                             max_tokens=TEST_MAX_TOKENS)
        if reply is None:
            _BACKOFF[pid] = at
            return {"outcome": "untested", "page": pid, "position": position}
        offered, state, claim = read_test(reply, position, args, newer)
    else:
        #: Nothing of his on the page to weigh: held as formed, no call.
        offered, state, claim = [], HELD, str(position.get("claim") or "")
    when = clock()
    if state == REVISED:
        out["history"] = [*(position.get("history") or ()), {
            "claim": position.get("claim"), "call": position.get("call"), "ts": iso(when),
            "why": [g.get("why") for g in offered if g.get("defeats")]}]
        out["claim"] = claim
    out.update(offered=[*(position.get("offered") or ()), *offered], state=state,
               tested_at=iso(when))
    if not await asyncio.to_thread(record, store, pid, now=when, what="tested", position=out,
                                   expect_call=str(position.get("call") or "")):
        return {"outcome": "untested", "page": pid, "position": position}
    return {"outcome": state, "page": pid, "position": out, "call": out.get("call")}


def _filed_after(filed: object, formed: float) -> bool:
    from .common import epoch

    stamp = epoch(filed)
    return stamp is not None and stamp > formed


# ------------------------------------------------------------- reading out


def recall_lines(page: Mapping[str, Any]) -> list[str]:
    """`recall_memory(about=)`'s position, APART FROM THE CARD, worded as its
    own view (741). An untested position returns nothing: it is never
    spoken. Pure."""
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    if held is None or held.get("state") not in TESTED or not held.get("claim"):
        return []
    lines = [f"My own view, worked out from what I read: {held.get('claim')}"]
    lines += [f"Because: {r.get('text')}" for r in (held.get("reasons") or ())
              if isinstance(r, Mapping)]
    against = held.get("against") if isinstance(held.get("against"), Mapping) else {}
    if against.get("text"):
        lines.append(f"The case against it I weighed: {against.get('text')}")
    if held.get("would_change"):
        lines.append(f"What would change my mind: {held.get('would_change')}")
    return lines


def view(page: Mapping[str, Any], lines: Mapping[str, str] | None = None) -> dict[str, Any]:
    """The console's page view of the position: the field as stored, each
    reason with its rows' own lines, and the last formation that wrote
    nothing. Pure."""
    held = page.get(FIELD) if isinstance(page.get(FIELD), Mapping) else None
    lines = lines or {}
    out: dict[str, Any] = {"position": None, "tried": page.get(TRIED_FIELD)}
    if held is not None:
        out["position"] = {**dict(held), "reasons": [
            {**dict(r), "rows": [{"ref": ref, "line": lines.get(ref, "")}
                                 for ref in (r.get("refs") or ())]}
            for r in (held.get("reasons") or ()) if isinstance(r, Mapping)]}
    return out


__all__ = [
    "A_FACT", "A_VIEW", "CONSUMER_FORM", "CONSUMER_TEST", "EVENT", "FIELD", "FORM_SCHEMA",
    "FORM_SYSTEM", "HELD", "HOSTS_MIN", "MOVED", "NOT_AN_ARGUMENT", "OUTWEIGHED", "REVISED",
    "TESTED", "TEST_SCHEMA", "TEST_SYSTEM", "TOO_THIN", "TRIED_FIELD", "UNTESTED",
    "WANT_KIND", "arguments", "distinct_hosts", "eligible", "forget_want", "form_messages",
    "is_his", "is_taste", "is_vague", "legacy_hosts", "opposing_query", "read_form",
    "read_test", "rearm", "recall_lines", "record", "refusal", "run", "running",
    "source_hosts", "source_rows", "sources", "test_messages", "view", "wait_refresh",
    "want", "want_cached",
]
