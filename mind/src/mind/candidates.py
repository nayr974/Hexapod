"""TASK 136, plan D1: a candidate the robot could raise, and the pressure behind it.

WHAT A CANDIDATE IS. One thing a faculty would like to do, with everything the
moment's gate needs to decide whether to do it now: who it is about, what it is
worth, the rung it asks for (named `lowest_rung`, and see that field: the gate performs
exactly it), how long it stays worth doing, and
whether it is an obligation. Nothing else -- in particular **no words**: a
candidate is not a sentence, and at rungs 0 to 3 nothing is ever said.

WHY A WRAPPER AND NOT A DICT. Two faculties produce these (`curiosity` and
`rhythm` today, more later) and one gate consumes them; a dict would let each
side spell the fields its own way, which is the fault this repo has paid for in
eleven invented keys. The dataclass is the contract, and `as_row` is the one
place it becomes a row.

THE PRESSURE IS ROUTE'S, NOT A SECOND IMPLEMENTATION. `route.decay_pressure` and
`route.add_pressure` already carry rule 126/127's 300 s half-life, the 0.05 floor
and the 20.0 cap, and this module imports them rather than restating the numbers:
two spellings of a decay is how the two halves drift apart, and the live loop
already uses route's.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from .route import (
    PRESSURE_CAP,
    PRESSURE_FLOOR,
    PRESSURE_HALFLIFE_S,
    add_pressure,
    decay_pressure,
)

#: The lowest rung a candidate can ask for. **`RUNG_MAX_BUILT` WAS HERE AND IS GONE**
#: (ruled 2026-10-03): it read 3 while `rows.BUILT_RUNGS` had been `(0, 1, 2, 3, 4, 5)`
#: since 138 E3 built the two speech rungs, and its comment described a `rung_not_built`
#: refusal of 4 and 5 that the widening removed -- `perform.py:74` routes both to the words
#: job now. It survived because nothing in `brain/` imports it: the widening had no reason
#: to come here. Its ONLY use was `curiosity.py`'s `min(2, RUNG_MAX_BUILT)`, a no-op at any
#: value >= 2, so it was dead as well as false, and it was in `__all__`, so a new producer
#: could have imported it and been wrong by two rungs about what it may ask for.
#:
#: **THE BUILT SET LIVES IN ONE PLACE, `rows.BUILT_RUNGS`, AND `mind` DOES NOT KEEP A
#: COPY.** If the mind ever needs it, it is handed it as a parameter from the brain -- the
#: rule the two `row_keys` modules exist to warn about, which are held equal only by a test.
RUNG_MIN = 0

#: How long a candidate stays worth doing if nothing acts on it. The plan's own
#: default for the held queue is 900 s; a candidate may ask for less (a greeting
#: is stale in a minute) and never for more, because the queue's TTL is the
#: ceiling and a candidate that outlived the queue would be unreachable anyway.
SHELF_LIFE_S = 900.0

#: The queue's shape, from plan D1: flushed at the next opening with the gates
#: RE-CHECKED -- a held candidate is a thing that was worth doing then, and the
#: gate it passed may not pass now. BRIEF 590: no count cuts it (it was five,
#: the oldest dropped: decisions 83 and 187). A held want leaves by its own
#: rule -- its shelf runs out (`QUEUE_TTL_S` at most) or a flush takes it --
#: and the same want held again replaces its older entry (`hold`).
QUEUE_TTL_S = 900.0

# ----------------------------------------------------------- the pressure, 139.2
#
# TASK 139.2. D1 built the pressure above and the gate was passed the LITERAL 0.0
# (`moment.py:1234`), so design 3.4's "pressure integrates: wants below threshold
# accumulate rather than vanish" reached no decision on any box, and three of six
# agenda origins could never clear rung 4 at any gain (results 139 s7c). These
# three names are what the gate needs to integrate it; the decay, the floor and
# the cap are route's, imported above and not restated.

#: **THE RATE, PRE-REGISTERED IN RESULTS 139 s7d BEFORE THIS CODE EXISTED.** Cost
#: units per second of BEING REFUSED ON COST -- not per tick, because
#: `MomentTask.run` is event-driven off `register`'s store hook and a per-tick
#: increment would make every time-to-clear a function of how busy the room is.
#:
#: 0.02 (1.2 a minute) was chosen for one sentence: with route's 300 s half-life
#: the time constant is `300 / ln 2 = 432.8 s`, so `p(300 s) = 4.33`, which is
#: exactly reverie's shortfall at gain 0 -- **a want refused for about five minutes
#: is expressed even at the bottom of design section 7's agenda band.** Two
#: consequences made it this number rather than a larger one: the 20.0 cap is never
#: reached, so pressure is a clock and not a ratchet; and the steady state below
#: sits under every damper the social gate applies, so pressure can never buy an
#: act a damper has refused.
PRESSURE_RATE_PER_S = 0.02

#: `rate x tau`, the value pressure approaches and NEVER REACHES. It is a load-
#: bearing number rather than a derived curiosity: results 139 s7d's clause 3 and
#: its test compare every damper's magnitude against it, so a damper under it is one
#: pressure could outlast and needs a named hard gate behind it.
PRESSURE_STEADY_STATE = PRESSURE_RATE_PER_S * PRESSURE_HALFLIFE_S / math.log(2.0)

#: **THE MOST ONE REFUSAL CAN ADD**, as seconds of accrual. A want that was offered,
#: went away for an hour and came back would otherwise add 72 units in one step (an
#: hour x the rate) and clear everything at once: the DECAY handles the absence, and
#: this makes sure the ADD cannot be credited for time nobody was asking. One
#: minute, which is the rung refractory and so about one offering's worth.
PRESSURE_GAP_CAP_S = 60.0

#: **A WANT'S PRESSURE IS FORGOTTEN BY AGE, NEVER BY A COUNT** (task 139.2b, ruled
#: 2026-10-03). 139.2 capped this dict at 32 keys and dropped the SMALLEST, and on
#: gx10-1's store -- **207 open curiosities** -- that left about 85 % of the robot's wants
#: structurally unreachable: each added ~0.2 an offering, was trimmed back to nothing,
#: re-added, and tied at the bottom for ever, while the 32 slots went to whoever was
#: already highest. An unreachable want and a slow one write identical rows, so after an
#: arming nobody would have seen it. The policy was defensible and nobody chose it; it fell
#: out of a memory bound.
#:
#: So the bound is the SAME AGE the stamps use: a want unoffered for eight half-lives is
#: forgotten and every want in a rotation of any size climbs. The 0.05 floor already drops
#: a decayed value at about 2,220 s, so the two agree rather than fight -- the age bound is
#: what makes the rule explicit and checkable.
#:
PRESSURE_STAMP_TTL_S = 8.0 * PRESSURE_HALFLIFE_S

#: **A SAFETY CEILING FAR ABOVE ANY ROTATION, AND NEVER SILENT.** 1,024 against a realistic
#: pool of a few hundred: it exists so a defect that mints keys without bound cannot ride
#: the moment row into the store, not to shape behaviour. Reaching it is REPORTED -- a
#: WARNING and a ledger row carrying the dict's size and its oldest age -- because the
#: 32-cap's whole fault was being silent. Sizes: a 207-want rotation makes the row's
#: `pressure` about 9 KB, this ceiling about 46 KB.
PRESSURE_KEYS_CEILING = 1024


def pressure_key(candidate: Any) -> str:
    """`source:target-or-dash:why`, the identity pressure accumulates against.

    THE AGENDA'S OWN GRAMMAR (`agenda.Item.ident`), for its reason: `origin:subject`
    alone lost one of two people's greetings, so a want is identified by who it is
    about as well as by what it is. `-` stands for an untargeted want, which is a
    different want from the same subject aimed at somebody.

    `why` is already a SLUG on every producer (curiosity's store key, rhythm's kind,
    the agenda's why-or-origin), so no words reach this key and none reach the row it
    is written into.
    """
    source = str(getattr(candidate, "source", "") or "")
    target = getattr(candidate, "target", None)
    why = str(getattr(candidate, "why", "") or "")
    return f"{source}:{target if isinstance(target, str) and target else '-'}:{why}"


def press(pressure: dict[str, float], key: str, *, gap_s: float) -> dict[str, float]:
    """Integrate one refusal: `+= rate x min(gap, cap)`, through route's own add.

    The ADD is route's `add_pressure` (which carries the 20.0 cap) rather than a
    `+=` here, because two spellings of an accumulation is how the live loop and
    this module come to disagree about the same quantity -- the reason this module
    imports the decay rather than restating the half-life.
    """
    add_pressure(pressure, key, PRESSURE_RATE_PER_S * max(0.0, min(float(gap_s),
                                                                  PRESSURE_GAP_CAP_S)))
    return pressure


def prune_pressure(pressure: dict[str, float], stamps: Mapping[str, float], *,
                   now: float) -> dict[str, Any]:
    """Forget what is too OLD to matter, and REPORT the ceiling rather than hide it.

    Returns a reading -- `{stale, size, oldest_age_s, over_ceiling, dropped_oldest}` -- and
    writes no log and no row itself, so a test can drive it without a store and the caller
    decides what a ceiling is worth saying.

    THE ORDER MATTERS. Stale keys go first and the ceiling is tested on what is LEFT, so a
    rotation that has merely grown is pruned by age and never reaches the ceiling; the
    ceiling then only fires on keys that are all FRESH, which is the only shape that means
    something is minting them.
    """
    stale_before = float(now) - PRESSURE_STAMP_TTL_S
    stale = [k for k in list(pressure) if float(stamps.get(k, now)) < stale_before]
    for key in stale:
        pressure.pop(key, None)
    ages = [float(now) - float(stamps.get(k, now)) for k in pressure]
    reading: dict[str, Any] = {
        "stale": len(stale), "size": len(pressure),
        "oldest_age_s": round(max(ages), 1) if ages else 0.0,
        "over_ceiling": len(pressure) > PRESSURE_KEYS_CEILING,
        "dropped_oldest": 0,
    }
    if reading["over_ceiling"]:
        #: THE OLDEST GO, not the smallest: dropping the smallest is what starved the
        #: 207-want rotation, and at a ceiling the honest thing to forget is what has been
        #: waiting longest rather than what has accrued least.
        by_age = sorted(pressure, key=lambda k: float(stamps.get(k, now)))
        for key in by_age[:len(pressure) - PRESSURE_KEYS_CEILING]:
            pressure.pop(key, None)
            reading["dropped_oldest"] += 1
    return reading


@dataclass(frozen=True)
class Candidate:
    """One thing a faculty would like to do. Immutable; the gate decides.

    `value` is the faculty's own worth in the gate's units and is not normalised
    here: normalising in the producer would hide which faculty is loud, and the
    gate's `drive = max(0, value + pressure - dampers)` is where they meet.

    `obligation` BYPASSES THE QUEUE (plan D1). An obligation is something the
    robot said it would do, and holding one behind four curiosities until an
    opening is how a promise quietly becomes a lie.
    """

    source: str
    target: str | None
    value: float
    #: **A FLOOR IN ITS NAME AND THE EXACT RUNG IN ITS USE, and this is the one place that
    #: says so** (ruled 2026-10-03, after it misled three readers at once). Design 3.4 calls
    #: it "the lowest rung that serves it", this module's own docstring calls it "the LOWEST
    #: rung that would carry it", and the name says floor -- but `moment.py`'s gate assigns
    #: `rung = int(candidate.lowest_rung)` and NOTHING raises it, so the rung performed is
    #: exactly the rung asked for, at every drive. There is no escalation path.
    #:
    #: Two consequences a reader needs here rather than 1,200 lines away: a producer that
    #: wants speech must ASK for rung 4 (the agenda does; nothing asks for 5), and design
    #: section 7's measure 5 cannot read as escalation because the rung distribution is the
    #: faculty mix. `tests/rules/test_social_rungs.py` pins both.
    lowest_rung: int
    shelf_life_s: float = SHELF_LIFE_S
    obligation: bool = False
    #: The faculty's own reason, as a SLUG and never a sentence: it rides the act
    #: row's `why`, and a row under `source='social'` carries no words.
    why: str = ""
    #: BRIEF 325: **THE MOTIVE GAIN ALREADY SPENT IN `value`, NAMED BESIDE IT SO
    #: A CENSUS CAN TELL THE TWO APART.** `value` is the number the gate bids on,
    #: and from 325 an agenda candidate's is `base * gain` -- so without this
    #: field a reader of the held queue could not tell a `reverie` worth 5.6 from
    #: a faculty that asked for 5.6, and the one question 3.8 exists to answer
    #: ("is the learned number moving, and which way") would need the state row
    #: and a multiplication to re-derive.
    #:
    #: 1.0 ON EVERY OTHER PRODUCER, which is the honest reading rather than a
    #: gap: curiosity, rhythm and the mull are not priced by origin at all, so
    #: their candidates are ungained and say so.
    gain: float = 1.0
    meta: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not RUNG_MIN <= self.lowest_rung:
            raise ValueError(f"lowest_rung below {RUNG_MIN}: {self.lowest_rung}")
        if self.shelf_life_s > QUEUE_TTL_S:
            raise ValueError(
                f"shelf_life_s {self.shelf_life_s} exceeds the queue's TTL "
                f"{QUEUE_TTL_S}: a candidate that outlives the queue is unreachable")

    def expired(self, *, age_s: float) -> bool:
        return age_s >= self.shelf_life_s

    def as_row(self) -> dict[str, Any]:
        """The held queue's entry. Counts, slugs and numbers; never words.

        **`meta` IS NOT STORED, AND ITS ONE IDENTIFIER IS -- AS AN OPAQUE REF.**
        Until 2026-10-13 this row carried no trace of `meta`, so `from_row`
        rebuilt every held candidate with `meta={}` and the agenda join was lost
        on exactly the wants that waited for an opening: `perform` passed
        `agenda_id=""` to `l4.words` for all of them, and task 158's D3 read
        `unknown` for the two fields its state is about. Nothing noticed for as
        long as the queue has existed, because nothing read the field.

        **THE REF IS A HASH AND THE ID IS NOT.** The planning session's ruling
        (2026-10-13 10:35Z) allowed "identifiers only, `agenda_id` (an opaque row
        id) and the roster key, never the subject". `agenda_id` is NOT opaque:
        `agenda.Item.ident()` is `f"{origin}:{target}:{slug(subject)[:48]}"` and
        its own docstring says "Not a hash and not a counter", because the
        same-day decline rule and the keyed upsert both read it and it has to be
        derivable from the item. Storing it would put the subject -- readable
        English, measured as
        `curiosity:id:Ryan:the dripping kitchen tap he mentioned` -- into
        `state.social.moment`, which `Moment.describe` persists under the
        `social` source, whose rule is kinds, times and counts. So the ruling's
        allowlist permitted in its first entry the thing its own prohibition
        forbids, on a premise about the id's shape that does not hold. Objection
        put to the planning session BEFORE this landed, with the measurement.

        What is stored is `agenda_ref`, `REF_CHARS` of the sha256 of the ident:
        fixed-length hex, no content, and useless to a reader of the row. The
        flush site resolves it back to the real id by hashing the idents the
        AGENDA's own state already holds (`candidates.resolve_refs`), so the full
        join is restored in process memory from the store that legitimately holds
        the subject, and no `social` row gains a word. The ruling's own escalation
        clause -- "only if the join cannot be restored from the id alone does this
        become a RYAN-DECISIONS entry" -- is therefore not reached.

        **THE ROSTER KEY NEEDED NO DECISION: `target` is already here**, and has
        been since this row existed. Half the ruled allowlist was already
        satisfied.
        """
        row = {"source": self.source, "target": self.target,
               "value": round(float(self.value), 4),
               #: BRIEF 325, beside `value` and for the reason the field carries.
               "gain": round(float(self.gain), 4),
               "lowest_rung": int(self.lowest_rung),
               "shelf_life_s": round(float(self.shelf_life_s), 1),
               "obligation": bool(self.obligation), "why": self.why}
        ref = ref_for((self.meta or {}).get("agenda_id"))
        if ref:
            row["agenda_ref"] = ref
        #: BRIEF 367 (1): A HELD CURIOSITY KEEPS ITS CAUSE'S SOURCE. `from_row`
        #: rebuilt every held candidate with `meta={}`, so a glance that waited
        #: for an opening reached the act with no row to habituate. The KEY
        #: only -- an identifier, like `agenda_ref` -- and never the cause's
        #: words (`why_text`): this row is `state.social.moment`, whose rule is
        #: no prose (`test_RHYTHMS_PROSE_NEVER_REACHES_A_CANDIDATE`). So a held
        #: candidate's act says it had nothing particular in mind, which is
        #: what its record can support; it does not invent one.
        if self.source != "agenda":
            for name in CAUSE_META:
                value = (self.meta or {}).get(name)
                if isinstance(value, str) and value:
                    row[name] = value
        return row


#: BRIEF 367: the cause's meta field a held non-agenda candidate keeps.
CAUSE_META: tuple[str, ...] = ("store_key",)


#: How many hex characters of the ident's sha256 the held row carries. 16 is 64
#: bits: with a held queue of one entry per distinct want and an agenda of
#: tens of items (no count cuts either since 589 and 590; 58 live on
#: 2026-11-22), a collision is not a practical concern, and `resolve_refs`
#: fails CLOSED on an ambiguous ref rather than guessing which want it was.
REF_CHARS = 16


def ref_for(agenda_id: Any) -> str:
    """An opaque join for one agenda ident. `""` for anything that is not one.

    A HASH, because the ident is not one: `agenda.Item.ident()` is
    `origin:target:slug(subject)` by design and carries the subject as readable
    text. This is what makes the held row's join storable under the `social`
    source at all -- see `Candidate.as_row`'s note for the ruling and the
    objection.
    """
    import hashlib

    if not isinstance(agenda_id, str) or not agenda_id:
        return ""
    return hashlib.sha256(agenda_id.encode()).hexdigest()[:REF_CHARS]


def resolve_refs(candidates: Sequence[Candidate],
                 agenda_rows: Iterable[Mapping[str, Any]]) -> list[Candidate]:
    """Put the agenda item's id, subject and origin back on every candidate with a ref.

    **ALL THREE COME FROM THE AGENDA'S OWN ROWS, not from the held row, which
    carries only the ref.** That is the whole point of the indirection: the
    subject is restored in PROCESS MEMORY from the store that legitimately holds
    it (`agenda.Item.as_row` persists `subject` and `origin` as fields, and the
    `state` table is where his slugs already live), while the row persisted under
    the `social` source gains nothing but a hash. Restoring the id alone would
    leave 158's D3 reading `unknown` for the two fields its state is actually
    about, which is the defect and not a fix of it.

    **A REF THAT RESOLVES TO NOTHING LEAVES THE CANDIDATE UNCHANGED**, with its
    `meta` still carrying only the ref. That is the honest state for a want whose
    agenda item expired or was swept while it waited: the candidate is still
    offerable, and D3 reads `unknown` for a subject nobody can name any more
    rather than being handed one that is not its own.

    **AND AN AMBIGUOUS REF RESOLVES TO NOTHING TOO.** Two idents hashing to one
    ref is not a practical concern at 64 bits, but the failure mode of guessing
    would be a want raised under ANOTHER want's subject, so the ambiguous case is
    refused by construction rather than left to the odds.
    """
    by_ref: dict[str, dict[str, Any] | None] = {}
    for row in agenda_rows:
        if not isinstance(row, Mapping):
            continue
        ident = row.get("id")
        ref = ref_for(ident)
        if not ref:
            continue
        #: None marks a ref seen twice: the second sighting poisons it, so an
        #: ambiguous ref can never resolve however the rows are ordered.
        if ref in by_ref:
            by_ref[ref] = None
            continue
        by_ref[ref] = {"agenda_id": str(ident),
                       "subject": str(row.get("subject") or ""),
                       "origin": str(row.get("origin") or "")}

    out: list[Candidate] = []
    for candidate in candidates:
        ref = (candidate.meta or {}).get("agenda_ref")
        found = by_ref.get(ref) if isinstance(ref, str) else None
        if found is None:
            out.append(candidate)
            continue
        out.append(replace(candidate,
                           meta=dict(candidate.meta or {}) | found))
    return out


def hold(queue: list[dict[str, Any]], candidate: Candidate, *,
         now: float) -> list[dict[str, Any]]:
    """Put a candidate on the held queue. BRIEF 590: no count cuts it.

    An obligation is not held at all -- the caller flushes it immediately -- so
    this never sees one; `hold` raising on it would be a second place that knows
    the rule, and the assertion lives in the gate's own test instead.
    """
    entry = candidate.as_row() | {"held_at": round(float(now), 3)}
    #: BRIEF 590: NOTHING IS CUT BY COUNT. Until 590 the newest five were kept,
    #: and the five were also all that kept the queue free of repeats: a want
    #: refused on availability is held again at every tick it is offered (live
    #: 2026-11-21, 696 holds in a day and 276 in one 900 s window), so with the
    #: cut gone the same want held again REPLACES its older entry, and the
    #: queue holds each distinct want once. An entry leaves when its shelf runs
    #: out (`_entry_expired`) or a flush takes it.
    want = _held_want(entry)
    kept = [e for e in queue if not _entry_expired(e, now=now) and _held_want(e) != want]
    kept.append(entry)
    return kept


def _held_want(entry: Mapping[str, Any]) -> tuple[Any, ...]:
    """BRIEF 590: which want a held entry is -- its source, target, cause and
    the identifiers it keeps (`as_row`'s `agenda_ref` and `CAUSE_META`)."""
    return (entry.get("source"), entry.get("target"), entry.get("why"),
            entry.get("agenda_ref"), *(entry.get(name) for name in CAUSE_META))


def from_row(entry: Mapping[str, Any]) -> Candidate | None:
    """A held entry back to a `Candidate`, or None if the row cannot make one.

    TASK 139. The held queue stores `as_row()`'s dict, and D1's rule is that a flushed
    candidate has EVERY GATE RE-CHECKED -- which means the gate has to be handed a
    candidate again, not a row. Without this the flush would either re-implement the
    gate's reads against a dict (two spellings of one shape) or skip the re-check,
    which is the half of the rule that matters: a candidate that was worth doing then
    may not pass now.

    None rather than an exception: a row written by an older build is a thing to drop,
    not a reason for an opening to fail.
    """
    try:
        shelf = entry.get("shelf_life_s")
        return Candidate(
            source=str(entry.get("source") or ""),
            target=entry.get("target") if isinstance(entry.get("target"), str) else None,
            value=float(entry.get("value") or 0.0),
            lowest_rung=int(entry.get("lowest_rung") or 0),
            shelf_life_s=float(shelf) if isinstance(shelf, (int, float)) else SHELF_LIFE_S,
            obligation=bool(entry.get("obligation")),
            why=str(entry.get("why") or ""),
            #: BRIEF 325: restored, so a candidate held through an opening and
            #: flushed later still names the gain its `value` was taken at. 1.0
            #: for a row written before 325, which is what that row meant.
            gain=float(entry.get("gain") or 1.0),
            #: THE REF AND NOTHING ELSE. `meta` comes back carrying only the
            #: opaque join, never a subject or an origin, because only the ref
            #: was ever stored. `resolve_refs` is what turns it into the real
            #: `agenda_id`, at the flush site, against the agenda's own state.
            meta=({"agenda_ref": str(entry["agenda_ref"])}
                  if isinstance(entry.get("agenda_ref"), str) and entry["agenda_ref"]
                  else {}) | {name: str(entry[name]) for name in CAUSE_META
                              if isinstance(entry.get(name), str) and entry[name]})
    except (TypeError, ValueError):
        return None


def due(queue: list[dict[str, Any]], *, now: float) -> list[dict[str, Any]]:
    """The queue's live entries, oldest first -- the flush order (plan D1)."""
    return [e for e in queue if not _entry_expired(e, now=now)]


def _entry_expired(entry: Mapping[str, Any], *, now: float) -> bool:
    held_at = entry.get("held_at")
    if not isinstance(held_at, (int, float)):
        return True                      # an entry with no stamp cannot be aged
    age = now - float(held_at)
    shelf = entry.get("shelf_life_s")
    bound = float(shelf) if isinstance(shelf, (int, float)) else QUEUE_TTL_S
    return age >= min(bound, QUEUE_TTL_S)


__all__ = [
    "PRESSURE_CAP",
    "PRESSURE_FLOOR",
    "PRESSURE_GAP_CAP_S",
    "PRESSURE_HALFLIFE_S",
    "PRESSURE_KEYS_CEILING",
    "PRESSURE_RATE_PER_S",
    "PRESSURE_STAMP_TTL_S",
    "PRESSURE_STEADY_STATE",
    "QUEUE_TTL_S",
    "REF_CHARS",
    "RUNG_MIN",
    "SHELF_LIFE_S",
    "Candidate",
    "add_pressure",
    "ref_for",
    "resolve_refs",
    "decay_pressure",
    "due",
    "from_row",
    "hold",
    "press",
    "pressure_key",
    "prune_pressure",
]
