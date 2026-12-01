"""BRIEF 711: is it worth asking him -- a curiosity's kind, shelf life and worth.

Ryan, 2026-11-30: "The robot sometimes decides very mundane things are
interesting ... Could there be a judgement system as to if something is
actually worth pursuing as a curiosity?" THE PRINCIPLE (decision 256 stands):
this decides what is worth ASKING HIM, never what the robot may wonder. Every
wonder is still minted and kept; nothing here deletes, vetoes or caps.

PART 1 (`docs/results/711-worth-asking.md`, 41 unprompted questions over 14
days, scored blind) found that the four-question rubric's total did not
separate his responses (Spearman 0.20, n 41). What did carry signal, and so
what is built (planning's ruling of 2026-11-30):

* KIND, a field on the curiosity, by part 1's rule written first (`kind_of`):
  a passing moment, a thing, a person, a plan or event, his work or pastime,
  its own state. Passing moments were answered 6 of 13, the rest 21 of 28.
* SHELF LIFE: a passing moment is discounted (`PASSING_DISCOUNT`, part 1's
  6/13 over 21/28) and fades with a half-life of `PASSING_HALF_LIFE_S` (12 h,
  WEAK evidence: n 1 to 5 a cell), and is let go at `PASSING_LET_GO_S` (a
  day): not due, still a row, still a thought. Every other kind keeps the
  cooling it has today (factor 1.0).
* JOINS: the one Tier B question ("does it join something it already
  holds"), asked once when a curiosity first stands on the agenda (`brain/
  mind_loop/ask_worth.py`), scales the value within `JOINS_RANGE`; never a
  veto (the floor is above zero).
* STANDING: his responses move the kind's standing worth by the welcome
  arithmetic (`receptivity`: a Beta(4, 4) prior, an answer a win, a brush-off
  a loss, silence neutral and changing nothing), as `0.5 + mean`.
* THE MISPERCEPTION CHECK (`eyes_only`): a question resting on something only
  its eyes reported, unconfirmed, is worded as a check of what it saw
  (`check_words`); one 668 grounds on a thing of the room waits for 668's
  look as before.

NO FOUR-QUESTION SCALE is built: part 1 did not support it.

COMPOSITION WITH 698b: this product multiplies the item's value at the
agenda's one crossing (`agenda.to_candidate`'s `worth_mult`, beside the
cooling and the motive gain); 698b's affect product then multiplies that same
value at the gate's price (`moment.Gate.price`). Both reach the one number the
gate bids on, in that order, and neither reads the other.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .common import append_ledger, as_float, cas_row, epoch, read_state

log = logging.getLogger(__name__)

WRITER = "mind.ask_worth"
#: The one state row: each kind's standing for him, and each record's joins.
STATE = "mind.ask_worth"
KINDS_KEY = "kinds"
JOINS_KEY = "joins"
LEDGER_SOURCE = "social"
EVENT_LEARNED = "ask_worth.learned"
EVENT_JOINED = "ask_worth.joined"

# ------------------------------------------------------------------ the kinds

PASSING = "a passing moment"
THING = "a thing"
PERSON = "a person"
EVENT = "a plan or event"
WORK = "his work or pastime"
OWN = "its own state"
KINDS: tuple[str, ...] = (OWN, PASSING, PERSON, EVENT, WORK, THING)
#: A lasting kind keeps today's cooling; only a passing moment fades.
LASTING: frozenset[str] = frozenset({THING, PERSON, EVENT, WORK, OWN})

#: Part 1's rule (`bench/711/kind_rule.py.txt`), verbatim in its keywords and
#: order. The first that fits wins.
_OWN = (r"(overheat|my head|my own|my memory|my notes|names you'?ve called me|calling me|"
        r"called me|narrat|talking at me|i'?m the only one|written down about|filed about|"
        r"\bam i\b|supposed to ask|before i confidently)")
_MOMENT = (r"(rubbing|you'?re holding|you'?ve been holding|holding that|turned toward|"
           r"turned his head|turning|glanc|stood up|stretch|quiet in there|red marks|"
           r"keep watching|keep trying to look|keep glancing|look(ing)? at|reaching|laugh|"
           r"sigh|come and go|rough one|(a|the|that|this) sound\b|footsteps|noise|"
           r"you'?re sitting|you sat|"
           r"slouch|lean(ing|ed) back|posture)")
_PERSON = (r"(allison|alec\b|alex\b|sarah|\bdad\b|\bmom\b|mother|father|partner|girlfriend|"
           r"friend|anyone else|who'?s\b|who is|whose|you two)")
_EVENT = (r"(tomorrow|tonight|weekend|trip|\bplan|appointment|o'?clock|wake|briefing|news|"
          r"launch|update land|workshop|finish the game|birthday|dinner|party|morning again)")
_WORK = (r"(work|sprint|meeting|project|code|coding|\bgta\b|game|spire|boss|magic|\bcard\b|"
         r"\bmtg\b|vinyl|record|music|listening|paint|puzzle|story|stories|book|reading|"
         r"controller|sing|song|guitar|draw|coastal animal|opinion)")
#: The record origins that ARE a passing moment (seen_activity's ledger).
MOMENT_ORIGINS: frozenset[str] = frozenset({"activity"})


def strip_tags(text: Any) -> str:
    t = re.sub(r"\[[A-Z]+:[^\]]*\]", " ", str(text or ""))
    t = re.sub(r"^\s*SAY:\s*", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def kind_of(text: Any, record_origin: str = "", agenda_origin: str = "") -> str:
    """Part 1's kind rule. PURE: fields first (a seen_activity record, a
    scene notice), then keywords on the words, in `KINDS`' order."""
    w = strip_tags(text).lower()
    if re.search(_OWN, w):
        return OWN
    if record_origin in MOMENT_ORIGINS or agenda_origin == "notice" or re.search(_MOMENT, w):
        return PASSING
    if re.search(_PERSON, w):
        return PERSON
    if re.search(_EVENT, w):
        return EVENT
    if re.search(_WORK, w):
        return WORK
    return THING


# -------------------------------------------------------------- the shelf life

#: Part 1: passing moments answered 6 of 13 against 21 of 28 for every other
#: kind; 0.46 / 0.75 = 0.615, rounded.
PASSING_DISCOUNT = 0.6
#: WEAK EVIDENCE (part 1: no decline inside two days, n 1 to 5 a cell, and 0
#: of 2 past two days; planning's ruling "let go at about a day").
PASSING_HALF_LIFE_S = 12 * 3600.0
PASSING_LET_GO_S = 24 * 3600.0
DUE_FADED = "faded: a passing moment past a day"


def shelf_factor(kind: str, age_s: float | None) -> float:
    """A passing moment's value now: the discount times its half-life decay,
    0.0 once let go; every lasting kind 1.0. PURE."""
    if kind != PASSING:
        return 1.0
    age = max(0.0, float(age_s or 0.0))
    if age >= PASSING_LET_GO_S:
        return 0.0
    return PASSING_DISCOUNT * 0.5 ** (age / PASSING_HALF_LIFE_S)


# ------------------------------------------------------------------ the joins

#: The one Tier B question's score, 0 to 2, as a factor; unscored is 1.0.
#: The floor is ABOVE ZERO: a low score is never a veto.
JOINS_RANGE: tuple[float, float] = (0.8, 1.2)


def joins_factor(score: Any) -> float:
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return 1.0
    s = max(0.0, min(2.0, float(score)))
    lo, hi = JOINS_RANGE
    return lo + (hi - lo) * s / 2.0


# ---------------------------------------------------------------- the standing

#: The welcome arithmetic's prior (`receptivity.PRIOR_ALPHA`/`PRIOR_BETA`).
#: Read from there, not restated.
def _prior() -> tuple[float, float]:
    from . import receptivity

    return receptivity.PRIOR_ALPHA, receptivity.PRIOR_BETA


def standing(state: Mapping[str, Any] | None, kind: str) -> dict[str, Any]:
    """This kind's standing for him: the posterior mean on the welcome prior
    (no person threshold: a kind's evidence is his alone), its counts, and
    the factor `0.5 + mean` (1.0 on the prior, within (0.5, 1.5)). PURE."""
    a0, b0 = _prior()
    cell = ((state or {}).get(KINDS_KEY) or {}).get(kind) or {}
    wins, losses = as_float(cell.get("wins")), as_float(cell.get("losses"))
    mean = (a0 + wins) / (a0 + b0 + wins + losses)
    return {"kind": kind, "wins": round(wins, 4), "losses": round(losses, 4),
            "rows": int(as_float(cell.get("rows"))), "mean": round(mean, 4),
            "factor": round(0.5 + mean, 4)}


def verdict_of(settled: Mapping[str, Any]) -> str:
    """A settled raise as the welcome arithmetic's verdict: an answer is
    positive, a brush-off (654's `declined`) negative, silence neutral.

    BRIEF 716 (b): his challenge of the line ("When did you ask that?",
    "nothing in the log", "you already said that") is a brush-off by the one
    rule (`cooling.reading`, which sets `declined`), never a win; a
    confession he heard (`told`) is neither: he was told, not asked."""
    from . import cooling, receptivity

    if settled.get("declined"):
        return receptivity.NEGATIVE
    if settled.get("told"):
        return receptivity.NEUTRAL
    if settled.get("event") == cooling.EVENT_ANSWERED:
        return receptivity.POSITIVE
    return receptivity.NEUTRAL


def record_key_of(settled: Mapping[str, Any]) -> str:
    asked = settled.get("asked")
    key = str((asked or {}).get("curiosity") or "") if isinstance(asked, Mapping) else ""
    if not key:
        family = str(settled.get("family") or "")
        key = family if family.startswith("curiosity.") else ""
    return key


def learn(store: Any, settled: Sequence[Mapping[str, Any]], *, now: float) -> int:
    """HIS RESPONSES MOVE THE KIND'S STANDING. Each settled raise that stood
    on a curiosity with a kind: its verdict into that kind's counts
    (`receptivity.update`; neutral changes nothing), one ledger row each.
    Returns how many moved. Never raises."""
    from . import receptivity

    moved: list[tuple[str, str]] = []
    for check in settled:
        try:
            key = record_key_of(check)
            if not key:
                continue
            record = _record(store, key)
            if record is None:
                continue
            kind = str(record.get(KIND_FIELD) or "")
            if kind not in KINDS:
                #: not stamped yet (the collect stamps it after this): the rule
                kind = kind_of(record.get("question"), str(record.get("origin") or ""))
            verdict = verdict_of(check)
            if verdict == receptivity.NEUTRAL:
                continue
            moved.append((kind, verdict))
        except Exception:  # noqa: BLE001 - one reading never costs the collect
            log.warning("ask worth: a settled raise was not read", exc_info=True)
    if not moved:
        return 0

    def change(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        kinds = {k: dict(v) for k, v in (out.get(KINDS_KEY) or {}).items()}
        for kind, verdict in moved:
            kinds[kind] = receptivity.update(dict(kinds.get(kind) or {}), verdict=verdict)
        out[KINDS_KEY] = kinds
        return out

    row = cas_row(store, STATE, change, writer=WRITER)
    for kind, verdict in moved:
        got = standing(row, kind)
        try:
            append_ledger(store, LEDGER_SOURCE, {
                "event": EVENT_LEARNED, "kind": kind, "verdict": verdict,
                "mean": got["mean"], "factor": got["factor"], "at": round(float(now), 3)},
                writer=WRITER)
        except Exception:  # noqa: BLE001
            log.warning("ask worth: the learned row was not written", exc_info=True)
    return len(moved)


# --------------------------------------------------------- the misperception

#: Words that say the question rests on what the camera showed.
_SEEN = (r"(on (your|the) desk|in (view|frame)|out of frame|camera|holding|glanc|watching|"
         r"keep (seeing|looking)|looked like|i saw|i've seen|i see|seen\b|turned (his|your) head|"
         r"toward the window|\b(red|green|blue|black|silver|white|yellow|orange|purple)\b|"
         r"over there|on (your|his) (left|right)|on the shelf|come and go|in the room)")
#: Words that say his own words are its ground.
_HIS = (r"(he said|he mentioned|you said|you mentioned|you asked|he asked|he told|you told|"
        r"his words|he called|you called|he named|you named|he read|you read)")
#: Record origins whose ground is never the camera alone.
NOT_SEEN_ORIGINS: frozenset[str] = frozenset({"page", "people"})


def eyes_only(record: Mapping[str, Any] | None, text: str = "") -> bool:
    """Does this question rest only on what its eyes reported, unconfirmed?
    A seen_activity or detector record, or words of seeing with no word of
    his; never one he answered, one citing his turn, or a page's. PURE."""
    rec = record if isinstance(record, Mapping) else {}
    if rec.get("resolved_source") or rec.get("answer"):
        return False
    if str(rec.get("origin") or "") in NOT_SEEN_ORIGINS:
        return False
    cites = rec.get("cites")
    if isinstance(cites, list) and any(isinstance(c, Mapping) and c.get("table") == "turns"
                                       for c in cites):
        return False
    words = strip_tags(text or rec.get("question") or "").lower()
    if re.search(_HIS, words):
        return False
    if str(rec.get("origin") or "") in MOMENT_ORIGINS or rec.get("kind") == "view.object":
        return True
    return bool(re.search(_SEEN, words))


def check_words(note: str) -> str:
    """The raise's words for an eyes-only question: a check of what it saw,
    its own reading and never a fact about his room."""
    return ("This rests only on what your camera seemed to show, and nothing has "
            "confirmed it. Ask it as a check of what you saw: say plainly what you "
            "think you saw, as your own reading, and ask him whether that is right; "
            f"never state it as a fact about his room. What you wondered: {note}")


# ---------------------------------------------------------------- the record

KIND_FIELD = "ask_kind"
MOMENT_FIELD = "ask_moment_ts"
EYES_FIELD = "ask_eyes_only"
JOINS_FIELD = "ask_joins"
#: What `agenda.add`'s upsert carries over from the row it replaces.
ITEM_FIELDS = (KIND_FIELD, MOMENT_FIELD, EYES_FIELD)


def _record(store: Any, key: str) -> dict[str, Any] | None:
    from . import sighting

    return sighting._record(store, key)


def moment_of(record: Mapping[str, Any] | None) -> float | None:
    rec = record if isinstance(record, Mapping) else {}
    return epoch(rec.get("first_seen") or rec.get("created_at"))


def stamp(store: Any, state: dict[str, Any]) -> int:
    """FIRST TOUCH (`agenda.load`, beside 668's ground): every item row not
    stamped yet gets its record's kind, moment and eyes-only reading. READS
    the record and never writes it: `load` runs inside the moment's tick,
    whose read-ahead a record write would spoil (557c); the record gets its
    kind at the collect (`stamp_records`). An item with no curiosity record is
    stamped `""` and is never read for it again. Returns how many it stamped."""
    from . import sighting

    rows = [dict(r) for r in (state.get("items") or ()) if isinstance(r, Mapping)]
    stamped = 0
    for row in rows:
        if KIND_FIELD in row:
            continue
        key = sighting.source_key(row)
        record = _record(store, key) if key else None
        if record is None:
            row[KIND_FIELD] = ""
            stamped += 1
            continue
        kind = str(record.get(KIND_FIELD) or "")
        if kind not in KINDS:
            kind = kind_of(record.get("question") or row.get("subject"),
                           str(record.get("origin") or ""), str(row.get("origin") or ""))
        row[KIND_FIELD] = kind
        row[MOMENT_FIELD] = moment_of(record) or as_float(row.get("created_ts")) or None
        row[EYES_FIELD] = eyes_only(record)
        stamped += 1
    if stamped:
        state["items"] = rows
    return stamped


def stamp_records(store: Any, state: Mapping[str, Any]) -> int:
    """A CURIOSITY CARRIES ITS KIND: each record an item stands on gets the
    item's kind, once (`agenda.collect`, the ten-minute job, never the tick).
    Returns how many records it wrote. Never raises."""
    from . import sighting

    wrote = 0
    for row in state.get("items") or ():
        if not isinstance(row, Mapping):
            continue
        kind = str(row.get(KIND_FIELD) or "")
        key = sighting.source_key(row)
        if kind in KINDS and key:
            wrote += _stamp_record(store, key, kind)
    return wrote


def _stamp_record(store: Any, key: str, kind: str) -> int:
    def change(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if row is None or row.get(KIND_FIELD) in KINDS:
            return None
        return {**row, KIND_FIELD: kind}

    try:
        return int(cas_row(store, key, change, writer=WRITER) is not None)
    except Exception:  # noqa: BLE001 - a kind unstamped is stamped at the next collect
        log.warning("ask worth: the kind of %s was not stamped", key, exc_info=True)
        return 0


def faded(row: Mapping[str, Any], *, now: float) -> bool:
    """A passing moment past `PASSING_LET_GO_S`: not due. PURE."""
    if str(row.get(KIND_FIELD) or "") != PASSING:
        return False
    at = as_float(row.get(MOMENT_FIELD))
    return bool(at) and float(now) - at >= PASSING_LET_GO_S


def factor(row: Mapping[str, Any], state: Mapping[str, Any] | None, *,
           now: float) -> dict[str, Any] | None:
    """The worth of this agenda row now: `{kind, age_s, shelf, joins, joins_why,
    standing, product}`, or None for an item with no kind (no curiosity
    record: nothing scales it). PURE over the row and the state row."""
    from . import sighting

    kind = str(row.get(KIND_FIELD) or "")
    if kind not in KINDS:
        return None
    at = as_float(row.get(MOMENT_FIELD))
    age = max(0.0, float(now) - at) if at else None
    joined = ((state or {}).get(JOINS_KEY) or {}).get(sighting.source_key(row)) or {}
    score = joined.get("score") if isinstance(joined, Mapping) else None
    shelf = shelf_factor(kind, age)
    joins = joins_factor(score)
    stand = standing(state, kind)
    return {"kind": kind, "age_s": None if age is None else round(age, 1),
            "shelf": round(shelf, 4), "joins": round(joins, 4),
            "joins_score": score, "joins_why": joined.get("why") if joined else None,
            "standing": stand["factor"], "standing_mean": stand["mean"],
            "eyes_only": bool(row.get(EYES_FIELD)),
            "product": round(shelf * joins * stand["factor"], 6)}


def read(store: Any) -> dict[str, Any]:
    """The state row, or {}. Never raises."""
    try:
        return dict(read_state(store, STATE) or {})
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the state row could not be read", exc_info=True)
        return {}


def note_joins(store: Any, key: str, score: int, why: str, *, now: float) -> bool:
    """The one Tier B question's answer, kept on the curiosity's own row and
    in the state row the gate reads once a tick."""
    entry = {"score": int(score), "why": str(why or "")[:240], "at": round(float(now), 3)}

    def on_record(row: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if row is None else {**row, JOINS_FIELD: entry}

    def on_state(row: dict[str, Any] | None) -> dict[str, Any]:
        out = dict(row or {})
        out[JOINS_KEY] = {**dict(out.get(JOINS_KEY) or {}), key: entry}
        return out

    cas_row(store, key, on_record, writer=WRITER)
    ok = cas_row(store, STATE, on_state, writer=WRITER) is not None
    try:
        append_ledger(store, LEDGER_SOURCE, {"event": EVENT_JOINED, "score": int(score),
                                             "at": round(float(now), 3)}, writer=WRITER)
    except Exception:  # noqa: BLE001
        log.warning("ask worth: the joined row was not written", exc_info=True)
    return ok


def unjoined(store: Any, state: Mapping[str, Any] | None = None) -> list[tuple[str, str]]:
    """`(record key, question)` for each curiosity standing on the agenda (a
    kind stamped, not a raw item) whose joins is not yet asked: the moment it
    FIRST becomes a candidate to raise, never when minted."""
    from . import agenda, sighting

    done = set(((state if state is not None else read(store)).get(JOINS_KEY) or {}).keys())
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for row in agenda.load(store).get("items") or ():
        if not isinstance(row, Mapping) or agenda.is_raw(row):
            continue
        if str(row.get(KIND_FIELD) or "") not in KINDS:
            continue
        key = sighting.source_key(row)
        if not key or key in done or key in seen:
            continue
        record = _record(store, key)
        if record is None:
            continue
        seen.add(key)
        out.append((key, strip_tags(record.get("question") or row.get("subject"))))
    return out


__all__ = [
    "DUE_FADED", "EVENT", "EVENT_JOINED", "EVENT_LEARNED", "EYES_FIELD", "ITEM_FIELDS",
    "JOINS_FIELD", "JOINS_KEY", "JOINS_RANGE", "KINDS", "KINDS_KEY", "KIND_FIELD",
    "LASTING", "MOMENT_FIELD", "OWN", "PASSING", "PASSING_DISCOUNT", "PASSING_HALF_LIFE_S",
    "PASSING_LET_GO_S", "PERSON", "STATE", "THING", "WORK", "check_words", "eyes_only",
    "factor", "faded", "joins_factor", "kind_of", "learn", "moment_of", "note_joins", "read",
    "shelf_factor", "stamp", "stamp_records", "standing", "strip_tags", "unjoined", "verdict_of",
]
