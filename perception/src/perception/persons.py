"""The anonymous ledger: who a person is when nobody knows their name.
Task 31 Part B.2, against `docs/rules/perception.md` section 5.

WHY IT EXISTS, IN THE SOURCE'S OWN WORDS (section 5, `persons.py:4-6`,
2026-07-05):

    "The face tracker churns hard (**589 track births/day, 77 % die
     `identifying`**), so anything keyed on a track id starves the moment a
     still person's bbox shifts"

and so this ledger is "keyed on AdaFace embeddings only: **track ids appear
nowhere in it**" (`persons.py:6-7`). That principle is carried literally: the
only thing that crosses this module's boundary is a 512-d vector and a little
crop metadata. `TrackManager`'s ids are the caller's business.

WHAT THAT BUYS THIS SLICE, BEYOND TIDINESS. Two of Part B.2's other decisions
lean on it and would be worse without it:

  * `track.NoCameraMotion` -- losing LK compensation forks tracks through a
    head pan, and section 4 complains that "the brief fork still costs a wake
    cycle". It does not, here: the wake is keyed on the **pid**, and a forked
    track re-assigns to the same pid on its first embedded frame.
  * The empty gallery (B.1.7: the store holds no face embeddings, so every
    face votes `None`). Without this ledger, every person in the room would be
    an interchangeable "unknown" and the 20 s dwell wake would fire per track
    fragment -- "the old **56-wakes/day** per-fragment spam" (section 5).

ONE CONSTANT HERE IS A SEED, NOT A MEASUREMENT, AND IT IS LABELLED AS ONE.
`ANON_THETA` is marked **re-derive** in section 5 and caveat 13 says why it
cannot be done here. See the constant.

CORRECTED 2026-09-25 (task 111 A.3): it WAS measured, the next day, in results
36 Part F, and the answer was that no bar separates the populations -- "not a
tuning waiting to happen". The paragraph above is kept as the 2026-09-12 state;
the constant's own comment carries the measurement, the ruling and its citation.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

# ======================================================================
# section 5's constants
# ======================================================================

#: **CARRIED AS AN UNTUNED SEED, AND SAID SO.** rules 5, "`ANON_THETA`"
#: (`persons.py:40-42`, `86-92`): `0.48`, the assignment bar against the best
#: prototype (**max, not top-k**), with the recorded reason:
#:
#:     "Oracle-seeded ... 0.48 is the seed until a post-deploy tuning session
#:      posts the measured theta. **Working bracket 0.38-0.5**"
#:
#: and the port note "re-derive: never tuned (commit body: 'tuning session
#: after ~1h')". Caveat 13 repeats it: "**`ANON_THETA = 0.48` was never
#: tuned**", and notes the session scheduled for 2026-07-05 "after ~1h" never
#: posted a value -- `EMBEDDINGS_LOG_ENABLED` is still on by default, still
#: writing the ~1.2 GB/day of face embeddings it was collecting *for* that
#: session.
#:
#: IT CANNOT BE TUNED ON THIS SLICE. Tuning theta means choosing the operating
#: point of a same-person/different-person cosine distribution, which needs
#: **labelled faces**: the same person's crops marked as the same person. This
#: box has none -- `gallery.NO_ENROLMENT` -- and Part C.3's recorded sequences
#: are unlabelled JPEGs. So the seed is carried verbatim, the bracket is
#: carried with it as `ANON_THETA_BRACKET`, and this is an open item, not a
#: derived number. Nothing here should be read as a measurement.
#:
#: CORRECTED 2026-09-25 (task 111 A.3). EVERYTHING ABOVE IS THE 2026-09-12
#: STATE AND THE QUESTION IT LEAVES OPEN WAS ANSWERED THE NEXT DAY. The
#: distribution WAS measured -- `docs/results/36-phase-4-close-out.md` Part F,
#: at 2026-09-13T21:57:46Z, on a frozen copy of the live table
#: (`~/bench-archive/36/hexapod-36f-20260913T2157Z.db`, sha256
#: `e96479ac...`, 58,474,496 B) because the live one was moving under the
#: read; script `bench/36/gx10-1/cosine_distribution.py`, report
#: `36f-cosine-distribution.json`. The labels did not come from a labelling
#: session: they came from Ryan's own enrolled bank (his canonical twelve) and
#: from the repair's own merge decisions, which is why "there is no labelled
#: set on this box" was true of the method assumed and not of the question.
#:
#: WHAT IT FOUND (F.2, best SINGLE cosine, the quantity this constant is on --
#: F.1 is worth reading first, since `gallery.MATCH_THRESHOLD` 0.4 is a top-3
#: MEAN and is not this number): within his own bank, leave-one-out, n 12, min
#: **0.4215** -- already below this bar; his re-mints, n 34, p50 0.4230; the
#: deleted phantoms, n 68, p50 0.1528. And F.3: **no bar separates the
#: populations.** At 0.40, 15 of 68 phantoms match him; at 0.55 and 0.60, none
#: do and 26 then 28 of his own 34 re-mints are refused. Every bar is wrong in
#: one direction or the other.
#:
#: SO THE RULING, `docs/results/36-phase-4-close-out.md:1359`, is that 0.48 is
#: **"not a tuning waiting to happen: a number the evidence does not support
#: changing"**. The value below is unchanged, and it is no longer waiting on a
#: session: it is waiting on a different embedder or a crop-quality gate,
#: because F.4 found the re-mint population bimodal and half of it is not a
#: threshold problem at all (`anon:968b92`, n 5, p50 0.277 -- the embedder was
#: looking at a hand over his face, and no bar rescues a vector that is not of
#: the thing it is meant to be of).
#:
#: NOT CHANGED HERE, AND NAMED SO IT IS NOT MISSED: `AnonLedger.describe()`'s
#: `theta_is` string still says "an UNTUNED SEED ... this box has none
#: (gallery.NO_ENROLMENT)". It is a runtime field, not a comment; the arm that
#: pins it is `tests/rules/test_perception_tracker.py`'s
#: `test_theta_is_carried_as_an_untuned_seed_inside_its_recorded_bracket`
#: (`:1007-1014`, the `theta_is` assertion on `:1014`), and the store now holds
#: one enrolment, so its second clause is false as well. Task 111 Part A is the
#: comments; that string is a code change and is left for whoever takes it.
#:
#: **THE PIN IS NAMED AND NOT ONLY NUMBERED, BECAUSE THIS CITATION HAS ALREADY
#: ROTTED ONCE** (274 step 6). It read `:598-604`, and that was EXACTLY this
#: arm's body when it was written at 64b52429 on 2026-09-25 -- so it was RIGHT
#: WHEN WRITTEN AND MOVED BY A LATER COMMIT, the file having since gained 410
#: lines above it. `:598-604` is now the attention-debounce arm, which asserts
#: nothing about `theta_is` at all: a citation that still resolves and is no
#: longer true, which is the variety only a re-read at merge time catches. A NAME
#: needs no re-read: the function name survives every edit that renumbers the
#: file, which is why it leads here and the numbers sit beside it.
ANON_THETA = 0.48

#: rules 5, same row: the working bracket the source recorded around the seed.
#: Kept as data so the tuning session has the range it starts from and so a
#: test can pin that the live value is inside it.
ANON_THETA_BRACKET = (0.38, 0.5)

#: rules 5, "`ANON_THETA_PRE`" (`persons.py:43-46`): `theta - 0.08 = 0.40` for
#: provisional clustering, "so a birthing person's own frames stick together
#: before its bank exists". CARRY -- **as the offset**, so it follows theta
#: when the tuning session moves it.
ANON_THETA_PRE_OFFSET = 0.08
ANON_THETA_PRE = ANON_THETA - ANON_THETA_PRE_OFFSET

#: rules 5, "Hysteresis" (`persons.py:47-50`, `231-233`): a person matched
#: within `1.5 s` is preferred at `theta - 0.05`, "so a boundary face doesn't
#: flap between assign & mint". CARRY, again as an offset.
#: TASK 113 B.4 (Ryan, 2026-09-28): **UNCHANGED AT 1.5 s, AND THAT IS A
#: MEASURED ANSWER TO HIS TENSION, NOT AN OMISSION.**
#:
#: His words: "hold face evidence longer yes, but there is a tension with
#: responsive action when somebody who was not present approaches the robot."
#: The proposal was to lengthen this to match the hold. The look-alike table in
#: `tests/rules/churn_sequences.py::stranger_table` says not to:
#:
#:     window   a different face at cos 0.43-0.47, arriving this long after
#:              one left:      0.5 s   1.0 s   2.0 s   5 s   30 s   120 s  290 s
#:       1.5 s                 JOINED  JOINED  new     new   new    new    new
#:      10.0 s                 JOINED  JOINED  JOINED  JOINED new   new    new
#:      60.0 s                 JOINED  JOINED  JOINED  JOINED JOINED new   new
#:     300.0 s                 JOINED  JOINED  JOINED  JOINED JOINED JOINED JOINED
#:
#: A stranger "JOINED" inherits the departed person's pid: not minted, not
#: greeted, no arrival wake. That is precisely the responsiveness he means, and
#: the exposure is exactly the window's own length -- a window of W seconds joins
#: any look-alike arriving within W seconds of a departure.
#:
#: **THE LENIENT BAR IS SYMMETRIC, which is why this cannot be tuned away.** It
#: lowers theta to `theta - ANON_HYSTERESIS_OFFSET` for everything; it cannot
#: tell "my face has drifted under this light" from "a different face at the same
#: cosine". Drift tolerance and stranger-joining are ONE quantity, so buying W
#: seconds of the first buys W seconds of the second. 1.5 s is the smallest
#: exposure on offer and today's value; every longer one trades his
#: responsiveness for drift tolerance he did not ask for.
#:
#: What the HOLD buys without this (`PROV_TTL_S` below): a returning face can
#: rejoin at all, at the FULL theta. A look-alike at 0.43 to 0.47 is below theta
#: 0.48, so the hold alone joins no stranger at any distance -- the table's
#: 1.5 s row, every column past 2 s.
ANON_HYSTERESIS_WINDOW_S = 1.5
ANON_HYSTERESIS_OFFSET = 0.05

#: rules 5, "Absorb" (`persons.py:51-55`, `290-321`): learn a prototype only at
#: cos `>= 0.6`; bank `K = 12`, one per (brightness, yaw, roll) bucket, replace
#: the most redundant when full. CARRY. "**match generously, learn
#: conservatively** -- the anti-drift defense".
ABSORB_MIN_COS = 0.6
K_PROTOTYPES = 12

#: rules 5, "Mint" (`persons.py:56-60`, `278-286`, `335-348`): `8` consistent
#: provisional hits within `5.0 s`; the provisional cluster is dropped after
#: `10 s` unseen; **the provisional id becomes the pid**, "so every downstream
#: key ... stays continuous across the mint boundary". CARRY.
MINT_FRAMES = 8
MINT_WINDOW_S = 5.0
#: TASK 113 B.4 (Ryan, 2026-09-28: "hold face evidence longer yes"): **10.0 ->
#: 300.0 s.** The visit's `Person.evidence` is what a returning face is matched
#: against, and at 10 s a face out of view for longer could not rejoin AT ANY
#: COSINE -- its evidence was gone and there was nothing to compare with. A.3
#: measured the ceiling: 100 of 486 lost identities in the store's whole history
#: are inside a 300 s hold.
#:
#: NOTHING NEW IS STORED ON DISK. This is the in-memory visit evidence, never
#: persisted (`persons_store` saves banks, not evidence), so a longer hold costs
#: memory for the length of a visit and no durable record of anybody.
#:
#: THE BAR IT REJOINS AT IS THETA, NOT THE LENIENT ONE. `ANON_HYSTERESIS_WINDOW_S`
#: above decides that and is deliberately NOT lengthened to match: see its note
#: for the look-alike table and why the two constants buy different things.
PROV_TTL_S = 300.0

#: rules 5, "Consolidate and decay" (`persons.py:61-66`, `386-415`): every
#: `60 s`, merge persons with `>= 3` prototype pairs at cos `>= 0.6`; drop
#: persons unseen `14` days. CARRY. "mirrors maybe_embedding_merge".
CONSOLIDATE_EVERY_S = 60.0
#: **PAIRS, over the cross product -- not prototypes.** Task 113 Part A found
#: this is structural rather than a threshold: two banks of size `m` and `n`
#: offer `m * n` pairs, so `m * n >= 3` is a PRECONDITION before the cosine
#: floor below is ever consulted. A bank of 1 and a bank of 2 can never
#: consolidate however well they agree, and on the live store only 38 of 486
#: churn pairs had two banks that could satisfy the count at all -- the
#: most-agreeing pair in the whole table (0.7256, one prototype each) is one
#: of the ones that cannot. **No behaviour change here**; the number is
#: recorded as what it is so the next reader does not take it for a prototype
#: count and conclude the 0.6 floor was the binding constraint.
CONSOLIDATE_MIN_PAIRS = 3
CONSOLIDATE_MIN_COS = 0.6
TTL_DAYS = 14
TTL_S = TTL_DAYS * 86400.0

#: Task 35 Part D: how many expired pids `take_expired` will hold for a caller
#: that has not drained. `PersonsStage` drains on every tick, so on the
#: deployed path this is never reached; it is here because an unbounded list
#: fed by a 14-day sweep is a leak nobody would notice for a fortnight.
EXPIRED_QUEUE_CAP = 1000

#: rules 5, "Dwell" (`persons.py:67-71`, `294-300`): a gap `> 5.0 s` restarts
#: the visit; `> 3600 s` clears `wake_fired`, "so a returning stranger
#: re-greets next week". CARRY.
DWELL_CONTINUOUS_GAP_S = 5.0
ABSENT_RESET_S = 3600.0

#: rules 5, "One wake per person" (`persons.py:72`, `359-369`;
#: `presence.py:221`, `1955-1971`): `dwell_s >= 20 s` and `not wake_fired`,
#: **from live tokens only**. CARRY. "Fire ONCE per anon person ... (not per
#: track id -- the old 56-wakes/day per-fragment spam dies)". Caveat 14 records
#: that 20 s itself has no reason beyond the spec line.
#:
#: TASK 35 PART B.2 GIVES IT A SECOND JOB AND DELIBERATELY DOES NOT GIVE IT A
#: SECOND NUMBER: this is also the floor a pid must clear before it LEARNS a
#: prototype. "Banking moves from mint to dwell" -- see `bank_is_open` below.
ANON_WAKE_DWELL_S = 20.0

#: rules 5, "Unknown-arrival mood refractory" (`presence.py:222-230`): one
#: "someone new appeared" nudge per `600 s`, while the wake itself is per pid --
#: "In dim light one still stranger can mint several distinct pids (noisy
#: embedding), each re-firing the surprise nudge". Port note: "carry as a rule
#: **on the mind side**", so the number lives here for one citation and the
#: refractory is not implemented in perception. Recorded, not applied.
UNKNOWN_ARRIVAL_MOOD_REFRACTORY_S = 600.0


@dataclass(frozen=True)
class BankGateArms:
    """TASK 113 B.0.3: `bank_is_open`'s conjunction, with its two arms named.

    WHY THIS TYPE EXISTS AND `bank_is_open` DOES NOT SIMPLY RETURN A PAIR.
    B.0.1 put `absorbs` and `bank_withheld` on the tick row -- the gate saying
    yes and the same gate saying no -- and then had to write into the row's own
    comment that "which of the two is not recorded here". The two arms are not
    one cost: a phantom guard at the mint is paid by a person who is THERE and
    never moves (the dwell arm) and by a person who is there and never faces
    the robot (the attention arm), and Ryan is about to be asked to weigh
    exactly that. So the gate has to say WHICH arm shut it.

    IT IS ONE DECIDER, WHICH IS THE WHOLE POINT OF THE TYPE. The alternative
    was to re-evaluate `attentive` and the dwell at the counter's call site
    beside a `bank_is_open` that evaluates them again -- two places computing
    "is the bank open", which is two answers to one question and the fault
    `body_pose.py:494-496` warns about in its own words. Here each arm is
    computed exactly once, in `bank_gate_arms`, and the conjunction exactly
    once, in `is_open`. `bank_is_open` keeps its name, its signature and its
    `bool` (results 113 quotes it, `docs/rules/perception.md`'s banking row
    cites it, and `bench/113/gx10-1/bank_floors.py:770` asserts its output
    `== (att and dwell >= AWD)`, which a richer return would break) and
    computes nothing itself.

    `__bool__` IS THE SAME ANSWER AS `is_open`, deliberately. A record whose
    truthiness is not its verdict is a trap -- `if arms:` on a dataclass is
    True for every value it can hold, and the mistake reads correctly -- so
    this one's truthiness IS the verdict rather than something a reader has to
    know not to use.
    """

    #: `person.dwell_s(now) >= ANON_WAKE_DWELL_S`: the visit is past rules 5's
    #: dwell floor. False means the face has not been here long enough YET,
    #: which for a person who stays is a delay and not a refusal.
    dwell_ok: bool
    #: rules 3's attention flag as the TRACK computed it (median yaw over
    #: `ATTENTION_WINDOW_S` with hysteresis), not this frame's raw yaw. False
    #: means the face has never once faced the robot inside the window, which
    #: for a person who never turns round is a refusal and not a delay.
    attentive_ok: bool

    @property
    def is_open(self) -> bool:
        """The conjunction, written ONCE in this module."""
        return self.dwell_ok and self.attentive_ok

    def __bool__(self) -> bool:
        return self.is_open


def bank_gate_arms(person: Person, *, attentive: bool, now: float) -> BankGateArms:
    """The bank gate, evaluated arm by arm. THE sole decider; see `BankGateArms`.

    Both arms are evaluated on every call, where `bank_is_open`'s expression
    short-circuited past the dwell when `attentive` was False. `Person.dwell_s`
    is `max(0.0, now - self.visit_start)` and touches nothing, so the verdict is
    unchanged for every input (`a and b` == `b and a` over two pure bools); what
    changes is that the arm that was skipped is now reported.
    """
    return BankGateArms(
        dwell_ok=person.dwell_s(now) >= ANON_WAKE_DWELL_S,
        attentive_ok=bool(attentive),
    )


def bank_is_open(person: Person, *, attentive: bool, now: float) -> bool:
    """TASK 35 PART B.2: may this pid learn a prototype right now?

    THE DEFECT THIS EXISTS FOR (results 34). Eleven anonymous persons were
    minted in a room Ryan had left, 07:17Z-07:37Z, all at image bearings
    21-46 degrees; asked what is there, Ryan said "no, there isn't", then
    "possibly actually, there are two small pieces of art that have a face on
    the wall". `anon:cda8c2` lived 58.7 s, was never seen again, and holds
    **ten prototypes**. A bank is what the gallery matches against, so every
    phantom bank is a standing chance to match a real person to a ghost.

    THE FLOOR IS THE ONE THAT ALREADY EXISTS. rules 5's `ANON_WAKE_DWELL_S`
    already says how long a stranger must be there before the robot is allowed
    to care about them; this asks the same question about the bank, with the
    same number, plus rules 3's attention. A face carried across one head
    glance is neither present for 20 s nor looking at the robot, so it never
    gets a bank -- and, being a picture, it never will.

    `attentive` is the TRACK's flag, not a per-frame yaw test: rules 3 is a
    median over `ATTENTION_WINDOW_S` with `ATTENTION_YAW_HYST` hysteresis
    (`track.Track.update_attention`), which is the rule as written. A raw
    `yaw_ratio <= 0.35` here would be a second, worse answer to the same
    question.

    WHAT THIS DOES **NOT** CHANGE: the absorb rule itself -- cos >= 0.6, K 12,
    one per (brightness, yaw, roll) bucket, evict the most redundant. That is
    still `Person.absorb`, untouched. This is the gate in front of it.

    TASK 113 B.0.3: the body of this function is now `bank_gate_arms`, which
    answers the same question one arm at a time. This is that answer collapsed
    to the `bool` every existing caller already reads; it decides nothing of
    its own, so the gate cannot come apart into two versions of itself.
    """
    return bank_gate_arms(person, attentive=attentive, now=now).is_open


# ======================================================================
# prototype buckets
# ======================================================================
#
# rules 5, "Absorb", records the MECHANISM -- "one per (brightness, yaw, roll)
# bucket" -- and not the edges; the source's bucket boundaries are not in the
# rules file and were not read. Rather than invent three sets of numbers, each
# axis is cut at boundaries the rules file states somewhere else, so every edge
# has a citation:
#
#   brightness  the lighting classes of rules 1, "Lighting hysteresis"
#               (`room_model.py:102`, `1207-1236`): dim < 0.30, normal < 0.65,
#               bright -- on a 0..1 scale, which is what the mean crop luma is
#               divided by 255.
#   yaw         rules 3, "Yaw ratio": "~0.3 at 30 deg, ~0.5 at 45 deg, ~0.8 at
#               60 deg", and rules 4's gate at 0.7. Frontal / oblique / profile.
#   roll        thirds of the carried eye-line gate, `align.MAX_EYE_ROLL_DEG`
#               = 45 deg: level / tilted / far.
#
# The bucket is a diversity key and nothing downstream reads its value, so a
# different cut changes which twelve crops a bank keeps and nothing else.

BRIGHTNESS_EDGES = (0.30, 0.65)     # rules 1, "Lighting hysteresis"
YAW_EDGES = (0.3, 0.5)              # rules 3, "Yaw ratio"
ROLL_EDGES = (15.0, 30.0)           # thirds of align.MAX_EYE_ROLL_DEG


def _band(value: float, edges: Sequence[float]) -> int:
    for i, edge in enumerate(edges):
        if value < edge:
            return i
    return len(edges)


def prototype_bucket(brightness: float | None, yaw_ratio: float,
                     eye_roll_deg: float) -> tuple[int, int, int]:
    """The (brightness, yaw, roll) bucket one crop falls in.

    `brightness` is None when the caller could not measure it; that is its own
    band rather than a guessed value, so a bank built without brightness is
    still diverse in yaw and roll and never pretends to a third axis it does
    not have.
    """
    b = -1 if brightness is None else _band(float(brightness), BRIGHTNESS_EDGES)
    y = _band(abs(float(yaw_ratio)) if yaw_ratio == yaw_ratio else 9.0, YAW_EDGES)
    r = _band(abs(float(eye_roll_deg)), ROLL_EDGES)
    return (b, y, r)


# ======================================================================
# the data
# ======================================================================


@dataclass
class Observation:
    """One embedded face this tick. **No track id** (section 5's principle).

    `key` is the caller's handle for routing the answer back -- `TrackManager`
    passes a track id and immediately forgets it; nothing in this module
    stores, compares or persists it.
    """

    key: str
    embedding: Any
    yaw_ratio: float = 0.0
    eye_roll_deg: float = 0.0
    #: rules 3's attention flag as the TRACK computes it -- the median yaw
    #: ratio over `ATTENTION_WINDOW_S` with `ATTENTION_YAW_HYST` hysteresis,
    #: not this frame's raw yaw. Task 35 Part B.2 reads it in the bank gate
    #: (`bank_gate_arms`, behind `bank_is_open` until task 113 B.0.3) and
    #: **nowhere else**: it gates learning, never matching ("match
    #: generously, learn conservatively" now has a second clause).
    attentive: bool = False
    brightness: float | None = None
    #: The crop's sharpness, `faces_stage.tile_sharpness` -- the Laplacian
    #: variance of the aligned 112x112 tile. Task 32 Part A.2: it is carried on
    #: the prototype it becomes and written to `face_prototypes.quality`, and
    #: **it gates nothing here**. The old service used sharpness as a floor on
    #: whether to save a crop at all (`presence.py:2527-2531`, anon floor 40);
    #: that floor was measured on a differently-sized crop from a different
    #: camera and does not travel, so what is carried is the measure and not
    #: the number.
    quality: float | None = None
    #: TASK 36 PART H.2. The pid the track this observation came from is
    #: already holding an identity under -- `known` on this tick, or
    #: `uncertain` inside its linger (`track.Track.in_identity_linger`). None
    #: when the track carries no identity, which is most faces.
    #:
    #: WHAT IT IS FOR: the ledger must not mint a SECOND pid for a face that
    #: rules 4's association has already put on a track that has one. See
    #: `AnonLedger._assign_one`, where it is read after the match search and
    #: before the clustering -- the two places matter and the docstring there
    #: says why.
    #:
    #: THIS DOES NOT BREAK SECTION 5'S BOUNDARY RULE, AND IT IS WORTH SAYING
    #: WHY. The rule is that "the only thing that crosses this module's
    #: boundary is a 512-d vector and a little crop metadata" -- no track id,
    #: because "anything keyed on a track id starves the moment a still
    #: person's bbox shifts". What crosses here is this module's OWN answer
    #: handed back to it, and a boolean about the face in front of the camera;
    #: neither is a handle on a track and nothing here stores, compares or
    #: persists them.
    identity_pid: str | None = None
    #: True when that track is in its identity LINGER specifically -- it was
    #: `known` and the vote has let go. A lingering track with no pid is a
    #: different answer from a lingering track with one: see `_assign_one`.
    identity_linger: bool = False
    #: TASK 113 B.3, RYAN'S RULING ("Yes.", 2026-09-28): MAY THIS FACE MINT A PID?
    #:
    #: True when the track has reached `unknown_stable` or `known` -- it has been
    #: seen to MOVE (the motion guard gates `unknown_stable` and nothing else,
    #: `track.py:835`) or it is RECOGNISED. False for `identifying`, which is
    #: where a picture on the wall stays for ever.
    #:
    #: WHY THE LEDGER CANNOT DECIDE THIS ITSELF. Section 5's boundary rule lets
    #: only a vector and a little metadata cross, and motion is a property of the
    #: BBOX over time, which is the tracker's and not this module's. So the fact
    #: crosses as a boolean, the same shape and for the same reason as
    #: `identity_pid` (task 36 H.2): this module's answer handed back to it, and
    #: a fact about the face in front of the camera. No track id, nothing stored.
    #:
    #: KEYWORD-ONLY AND WITHOUT A DEFAULT, deliberately. A default would decide
    #: the robot's behaviour for every caller that forgot it -- True silently
    #: restores the phantom mint, False silently stops all minting and reads as
    #: the guard working. "A default that selects a PIPELINE is a fixture, not a
    #: default": every construction site states it, and a site that does not is
    #: a TypeError rather than a silent arm.
    may_mint: bool = field(kw_only=True)
    #: BRIEF 414 (1), ONE FACE, ONE KEY: the identified key this face COINCIDES
    #: WITH, when the frame holds no more persons than it has identified. Set by
    #: `people.PersonsStage.update_stage` (the one object holding the tracks, the
    #: room's census and the ledger) on an observation from a track that carries
    #: no identity of its own while every person in frame is already accounted
    #: for -- the 2026-11-08 07:31-08:00Z shape, where a second track on Ryan's
    #: one face minted 6db657, 4ab6b6, c3ab35 and 52a12b while the census read
    #: "1 in frame, 1 identified". `None` is the old behaviour, unchanged. The
    #: ledger still CLUSTERS the face (so a real second person, the moment the
    #: count says there is one, mints at once rather than eight frames later)
    #: and refuses only the mint, counting it in `anon_suppressed`. A string and
    #: not a track handle, by section 5's boundary rule: this module's own kind
    #: of answer (a roster key) handed back to it.
    coincides_with: str | None = None


@dataclass
class Prototype:
    bucket: tuple[int, int, int]
    vector: Any
    ts: float
    #: The crop's sharpness at the moment it was banked, or None when nothing
    #: measured it (a tile that was never built, a fallback with no cv2, a bank
    #: loaded from a store row written before Part A.2). Never a gate.
    quality: float | None = None


@dataclass
class Person:
    """An anonymous person: a bank of prototypes and a visit.

    TASK 35 PART B.2 SPLITS TWO THINGS THAT USED TO BE ONE LIST, and the split
    is the whole of the fix, so it is worth being exact about which is which.

      `prototypes`  THE BANK. Durable. `persons_store.save` writes these and
                    only these into `face_prototypes`, which is what
                    `gallery.load_gallery` reads and what a labelled person is
                    matched against. Learning into it is gated by
                    `bank_is_open` -- 20 s of dwell and attentive.

      `evidence`    THE LEDGER'S OWN RECOGNITION MEMORY. In-memory only, never
                    written anywhere, dropped `PROV_TTL_S` after the visit
                    ends. It exists for exactly one reason: a pid with no
                    vectors at all cannot be matched, so the same face would
                    re-cluster and re-mint a NEW pid every ~1 s -- a mint storm
                    far worse than the phantoms. It is the provisional
                    cluster's evidence, kept past the mint under the pid it
                    became, and it expires on the provisional cluster's own
                    10 s horizon (rules 5, "Mint").

    So a face carried across one head glance still gets a pid (it cleared
    8-in-5) and still gets no bank, and ten seconds after it stops being seen
    it cannot be matched by anything ever again: no bank, no evidence. The
    row survives for the 14-day sweep and for Part D's crop; the *matching
    surface* is gone, which is the harm the brief names.
    """

    pid: str
    prototypes: list[Prototype] = field(default_factory=list)
    #: See the class docstring. Never persisted, never exported, never a bank.
    evidence: list[Prototype] = field(default_factory=list)
    first_seen: float = 0.0
    last_seen: float = 0.0
    last_matched: float = -1e9
    visit_start: float = 0.0
    observations: int = 0
    wake_fired: bool = False
    wake_fired_at: float | None = None
    #: TASK 210: THE ARRIVAL WAKE'S OWN LATCH, and it is a SECOND pair beside
    #: `wake_fired` rather than a reuse of it.
    #:
    #: Rules 5's "one wake per person" reads as one of each KIND per visit
    #: (the planning session, 2026-10-16). The two wakes are different acts:
    #: `unknown:<pid>:dwell` SPEAKS and asks a stranger their name, and
    #: `arrival:<subject>` ends sleep and says nothing. An arrival that
    #: consumed `wake_fired` would mean no stranger is ever asked their name
    #: again -- results 35 W.4's fault inverted, and worse, because the
    #: symptom would be an absence.
    #:
    #: LATCHED PER PERSON AND NOT PER KEY, which is the whole point: a person
    #: who re-mints, is re-identified, or is reloaded after a restart arrives
    #: under a roster key the room has never seen while being somebody it
    #: already knows, and the three mechanisms that knew this
    #: (`wake_fired`, the `_departed` refractory, the persistence store) are
    #: all keyed on identifiers the arrival wake bypassed. Measured from the
    #: other end by gx10-1: 26 percent of returns are inside 300 s and 1.5
    #: percent of those carry a pid never seen before.
    arrival_wake_fired: bool = False
    arrival_wake_fired_at: float | None = None
    #: When the bank first opened (`bank_is_open`), or None while it is shut.
    #: Carried for the results and the console, and it gates nothing itself.
    banked_at: float | None = None

    def dwell_s(self, now: float) -> float:
        """Seconds of the CURRENT visit. rules 5, "Dwell": a gap > 5.0 s
        restarts it -- the restart happens in `touch`, so this is just the
        elapsed time of the visit in progress."""
        return max(0.0, now - self.visit_start)

    def touch(self, now: float) -> None:
        gap = now - self.last_seen if self.last_seen else 0.0
        if self.last_seen and gap > ABSENT_RESET_S:
            # rules 5: "> 3600 s clears `wake_fired` ... so a returning
            # stranger re-greets next week". TASK 210: the arrival latch
            # clears on the SAME clause and not on one of its own -- the
            # planning session ruled the reset is rules 5's and not the
            # worker's to invent, so there is one absence rule for both kinds.
            self.wake_fired = False
            self.wake_fired_at = None
            self.arrival_wake_fired = False
            self.arrival_wake_fired_at = None
        if not self.last_seen or gap > DWELL_CONTINUOUS_GAP_S:
            self.visit_start = now
        self.last_seen = now
        self.last_matched = now
        self.observations += 1

    def best_cos(self, embedding: Any) -> float:
        """rules 5: the bar is against the best prototype -- **max, not
        top-k**. (The gallery's top-3 mean, rules 2, is a different rule for a
        different bank: an enrolled gallery is curated, a prototype bank is
        self-collected and its outliers are the thing it is defending against.)

        Task 35 Part B.2: the max is over the bank AND the visit's `evidence`,
        because assignment is what keeps one human on one pid and it must not
        wait 20 s for the bank to open. Only the bank is durable, so the
        moment the visit's evidence expires the pid's matching surface is
        whatever it actually earned.
        """
        from .track import cosine

        return max((cosine(embedding, p.vector)
                    for p in (*self.prototypes, *self.evidence)), default=0.0)

    def absorb(self, embedding: Any, bucket: tuple[int, int, int], now: float,
               quality: float | None = None) -> bool:
        """rules 5, "Absorb": learn only at cos >= 0.6, one prototype per
        bucket, `K = 12`, replace the most redundant when full.

        Returns True if the bank changed. The gate is the caller's (`assign`
        checks the cosine, and task 35 Part B.2's `bank_is_open` checks the
        dwell and the attention); this enforces the bank's shape, unchanged.
        """
        changed = _absorb_into(self.prototypes, embedding, bucket, now, quality)
        if changed and self.banked_at is None:
            self.banked_at = now
        return changed

    def remember(self, embedding: Any, bucket: tuple[int, int, int], now: float,
                 quality: float | None = None) -> bool:
        """Task 35 Part B.2: the same shape, into `evidence` instead.

        This is NOT banking. Nothing here is written to `face_prototypes`, is
        read by the gallery, or survives `PROV_TTL_S` past the visit. It is
        what makes a minted pid keep matching itself before -- and whether or
        not -- it ever earns a bank.
        """
        return _absorb_into(self.evidence, embedding, bucket, now, quality)

    def forget_evidence(self) -> int:
        """Drop the visit's recognition memory. Returns how much was dropped."""
        n = len(self.evidence)
        self.evidence = []
        return n

    def as_dict(self, now: float) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "prototypes": len(self.prototypes),
            "evidence": len(self.evidence),
            "banked": self.banked_at is not None,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "last_seen_age_s": round(now - self.last_seen, 3),
            "dwell_s": round(self.dwell_s(now), 3),
            "observations": self.observations,
            "wake_fired": self.wake_fired,
            "arrival_wake_fired": self.arrival_wake_fired,
        }


def _absorb_into(bank: list[Prototype], embedding: Any,
                 bucket: tuple[int, int, int], now: float,
                 quality: float | None = None) -> bool:
    """rules 5, "Absorb", as one function so the bank and the visit's evidence
    cannot drift apart in shape: one per bucket, `K = 12`, replace the most
    redundant when full. Task 35 Part B.2 moved the body here and changed
    nothing in it."""
    for i, p in enumerate(bank):
        if p.bucket == bucket:
            bank[i] = Prototype(bucket, embedding, now, quality)
            return True
    if len(bank) < K_PROTOTYPES:
        bank.append(Prototype(bucket, embedding, now, quality))
        return True
    # Full and this is a new bucket: evict the MOST REDUNDANT prototype -- the
    # one whose nearest neighbour inside the bank is nearest -- which is the
    # "anti-drift defense" read literally: keep the bank spread.
    from .track import cosine

    worst_i, worst_sim = 0, -2.0
    for i, p in enumerate(bank):
        sim = max((cosine(p.vector, q.vector)
                   for j, q in enumerate(bank) if j != i), default=-1.0)
        if sim > worst_sim:
            worst_i, worst_sim = i, sim
    bank[worst_i] = Prototype(bucket, embedding, now, quality)
    return True


@dataclass
class Provisional:
    """A cluster of frames that have not earned a pid yet.

    rules 5, "Mint": its id **becomes** the pid on minting, "so every
    downstream key ... stays continuous across the mint boundary" -- which is
    why it is minted in place rather than allocated fresh, and why
    `unknown_count` counts un-minted clusters as people.
    """

    prov_id: str
    #: `(embedding, bucket, ts, quality)`. `quality` joined the tuple in task 32
    #: Part A.2 so a prototype minted out of a cluster carries the sharpness of
    #: the crop it came from, exactly as one absorbed into a live bank does.
    vectors: list[tuple[Any, tuple[int, int, int], float, float | None]] = field(
        default_factory=list)
    first_hit: float = 0.0
    last_hit: float = 0.0

    @property
    def hits(self) -> int:
        return len(self.vectors)

    def best_cos(self, embedding: Any) -> float:
        from .track import cosine

        return max((cosine(embedding, v) for v, _b, _t, _q in self.vectors), default=0.0)


@dataclass
class Wake:
    """One `unknown:<pid>:dwell` wake, waiting to be delivered.

    rules 7 owns the vocabulary and the transport ("re-derive: the plan's wake
    goes through the store or socket"); delivery is Part B.3's. This is the
    decision, which is section 5's and therefore this slice's.
    """

    pid: str
    dwell_s: float
    at: float

    @property
    def kind(self) -> str:
        return f"unknown:{self.pid}:dwell"


# ======================================================================
# the ledger
# ======================================================================


class AnonLedger:
    """Embeddings in, stable person ids out. rules 5, end to end."""

    def __init__(self, *, theta: float = ANON_THETA, now: float | None = None,
                 on_consolidate: Callable[[float], None] | None = None) -> None:
        self.theta = theta
        self.persons: dict[str, Person] = {}
        self.provisional: dict[str, Provisional] = {}
        self._live_tokens: set[str] = set()
        # SEEDED, NOT ZERO, WHEN THE CALLER KNOWS THE CLOCK. `now` is
        # `time.monotonic()` -- the box's uptime, a number in the thousands --
        # so a `_last_consolidate` of 0.0 makes `_maybe_consolidate` fire on
        # the FIRST tick of every run. That was harmless while consolidate only
        # merged an empty person table; task 32 Part A.2 hangs the save of the
        # whole bank off the same pass, and a run that saves on tick 1 writes
        # the ledger it has just loaded straight back over itself before it has
        # seen a face. `None` keeps the old behaviour for the callers that do
        # not hold a clock (every existing test).
        self._last_consolidate = 0.0 if now is None else float(now)
        #: Called after each 60 s pass with the pass's `now`. Task 32 Part A.2
        #: hangs `persons_store.LedgerStore.save` here: rules 5's "consolidate
        #: every 60 s" and the brief's "saved on the 60 s consolidate pass" are
        #: the same pass, and a second timer would be a second answer to "when
        #: is the bank durable".
        self.on_consolidate = on_consolidate
        self.minted = 0
        self.assignments = 0
        self.absorbs = 0
        #: TASK 237: of those gate openings, how many APPENDED A NEW SLOT.
        #: `absorbs` alone cannot say: `_absorb_into` replaces an existing
        #: bucket's slot in place and that is a change but not an append, and
        #: a fixture run measured 60 gate opens against ONE append. The
        #: DIFFERENCE between the two is every in-place replacement, which is
        #: the "slots turned over completely" reading results 231 section 4
        #: could only guess at, for one integer and no ledger rows.
        self.bank_appends = 0
        self.consolidates = 0
        #: Task 35 Part B.2: observations that passed the cos 0.6 absorb bar
        #: and were NOT banked because the dwell/attention gate was shut. The
        #: number the results quote to say how much banking the floor stopped.
        #:
        #: TASK 113 B.0.3 KEEPS THIS AS THE TOTAL and splits it three ways
        #: below, so nothing that already reads this number changes meaning.
        self.bank_withheld = 0
        #: TASK 113 B.0.3, THE THREE ARMS OF THAT ONE "NO", AND THEY ARE
        #: DISJOINT: `bank_is_open` is a conjunction, one shut gate is one
        #: withholding, and a `no` closed by both arms is NAMED
        #: (`bank_withheld_both`), never counted twice. Exactly one of the
        #: three is incremented beside every increment of `bank_withheld`, so
        #:
        #:     bank_withheld_dwell + bank_withheld_attention
        #:         + bank_withheld_both == bank_withheld
        #:
        #: for the life of the process. That one identity is what catches a
        #: double count, a missing case and a counter wired to the wrong
        #: branch; three separate per-arm counts do not.
        #:
        #: WHY THE SPLIT IS WORTH A COUNTER EACH. The two arms are two
        #: different costs of the same guard, and Part B asks Ryan to weigh
        #: them: a face withheld on the DWELL is a person the bank will learn
        #: as soon as they stay (a delay, paid in the first 20 s of every
        #: visit), and a face withheld on ATTENTION is a person the bank may
        #: never learn at all (a refusal, paid by someone who does not face
        #: the robot). results 113 A.3 could not tell them apart from history
        #: at all -- `attentive` is durable nowhere, so `bank_floors.py`'s
        #: bankability table has a column reading UNMEASURABLE rather than a
        #: number -- and these three close that for every tick from the next
        #: perception publish on.
        self.bank_withheld_dwell = 0
        self.bank_withheld_attention = 0
        self.bank_withheld_both = 0
        self.evidence_expired = 0
        #: TASK 113 B.0.2: one record per mint, drained by `PersonsStage` each
        #: tick, which is the only object that also holds the track and can say
        #: what its status was. Never read by anything that decides.
        self.mints: list[dict[str, Any]] = []
        #: TASK 237: ONE ENTRY PER BANKING DECISION -- the row results 231
        #: section 4 needed and did not have.
        #:
        #: THE MEASUREMENT THAT NOTE EXISTS FOR was a 12-vector bank built
        #: while Ryan sat in front of the robot, under a `person_key` whose
        #: entity row is `merged_into` ANOTHER NAMED PERSON. It was read out
        #: of the store by census, after the fact, and could only be stated as
        #: a correlation: "gx10-1 has NOT read the path that chooses which
        #: bank a prototype is appended to". That path is `_assign_one`'s
        #: absorb branch, it is the only one that appends to a durable bank,
        #: and until now it wrote NOTHING -- so which pid a new prototype went
        #: under, and at what cosine, was recoverable only by reconstruction.
        #:
        #: DRAINED BY THE STAGE, EXACTLY LIKE `mints`. This module knows the
        #: pid and the cosine and must not know more: rules 5's principle is
        #: that "the only thing that crosses this module's boundary is a 512-d
        #: vector and a little crop metadata", and an entity KEY is not that.
        #: `people.PersonsStage._banked_rows` joins each entry to the track
        #: holding that pid, which is where keys and rungs live, and emits the
        #: `person.bank_append` event. Cleared by the drain, not here.
        self.banked: list[dict[str, Any]] = []
        #: TASK 35 PART C.1: `retired pid -> {into, at, absorbed, refused}`.
        #: A pid that resolved to a labelled person and was folded into that
        #: person's one bank. Kept for the life of the process, published in
        #: `persons_store`'s state row, and read back by `LedgerStore.load` --
        #: which is what makes a merge STAY merged across a restart without
        #: the store growing a `delete` (`persons_store`'s header).
        self.merged: dict[str, dict[str, Any]] = {}
        self.merges = 0
        #: TASK 35 PART D: pids the 14-day sweep has dropped since the last
        #: `take_expired`, and the count for the life of the process.
        #:
        #: The sweep used to delete a row and say nothing, which was fine while
        #: nothing outside this module owned anything keyed on a pid. Part D
        #: writes a crop under `<pid>/` on every mint and has to delete it when
        #: the row goes, so the sweep has to be able to say which rows went.
        #: A LIST AND NOT A CALLBACK: `consolidate` is called from inside
        #: `assign_tick`, a callback would run a filesystem delete inside the
        #: tick's hot path, and this module's boundary rule ("the only thing
        #: that crosses is a 512-d vector and a little crop metadata") means it
        #: must not learn what a crop is. `people.PersonsStage` drains it.
        self._expired: list[str] = []
        self.expirations = 0
        #: TASK 35 PART G.2: dwell wakes refused because the pid was bound to
        #: a labelled person on the tick they came due. Counted rather than
        #: silently dropped, so the tick report can say the gate is doing
        #: something (`describe()`); nothing reads it as a gate.
        self.wakes_withheld_labelled = 0
        #: TASK 36 PART H. The three the linger produces, each one an event
        #: that used to be a mint, a bank or a wake:
        #:   `identity_pid_kept`    an observation that matched NO person and
        #:                          came from a track already carrying an
        #:                          identity, answered with that track's own
        #:                          pid instead of being clustered. THIS IS THE
        #:                          ONE THAT COUNTS THE DEFECT: every one of
        #:                          them is a step towards a re-mint that did
        #:                          not happen. Zero on a healthy tick, because
        #:                          a face that matches its own bank never
        #:                          reaches the clause.
        #:   `linger_unassigned`    a track in its linger with no live pid: no
        #:                          answer at all, and again no mint.
        #:   `wakes_withheld_lingering`  a dwell wake refused because the pid's
        #:                          track is in its linger (H.3), beside G.2's
        #:                          labelled refusal and counted apart from it
        #:                          so the two rules can be told apart in a row.
        self.identity_pid_kept = 0
        self.linger_unassigned = 0
        #: TASK 113 B.3: mints refused because the track had not moved and was
        #: not recognised. The number that prices Ryan's ruling after the fact:
        #: a real person who waits appears here once and then mints, a picture on
        #: the wall appears here on every tick of its life and never mints.
        self.mint_withheld = 0
        self.wakes_withheld_lingering = 0
        #: BRIEF 414 (2): A PHANTOM CANDIDATE IS NAMED. A cluster that reached
        #: the mint (eight frames in five seconds, allowed to mint) while its
        #: observation `coincides_with` an identified key. `anon_suppressed`
        #: counts CANDIDATES, once per provisional cluster, so the morning read
        #: sees a rate of would-be ids and not ticks; `anon_suppressed_ticks`
        #: counts every refused tick beside it; `anon_suppressed_by` is the
        #: identified key each candidate coincided with (`{"id:Ryan": 3}`).
        self.anon_suppressed = 0
        self.anon_suppressed_ticks = 0
        self.anon_suppressed_by: dict[str, int] = {}
        self.anon_suppressed_last: dict[str, Any] | None = None
        self._suppressed_prov: set[str] = set()

    # ---- the per-tick entry point -------------------------------------

    def assign_tick(self, observations: Iterable[Observation], now: float) -> dict[str, str]:
        """Run on **every** tick, including empty ones.

        rules 5, "Occupancy" (`presence.py:2849-2852`) is a code-review FATAL
        and it is the reason this method has no early return:

            "code-review FATAL-1: **an empty tick must clear `_live_tokens`**,
             or `unknown_count` freezes ... permanently defeating the voice
             gate's nobody-visible drop"

        which is caveat 8's fault again, one layer up: the room must be able to
        become empty. A dark camera, a frozen camera and an empty room all
        arrive here as an empty iterable and all three clear the tokens.
        """
        obs = list(observations)
        self._live_tokens = set()
        out: dict[str, str] = {}
        for o in obs:
            token = self._assign_one(o, now)
            if token is not None:
                out[o.key] = token
                self._live_tokens.add(token)
        self._expire_provisional(now)
        self._expire_evidence(now)
        # BRIEF 414: a suppressed candidate is named once per cluster's life.
        self._suppressed_prov &= set(self.provisional)
        self._maybe_consolidate(now)
        return out

    def _assign_one(self, o: Observation, now: float) -> str | None:
        if o.embedding is None:
            return None

        bucket = prototype_bucket(o.brightness, o.yaw_ratio, o.eye_roll_deg)

        # 1. the best person, each against its OWN bar: rules 5, "Hysteresis" --
        #    a person matched within 1.5 s is preferred at theta - 0.05.
        best_pid, best_cos, best_recent = None, -2.0, False
        #: TASK 113 B.0.2. The best cosine against EVERY live pid, kept beside
        #: the match and changing nothing about it. The loop below `continue`s
        #: past anything under its bar, so the score that was REFUSED was never
        #: retained anywhere -- which is why the store cannot say, of 164 churn
        #: pairs, whether the match failed narrowly or not at all. It is
        #: recorded here so a mint can carry the number it was refused at.
        any_pid, any_cos = None, -2.0
        for pid, person in self.persons.items():
            cos = person.best_cos(o.embedding)
            if cos > any_cos:
                any_pid, any_cos = pid, cos
            recent = (now - person.last_matched) <= ANON_HYSTERESIS_WINDOW_S
            bar = self.theta - ANON_HYSTERESIS_OFFSET if recent else self.theta
            if cos < bar:
                continue
            # "preferred" is a preference, not a tie-break: a recently matched
            # person wins over a colder one even at a slightly lower cosine,
            # which is exactly what stops the boundary flap the row names.
            if (recent, cos) > (best_recent, best_cos):
                best_pid, best_cos, best_recent = pid, cos, recent
        if best_pid is not None:
            person = self.persons[best_pid]
            person.touch(now)
            self.assignments += 1
            # rules 5, "Absorb": "match generously, learn conservatively".
            if best_cos >= ABSORB_MIN_COS:
                # The visit's own recognition memory, always. In-memory, never
                # a bank (see `Person`): without it a pid whose bank has not
                # opened yet stops matching itself and re-mints.
                person.remember(o.embedding, bucket, now, o.quality)
                # TASK 35 PART B.2, AND THIS ONE CALL IS THE WHOLE BANKING
                # GATE: the durable bank learns only past 20 s of dwell and
                # while the track is attentive.
                #
                # TASK 113 B.0.3 ASKS THE SAME GATE FOR ITS ARMS. `bank_is_open`
                # returns that verdict collapsed to a bool and is still the only
                # thing every other caller needs; here the arms are wanted,
                # because "withheld" is two different costs (see
                # `BankGateArms`). The decider is asked ONCE and nothing below
                # re-tests `o.attentive` or the dwell -- a second evaluation
                # here would be a second answer to the gate's own question.
                gate = bank_gate_arms(person, attentive=o.attentive, now=now)
                if gate.is_open:
                    slots_before = len(person.prototypes)
                    person.absorb(o.embedding, bucket, now, o.quality)
                    self.absorbs += 1
                    grew = len(person.prototypes) > slots_before
                    if grew:
                        self.bank_appends += 1
                    #: TASK 237: THE DECISION, RECORDED WHERE IT IS MADE.
                    #:
                    #: ONE ROW PER APPEND, NOT PER OPEN GATE, AND THE RATE IS WHY --
                    #: brief 237 step 2: "both counted first by a fixture
                    #: night before the rate is believed". This is that count,
                    #: and the first attempt at it was WRONG, measured, and
                    #: replaced:
                    #:
                    #:   `absorbs` (gate opens)  60 over 35 s of one dwelling
                    #:                           person, about 1.7 a second,
                    #:                           on the order of 28,800
                    #:                           ledger rows an hour of
                    #:                           presence.
                    #:   `absorb` returned True  60 of 60 -- IDENTICAL, which
                    #:                           is why gating on it bounded
                    #:                           nothing. `_absorb_into`
                    #:                           REPLACES the slot of an
                    #:                           existing bucket in place, and
                    #:                           a replacement is a change.
                    #:   the bank GREW           1 of 60, and `prototypes`
                    #:                           stayed at 1 throughout.
                    #:
                    #: So the row fires on GROWTH -- "a new prototype
                    #: appended", the brief's own words -- which is bounded by
                    #: `K_PROTOTYPES` 12 per bank per visit however long the
                    #: person sits there.
                    #:
                    #: WHAT THAT LEAVES UNROWED, SAID HERE RATHER THAN
                    #: DISCOVERED LATER. In-place replacement of a full or
                    #: partially-filled bucket writes no row, so the "slots
                    #: turned over completely" reading of results 231 section
                    #: 4 is NOT answered by this row. It is answered by the
                    #: pair of counters instead: `bank_appends` beside
                    #: `absorbs` in `describe()["counters"]`, whose DIFFERENCE
                    #: is every in-place replacement, at no row cost at all.
                    #:
                    #: `cos` is the cosine THIS decision stood on -- the
                    #: ledger's own `best_cos` against this pid's bank, which
                    #: is what `ABSORB_MIN_COS` was compared with four lines
                    #: up. It is NOT the gallery's vote score: that is a
                    #: different matcher against a different set, and the two
                    #: under one name would be the label-not-the-arithmetic
                    #: fault. `prototypes` is the bank's size AFTER the call,
                    #: so a reader can watch the twelve slots of results 231
                    #: section 4 fill in order.
                    if grew:
                        self.banked.append({
                            #: `best_pid`, NEVER the `pid` loop variable
                            #: above -- that one holds whatever bank the
                            #: search happened to look at LAST, which on a
                            #: gallery with more than one bank is a different
                            #: person's pid. Caught before the first run; a
                            #: row keyed that way would have attributed
                            #: appends to the wrong bank silently, which is
                            #: the exact class of error results 231 was
                            #: trying to resolve.
                            "pid": best_pid,
                            "cos": round(float(best_cos), 4),
                            "prototypes": len(person.prototypes),
                            "theta": self.theta,
                        })
                else:
                    # The total first, unconditionally: one shut gate is one
                    # "no", whichever arm shut it, and this number keeps the
                    # meaning task 35 B.2 gave it.
                    self.bank_withheld += 1
                    # ... then EXACTLY ONE of the three arms. The chain is an
                    # if/elif/else over a partition of the not-open region, so
                    # the three cannot double-count and cannot miss a case;
                    # `both` is named rather than counted twice, because two
                    # increments would inflate the very number Part B puts in
                    # front of Ryan.
                    if not gate.dwell_ok and not gate.attentive_ok:
                        self.bank_withheld_both += 1
                    elif not gate.dwell_ok:
                        self.bank_withheld_dwell += 1
                    else:
                        self.bank_withheld_attention += 1
            return best_pid

        # 1b. TASK 36 PART H.2: A TRACK THAT ALREADY CARRIES AN IDENTITY DOES
        #     NOT MINT A SECOND PID, AND BANKS NOTHING ON THE WAY PAST.
        #
        # THE CASE, FROM THE CROPS (results 36, "the crops answered the
        # drift"). Ryan puts his hand over the side of his face. The embedder
        # is now looking at a hand: `anon:968b92`'s five prototypes score 0.267
        # to 0.330 best-single against his canonical twelve, so the loop above
        # finds nothing above theta, the clustering below opens a fresh cluster
        # and eight frames later mints a pid for a man who never left his chair
        # -- four times in the hour the mint crops were live. **No threshold
        # fixes it** (results 36 F.2: his own bank's internal spread reaches
        # 0.4215, BELOW the 0.48 mint bar, and at 0.40 fifteen of 68 phantom
        # prototypes match him). The fix is to stop asking: a face that rules
        # 4's association has kept on a track that already has a pid is not a
        # new arrival, whatever it embeds to.
        #
        # IT IS HERE, AFTER THE MATCH SEARCH AND BEFORE THE CLUSTERING, AND
        # BOTH HALVES OF THAT ARE LOAD-BEARING.
        #   * AFTER the search, so nothing about recognition changes: a face
        #     that still matches its own bank takes the ordinary path above and
        #     absorbs by the ordinary rule. Putting this first would have
        #     short-circuited every observation of a named person and quietly
        #     ended all banking -- the "applies too widely" direction, and
        #     `test_..._and_the_bank_still_learns_when_he_is_recognised_again`
        #     is the check that fails on it.
        #   * BEFORE the clustering, because the clustering is the mint.
        #
        # AND IT BANKS NOTHING, WHICH IS THE HALF THAT IS EASY TO LOSE. Control
        # reaches here only when the face matched NO person -- including its own
        # -- so it is below `ANON_THETA` 0.48 against the bank it would be
        # learnt into, let alone `ABSORB_MIN_COS` 0.6. Returning without
        # `remember` or `absorb` is rules 5's "learn conservatively" applied to
        # the one population that would poison a bank fastest: vectors of
        # something that is not the face.
        #
        # `touch` still runs, and that is deliberate: it keeps the visit (and
        # therefore the pid's `evidence`, which expires `PROV_TTL_S` after the
        # last sighting) alive across the occlusion, so the moment his hand
        # comes down he matches himself at cos ~1.0 instead of re-clustering.
        if o.identity_pid:
            person = self.persons.get(o.identity_pid)
            if person is not None:
                person.touch(now)
                self.assignments += 1
                self.identity_pid_kept += 1
                return person.pid
        if o.identity_linger:
            # A LINGERING TRACK WITH NO LIVE PID GETS NO ANSWER AT ALL. There is
            # no pid to keep, and clustering the face would mint the very pid
            # this rule refuses. A KNOWN track in the same position is NOT
            # caught here -- it falls through and mints, which is how a named
            # person who has no pid yet gets a first one (task 35 C.1's merge
            # then folds it onto the canonical bank).
            #
            # Presence is untouched: `people.PeopleModel.admitted` counts
            # DETECTIONS (task 35 Part C), so nobody vanishes from the room for
            # being unreadable.
            self.linger_unassigned += 1
            return None

        # 2. provisional clustering at theta_pre (rules 5, "`ANON_THETA_PRE`").
        theta_pre = self.theta - ANON_THETA_PRE_OFFSET
        cluster, best = None, theta_pre
        for c in self.provisional.values():
            cos = c.best_cos(o.embedding)
            if cos >= best:
                cluster, best = c, cos
        if cluster is None:
            cluster = Provisional(prov_id=self._new_id(), first_hit=now)
            self.provisional[cluster.prov_id] = cluster
        cluster.vectors.append((o.embedding, bucket, now, o.quality))
        cluster.last_hit = now

        # 3. mint: rules 5, "8 consistent provisional hits within 5.0 s", AND
        #    TASK 113 B.3's GUARD: the track must have moved or be recognised.
        #
        # RYAN RULED THIS ON 2026-09-28 ("Yes."), against a measured price: a
        # picture on the wall is never minted; a real person moving slowly is
        # minted 2.571 s later (0.571 -> 3.143 s in the harness); and PRESENCE
        # DOES NOT MOVE, because `PeopleModel.admitted` counts DETECTIONS and has
        # nothing to do with the mint. A person the robot cannot yet name is
        # still a person in the room.
        #
        # THE CLUSTER IS STILL BUILT AND STILL ACCUMULATES. The guard refuses the
        # MINT, not the clustering, so the moment the track moves -- the next tick
        # after `unknown_stable` -- the window is already full and the pid is
        # minted at once rather than eight frames later. That is what makes the
        # cost 2.571 s and not 2.571 s plus five more.
        #
        # A.2 measured why this is wired here and not to the motion flag alone:
        # `motion_validated` gates the `unknown_stable` status and NOTHING else
        # (`track.py:835`; the string does not occur in `people.py` or this file),
        # so the status is the fact with the guard already applied to it. And
        # A.5.2's reading is why B.1 had to land first: below about 0.8 deg/s of
        # head rate the flag can be set by a slow PAN rather than by the subject,
        # so a guard resting on it before B.1's residual carry "would refuse real
        # people and admit pictures, which is the wrong error in both directions
        # at once". B.1 is live.
        window = [v for v in cluster.vectors if now - v[2] <= MINT_WINDOW_S]
        if len(window) >= MINT_FRAMES and not o.may_mint:
            #: Counted, not silent: a guard nobody can see firing is a guard
            #: nobody can price afterwards. `mint_withheld` is the number that
            #: answers "how often does a real person wait", and `person.minted`
            #: rows stay the record of the mints that happened.
            self.mint_withheld += 1
            return cluster.prov_id
        if len(window) >= MINT_FRAMES and o.coincides_with:
            #: BRIEF 414 (1) and (2): ONE FACE, ONE KEY. Every person in frame
            #: is already identified, so this would be a second id for a face
            #: the room has already named. Refused, and named.
            self.anon_suppressed_ticks += 1
            if cluster.prov_id not in self._suppressed_prov:
                self._suppressed_prov.add(cluster.prov_id)
                self.anon_suppressed += 1
                key = str(o.coincides_with)
                self.anon_suppressed_by[key] = self.anon_suppressed_by.get(key, 0) + 1
                self.anon_suppressed_last = {
                    "candidate": cluster.prov_id, "coincided_with": key,
                    "best_cos": None if any_pid is None else round(float(any_cos), 4),
                    "best_pid": any_pid,
                }
                log.info("perception.persons: anon suppressed: candidate %s "
                         "coincided with %s (best cos %s against %s); no new id",
                         cluster.prov_id, key,
                         "none" if any_pid is None else f"{any_cos:.4f}", any_pid)
            return cluster.prov_id
        if len(window) >= MINT_FRAMES:
            pid = self._mint(cluster, now)
            #: TASK 113 B.0.2: WHAT THE MINT WAS REFUSED AT, recorded at the
            #: one moment the numbers exist. Counts and flags; no embedding and
            #: no vector ever leaves this object.
            #:
            #: `reason` has two values and not three. The mint path CANNOT
            #: refuse for concurrency: `_live_tokens` is not consulted anywhere
            #: between the match search and the mint, only in the merge and
            #: consolidate paths (`:915`, `:1007`). `best_was_live` carries the
            #: fact instead, so a reader can still see whether a concurrent
            #: exclusion would have applied without the row claiming a refusal
            #: that never happened.
            self.mints.append({
                "pid": pid,
                "live_pids": len(self.persons) - 1,
                "best_cos": None if any_pid is None else round(float(any_cos), 4),
                "best_pid": any_pid,
                "best_was_live": bool(any_pid in self._live_tokens) if any_pid else False,
                "reason": "none_live" if any_pid is None else "theta",
                "theta": self.theta,
            })
            return pid
        return cluster.prov_id

    def _mint(self, cluster: Provisional, now: float) -> str:
        """The provisional id **becomes** the pid -- no new id is allocated.

        TASK 35 PART B.2: THE MINT NO LONGER BANKS. It used to `absorb` the
        cluster's last twelve vectors straight into `prototypes`, which is why
        a face that cleared 8-in-5 during one head glance and was never seen
        again owned a durable, gallery-matchable bank of ten or twelve
        prototypes forever (results 34, `anon:cda8c2`). The same vectors are
        kept as the visit's `evidence` -- matchable, in memory, gone
        `PROV_TTL_S` after the visit -- and the bank stays empty until
        `bank_is_open` says otherwise.
        """
        del self.provisional[cluster.prov_id]
        person = Person(pid=cluster.prov_id, first_seen=cluster.first_hit,
                        last_seen=cluster.first_hit, visit_start=cluster.first_hit)
        for vec, bucket, ts, quality in cluster.vectors[-K_PROTOTYPES:]:
            person.remember(vec, bucket, ts, quality)
        person.touch(now)
        # `touch` treats the mint as the continuation of the cluster's visit:
        # first_seen is the cluster's first hit, so the 20 s dwell clock starts
        # when the stranger appeared, not when the eighth frame landed.
        person.visit_start = cluster.first_hit
        self.persons[person.pid] = person
        self.minted += 1
        return person.pid

    def merge_into(self, keep_pid: str, gone_pid: str, now: float,
                   *, by: str = "merge_into") -> dict[str, Any] | None:
        """TASK 35 PART C.1: ONE BANK PER PERSON, AND IT STAYS ONE.

        WHAT WENT WRONG (results 34, and it is still wrong in the table as
        this is written). Ryan's `face_id` drifted `450ed9` -> `7e02e9`
        **while he sat continuously in frame**: the embedding moved far enough
        that `_assign_one` found no person above theta, clustered him afresh,
        and minted a second pid. The gallery went on naming him -- it matches
        on cosine against `id:Ryan`'s bank, which is keyed `anon:450ed9` -- so
        the room was right about WHO he was and the ledger had two banks for
        one face. `id:Ryan.face_person_id` still points at the old one and the
        twelve fresh prototypes under `anon:7e02e9` are an orphan nothing will
        ever read. Task 34 Part C merged the two rows that existed and nothing
        kept the merge merged.

        THE RULE. When a pid resolves to a labelled person -- the tracker's
        vote names the track and `gallery.Gallery.pid_for(label)` says which
        pid that name's bank is keyed by -- the pid's prototypes are absorbed
        into the labelled person's bank by the EXISTING absorb rule (cos
        `>= ABSORB_MIN_COS`, `K_PROTOTYPES` by bucket, most redundant evicted)
        and the pid row is retired. A labelled person never has two banks.

        THE COSINE BAR IS NOT DECORATION, and it is why this is not simply a
        dictionary move. Four pids have resolved to "Ryan" on gx10-1 today
        (`450ed9` 31 times, `7e02e9` 9, `bc079e` once, `d7c99f` once --
        `SELECT json_extract(json,'$.pid'), count(*) FROM ledger WHERE
        json_extract(json,'$.event') = 'person.identity_resolved' GROUP BY 1`).
        The gallery names a frame at `MATCH_THRESHOLD` 0.4 on a top-3 mean;
        `ABSORB_MIN_COS` 0.6 on the best single prototype is the "learn
        conservatively" half of rules 5 and is what stops one lucky frame
        putting a stranger's -- or a picture's -- vector into an enrolled
        person's bank for ever. A prototype that does not clear it is NOT
        absorbed, and the pid is still retired: the invariant is one bank, and
        evidence that is not good enough to learn from is not good enough to
        keep a second bank alive for either. Both counts are returned so the
        results can say which.

        WHEN THE LABELLED PERSON'S OWN BANK IS NOT IN MEMORY -- the 14-day
        read dropped it, or this process has not loaded it -- the gone pid is
        REKEYED to `keep_pid` rather than merged. `persons_store.save` writes
        every slot under `person_entity_key(person.pid)`, so a rekey puts the
        bank exactly where `id:<name>.face_person_id` already points, which is
        the whole repair for the orphan case in one move.

        Returns the record, or None if `gone_pid` is not in the ledger.
        """
        gone = self.persons.pop(gone_pid, None)
        if gone is None or keep_pid == gone_pid:
            if gone is not None:  # pragma: no cover - a caller asking for a no-op
                self.persons[gone_pid] = gone
            return None
        record: dict[str, Any] = {
            "pid": gone_pid, "into": keep_pid, "at": now,
            "had": len(gone.prototypes), "absorbed": 0, "refused": 0,
            "rekeyed": False,
            #: TASK 113 B.0. Consolidate's own records have carried `by` since
            #: task 35; this path had none, so a restored merge could not say
            #: whether a pid was folded by the 60 s pass or by an enrolment
            #: naming somebody. Two merges that mean different things must not
            #: read the same afterwards.
            "by": by,
        }
        keep = self.persons.get(keep_pid)
        if keep is None:
            # The rekey: the bank does not change, only the key it is saved
            # under, which is the key the named row already points at.
            gone.pid = keep_pid
            self.persons[keep_pid] = gone
            record["rekeyed"] = True
            record["absorbed"] = len(gone.prototypes)
        else:
            from .track import cosine

            for proto in gone.prototypes:
                best = max((cosine(proto.vector, q.vector)
                            for q in keep.prototypes), default=0.0)
                if best < ABSORB_MIN_COS:
                    record["refused"] += 1
                    continue
                if keep.absorb(proto.vector, proto.bucket, proto.ts, proto.quality):
                    record["absorbed"] += 1
            # The visit's recognition memory follows the bank, exactly as it
            # does in `consolidate`: a merge must not cost the survivor the
            # memory of the visit still in progress.
            for proto in gone.evidence:
                keep.remember(proto.vector, proto.bucket, proto.ts, proto.quality)
            # The VISIT in progress is the one that was seen most recently,
            # and its start is what the 20 s dwell and `bank_is_open` are
            # measured from. A re-mint happens mid-visit -- Ryan's drifted
            # while he sat in frame -- so taking the newer pid's visit start
            # would restart his dwell clock at the drift and shut his bank for
            # another twenty seconds.
            if gone.last_seen > keep.last_seen:
                keep.visit_start = min(keep.visit_start, gone.visit_start)
            keep.first_seen = min(keep.first_seen, gone.first_seen)
            keep.last_seen = max(keep.last_seen, gone.last_seen)
            keep.last_matched = max(keep.last_matched, gone.last_matched)
            keep.observations += gone.observations
            # `wake_fired` is sticky across the merge, or the person the robot
            # has already greeted gets greeted again under the surviving pid.
            keep.wake_fired = keep.wake_fired or gone.wake_fired
            if keep.wake_fired_at is None:
                keep.wake_fired_at = gone.wake_fired_at
            # TASK 210: the arrival latch is sticky across a merge for the
            # same reason and in the same shape -- a re-mint merged into the
            # surviving pid must not re-arm a wake the person already spent.
            keep.arrival_wake_fired = keep.arrival_wake_fired or gone.arrival_wake_fired
            if keep.arrival_wake_fired_at is None:
                keep.arrival_wake_fired_at = gone.arrival_wake_fired_at
        if gone_pid in self._live_tokens:
            self._live_tokens.discard(gone_pid)
            self._live_tokens.add(keep_pid)
        self.merged[gone_pid] = record
        self.merges += 1
        log.info("perception.persons: %s merged into %s (%s of %s prototypes "
                 "absorbed, %s below cos %s)", gone_pid, keep_pid,
                 record["absorbed"], record["had"], record["refused"], ABSORB_MIN_COS)
        return record

    def _new_id(self) -> str:
        while True:
            pid = secrets.token_hex(3)
            if pid not in self.persons and pid not in self.provisional:
                return pid

    def _expire_provisional(self, now: float) -> None:
        """rules 5, "Mint": the provisional cluster is dropped after 10 s
        unseen."""
        for pid, c in list(self.provisional.items()):
            if now - c.last_hit > PROV_TTL_S:
                del self.provisional[pid]

    def _expire_evidence(self, now: float) -> None:
        """Task 35 Part B.2: the visit's recognition memory dies on the
        provisional cluster's own horizon.

        `evidence` is the cluster's evidence kept past the mint (see
        `Person`), so it is dropped on the cluster's rule -- `PROV_TTL_S` 10 s
        unseen -- and not on the person's 14-day one. A pid that never earned
        a bank is then unmatchable by construction: no prototypes, no
        evidence, `best_cos` 0.0. That is the point. A pid that DID earn a
        bank loses nothing that matters; the bank is what it is recognised by.
        """
        for person in self.persons.values():
            if person.evidence and (now - person.last_seen) > PROV_TTL_S:
                self.evidence_expired += person.forget_evidence()

    # ---- consolidate and decay ----------------------------------------

    def _maybe_consolidate(self, now: float) -> None:
        if now - self._last_consolidate < CONSOLIDATE_EVERY_S:
            return
        self._last_consolidate = now
        self.consolidate(now)
        self.consolidates += 1
        if self.on_consolidate is not None:
            # A save must never cost a tick, the same rule
            # `tick.StoreSocketLedger._write_call` keeps for a row: the hook
            # logs and counts its own failures, and anything that escapes it
            # dies here rather than in the middle of `assign_tick`.
            try:
                self.on_consolidate(now)
            except Exception:  # noqa: BLE001 -- a failed save costs a save, never a tick
                log.warning("perception.persons: consolidate hook failed", exc_info=True)

    def consolidate(self, now: float) -> int:
        """rules 5, "Consolidate and decay": merge persons with `>= 3`
        prototype pairs at cos `>= 0.6`; drop persons unseen `14` days.
        "mirrors maybe_embedding_merge". Returns the number of merges."""
        from .track import cosine

        merges = 0
        pids = list(self.persons)
        dropped: set[str] = set()
        for i, a_pid in enumerate(pids):
            if a_pid in dropped:
                continue
            a = self.persons[a_pid]
            for b_pid in pids[i + 1:]:
                if b_pid in dropped or b_pid not in self.persons:
                    continue
                b = self.persons[b_pid]
                pairs = sum(1 for p in a.prototypes for q in b.prototypes
                            if cosine(p.vector, q.vector) >= CONSOLIDATE_MIN_COS)
                if pairs < CONSOLIDATE_MIN_PAIRS:
                    continue
                keep, gone = (a, b) if a.first_seen <= b.first_seen else (b, a)
                for p in gone.prototypes:
                    keep.absorb(p.vector, p.bucket, p.ts, p.quality)
                # Task 35 Part B.2: the visit's evidence follows the bank, or
                # a merge would cost the survivor the recognition memory of
                # the visit still in progress.
                for p in gone.evidence:
                    keep.remember(p.vector, p.bucket, p.ts, p.quality)
                keep.last_seen = max(keep.last_seen, gone.last_seen)
                keep.observations += gone.observations
                keep.wake_fired = keep.wake_fired or gone.wake_fired
                if keep.wake_fired_at is None:
                    keep.wake_fired_at = gone.wake_fired_at
                keep.arrival_wake_fired = (
                    keep.arrival_wake_fired or gone.arrival_wake_fired)
                if keep.arrival_wake_fired_at is None:
                    keep.arrival_wake_fired_at = gone.arrival_wake_fired_at
                del self.persons[gone.pid]
                dropped.add(gone.pid)
                self._live_tokens.discard(gone.pid)
                # TASK 36 PART D.2: AND THE RETIREMENT IS RECORDED, exactly as
                # `merge_into` records one.
                #
                # WITHOUT THIS LINE THE MERGE DOES NOT SURVIVE A RESTART, and
                # the survivor comes back re-armed. `self.merged` is what
                # `persons_store.save` publishes into
                # `state.perception.persons.merged` and what its `load` reads
                # to (a) refuse to rebuild the retired bank out of
                # `face_prototypes` -- the store has no delete, so the gone
                # pid's twelve rows are still in the table -- and (b), from
                # task 36 Part D.2, carry the gone pid's state entry onto the
                # survivor. `merge_into` has recorded it since task 35 Part
                # C.1; this path, rules 5's "Consolidate and decay", did not,
                # so an anonymous pid merged into another anonymous pid came
                # back with a second bank and `wake_fired` False and was owed
                # a second "someone whose face you have not registered".
                #
                # That is the case task 35 Part G.2's gate does NOT cover: G
                # withholds the unknown dwell wake for a pid bound to a
                # LABELLED person, and neither of these two has a name.
                self.merged[gone.pid] = {
                    "pid": gone.pid, "into": keep.pid, "at": now,
                    "had": len(gone.prototypes), "absorbed": len(gone.prototypes),
                    "refused": 0, "rekeyed": False, "by": "consolidate",
                }
                if keep.pid is a_pid:
                    a = keep
                merges += 1
                if gone.pid == a_pid:
                    break
        for pid, person in list(self.persons.items()):
            if now - person.last_seen > TTL_S:
                del self.persons[pid]
                self.expirations += 1
                # Task 35 Part D: the pid whose row has just ceased to exist.
                # Bounded like every other queue in this codebase -- a caller
                # that never drains must not be able to grow this without
                # limit, and the oldest pid is the one whose crop the archive's
                # own ring has most likely already evicted.
                self._expired.append(pid)
                del self._expired[:-EXPIRED_QUEUE_CAP]
        return merges

    def take_expired(self) -> list[str]:
        """The pids the 14-day sweep dropped since the last call, once.

        `people.PersonsStage._drop_expired_crops` is the only caller. Draining
        rather than accumulating, for `PersonsStage.take_wakes`'s reason: the
        hand-over is what makes "dropped once" once.
        """
        out, self._expired = self._expired, []
        return out

    # ---- occupancy and wakes -------------------------------------------

    @property
    def live_tokens(self) -> set[str]:
        return set(self._live_tokens)

    @property
    def unknown_count(self) -> int:
        """rules 5, "Occupancy": `len(live_tokens)` **including un-minted
        clusters**. Carried verbatim. The room model narrows it -- a token on a
        `known` track is a named person and must not also be counted as an
        unknown, or the floor gate's `n_present` double-counts one human being
        (`people.PeopleModel.unknowns`)."""
        return len(self._live_tokens)

    def due_wakes(self, now: float, *,
                  labelled_pids: Iterable[str] = (),
                  lingering_pids: Iterable[str] = ()) -> list[Wake]:
        """rules 5, "One wake per person": `dwell_s >= 20 s` and not
        `wake_fired`, **from live tokens only** -- a person who has left does
        not get greeted on their way out. An un-minted cluster cannot fire:
        it has no pid to be "once per" yet, which is the mint rule's purpose.

        TASK 35 PART G.2: AND THE PID MUST NOT BE BOUND TO A LABELLED PERSON.

        THE ROW THAT FOUND IT (results 35, "The restart window", W.4). At
        20:52:22.053Z perception named Ryan on the row keyed `id:Ryan`, and
        eighteen seconds later it wrote

            {"event":"wake","kind":"unknown:450ed9:dwell",
             "pid":"450ed9","dwell_s":20.099}

        for `450ed9` -- Ryan's own canonical bank, the `face_person_id` on that
        very row. The text `unknown:<pid>:dwell` renders into begins "Someone
        whose face you have not registered has been in the room"
        (`brain/src/brain/mind_loop/presence.py`, `DWELL_PREFIX`), so with
        Part F's transport the robot greets Ryan by name and then asks him who
        he is, twenty seconds later.

        THIS IS NOT A RESTART BUG AND THAT IS THE POINT. A restart is an
        exceptional circumstance; a RE-MINT is an ordinary Tuesday. Ryan's
        `face_id` drifts under him while he sits still -- three pids resolved
        to him in the four hours before that window (`SELECT
        json_extract(json,'$.pid'), count(*) FROM ledger WHERE
        json_extract(json,'$.event')='person.identity_resolved' GROUP BY 1`,
        results 35 Part C) -- and every drift mints a pid whose `wake_fired` is
        False and whose dwell clock starts at zero. Twenty seconds later the
        robot asks the man it just greeted by name who he is. Part C.1's merge
        retires the re-mint but cannot un-ask the question, because the merge
        and the wake are decided on the same tick.

        WHERE THE BINDING COMES FROM: THE CALLER, AND ONLY THE CALLER. Three
        places know that a pid belongs to a name and two of them are stale by
        construction:

          * `gallery.Gallery.pid_for(label)` is the STORE's answer
            (`entities.face_person_id`), loaded once in `FaceStage.__init__`
            and refreshed only on the 60 s consolidate pass. It names the
            CANONICAL pid, which is precisely the pid a re-mint is not -- so it
            would have caught the restart row and missed every drift.
          * the `entities` row is written by `room.RoomStage` in the tick's
            PUBLISH stage, one stage AFTER `update`, and only when its
            signature changed. Within the tick the wake is decided it is last
            tick's answer at best.
          * `people.PersonsStage.update_stage` holds the `TrackManager`, ran
            `tracker.update(now, ...)` at step 1 of THIS tick, re-pointed
            `track.pid` to the canonical pid at step 2b
            (`_merge_resolved_pids`), and calls this at step 4. Nothing writes
            a track's `pid`, `label` or `status` in between, so the caller's
            reading cannot go stale inside a tick -- it IS this tick.

        The caller's domain is also exactly right: `_live_tokens` is rebuilt
        every `assign_tick` from this tick's observations, and every
        observation is keyed by a live track. So there is no pid this can be
        asked about that the caller cannot answer for.

        TASK 36 PART H.3: AND THE PID MUST NOT BE IN A TRACK'S IDENTITY LINGER.

        THE ROW THAT FOUND IT, EIGHT MINUTES AFTER G.2 LANDED (results 36,
        "the crops answered the drift")::

            21:21:43.200Z  wake  kind "unknown:968b92:dwell"  pid 968b92
                                 dwell_s 20.006

        G.2 asks whether the pid is bound to a LABELLED person. A re-mint under
        a hand is not labelled -- the crop's own row says `status: identifying,
        label: None` -- so G.2 correctly did not apply, and the wake went out
        for a pid minted off Ryan's own face twenty seconds earlier. G.2 is not
        wrong; it is asking the only question it could ask, and the answer to
        THIS case is not "who is this pid" but "what was the track carrying it
        a second ago".

        The argument for where the set comes from is G.2's, unaltered, and it
        is the reason both sets are parameters rather than lookups: the caller
        (`people.PersonsStage.update_stage`) ran `tracker.update` at step 1 and
        `_merge_resolved_pids` at step 2b of THIS tick, and nothing writes a
        track's `pid`, `label` or `status` between there and here -- so its
        reading cannot go stale inside the tick, where the gallery's `pid_for`
        (60 s old, canonical pids only) and the `entities` row (written a stage
        later) both can.

        Neither set marks `wake_fired`, and for one reason: a wake that is
        refused is not a wake that has been used up. If the identity is later
        withdrawn -- the linger expires with the track, the face turns out to
        be somebody else -- the dwell rule applies again from the same visit.

        `labelled_pids` and `lingering_pids` default empty so a direct unit
        call behaves as before; the deployed caller always passes both.
        """
        labelled = {str(pid) for pid in labelled_pids if pid}
        lingering = {str(pid) for pid in lingering_pids if pid}
        out: list[Wake] = []
        for token in sorted(self._live_tokens):
            person = self.persons.get(token)
            if person is None or person.wake_fired:
                continue
            dwell = person.dwell_s(now)
            if dwell < ANON_WAKE_DWELL_S:
                continue
            if token in labelled:
                # NOT marked `wake_fired`: this pid is not owed an unknown
                # greeting that has been "used up", it is owed none at all.
                # If the label is later withdrawn -- the vote loses the track,
                # the person turns out to be somebody else -- the dwell rule
                # applies again from the same visit, which is the honest
                # answer and the conservative one.
                self.wakes_withheld_labelled += 1
                continue
            if token in lingering:
                # TASK 36 PART H.3. Same refusal, different question, counted
                # separately so a reader of the row can tell which rule bit.
                self.wakes_withheld_lingering += 1
                continue
            out.append(Wake(pid=person.pid, dwell_s=dwell, at=now))
        return out

    def mark_wake_fired(self, pid: str, now: float) -> None:
        person = self.persons.get(pid)
        if person is not None:
            person.wake_fired = True
            person.wake_fired_at = now

    def arrival_wake_due(self, pid: str) -> bool:
        """TASK 210: may an arrival wake fire for this person on this visit?

        False for a pid the ledger does not hold, which is the fail-closed
        direction: an unknown pid is a person this ledger cannot say it has
        already woken for, and a wake nobody can account for is the fault 210
        was built to stop repeating.
        """
        person = self.persons.get(pid)
        return person is not None and not person.arrival_wake_fired

    def mark_arrival_wake_fired(self, pid: str, now: float) -> None:
        """`mark_wake_fired`'s twin for the arrival latch. Separate on purpose;
        see `Person.arrival_wake_fired`."""
        person = self.persons.get(pid)
        if person is not None:
            person.arrival_wake_fired = True
            person.arrival_wake_fired_at = now

    # ---- views ---------------------------------------------------------

    def anon_suppressed_record(self) -> dict[str, Any]:
        """BRIEF 414 (2): the phantom candidates, as one record.

        `n` is candidates (once per provisional cluster), `ticks` the refused
        ticks, `by_key` the identified key each coincided with, `last` the most
        recent candidate. Cumulative for the life of the process, like every
        counter in `describe()["counters"]`. Published on `state.room_now` and
        from there on the brain's `/health.perception.anon_suppressed`.
        """
        return {"n": self.anon_suppressed, "ticks": self.anon_suppressed_ticks,
                "by_key": dict(sorted(self.anon_suppressed_by.items())),
                "last": (None if self.anon_suppressed_last is None
                         else dict(self.anon_suppressed_last))}

    def snapshot(self, now: float) -> dict[str, Any]:
        return {
            "persons": [p.as_dict(now) for p in self.persons.values()],
            "provisional": [{"prov_id": c.prov_id, "hits": c.hits,
                             "age_s": round(now - c.first_hit, 3)}
                            for c in self.provisional.values()],
            "live_tokens": sorted(self._live_tokens),
            "unknown_count": self.unknown_count,
            # Task 35 Part B.2: how many pids hold a durable bank, against how
            # many exist. Before this part the two were the same number by
            # construction -- every mint banked.
            "banked": sum(1 for p in self.persons.values() if p.prototypes),
        }

    def describe(self) -> dict[str, Any]:
        return {
            # BRIEF 414 (2): the record; its two scalars also ride in `counters`.
            "anon_suppressed": self.anon_suppressed_record(),
            "theta": self.theta,
            "theta_is": ("an UNTUNED SEED (rules 5 port note 're-derive'; caveat 13: "
                         "'seed until a post-deploy tuning session posts the measured "
                         "theta'). Tuning needs labelled faces; this box has none "
                         "(gallery.NO_ENROLMENT). Working bracket "
                         f"{ANON_THETA_BRACKET[0]}-{ANON_THETA_BRACKET[1]}"),
            "theta_bracket": list(ANON_THETA_BRACKET),
            "theta_pre": round(self.theta - ANON_THETA_PRE_OFFSET, 4),
            "absorb_min_cos": ABSORB_MIN_COS,
            "k_prototypes": K_PROTOTYPES,
            "mint": {"frames": MINT_FRAMES, "window_s": MINT_WINDOW_S,
                     "prov_ttl_s": PROV_TTL_S},
            "wake_dwell_s": ANON_WAKE_DWELL_S,
            # Task 35 Part B: the two floors, said in one place, with the one
            # number each stands on.
            "bank_gate": {"dwell_s": ANON_WAKE_DWELL_S, "attentive": True,
                          "why": ("task 35 B.2: banking moves from mint to dwell; "
                                  "a face carried across one head glance never "
                                  "gets a bank, and a bank is what the gallery "
                                  "matches against")},
            "admission_floor": {"frames": MINT_FRAMES, "window_s": MINT_WINDOW_S,
                                "why": ("task 35 B.1: the tracker admits a person "
                                        "to `entities` on the same evidence this "
                                        "ledger needs to mint a pid -- one floor, "
                                        "named here")},
            "persons": len(self.persons),
            "banked_persons": sum(1 for p in self.persons.values() if p.prototypes),
            "provisional": len(self.provisional),
            "minted": self.minted,
            # Task 35 Part C.1: how many re-minted pids were folded back into
            # the labelled person they turned out to be.
            "merges": self.merges,
            "merged": dict(self.merged),
            "assignments": self.assignments,
            "evidence_expired": self.evidence_expired,
            # TASK 36 PART I: THE ONE THING A STAGE MUST DO TO BE READABLE IS
            # PUT ITS COUNTERS IN A DICT CALLED `counters`. `tick.stage_counters`
            # walks every stage's `describe()` and collects exactly that dict,
            # by the path it was found at, with no list of names anywhere -- so
            # a counter added here tomorrow appears on `tick_summary` with no
            # edit to `tick.py`. `expirations` and `wakes_withheld_labelled`
            # MOVED HERE from the top level of this dict, where they sat beside
            # the thresholds and were collected by nothing: Part G's own count
            # reached the replay report only (`SELECT COUNT(*) FROM ledger WHERE
            # json LIKE '%wakes_withheld_labelled%'` was 0 the night it landed).
            # The names are unchanged, because both are quoted in results 35.
            #
            # TASK B.0.1 MOVED `absorbs` AND `bank_withheld` HERE FOR EXACTLY
            # THAT REASON, IN THE SAME DICT, THIRTEEN DAYS LATER. From task 35
            # B.2 (2026-09-13) until 2026-09-26 they sat at the top level beside
            # the thresholds, collected by nothing, so the two arms of the banking
            # gate appeared in NO ledger row ever written: results 113 A.3
            # (census A.3-2) read `json LIKE '%absorbs%'` 0 and
            # `'%bank_withheld%'` 0 all-time, against 17,701 for
            # `wakes_withheld_labelled` -- the control, and the one that IS in
            # this dict.
            #
            # WHY IT MATTERED MORE THAN THE OTHERS. The bank gate is a
            # CONJUNCTION (`bank_gate_arms`: the dwell past
            # `ANON_WAKE_DWELL_S` AND the track attentive; `bank_is_open` is
            # that verdict as one bool) and its `attentive`
            # half is durable NOWHERE. It is published only to `faces.json`, a
            # `RuntimeDirectory` file rewritten every tick with no history, and
            # `json_type(json,'$.attentive')` is NULL on all 3,720 presence rows
            # (results 113 A.3). So "how often did the gate say yes, and how
            # often no" had no answer but a reconstruction from the presence
            # timeline. These two counters ARE that answer: `absorbs` is the
            # gate saying yes, `bank_withheld` the same gate saying no, both
            # incremented in `_assign_one` (from `assign_tick`) on the two
            # branches of ONE `bank_gate_arms(...)` verdict, itself inside `if
            # best_cos >= ABSORB_MIN_COS`, so their sum is exactly every
            # observation that
            # cleared the absorb bar against a matched person and neither arm
            # alone is that number.
            #
            # Scalars only, by Part I's rule -- a nested dict here is dropped
            # from the row (loudly, but dropped). `merged` and `bank_gate` are
            # records, not counters, and stay where they are.
            #
            # EVERY COUNTER IN THIS DICT IS CUMULATIVE FOR THE LIFE OF THE
            # PROCESS, AND `tick_summary` CARRIES BOTH KINDS. Each is set to 0
            # in `__init__` and only ever incremented; nothing resets one. The
            # `window_s`, `ticks` and `faults` beside them on the same row ARE
            # per window (`tick.WindowCounters`, replaced in
            # `tick.PerceptionTick.write_summary` after every append), so two
            # neighbouring fields of one row mean different things. A reader
            # wanting a rate takes the DELTA between two scrapes OF THE SAME
            # PROCESS and never integrates one of these figures over a window:
            # results 113 A.3 read 180,310 `persons.tracker.camera_motion.shifts`
            # and that is one process's ticks, not the day's. A fresh process
            # starts every counter here at 0, so a delta across a restart is
            # negative or meaningless, and the process boundary is found by the
            # RESET (or the pid), never by the second a restart was ordered --
            # the dying process can write one last row in that second (task 111).
            "counters": {
                # Task 35 Part D: rows the 14-day sweep dropped, which is also
                # the number of crop directories it asked to have deleted.
                "expirations": self.expirations,
                # Task 35 Part G.2: unknown-dwell wakes refused because the pid
                # was bound to a labelled person on the tick they came due.
                "wakes_withheld_labelled": self.wakes_withheld_labelled,
                # Task 36 Part H.2: observations that matched no person and
                # came from a track already carrying an identity -- answered
                # with that track's own pid rather than clustered towards a
                # mint. Every one is a step towards a re-mint that did not
                # happen; 0 on a tick where the face matches its own bank.
                "identity_pid_kept": self.identity_pid_kept,
                # Task 36 Part H.2: a track in its linger with no live pid --
                # no answer, and again no mint.
                "linger_unassigned": self.linger_unassigned,
                # Task 36 Part H.3: dwell wakes refused because the pid's track
                # is in its linger.
                "wakes_withheld_lingering": self.wakes_withheld_lingering,
                # TASK 113 B.3 (Ryan, 2026-09-28): mints refused for a track
                # that had not moved and was not recognised. A real person is
                # here for a tick or two before minting; a picture on the wall
                # is here for its whole life. THE ONE NUMBER THAT SEPARATES THE
                # GUARD WORKING FROM THE GUARD REFUSING PEOPLE.
                "mint_withheld": self.mint_withheld,
                # BRIEF 414 (2): would-be anon ids refused because every person
                # in frame was already identified -- candidates, once per
                # cluster -- and the ticks they were refused on.
                "anon_suppressed": self.anon_suppressed,
                "anon_suppressed_ticks": self.anon_suppressed_ticks,
                # TASK 237: appends, beside `absorbs`' gate openings. See
                # `__init__` -- the pair's difference is the bank's in-place
                # turnover.
                "bank_appends": self.bank_appends,
                # TASK B.0.1, the two arms of the banking gate. Task 35 B.2's
                # own numbers, moved here from the top level of this dict so
                # they reach `tick_summary.stage_counters['persons.ledger']`
                # instead of the replay report alone.
                #
                # `absorbs`: observations that cleared `ABSORB_MIN_COS` against
                # a matched person AND passed `bank_is_open` -- the durable bank
                # learnt a prototype. THE GATE SAID YES.
                "absorbs": self.absorbs,
                # `bank_withheld`: the same observations, same bar, with
                # `bank_is_open` SHUT -- under `ANON_WAKE_DWELL_S` of dwell, or
                # the track not attentive. The visit's own in-memory evidence
                # was still taken, so the face goes on matching itself; only
                # the bank did not learn. THE GATE SAID NO.
                "bank_withheld": self.bank_withheld,
                # TASK 113 B.0.3: WHICH ARM SAID IT. B.0.1 shipped this dict
                # with a comment admitting "which of the two is not recorded
                # here"; these three record it. They are DISJOINT and they SUM
                # to `bank_withheld`, which is unchanged and still the total:
                #
                #     bank_withheld_dwell + bank_withheld_attention
                #         + bank_withheld_both == bank_withheld
                #
                # A reader checks that identity on any one row before reading
                # any of the three, because it is the one arithmetic the four
                # numbers must satisfy and a wired-to-the-wrong-branch counter
                # breaks it while every individual figure still looks sane.
                #
                # `_dwell`: the dwell arm alone was shut -- the track WAS
                # attentive and had not yet been present for
                # `ANON_WAKE_DWELL_S`. The bank learns this face as soon as the
                # person stays, so this is the guard's DELAY, and every real
                # visit pays some of it.
                "bank_withheld_dwell": self.bank_withheld_dwell,
                # `_attention`: the attention arm alone was shut -- past the
                # dwell, present, and rules 3 says the head has not faced the
                # robot inside `ATTENTION_WINDOW_S`. Nothing about waiting
                # longer fixes this one, so it is the guard's REFUSAL: the
                # identity cost of a person who is there and does not look.
                "bank_withheld_attention": self.bank_withheld_attention,
                # `_both`: both arms shut, counted ONCE here and not added to
                # either arm above. One conjunction that said no is one "no";
                # two increments would inflate the total the other two are read
                # against. It is the bulk of an ordinary arrival's first
                # seconds (a fresh face is neither 20 s old nor yet carrying
                # two yaw samples), so it is named rather than folded in.
                "bank_withheld_both": self.bank_withheld_both,
            },
        }


__all__ = [
    "ABSENT_RESET_S", "ABSORB_MIN_COS", "ANON_HYSTERESIS_OFFSET",
    "ANON_HYSTERESIS_WINDOW_S", "ANON_THETA", "ANON_THETA_BRACKET",
    "ANON_THETA_PRE", "ANON_THETA_PRE_OFFSET", "ANON_WAKE_DWELL_S", "AnonLedger",
    "BRIGHTNESS_EDGES", "BankGateArms", "CONSOLIDATE_EVERY_S",
    "CONSOLIDATE_MIN_COS",
    "CONSOLIDATE_MIN_PAIRS", "DWELL_CONTINUOUS_GAP_S", "EXPIRED_QUEUE_CAP",
    "K_PROTOTYPES",
    "MINT_FRAMES", "MINT_WINDOW_S", "Observation", "PROV_TTL_S", "Person",
    "Prototype", "Provisional", "ROLL_EDGES", "TTL_DAYS", "TTL_S",
    "UNKNOWN_ARRIVAL_MOOD_REFRACTORY_S", "Wake", "YAW_EDGES",
    "bank_gate_arms", "bank_is_open", "prototype_bucket",
]
