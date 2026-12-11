"""BRIEF 940 (decision 393): per kind of row that can stop standing, how many
stand and how many do not, on a store opened READ-ONLY (`?mode=ro`).

    UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
      uv run python bench/940/census.py [~/.local/share/hexapod/hexapod.db]

Uncollected (`bench/`). Nothing is written: the connection is a `mode=ro`
URI and `PRAGMA query_only` is set besides. No engine, no socket, no brain
module is imported: the markers are spelled here as the code spells them
(file:line beside each), so a census reads the file and nothing else.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
import time

DEFAULT = os.path.expanduser("~/.local/share/hexapod/hexapod.db")


def _open(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = 1")
    try:  # `embeddings` is a vec0 table: the store's own extension reads it
        import sqlite_vec

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
    except Exception:  # noqa: BLE001 - the vector rows then print as "-"
        pass
    return conn


def _one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    row = conn.execute(sql, params).fetchone()
    return int(row[0] or 0) if row else 0


def _state_json(conn: sqlite3.Connection, key: str) -> dict:
    row = conn.execute("SELECT json FROM state WHERE key = ?", (key,)).fetchone()
    if not row:
        return {}
    try:
        got = json.loads(row[0])
    except (TypeError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _range(prefix: str) -> tuple[str, str]:
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


def census(conn: sqlite3.Connection) -> list[tuple[str, int, int, str]]:
    """`(kind, standing, not standing, how it is marked)` per kind."""
    out: list[tuple[str, int, int, str]] = []
    today = dt.datetime.now(dt.UTC).date().isoformat()
    status = "coalesce(nullif(json_extract(json, '$.status'), ''), 'open')"

    # facts: mind/people.py:178-180 (status), people.py:183 (valid_until)
    lo, hi = _range("fact.")
    total = _one(conn, "SELECT count(*) FROM state WHERE key >= ? AND key < ?", (lo, hi))
    withdrawn = _one(conn, f"SELECT count(*) FROM state WHERE key >= ? AND key < ? "
                           f"AND {status} IN ('retracted', 'superseded')", (lo, hi))
    expired = _one(conn, f"SELECT count(*) FROM state WHERE key >= ? AND key < ? "
                         f"AND {status} NOT IN ('retracted', 'superseded') "
                         "AND coalesce(json_extract(json, '$.valid_until'), '') != '' "
                         "AND json_extract(json, '$.valid_until') < ?", (lo, hi, today))
    for name in ("retracted", "superseded"):
        n = _one(conn, f"SELECT count(*) FROM state WHERE key >= ? AND key < ? "
                       f"AND {status} = ?", (lo, hi, name))
        out.append((f"fact.{name}", -1, n, "state fact.* $.status"))
    out.append(("fact (any)", total - withdrawn - expired, withdrawn + expired,
                f"retracted/superseded {withdrawn}, past valid_until {expired}"))

    # curiosities: mind/curiosity.py:136, residents.py:1825
    lo, hi = _range("curiosity.")
    rows = dict(conn.execute(f"SELECT {status}, count(*) FROM state WHERE key >= ? "
                             f"AND key < ? GROUP BY 1", (lo, hi)).fetchall())
    live = sum(v for k, v in rows.items() if k in ("open", "pursuing"))
    out.append(("curiosity", live, sum(rows.values()) - live,
                " ".join(f"{k}={v}" for k, v in sorted(rows.items()))))

    # pages: mind/page_links.py:104 (forgotten, merged_into); inside each:
    # members (held candidate), unfiled, links, refused_links, proposals
    lo, hi = _range("mind.page.")
    pages = conn.execute("SELECT json FROM state WHERE key >= ? AND key < ?",
                         (lo, hi)).fetchall()
    live_pages = dead_pages = 0
    kept = candidate = unfiled = links = refused = proposals = 0
    failed = 0
    for (raw,) in pages:
        try:
            page = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if not isinstance(page, dict):
            continue
        if page.get("forgotten") or page.get("merged_into"):
            dead_pages += 1
        else:
            live_pages += 1
        for m in page.get("members") or ():
            if isinstance(m, dict):
                if str(m.get("held") or "kept") == "candidate":
                    candidate += 1
                else:
                    kept += 1
        unfiled += len(page.get("unfiled") or {})
        links += len(page.get("links") or ())
        refused += len(page.get("refused_links") or ()) + len(
            page.get("retracted_links") or ())
        proposals += len(page.get("proposals") or ())
        failed += 1 if isinstance(page.get("position_failed"), dict) else 0
    out.append(("page", live_pages, dead_pages, "forgotten or merged_into"))
    out.append(("page.member", kept, unfiled, f"unfiled; candidates held {candidate}"))
    out.append(("page.link", links, refused,
                f"refused_links + retracted_links; proposals {proposals}"))
    out.append(("page.position_failed", -1, failed, "pages carrying a failed call"))
    vlo, vhi = _range("mind.page_vector.")
    out.append(("page_vector", _one(conn, "SELECT count(*) FROM state WHERE key >= ? "
                                          "AND key < ?", (vlo, vhi)), -1, "one per page"))

    # tastes and opinions: mind/taste.py:194 (`retired` on the row)
    taste = _state_json(conn, "mind.taste")
    targets = taste.get("targets") or {}
    t_dead = sum(1 for r in targets.values() if isinstance(r, dict) and r.get("retired"))
    out.append(("taste.target", len(targets) - t_dead, t_dead, "retired"))
    # opinions: `mind.opinions` (mind/becoming.py:2168), a dict by key
    opinions = _state_json(conn, "mind.opinions")
    ops = list((opinions.get("opinions") or {}).values())
    o_dead = sum(1 for r in ops if isinstance(r, dict) and (
        r.get("retired") or str(r.get("status") or "active") != "active"))
    o_arch = len(opinions.get("archived") or ())
    out.append(("taste.opinion", len(ops) - o_dead, o_dead + o_arch,
                f"retired/not active {o_dead}, archived {o_arch}"))

    # interests: mind/interests.py:680-813 (faded, merged_into, evicted)
    ints = [x for x in _state_json(conn, "mind.interests").get("interests") or ()
            if isinstance(x, dict)]
    i_dead = sum(1 for x in ints if str(x.get("status") or "active") != "active"
                 or x.get("merged_into"))
    out.append(("interest", len(ints) - i_dead, i_dead, "faded/merged/evicted"))
    out.append(("taste.declined", -1, _one(
        conn, "SELECT count(*) FROM ledger WHERE source = 'taste' AND "
              "json_extract(json, '$.event') = 'declined'"), "ledger rows"))

    # goals: mind/goals.py:131-136 (status), archived list
    goals = _state_json(conn, "mind.goals")
    g = [x for x in goals.get("goals") or () if isinstance(x, dict)]
    g_open = sum(1 for x in g if str(x.get("status") or "active") in ("active", "paused"))
    out.append(("goal", g_open, len(g) - g_open + len(goals.get("archived") or ()),
                f"done/abandoned in goals {len(g) - g_open}, "
                f"archived {len(goals.get('archived') or ())}"))

    # his asks: mind/asked.py:81-87 (state)
    asked = _state_json(conn, "mind.asked")
    items = [x for x in asked.get("items") or () if isinstance(x, dict)]
    a_dead = sum(1 for x in items if str(x.get("state") or "") in ("dropped", "merged"))
    out.append(("asked", len(items) - a_dead, a_dead, "state dropped or merged"))

    # people: entities person rows (merged_into, retired_reason)
    p_all = _one(conn, "SELECT count(*) FROM entities WHERE kind = 'person'")
    p_dead = _one(conn, "SELECT count(*) FROM entities WHERE kind = 'person' AND "
                        "(merged_into IS NOT NULL OR retired_reason IS NOT NULL)")
    out.append(("person", p_all - p_dead, p_dead, "merged_into or retired_reason"))

    # his superseded lines: turns.superseded_by (0029) and their vectors
    t_dead = _one(conn, "SELECT count(*) FROM turns WHERE superseded_by IS NOT NULL")
    out.append(("turn", _one(conn, "SELECT count(*) FROM turns") - t_dead, t_dead,
                "superseded_by"))
    try:
        e_dead = _one(conn, "SELECT count(*) FROM embeddings e WHERE e.source_table = "
                            "'turns' AND e.source_id IN (SELECT id FROM turns WHERE "
                            "superseded_by IS NOT NULL)")
        e_all = _one(conn, "SELECT count(*) FROM embeddings")
    except sqlite3.OperationalError:  # no vec0 in this interpreter
        e_dead = e_all = -1
    out.append(("embeddings (turn vectors)", e_all - e_dead if e_all >= 0 else -1, e_dead,
                "vector of a superseded turn"))

    # the fact-withdrawal rows and remember_fact rows of a withdrawn fact in
    # quick recall's ledger index (`ledger_recall_fts`, 0024)
    w = _one(conn, "SELECT count(*) FROM ledger WHERE source = 'memory' AND "
                   "json_extract(json, '$.event') IN ('fact.retracted', 'fact.superseded')")
    out.append(("ledger fact.retracted/superseded", -1, w, "withdrawal rows"))
    return out


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    t0 = time.monotonic()
    with _open(path) as conn:
        rows = census(conn)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"# census 940 {stamp} {path} mode=ro ({(time.monotonic() - t0) * 1e3:.0f} ms)")
    print(f"{'kind':36} {'standing':>9} {'not':>9}  marked by")
    for kind, stand, dead, how in rows:
        s = "-" if stand < 0 else str(stand)
        d = "-" if dead < 0 else str(dead)
        print(f"{kind:36} {s:>9} {d:>9}  {how}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
