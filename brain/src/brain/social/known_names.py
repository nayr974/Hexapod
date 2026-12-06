"""BRIEF 843b: WHO THE ROBOT KNOWS BY NAME, for the one evidence against a
line of his inside an open conversation that a name can be.

personality.md 3.2. 843 refused any line calling a capitalised name in a
calling position ("Can't hear you, Allison."). Replayed over his own 745
exchange lines of 11-29 to 12-06, five of five such refusals were the
robot's OWN name misheard -- "Ramot", "Roba", "Sorichi", "Hey Owl",
"Hirobot" -- so an unknown name is not evidence: only a person the robot
knows, called by name, is (`addressing.called_known`).

THE PEOPLE IT KNOWS are read from three places, each the one that holds
them:

* the labelled person rows (`mind.people.named_person_rows`: `entities`
  of kind `person` with a label -- Neil, Ryan, Siddhang, Turan on 12-06);
* the people it has been told about (`mind.people`'s records: key,
  display and aliases -- Allison, Alec "Alex", Kathy, John on 12-06);
* the names in the room's roster row (`room_now.names`).

A record that goes by one of the robot's OWN names (12-06: `reachy`, with
"Richie", "Ricky robot", "robot") is the robot's, and all of its names are
left out: a near-miss of its name it is filed under counts FOR the line,
never against it. The wake matcher has no distance of its own to apply
here (`turn.gates.SEEDED_WAKE_ALIASES`: exact strings, commit `cc0bd41`
rejected edit distance), so its near-misses are this record and the
fixup list, both of which are its own names.

`read` never raises: a store it cannot read knows nobody (None), and an
unknown name is never evidence against him.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

log = logging.getLogger("brain.social.known_names")

#: The `state` row of the people it has been told about (`mind.people.STATE`).
PEOPLE_STATE = "mind.people"
#: The room row's list of names in view (`row_keys.ROOM_NAMES`).
ROOM_NAMES_KEY = "names"
#: A record's own generic name, which names nobody (`mind.people`'s catch-all).
NOBODY_NAMES: frozenset[str] = frozenset({"someone", "somebody", "nobody"})


def _low(name: Any) -> str:
    return " ".join(str(name or "").split()).strip().lower()


def from_rows(*, labelled: Iterable[Mapping[str, Any]] = (),
              people: Mapping[str, Any] | None = None,
              room: Mapping[str, Any] | None = None,
              robot_names: Sequence[str] = ()) -> frozenset[str]:
    """The lowercased names of the people it knows, from rows already read.
    Pure."""
    robot = {_low(n) for n in robot_names if _low(n)}
    out: set[str] = set()
    for row in labelled:
        name = _low(row.get("label"))
        if name:
            out.add(name)
    records = (people or {}).get("people") if isinstance(people, Mapping) else None
    if isinstance(records, Mapping):
        for key, record in records.items():
            names = [_low(key)]
            if isinstance(record, Mapping):
                names.append(_low(record.get("display")))
                names += [_low(a) for a in (record.get("aliases") or ())
                          if isinstance(a, str)]
            names = [n for n in names if n]
            if any(n in robot for n in names):
                continue
            out.update(names)
    if isinstance(room, Mapping):
        listed = room.get(ROOM_NAMES_KEY)
        if isinstance(listed, Sequence) and not isinstance(listed, str):
            out.update(_low(n) for n in listed if isinstance(n, str) and _low(n))
    return frozenset(n for n in out if n not in robot and n not in NOBODY_NAMES)


def read(store: Any, *, room: Mapping[str, Any] | None,
         robot_names: Sequence[str]) -> frozenset[str] | None:
    """`from_rows` over the store. Store work: call it off the loop. Never
    raises; None when nothing could be read."""
    try:
        from mind.common import read_state

        from mind import people as _people

        labelled = _people.named_person_rows(store)
        return from_rows(labelled=labelled, people=read_state(store, PEOPLE_STATE),
                         room=room, robot_names=robot_names)
    except Exception:  # noqa: BLE001 - who it knows unread is nobody known
        log.warning("known_names: the people it knows were not read", exc_info=True)
        return None


__all__ = ["NOBODY_NAMES", "PEOPLE_STATE", "ROOM_NAMES_KEY", "from_rows", "read"]
