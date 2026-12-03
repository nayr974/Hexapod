"""BRIEF 756: A MOVEMENT WHILE HE TALKS (the follower design's F3, section 3.6).

The slim pass (751, builder A's `react` field) reads a stable partial of his
speech and may name ONE wordless act for what he just said. This module is
what performs it. The interface it consumes is one dict, the ACT:

    {"act": "none" | "look" | "tilt" | "antenna",
     "emotion": "<one of body.emotion.EMOTION_TAGS, or ''>",
     "at_partial_s": <float, seconds into his utterance the partial stood at>,
     "utterance_id": "<his utterance's id, stable across its partials>"}

`none` is the default and needs no reason: it decides nothing and moves
nothing. Anything else is put to THE ONE DECIDER (`moment.Gate.decide`, through
its one call site `MomentTask._decide`, via `MomentTask.decide_reaction`) as a
candidate of source `REACT_SOURCE` at a WORDLESS rung, and performed by the
answerer's own act path (`bid.Answerer.initiate`) the moment it is decided:

- `look` is rung 0, a glance at him (`who`); with nobody to look at it is
  refused `nobody`.
- `tilt` and `antenna` are rung 1, the emotion's own animation at rung 1's low
  intensity (the body has no separate tilt or antenna frame at a rung; the
  emotion's animation is both). An empty emotion is `bid.RUNG1_TAG`.

Its price (Ryan, his answer 3, 2026-12-02: "A movement from it is welcome in
the middle of my sentences"): the gate's ordinary terms, plus `react_term` on
the floor (`moment.react_term`): `REACT_ACT_W` for each act already performed
in the same utterance, and `REACT_AWAY_W` while he is looking away. No cap: a
strong want still clears it. His turn's damper does not apply (the act is his
turn still going).

NO AUDIO WHILE HE SPEAKS: there is no echo gate (the STT onset read of
12-02), so a sound of the robot's would be transcribed into his turn. Only
rungs 0 and 1 are reachable here (`REACT_RUNGS`); rung 2's tick is never
composed, and an emotion frame makes no sound on the body.

NOT DELAYED TO HIS PAUSE: `Reactor.act` decides and acts at once, on the call; it
waits for no speech end. The act lags his words by the slim pass's own time.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any

from . import rows

log = logging.getLogger("brain.social.react")

#: The candidate's producer name, which the gate's react term keys on.
REACT_SOURCE = "react"
ACT_NONE = "none"
ACT_LOOK = "look"
ACT_TILT = "tilt"
ACT_ANTENNA = "antenna"
ACTS = (ACT_NONE, ACT_LOOK, ACT_TILT, ACT_ANTENNA)
#: Each act's wordless rung. Never rung 2 (its tick is a sound) or 3.
RUNG_OF: dict[str, int] = {
    ACT_LOOK: rows.RUNG_GLANCE,
    ACT_TILT: rows.RUNG_EMOTION,
    ACT_ANTENNA: rows.RUNG_EMOTION,
}
REACT_RUNGS = frozenset(RUNG_OF.values())
#: What an act is worth above its rung's cost: the wordless occasion's own
#: margin (`moment.WORDLESS_MARGIN`), so the first act at a neutral welcome
#: clears its rung and the gate's terms are what refuse.
#: The candidate's meta keys the gate reads (`moment.react_term`).
META_PRIOR = "react_prior_acts"
META_AWAY = "react_looking_away"
META_UTTERANCE = "utterance_id"
META_AT = "at_partial_s"

REFUSED_NONE = "none"
REFUSED_INVALID = "invalid"
REFUSED_NOBODY = "nobody"


def parse(act: Any) -> dict[str, Any] | None:
    """The act dict checked, or None when it is not one. PURE.

    `act` one of `ACTS`; `emotion` '' or one of the body's tags (never the
    startle rung 3 forbids); `at_partial_s` a finite number >= 0;
    `utterance_id` a non-empty string (an int is taken as its string)."""
    from ..body.emotion import EMOTION_TAGS

    if not isinstance(act, Mapping):
        return None
    name = act.get("act")
    if name not in ACTS:
        return None
    emotion = act.get("emotion") or ""
    if not isinstance(emotion, str) or (emotion and (emotion not in EMOTION_TAGS
                                                     or emotion == rows.RUNG3_FORBIDDEN_TAG)):
        return None
    at = act.get("at_partial_s")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) \
            or at < 0:
        return None
    uid = act.get("utterance_id")
    if isinstance(uid, int) and not isinstance(uid, bool):
        uid = str(uid)
    if not isinstance(uid, str) or not uid.strip():
        return None
    return {"act": name, "emotion": emotion, "at_partial_s": float(at),
            "utterance_id": uid.strip()}


def candidate(act: Mapping[str, Any], *, who: str | None, prior_acts: int,
              looking_away: bool) -> Any:
    """The gate's candidate for a parsed, non-`none` act. PURE."""
    from mind.candidates import Candidate

    from . import moment

    rung = RUNG_OF[act["act"]]
    return Candidate(
        source=REACT_SOURCE, target=who if rung == rows.RUNG_GLANCE else None,
        value=moment.RUNG_COST[rung] + moment.WORDLESS_MARGIN, lowest_rung=rung,
        why=f"react:{act['act']}",
        meta={"emotion": act["emotion"], META_PRIOR: int(prior_acts),
              META_AWAY: bool(looking_away), META_UTTERANCE: act["utterance_id"],
              META_AT: act["at_partial_s"]})


class Reactor:
    """Performs the slim pass's acts through the one decider. One per
    `MomentTask` (its decider) and answerer; it keeps, per utterance, how many
    acts it has performed (`acts_in`), for the price. A new utterance id
    forgets the older ones: the count is the utterance's, never a clock's."""

    def __init__(self, task: Any, answerer: Any, *, present: Any = None) -> None:
        #: the `MomentTask` whose `decide_reaction` is the one decider's path.
        self._task = task
        self._answerer = answerer
        #: `() -> list[str]`, who is present (the gate's `present`); None is
        #: nobody known.
        self._present = present
        self._utterance: str | None = None
        self._acts = 0

    def acts_in(self, utterance_id: str) -> int:
        return self._acts if utterance_id == self._utterance else 0

    def act(self, act: Any, *, who: str | None = None,
                looking_away: bool = False) -> dict[str, Any]:
        """Decide and, when decided, perform the act NOW. Never raises.

        `who` is the person speaking (the glance's target); `looking_away` is
        whether he is looking away from the robot (the scene's `attentive`
        false). Returns the gate's decision with `react` (the parsed act) and
        `row` (the act row, or None), or `{"act": False, "why": ...}` for
        `none`, an invalid act, or a look at nobody."""
        parsed = parse(act)
        if parsed is None:
            return {"act": False, "why": REFUSED_INVALID}
        if parsed["act"] == ACT_NONE:
            return {"act": False, "why": REFUSED_NONE, "react": parsed}
        uid = parsed["utterance_id"]
        if uid != self._utterance:
            self._utterance, self._acts = uid, 0
        rung = RUNG_OF[parsed["act"]]
        if rung == rows.RUNG_GLANCE and not (isinstance(who, str) and who):
            return {"act": False, "why": REFUSED_NOBODY, "react": parsed}
        cand = candidate(parsed, who=who, prior_acts=self._acts, looking_away=looking_away)
        try:
            present = list(self._present() if callable(self._present) else [])
            decision = dict(self._task.decide_reaction(cand, episode=f"react:{uid}",
                                                       present=present, who=who))
        except Exception:  # noqa: BLE001 - a reaction never costs his turn
            log.warning("react: the decision failed", exc_info=True)
            return {"act": False, "why": "failed", "react": parsed}
        decision["react"] = parsed
        decision["row"] = None
        if not decision.get("act"):
            return decision
        try:
            row = self._answerer.initiate(
                rung=rung, who=who, why=f"react:{parsed['act']}",
                in_conversation=True, beeps=False, speaking=False,
                emotion=parsed["emotion"] or None)
        except Exception:  # noqa: BLE001 - a reaction never costs his turn
            log.warning("react: the act failed", exc_info=True)
            row = None
        decision["row"] = row
        if row is not None:
            self._acts += 1
        return decision


def late_sink(reactor: Reactor, scene: Any) -> Any:
    """BRIEF 756 on 751's interface: `LateContext.reacted`'s callable. The
    slim pass's `Reaction` is put in this module's act shape ({act, emotion,
    at_partial_s, utterance_id}, the id `<session>:<utterance>`) and handed to
    `reactor.act`, the one decider. `scene()` reads the social scene row:
    the person looked at is the attentive one present (else the first), and
    he is looking away when that person is not attentive. Never raises."""

    def reacted(reaction: Any) -> Any:
        try:
            got = scene() or {}
        except Exception:  # noqa: BLE001 - an unread scene is nobody known
            got = {}
        people = [p for p in (got.get("people") or ()) if isinstance(p, Mapping)
                  and isinstance(p.get("who"), str) and p.get("who")]
        person = next((p for p in people if p.get("attentive")),
                      people[0] if people else None)
        who = str(person["who"]) if person is not None else None
        away = bool(person is not None and not person.get("attentive"))
        act = {"act": getattr(reaction, "act", None),
               "emotion": getattr(reaction, "emotion", "") or "",
               "at_partial_s": float(getattr(reaction, "at_partial_s", 0.0) or 0.0),
               "utterance_id": f"{getattr(reaction, 'session_id', '')}:"
                               f"{getattr(reaction, 'utterance', 0)}"}
        return reactor.act(act, who=who, looking_away=away)

    return reacted


__all__ = [
    "ACTS", "ACT_ANTENNA", "ACT_LOOK", "ACT_NONE", "ACT_TILT", "META_AWAY", "META_PRIOR",
    "REACT_RUNGS", "REACT_SOURCE", "RUNG_OF", "Reactor", "candidate", "late_sink", "parse",
]
