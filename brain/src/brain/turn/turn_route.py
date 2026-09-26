"""Where a final that lands mid-reply goes: NEW, MERGE or SUPERSEDE.

TASK 48 PART B. Pure, stdlib-only, data-in/route-out -- the same shape as
`RRRobot robot/src/rrrobot/voice/turn_route.py:67-91`, which this **lifts the
structure of and corrects the speaker test of**. RRRobot is read-only and is
not modified by this build; it is cited, never edited.

--------------------------------------------------------------------------
THE RULING THIS IMPLEMENTS (results 48 Part C.0, from Ryan's own words)
--------------------------------------------------------------------------

  **The newest utterance wins** -- a barge cancels the current reply *and
  every queued reply to earlier turns*, and `_finalize` does not promote on a
  barge.  (That half lives in `engine.py`: `abort(..., drop_queued=True)`.)

  **A continuation is one turn** -- a final arriving inside the merge window
  aborts the in-flight run and resends the joined text, **regardless of
  whether that reply's audio has started**.  (This module's MERGE.)

The "before first audio" gate that the candidate list carried was measured and
dropped: results 48 Part A, on the worst observed run (eight finals in 17.09 s,
2026-09-19T08:10:53.996-08:11:11.090Z), found that **every one of the four
barges arrived AFTER the previous run's first audio**, so a first-audio gate
would have caught none of them (n=4 barges, population = that run, span 17.09 s).

--------------------------------------------------------------------------
WHY THE SPEAKER TEST IS INVERTED, AND WHAT IT WOULD HAVE COST NOT TO
--------------------------------------------------------------------------

RRRobot's test is POSITIVE identity::

    same_speaker = bool(i.speaker) and bool(i.inflight_speaker) and i.speaker == i.inflight_speaker

Both labels must be truthy AND equal, so **an absent label falls through to
SUPERSEDE** -- which means the original route would have failed the very case
it exists for whenever the diarizer went quiet or renumbered. Results 48
Part A.2 measured that against this robot's rows: of the **35 adjacent final
pairs plausibly one utterance** (arrival gap <= 12 s, out of 143 adjacent
pairs, session `reachy`, 2026-09-18T16:32Z -> 2026-09-19T08:32Z), **12 have no
usable label on one side at all**, and in **2 more the cluster label flipped
mid-conversation while the person did not** (08:16:01Z; the face binding says
`Ryan` at 0.916 on both sides). A positive-identity gate refuses 14 of 35; a
cluster-EQUALITY gate wrongly refuses the 2.

So the test here is **"NOT a different confirmed speaker"**, never "the same
speaker". The merge is permitted unless something positively contradicts it.

VETO SOURCES, RANKED (Part A.2, "Which of the four can be lifted today"):

  1. **The bound name differs** -- authoritative. `speaker_bindings`
     (`<epoch>:<turn_seq>:<speaker_N>`) is face-bound to a name at 0.939-0.983
     on four of the five turns in the run of eight and is never inherited by a
     later turn. Two different names is the one signal that means two people.
  2. **The cluster label differs AND `n_present` > 1** -- the second witness.
     A cluster difference on its own is not evidence: it flipped on the same
     person twice in 35 pairs. It only counts when the room says there was
     somebody else in it to be. `n_present` must therefore be ON THE ROW or
     this veto is unauditable -- see `row_keys.TURN_ADMITTED_*`, which is this
     build's answer to Part A.2's "`n_present` is recorded nowhere after
     01:57Z".
  3. **Absent, uncertain or refused label -> MERGE.** Not a veto. This is the
     inversion, stated as a rule.

The diarizer epoch is NOT a veto of its own, and that is a deliberate
departure from RRRobot's `i.speaker_epoch == i.inflight_epoch`. An epoch is
minted per STT socket and a reconnect renumbers from `speaker_0`, so a
DIFFERING epoch does not mean a different person -- it means **the cluster
labels are not comparable**. So a differing epoch disqualifies witness 2
(the labels cannot be compared, so they cannot disagree) and leaves witness 1,
which is face-bound and epoch-independent, untouched. Under RRRobot's rule a
reconnect mid-utterance fell to SUPERSEDE; under this one it falls to MERGE
unless a name says otherwise, which is the same correction as above.

--------------------------------------------------------------------------
OVERHEAR IS NOT BUILT. RECORDED UNTESTED.
--------------------------------------------------------------------------

`Route.OVERHEAR` is absent from this enum on purpose and is **UNTESTED, not
deferred-with-a-stub**. OVERHEAR must **positively identify a different KNOWN
speaker** in order to decline to cancel a reply -- it is the one route whose
decision the label has to make rather than merely veto -- and the cluster
label cannot supply that: measured over the same 35 pairs it **flipped on the
same person twice and was absent on 12**. The destination exists
(`turns.source='overheard'`, `chat.overheard` in `body/server.py`) and the
wake-names exist; only the identity half is missing. It becomes implementable
when BOTH sides are name-bound, which was true for **2 of 35 pairs**.

SUPERSEDE's speaker-discriminating sense ("a different speaker WITH the name",
a genuine redirect) is UNTESTED for the same reason. SUPERSEDE is lifted here
only as **the fallback** -- "everything else", which needs no label.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

#: THE TWO CONSTANTS ARE CARRIED FROM THE OLD APP AND ARE **UNSOURCED**.
#: `MERGE_WINDOW_S = 12.0` is RRRobot's `turn_route.py:39`; results 48
#: Part A.2 searched for a derivation and found none -- the implementation
#: plan states "`_MERGE_WINDOW_S = 12` (staleness)" with no number behind it
#: and the commit does not mention it. `MERGE_MAX_CHARS = 800` mirrors
#: RRRobot's `_SUPERSEDED_MAX_CHARS`, whose comment is a RATIONALE ("can't
#: grow without bound") and not a measurement; this repo's
#: `QUEUE_COALESCE_MAX_CHARS = 800` cites that one circularly. Results 48
#: Part A section 5's coverage table is the only sizing evidence that exists
#: (12.0 s catches 35 of 144 adjacent pairs, 24.3 %; 3.0 s catches 18, 12.5 %)
#: and it is what Ryan reads. **Both are settable** -- `RunEngine(
#: merge_window_s=, merge_max_chars=)` and both arguments of `route_final` --
#: precisely because neither is derived.
MERGE_WINDOW_S: float = 12.0
MERGE_MAX_CHARS: int = 800


class Route(Enum):
    NEW = "new"              #: nothing in flight -> an ordinary fresh turn
    MERGE = "merge"          #: a continuation -> abort the run, resend joined
    SUPERSEDE = "supersede"  #: everything else -> today's queue-and-coalesce
    #: RESULTS 111 NEXT-SLICE 26. An empty final: create nothing, join nothing,
    #: ack the caller, and end there.
    #:
    #: It exists because NEW WAS DOING TWO JOBS. Point 6's rule -- an empty
    #: final "must not create or extend a turn, and must not be joined as an
    #: empty segment" -- was expressed by returning NEW, and the engine read
    #: NEW inside its in-flight branch as "drop it" (`engine.py:770-786`). On
    #: the OTHER branch, with nothing in flight, NEW means its ordinary thing
    #: and starts a run. So the same answer meant "drop" or "run" depending on
    #: which caller asked, and the branch that starts runs never asked at all.
    DROP = "drop"


@dataclass(frozen=True)
class RouteInputs:
    """Everything the decision reads. Nothing here touches a store or a clock."""

    #: No run is in flight on this session.
    phase_idle: bool
    #: The in-flight run's text, "" if none.
    inflight_text: str
    #: Seconds since the in-flight turn was last stamped. Re-stamped per
    #: fragment by the merge, so the window RE-EXTENDS rather than being
    #: measured from the first fragment (RRRobot's order of operations, and
    #: `engine._merge_locked` here).
    inflight_age_s: float
    #: The arriving final's text.
    text: str
    #: Witness 1, both sides: the `speaker_bindings` name, or None when this
    #: voice is not face-bound. NOT the raw `speaker_N` tag -- a caller that
    #: cannot tell the two apart must pass None.
    inflight_bound_name: str | None = None
    bound_name: str | None = None
    #: Witness 2, both sides: the diarizer's cluster tag and the epoch it was
    #: minted under. Comparable only within one epoch.
    inflight_speaker: str | None = None
    inflight_epoch: str | None = None
    speaker: str | None = None
    speaker_epoch: str | None = None
    #: Witness 2's second half: how many people the room gate saw. 1 (or the
    #: blind fallback of 1) means a cluster difference has nobody to be.
    n_present: int = 1


def merge_veto(i: RouteInputs) -> str | None:
    """Why this merge is refused, or None to permit it.

    **The inverted test, and the whole of it.** Not "is this the same
    speaker" (RRRobot) but "is this a DIFFERENT CONFIRMED speaker". A missing,
    uncertain or refused label is not a difference and never refuses.
    """
    a, b = i.inflight_bound_name, i.bound_name
    if a and b and a != b:
        # Witness 1, authoritative. Two faces, two names: this is somebody
        # else and their words are not a continuation of the first person's.
        return f"bound-name:{a}!={b}"
    if a and b and a == b:
        # The 08:16:01Z case. The name is the authority and it AGREES, so the
        # cluster is not consulted at all -- a cluster-equality gate would
        # have wrongly refused both of the 2 pairs this describes.
        return None
    if i.n_present <= 1:
        # Witness 2 has no second witness. One person in the room (or a blind
        # fallback of 1, which reads the same integer and is not the same
        # fact) cannot produce two speakers, whatever the clusterer says.
        return None
    if not (i.inflight_speaker and i.speaker):
        return None                      # absent label -> merge (the inversion)
    if i.inflight_epoch != i.speaker_epoch:
        # Different sockets: the tags are positional and session-local, so
        # `speaker_1` on one epoch and `speaker_1` on another are not the same
        # claim and `speaker_1` vs `speaker_2` is not a disagreement. The
        # labels are incomparable, so witness 2 abstains.
        return None
    if i.inflight_speaker != i.speaker:
        return f"cluster:{i.inflight_speaker}!={i.speaker}@n_present={i.n_present}"
    return None


def is_empty_final(text: str | None) -> bool:
    """Whether this final has nothing in it. **ONE SPELLING, TWO READERS.**

    `route_final` below and `RunEngine.submit`'s idle branch both need this
    question, and a reader and a writer share the predicate as one function
    rather than as two expressions -- the same rule this repo keeps for a row
    key. Two spellings is how the in-flight path came to refuse an empty final
    while the idle path started a run for one.

    NOT `gateway_voice.session.has_speech`, AND THE DIFFERENCE IS DELIBERATE.
    That gate asks for an alphanumeric character, so `"..."` is not speech to
    it and the voice path withholds the `chat.send`. This asks only whether
    there is anything at all, which is the rule point 6 states and the
    behaviour every non-empty final has today. Making the route use
    `has_speech`'s definition would change how a punctuation-only final merges,
    which is a different question from this one; it is recorded in results 111
    as a divergence rather than settled here.
    """
    return not (text or "").strip()


def route_final(
    i: RouteInputs,
    *,
    window_s: float = MERGE_WINDOW_S,
    max_chars: int = MERGE_MAX_CHARS,
) -> Route:
    """Pick the route. Order, and every condition, is stated in the tests.

      1. the arriving final is empty                              -> DROP
      2. nothing in flight                                        -> NEW
      3. no different-confirmed-speaker veto
         AND the in-flight turn is younger than `window_s`
         AND joined length < `max_chars`                          -> MERGE
      4. everything else                                          -> SUPERSEDE

    **THE EMPTY CHECK IS FIRST, AND THAT ORDER IS THE FIX** (results 111
    next-slice 26). It used to sit below `phase_idle`, so a final arriving into
    a quiet session was answered NEW without its text ever being looked at.
    Emptiness is a property of the arriving final alone -- it does not depend on
    what is in flight, or on whether anything is -- so it is asked before
    anything about the session.
    """
    if is_empty_final(i.text):
        # PART C.0 POINT 6, AND IT IS A ROUTE CONDITION AND NOT A CALLER'S
        # COURTESY. The run of eight contains an empty final (position 7).
        # An empty final "must not create or extend a turn, and must not be
        # joined as an empty segment" -- so it is neither a MERGE (which would
        # abort a live run and rejoin it to nothing, costing a reply for no
        # words) nor a SUPERSEDE, AND NOT A NEW EITHER, which is what it
        # answered until 2026-09-25. The comment that stood here said "today's
        # admission path drops it: the gateway's `has_speech` refuses it before
        # `chat.send`", and that was true of the VOICE path and of no other
        # submitter -- a prose qualifier standing in for a check, on a pure
        # function every caller reaches.
        return Route.DROP
    if i.phase_idle:
        return Route.NEW
    if merge_veto(i) is not None:
        return Route.SUPERSEDE
    if i.inflight_age_s >= window_s:
        return Route.SUPERSEDE
    if len(i.inflight_text) + len(i.text) >= max_chars:
        return Route.SUPERSEDE
    return Route.MERGE


__all__ = [
    "MERGE_MAX_CHARS",
    "MERGE_WINDOW_S",
    "Route",
    "RouteInputs",
    "is_empty_final",
    "merge_veto",
    "route_final",
]
