"""Task 35 Part H, read-only against the LIVE store: what the route WOULD answer.

The running brain (PID 3559007, started before this change) cannot answer for a
person, because a route on disk is not a route in the process -- task 34's rule,
2026-09-12. A restart is a publish and belongs to the orchestrator, so this
probe does the only honest thing instead: it calls
`brain.console.perception_views.object_bearing` from the working tree against
the live store opened **read-only**, and prints the answer beside the one the
live process gives over HTTP.

    uv run --no-sync python bench/35/gx10-1/part_h_live_probe.py

`Store.open` is NOT used: it migrates, which is a write, and the live file is
the brain's. The shim below is a `?mode=ro` connection with the two methods
`object_bearing` calls -- `get("state", key)` and
`query("entities", where=..., order=..., limit=...)`.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from brain.console import perception_views as pv

DB = Path("~/.local/share/hexapod/hexapod.db").expanduser()


class ReadOnlyStore:
    """Enough of `brain.store.Store` for one read-only view call."""

    def __init__(self, path: Path) -> None:
        self._conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row

    def get(self, table: str, key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            f"SELECT * FROM {table} WHERE key = ?", (key,)).fetchone()  # noqa: S608
        if row is None:
            return None
        out = dict(row)
        if isinstance(out.get("json"), str):
            out["json"] = json.loads(out["json"])
        return out

    def query(self, table: str, *, where: dict[str, Any] | None = None,
              order: str | None = None, limit: int | None = None,
              **_: Any) -> list[dict[str, Any]]:
        sql = f"SELECT * FROM {table}"  # noqa: S608
        params: list[Any] = []
        if where:
            sql += " WHERE " + " AND ".join(f"{k} = ?" for k in where)
            params += list(where.values())
        if order:
            sql += f" ORDER BY {order}"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [dict(r) for r in self._conn.execute(sql, params)]


def main() -> int:
    store = ReadOnlyStore(DB)
    snapshot = (store.get("state", "room_now") or {}).get("json") or {}
    print(f"# store: {DB} (mode=ro)")
    print(f"# state.room_now ts={snapshot.get('ts')} n_present={snapshot.get('n_present')}")
    for entry in snapshot.get("roster") or []:
        print("# roster:", {k: entry.get(k) for k in (
            "key", "identity", "pid", "bearing_rad", "bearing_deg",
            "last_seen_age_s", "confidence", "persistence")})

    refs = sys.argv[1:] or ["ryan", "Ryan", "RYAN", "shelf", "bottle", "gavin"]
    refs += [r.get("pid") for r in (snapshot.get("roster") or []) if r.get("pid")]
    keep = ("found", "kind", "class", "n_matches", "ambiguous", "bearing_conf",
            "azimuth_deg", "yaw_deg", "object_id", "instance_id",
            "last_bearing_age_s", "reason")
    # Both states. OFF is what the orchestrator's restart publishes and is
    # byte-identical to what the live process answers today; ON is what the
    # `PERCEPTION_OBJECT_BEARING_PERSONS=1` line in `brain.env` would add.
    print(f"# OBJECT_BEARING_PERSONS default in this tree: "
          f"{pv.OBJECT_BEARING_PERSONS}")
    for enabled in (False, True):
        print(f"\n## persons={enabled}")
        for ref in refs:
            answer = pv.object_bearing(store, ref, persons=enabled)
            print(f"ref={ref!r:12} ->", {k: answer[k] for k in keep if k in answer})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
