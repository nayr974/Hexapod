"""What the detector looks for: three tiers of names. BRIEF 702b (2)(3)(4)(5)(6).

HIS WORDS (2026-11-30): "Tiers of object names, perhaps? A stable set of the
most common objects, refreshed every 24 hours, then a set of objects from the
last 2 hours, then a small number of rotating objects that are more dynamic?"

THE THREE TIERS, and the 160 slots of the plan spent on them (`SLOT_SHARES`):

  * STANDING (96): what this room most reliably holds. Changed ONLY by the
    nightly's rebuild (`mind/standing_objects.py`, `state.mind.objects.
    standing`), from the day's evidence this module writes. Before the first
    rebuild it is the plan's seed, the fixed 40.
  * RECENT (48): names the detector has CONFIRMED in about the last two hours.
  * TRIAL (16): names the Tier A look has just proposed and the detector has
    not yet confirmed, rotating.

THE SHARES, FROM 702's DATA (`bench/702/analysis/living-list-report.json`):
the trailing-24 h list of names named at least twice ran a median of 97 names
(p90 144), so the standing share is 96, the largest multiple of the encoder's
batch under that median; a clock hour named a median of 22 names (p90 62), so
two hours of confirmed names fit 48; the trial share is one encoder call,
`ENCODER_BATCH` = 16, more than twice the trailing list's p90 of 7 names added
an hour. 96 + 48 + 16 = 160, the plan's slot count.

WHAT MAKES IT STABLE (each number is the DONE's):

  * PROMOTION IS BY CONFIRMATION. A trial name joins RECENT only when the
    detector has found it at `CONFIRM_SCORE` on `PROMOTE_TICKS` = 3 ticks of
    its trial. The look's naming alone never gives standing. 3 is one more
    than the object model's admission (two sightings, `persistence`): on 702's
    133 frames the fixed-40 names YOLOE found on 1 or 2 ticks of a sequence
    (lamp arm, action figure, microphone, lamp shade, desk and book in one) are
    the edge boxes, and every name found on 4 or more stood on both
    (`bench/702b/raw/per-frame-tpe40.json`).
  * LEAVING IS SLOWER THAN ENTERING. Entering RECENT takes 3 confirmed ticks
    inside one trial; staying takes ONE confirmed tick in `RECENT_HOLD_TICKS`
    = 7,200 ticks on the list (two hours of the 1 fps detector, his "last 2
    hours", counted in ticks the name was LOOKED FOR, so a dark camera or a
    gated stage is not an absence). The standing set enters at
    `STANDING_ENTER_HOURS` = 3 confirmed hours of the day and is kept at
    `STANDING_KEEP_HOURS` = 1 (the rebuild's rule, in `mind`).
  * A TRIED NAME THAT WAS NOT FOUND IS REMEMBERED. A trial that ends after
    `TRIAL_TICKS` = 600 looked-for ticks (ten minutes; 702's 1,392 looks in
    seven days are one every 7.2 minutes, so a trial outlasts the gap to the
    next look) without promotion adds 1 to the name's cost; it may be tried
    again only after `RETRY_BASE_S` x 2^cost (30 min, 1 h, 2 h ...), and the
    cost halves every `RETRY_COST_HALF_LIFE_S` (24 h). No count forbids it.
  * NEAR-NAMES ARE ONE NAME. A proposed name whose text feature is within
    `NEAR_TEXT_COS` = 0.95 of a listed name's is an alias of it and is not
    tried: of 75,855 pairs among 702's 390 names, the five at or above 0.95
    are each one thing twice (shelf/shelve, walk/walking, bookshelf/bookcase,
    computer monitor/computer screen, monitor/computer monitor) and the next,
    dvd/cd at 0.945, is two (`bench/702b/raw/parity.json`).
  * BRIEF 702e: A NAME JOINS ANOTHER BY WHAT THE WORDS MEAN, NEVER BY WHERE
    THE BOXES ARE. 702b also joined two listed names the detector "flipped"
    between on one box; live, that made "microphone arm" an alias of "model
    rocket", and Ryan: "objects are often placed in front of or beside
    eachother and moved around". No box overlap, in one tick or across
    ticks, makes an alias. A proposed name whose cosine to a listed name is
    BELOW 0.95 but at or above `JUDGE_COS` = 0.80 is put to ONE Tier B
    judgement off the tick (`NameJudge`, on the worker's thread), cached per
    unordered pair on the state row (`judgements`) and never asked twice.
    BRIEF 702f: the judgement is "is every A a kind of B?", asked in BOTH
    directions. Exactly one yes is a KIND, kept as a RELATION (`relations`,
    specific < general), NEVER an alias: the moving list exists to name things
    specifically, and making the kind an alias threw the look's specific name
    away (Tier B replay of the hour: remote control became "electronic
    device", soda can and trash can both "can"). Both yes is MUTUAL (coffee
    cup / coffee mug), one name, and is joined. A part and its whole, a thing
    and what holds or plays it, two siblings, two things that go together are
    different. 702e asked "same kind of thing?" and joined microphone under
    microphone arm; those verdicts are kept on the row as
    `judgements_pre_702f` and never read. 0.80, from the same 75,855 pairs: it is above
    the population's p99 (0.75), so at most about one pair in a hundred is
    ever asked; it is above toy airplane/model rocket (0.78), the two kinds
    702's own rocket was called; and it is below bottle/water bottle
    (0.818), the lowest one-kind pair 702 named (cup/mug 0.851,
    phone/smartphone 0.868). The encoder is not on gx10-2, so cup/bottle and
    chair/bowl were not encoded for this bar; the judgement is the guard on
    whatever sits in the band.
  * BRIEF 702f: NO CHAINS. Vocabulary-wide aliases are made only by
    near-text (spellings, plurals), a MUTUAL verdict and the three fixed
    aliases. An alias group is one name's spellings, ONE LEVEL DEEP: a join is
    made only if every pair of the resulting group is near-text, mutual or
    fixed and no pair holds a DIFFERENT or one-way kind verdict; otherwise it
    is refused and the refusal is a row
    (`joins`, state `refused`, and a `JOIN_REFUSED_EVENT` ledger row) naming
    the pair that blocked it (`TierBook.check_join`). 702e moved an alias's
    aliases with it, so pairwise "same" verdicts chained: vinyl record ->
    record player -> record -> records -> record collection, though record
    collection / record player was judged different.
  * BRIEF 702f: THE FIXED ALIASES ARE FIXED (`FIXED_KEEPS`): no rule
    re-points either side of one, a restore puts them back, and screen and
    bottle are never made aliases.
  * A JOIN IS A RECORD (`joins` on the row): its rule (`near_text`,
    `mutual`, `direct`; 702e's `judged`), the cosine, the judgement, when, and whether it
    stands; `unjoin(alias)` restores both names and marks the pair
    different, so no rule joins it again by itself.
  * THE DETECTOR AND THE LOOK DISAGREEING AT A PLACE is about that one thing,
    never the vocabulary: the look's and the detector's names weigh on the
    thing, its label is its heaviest name, and of two related names on one
    thing the more specific is kept (`objects.ObjectModel`, BRIEF 702f).
  * The standing set changes only at its daily rebuild, which joins nothing.

IT IS SEEN (5): `state.perception.objects.vocabulary`, each tier's names with
each name's evidence and source, the list's size and its changes in the last
hour, the day's evidence the nightly reads. The brain lifts the size and the
changes onto `/health.perception.objects_list`; the console's World page draws
the row.

OFF THE TICK (6). The stage calls `observe` after each detect (pure Python, a
dict update per listed name) and `plan` between ticks; `VocabularyWorker`
reads the looks and the standing row and runs the encoder on its own thread.
No plan is built anywhere here.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import math
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .persistence import OBJECT_SIGHTING_SCORE
from .row_keys import (
    LOOK_EVENT,
    LOOK_OBJECTS,
    STANDING_STATE_KEY,
    VOCAB_STATE_KEY,
)

log = logging.getLogger(__name__)

STANDING, RECENT, TRIAL = "standing", "recent", "trial"
TIERS = (STANDING, RECENT, TRIAL)

#: The plan's 160 slots, spent (see the module docstring for each number).
SLOT_SHARES: dict[str, int] = {STANDING: 96, RECENT: 48, TRIAL: 16}
SLOTS = sum(SLOT_SHARES.values())

#: A confirmation is one detector tick with a box of the name at this score:
#: the detector's own sighting threshold, re-derived for YOLOE in
#: `persistence.py` (`OBJECT_SIGHTING_SCORE`).
CONFIRM_SCORE = OBJECT_SIGHTING_SCORE
PROMOTE_TICKS = 3
TRIAL_TICKS = 600
RECENT_HOLD_TICKS = 7200
RETRY_BASE_S = 1800.0
RETRY_COST_HALF_LIFE_S = 86400.0
NEAR_TEXT_COS = 0.95
#: BRIEF 702e: the bottom of the band a Tier B judgement settles (module
#: docstring). A pair whose judgement failed is asked again after this long.
JUDGE_COS = 0.80
JUDGE_RETRY_S = 1800.0
#: BRIEF 702f (1): the judgement's reply to ONE direction of the question
#: "is every A a kind of B?" (`NameJudge`): one word.
JUDGE_REPLIES = ("YES", "NO")
JUDGE_MAX_TOKENS = 4
#: BRIEF 702f (1): the question a verdict on the row was made under. A verdict
#: without it was made under 702e's "same kind of thing?" and is kept on the row
#: as `judgements_pre_702f` (rule `pre_702f`) and never read.
KIND_QUESTION = "kind_of_702f"
#: The three verdicts of the two directions: exactly one yes (`kind`: the
#: `specific` name is a kind of the `general` one), neither (`different`), both
#: (`mutual`: two words for one kind, joined only by near-text).
KIND, DIFFERENT, MUTUAL = "kind", "different", "mutual"
#: BRIEF 702f (2): a refused join's ledger row (the stage writes it).
JOIN_REFUSED_EVENT = "objects.join_refused"
STANDING_ENTER_HOURS = 3
STANDING_KEEP_HOURS = 1
#: The look's list is clipped here (the prompt states this number: brief 613).
MAX_LOOK_OBJECTS = 8
#: The longest name the list takes: a plain noun and one distinguishing word.
MAX_NAME_WORDS = 3
MAX_NAME_CHARS = 40

#: How often the worker reads the looks and the standing row, and writes the
#: state row: a minute, the gist's cadence; the look itself comes every ~7 min.
POLL_S = 60.0
#: The bound on `close()`'s wait for the reader, the gist's own join
#: (`gist.py` close): a pass's store reads finish inside it. A Tier B
#: judgement (25 s deadline) is not waited out -- the stop goes on inside the
#: unit's 15 s and the daemon thread dies with the process.
CLOSE_JOIN_S = 2.0
#: The changes window /health reports.
CHANGES_WINDOW_S = 3600.0
#: Evidence kept for the nightly: the last day of confirmed hours.
DAY_S = 86400.0

#: BRIEF 702b (d): THE FIXED ALIASES OF TODAY ARE ENTRIES IN THE SAME TABLE.
#: rules 11's "aliases `laptop`/`monitor` -> `screen`, `water_bottle` ->
#: `bottle`", in the LIST's spelling, seeded into every `TierBook.aliases` and
#: so published on the state row and `room_now.object_aliases` beside the
#: joins the book makes. `detect_objects.ALIASES` is DERIVED from this (the
#: label spelling), so there is one table and not two.
FIXED_ALIASES: dict[str, str] = {"laptop": "screen", "monitor": "screen",
                                 "water bottle": "bottle"}
#: BRIEF 702f (3): THE FIXED ALIASES ARE FIXED. No rule re-points either side
#: of one, and a fixed keep is never made an alias (live, 702e's first hour made
#: monitor -> monitor arm, water bottle -> thermos and screen an alias of
#: computer monitor within a minute).
FIXED_KEEPS: frozenset[str] = frozenset(FIXED_ALIASES.values())


def label_of(name: str) -> str:
    """A list spelling as the object model's label: words joined by `_`
    (`detect_objects.normalise`'s first half; the alias half is the book's)."""
    return "_".join(str(name).strip().lower().split())


_NAME = re.compile(r"^[a-z][a-z0-9'\-]*(?: [a-z0-9][a-z0-9'\-]*)*$")


def clean_name(raw: Any) -> str | None:
    """The shape a listed name must have, or None.

    The look's own boundary (`brain/mind_loop/look.py:valid_object_name`)
    refuses people, body parts, activities and the robot; this is the
    perception side's check that a row's name is something the tokenizer and
    the list can hold: lowercase ASCII, at most `MAX_NAME_WORDS` words.
    """
    if not isinstance(raw, str):
        return None
    name = " ".join(raw.strip().lower().replace("_", " ").split())
    if not name or len(name) > MAX_NAME_CHARS or not _NAME.match(name):
        return None
    if len(name.split()) > MAX_NAME_WORDS:
        return None
    return name


def _hour(wall: float) -> int:
    return int(wall // 3600)


@dataclass
class NameRecord:
    """One name's evidence and place."""

    name: str
    tier: str | None = None
    source: str = "look"
    #: Wall seconds.
    first_at: float = 0.0
    named: int = 0
    last_named: float | None = None
    confirmations: int = 0
    last_confirmed: float | None = None
    best_score: float = 0.0
    #: Ticks on the list, all-time and since the last confirmation.
    looked_ticks: int = 0
    since_confirmed: int = 0
    #: The current trial's ticks and confirmed ticks.
    trial_ticks: int = 0
    trial_hits: int = 0
    #: Unconfirmed trials, faded (`cost_now`), and when the last one ended.
    cost: float = 0.0
    cost_at: float = 0.0
    last_trial_end: float | None = None
    tried: int = 0
    #: When it last left a tier: a name returns to trial only when the look
    #: names it AGAIN after that (its old naming is spent).
    left_at: float | None = None
    #: Hours (epoch // 3600) with a confirmation, the last day of them.
    hours: list[int] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    #: BRIEF 702e: the look's namings this record was credited under an alias's
    #: spelling, per alias, so an `unjoin` hands them back exactly.
    named_across: dict[str, int] = field(default_factory=dict)
    #: BRIEF 702e: namings credited across joins made before 702e, which
    #: cannot be separated (`tools/object_joins_repair_702e.py`).
    named_across_joins: dict[str, Any] | None = None

    def cost_now(self, wall: float) -> float:
        if self.cost <= 0:
            return 0.0
        return self.cost * 0.5 ** (max(0.0, wall - self.cost_at) / RETRY_COST_HALF_LIFE_S)

    def may_try(self, wall: float) -> bool:
        if self.last_trial_end is None:
            return True
        return wall - self.last_trial_end >= RETRY_BASE_S * 2.0 ** self.cost_now(wall)

    def evidence(self, wall: float) -> dict[str, Any]:
        return {"source": self.source, "named": self.named,
                "confirmations": self.confirmations,
                "last_confirmed": _iso(self.last_confirmed),
                "best_score": round(self.best_score, 3),
                "looked_ticks": self.looked_ticks,
                "trial": ([self.trial_hits, self.trial_ticks] if self.tier == TRIAL else None),
                "tried": self.tried, "cost": round(self.cost_now(wall), 3),
                "hours_today": len(self.hours), "aliases": list(self.aliases)}

    def as_row(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in (
            "name", "tier", "source", "first_at", "named", "last_named", "confirmations",
            "last_confirmed", "best_score", "looked_ticks", "since_confirmed",
            "trial_ticks", "trial_hits", "cost", "cost_at", "last_trial_end", "tried",
            "left_at", "hours", "aliases", "named_across", "named_across_joins")}


def _iso(wall: float | None) -> str | None:
    if wall is None:
        return None
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="seconds")
            .replace("+00:00", "Z"))


def pair_key(a: str, b: str) -> str:
    """One unordered pair of names, as the `judgements` key."""
    x, y = sorted((str(a), str(b)))
    return f"{x}|{y}"


class TierBook:
    """The three tiers, their evidence, and the list the detector is given.

    Everything is keyed by the LIST's spelling (`ObjectDetection.raw_label`),
    never the alias table's `label`, so a name's evidence is the evidence of
    the slot it occupies. `similar(a, b)` is the cosine of two names' text
    features, or None while either is not yet encoded.
    """

    def __init__(self, seed: Iterable[str], *, wall: Callable[[], float] = time.time,
                 similar: Callable[[str, str], float | None] | None = None) -> None:
        self._wall = wall
        self.similar = similar or (lambda _a, _b: None)
        self.records: dict[str, NameRecord] = {}
        #: alias -> the name it is joined under. BRIEF 702b (d): seeded with
        #: the fixed aliases of today, so they are entries in this one table.
        self.aliases: dict[str, str] = dict(FIXED_ALIASES)
        #: BRIEF 702e: every join this book made, a record each (`join`).
        self.joins: list[dict[str, Any]] = []
        #: BRIEF 702e: Tier B's word on each unordered pair, by `pair_key`.
        #: BRIEF 702f: only verdicts under `KIND_QUESTION` (and an unjoin's
        #: "different") are here and read.
        self.judgements: dict[str, dict[str, Any]] = {}
        #: BRIEF 702f (1): 702e's verdicts, kept as rows (rule `pre_702f`) and
        #: never read; each pair is asked again as it comes.
        self.judgements_pre_702f: dict[str, dict[str, Any]] = {}
        #: BRIEF 702f (2): refused joins not yet written to the ledger (the
        #: stage drains them, `JOIN_REFUSED_EVENT`), and the refusals already
        #: recorded, so one blocked pair is one row and not one per tick.
        self.refusal_events: list[dict[str, Any]] = []
        self._refused: set[tuple[str, str, tuple[str, ...], str]] = set()
        #: Pairs waiting for a judgement (`to_judge`), and failed asks' walls.
        self._asking: dict[str, tuple[str, str, float]] = {}
        self._ask_failed: dict[str, float] = {}
        #: Whether a judge is wired (the worker has one); without it the band
        #: is not asked and a name goes to its trial as before 702e.
        self.can_judge = False
        #: (wall, name, "+tier" | "-tier") for the last hour.
        self.changes: list[tuple[float, str, str]] = []
        self.standing_built: str | None = None
        now = self._wall()
        for name in seed:
            n = clean_name(name)
            if n and n not in self.records:
                self.records[n] = NameRecord(name=n, tier=STANDING, source="seed", first_at=now)

    # ---- reading ----------------------------------------------------

    def tier(self, name: str) -> list[str]:
        return [r.name for r in self.records.values() if r.tier == name]

    def listed(self) -> list[str]:
        """The detector's list: standing, recent, trial; at most `SLOTS`."""
        out: list[str] = []
        for t in TIERS:
            names = sorted(self.tier(t), key=lambda n: (-self.records[n].confirmations, n))
            out += names[:SLOT_SHARES[t]]
        return out[:SLOTS]

    def resolve(self, name: str) -> str:
        seen = set()
        while name in self.aliases and name not in seen:
            seen.add(name)
            name = self.aliases[name]
        return name

    def label(self, raw: str) -> str:
        """BRIEF 702b (d): the object model's label for a detection's list
        spelling -- through the alias table, so an alias's box carries the
        confirmed name (`raw_label` keeps the list's own spelling)."""
        return label_of(self.resolve(" ".join(str(raw).replace("_", " ").split())))

    def label_aliases(self) -> dict[str, str]:
        """The alias table in the label spelling: every alias -> the name it
        resolves to. What `room_now.object_aliases` carries for the brain."""
        out: dict[str, str] = {}
        for alias in self.aliases:
            a, to = label_of(alias), self.label(alias)
            if a != to:
                out[a] = to
        return out

    def label_tiers(self) -> dict[str, str]:
        """Each listed label's tier, the steadiest when two names share a
        label (a fixed alias's `monitor` and a tried `screen`): standing over
        recent over trial. An object whose label is absent here or `trial`
        carries a name the detector has not confirmed."""
        rank = {STANDING: 0, RECENT: 1, TRIAL: 2}
        out: dict[str, str] = {}
        for name, rec in self.records.items():
            if rec.tier is None:
                continue
            lab = self.label(name)
            if lab not in out or rank[rec.tier] < rank[out[lab]]:
                out[lab] = rec.tier
        return out

    # ---- the look's names -------------------------------------------

    def propose(self, names: Iterable[Any], *, source: str = "look") -> list[str]:
        """Names the look proposed. Returns the ones new to the book."""
        wall = self._wall()
        new: list[str] = []
        for raw in list(names)[:MAX_LOOK_OBJECTS]:
            n = clean_name(raw)
            if n is None:
                continue
            given = n
            n = self.resolve(n)
            rec = self.records.get(n)
            if rec is None:
                rec = self.records[n] = NameRecord(name=n, source=source, first_at=wall)
                new.append(n)
            rec.named += 1
            rec.last_named = wall
            if given != n:
                rec.named_across[given] = rec.named_across.get(given, 0) + 1
                own = self.records.get(given)
                if own is not None:
                    # When the look last gave THIS spelling: the object model
                    # reads it (`label_named`), and an unjoin hands it back.
                    own.last_named = wall
        return new

    # ---- the detector's evidence ------------------------------------

    def observe(self, detections: Iterable[Any], listed: list[str]) -> None:
        """One detector tick over `listed`. A miss counts only for a listed name."""
        wall = self._wall()
        hits: dict[str, float] = {}
        for d in detections:
            name = getattr(d, "raw_label", None) or getattr(d, "label", "")
            score = float(getattr(d, "score", 0.0))
            if score >= CONFIRM_SCORE:
                hits[name] = max(hits.get(name, 0.0), score)
        for name in listed:
            rec = self.records.get(name)
            if rec is None:
                continue
            rec.looked_ticks += 1
            if rec.tier == TRIAL:
                rec.trial_ticks += 1
            if name in hits:
                rec.confirmations += 1
                rec.last_confirmed = wall
                rec.since_confirmed = 0
                rec.best_score = max(rec.best_score, hits[name])
                h = _hour(wall)
                if not rec.hours or rec.hours[-1] != h:
                    rec.hours.append(h)
                rec.hours = [x for x in rec.hours if x > _hour(wall - DAY_S)]
                if rec.tier == TRIAL:
                    rec.trial_hits += 1
            else:
                rec.since_confirmed += 1

    # ---- the transitions --------------------------------------------

    def step(self) -> None:
        """Promote, retire, join and fill. Called between ticks."""
        wall = self._wall()
        for rec in list(self.records.values()):
            if rec.tier == TRIAL:
                if rec.trial_hits >= PROMOTE_TICKS:
                    self._move(rec, RECENT, wall)
                elif rec.trial_ticks >= TRIAL_TICKS:
                    rec.cost = rec.cost_now(wall) + 1.0
                    rec.cost_at = wall
                    rec.last_trial_end = wall
                    self._move(rec, None, wall)
            elif rec.tier == RECENT and rec.since_confirmed >= RECENT_HOLD_TICKS:
                self._move(rec, None, wall)
        recent = sorted(self.tier(RECENT),
                        key=lambda n: -(self.records[n].last_confirmed or 0.0))
        for n in recent[SLOT_SHARES[RECENT]:]:
            self._move(self.records[n], None, wall)
        self._fill_trial(wall)
        cutoff = wall - CHANGES_WINDOW_S
        self.changes = [c for c in self.changes if c[0] >= cutoff]

    def _move(self, rec: NameRecord, tier: str | None, wall: float) -> None:
        if rec.tier == tier:
            return
        if rec.tier is not None:
            self.changes.append((wall, rec.name, f"-{rec.tier}"))
        if tier is not None:
            self.changes.append((wall, rec.name, f"+{tier}"))
        if tier == TRIAL:
            rec.trial_ticks = rec.trial_hits = 0
            rec.tried += 1
        if tier == RECENT:
            rec.since_confirmed = 0
        if tier is None:
            rec.left_at = wall
        rec.tier = tier

    # ---- BRIEF 702f: what a join may do ------------------------------

    def verdict(self, a: str, b: str) -> dict[str, Any] | None:
        """The verdict on the pair that is READ: one made under
        `KIND_QUESTION`, or an unjoin's "different". None otherwise."""
        v = self.judgements.get(pair_key(a, b))
        if v is None or not (v.get("by") == "unjoin" or v.get("question") == KIND_QUESTION):
            return None
        return v

    def different(self, a: str, b: str) -> bool:
        v = self.verdict(a, b)
        return v is not None and v.get("verdict") == DIFFERENT

    def same(self, a: str, b: str) -> str | None:
        """BRIEF 702f revision (A)(D): are `a` and `b` one name, so that they
        may share an alias group? `"near_text"` (the two texts at
        `NEAR_TEXT_COS`, with no verdict against it), `"mutual"` (Tier B said
        each is a kind of the other), `"fixed"` (both in one fixed alias
        group), or None. A one-way kind verdict is NOT sameness: it is a
        relation (`relations`), and both names stay their own."""
        if a == b:
            return "same"
        fixed = {k: v for k, v in FIXED_ALIASES.items()}
        if fixed.get(a, a) == fixed.get(b, b) and (a in fixed or b in fixed):
            return "fixed"
        v = self.verdict(a, b)
        if v is not None:
            if v.get("verdict") == MUTUAL:
                return "mutual"
            return None
        cos = self.similar(a, b)
        if cos is not None and cos >= NEAR_TEXT_COS:
            return "near_text"
        return None

    def kind_of(self, a: str, b: str) -> bool:
        """BRIEF 702f: did Tier B say every `a` is a kind of `b` (one way)?"""
        v = self.verdict(a, b)
        return (v is not None and v.get("verdict") == KIND
                and v.get("specific") == a and v.get("general") == b)

    def relations(self) -> list[list[str]]:
        """BRIEF 702f revision (A): every one-way kind verdict, `[specific,
        general]`, list spelling. A relation, never an alias."""
        return sorted([str(v["specific"]), str(v["general"])]
                      for v in self.judgements.values()
                      if v.get("verdict") == KIND and v.get("question") == KIND_QUESTION
                      and v.get("specific") and v.get("general"))

    def label_relations(self) -> list[list[str]]:
        """The relations in the object model's label spelling, each side
        through the alias table (`room_now.object_relations`)."""
        out = set()
        for s, g in self.relations():
            a, b = self.label(s), self.label(g)
            if a != b:
                out.add((a, b))
        return [list(x) for x in sorted(out)]

    def kinds(self, head: str) -> list[str]:
        """The names joined under `head` (its alias group, one level deep)."""
        return sorted(a for a, k in self.aliases.items() if k == head)

    def check_join(self, keep: str, alias: str, *, need_same: bool = True) -> dict[str, Any]:
        """BRIEF 702f revision (D): may `alias` become a spelling of `keep`?

        AN ALIAS GROUP IS ONE NAME'S SPELLINGS, ONE LEVEL DEEP: the join is to
        `keep`'s head (`keep` itself unless it is an alias) and `alias`'s own
        spellings move with it. It is made only when EVERY pair of the
        resulting group is the same name (`same`: near-text, mutual or fixed;
        with `need_same`, every rule's join), NO pair holds a DIFFERENT or a
        one-way kind verdict, neither side of a fixed alias is re-pointed and
        no fixed keep becomes an alias. A kind is never an alias: it is a
        relation (`relations`).

        Returns `{status, head, blocked_by, why, missing}`: status `ok`,
        `refused` (`blocked_by` names the pair), `wait` (`missing` lists the
        pairs no verdict covers yet: the caller asks them) or `none` (nothing
        to join: the two are already one group)."""
        head = self.resolve(keep)
        out: dict[str, Any] = {"status": "ok", "head": head, "blocked_by": None,
                               "why": None, "missing": []}

        def refuse(x: str, y: str, why: str) -> dict[str, Any]:
            out.update(status="refused", blocked_by=[x, y], why=why)
            return out

        if alias == head or self.resolve(alias) == head:
            out["status"] = "none"
            return out
        if alias in FIXED_ALIASES:
            return refuse(alias, FIXED_ALIASES[alias], "fixed_alias")
        if alias in FIXED_KEEPS:
            return refuse(alias, head, "fixed_keep")
        if alias in self.aliases:
            return refuse(alias, self.aliases[alias], "already_joined")
        old = [head, *self.kinds(head)]
        new = [alias, *self.kinds(alias)]
        group = old + new
        pairs = [(x, y) for i, x in enumerate(group) for y in group[i + 1:]]
        pairs = [(x, y) for x, y in pairs if self.same(x, y) != "fixed"]
        for x, y in pairs:
            if self.different(x, y):
                return refuse(x, y, "different")
            if self.kind_of(x, y) or self.kind_of(y, x):
                return refuse(x, y, "one_way")
        if need_same:
            for x, y in pairs:
                if (x in old) == (y in old):
                    continue            # two spellings already one group
                if self.same(x, y) is not None:
                    continue
                if self.verdict(x, y) is not None:
                    return refuse(x, y, "not_same")
                out["missing"].append((x, y))
        if out["missing"]:
            out["status"] = "wait"
        return out

    def _refuse(self, alias: str, keep: str, check: Mapping[str, Any], rule: str,
                evidence: Mapping[str, Any]) -> None:
        """BRIEF 702f (2): the refusal is a row naming the pair that blocked
        it: a `joins` record (state `refused`) and a ledger row the stage
        writes. Once per (alias, general name, blocking pair, why)."""
        blocked = [str(x) for x in check.get("blocked_by") or ()]
        tag = (alias, str(check["head"]), tuple(sorted(blocked)), str(check["why"]))
        if tag in self._refused:
            return
        self._refused.add(tag)
        record = {"alias": alias, "keep": check["head"], "asked_keep": keep, "rule": rule,
                  "at": _iso(self._wall()), "state": "refused", "blocked_by": blocked,
                  "why": check["why"], **{k: v for k, v in evidence.items()
                                          if k in ("cos", "judgement")}}
        self.joins.append(record)
        self.refusal_events.append({"event": JOIN_REFUSED_EVENT, "brief": "702f",
                                    **{k: v for k, v in record.items() if k != "state"}})

    def try_join(self, keep: str, alias: str, *, rule: str, **evidence: Any) -> str:
        """`joined`, `refused`, `wait` (pairs are put to the judge) or `none`."""
        check = self.check_join(keep, alias, need_same=rule != "direct")
        if check["status"] == "refused":
            self._refuse(alias, keep, check, rule, evidence)
            return "refused"
        if check["status"] == "wait":
            wall = self._wall()
            for m, head in check["missing"]:
                key = pair_key(m, head)
                failed = self._ask_failed.get(key)
                if failed is None or wall - failed >= JUDGE_RETRY_S:
                    cos = self.similar(m, head)
                    self._asking.setdefault(key, (m, head, round(float(cos or 0.0), 4)))
            return "wait"
        if check["status"] == "none":
            return "none"
        self._apply_join(check["head"], alias, rule=rule, asked_keep=keep, **evidence)
        return "joined"

    def join(self, keep: str, alias: str, *, rule: str = "direct",
             **evidence: Any) -> dict[str, Any] | None:
        """`alias` becomes a spelling of `keep`'s general name, and leaves the
        list -- when `check_join` allows it (BRIEF 702f). A `direct` join is
        the caller's own word (a tool, a test), never a rule's: it is held to
        (3) and to the DIFFERENT verdicts but needs no kind verdict. Returns
        the record, or None when nothing was joined."""
        if self.try_join(keep, alias, rule=rule, **evidence) != "joined":
            return None
        return self.joins[-1]

    def _apply_join(self, keep: str, alias: str, *, rule: str, asked_keep: str,
                    **evidence: Any) -> dict[str, Any]:
        """BRIEF 702e (4): every join is a record on `joins` with its rule and
        evidence, the two records as they were (so `unjoin` restores both),
        and the kinds it moved. A kept name with no tier takes the alias's
        place (a general name proposed over a listed specific one)."""
        wall = self._wall()
        a = self.records.get(alias)
        k = self.records.get(keep)
        if k is None:
            k = self.records[keep] = NameRecord(name=keep, source="join", first_at=wall)
        moved = self.kinds(alias)
        record: dict[str, Any] = {
            "alias": alias, "keep": keep, "rule": rule, "at": _iso(wall),
            "state": "applied",
            "before": {"keep_tier": k.tier, "alias_tier": a.tier if a else None,
                       "alias_left_at": a.left_at if a else None},
            "moved": moved, **evidence}
        if asked_keep != keep:
            record["asked_keep"] = asked_keep
        self.aliases[alias] = keep
        if alias not in k.aliases:
            k.aliases.append(alias)
        k.aliases += [x for x in moved if x not in k.aliases]
        for x in moved:
            self.aliases[x] = keep
        if a is not None:
            a.aliases = [x for x in a.aliases if x not in moved]
            if k.tier is None and a.tier is not None:
                self._move(k, a.tier, wall)
            self._move(a, None, wall)
        self.changes.append((wall, alias, f"=>{keep}"))
        self.joins.append(record)
        return record

    def unjoin(self, alias: str, *, mark_different: bool = True) -> bool:
        """BRIEF 702e (5): undo the standing join of `alias`: both names are
        their own again, each in the tier it had before the join (an alias
        that had none is a candidate the look's next naming tries), the
        namings credited across the join go back, and the pair is marked
        different so no rule joins it again by itself. A fixed alias has no
        record and is not unjoined; BRIEF 702f (3): a join that had re-pointed
        one is undone back to its fixed value. `mark_different=False` is the
        repair's (`tools/object_joins_repair_702f.py`): a retracted pair is
        judged again as it comes. Returns whether a join was undone."""
        wall = self._wall()
        record = next((j for j in reversed(self.joins)
                       if j.get("alias") == alias and j.get("state") == "applied"), None)
        if record is None or self.aliases.get(alias) != record.get("keep"):
            return False
        keep = str(record["keep"])
        before = record.get("before") or {}
        del self.aliases[alias]
        if alias in FIXED_ALIASES:
            self.aliases[alias] = FIXED_ALIASES[alias]
        for x in record.get("moved") or ():
            if self.aliases.get(x) == keep:
                self.aliases[x] = alias
        k = self.records.get(keep)
        a = self.records.get(alias)
        if k is not None:
            gone = {alias, *(record.get("moved") or ())}
            k.aliases = [x for x in k.aliases if x not in gone]
            back = k.named_across.pop(alias, 0)
            k.named = max(0, k.named - back)
            if a is None and back:
                # A spelling first named after its join has no record of its
                # own yet: its namings make one (BRIEF 702f).
                a = self.records[alias] = NameRecord(name=alias, source="look",
                                                     first_at=wall)
            if a is not None:
                a.named += back
            if before.get("keep_tier") is None and k.tier is not None \
                    and before.get("alias_tier") is not None:
                self._move(k, None, wall)
        if a is not None:
            a.aliases = [*a.aliases, *(x for x in record.get("moved") or ()
                                       if x not in a.aliases and self.aliases.get(x) == alias)]
            tier = before.get("alias_tier")
            if tier in TIERS and tier != TRIAL:
                self._move(a, tier, wall)
            else:
                a.left_at = None
        record["state"] = "unjoined"
        record["unjoined_at"] = _iso(wall)
        if mark_different:
            self.judgements[pair_key(keep, alias)] = {
                "pair": sorted([keep, alias]), "verdict": DIFFERENT, "general": None,
                "by": "unjoin", "at": _iso(wall)}
        self.changes.append((wall, alias, f"!=>{keep}"))
        return True

    # ---- BRIEF 702e: the judgement of near-but-below names -------------

    def to_judge(self) -> list[tuple[str, str, float]]:
        """The pairs waiting for Tier B's word (the worker asks them)."""
        return list(self._asking.values())

    def judged(self, result: Mapping[str, Any]) -> None:
        """One answer from the worker: `{pair, cos, verdict, general,
        specific, replies, question}` or `{pair, failed}`. A failure is asked
        again after `JUDGE_RETRY_S`. BRIEF 702f: only a verdict made under
        `KIND_QUESTION` is kept here (a pair already holding an unjoin's
        "different" keeps it)."""
        pair = [str(x) for x in result.get("pair") or ()][:2]
        if len(pair) != 2:
            return
        key = pair_key(*pair)
        self._asking.pop(key, None)
        if result.get("failed"):
            self._ask_failed[key] = self._wall()
            return
        verdict = result.get("verdict")
        if self.verdict(*pair) is not None or result.get("question") != KIND_QUESTION \
                or verdict not in (KIND, DIFFERENT, MUTUAL):
            return
        general, specific = result.get("general"), result.get("specific")
        if verdict == KIND and sorted([str(general), str(specific)]) != sorted(pair):
            return
        self.judgements[key] = {
            "pair": sorted(pair), "verdict": verdict,
            "general": general if verdict == KIND else None,
            "specific": specific if verdict == KIND else None,
            "replies": result.get("replies"), "cos": result.get("cos"),
            "at": _iso(self._wall()), "by": "tier_b", "question": KIND_QUESTION}

    def _band(self, name: str) -> list[tuple[float, str]]:
        """Listed names in the judging band with `name`, nearest first."""
        out = []
        for other in self.listed():
            if other == name:
                continue
            cos = self.similar(name, other)
            if cos is not None and JUDGE_COS <= cos < NEAR_TEXT_COS:
                out.append((cos, other))
        out.sort(key=lambda t: (-t[0], t[1]))
        return out

    def _judge_join(self, name: str, wall: float) -> str:
        """`joined`, `wait` (a judgement is out) or `trial` for a candidate.
        BRIEF 702f revision (A): only a MUTUAL verdict joins (the candidate
        becomes a spelling of the listed name, through `try_join`); a one-way
        `kind` verdict is a relation and joins nothing."""
        waiting = False
        for cos, other in self._band(name):
            key = pair_key(name, other)
            verdict = self.verdict(name, other)
            if verdict is None:
                failed = self._ask_failed.get(key)
                if failed is None or wall - failed >= JUDGE_RETRY_S:
                    self._asking.setdefault(key, (name, other, round(cos, 4)))
                    waiting = True
                continue
            if verdict.get("verdict") != MUTUAL:
                continue
            out = self.try_join(other, name, rule="mutual",
                                cos=round(cos, 4), judgement=dict(verdict))
            if out == "joined":
                return "joined"
            if out == "wait":
                waiting = True
        return "wait" if waiting else "trial"

    def _near(self, name: str) -> str | None:
        for other in self.listed():
            if other == name:
                continue
            cos = self.similar(name, other)
            if cos is not None and cos >= NEAR_TEXT_COS and not self.different(name, other):
                return other
        return None

    def candidates(self) -> list[str]:
        wall = self._wall()
        out = [r for r in self.records.values()
               if r.tier is None and r.name not in self.aliases and r.last_named is not None
               and (r.left_at is None or r.last_named > r.left_at) and r.may_try(wall)]
        out.sort(key=lambda r: (-r.named, -(r.last_named or 0.0), r.name))
        return [r.name for r in out]

    def _fill_trial(self, wall: float) -> None:
        free = SLOT_SHARES[TRIAL] - len(self.tier(TRIAL))
        if free <= 0:
            return
        for name in self.candidates():
            if free <= 0:
                break
            if self.similar(name, name) is None:
                continue                      # not encoded yet: the worker is on it
            near = self._near(name)
            if near is not None and self.resolve(near) != name:
                # BRIEF 702f: the near-text join is held to the same rules.
                out = self.try_join(near, name, rule="near_text",
                                    cos=round(float(self.similar(name, near) or 0.0), 4))
                if out == "joined" or (out == "wait" and self.can_judge):
                    continue
            if self.can_judge:
                settled = self._judge_join(name, wall)
                if settled != "trial":
                    continue
            self._move(self.records[name], TRIAL, wall)
            free -= 1

    # ---- the nightly's rebuild --------------------------------------

    def apply_standing(self, names: Iterable[str], *, built: str | None = None) -> None:
        """The nightly's standing set replaces the tier. The only place it
        changes. BRIEF 702e: it joins nothing (a standing row's `joins`, from
        before 702e, is not read)."""
        wall = self._wall()
        want = {n for n in (clean_name(x) for x in names) if n}
        for rec in self.records.values():
            if rec.tier == STANDING and rec.name not in want:
                self._move(rec, None, wall)
        for n in sorted(want)[:SLOT_SHARES[STANDING]]:
            rec = self.records.get(n) or self.records.setdefault(
                n, NameRecord(name=n, source="standing", first_at=wall))
            self._move(rec, STANDING, wall)
        self.standing_built = built

    # ---- the row ----------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        wall = self._wall()
        listed = self.listed()
        tiers = {t: {n: self.records[n].evidence(wall) for n in self.tier(t)} for t in TIERS}
        changes = [c for c in self.changes if c[0] >= wall - CHANGES_WINDOW_S]
        return {
            "at": _iso(wall), "size": len(listed), "slots": SLOTS, "shares": dict(SLOT_SHARES),
            "tiers": tiers, "aliases": dict(self.aliases),
            #: BRIEF 702e: every join with its rule and evidence, and Tier B's
            #: word on each pair it was asked (never asked twice).
            "joins": [dict(j) for j in self.joins],
            "judgements": {k: dict(v) for k, v in self.judgements.items()},
            #: BRIEF 702f revision (A): the one-way kind verdicts, `[specific,
            #: general]`: a relation, never an alias.
            "relations": self.relations(),
            #: BRIEF 702f (1): 702e's verdicts, kept and never read.
            "judgements_pre_702f": {k: dict(v) for k, v in self.judgements_pre_702f.items()},
            "changes_last_hour": len(changes),
            "changes": [[_iso(w), n, what] for w, n, what in changes[-50:]],
            "standing_built": self.standing_built,
            #: The nightly's input: every name with a confirmed hour today.
            "day": {r.name: {"hours": len(r.hours), "confirmations": r.confirmations,
                             "tier": r.tier}
                    for r in self.records.values() if r.hours},
            "book": [r.as_row() for r in self.records.values()
                     if r.tier is not None or r.named or r.tried],
        }

    def restore(self, row: Mapping[str, Any]) -> int:
        """A restart carries the book (the state row), never re-tries the room."""
        n = 0
        for raw in row.get("book") or ():
            if not isinstance(raw, Mapping) or not clean_name(raw.get("name")):
                continue
            rec = NameRecord(name=str(raw["name"]))
            for k, v in raw.items():
                if hasattr(rec, k):
                    setattr(rec, k, v)
            if rec.tier not in (*TIERS, None):
                rec.tier = None
            self.records[rec.name] = rec
            n += 1
        self.aliases.update({str(k): str(v) for k, v in (row.get("aliases") or {}).items()})
        # BRIEF 702f (3): the fixed aliases are fixed whatever the row says,
        # and a fixed keep is never an alias.
        self.aliases.update(FIXED_ALIASES)
        for keep in FIXED_KEEPS:
            self.aliases.pop(keep, None)
        # BRIEF 702e: a row's `pending_joins` (pre-702e) is not read: the
        # nightly joins nothing, and no pair is held for it.
        self.joins = [dict(j) for j in row.get("joins") or () if isinstance(j, Mapping)]
        self._refused = {(str(j.get("alias")), str(j.get("keep")),
                          tuple(sorted(str(x) for x in j.get("blocked_by") or ())),
                          str(j.get("why")))
                         for j in self.joins if j.get("state") == "refused"}
        # BRIEF 702f (1): a verdict made under 702e's question is kept as a
        # row (rule `pre_702f`) and never read; an unjoin's stays.
        self.judgements, self.judgements_pre_702f = {}, {
            str(k): dict(v) for k, v in (row.get("judgements_pre_702f") or {}).items()
            if isinstance(v, Mapping)}
        for k, v in (row.get("judgements") or {}).items():
            if not isinstance(v, Mapping):
                continue
            if v.get("by") == "unjoin" or v.get("question") == KIND_QUESTION:
                self.judgements[str(k)] = dict(v)
            else:
                self.judgements_pre_702f[str(k)] = {**v, "rule": "pre_702f"}
        self.standing_built = row.get("standing_built")
        return n


class NameJudge:
    """BRIEF 702e (2): Tier B's judgement of two names' TEXT -- no image, no
    place -- through the client the gist already uses (`gist.TierBClient.
    complete`, the 721 JUDGING sampling row, its own deadline).

    BRIEF 702f (1): THE QUESTION IS "IS EVERY A A KIND OF B?", ASKED IN BOTH
    DIRECTIONS (two calls). 702e asked "do both names name the same kind of
    thing?", and Tier B said yes to microphone / microphone arm, monitor /
    monitor arm, lamp shade / desk lamp: true of a family, false of a kind.
    Exactly one yes is `kind` (the yes side is the `specific` name); neither
    is `different`; both is `mutual` (two words for one kind, which no
    judgement joins). Each reply is validated at this boundary: exactly one of
    `JUDGE_REPLIES`, else `ValueError` (a refused reply is a failed ask)."""

    SYSTEM = ("You judge names from a robot's list of the objects it looks for. "
              "Reply with exactly one word: YES or NO.")

    def __init__(self, client: Any) -> None:
        self.client = client
        self.asked = self.refused = 0

    @staticmethod
    def messages(first: str, second: str) -> list[dict[str, str]]:
        """The question in ONE direction: is every `first` a kind of `second`?"""
        return [{"role": "system", "content": NameJudge.SYSTEM},
                {"role": "user", "content": (
                    f'Is every "{first}" a kind of "{second}"? Answer YES only if '
                    f'anything correctly called "{first}" is also correctly called '
                    f'"{second}" (an oak is a kind of tree; a mountain bike is a kind '
                    "of bicycle). Answer NO if it is a part of one (a wheel is not a "
                    "kind of car), if it holds, carries or plays one or is held or "
                    "played by one (a vase is not a kind of flower; a cassette is not "
                    "a kind of cassette player), if it is a sibling of the same family "
                    "(a cat is not a kind of dog), or if it only goes with one (a "
                    "bookend is not a kind of book). Reply YES or NO.")}]

    def _one(self, first: str, second: str) -> str:
        self.asked += 1
        text, _usage, _finish = self.client.complete(self.messages(first, second))
        word = str(text or "").strip().strip(".!\"'` ").upper()
        if word not in JUDGE_REPLIES:
            self.refused += 1
            raise ValueError(f"the name judgement replied outside {JUDGE_REPLIES}: "
                             f"{str(text)[:40]!r}")
        return word

    def ask(self, first: str, second: str) -> dict[str, Any]:
        """`{verdict: kind|different|mutual, general, specific, replies,
        question}`."""
        ab, ba = self._one(first, second), self._one(second, first)
        replies = {f"{first} < {second}": ab, f"{second} < {first}": ba}
        out: dict[str, Any] = {"replies": replies, "question": KIND_QUESTION,
                               "general": None, "specific": None}
        if ab == "YES" and ba == "YES":
            out["verdict"] = MUTUAL
        elif ab == "YES":
            out.update(verdict=KIND, specific=first, general=second)
        elif ba == "YES":
            out.update(verdict=KIND, specific=second, general=first)
        else:
            out["verdict"] = DIFFERENT
        return out

    def describe(self) -> dict[str, Any]:
        return {"asked": self.asked, "refused": self.refused, "question": KIND_QUESTION}


def exchange(book: TierBook, worker: VocabularyWorker) -> None:
    """BRIEF 702e: between ticks, the worker's answers go into the book and the
    book's open pairs go to the worker. Pure Python; the call is the worker's."""
    for result in worker.take_judged():
        book.judged(result)
    book.can_judge = worker.judge is not None
    worker.want_judged(book.to_judge())


class VocabularyWorker:
    """The off-tick half: the looks, the standing row, the encoder, the row.

    `pump()` is one pass (the tests call it directly); `start()` runs it every
    `POLL_S` on a daemon thread. The stage only calls `take()`, which hands
    back the newest look names and standing row it has read, and `encode`
    requests go onto a set the next pass drains.
    """

    def __init__(self, store: Any, cache: Any, *, encoder_factory: Callable[[], Any] | None = None,
                 writer: str = "perception.objects", poll_s: float = POLL_S,
                 judge: NameJudge | None = None) -> None:
        self.store = store
        #: BRIEF 702e: the Tier B name judgement, or None (nothing is asked).
        self.judge = judge
        self._to_judge: dict[str, tuple[str, str, float]] = {}
        self._judged: list[dict[str, Any]] = []
        self.cache = cache
        self.encoder_factory = encoder_factory
        self.encoder: Any = None
        self.encoder_error: str | None = None
        self.writer = writer
        self.poll_s = float(poll_s)
        self._lock = threading.Lock()
        self._wanted: set[str] = set()
        self._looks: list[list[str]] = []
        self._standing: dict[str, Any] | None = None
        self._standing_seen: str | None = None
        self._snapshot: dict[str, Any] | None = None
        self.cursor: int | None = None
        self.reads = self.encoded = self.errors = 0
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- the stage's side -------------------------------------------

    def want(self, names: Iterable[str]) -> None:
        missing = self.cache.missing(list(names))
        if missing:
            with self._lock:
                fresh = not set(missing) <= self._wanted
                self._wanted.update(missing)
            if fresh:
                self._wake.set()

    def take(self) -> tuple[list[list[str]], dict[str, Any] | None]:
        with self._lock:
            looks, self._looks = self._looks, []
            standing, self._standing = self._standing, None
        return looks, standing

    def want_judged(self, pairs: Iterable[tuple[str, str, float]]) -> None:
        fresh = False
        with self._lock:
            for first, second, cos in pairs:
                key = pair_key(first, second)
                if key not in self._to_judge:
                    self._to_judge[key] = (first, second, cos)
                    fresh = True
        if fresh:
            self._wake.set()

    def take_judged(self) -> list[dict[str, Any]]:
        with self._lock:
            out, self._judged = self._judged, []
        return out

    def publish(self, snapshot: dict[str, Any]) -> None:
        with self._lock:
            self._snapshot = snapshot

    # ---- the worker's side ------------------------------------------

    def read_state(self) -> dict[str, Any] | None:
        getter = getattr(self.store, "get", None)
        if not callable(getter):
            return None
        try:
            row = getter("state", VOCAB_STATE_KEY)
        except Exception:  # noqa: BLE001
            return None
        payload = row.get("json") if isinstance(row, dict) else None
        return payload if isinstance(payload, dict) else None

    def _read_looks(self) -> None:
        query = getattr(self.store, "query", None)
        if not callable(query):
            return
        if self.cursor is None:
            rows = query("ledger", {"source": "appraiser", "event": LOOK_EVENT},
                         "id desc", 1) or []
            self.cursor = int(rows[0].get("id") or 0) if rows else 0
            rows = list(reversed(rows))
        else:
            rows = query("ledger", {"source": "appraiser", "event": LOOK_EVENT,
                                    "id": {">": self.cursor}}, "id asc", 50) or []
        for row in rows:
            self.cursor = max(self.cursor or 0, int(row.get("id") or 0))
            payload = row.get("json")
            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except ValueError:
                    continue
            names = payload.get(LOOK_OBJECTS) if isinstance(payload, dict) else None
            if isinstance(names, list) and names:
                with self._lock:
                    self._looks.append([n for n in names if isinstance(n, str)])
                self.want([n for n in (clean_name(x) for x in names) if n])
        self.reads += 1

    def _read_standing(self) -> None:
        getter = getattr(self.store, "get", None)
        if not callable(getter):
            return
        row = getter("state", STANDING_STATE_KEY)
        payload = row.get("json") if isinstance(row, dict) else None
        if isinstance(payload, dict) and payload.get("at") != self._standing_seen:
            self._standing_seen = payload.get("at")
            with self._lock:
                self._standing = payload
            self.want([n for n in (clean_name(x) for x in payload.get("names") or ()) if n])

    def _encode(self) -> None:
        with self._lock:
            wanted, self._wanted = sorted(self._wanted), set()
        wanted = self.cache.missing(wanted)
        if not wanted:
            return
        if self.encoder is None and self.encoder_factory is not None:
            try:
                self.encoder = self.encoder_factory()
            except Exception as exc:  # noqa: BLE001 -- an encoder that will not build IS the record
                self.encoder_error = f"{type(exc).__name__}: {exc}"
                self.encoder_factory = None
                log.warning("perception.vocabulary: the text encoder did not build: %s", exc)
        if self.encoder is None:
            return
        feats = self.encoder.encode(wanted)
        self.cache.put(wanted, feats)
        self.encoded += len(wanted)
        try:
            self.cache.save()
        except Exception:  # noqa: BLE001
            log.warning("perception.vocabulary: the feature cache could not be saved",
                        exc_info=True)

    def _judge(self) -> None:
        """Each open pair asked once, on this thread (never the tick's)."""
        with self._lock:
            todo, self._to_judge = list(self._to_judge.values()), {}
        for first, second, cos in todo:
            if self.judge is None:
                return
            try:
                out = {"pair": [first, second], "cos": cos, **self.judge.ask(first, second)}
            except Exception as exc:  # noqa: BLE001 -- a failed ask is asked again later
                log.warning("perception.vocabulary: the name judgement of %r/%r failed: %s",
                            first, second, exc)
                out = {"pair": [first, second], "failed": f"{type(exc).__name__}"}
            with self._lock:
                self._judged.append(out)

    def _write(self) -> None:
        with self._lock:
            snap = self._snapshot
        setter = getattr(self.store, "set", None)
        if snap is None or not callable(setter):
            return
        setter("state", VOCAB_STATE_KEY, {"json": snap}, writer=self.writer)

    def pump(self) -> None:
        for step in (self._read_looks, self._read_standing, self._encode, self._judge,
                     self._write):
            if self._stop.is_set():
                # A closed worker reads nothing more: its owner may close the
                # store the moment `close()` returns.
                return
            try:
                step()
            except Exception:  # noqa: BLE001 -- one failed read costs one pass
                self.errors += 1
                log.warning("perception.vocabulary: %s failed", step.__name__, exc_info=True)

    def start(self) -> None:
        if self._thread is not None:
            return

        def run() -> None:
            while not self._stop.is_set():
                self.pump()
                # A wanted name wakes the pass at once (702: a new list is
                # detecting about 0.5 s later); otherwise once a POLL_S.
                self._wake.wait(self.poll_s)
                self._wake.clear()

        self._thread = threading.Thread(target=run, name="perception-vocabulary", daemon=True)
        self._thread.start()

    def kick(self) -> None:
        """Encode now (a new name is waiting); the thread's next pass also would."""
        try:
            self._encode()
        except Exception:  # noqa: BLE001
            self.errors += 1

    def close(self) -> None:
        """Stop the reader and WAIT for it, so nothing reads the store after.

        Setting the flag alone let a pass already in flight run on against a
        store its owner closed next, and a stage built without its close
        polled on for the life of the process (the 731+732 derive: two
        WARNINGs a minute in whatever test was running). The join is bounded
        by `CLOSE_JOIN_S`, so a slow Tier B judgement cannot hold a stop.
        """
        self._stop.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(CLOSE_JOIN_S)
        if self.encoder is not None:
            self.encoder.close()

    def describe(self) -> dict[str, Any]:
        return {"poll_s": self.poll_s, "cursor": self.cursor, "reads": self.reads,
                "encoded": self.encoded, "errors": self.errors,
                "cached": len(self.cache), "encoder_error": self.encoder_error,
                "judge": self.judge.describe() if self.judge is not None else None,
                "encoder": (self.encoder.describe() if self.encoder is not None
                            and hasattr(self.encoder, "describe") else None)}


def cosine(cache: Any) -> Callable[[str, str], float | None]:
    """`TierBook.similar` over a `FeatureCache`."""

    def similar(a: str, b: str) -> float | None:
        fa, fb = cache.get(a), cache.get(b)
        if fa is None or fb is None:
            return None
        na = math.sqrt(float((fa * fa).sum()))
        nb = math.sqrt(float((fb * fb).sum()))
        if na == 0 or nb == 0:
            return None
        return float((fa * fb).sum()) / (na * nb)

    return similar


__all__ = [
    "CONFIRM_SCORE", "DIFFERENT", "FIXED_KEEPS", "JOIN_REFUSED_EVENT", "JUDGE_COS",
    "JUDGE_REPLIES", "KIND", "KIND_QUESTION", "MAX_LOOK_OBJECTS", "MUTUAL", "NEAR_TEXT_COS",
    "PROMOTE_TICKS", "RECENT", "RECENT_HOLD_TICKS", "RETRY_BASE_S",
    "FIXED_ALIASES", "RETRY_COST_HALF_LIFE_S", "SLOTS", "SLOT_SHARES", "STANDING",
    "STANDING_ENTER_HOURS",
    "STANDING_KEEP_HOURS", "TIERS", "TRIAL", "TRIAL_TICKS", "NameRecord", "TierBook",
    "NameJudge", "VocabularyWorker", "clean_name", "cosine", "exchange", "pair_key",
    "label_of",
]
