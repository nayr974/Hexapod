"""The enrolment gallery, and what this box actually holds. Task 31 Part B.1.

THE MATCH RULE IS A CARRY. `docs/rules/perception.md` section 2, "Gallery
match" (`config.py:25`, `31-33`; `gallery.py:193-215`):

    cosine `>= MATCH_THRESHOLD 0.4` names the frame; score = mean of top-
    `SCORE_TOPK = 3` sims per person

with the reason "Top-K mean is more robust than max against a single outlier
embedding in the gallery" (`gallery.py:197-201`). Both numbers are below,
verbatim, and the brief asks for them by name.

ONE THING IN THAT ROW COULD NOT BE DONE, AND IT IS RECORDED RATHER THAN FUDGED.
Section 2's "Strict entry" row carries the 0.40 floor with the note "carry;
**re-measure the 0.40 floor on the new embedder**". There is no new embedder:
rules 11 names AdaFace IR-101 MS1MV2 and that is exactly what `embed_faces.py`
runs, from the author's own MS1MV2 weights -- the same network in the same
embedding space, moved from CoreML/CPU to TensorRT. What changed is the runtime,
not the model, so the threshold is not re-derived; what a runtime change *can*
move is numerics, and that is measurable and was measured (the TensorRT-vs-CUDA
EP cosine agreement is in the results file). Re-measuring the floor itself needs
a gallery of real faces with known labels, and this box has none -- see below --
so it is an open item for Phase 7's enrolment tool and is listed as one.

WHAT THE STORE HELD WHEN THIS FILE WAS WRITTEN, AND WHAT CHANGED ON 2026-09-12.
Slice 1's brief said "the enrolment set is whatever the store already holds
(`entities` of kind person with embeddings, if any; otherwise identity is
anonymous for this slice and enrolment is Phase 7's tool). ... Do not invent an
enrolment path", and what the store held was nothing usable:

  * `entities` held four rows, two of kind `person` -- `person:ryan` and
    `person:unknown-2` -- and **both were written by `bench.11.partD.fixture`**.
    They are task 11's test fixtures, they carry x/y/z/yaw and confidence and
    nothing resembling a face, and `entities` had no embedding column at all.
  * the `embeddings` table is a sqlite-vec `vec0` virtual table declared
    `FLOAT[384]`, and `store.md:78` says what goes in it: "`text`,
    `source_table`, `source_id`, `embedding` (**bge-small**, 384 floats)",
    written "only by the brain's recall module" (`store.md:576`). A 512-d face
    vector cannot be stored there -- the width is wrong by construction, not
    merely unused. That is still true and is why 0011 exists.

**Task 32 changed the first bullet.** Migration `0011_face_prototypes.sql`
(Part A.1) added `face_prototypes` and `entities.face_person_id`, and Part A.2
made `load_gallery` actually read them -- until then this function was called
with **no query callable at all** (`faces_stage.py:175`, `load_gallery()`), so
the gallery was empty by construction on every run and the store was never even
asked. It is asked now, through `tick.build_stages`.

What has NOT changed is that nobody is named. A bank under `anon:<pid>` is the
anonymous ledger's and is not a gallery entry; only a person row carrying a
`label` is, and a label is put there by task 32 Part B's `enrol_face` tool or
Phase 7's console, never by perception. So `NO_ENROLMENT` still stands today and
still says why -- a different why.
"""

from __future__ import annotations

import base64
import copy
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

log = logging.getLogger(__name__)

#: rules 2, "Gallery match" (`config.py:25`): cosine `>= 0.4` names the frame.
#: CARRY.
MATCH_THRESHOLD = 0.4

#: rules 2, same row (`config.py:31-33`): score is the mean of the top-3
#: similarities for that person. CARRY.
SCORE_TOPK = 3

# ---------------------------------------------------------------- task 237
# THE BANDS A LOSING VOTE IS COUNTED IN, AND WHY THEY LIVE HERE.
#
# `MATCH_THRESHOLD` is the top edge and it is READ, not re-typed: a band table
# that spelled 0.4 a second time could drift off the refusal it is a census of,
# and then "how many votes came close" would be a distribution against a bar
# the matcher is not using. `row_keys.BELOW_BAND_KEYS` declares the row
# spellings and `tests/rules/test_perception_losing_vote.py` pins the two
# equal -- the same reader-and-writer-share-the-constant arrangement as
# `track.YAW_BUCKET_NAMES` against `row_keys.YAW_DIST_BUCKET_KEYS`.
#
# THE LOWEST BAND IS OPEN AT THE BOTTOM AND THAT IS NOT A ROUNDING. A cosine
# between two unit vectors runs to -1, so `< 0.2` means `(-inf, 0.2)` and a
# face that scores -0.3 against every bank lands in it. A band table whose
# first bucket read `0.0-0.2` would silently drop every negative score, and a
# dropped score is exactly the absence this task exists to end.
#
# NOTHING CAN LAND ABOVE THE TOP EDGE: a score at or over `MATCH_THRESHOLD`
# cleared the bar and is not a losing vote at all. The partition is therefore
# closed over the losing region, and `votes_lost` equals the sum of the three
# bands plus `votes_lost_no_candidate` (the gallery had no bank to score at
# all), which is asserted rather than assumed.
BELOW_BAND_EDGES: tuple[float, float, float] = (0.2, 0.3, MATCH_THRESHOLD)

#: One name per band, in the same order, each the right edge it is open below.
BELOW_BAND_NAMES: tuple[str, ...] = ("lt_020", "020_030", "030_040")


def below_band(score: float) -> str:
    """Which band a sub-threshold score falls in. The ONE classifier.

    Raises on a score at or above `MATCH_THRESHOLD`, because such a score is
    not a losing vote and a classifier that quietly answered "030_040" for a
    winner would put cleared votes in the refusal census -- the band table
    would then read as a distribution of near misses and be a mix of two
    populations. The only caller passes a score it has already seen `match`
    refuse.
    """
    for edge, name in zip(BELOW_BAND_EDGES, BELOW_BAND_NAMES, strict=True):
        if score < edge:
            return name
    raise ValueError(
        f"{score!r} is not below MATCH_THRESHOLD {MATCH_THRESHOLD}: a score "
        "that cleared the bar is not a losing vote")


@dataclass(frozen=True)
class Match:
    """A named face. `score` is the top-K mean, not the best single cosine."""

    label: str
    key: str
    score: float
    best: float
    n_compared: int
    #: TASK 112 C.13: HOW FAR CLEAR OF THE NEXT IDENTITY THIS MATCH WAS.
    #:
    #: `score` alone cannot tell a confident naming from a coin toss between two
    #: people, and Ryan's reading of the false ids -- "either my face in
    #: different lighting or a hallucination of background detail or a picture on
    #: the wall" -- is a question about exactly that: a picture on the wall that
    #: scores 0.45 against him and 0.44 against somebody else is not the same
    #: event as one that scores 0.45 against him and 0.10 against everyone else.
    #: Nobody can reason about `MATCH_THRESHOLD` without it.
    #:
    #: It is the gap to the best score of a DIFFERENT LABEL, not of a different
    #: key: one person may hold several banks (`_labels` maps key -> label, and
    #: `id:Ryan` plus his `anon:` banks are one identity), and a gap to his own
    #: second bank would read as ambiguity where there is none.
    #:
    #: **The runner-up is taken BEFORE the threshold filter**, because a second
    #: place below 0.4 is precisely the close call this field exists to show; a
    #: gap measured only against other candidates that also cleared the bar
    #: would be blind to the ambiguous case. `None` means there was no other
    #: label to compare with at all -- a one-person gallery -- which is not a
    #: gap of zero and not a gap of infinity.
    gap: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"label": self.label, "key": self.key,
                "score": round(self.score, 4), "best": round(self.best, 4),
                "n": self.n_compared,
                "gap": None if self.gap is None else round(self.gap, 4)}


@dataclass(frozen=True)
class MatchOutcome:
    """ONE GALLERY READ, INCLUDING THE VOTE THAT LOST. TASK 237.

    `Gallery.match` built `by_label` for EVERY candidate before the threshold
    filter -- its own comment says so -- and then returned `None` and threw the
    map away when nothing cleared `MATCH_THRESHOLD`. So the number that says
    how close a refusal came was computed on every losing frame and discarded
    on every one of them. On 2026-10-19 the robot followed Ryan as an
    unrecognised person for 26 min 52 s with his bank intact, the gallery
    loaded and the room lit, and "how far below 0.4 was his face" has no answer
    anywhere in the store (results 231 section 4, whose mechanism is open for
    want of exactly this number).

    This is that number, carried out of the one function that computes it.

    `match` is what `Gallery.match` has always returned and is unchanged.

    `best_below` is the best top-K mean that did NOT clear the bar, and it is
    filled ONLY ON A LOSING VOTE (`match is None`). On a win the winner's own
    `score` and `gap` already say how the frame was decided, and a
    `best_below` beside them would be a second quantity under a name a reader
    would take for the first.

    `below_gap` MIRRORS `Match.gap` EXACTLY, one rung down: the distance from
    `best_below` to the best score of a DIFFERENT LABEL, and `None` when there
    was no other label to compare with at all -- a one-label gallery. `None`
    and 0.0 are different readings and are not collapsed: 0.0 is a dead heat
    between two people's banks, both refused, and `None` is a gallery that
    holds one person.

    **NO LABEL AND NO KEY, AND THAT IS A PRIVACY REQUIREMENT AND NOT A STYLE
    NOTE** (brief 237 step 1). A near miss against a named person is that
    person's name beside a stranger's face, published on a row that goes to
    the ledger and the roster. The winner's `id:` key rides on `Match` as it
    always has; the loser's identity is not published, is not counted under a
    name, and does not reach a log line.
    """

    match: Match | None = None
    best_below: float | None = None
    below_gap: float | None = None


class Gallery:
    """Enrolled people, each with one or more L2-normalised 512-d vectors."""

    def __init__(self, people: dict[str, Any] | None = None,
                 labels: dict[str, str] | None = None,
                 *, pids: dict[str, str] | None = None,
                 retired: dict[str, str] | None = None,
                 last_seen: dict[str, str] | None = None,
                 provenance: dict[str, Any] | None = None) -> None:
        self._people = dict(people or {})
        self._labels = dict(labels or {})
        #: TASK 36 PART D.1: retired entity key -> `entities.merged_into`, the
        #: key of the row that survived. Read out of the SAME `entities` query
        #: the join below already runs -- the loop already looked at
        #: `merged_into` to skip the row and threw the pointer away -- so the
        #: write path gets the tombstone for no extra query and on the same
        #: 60 s `FaceStage.reload_gallery` refresh as everything else here.
        #: Perception never writes this column (it is deliberately absent from
        #: `acl.PERCEPTION`); it only reads it.
        self._retired = {str(k): str(v) for k, v in (retired or {}).items() if v}
        #: TASK 35 PART C.1: entity key -> the `face_person_id` on that row.
        #: The bank never moves off `anon:<pid>` (migration 0012's decision 2),
        #: so this is the store's own answer to "which pid is this named
        #: person's bank keyed by" -- and therefore which pid a re-minted one
        #: has to be merged INTO. Perception never writes it; it only reads it.
        self._pids = dict(pids or {})
        #: TASK 36 PART G.1: label -> `entities.last_seen`, the ISO wall stamp.
        #: See `load_gallery`. Read once at load and never updated here: the
        #: live map is `people.PeopleModel.identity_last_seen`, which this only
        #: SEEDS, so that a fresh process does not mistake its first sighting
        #: for a return from infinity.
        self._last_seen = {str(k): str(v) for k, v in (last_seen or {}).items() if v}
        self.provenance = dict(provenance or {})

    @property
    def last_seen(self) -> dict[str, str]:
        """`label -> the ISO wall stamp on that name's row`. A copy."""
        return dict(self._last_seen)

    def pid_for(self, label: str) -> str | None:
        """The canonical pid of a NAMED person, or None.

        Task 35 Part C.1. `id:Ryan.face_person_id` is `450ed9`, so `450ed9` is
        the one bank Ryan is allowed to have; a track that the gallery names
        Ryan while carrying `7e02e9` is a re-mint of the same face and the two
        banks have to become one. Matched case-insensitively because the label
        is the same string `Track.label` carries from `Match.label`, and a
        gallery with two rows for one name is exactly the state this rule
        exists to stop -- so the FIRST row, in key order, wins, and the tie is
        resolved the same way on every tick rather than by dict order.
        """
        want = str(label).strip().casefold()
        for key in sorted(self._pids):
            if str(self._labels.get(key, "")).strip().casefold() == want:
                return self._pids[key] or None
        return None

    @property
    def retired(self) -> dict[str, str]:
        """The tombstones this gallery was loaded with. A copy: a caller that
        mutated it would change what the writer resolves to."""
        return dict(self._retired)

    def canonical_key(self, key: str) -> str:
        """TASK 36 PART D.1: the `entities` row a write for `key` belongs on.

        THE ROWS THAT MADE THIS A METHOD (results 35, W.8). The task 35 Part
        C.2 repair retired `anon:450ed9` into `id:Ryan`, and then

            SELECT ts FROM ledger WHERE source='perception'
              AND json_extract(json,'$.event')='person.enter'
              AND json_extract(json,'$.key')='anon:450ed9'

        returned eight rows between 20:52:21.067Z and 21:20:18.185Z, against a
        row whose `merged_into` was already `id:Ryan` and whose `last_seen`
        kept advancing. A track is born at the anonymous key and migrates to
        the named one, and nothing on the write path asked whether the row it
        was about to touch had been retired. The tombstone was a tombstone to
        the READER (`persons_store.load` skips retired banks,
        `retired_banks_skipped` 4) and invisible to the writer.

        THE WALK IS BOUNDED AND THE BOUND IS NOT DECORATION. `merged_into` is
        written by `brain/tools/enrolment.py` and by a one-time repair script,
        neither of which promises a single hop: a pid retired into a pid that
        is later retired into a name is two. Nothing either writer can do
        makes a cycle, but this runs inside the tick's publish stage, and a
        resolver that looped on a hand-edited table would take the tick with
        it -- so the visited set ends the walk and the last key stands.

        A key with no tombstone -- which is every key on a healthy table --
        resolves to itself, so a `Gallery` built with no `retired` map (a
        replay, a box with no store socket, every caller that predates this)
        behaves exactly as it did before.
        """
        current = str(key)
        seen = {current}
        while True:
            nxt = self._retired.get(current)
            if not nxt or nxt in seen:
                return current
            seen.add(nxt)
            current = nxt

    def __len__(self) -> int:
        return len(self._people)

    @property
    def is_empty(self) -> bool:
        return not self._people

    def keys(self) -> list[str]:
        return list(self._people)

    def match(self, embedding) -> Match | None:
        """The best person at or above the threshold, or None.

        THE CONTRACT IS UNCHANGED AND THAT IS DELIBERATE (task 237). Every
        caller that only wants the naming -- nine test call sites and the one
        production reader before this task -- reads this method and reads it
        exactly as before. The work moved down one level into `match_detail`,
        which is where the losing vote's number now comes out; this is the
        thin projection of that answer, so there is ONE scoring loop and no
        caller can be served a second derivation of it.
        """
        return self.match_detail(embedding).match

    def match_detail(self, embedding) -> MatchOutcome:
        """The whole of one gallery read: the naming AND the refusal's number.

        Cosine is a dot product here because both sides are unit vectors
        (`embed_faces.l2_normalise`, and rules 11's "512-d L2-normalized").

        TASK 237, AND THE ONLY CHANGE IS WHAT LEAVES THE FUNCTION. The loop is
        byte-for-byte the loop that was here: `by_label` was already built for
        EVERY candidate BEFORE the threshold filter, for `Match.gap`'s sake,
        and the `return None` below it already held the losing best score in a
        local that went out of scope. Nothing new is computed and no extra
        vector arithmetic is done -- the number was always here and was always
        thrown away. See `MatchOutcome` for what is published and what is NOT.
        """
        import numpy as np

        if self.is_empty:
            #: An empty gallery scored nothing, so there is no best-below to
            #: report. ABSENT, not a score, and not a band: a 0.0 here would
            #: be counted in `lt_020` and read as "his face scored very badly"
            #: on a box that holds no banks at all.
            return MatchOutcome()
        query = np.asarray(embedding, dtype=np.float32).reshape(-1)
        best: Match | None = None
        #: The best score per LABEL, every candidate, BEFORE the threshold
        #: filter -- see `Match.gap`. Scoring is already done for each key, so
        #: this adds a dict write per bank and no vector arithmetic.
        by_label: dict[str, float] = {}
        for key, bank in self._people.items():
            sims = np.asarray(bank, dtype=np.float32).reshape(-1, query.shape[0]) @ query
            if sims.size == 0:
                continue
            top = np.sort(sims)[::-1][:SCORE_TOPK]
            score = float(top.mean())
            label = self._labels.get(key, key)
            if score > by_label.get(label, float("-inf")):
                by_label[label] = score
            if score < MATCH_THRESHOLD:
                continue
            if best is None or score > best.score:
                best = Match(label=label, key=key, score=score,
                             best=float(sims.max()), n_compared=int(sims.size))
        if best is None:
            #: THE LINE THIS TASK EXISTS FOR. `by_label` is right here, with
            #: the losing best score in it, and until task 237 the next
            #: statement was `return None`.
            if not by_label:
                #: Banks there were, and not one of them could be scored --
                #: every `sims.size == 0`. Again ABSENT and not a zero.
                return MatchOutcome()
            ranked = sorted(by_label.values(), reverse=True)
            #: `below_gap` is `None` for a one-LABEL gallery, matching
            #: `Match.gap`'s own rule: one person may hold several banks and a
            #: gap to his own second bank would read as ambiguity where there
            #: is none, so the comparison is between labels and a single label
            #: has nothing to compare against.
            return MatchOutcome(
                None, ranked[0],
                None if len(ranked) < 2 else ranked[0] - ranked[1])
        others = [v for k, v in by_label.items() if k != best.label]
        return MatchOutcome(
            replace(best, gap=None if not others else best.score - max(others)))

    def describe(self) -> dict[str, Any]:
        return {
            "people": len(self._people),
            "vectors": sum(len(v) for v in self._people.values()),
            "match_threshold": MATCH_THRESHOLD,
            "score_topk": SCORE_TOPK,
            **self.provenance,
        }


#: What `load_gallery` reports when the store holds no NAMED faces. Kept as a
#: constant so the ledger row, the tests and the results file quote one string.
#:
#: REWRITTEN IN TASK 32 PART A.2, BECAUSE THE FIRST SENTENCE OF IT STOPPED
#: BEING TRUE. It used to read "`entities` has no embedding column ... and the
#: `embeddings` vec0 table is FLOAT[384] ... which cannot hold a 512-d face
#: vector", and that was the accurate description of a store with no migration
#: 0011. `face_prototypes` now exists and this function reads it. What is left
#: of the old reason is only the part that is still true: nobody has been named
#: yet, and an unnamed bank must NOT become a gallery entry (see below).
NO_ENROLMENT = (
    "no enrolled faces: migration 0011 gave the store `face_prototypes` and the "
    "anonymous ledger fills it, but a bank becomes a GALLERY entry only when an "
    "`entities` person row carries a label -- naming is task 32 Part B's "
    "`enrol_face` tool and Phase 7's console, never perception's own act. Until "
    "someone is named, identity stays anonymous and every face is a pid. (The "
    "`embeddings` vec0 table is still FLOAT[384] bge-small text vectors written "
    "only by the brain's recall module and still cannot hold a 512-d face "
    "vector; that is why 0011 exists.)"
)

#: One person's bank is `persons.K_PROTOTYPES` rows, and `load_gallery` asks for
#: at most 500 people, so this is the ceiling on the prototype read. Spelled as
#: a product so it moves with either number.
_PROTOTYPE_LIMIT = 500 * 12


def _as_vector(raw: Any):
    """One stored `embedding` -> a 512-d float32 array, or None.

    Three shapes reach here and all three are the same bytes: `bytes` from an
    in-process `Store.query`, `{"$b64": ...}` from a socket reply that nobody
    decoded (`brain/store/server.py`'s wire form), and a plain list of floats
    from a test stub. Little-endian float32 is the column's declared format
    (migration 0011: "512 float32, little-endian: 2048 bytes").
    """
    import numpy as np

    if raw is None:
        return None
    if isinstance(raw, Mapping) and "$b64" in raw:
        raw = base64.b64decode(str(raw["$b64"]))
    if isinstance(raw, (bytes, bytearray, memoryview)):
        buf = bytes(raw)
        if len(buf) % 4:
            return None
        return np.frombuffer(buf, dtype="<f4")
    arr = np.asarray(raw, dtype=np.float32).reshape(-1)
    return arr if arr.size else None


#: BRIEF 824: the two reads `load_gallery` joins (see there). `mind.people`'s
#: `NAMED_PERSON_WHERE` is the same named read, spelled again because
#: perception does not import the mind.
NAMED_PERSON_WHERE: dict[str, Any] = {"kind": "person", "label": {">": ""}}
RETIRED_PERSON_WHERE: dict[str, Any] = {"kind": "person", "merged_into": {">": ""}}
TRACK_KEY_PREFIX = "tr:"


def _person_rows(query: Callable[..., list[dict]]) -> list[dict]:
    """BRIEF 824: the named and the retired person rows, each key once, by id.
    A `tr:` row is a track, never a person (`mind.people.TRACK_KEY_PREFIX`),
    whatever labelled it, so it is not one of the named."""
    found: dict[str, dict] = {}
    for where in (NAMED_PERSON_WHERE, RETIRED_PERSON_WHERE):
        for row in query("entities", where=copy.deepcopy(where)):
            key = str(row.get("key") or row.get("id"))
            if where is NAMED_PERSON_WHERE and key.startswith(TRACK_KEY_PREFIX):
                continue
            found.setdefault(key, row)

    def at(row: dict) -> int:
        try:
            return int(row.get("id") or 0)
        except (TypeError, ValueError):
            return 0

    return sorted(found.values(), key=at)


def load_gallery(query: Callable[..., list[dict]] | None = None) -> Gallery:
    """The NAMED people the store holds, with their banked prototypes.

    Takes the same `query(table, where=, order=, limit=)` callable
    `ingest_head.StoreIdleProbe` takes, so the socket client, an in-process
    `Store` and a test stub all fit.

    TWO QUERIES, AND THE JOIN IS HERE BECAUSE THE STORE NEVER JOINS
    (`Store.query`: "Never joins -- a join is a view"). First the `entities`
    person rows, then one `face_prototypes` read for the keys that survived the
    filter.

    **THE JOIN IS ON THE PID SINCE TASK 34 PART C, not on the entity key.**
    Migration 0012 makes `id:<name>` the key a named person survives under and
    retires the `anon:<pid>` row, but the BANK does not move: every slot is
    written by `persons_store.save` under `person_entity_key(pid)` on its 60 s
    consolidate pass, by the one process that never learns the name. So a
    named row's `face_person_id` is what says where its twelve vectors are,
    and the `person_key == entity key` join is kept beside it for rows named
    before 0012 and for fixtures. Get this wrong in one direction and a named
    person has an empty bank and is never recognised again; get it wrong in
    the other and an anonymous bank reaches `match` and the robot greets
    somebody by the string `anon:5f3a1c`.

    THE FILTER IS THE LABEL, AND IT IS THE WHOLE SAFETY PROPERTY. Only a person
    row with a non-empty `label` becomes a gallery entry. An anonymous bank --
    `anon:<pid>`, which after task 32 Part A.2 is most of the table -- is the
    tracker's business through `persons.AnonLedger` and must never reach
    `Gallery.match`, because a match here sets `Track.label` and `status =
    known` (rules 2), and the label it would set is the key: the robot would
    start greeting people by the string `anon:5f3a1c`. Naming is Part B's tool
    and Phase 7's console; perception proposes the face and never names it.
    """
    provenance: dict[str, Any] = {"source": "store.entities+face_prototypes",
                                  "reason": NO_ENROLMENT}
    people: dict[str, Any] = {}
    labels: dict[str, str] = {}
    pids: dict[str, str] = {}
    #: Task 36 Part D.1: retired key -> the survivor's key, for the write path.
    retired: dict[str, str] = {}
    #: TASK 36 PART G.1: `label -> entities.last_seen`, the ISO wall stamp on
    #: the named row. Carried out of a join that already runs and already reads
    #: this column and throws it away. It is the ONLY per-identity last-seen
    #: this system persists -- the anonymous ledger's is per PID and never
    #: learns a name (rules 5: perception proposes the face and never names
    #: it) -- and without it a fresh process cannot tell "I have never seen
    #: this person" from "I saw them a second ago", so the first sighting
    #: after every restart looks like a return from infinity and fires
    #: `arrival:<name>`. Both arrival rows in this store's life are that, and
    #: since the wake transport went live at 21:35Z they would be SPOKEN.
    last_seen: dict[str, str] = {}
    if query is None:
        provenance["queried"] = False
        return Gallery(people, labels, pids=pids, retired=retired,
                       last_seen=last_seen, provenance=provenance)

    try:
        #: BRIEF 824: THE ROWS THIS JOIN USES, EVERY ONE. It read the 500
        #: OLDEST person rows (`id asc`), and on gx10-1 12-05 there were 1,375:
        #: a person named after the 500th stranger (id:Siddhang, row 998) had
        #: no row here, so no bank and no face. What the loop below uses is a
        #: named row (its label, pid, bank, last_seen) and a retired one (its
        #: forwarding pointer); a live stranger's row it skips. So: the named
        #: rows by migration 0032's `entities_person_label` (`label > ''`, a
        #: SEARCH of what it returns), the retired ones by their pointer, no
        #: limit, one list in row order with each key once.
        rows = _person_rows(query)
    except Exception as exc:  # noqa: BLE001 -- an unreachable store is not an empty one
        provenance["queried"] = False
        provenance["error"] = f"{type(exc).__name__}: {exc}"
        log.warning("perception.gallery: entities query failed: %s", exc)
        return Gallery(people, labels, pids=pids, retired=retired,
                       last_seen=last_seen, provenance=provenance)

    provenance["queried"] = True
    provenance["person_rows"] = len(rows)
    provenance["writers"] = sorted({str(r.get("writer")) for r in rows})
    named: dict[str, str] = {}
    #: Task 34 Part C: `person_key -> the named entity key whose bank it is`.
    #: The bank never moves -- `persons_store.save` writes every slot under
    #: `person_entity_key(pid)` (`anon:<pid>`) on its 60 s pass and never
    #: learns the name -- so the JOIN moves instead. A named row's
    #: `face_person_id` is the pid, `anon:<pid>` is where its twelve slots
    #: are, and this maps one back to the other. The identity entry
    #: (`key -> key`) is kept beside it, because a row named BEFORE migration
    #: 0012 carries its own bank under its own key and must go on matching.
    owners: dict[str, str] = {}
    merged = 0
    for row in rows:
        key = str(row.get("key") or row.get("id"))
        # A retired row (migration 0012): the person is somewhere else in this
        # same result set. Skipped outright -- its label is already cleared,
        # so this is belt and braces, and it is the line that says why.
        into = str(row.get("merged_into") or "").strip()
        if into:
            merged += 1
            # TASK 36 PART D.1: and the pointer is KEPT, not only counted.
            # This loop is the one place in perception that reads the whole
            # person table, so it is the cheapest place in the process to
            # learn which rows are closed -- and `Gallery` is already handed
            # to `RoomStage` through `FaceStage`, which is the writer.
            retired[key] = into
            continue
        label = str(row.get("label") or "").strip()
        if label:
            named[key] = label
            owners[key] = key
            # Task 36 Part G.1: one field out of the row already in hand.
            seen_at = str(row.get("last_seen") or "").strip()
            if seen_at:
                last_seen[label] = seen_at
            pid = str(row.get("face_person_id") or "").strip()
            if pid:
                owners[f"anon:{pid}"] = key
                # Task 35 Part C.1: carried out of the join so the tick can ask
                # "which pid is this name's bank" without a second query.
                pids[key] = pid
        # The pre-0011 shape, kept because a test stub and any hand-written
        # fixture may still carry it: vectors on the entity row itself.
        inline = row.get("embeddings") or row.get("embedding")
        if inline and label:
            people[key] = (inline if isinstance(inline[0], (list, tuple))
                           else [inline])
            labels[key] = label
    provenance["named_rows"] = len(named)
    provenance["merged_rows"] = merged
    provenance["retired_rows"] = len(retired)

    banks: dict[str, list[Any]] = {}
    if owners:
        try:
            protos = query("face_prototypes", where={"person_key": sorted(owners)},
                           order="person_key asc, prototype_index asc",
                           limit=_PROTOTYPE_LIMIT)
        except Exception as exc:  # noqa: BLE001 -- same rule as above
            provenance["error"] = f"{type(exc).__name__}: {exc}"
            log.warning("perception.gallery: face_prototypes query failed: %s", exc)
            protos = []
        provenance["prototype_rows"] = len(protos)
        for row in protos:
            vector = _as_vector(row.get("embedding"))
            if vector is None:
                continue
            owner = owners.get(str(row.get("person_key")))
            if owner is None:  # pragma: no cover - the query asked for these keys
                continue
            banks.setdefault(owner, []).append(vector)
    for key, bank in banks.items():
        people[key] = bank
        labels[key] = named.get(key, key)
    if people:
        provenance["reason"] = "loaded from store.entities + face_prototypes"
        provenance["vectors"] = sum(len(v) for v in people.values())
    return Gallery(people, labels, pids=pids, retired=retired,
                   last_seen=last_seen, provenance=provenance)


__all__ = [
    "MATCH_THRESHOLD", "NO_ENROLMENT", "SCORE_TOPK", "Gallery", "Match",
    "load_gallery",
]
