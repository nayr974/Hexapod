"""BRIEF 833: his blind judgement of the 787 bake-off's description pairs.

787 wrote the blind pairs (`tools/bakeoff.blind_pairs`) as two files: the
pairs (`pairs.jsonl`: pair id, clip, text `a`, text `b`; no arm name) and the
key (`pairs_key.json`: which arm wrote each side). Both are copied after
landing into `<yardstick root>/blind_pairs/` (mode 700, on gx10-1, beside the
frozen sample's hard links; `bench/787/copy_pairs.sh`). This module reads them
there, and nothing else.

WHAT IS SERVED. Only a pair whose two texts differ (an identical pair has no
answer to give) and whose key names both sides. Each is shown with its texts
LEFT and RIGHT, the sides flipped per pair by an HMAC of the pair id keyed by
the key file's own bytes: stable across reloads (an answer is about the sides
he saw), and not derivable by the browser, which never holds the key.

THE KEY STAYS HERE. No response of the pair routes carries an arm name, the
key, or anything read from it, until the tally: the tally by arm is answered
only after every served pair is answered, or when he asks for it.

THE ANSWER. One `ledger` row per answer, `source: console`, event
`PAIR_EVENT`, never deleted; a re-answer is a newer row (a pair's newest row
is its answer). The row carries the pair id, the clip, his answer, and the
arms resolved HERE from the key: which arm was on the left and on the right,
which he judged better (none for "same" and "both wrong"), and the current
path. `validate_answer` refuses every bad field with a 400 naming it.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import pathlib
import re
from collections.abc import Mapping
from typing import Any

from .errors import ConsoleError

#: The `ledger` event of one answer (`source: console`).
PAIR_EVENT = "yardstick.pair"
PAIR_SOURCE = "console"
#: Under the yardstick root (`yardstick.default_yardstick_dir()`).
PAIRS_SUBDIR = "blind_pairs"
PAIRS_FILE = "pairs.jsonl"
KEY_FILE = "pairs_key.json"
#: 132 pairs are ~40 KB; a file past this is not the bake-off's and is refused.
FILE_MAX_BYTES = 2_000_000

LEFT, RIGHT, SAME, BOTH_WRONG = "left", "right", "same", "both_wrong"
ANSWERS: tuple[str, ...] = (LEFT, RIGHT, SAME, BOTH_WRONG)
ANSWER_FIELDS = frozenset({"pair", "answer", "note"})
PAIR_ID = re.compile(r"^p\d{3,5}$")
NOTE_MAX = 280
ROWS_CAP = 20_000


def pairs_dir(yardstick_dir: pathlib.Path) -> pathlib.Path:
    return yardstick_dir / PAIRS_SUBDIR


def _read(path: pathlib.Path) -> bytes | None:
    try:
        if path.stat().st_size > FILE_MAX_BYTES:
            return None
        return path.read_bytes()
    except OSError:
        return None


def load(yardstick_dir: pathlib.Path) -> dict[str, Any]:
    """`{"available": False, "why"}` when the files are not there or not
    readable, else `{"available": True, "pairs": [...], "key": {...},
    "secret": bytes, "held": n}`: the served pairs in file order, each
    `{pair, clip, left, right, left_arm, right_arm}`. THE RESULT HOLDS THE
    KEY: only `public` and `tally` decide what of it leaves."""
    root = pairs_dir(yardstick_dir)
    raw_pairs, raw_key = _read(root / PAIRS_FILE), _read(root / KEY_FILE)
    if raw_pairs is None or raw_key is None:
        return {"available": False,
                "why": f"the pairs are not under {root} yet (bench/787/copy_pairs.sh)"}
    try:
        key = json.loads(raw_key)
    except ValueError:
        key = None
    sides = key.get("pairs") if isinstance(key, dict) else None
    current = key.get("current") if isinstance(key, dict) else None
    if not isinstance(sides, dict) or not isinstance(current, str):
        return {"available": False, "why": "the key file is not the bake-off's"}
    served: list[dict[str, Any]] = []
    held = 0
    seen: set[str] = set()
    for line in raw_pairs.decode("utf-8", "replace").splitlines():
        try:
            p = json.loads(line)
        except ValueError:
            continue
        if not isinstance(p, dict):
            continue
        pid, clip, a, b = p.get("pair"), p.get("clip"), p.get("a"), p.get("b")
        if not (isinstance(pid, str) and PAIR_ID.match(pid) and pid not in seen
                and isinstance(clip, str) and isinstance(a, str) and isinstance(b, str)):
            continue
        seen.add(pid)
        held += 1
        arms = sides.get(pid)
        if not (isinstance(arms, dict) and isinstance(arms.get("a"), str)
                and isinstance(arms.get("b"), str)):
            continue
        if a.strip() == b.strip():
            continue
        flip = hmac.new(raw_key, pid.encode("utf-8"), hashlib.sha256).digest()[0] & 1
        if flip:
            served.append({"pair": pid, "clip": clip, "left": b, "right": a,
                           "left_arm": arms["b"], "right_arm": arms["a"]})
        else:
            served.append({"pair": pid, "clip": clip, "left": a, "right": b,
                           "left_arm": arms["a"], "right_arm": arms["b"]})
    return {"available": True, "pairs": served, "current": current, "held": held}


def answers(store: Any) -> dict[str, dict[str, Any]]:
    """Each pair's newest answer row (a re-answer is a newer row)."""
    rows = store.query("ledger", where={"source": PAIR_SOURCE, "event": PAIR_EVENT},
                       order="id", limit=ROWS_CAP) or ()
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        body = row.get("json") or {}
        if isinstance(body, Mapping) and isinstance(body.get("pair"), str):
            out[body["pair"]] = {**body, "row": int(row["id"])}
    return out


def _bad(field: str, why: str, got: Any = None) -> ConsoleError:
    shown = got if isinstance(got, int | float | bool) or got is None else str(got)[:64]
    return ConsoleError(400, f"{field}: {why}", {"field": field, "got": shown})


def validate_answer(body: Any, loaded: Mapping[str, Any]) -> dict[str, Any]:
    """The `yardstick.pair` row's json from a request body, the arms resolved
    from the key; or a 400 naming the field (409 while the files are absent)."""
    if not isinstance(body, Mapping):
        raise _bad("body", "must be a JSON object")
    extra = sorted(str(k) for k in set(body) - ANSWER_FIELDS)
    if extra:
        raise _bad(extra[0], "is not a field of a pair answer")
    pid = body.get("pair")
    if not isinstance(pid, str) or not PAIR_ID.match(pid):
        raise _bad("pair", "must be a pair id", pid)
    answer = body.get("answer")
    if not isinstance(answer, str) or answer not in ANSWERS:
        raise _bad("answer", f"must be one of {list(ANSWERS)}", answer)
    note = body.get("note")
    if note is not None:
        if not isinstance(note, str) or len(note) > NOTE_MAX or "\x00" in note:
            raise _bad("note", f"must be text of at most {NOTE_MAX} characters", note)
        note = note.strip() or None
    if not loaded.get("available"):
        raise ConsoleError(409, "the blind pairs are not copied yet",
                           {"field": "pair", "why": loaded.get("why")})
    found = next((p for p in loaded["pairs"] if p["pair"] == pid), None)
    if found is None:
        raise _bad("pair", "is not a pair served (unknown, or its two texts are the same)", pid)
    better = (found["left_arm"] if answer == LEFT
              else found["right_arm"] if answer == RIGHT else None)
    return {"event": PAIR_EVENT, "pair": pid, "clip": found["clip"], "answer": answer,
            "left_arm": found["left_arm"], "right_arm": found["right_arm"],
            "better_arm": better, "current": loaded["current"], "note": note}


def progress(loaded: Mapping[str, Any], latest: Mapping[str, Any]) -> dict[str, int]:
    ids = [p["pair"] for p in loaded.get("pairs") or ()]
    done = sum(1 for i in ids if i in latest)
    return {"total": len(ids), "answered": done, "left": len(ids) - done}


def tally(loaded: Mapping[str, Any], latest: Mapping[str, Mapping[str, Any]]
          ) -> dict[str, Any]:
    """Per challenger arm against the current path: pairs, answered, the
    challenger better, the current better, same, both wrong. Read from the
    rows (each carries its arms), on the served pairs only."""
    current = loaded["current"]
    arms: dict[str, dict[str, int]] = {}
    for p in loaded["pairs"]:
        challenger = p["right_arm"] if p["left_arm"] == current else p["left_arm"]
        cell = arms.setdefault(challenger, {"pairs": 0, "answered": 0, "better": 0,
                                            "current_better": 0, "same": 0, "both_wrong": 0})
        cell["pairs"] += 1
        row = latest.get(p["pair"])
        if row is None:
            continue
        cell["answered"] += 1
        if row.get("answer") == SAME:
            cell["same"] += 1
        elif row.get("answer") == BOTH_WRONG:
            cell["both_wrong"] += 1
        elif row.get("better_arm") == current:
            cell["current_better"] += 1
        else:
            cell["better"] += 1
    return {"current": current, "arms": dict(sorted(arms.items()))}


def public(loaded: Mapping[str, Any], latest: Mapping[str, Mapping[str, Any]],
           frames: Mapping[str, int], *, want_tally: bool) -> dict[str, Any]:
    """The page's answer: no arm name and nothing of the key, except the
    tally when every pair is answered or he asked for it."""
    if not loaded.get("available"):
        return {"available": False, "why": loaded.get("why"), "pairs": [], "returned": 0,
                "total": 0, "progress": {"total": 0, "answered": 0, "left": 0},
                "answers": list(ANSWERS), "tally": None}
    shown = []
    for p in loaded["pairs"]:
        row = latest.get(p["pair"]) or {}
        shown.append({"pair": p["pair"], "clip": p["clip"], "frames": frames.get(p["clip"], 0),
                      "left": p["left"], "right": p["right"],
                      "answer": row.get("answer"), "note": row.get("note")})
    prog = progress(loaded, latest)
    done = prog["total"] > 0 and prog["left"] == 0
    return {"available": True, "pairs": shown, "returned": len(shown), "total": len(shown),
            "held": loaded.get("held", 0), "progress": prog, "answers": list(ANSWERS),
            "tally": tally(loaded, latest) if (done or want_tally) else None}


__all__ = [
    "ANSWERS", "KEY_FILE", "PAIRS_FILE", "PAIRS_SUBDIR", "PAIR_EVENT", "answers", "load",
    "pairs_dir", "progress", "public", "tally", "validate_answer",
]
