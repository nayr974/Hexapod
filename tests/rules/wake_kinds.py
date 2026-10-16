"""TASK 210: telling a SPEAKING wake from a non-speaking one, in one place.

**WHY THIS MODULE EXISTS RATHER THAN A STRING IN FIVE FILES.** 210 added a
second kind of wake. `unknown:<pid>:dwell` SPEAKS -- it asks a stranger their
name -- and `arrival:anon:<pid>` does not: it ends sleep and says nothing.
Before 210 every wake spoke, so `len(wakes) == 1` WAS the spelling of "one
speech act per person per visit"; it stopped being that spelling the moment a
silent wake existed (the planning session's ruling, 2026-10-16, which withdraws
"one wake of any kind per visit" explicitly).

Five test files had that spelling and all five went red. They could each have
grown their own `startswith("unknown:")`, and that is exactly how a reader and
a writer come to disagree about a contract -- `brain/row_keys.py` exists
because of it, and task 112's eight hand-written `Match` stubs are what it
looks like at scale. So the discrimination is imported from the module that
DECIDES it: `brain.mind_loop.presence.arrival_key` is the one function that
says a kind is a deliberate non-speaker, and `vocabulary` is the one that says
whether a kind becomes a sentence. A test that re-spelled either could pass
while the robot did the opposite.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from brain.mind_loop.presence import arrival_key, arrival_subject, vocabulary


def speaking(wakes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The wakes that can become a sentence, by the brain's own reading."""
    return [w for w in wakes if vocabulary(str(w.get("kind") or ""), w) is not None]


def silent(wakes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """The wakes that end sleep and say nothing: 210's unnamed arrivals."""
    return [w for w in wakes if arrival_key(str(w.get("kind") or "")) is not None]


def arrivals(wakes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Every arrival wake, named or not."""
    return [w for w in wakes if arrival_subject(str(w.get("kind") or "")) is not None]


def one_arrival_per_pid(wakes: Sequence[Mapping[str, Any]]) -> None:
    """At most one SILENT arrival per pid, which is the latch's whole claim.

    SILENT and not every arrival, and the distinction is the latch's design
    rather than a convenience here. `Person.arrival_wake_fired` gates the wake
    that ENDS SLEEP; the named `arrival:<name>` is a GREETING and is gated by
    the re-greet clause's 300 s and the 600 s refractory, as it was before 210.
    One visit may legitimately produce both for one pid -- the robot opens its
    eyes at the mint (~3 s) and greets him when the gallery names him (~5 s),
    which is the behaviour Ryan asked for -- and a helper that called that a
    violation would be asserting the opposite of the ruling.

    The first version of this helper did exactly that, and the fixture that
    caught it is the one it was written for: a real departure and return,
    `arrival:anon:5e3025` at 1730.875 and `arrival:Ryan` at 1732.0, same pid,
    one visit, both correct.

    Asserted rather than returned: every caller wants the same sentence when
    it fails, and a helper returning a bool would be a check whose failure
    message is `assert False`.
    """
    seen: list[str] = []
    for wake in silent(wakes):
        pid = str(wake.get("pid") or wake.get("key") or "")
        assert pid not in seen, (
            f"a second SILENT arrival wake for {pid}: the per-person latch "
            f"(`Person.arrival_wake_fired`) did not hold. wakes={list(wakes)}")
        seen.append(pid)
