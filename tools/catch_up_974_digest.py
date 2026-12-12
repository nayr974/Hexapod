#!/usr/bin/env python3
"""Brief 974: re-make one day's digest and episode by their own route.

personality.md 7.3. 12-11's digest lost its written day summary (dropped by
the pre-974 `cited` as "reached its length bound (cut)") and kept a texture
that stops mid-line. 974 keeps such a text whole to a guard of twice its
asked size; this tool has the day comprehended again under that rule, by the
ordinary route, keeping the old digest and episode as versions.

THE ROUTE NEEDS THE LIVE BRAIN. A nightly leg's model call is the brain's
ordinary deferrable call (`brain.scheduler.nightly.gateway_caller`): it does
not start while a reply to him is coming, is aborted by
`ModelGateway.abort_deferrable` when one becomes certain, and waits out the
brain's own `SpeechHold` (`hold_waiter`). Only the brain process has those,
so the re-make is the brain's one-shot window (BRIEF 471:
`BRAIN_NIGHTLY_ONCE_AT`, `BRAIN_NIGHTLY_ONCE_DATE`, `BRAIN_NIGHTLY_ONCE_ONLY`
= `becoming+episodic`), and this tool does only what the brain cannot:

--dry (the default): READS ONLY (`Store.open_read_only`). Says what it would
    re-make: the stored digest's date, its `day_summary` and
    `emotional_texture`, the episode's summary and texture, the two legs'
    stamps, the date's `digest` ledger rows, and whether the row is already
    marked. Refuses (exit 3) when the stored digest is not that date's: a
    later night has written its own, and re-making an older day over it is
    not this tool's to do.

--apply: REFUSED while `brain.service` is active (it writes the digest row
    the brain's nightly writes) and under the same refusal as --dry. Appends
    the old digest row whole as a `ledger` row (source `becoming`, event
    `digest_version`) and the old episode whole (source `episodic`, event
    `episode_version`), then sets the `remake` mark (`becoming.REMAKE_KEY`)
    on the digest row, nothing else changed. The becoming leg's re-run guard
    (`becoming.resume_plan`) reads the mark and comprehends the day again;
    its fresh row carries no mark; the episodic leg then refreshes the
    episode in place (its ledger `episode` row is one per date and is not
    written again). Nothing is deleted. Prints the env commands for the
    one-shot, its time read from this box's clock in the robot's zone.

--show: READS ONLY. After the one-shot: the new `day_summary` and
    `emotional_texture` VERBATIM, the episode's, the new digest ledger row
    (`texts_cut`, `dropped`), the legs' stamps, and whether the mark is gone
    (it is, once the becoming leg has comprehended).

USAGE
    tools/catch_up_974_digest.py --date YYYY-MM-DD [--dry] [--db PATH]
    tools/catch_up_974_digest.py --date YYYY-MM-DD --apply [--at-min N] [--db PATH]
    tools/catch_up_974_digest.py --date YYYY-MM-DD --show [--db PATH]
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

DB = Path.home() / ".local/share/hexapod/hexapod.db"
BRAIN_UNIT = "brain.service"
WRITER = "tools.catch_up_974"
WHY = ("974: the day comprehended again, each text kept whole to its guard; "
       "this row is the digest as it was")
LEGS = ("becoming", "episodic")
#: How many of the newest `becoming` ledger rows are read for the date's.
LEDGER_SCAN = 400


class Refused(SystemExit):
    def __init__(self, why: str) -> None:
        super().__init__(3)
        self.why = why


def _modules():
    from mind import becoming, episodic, nightly

    return becoming, episodic, nightly


def _digest_rows(store: Any, day: str) -> list[dict[str, Any]]:
    becoming, _e, _n = _modules()
    out = []
    for row in store.query("ledger", where={"source": becoming.LEDGER_SOURCE},
                           order="id DESC", limit=LEDGER_SCAN):
        body = row.get("json")
        body = json.loads(body) if isinstance(body, str) else dict(body or {})
        if body.get("event") in ("digest", "digest_version") and body.get("date") == day:
            out.append({"id": row.get("id"), "ts": row.get("ts"), "event": body["event"],
                        **{k: body.get(k) for k in ("fields", "dropped", "texts_cut",
                                                    "max_tokens", "parts", "calls")
                           if k in body}})
    return out


def read(store: Any, day: _dt.date) -> dict[str, Any]:
    """Everything the three modes say about `day`. Reads only."""
    from mind.common import read_state

    becoming, episodic, nightly = _modules()
    row = dict(read_state(store, becoming.STATE) or {})
    digest = dict(row.get("digest") or {})
    episode = episodic.episode_for(episodic.load(store), day.isoformat()) or {}
    stamps = {}
    for leg in LEGS:
        stamp = nightly.stamp_row(store, leg, day) or {}
        stamps[leg] = {"last_status": stamp.get("last_status"),
                       "last_end": stamp.get("last_end")}
    return {
        "date": day.isoformat(),
        "stored_date": row.get("date"),
        "marked": row.get(becoming.REMAKE_KEY) == day.isoformat(),
        "day_summary": digest.get("day_summary"),
        "emotional_texture": digest.get("emotional_texture"),
        "integrated": sorted((row.get("integrated") or {}).keys()),
        "episode": {k: episode.get(k) for k in ("summary", "texture", "salience")}
        if episode else None,
        "stamps": stamps,
        "ledger": _digest_rows(store, day.isoformat()),
    }


def check(seen: Mapping[str, Any]) -> None:
    if seen["stored_date"] != seen["date"]:
        raise Refused(f"refused: the stored digest is {seen['stored_date']!r}, not "
                      f"{seen['date']}: a later night has written its own")
    if seen["episode"] is None:
        raise Refused(f"refused: no episode stored for {seen['date']}")


def brain_active() -> str:
    """`systemctl --user is-active brain.service`'s word."""
    got = subprocess.run(["systemctl", "--user", "is-active", BRAIN_UNIT],
                         capture_output=True, text=True, timeout=10, check=False)
    return (got.stdout or "").strip() or "unknown"


def mark(store: Any, day: _dt.date) -> dict[str, Any]:
    """Keep the old digest row and episode as versions, then mark the row.
    Nothing is deleted. Returns the version rows' ids."""
    from mind.common import append_ledger, read_state, write_state

    becoming, episodic, _n = _modules()
    seen = read(store, day)
    check(seen)
    old = dict(read_state(store, becoming.STATE) or {})
    episode = dict(episodic.episode_for(episodic.load(store), day.isoformat()) or {})
    kept_digest = append_ledger(store, becoming.LEDGER_SOURCE, {
        "event": "digest_version", "date": day.isoformat(), "why": WHY, "row": old},
        writer=WRITER)
    kept_episode = append_ledger(store, episodic.LEDGER_SOURCE, {
        "event": "episode_version", "date": day.isoformat(), "why": WHY,
        "episode": episode}, writer=WRITER)
    if kept_digest is None or kept_episode is None:
        raise Refused("stopped: a version row did not land; the digest row is unmarked")
    if not write_state(store, becoming.STATE, {**old, becoming.REMAKE_KEY: day.isoformat()},
                       writer=WRITER):
        raise Refused("stopped: the mark did not land (the versions are written)")
    return {"digest_version": kept_digest, "episode_version": kept_episode,
            "marked": read(store, day)["marked"]}


def env_lines(day: _dt.date, *, at_min: int, now: _dt.datetime | None = None) -> list[str]:
    """The one-shot's three keys, its time `at_min` minutes from now in the
    robot's zone (read from this box's clock), and how to clear them."""
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ

    local = (now or _dt.datetime.now(_dt.UTC)).astimezone(ZoneInfo(DEFAULT_TZ))
    at = (local + _dt.timedelta(minutes=at_min)).strftime("%H:%M")
    tool = "tools/brain_env_set.py"
    return [f"{tool} BRAIN_NIGHTLY_ONCE_DATE {day.isoformat()}",
            f"{tool} BRAIN_NIGHTLY_ONCE_ONLY {'+'.join(LEGS)}",
            f"{tool} BRAIN_NIGHTLY_ONCE_AT {at}   # {DEFAULT_TZ}, start the brain before it",
            f"# after: {tool} KEY '' for each of the three, at the next restart"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry", action="store_true", help="what it would re-make (default)")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--show", action="store_true")
    ap.add_argument("--date", required=True, type=_dt.date.fromisoformat)
    ap.add_argument("--db", default=str(DB))
    ap.add_argument("--at-min", type=int, default=6,
                    help="the one-shot's time, minutes from now (--apply)")
    args = ap.parse_args(argv)
    from brain.store import Store

    try:
        if args.apply:
            word = brain_active()
            if word not in ("inactive", "failed"):
                raise Refused(f"refused: {BRAIN_UNIT} is {word!r}; stop the brain first: "
                              "it writes the digest row")
            with Store.open(args.db) as store:
                out = mark(store, args.date)
            out["then"] = env_lines(args.date, at_min=args.at_min)
        else:
            with Store.open_read_only(args.db) as store:
                out = read(store, args.date)
            if not args.show:
                check(out)
                out["would"] = (f"keep the digest row and the episode of {args.date} as "
                                "versions, mark the row, and have the brain's one-shot "
                                f"re-make them ({'+'.join(LEGS)})")
    except Refused as exc:
        print(exc.why, file=sys.stderr)
        return 3
    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
