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
    dvd/cd at 0.945, is two (`bench/702b/raw/parity.json`). And two listed
    names the detector FLIPS between on one box (a box whose best IoU >= 0.5
    match on the next tick carries the other name, 702's own definition) on
    `FLIP_TICKS` = 3 ticks are joined under the one it confirms best, the
    other kept as an alias: 702's s labelled its rocket both "toy airplane"
    and "model rocket" with 10 of its 12 flips on that one object, every
    other pair at most once.
  * The standing set changes only at its daily rebuild: a join that would
    remove a standing name is held as `pending` for the nightly.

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
FLIP_TICKS = 3
FLIP_IOU = 0.5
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
            "left_at", "hours", "aliases")}


def _iso(wall: float | None) -> str | None:
    if wall is None:
        return None
    return (_dt.datetime.fromtimestamp(wall, _dt.UTC).isoformat(timespec="seconds")
            .replace("+00:00", "Z"))


def _iou(a, b) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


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
        #: Joins that would move a standing name, held for the nightly.
        self.pending: list[list[str]] = []
        self.flips: dict[tuple[str, str], int] = {}
        self._prev: list[tuple[str, tuple[float, float, float, float]]] = []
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
            n = self.resolve(n)
            rec = self.records.get(n)
            if rec is None:
                rec = self.records[n] = NameRecord(name=n, source=source, first_at=wall)
                new.append(n)
            rec.named += 1
            rec.last_named = wall
        return new

    # ---- the detector's evidence ------------------------------------

    def observe(self, detections: Iterable[Any], listed: list[str]) -> None:
        """One detector tick over `listed`. A miss counts only for a listed name."""
        wall = self._wall()
        hits: dict[str, float] = {}
        boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        for d in detections:
            name = getattr(d, "raw_label", None) or getattr(d, "label", "")
            score = float(getattr(d, "score", 0.0))
            boxes.append((name, tuple(d.bbox)))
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
        self._count_flips(boxes, set(listed))
        self._prev = boxes

    def _count_flips(self, boxes, listed: set[str]) -> None:
        for name, box in self._prev:
            best, best_iou = None, 0.0
            for other, obox in boxes:
                v = _iou(box, obox)
                if v > best_iou:
                    best, best_iou = other, v
            if (best is not None and best != name and best_iou >= FLIP_IOU
                    and name in listed and best in listed):
                key = (min(name, best), max(name, best))
                self.flips[key] = self.flips.get(key, 0) + 1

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
        self._join_flips(wall)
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

    def join(self, keep: str, alias: str) -> None:
        """`alias` becomes a spelling of `keep`, and leaves the list."""
        wall = self._wall()
        a = self.records.get(alias)
        k = self.records.get(keep)
        if k is None or keep == alias or self.resolve(keep) == alias:
            # BRIEF 702b (d): a join that would make a cycle with an entry
            # already in the table (a fixed alias `monitor` -> `screen` and
            # a proposed `screen`) joins nothing.
            return
        self.aliases[alias] = keep
        if alias not in k.aliases:
            k.aliases.append(alias)
        if a is not None:
            k.aliases += [x for x in a.aliases if x not in k.aliases and x != keep]
            for x in a.aliases:
                self.aliases[x] = keep
            self._move(a, None, wall)
            self.changes.append((wall, alias, f"=>{keep}"))

    def _join_flips(self, wall: float) -> None:
        for (a, b), n in list(self.flips.items()):
            if n < FLIP_TICKS:
                continue
            ra, rb = self.records.get(a), self.records.get(b)
            if ra is None or rb is None or ra.tier is None or rb.tier is None:
                del self.flips[(a, b)]
                continue
            keep, alias = ((ra, rb) if (ra.confirmations, ra.best_score)
                           >= (rb.confirmations, rb.best_score) else (rb, ra))
            if alias.tier == STANDING:
                # The standing set changes only at its rebuild: two standing
                # names wait for the nightly; a standing name is never the
                # alias of a name from a faster tier.
                if keep.tier == STANDING:
                    if [keep.name, alias.name] not in self.pending:
                        self.pending.append([keep.name, alias.name])
                    del self.flips[(a, b)]
                    continue
                keep, alias = alias, keep
            self.join(keep.name, alias.name)
            del self.flips[(a, b)]

    def _near(self, name: str) -> str | None:
        for other in self.listed():
            if other == name:
                continue
            cos = self.similar(name, other)
            if cos is not None and cos >= NEAR_TEXT_COS:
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
                self.join(near, name)
                continue
            self._move(self.records[name], TRIAL, wall)
            free -= 1

    # ---- the nightly's rebuild --------------------------------------

    def apply_standing(self, names: Iterable[str], *, built: str | None = None,
                       joins: Iterable[Iterable[str]] = ()) -> None:
        """The nightly's standing set replaces the tier. The only place it changes."""
        wall = self._wall()
        for pair in joins:
            keep, alias = list(pair)[:2]
            if keep in self.records:
                self.join(keep, alias)
        self.pending = [p for p in self.pending if p[1] not in self.aliases]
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
            "tiers": tiers, "aliases": dict(self.aliases), "pending_joins": list(self.pending),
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
        self.pending = [list(p) for p in row.get("pending_joins") or ()]
        self.standing_built = row.get("standing_built")
        return n


class VocabularyWorker:
    """The off-tick half: the looks, the standing row, the encoder, the row.

    `pump()` is one pass (the tests call it directly); `start()` runs it every
    `POLL_S` on a daemon thread. The stage only calls `take()`, which hands
    back the newest look names and standing row it has read, and `encode`
    requests go onto a set the next pass drains.
    """

    def __init__(self, store: Any, cache: Any, *, encoder_factory: Callable[[], Any] | None = None,
                 writer: str = "perception.objects", poll_s: float = POLL_S) -> None:
        self.store = store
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

    def _write(self) -> None:
        with self._lock:
            snap = self._snapshot
        setter = getattr(self.store, "set", None)
        if snap is None or not callable(setter):
            return
        setter("state", VOCAB_STATE_KEY, {"json": snap}, writer=self.writer)

    def pump(self) -> None:
        for step in (self._read_looks, self._read_standing, self._encode, self._write):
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
        self._stop.set()
        self._wake.set()
        if self.encoder is not None:
            self.encoder.close()

    def describe(self) -> dict[str, Any]:
        return {"poll_s": self.poll_s, "cursor": self.cursor, "reads": self.reads,
                "encoded": self.encoded, "errors": self.errors,
                "cached": len(self.cache), "encoder_error": self.encoder_error,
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
    "CONFIRM_SCORE", "FLIP_IOU", "FLIP_TICKS", "MAX_LOOK_OBJECTS", "NEAR_TEXT_COS",
    "PROMOTE_TICKS", "RECENT", "RECENT_HOLD_TICKS", "RETRY_BASE_S",
    "FIXED_ALIASES", "RETRY_COST_HALF_LIFE_S", "SLOTS", "SLOT_SHARES", "STANDING",
    "STANDING_ENTER_HOURS",
    "STANDING_KEEP_HOURS", "TIERS", "TRIAL", "TRIAL_TICKS", "NameRecord", "TierBook",
    "VocabularyWorker", "clean_name", "cosine",
    "label_of",
]
