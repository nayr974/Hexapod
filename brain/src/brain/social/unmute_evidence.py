"""BRIEF 801: HIS UNMUTE IS EVIDENCE THAT WHAT FOLLOWS IS SAID TO THE ROBOT.

Ryan's ruling, asked whether what he says right after unmuting counts as said
to the robot: "yes, if I unmute it's probably _to_ talk to the robot".

The case, 2026-12-05 on gx10-1: his console unmute (ledger 8725935,
03:46:27.694Z, "unmute by console (2 clients took the frame)"), then
"We beat the knowledge demon." unnamed 5.9 s later, ruled
`addressing:overheard` (gate row 8725973: closed, roster fresh, room present,
one voice, the question floor `window`); he said it again with "Reachy, ..."
four seconds on and was answered.

GRADED, NOT A WINDOW. The unmute is strongest at the moment he makes it and
fades two ways at once: by a half-life in time (the console setting
`UNMUTE_HALF_LIFE_KNOB`, beside the hearing ones) and by half for every
utterance heard in the room since (`UTTERANCE_HALF_LIFE`). There is no
window it is "on" inside and no count it is spent at.

WEIGHED, NEVER DECIDING ALONE. The weight joins the gate's other evidence
on the line (`weigh`): his gaze on the robot lends `GAZE_W`; a track
playing (the line may be the music, `mind.music.playing`, 509's labelling
rule) or a second voice (more than one voice in the floor gate's window, or
a tag other than his last line's in the same epoch with more than one person
present -- `question_floor`'s `other_speaker` reading) each take `AGAINST_W`,
which no unmute outweighs. The line opens by `unmute` only when the score
reaches `ADMIT_AT`, and only where `addressing.step_voice` would otherwise
overhear it: the name, a confirmed dismissal, the empty room's name-only
rule and an open conversation are all read before it.

ONLY HIS. The unmute is `body.mute.his_unmute`: the console route's own
`robot_action` row with `"source": "console"`. A release on his leaving, a
double tap, the microphone reopening after the robot speaks, or a restart is
no evidence.

`read` runs in a thread (it reads the store); `weigh` and `weight` are pure.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from typing import Any

log = logging.getLogger("brain.social.unmute_evidence")

#: The console setting: seconds over which his unmute's weight halves.
UNMUTE_HALF_LIFE_KNOB = "hearing.unmute_half_life_s"
#: The working value, planning 12-05 on his ruling: an unnamed FIRST line
#: with no other evidence is opened by his unmute alone up to 30 s after it
#: (the unmute's own weight is at or over `ADMIT_AT` while age <= half-life);
#: a miss costs him a repeat, a false open costs little. Census (gx10-1,
#: `?mode=ro`, each console `robot_action` unmute joined to the next
#: `voice`/`overheard` turn on `reachy`, 2026-11-05 to 2026-12-05 04:11Z):
#: his first line came within 30 s of 107 of 129 unmutes (within 10 s: 92).
UNMUTE_HALF_LIFE_S = 30.0
UNMUTE_HALF_LIFE_MIN_S = 1.0
UNMUTE_HALF_LIFE_MAX_S = 120.0
UNMUTE_HALF_LIFE_DESCRIPTION = (
    "Seconds over which his console unmute's weight as evidence that he is "
    "talking to the robot halves; it also halves with every line heard since. "
    "Weighed with the gate's other evidence: music or a second voice still wins. "
    "30 as first set. Read at his next line.")

#: Every utterance heard since the unmute halves its weight.
UTTERANCE_HALF_LIFE = 1.0
#: The score at which the line opens by `unmute`.
ADMIT_AT = 0.5
#: Below this the unmute is no evidence at all and nothing is read further.
EVIDENCE_FLOOR = 0.05
#: His gaze on the robot inside the floor gate's window.
GAZE_W = 0.25
#: The music, or a second voice: each outweighs any unmute.
AGAINST_W = 1.0

AGAINST_MUSIC = "music"
AGAINST_SECOND_VOICE = "second_voice"

#: The newest rows of his session `read` looks through for the lines since.
SCAN = 20
#: The turn sources that are an utterance heard in the room.
HEARD_SOURCES = frozenset({"voice", "overheard"})
#: His own channels, for the tag of his last line.
HIS_SOURCES = frozenset({"voice", "web"})


def half_life_s(store: Any) -> float:
    """The setting now, from its `knobs` row inside its bounds; the default
    with no store, no row or an unreadable one. Never raises."""
    if store is None:
        return UNMUTE_HALF_LIFE_S
    try:
        row = store.get("knobs", UNMUTE_HALF_LIFE_KNOB)
        value = row.get("value") if isinstance(row, Mapping) else None
        if value is None:
            return UNMUTE_HALF_LIFE_S
        number = float(value)
        if not math.isfinite(number):
            return UNMUTE_HALF_LIFE_S
        return min(UNMUTE_HALF_LIFE_MAX_S, max(UNMUTE_HALF_LIFE_MIN_S, number))
    except Exception:  # noqa: BLE001 - a failed read weighs with the default
        log.warning("addressing: the unmute half-life could not be read", exc_info=True)
        return UNMUTE_HALF_LIFE_S


def weight(age_s: float, utterances: int, half_life: float) -> float:
    """His unmute's weight `age_s` after it with `utterances` heard since."""
    age = max(0.0, float(age_s))
    hl = max(UNMUTE_HALF_LIFE_MIN_S, float(half_life))
    return 0.5 ** (age / hl) * 0.5 ** (max(0, int(utterances)) / UTTERANCE_HALF_LIFE)


def _epoch(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    import datetime as _dt

    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def read(store: Any, *, session_id: str, wall: float) -> dict[str, Any] | None:
    """The facts `weigh` needs, read from the store, or None when there is no
    unmute of his or it has faded below `EVIDENCE_FLOOR` already. Runs off the
    loop. Never raises: a fault is no evidence."""
    try:
        from mind import music

        from ..body.mute import his_unmute

        hl = half_life_s(store)
        unmute = his_unmute(store)
        if unmute is None:
            return None
        age = max(0.0, float(wall) - float(unmute["ts"]))
        if weight(age, 0, hl) < EVIDENCE_FLOOR:
            return None
        got = store.query("turns", where={"session_id": session_id}, order="id desc",
                          limit=SCAN)
        utterances = 0
        last_tag = last_epoch = None
        for row in got or ():
            stamp = _epoch(row.get("ts"))
            if (row.get("role") == "user" and row.get("source") in HEARD_SOURCES
                    and stamp is not None and stamp > float(unmute["ts"])):
                utterances += 1
            if (last_tag is None and row.get("role") == "user"
                    and row.get("source") in HIS_SOURCES and row.get("speaker")):
                last_tag, last_epoch = row.get("speaker"), row.get("speaker_epoch")
        track = music.playing(store)
        return {"row_id": unmute.get("row_id"), "age_s": round(age, 3),
                "utterances": utterances, "half_life_s": hl,
                "music": (track or {}).get("title") if track else None,
                "music_playing": track is not None,
                "last_tag": last_tag, "last_epoch": last_epoch}
    except Exception:  # noqa: BLE001 - a fault is no evidence; the gate judges as before
        log.warning("addressing: his unmute was not read", exc_info=True)
        return None


def weigh(reading: Mapping[str, Any], *, speaker: str | None, speaker_epoch: str | None,
          n_speakers: int, n_present: int, gaze: bool) -> dict[str, Any]:
    """The unmute weighed with the line's other evidence. Pure.

    The returned dict is what the turn's row carries under
    `detail.addressing.unmute`: the unmute's ledger row, its age, the lines
    heard since, the half-life, its weight, what was weighed against it,
    the score and whether it admits."""
    w = weight(float(reading.get("age_s") or 0.0), int(reading.get("utterances") or 0),
               float(reading.get("half_life_s") or UNMUTE_HALF_LIFE_S))
    against: list[str] = []
    if reading.get("music_playing"):
        against.append(AGAINST_MUSIC)
    tag = (speaker or "").strip() or None
    last = reading.get("last_tag")
    other_tag = (tag is not None and last is not None and tag != last and n_present > 1
                 and speaker_epoch and reading.get("last_epoch") == speaker_epoch)
    if int(n_speakers) > 1 or other_tag:
        against.append(AGAINST_SECOND_VOICE)
    score = w + (GAZE_W if gaze else 0.0) - AGAINST_W * len(against)
    admits = w >= EVIDENCE_FLOOR and score >= ADMIT_AT
    out: dict[str, Any] = {
        "row_id": reading.get("row_id"),
        "age_s": reading.get("age_s"),
        "utterances": int(reading.get("utterances") or 0),
        "half_life_s": reading.get("half_life_s"),
        "weight": round(w, 3),
        "gaze": bool(gaze),
        "against": against,
        "score": round(score, 3),
        "admits": bool(admits),
    }
    if reading.get("music"):
        out["track"] = reading.get("music")
    return out


__all__ = [
    "ADMIT_AT", "AGAINST_MUSIC", "AGAINST_SECOND_VOICE", "AGAINST_W", "EVIDENCE_FLOOR",
    "GAZE_W", "UNMUTE_HALF_LIFE_DESCRIPTION", "UNMUTE_HALF_LIFE_KNOB",
    "UNMUTE_HALF_LIFE_MAX_S", "UNMUTE_HALF_LIFE_MIN_S", "UNMUTE_HALF_LIFE_S",
    "UTTERANCE_HALF_LIFE", "half_life_s", "read", "weigh", "weight",
]
