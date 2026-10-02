"""TASK 135 PART A, plan C2: answering. Rungs 0 and 1 only.

**THE PERSON'S BIDS COME FIRST** (design 3.4, requirement 2). RRRobot answered
gestures, arrivals, strangers, touch and sound; what it never answered was a
bare LOOK. This module answers two bids and nothing else:

  * TURNS TO LOOK AT THE ROBOT, detected by a `social.opening` row of kind
    `attentive_episode`: answered with a `glance` (rung 0) if the policy is not
    already `follow`, and with `emotion curious 0.2` (rung 1) once the episode
    has lasted >= 2 s.
  * SAYS SOMETHING TO THE ROOM, detected by a `social.opening` row of kind
    `ambient_gate`: answered with a `glance`. B1's five-minute habituation is
    ALREADY applied by the scene that wrote the row, so it is not re-applied
    here -- one place decides how often the room's talk is worth a look.
  * A TOUCH IS NOT A BID (RYAN-DECISIONS 20), and an addressed utterance is the
    turn system's, not this module's.

IT FIRES ON THE OPENING ROW, NEVER ON THE RAW FLIP (deviation 3, brief 135).
`person.attentive_flip` fires about 100 times per present hour with a p25 dwell
of 6.6 s (results 130 s1), and task 131 put the hold -- >= 10 s not attentive,
then attentive held >= 5 s -- in the scene that writes the opening. So the
habituation and the hold both live upstream, and this module's job is to decide
whether to ANSWER an opening that already deserves answering. Reading the flip
here would reintroduce the hundred.

NOTHING HERE SPEAKS. A glance and an antenna emotion are rungs 0 and 1; speech
is D3's and is not in this task. Behind `BRAIN_SOCIAL_ANSWER`, allowlist form,
default off.

TWO RULES THAT ARE EASY TO GET WRONG AND ARE WHY THE ROWS LOOK AS THEY DO:

  * `delivered` COMES FROM THE QUEUED COUNT of `Hub.broadcast_robot`, which
    returns `(queued, dropped)`. A robot with no client takes every decision and
    reaches nobody; an outcome scored on such an act would be scoring the
    brain's own intention. So `delivered` is `queued > 0`, and an undelivered act
    still writes its `social.act` row -- the decision happened and the record
    says it reached nothing.
  * OUTCOMES ARE SCORED ON THE LEVEL, never the edge. A held gaze reads positive
    for as long as it is held; scoring the instant would miss the behaviour
    entirely, and the plan names the mutant that does it.
"""

from __future__ import annotations

import datetime as _dt
import logging
import time
from collections.abc import Callable
from typing import Any

from ..body.v2 import build_emotion
from . import rows

log = logging.getLogger("brain.social.bid")

WRITER = "brain.social.bid"

#: The knob, allowlist form, default off.
ANSWER_ENV = "BRAIN_SOCIAL_ANSWER"

#: Rung 1's frame, exactly as design 3.4 writes it: the antennas, at a low
#: intensity, and the tag the emotion map already normalises `intrigued` and
#: `interested` onto (`body/emotion.py:185-187`).
RUNG1_TAG = "curious"
RUNG1_INTENSITY = 0.2


def answerable(*, kind: str, speaking: bool, resting: bool,
               cooldown_left_s: float) -> bool:
    """Whether an opening of `kind` may be answered at all.

    THREE REFUSALS, each a different question, and NONE of them about the kind:

      * `speaking` -- the robot is talking, and an act now competes with its own
        voice (plan C2: "no act while `speaking` or `resting`");
      * `resting` -- read from the same in-process scalar C1 reads, never from
        the `body.rest` row (deviation 2);
      * the per-person cooldown, so a person who glances up repeatedly is not
        answered on every glance. A refractory, not a daily cap (D2's ruling).

    THE VOCABULARY LIVES IN `rung_for` AND NOWHERE ELSE. This function had a
    fourth refusal -- a kind check -- and the audit scored its removal as a HOLE:
    `rung_for` already returns None for every kind it does not map, so the two
    guards covered the same ground and neither could be shown to matter. One
    place decides which bids exist, which is also the place that decides what
    answers them; `kind` stays in the signature because the call site reads more
    honestly with it and a future condition may well be kind-specific.
    """
    del kind                               # the vocabulary is `rung_for`'s
    if speaking or resting:
        return False
    return cooldown_left_s <= 0.0


def rung_for(*, kind: str, episode_s: float | None, policy_kind: str | None) -> int | None:
    """Which rung answers this opening, or None for "nothing to do".

    RUNG 0 IS A GLANCE AND IT IS SKIPPED WHEN THE ROBOT IS ALREADY LOOKING. "if
    the policy is not already `follow`, a `glance`" (3.4) -- a glance at someone
    the head is already following is a no-op the person cannot see, and writing
    an act row for it would put undeliverable acts in the census.

    RUNG 1 IS ADDITIVE AND NEEDS THE EPISODE TO HAVE LASTED: ">= 2 s". An
    episode length of None is NOT zero -- it is "the opening row did not say" --
    so it declines rather than guessing short.
    """
    if kind == rows.OPENING_AMBIENT_GATE:
        return None if policy_kind == "follow" else rows.RUNG_GLANCE
    if kind != rows.OPENING_ATTENTIVE:
        return None
    if episode_s is not None and episode_s >= rows.EPISODE_RUNG1_S:
        return rows.RUNG_EMOTION
    if policy_kind == "follow":
        return None
    return rows.RUNG_GLANCE


def act_row(*, ts: str, kind: str, rung: int, who: str | None, why: str,
            opening: str | None, delivered: bool, clients: int,
            openness: str, f: float | None) -> dict[str, Any]:
    """`social.act`: one row per act TRIED, delivered or not."""
    return {"event": rows.ACT, "ts": ts, "kind": kind, "rung": int(rung),
            "who": who, "why": why, "opening": opening,
            "delivered": bool(delivered), "clients": int(clients),
            "openness": openness,
            "f": None if f is None else round(float(f), 4)}


def outcome_row(*, ts: str, act: str, kind: str, rung: int, who: str | None,
                verdict: str, level: Any, window_s: float) -> dict[str, Any]:
    """`social.outcome`: only for a DELIVERED act, and on the LEVEL.

    `posterior` is ANSWERED and never pooled with initiations (design 3.4,
    HRI 8): the same glance answering a look and starting an interaction are
    different evidence about different questions, and one posterior over both
    would learn neither.
    """
    if verdict not in rows.OUTCOME_VERDICTS:
        raise ValueError(f"not a verdict: {verdict!r}")
    return {"event": rows.OUTCOME, "ts": ts, "act": act, "kind": kind,
            "rung": int(rung), "who": who, "verdict": verdict,
            "posterior": rows.POSTERIOR_ANSWERED, "window_s": float(window_s),
            "level": level}


def verdict_for(*, attentive_after: bool | None) -> str:
    """The LEVEL read after the window: still attending, or not.

    `None` -- the person left, or the roster could not say -- is NEUTRAL and not
    negative: an absent reading is not evidence the act failed, and scoring it
    negative would teach the posterior that answering drives people away.
    """
    if attentive_after is None:
        return rows.OUTCOME_NEUTRAL
    return rows.OUTCOME_POSITIVE if attentive_after else rows.OUTCOME_NEGATIVE


def _iso(epoch: float) -> str:
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


class Answerer:
    """C2: turns a `social.opening` row into an act at rung 0 or 1, and scores it.

    IT OWNS NO STATE THE MOMENT ALREADY HOLDS. The cooldowns live on `Moment`
    (one row, one truth), the habituation lives in the scene that writes the
    opening, and the hold lives in the opening's own detector. What is here is
    the decision and the two rows.
    """

    def __init__(
        self, store: Any, moment: Any, *, hub: Any = None, relay: Any = None,
        session_id: str = "", clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._store = store
        self._moment = moment
        self._hub = hub
        self._relay = relay
        self._session_id = session_id
        self._clock = clock
        self._wall = wall
        self.acts = 0
        self.delivered = 0
        self.declined = 0
        self.outcomes = 0
        #: Acts awaiting their outcome window: (deadline, act row).
        self._pending: list[tuple[float, dict[str, Any]]] = []

    def answer(self, opening: dict[str, Any], *, speaking: bool = False,
               episode_s: float | None = None) -> dict[str, Any] | None:
        """One opening in, one `social.act` row out (or None). Writes the row.

        An act row is written even when the frame reached nobody, because the
        DECISION is the thing being recorded and "it reached nothing" is part of
        it. Nothing is written when the answer is "do nothing" -- a declined
        opening is the detector working, not an act.
        """
        kind = str(opening.get("kind") or "")
        who = opening.get("who")
        resting = self._moment.rest_factor() <= 0.0
        left = self._cooldown_left(who)
        if not answerable(kind=kind, speaking=speaking, resting=resting,
                          cooldown_left_s=left):
            self.declined += 1
            return None
        rung = rung_for(kind=kind, episode_s=episode_s,
                        policy_kind=getattr(self._moment, "_policy_kind", None))
        if rung is None:
            self.declined += 1
            return None
        queued = self._send(rung, who)
        row = act_row(
            ts=_iso(self._wall()),
            kind=rows.ACT_GLANCE if rung == rows.RUNG_GLANCE else rows.ACT_EMOTION,
            rung=rung, who=who, why=kind, opening=opening.get("event"),
            delivered=queued > 0, clients=queued,
            openness=self._moment.openness,
            f=self._moment.focus_of(who) if isinstance(who, str) else None)
        self._append(row)
        self.acts += 1
        if queued > 0:
            self.delivered += 1
            #: ONLY A DELIVERED ACT GETS AN OUTCOME, which is why the pending
            #: list is appended to here and not above the send.
            self._pending.append((self._clock() + rows.OUTCOME_WINDOW_S, row))
        if isinstance(who, str):
            self._moment._cooldowns[who] = self._clock() + rows.ACT_COOLDOWN_S
        return row

    def score(self, *, attentive: dict[str, bool] | None = None) -> list[dict[str, Any]]:
        """Score every pending act whose window has closed. On the LEVEL.

        `attentive` is the roster's current reading per person -- a LEVEL, read
        now, not an edge remembered from the moment of the act. A person missing
        from it reads None, which is neutral.
        """
        now = self._clock()
        due = [(deadline, row) for deadline, row in self._pending if now >= deadline]
        self._pending = [(d, r) for d, r in self._pending if now < d]
        written: list[dict[str, Any]] = []
        for _deadline, act in due:
            who = act.get("who")
            level = None if attentive is None or not isinstance(who, str) \
                else attentive.get(who)
            row = outcome_row(
                ts=_iso(self._wall()), act=act.get("why") or "", kind=act["kind"],
                rung=act["rung"], who=who, verdict=verdict_for(attentive_after=level),
                level=level, window_s=rows.OUTCOME_WINDOW_S)
            self._append(row)
            self.outcomes += 1
            written.append(row)
        return written

    # ---- the seams ---------------------------------------------------

    def _send(self, rung: int, who: Any) -> int:
        """The frame, through `broadcast_robot`. Returns the QUEUED count.

        Rung 0 is a policy on the relay rather than a frame of its own: the relay
        is the one writer of the gaze slot (design 3.1), so a glance is set as a
        policy and the relay pushes the targets. Its "queued" is therefore the
        relay's own client count, which is what `delivered` has to mean for it.
        """
        try:
            if rung == rows.RUNG_GLANCE:
                return self._glance(who)
            frame = build_emotion(RUNG1_TAG, RUNG1_INTENSITY)
            if self._hub is None:
                return 0
            queued, _dropped = self._hub.broadcast_robot(self._session_id, frame)
            return int(queued)
        except Exception:  # noqa: BLE001 - an act never costs a turn
            log.warning("bid: send failed (rung %s)", rung, exc_info=True)
            return 0

    def _glance(self, who: Any) -> int:
        from ..body.gaze_policy import Glance
        if self._relay is None:
            return 0
        dwell = sum(rows.GLANCE_ASIDE_DWELL_S) / 2.0
        self._relay.set_policy(Glance(who=who if isinstance(who, str) else None,
                                      dwell_s=dwell), now=self._clock())
        robots = getattr(self._hub, "robot_clients", None)
        if callable(robots):
            return int(len(robots(self._session_id) or ()))
        return 1 if self._hub is not None else 0

    def _cooldown_left(self, who: Any) -> float:
        if not isinstance(who, str):
            return 0.0
        until = getattr(self._moment, "_cooldowns", {}).get(who)
        if until is None:
            return 0.0
        return max(0.0, until - self._clock())

    def _append(self, row: dict[str, Any]) -> None:
        try:
            self._store.append("ledger", {"source": rows.SOURCE, "json": row},
                               writer=WRITER)
        except Exception:  # noqa: BLE001
            log.warning("bid: ledger append failed", exc_info=True)

    def describe(self) -> dict[str, Any]:
        return {"acts": self.acts, "delivered": self.delivered,
                "declined": self.declined, "outcomes": self.outcomes,
                "pending": len(self._pending)}


__all__ = [
    "ANSWER_ENV",
    "RUNG1_INTENSITY",
    "RUNG1_TAG",
    "Answerer",
    "WRITER",
    "act_row",
    "answerable",
    "outcome_row",
    "rung_for",
    "verdict_for",
]
