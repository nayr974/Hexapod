"""Task 46 Part F -- reconstruct the history region at two consecutive
first-call turn states from the `turns` rows, and diff byte for byte.
Read-only: opens the live store with mode=ro, posts nothing anywhere."""
import json, pathlib, sqlite3, sys, difflib
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
from brain.context.history import SessionHistory, HISTORY_HEADER, HISTORY_INTRO

DB = "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"
con = sqlite3.connect(DB, uri=True); con.row_factory = sqlite3.Row
BOUNDARY = 6404   # state.day_boundary.boundary_seq -- but see note below

# The reachy session's rows are id-ordered; the region scopes id > boundary_seq.
rows = [dict(r) for r in con.execute(
    "select id,ts,session_id,turn_seq,role,text,speaker,speaker_epoch,source,run_id"
    " from turns where session_id='reachy' order by id")]
print("reachy turns rows total:", len(rows), "id range", rows[0]['id'], rows[-1]['id'])

def region_at(upto_id, boundary):
    h = SessionHistory("reachy", block=800, max_blocks=8)
    h.reset(boundary)
    h.append_rows([r for r in rows if boundary < r["id"] <= upto_id])
    return h

# Two consecutive first calls, 22:02:49.114Z and 22:02:52.547Z.
# Their own user rows (5207, 5209) are held pending, so the region each saw
# ends at the previous assistant row: 5206 and 5208.
for boundary in (BOUNDARY,):
    A = region_at(6498, boundary)
    B = region_at(6500, boundary)
    ta, tb = A.lines_text(), B.lines_text()
    print(f"\nboundary={boundary}  A entries={len(A.entries)} bytes={len(ta)}  "
          f"B entries={len(B.entries)} bytes={len(tb)}")
    # first differing byte
    n = min(len(ta), len(tb))
    i = 0
    while i < n and ta[i] == tb[i]:
        i += 1
    print("first differing byte offset:", i, "of A", len(ta), "/ B", len(tb))
    print("  A tail from there:", repr(ta[i:i+160]))
    print("  B tail from there:", repr(tb[i:i+160]))
    print("  B added lines:", [e.line[:80] for e in B.entries[len(A.entries):]])
    pathlib.Path("regionA.txt").write_text(ta); pathlib.Path("regionB.txt").write_text(tb)
