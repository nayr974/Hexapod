"""868/870 live-size read: today's matcher over the 774 marked draws, passing the
robot's own line ONLY where the live assembler would have carried one
(`social.own_line.carried` over the spoken unprompted line before the turn).
Read-only store; no model call. stdin: marked draws JSONL {turn, page}; stdout:
one line per draw: turn, page drawn now ('-' none), carried (0/1)."""
import json
import sys

from brain.context import blocks, prelude
from brain.social import own_line
from brain.store import Store
from mind import subject

s = Store.open_read_only("/home/ryan/.local/share/hexapod/hexapod.db")
got = prelude.pages_rows(s)
entries = blocks.pages_on_turn(got["pages"], got["names"])
lex = got["lexicon"]
c = s._conn
draws = [json.loads(line) for line in sys.stdin if line.strip()]
lo = min(d["turn"] for d in draws)
first_ts = c.execute("select ts from turns where id=?", (lo,)).fetchone()[0]
#: spoken unprompted lines: proactive runs whose speech outcome is spoken.
pro = {r[0] for r in c.execute(
    "select json_extract(json,'$.run_id') from ledger where ts >= date(?, '-2 day') and "
    "json_extract(json,'$.event')='turn_admitted' and json_extract(json,'$.trigger')='proactive'",
    (first_ts,))}
spoken = []
for run, tid in c.execute(
        "select json_extract(json,'$.run_id'), json_extract(json,'$.turn_id') from ledger "
        "where ts >= date(?, '-2 day') and json_extract(json,'$.event')='speech_outcome_set' "
        "and json_extract(json,'$.outcome')='spoken'", (first_ts,)):
    if run in pro and isinstance(tid, int):
        spoken.append(tid)
spoken = sorted(set(spoken))
ended_all = None
for d in draws:
    t = d["turn"]
    his_ts, his_text = c.execute("select ts, text from turns where id=?", (t,)).fetchone()
    line_id = max((x for x in spoken if x < t), default=None)
    line = ""
    carried = False
    if line_id is not None:
        lts, ltext, lsess = c.execute("select ts, text, session_id from turns where id=?",
                                      (line_id,)).fetchone()
        if lsess == "reachy":
            import datetime as dt
            at = dt.datetime.fromisoformat(lts.replace("Z", "+00:00")).timestamp()
            row = {"at": at, "said": ltext, "session_id": "reachy", "turn_id": line_id}
            turns = [dict(zip(("id", "ts", "role", "source", "text"), r)) for r in c.execute(
                "select id, ts, role, source, text from turns where session_id='reachy' and "
                "id > ? and id <= ? order by id", (line_id, t))]
            hts = dt.datetime.fromisoformat(his_ts.replace("Z", "+00:00")).timestamp()
            ended = [e for e in own_line.ended_after(s, row) if e < hts]
            carried, _why = own_line.carried(row, turns, lexicon=subject.lexicon(s), ended=ended)
            line = ltext if carried else ""
    hit = blocks.match_page_on_turn(entries, his_text, lexicon=lex, line=line)
    print(f"{t}\t{hit['id'] if hit else '-'}\t{int(bool(carried))}", flush=True)
