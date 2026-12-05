"""BRIEF 730 (3): FOLLOW-UPS. A plan of his, or an event of his, comes back as
"how did it go".

Design `docs/research/what-it-brings-up-design-2026-12-01.md` 3.3, row
`followup`. The week's read: nothing made "how did it go" from a plan or an
event of his. Three sources, each an entry on this faculty's row
(`mind.followups`), each an item worded by 728's frame as an `ask` that says
what it knows first (`telling.ASK_ORIGINS`), told once:

* HIS PLANS. The durable intents the existing promotion promotes
  (`intentions.promote_durable` over `mind.route_intents_durable`): one with a
  day (its `when_hint` on or after the day he said it, else the day he said
  it) is due from that day's END (local midnight after it);
* HIS ENDED CALENDAR EVENTS, read through the existing calendar integration
  as it is today (the briefing fetch's cache rows of his own calendars,
  `public` false; the calendar's address is a secret the integration alone
  reads, and nothing here touches it): one whose `end` has passed is due from
  its end;
* THE NIGHT'S CALL. One Tier A call over HIS turns of the day (`nightly`,
  the faculty `followups`) asks for things worth coming back to, each citing
  turn ids. EACH CITE IS CHECKED IN CODE to be a turn of his on the live
  session (`turns.role = 'user'`, `source IN ('voice','web')`, his session, not
  talked past): an item citing any turn that is not his is REFUSED whole. Each
  is flagged when it concerns health, a person or work.

THE PRIVATE WEIGHT. A flagged follow-up (`Item.private`, carried to the
candidate's meta, so the gate reads no row for it) pays `PRIVATE_W` (10.0,
design 3.3) on the floor of a spoken rung while anyone other than him is
present (`brain.social.moment.Gate._private_term`), and none when its subject
is in the talk in hand (716's words matcher against the open exchange's lines,
matched ahead of the tick). His ruling (answer 5): "It holds them, unless
topics that are already in discussion."

The value is design 3.4's (`reach.value`): `X = max(his, 0.75)`, `fresh` 24 h
from when it is due.

AS REVISED BY PLANNING'S RULINGS ON 730 (12-02, Ryan's word):

* GROUNDS: a follow-up carries EVERY turn of his it rests on, quoted (`said`),
  and its frame says it may refer only to what those quotes hold
  (`brain.social.l4.FOLLOWUP_ONLY_FRAME`); a "we" recount beyond them is
  refused (`mind.recount.WE`, measured against the grounds). A cite whose
  quoted turn shares no subject word with the item is refused in code.
* FEW, RANKED: the night's call asks for at most `ITEMS_MAX` (3), each with
  why it matters to him (`MATTERS`: a plan, a person, a decision, something he
  was waiting on), ranked; the rank is design 3.4's consequence weight on its
  value (`CONSEQUENCE`), so the gate orders them.
* DUE WHEN HE IS NEXT THERE after the event's end (a talk's: the next
  morning, `MORNING_HOUR`), by the existing arrival and presence rows
  (`person.enter` for him, or the scene holding him); never all at local
  midnight. One not raised fades by its freshness.
* PRIVATE BY DEFAULT: a follow-up from a calendar event or a plan is flagged
  (`calendar`, `plan`) and held while anyone else is present unless its
  subject is in the talk; the night's call may clear the flag of one that is
  plainly not private (`not_private`).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from . import agenda, fragment, hearing, reach
from .common import (
    DEFAULT_TZ,
    HIS_SOURCES,
    MISHEARD_WORD_LINE,
    StoreLike,
    epoch,
    iso,
    read_state,
    truncate,
    write_state,
)

log = logging.getLogger("mind.followups")

ORIGIN = "followup"
WRITER = "mind.followups"
#: BRIEF 803: the night's refusal of a follow-up resting on a cut-off turn.
REFUSED_FRAGMENT = "a cite of his was cut off"
#: BRIEF 825: the night's refusal of a follow-up that is a doubt about what
#: was heard (an overheard-only cite is already "a cite that is not his turn").
REFUSED_HEARING = "a doubt about what was heard"
STATE = "mind.followups"
KEY_PREFIX = "followup."
KIND_PLAN = "plan"
KIND_EVENT = "event"
KIND_TALK = "talk"
#: The flags a private follow-up carries (design 3.3: "health, a person or work").
FLAGS: tuple[str, ...] = ("health", "person", "work")
#: Planning's ruling (d): an event's and a plan's flag, by default.
FLAG_CALENDAR = "calendar"
FLAG_PLAN = "plan"
#: Planning's ruling (b): why one matters to him, and the consequence weight
#: each rank carries (design 3.4's `consequence`, 1.0 for a told ground,
#: stepped down by the call's own rank so the gate orders them).
MATTERS: tuple[str, ...] = ("plan", "person", "decision", "waiting")
CONSEQUENCE: tuple[float, ...] = (1.0, 0.85, 0.7)
#: Planning's ruling (c): a talk's follow-up is due the next morning.
MORNING_HOUR = 7
#: Design 3.3: the added floor weight while anyone else is present.
PRIVATE_W = 10.0
#: How long a follow-up is offered after it is due (`fresh` is 24 h).
SHELF_S = 3 * 86400.0
KEPT = 200
#: The durable intents' row and its member (`intentions.DURABLE_STATE`).
DURABLE_STATE = "mind.route_intents_durable"
#: The briefing fetch's cache (`brain.integrations.briefing.CACHE_KEY`).
CACHE_KEY = "briefing.cache"
NOTE_CHARS = 400
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
#: The night's call: how much of his day it is shown, and its outcome's bound.
TURNS_SHOWN = 400
TURN_CHARS = 300
ITEMS_MAX = 3
MODEL_TIMEOUT_S = 240.0


def _id(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def load(store: StoreLike) -> dict[str, Any]:
    row = read_state(store, STATE) or {}
    return {"entries": [dict(e) for e in row.get("entries") or () if isinstance(e, Mapping)],
            "nights": dict(row.get("nights") or {})}


def save(store: StoreLike, state: Mapping[str, Any]) -> bool:
    return write_state(store, STATE, state, writer=WRITER)


def _add(state: dict[str, Any], entry: Mapping[str, Any]) -> bool:
    if any(e.get("id") == entry["id"] for e in state["entries"]):
        return False
    state["entries"].append(dict(entry))
    state["entries"] = state["entries"][-KEPT:]
    return True


# ------------------------------------------------------------------ his plans


def plan_day(entry: Mapping[str, Any], *, tz: str = DEFAULT_TZ) -> _dt.date | None:
    """The day a durable intent is for: its `when_hint`'s weekday on or after
    the day he said it, "today"/"tonight" that day, "tomorrow" the next; with
    no hint, None (a plan with no day has no follow-up). Pure."""
    said = str(entry.get("date") or "").strip()
    try:
        base = _dt.date.fromisoformat(said)
    except ValueError:
        at = epoch(entry.get("ts"))
        if at is None:
            return None
        base = _dt.datetime.fromtimestamp(at, ZoneInfo(tz)).date()
    hint = str(entry.get("when_hint") or "").strip().lower()
    if not hint:
        return None
    #: BRIEF 766 (8): the day is the one in the CLAUSE that holds the plan,
    #: not the first cue word anywhere ("I talked to my boss on Monday and
    #: I'll email him" is no plan for Monday). No day there: no day.
    clause = plan_clause(str(entry.get("text") or ""), str(entry.get("intent") or ""))
    if clause:
        hint = _day_cue(clause)
        if not hint:
            return None
    if hint in ("today", "tonight", "this evening", "this afternoon", "this morning"):
        return base
    if hint == "tomorrow":
        return base + _dt.timedelta(days=1)
    for i, name in enumerate(WEEKDAYS):
        if name in hint:
            return base + _dt.timedelta(days=(i - base.weekday()) % 7)
    return None


#: BRIEF 766 (8): where one clause of his ends and the next begins.
_CLAUSE_CUT = re.compile(r"[.;!?,]|\b(?:and|but|so|then|because|although|though)\b", re.I)
_DAY_CUES: tuple[str, ...] = (*WEEKDAYS, "tomorrow", "tonight", "today", "this evening",
                              "this afternoon", "this morning")


def _day_cue(text: str) -> str:
    """The first day cue in `text`, lowered, or "". Pure."""
    low = text.lower()
    found = [(m.start(), cue) for cue in _DAY_CUES
             for m in re.finditer(rf"\b{re.escape(cue)}\b", low)]
    return min(found)[1] if found else ""


def plan_clause(text: str, intent: str) -> str:
    """BRIEF 766 (8): the clause of what he said that holds the plan: the one
    sharing the most whole words with the intent, the later on a tie (a plan
    is said after what led to it). "" when no clause shares one. Pure."""
    want = _whole(intent)
    best, score = "", 0
    for clause in _CLAUSE_CUT.split(text):
        n = len(_whole(clause) & want)
        if n and n >= score:
            best, score = clause, n
    return best


def morning_after(day: Any, *, tz: str = DEFAULT_TZ) -> float:
    """`MORNING_HOUR` local on the day after `day` (a date or its ISO text)."""
    d = day if isinstance(day, _dt.date) else _dt.date.fromisoformat(str(day)[:10])
    return day_end(d, tz=tz) + MORNING_HOUR * 3600.0


def day_end(day: _dt.date, *, tz: str = DEFAULT_TZ) -> float:
    """Local midnight after `day`."""
    nxt = day + _dt.timedelta(days=1)
    return _dt.datetime(nxt.year, nxt.month, nxt.day, tzinfo=ZoneInfo(tz)).timestamp()


def open_intents(store: StoreLike) -> list[Mapping[str, Any]] | None:
    """His durable intents still open, or None when the row cannot be read
    (BRIEF 766 (8): an unread row closes nothing). Never raises."""
    try:
        row = read_state(store, DURABLE_STATE)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(row, Mapping):
        return None
    return [e for e in (row.get("intents") or ())
            if isinstance(e, Mapping) and str(e.get("status") or "open") == "open"]


def plans(store: StoreLike, *, tz: str = DEFAULT_TZ) -> list[dict[str, Any]]:
    """An entry per durable intent with a day, open or due (not resolved or
    expired). Never raises."""
    row = read_state(store, DURABLE_STATE) or {}
    out = []
    for e in row.get("intents") or ():
        if not isinstance(e, Mapping) or str(e.get("status") or "open") not in ("open",):
            continue
        day = plan_day(e, tz=tz)
        what = " ".join(str(e.get("intent") or e.get("text") or "").split())
        if day is None or not what:
            continue
        out.append({"id": _id(KIND_PLAN, e.get("id") or what, day.isoformat()),
                    "kind": KIND_PLAN, "about": truncate(what, 200),
                    "said": truncate(str(e.get("text") or ""), TURN_CHARS),
                    "said_at": epoch(e.get("ts")), "day": day.isoformat(),
                    "due_at": day_end(day, tz=tz), "flag": FLAG_PLAN, "cites": [],
                    "told_at": None})
    return out


# -------------------------------------------------------------- his calendar


def event_end(row: Mapping[str, Any]) -> float | None:
    """An event's end: its `end` (`ical.parse_events`, 730), else a day after
    an all-day start, else an hour after a timed one."""
    end = epoch(row.get("end"))
    if end is not None:
        return end
    start = epoch(row.get("start"))
    if start is None:
        return None
    return start + (86400.0 if row.get("all_day") else 3600.0)


def events(store: StoreLike, *, now: float) -> list[dict[str, Any]]:
    """An entry per ENDED event of his own calendars in the briefing fetch's
    cache (`public` false). Never raises."""
    try:
        cache = (store.get("state", CACHE_KEY) or {}).get("json") or {}
    except Exception:  # noqa: BLE001
        return []
    out = []
    for e in cache.get("events") or ():
        if not isinstance(e, Mapping) or e.get("public") is not False:
            continue
        end = event_end(e)
        title = " ".join(str(e.get("title") or "").split())
        if end is None or end > now or not title or title == "(untitled)":
            continue
        out.append({"id": _id(KIND_EVENT, e.get("calendar"), title, e.get("start")),
                    "kind": KIND_EVENT, "about": truncate(title, 200),
                    "day": str(e.get("day") or ""), "start": str(e.get("start") or ""),
                    "all_day": bool(e.get("all_day")), "time": e.get("time"),
                    "due_at": end, "flag": FLAG_CALENDAR, "cites": [], "told_at": None})
    return out


# ----------------------------------------------------------- the night's call


def his_turns(store: StoreLike, *, since: float, until: float,
              session: str) -> list[dict[str, Any]]:
    """His turns on the live session in `[since, until)`, oldest first."""
    marks = ",".join("?" for _ in HIS_SOURCES)
    rows = store.read_sql(  # type: ignore[attr-defined]
        "SELECT id, ts, role, source, text, superseded_by FROM turns WHERE "
        f"session_id = ? AND role = 'user' AND source IN ({marks}) AND ts >= ? AND ts < ? "
        "ORDER BY id LIMIT ?", (session, *HIS_SOURCES, iso(since), iso(until), TURNS_SHOWN))
    from .common import is_his_words

    return [dict(r) for r in rows if is_his_words(dict(r))]


def _as_id(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _whole(text: str) -> set[str]:
    """BRIEF 766 (7): a text's subject words WHOLE (`recount.content`'s
    words, three letters or more, the frame's out), each in its transcript
    variant (`recount.skeleton`'s folds: "Jon" is "John", "cards" is "card")
    but never cut to five letters. Pure."""
    from .recount import _TAG_RE, _WORD_RE, STOP

    out = set()
    for w in _WORD_RE.findall(_TAG_RE.sub(" ", str(text or "")).lower()):
        bare = w.strip("'\u2019").replace("'", "").replace("\u2019", "")
        if len(bare) < 3 or bare in STOP or bare.isdigit():
            continue
        if len(bare) > 3 and bare.endswith("s") and not bare.endswith("ss"):
            bare = bare[:-1]
        bare = bare[0] + bare[1:].replace("h", "")
        out.add(re.sub(r"(.)\1+", r"\1", bare))
    return out


def is_his_turn(store: StoreLike, turn_id: Any, *, session: str) -> dict[str, Any] | None:
    """THE CITE CHECK: the turn by id when it is his on the live session
    (`role` user, `source` voice or web, that session, not talked past), else
    None. Never raises."""
    try:
        tid = int(turn_id)
        rows = store.query("turns", where={"id": tid}, limit=1)
    except Exception:  # noqa: BLE001
        return None
    row = dict(rows[0]) if rows else None
    from .common import is_his_words

    if not row or str(row.get("session_id") or "") != session or not is_his_words(row):
        return None
    return row


SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "followups": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "about": {"type": "string"},
                    "ask": {"type": "string"},
                    "turns": {"type": "array", "items": {"type": "integer"}},
                    "flag": {"type": "string", "enum": ["health", "person", "work", "none"]},
                    "when": {"type": "string"},
                    "matters": {"type": "string", "enum": list(MATTERS)},
                    "why": {"type": "string"},
                    "date": {"type": "string"},
                },
                "required": ["about", "ask", "turns", "flag", "matters", "why"],
            },
        },
        "not_private": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["followups"],
}


def messages(turns: Sequence[Mapping[str, Any]], *, day: str,
             tz: str = DEFAULT_TZ,
             held: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, str]]:
    zone = ZoneInfo(tz)
    lines = []
    for t in turns:
        at = epoch(t.get("ts"))
        when = _dt.datetime.fromtimestamp(at, zone).strftime("%H:%M") if at else ""
        said = truncate(" ".join(str(t.get("text") or "").split()), TURN_CHARS)
        lines.append(f"[turn {t['id']} {when}] {said}")
    system = "\n".join([
        "You are the robot, reading back over what Ryan said to you today, to find the "
        "few things truly worth coming back to with him later, things that MATTER to "
        "him: a plan he made, a person he would want asked after, a decision he was "
        "making, something he was waiting on.",
        "Not small talk, not passing remarks, not his routine: \"did you get any "
        "sleep\" or \"how was dinner\" is not one. Only what HE said counts, and only "
        "what he said today. Each one cites the ids of EVERY turn of his it rests on, "
        "as they are shown; nothing you cannot cite.",
        "For each: `about`, what it is in a few words; `ask`, the one short question you "
        "would come back with, as you would say it to him; `turns`, the ids; `matters`: "
        "`plan`, `person`, `decision` or `waiting`; `why`, one line on why it matters to "
        "him; `flag`: `health` when it concerns his health or someone's, `person` when it "
        "concerns another person, `work` when it concerns his work, else `none`; `date`, "
        "the date the thing falls on, resolved from his words and the day he said them "
        "(\"tomorrow\" said on Monday is Tuesday), as an ISO date, or empty when it has "
        "none. The `ask` names no day (no \"today\", \"tomorrow\", \"yesterday\"): "
        "the day is said for it, as it stands when it is asked. The `ask` and the "
        "`about` use only the words of the turns of his you cite (and of your `why`): "
        "nothing he did not say.",
        f"At most {ITEMS_MAX}, the one that matters most first. None is a fine answer: "
        "an ordinary day may hold nothing worth coming back to.",
        "`not_private`: of the held follow-ups listed (his calendar and his plans, kept "
        "for when he is alone), the ids of any that are plainly not private; usually "
        "none. Return bare JSON.",
        #: BRIEF 775: his words are machine-heard; a slip is read by what fits.
        MISHEARD_WORD_LINE,
    ])
    held_lines = [f"[{h.get('id')}] {h.get('about')}" for h in held]
    user = (f"His turns on {day}, oldest first:\n" + ("\n".join(lines) or "(none)")
            + ("\n\nHeld follow-ups:\n" + "\n".join(held_lines) if held_lines else ""))
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def accept(store: StoreLike, payload: Mapping[str, Any], *, session: str, now: float,
           day: str, shown: Sequence[Any] | None = None
           ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The call's follow-ups as entries, `(kept, refused)`: one citing any
    turn that is not his on the live session is REFUSED whole, as is one with
    no cite. BRIEF 766 (7): and one citing a turn outside `shown`, the ids
    the call was shown (a near id of his from another day is not one of
    them). Never raises."""
    ids = None if shown is None else {int(i) for i in shown}
    kept, refused = [], []
    for raw in list(payload.get("followups") or ())[:ITEMS_MAX]:
        if not isinstance(raw, Mapping):
            continue
        cites = [c for c in (raw.get("turns") or ()) if isinstance(c, (int, str))]
        rows = [is_his_turn(store, c, session=session)
                if ids is None or _as_id(c) in ids else None for c in cites]
        about = " ".join(str(raw.get("about") or "").split())
        ask = " ".join(str(raw.get("ask") or "").split())
        if not cites or any(r is None for r in rows) or not about:
            refused.append({"about": truncate(about, 120), "turns": cites,
                            "why": "no cite" if not cites else "a cite that is not his turn"})
            continue
        #: BRIEF 803: A FOLLOW-UP ON A TURN OF HIS THAT WAS CUT OFF IS REFUSED
        #: WHOLE. A fragment is clarified in its exchange or never; the
        #: refusal is on the night's row (`refused`) and its own
        #: (`fragment.refused`).
        cut = fragment.refused_on(store, site=fragment.SITE_FOLLOWUP,
                                  refs=[int(r["id"]) for r in rows], now=now, writer=WRITER)
        if cut is not None:
            refused.append({"about": truncate(about, 120), "turns": cites,
                            "why": f"{REFUSED_FRAGMENT}: turn {cut[0]} ({cut[1]})"})
            continue
        #: BRIEF 825: A FOLLOW-UP WHOSE ASK IS WHETHER IT HEARD HIM RIGHT IS
        #: REFUSED WHOLE: a repair of the live exchange, never carried past it.
        heard = hearing.refused_on(store, site=fragment.SITE_FOLLOWUP, text=[about, ask],
                                   refs=[int(r["id"]) for r in rows], now=now, writer=WRITER)
        if heard is not None:
            refused.append({"about": truncate(about, 120), "turns": cites,
                            "why": f"{REFUSED_HEARING} ({heard[0]})"})
            continue
        #: PLANNING'S RULING (a): A WEAK CITE IS REFUSED. A quoted turn must
        #: share a subject word with what the item is about (715's `content`:
        #: three letters or more, the frame's own words out, the transcript's
        #: variants read, so "dad" counts); a cite that shares none is dropped,
        #: and an item left with no cite is refused. BRIEF 766 (7): WHOLE
        #: words (`_whole`), never a five-letter skeleton ("interview" is not
        #: "interesting").
        topic = _whole(f"{about} {ask}")
        weak = [int(c) for c, r in zip(cites, rows, strict=True)
                if not (_whole(str(r.get("text") or "")) & topic)]
        if weak:
            keep = [(c, r) for c, r in zip(cites, rows, strict=True) if int(c) not in weak]
            if not keep:
                refused.append({"about": truncate(about, 120), "turns": cites,
                                "why": f"no cite shares a subject word with it: {weak}"})
                continue
            cites, rows = [c for c, _r in keep], [r for _c, r in keep]
        flag = str(raw.get("flag") or "")
        flag = flag if flag in FLAGS else ""
        #: PLANNING'S RULINGS (c) and (5): due only AFTER the date the thing
        #: falls on has passed (the call resolves it: "tomorrow" said on
        #: Monday is Tuesday), the next morning after it; with no date, the
        #: morning after the day he said it. Offered when he is next there.
        for_date = ""
        due = morning_after(day)
        try:
            named = str(raw.get("date") or raw.get("when") or "").strip()
            if named:
                d = _dt.date.fromisoformat(named[:10])
                for_date = d.isoformat()
                due = max(due, morning_after(d))
        except ValueError:
            for_date = ""
        rank = len(kept)
        matters = str(raw.get("matters") or "")
        kept.append({"id": _id(KIND_TALK, day, *sorted(int(c) for c in cites), about),
                     "kind": KIND_TALK, "about": truncate(about, 200),
                     "ask": truncate(undated(ask), 200), "cites": [int(c) for c in cites],
                     #: EVERY turn it rests on, quoted (planning's ruling (a)).
                     "said": [{"id": int(r["id"]), "at": epoch(r.get("ts")),
                               "text": truncate(" ".join(str(r.get("text") or "").split()),
                                                TURN_CHARS)} for r in rows],
                     "day": day, "for_date": for_date, "due_at": due, "flag": flag,
                     "matters": matters if matters in MATTERS else "",
                     "why": truncate(" ".join(str(raw.get("why") or "").split()), 200),
                     "rank": rank, "consequence": CONSEQUENCE[min(rank, len(CONSEQUENCE) - 1)],
                     "dropped_cites": weak,
                     "told_at": None})
    return kept, refused


def nightly(store: StoreLike, digest: Any, target_date: _dt.date, *,
            tz: str = DEFAULT_TZ) -> dict[str, Any]:
    """The faculty `followups`: one Tier A call over his turns of the day."""
    from .becoming import call_json, day_bounds, record_gap

    session = str(getattr(digest, "session_id", "") or "")
    if not session:
        from .interests import live_session

        session = live_session()
    since, until = day_bounds(target_date, tz=tz)
    turns = his_turns(store, since=since, until=until, session=session)
    day = target_date.isoformat()
    if not turns:
        return {"ok": True, "day": day, "turns": 0, "kept": 0, "refused": 0}
    state = load(store)
    held = [e for e in state["entries"] if not e.get("told_at")
            and e.get("flag") in (FLAG_CALENDAR, FLAG_PLAN)]
    payload, why = call_json(digest, messages(turns, day=day, tz=tz, held=held), SCHEMA,
                             schema_name="followups", deadline_s=MODEL_TIMEOUT_S,
                             consumer="followups.nightly", wait_held=True)
    if payload is None:
        record_gap(store, "followups", why)
        return {"ok": True, "day": day, "turns": len(turns), "skipped": why}
    kept, refused = accept(store, payload, session=session, now=until, day=day,
                           shown=[t["id"] for t in turns])
    state = load(store)
    added = sum(1 for e in kept if _add(state, e))
    #: PLANNING'S RULING (d): the call may clear a held one's flag.
    clear = {str(i) for i in payload.get("not_private") or ()}
    cleared = []
    for e in state["entries"]:
        if e.get("id") in clear and e.get("flag") in (FLAG_CALENDAR, FLAG_PLAN):
            e["flag"] = ""
            cleared.append(e["id"])
    state["nights"][day] = {"turns": len(turns), "kept": len(kept), "refused": refused,
                            "cleared": cleared}
    state["nights"] = dict(sorted(state["nights"].items())[-14:])
    save(store, state)
    return {"ok": True, "day": day, "turns": len(turns), "kept": len(kept),
            "added": added, "refused": len(refused)}


def register_faculties() -> None:
    """ORDER 75, after the night's note: one Tier A call, priority 2."""
    from .nightly import Faculty, register

    register(Faculty(name="followups", run=nightly, timeout_s=MODEL_TIMEOUT_S + 60.0,
                     deps=(), tier="a", priority=2, order=75))


# ------------------------------------------------------------------ the item


def harvest(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> dict[str, Any]:
    state = load(store)
    changed = False
    still = plans(store, tz=tz)
    for e in [*still, *events(store, now=now)]:
        changed = _add(state, e) or changed
    #: BRIEF 766 (8): A PLAN IS RE-CHECKED EACH HARVEST. One no longer open
    #: (he reported it done, it was dropped) or no longer on that day is
    #: closed, never asked about; an unread intents row closes nothing.
    if open_intents(store) is not None:
        live = {e["id"] for e in still}
        for e in state["entries"]:
            if e.get("kind") == KIND_PLAN and not e.get("told_at") \
                    and not e.get("closed_at") and e.get("id") not in live:
                e["closed_at"] = iso(now)
                changed = True
    if changed:
        save(store, state)
    return state


def offerable(entry: Mapping[str, Any], *, now: float,
              there_since: float | None = None) -> bool:
    """Due, untold, on its shelf, and (planning's ruling (c)) he has been
    there since it fell due: `there_since` is the newest instant he was seen
    arriving or present (`present_since`); None reads as never."""
    due = float(entry.get("due_at") or 0.0)
    if entry.get("told_at") or entry.get("closed_at") or not due <= now < due + SHELF_S:
        return False
    return there_since is not None and there_since >= due


def present_since(store: StoreLike, target: str | None, *, now: float) -> float | None:
    """The newest instant he was there by the existing rows: now while the
    scene holds him, else his newest `person.enter` (perception's arrival
    row). None when neither says so. Never raises."""
    if not target:
        return None
    try:
        scene = (store.get("state", "social.scene") or {}).get("json") or {}
        if any(isinstance(p, Mapping) and p.get("who") == target
               for p in scene.get("people") or ()):
            return float(now)
        rows = store.read_sql(  # type: ignore[attr-defined]
            "SELECT ts FROM ledger WHERE source = 'perception' AND "
            "json_extract(json, '$.event') = 'person.enter' AND "
            "json_extract(json, '$.key') = ? ORDER BY id DESC LIMIT 1", (target,))
        return epoch(dict(rows[0])["ts"]) if rows else None
    except Exception:  # noqa: BLE001 - unread presence is no presence
        return None


def by_key(store: StoreLike, key: str) -> dict[str, Any] | None:
    ident = str(key or "").removeprefix(KEY_PREFIX)
    if not ident or not str(key).startswith(KEY_PREFIX):
        return None
    return next((e for e in load(store)["entries"] if e.get("id") == ident), None)


#: PLANNING'S RULING (5): the words that place a day relative to when they
#: were written; the night's `ask` was written that night and is said days
#: later, so they are taken out of it (`undated`) and the day is said for it.
_RELATIVE_DAY_RE = re.compile(
    r"\s*,?\s*\b(?:earlier\s+)?(?:today|tonight|tomorrow|yesterday|"
    r"this\s+(?:morning|afternoon|evening)|last\s+night|earlier)\b", re.I)


def undated(ask: str) -> str:
    """The night's question with its relative day words taken out. Pure."""
    text = _RELATIVE_DAY_RE.sub("", str(ask or ""))
    return re.sub(r"\s+([?.!,])", r"\1", " ".join(text.split()))


def relative_day(day: Any, *, now: float, tz: str = DEFAULT_TZ) -> str:
    """PLANNING'S RULING (5): a date as it stands to `now`, computed in code:
    "today", "yesterday", the weekday within the last week, else the weekday
    and date. "" with no date. Pure."""
    try:
        d = day if isinstance(day, _dt.date) else _dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return ""
    today = _dt.datetime.fromtimestamp(float(now), ZoneInfo(tz)).date()
    gap = (today - d).days
    if gap == 0:
        return "today"
    if gap == 1:
        return "yesterday"
    if gap == -1:
        return "tomorrow"
    if 1 < gap < 7:
        return f"last {d:%A}"
    return f"{d:%A} {d.day} {d:%B}"


def note_of(entry: Mapping[str, Any], *, now: float | None = None) -> str:
    """What it knows first, the date it was for as it stands to now (ruling
    (5)), then the one question."""
    import time

    at = time.time() if now is None else float(now)
    about = str(entry.get("about") or "")
    if entry.get("kind") == KIND_EVENT:
        when = entry.get("time") or ("all day" if entry.get("all_day") else "")
        rel = relative_day(entry.get("day"), now=at)
        known = (f"His calendar had {about} {rel}{f', {when}' if when else ''} "
                 f"({entry.get('day')}).")
        ask = f"How did {about} go?"
    elif entry.get("kind") == KIND_PLAN:
        rel = relative_day(entry.get("day"), now=at)
        known = f"He told me he would {about}; that was for {rel} ({entry.get('day')})."
        ask = "How did it go?"
    else:
        for_date = str(entry.get("for_date") or "")
        rel = relative_day(for_date, now=at) if for_date else ""
        said = entry.get("said") if isinstance(entry.get("said"), list) else []
        said_at = next((q.get("at") for q in said if isinstance(q, Mapping) and q.get("at")),
                       None)
        when_said = ""
        if said_at:
            said_day = _dt.datetime.fromtimestamp(float(said_at), ZoneInfo(DEFAULT_TZ)).date()
            when_said = f" {relative_day(said_day, now=at)} ({said_day.isoformat()})"
        known = f"He told me{when_said} about {undated(about)}" + (
            f"; that was for {rel} ({for_date})." if rel else ".")
        ask = str(entry.get("ask") or "How did it go?")
    return truncate(f"{known} {ask}", NOTE_CHARS)


def note(store: StoreLike, key: str, *, now: float | None = None) -> str:
    entry = by_key(store, key)
    return note_of(entry, now=now) if entry else ""


def grounds(store: StoreLike, key: str) -> list[Any]:
    """His turns it cites (told), or his calendar's row (read)."""
    from .telling import FOUND, THOUGHT, TOLD, Ground

    entry = by_key(store, key)
    if not entry:
        return []
    if entry.get("kind") == KIND_EVENT:
        when = entry.get("time") or ("all day" if entry.get("all_day") else "")
        return [Ground(standing=FOUND, text=f"{entry.get('about')}, {entry.get('day')}"
                       f"{f' {when}' if when else ''}", at=epoch(entry.get("start")),
                       source="his calendar")]
    said = entry.get("said")
    if isinstance(said, list):
        #: Every turn of his it rests on, quoted (planning's ruling (a)), and
        #: its why-it-matters line, its own judgement (ruling (6): a question
        #: may use only words these hold).
        out = [Ground(standing=TOLD, text=str(q.get("text") or ""), at=q.get("at"),
                      ref=f"turn:{q.get('id')}") for q in said
               if isinstance(q, Mapping) and str(q.get("text") or "").strip()]
        why = str(entry.get("why") or "").strip()
        if why:
            out.append(Ground(standing=THOUGHT, text=f"why it matters to him: {why}"))
        return out
    if str(said or "").strip():
        return [Ground(standing=TOLD, text=str(said).strip(), at=entry.get("said_at"),
                       ref=f"turn:{(entry.get('cites') or [''])[0]}")]
    return []


def told(store: StoreLike, key: str, *, now: float) -> bool:
    state = load(store)
    ident = str(key or "").removeprefix(KEY_PREFIX)
    hit = False
    for e in state["entries"]:
        if e.get("id") == ident and not e.get("told_at"):
            e["told_at"] = round(float(now), 3)
            hit = True
    return hit and save(store, state)


def item_for(entry: Mapping[str, Any], ctx: reach.Context, *, now: float,
             target: str | None = None) -> agenda.Item:
    note_text = note_of(entry)
    about = str(entry.get("about") or "")
    x = max(reach.his_of(ctx, about), reach.FOLLOWUP_X)
    v, terms = reach.value(ORIGIN, x=x, age_s=now - float(entry.get("due_at") or now),
                           ctx=ctx, note=note_text,
                           grounded="found" if entry.get("kind") == KIND_EVENT else "told",
                           link_texts=(about,))
    flag = str(entry.get("flag") or "")
    consequence = float(entry.get("consequence") or 1.0)
    matters = str(entry.get("matters") or "")
    return agenda.Item(
        subject=f"{entry['id']} {about}", origin=ORIGIN, target=target,
        best_moment=agenda.MOMENT_ANY, value_asked=max(round(v * consequence, 4), 0.01),
        shelf_life_s=max(60.0, float(entry.get("due_at") or now) + SHELF_S - now),
        why=truncate(f"a follow-up on {entry.get('kind')}"
                     f"{f' ({flag})' if flag else ''}"
                     f"{', ' + matters if matters else ''}; "
                     f"{reach.terms_words(terms)} x consequence {consequence:g}", 240),
        store_key=f"{KEY_PREFIX}{entry['id']}", private=flag)


def agenda_items(store: StoreLike, *, now: float, tz: str = DEFAULT_TZ) -> list[agenda.Item]:
    """The agenda writer: his plans and ended events taken in, then one item
    per untold entry that is due."""
    from . import people
    from .pursuit import HIM

    state = harvest(store, now=now, tz=tz)
    target, _why = people.roster_key_for(store, HIM)
    there = present_since(store, target, now=now)
    live = [e for e in state["entries"] if offerable(e, now=now, there_since=there)]
    if not live:
        return []
    ctx = reach.context(store, now=now)
    out = []
    for e in live:
        try:
            out.append(item_for(e, ctx, now=now, target=target))
        except Exception:  # noqa: BLE001
            log.warning("followups: entry %s made no item", e.get("id"), exc_info=True)
    return out


__all__ = ["FLAGS", "KEY_PREFIX", "ORIGIN", "PRIVATE_W", "SCHEMA", "STATE", "accept",
           "agenda_items", "by_key", "event_end", "events", "grounds", "harvest",
           "is_his_turn", "item_for", "messages", "nightly", "note", "note_of", "plan_day",
           "plans", "register_faculties", "told"]


def add_talk_candidate(store: StoreLike, *, about: str, cite: Mapping[str, Any],
                       now: float, tz: str = DEFAULT_TZ) -> dict[str, Any] | None:
    """BRIEF 755 (c): an `owed_by_him` item of the follower's note at the
    talk's end, a follow-up candidate (`KIND_TALK`) citing his turn: due the
    morning after the day he said it, offered when he is next there. None when
    it is there already or the cite is not his words. Never raises."""
    from .common import is_his_words

    try:
        if not is_his_words(cite) or not str(about or "").strip():
            return None
        at = epoch(cite.get("ts")) or float(now)
        day = _dt.datetime.fromtimestamp(at, ZoneInfo(tz)).date().isoformat()
        text = " ".join(str(cite.get("text") or "").split())
        entry = {"id": _id(KIND_TALK, day, int(cite["id"]), about), "kind": KIND_TALK,
                 "about": truncate(str(about), 200), "ask": "", "cites": [int(cite["id"])],
                 "said": [{"id": int(cite["id"]), "at": at, "text": truncate(text, TURN_CHARS)}],
                 "day": day, "for_date": "", "due_at": morning_after(day, tz=tz), "flag": "",
                 "matters": "", "why": "he said he would come back to it (the talk's note)",
                 "rank": 0, "consequence": CONSEQUENCE[0], "dropped_cites": [],
                 "origin": "thread_note", "told_at": None}
        state = load(store)
        if not _add(state, entry):
            return None
        return entry if save(store, state) else None
    except Exception:  # noqa: BLE001 - a hand-off never costs the talk's end
        log.warning("followups: the talk's candidate was not added", exc_info=True)
        return None
