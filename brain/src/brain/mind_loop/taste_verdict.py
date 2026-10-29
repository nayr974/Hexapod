"""TASK 300: the taste verdict miner's classifier, on the decision service.

`mind/taste.py`'s `tick` has taken a `classify` callable since task 14 and
never had one -- "the model call is Part C's" -- so the robot has had a taste
store for 44 nights and has never liked or disliked anything (results 263).
This module is the producer, and it lives in `brain/` rather than in `mind/`
for the reason `mind/pyproject.toml` states: `dependencies = []`, so `mind`
can import neither `brain` nor `perception` and cannot reach a decision
client. The loop hands the callable down; the miner stays dependency-free.

**ONE CLOSED-VOCABULARY QUESTION, 253'S SHAPE.** `questions.VERDICT` is
declared once beside the other four, its acting set is data
(`questions.VERDICT_MINTING`), and nothing about the question is spelled a
second time here.

**THE TARGET IS NOT A QUESTION ON THE SERVICE, AND THAT IS A STRUCTURAL FACT
RATHER THAN A PREFERENCE.** `client.Question.__post_init__` admits 2 to 6
options -- the engine's own shape -- and rule 123's candidate list is up to
FORTY (`taste.VERDICT_CANDIDATES`). A forty-option closed vocabulary does not
exist on this service, so the target is resolved HERE, constrained to the
candidate list the miner built, by the same containment rule
`taste.matches` uses on the receiving side; the service answers the part that
is genuinely a closed vocabulary. `accept_verdict` re-checks the target
against the candidate set either way, so a resolver fault cannot mint
something off the list. Results 300 section 2 records this and what it costs
(a line that praises one thing and damns another in one breath is resolved to
one target).

**THREE STATES, AND THE THIRD DOES NOT COLLAPSE INTO THE SECOND.**

  1. `likes` / `dislikes`   -- an answer that mints. Cursor advances.
  2. `neither` / `not_sincere` -- an answer that declines. Cursor advances.
  3. `unclear`              -- the engine CANNOT TELL. Cursor advances, and
     the shadow row says `unclear`, not `neither`.
  4. NO ANSWER (no client, timeout, 401, malformed) -- `VerdictUnavailable`,
     which `taste.tick` catches as rule 125's "stop the scan without advancing
     the cursor". It is not an option of the question and can never be read as
     one.

States 3 and 4 are the two this box keeps paying for. `consume` returns None
for BOTH "below the floor" and "there was no decision", so it is deliberately
not the thing that distinguishes them here: the client's own `None` is what
raises, and `consume` is called afterwards for its answer and for the inert
watch's feed.

**NOTHING THE ROBOT SAID LEAVES THIS MODULE IN A LOG LINE.** The spoken line
goes to the service as the question's state and nowhere else; the counters
below carry classes and lengths. (The repo has no privacy rule -- decision 107
-- so results may quote a line when a finding needs it; this is the token
rule, not a privacy one.)
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from mind.common import slug
from mind.taste import MATCH_WORD_MIN, Verdict

from ..decision import questions as _q
from ..decision.client import Decision

log = logging.getLogger("brain.mind_loop.taste_verdict")

#: How many candidates are shown to the service with the line. The miner's
#: list is up to 40 slugs; all of them fit well inside
#: `DECISION_MAX_STATE_CHARS` (8000), and the cap exists so one pathological
#: taste store cannot push the state over the bound and turn every call into a
#: `state_too_long` fallback -- which would read as an unreachable service.
STATE_CANDIDATES_MAX = 40


class VerdictUnavailable(Exception):
    """The service gave no answer. Rule 125: stop the scan, keep the cursor.

    Raised INTO `taste.tick`, which catches it, logs and breaks -- so it never
    reaches the scheduler and never raises into the mind loop. The brief's
    "writes one countable row" is `VerdictClassifier.counters()`, written by
    `MindLoop.tick_taste` once per tick whatever happened.
    """


def resolve_target(text: str, candidates: Sequence[str]) -> str | None:
    """Rule 123's constrained resolve: which candidate the line is about.

    Containment either way, or a whole word of at least `MATCH_WORD_MIN`
    characters -- `taste.matches`' rule, applied against the SPOKEN LINE
    rather than against a stored row, because here the candidate is known and
    the subject is the sentence.

    **THE LONGEST MATCH WINS, AND TIES GO TO THE EARLIER CANDIDATE.**
    `verdict_candidates` puts the room's objects first (rule 123), so a tie
    between a thing that is here and a thing the robot once had a feeling
    about resolves to the one in the room. A line that matches nothing
    resolves to None, which `accept_verdict` drops.
    """
    line = slug(text)
    if not line:
        return None
    best: tuple[int, int] | None = None
    best_key: str | None = None
    for index, candidate in enumerate(candidates):
        key = slug(candidate)
        if not key:
            continue
        hit = key in line
        if not hit:
            for word in key.split():
                if len(word) >= MATCH_WORD_MIN and re.search(
                        rf"\b{re.escape(word)}\b", line):
                    hit = True
                    break
        if not hit:
            continue
        score = (len(key), -index)
        if best is None or score > best:
            best, best_key = score, key
    return best_key


def build_state(text: str, candidates: Sequence[str]) -> str:
    """The question's state: the spoken line, then the candidate list.

    Its own function so a test can byte-compare it, the way
    `client.request_body` is. The candidates are the resolver's vocabulary and
    they are shown to the service too, because "the robot likes it" is not
    answerable without knowing what `it` could be.
    """
    shown = [slug(c) for c in candidates[:STATE_CANDIDATES_MAX] if slug(c)]
    return (
        f"The robot said out loud: {text}\n"
        f"Things in the room and subjects the robot has had feelings about: "
        f"{', '.join(shown) if shown else '(none)'}"
    )


def verdict_of(chosen: str, text: str, candidates: Sequence[str]) -> Verdict:
    """One answer, mapped onto the type the miner already has.

    The mapping is HERE and not at the call site for the reason
    `RESPONSE_TO_VERDICT` is in `questions.py`: it is part of the question's
    meaning. `answer` carries the engine's own word onto the shadow row, which
    is what keeps `unclear` from reading as `neither` to anybody counting.
    """
    polarity = int(_q.VERDICT_POLARITY.get(chosen, 0))
    target = resolve_target(text, candidates) if chosen in _q.VERDICT_MINTING else None
    return Verdict(
        target=target,
        polarity=polarity,
        #: `not_sincere` is the only option that says so. `unclear` is NOT
        #: insincere -- it is unknown -- and it declines on polarity 0
        #: instead, so the two reasons stay apart in `accept_verdict` too.
        sincere=chosen != _q.VERDICT_NOT_SINCERE,
        kind="topic",
        answer=chosen,
    )


class VerdictClassifier:
    """The callable `taste.tick` takes as `classify`. One call per line.

    Constructed ONLY behind `BRAIN_MIND_TASTE_VERDICTS` (`MindLoop._classifier`),
    which is what makes the knob's liveness a constructor the child's log
    names, rather than a field nobody reads.
    """

    def __init__(self, client: Any, *, min_p: float | None = None) -> None:
        self._client = client
        self.min_p = (float(_q.DEFAULT_MIN_P[_q.VERDICT.kind])
                      if min_p is None else float(min_p))
        #: Calls attempted, answers received, and the per-option tally. Four
        #: numbers that discriminate rather than one that cannot fail: a tick
        #: with `asked=12, answered=0` and a tick with `asked=12,
        #: answered=12, neither=12` are the same "nothing minted" and
        #: completely different faults.
        self.asked = 0
        self.answered = 0
        self.unavailable = 0
        self.not_consumed = 0
        self.by_answer: dict[str, int] = {}

    def counters(self) -> dict[str, Any]:
        """The countable row's payload. Classes and counts, never a line."""
        return {
            "asked": self.asked,
            "answered": self.answered,
            "unavailable": self.unavailable,
            "not_consumed": self.not_consumed,
            "min_p": self.min_p,
            "by_answer": dict(self.by_answer),
        }

    def __call__(self, text: str, candidates: Sequence[str]) -> Verdict:
        self.asked += 1
        state = build_state(text, candidates)
        #: **THE BLOCKING PRIMITIVE, ON PURPOSE AND OFF THE LOOP.**
        #: `MindLoop.tick_taste` runs the whole miner inside
        #: `asyncio.to_thread`, so this thread is not the event loop and
        #: `client.py`'s own rule -- "a sync caller that is not on the loop
        #: may use it" -- is met. `decide_nowait` would be wrong here rather
        #: than merely slower: it defers and answers None, and a None from a
        #: deferral is indistinguishable at this seam from a dead service, so
        #: rule 125 would stop the scan on every first pass and the cursor
        #: would never move. Allowlisted by name in
        #: `tests/rules/test_decision_off_the_loop.py`.
        decision: Decision | None = self._client.decide(state, _q.VERDICT)
        if decision is None:
            self.unavailable += 1
            raise VerdictUnavailable("the decision service did not answer")
        self.answered += 1
        chosen = _q.consume(decision, min_p=self.min_p)
        if chosen is None:
            #: The floor is 0.0 today, so this cannot fire -- and it is
            #: written anyway, with its own counter, because the day a
            #: measured floor is set it is the number that says how much the
            #: floor costs. A rejected answer is still an ANSWER: the cursor
            #: advances past the line rather than stopping the scan.
            self.not_consumed += 1
            chosen = _q.VERDICT_UNCLEAR
        self.by_answer[chosen] = self.by_answer.get(chosen, 0) + 1
        return verdict_of(chosen, text, candidates)


def objects_in_room(room: Mapping[str, Any] | None) -> list[str]:
    """Rule 123's `objects`: the labels in `state.room_now.objects`.

    `room_now` is read by the loop through `turn/gates.read_room` (CLAUDE.md:
    "read the room through `turn/gates.read_room`"), and this takes the
    payload rather than the store so it has no second read of its own. An
    absent row, an absent key and a malformed entry are all the empty list:
    the miner then runs on the taste store's own labels, which is a smaller
    candidate set and never a wrong one.
    """
    if not isinstance(room, Mapping):
        return []
    out: list[str] = []
    for entry in room.get("objects") or ():
        if isinstance(entry, Mapping):
            label = entry.get("label") or entry.get("key")
        else:
            label = entry
        text = str(label or "").strip()
        if text:
            out.append(text)
    return out


__all__ = [
    "STATE_CANDIDATES_MAX",
    "VerdictClassifier",
    "VerdictUnavailable",
    "build_state",
    "objects_in_room",
    "resolve_target",
    "verdict_of",
]
