import json, re, sys
sys.path.insert(0, "bench/51/gx10-1/cutter")
from replay import replay
from brain.gateway_voice.tts import shape_text, CLAUSE_TEXT_MAX_CHARS

def chars_deltas(raw): return list(raw)
def word_deltas(raw): return re.findall(r"\s*\S+|\s+", raw)

runs = json.load(open("bench/51/gx10-1/cutter/runs.json"))
for name, split in (("char", chars_deltas), ("word", word_deltas)):
    ok = []
    print(f"===== granularity: {name}")
    for r in runs:
        raw = "".join(r["assistant_text"])
        if not raw:
            print(f"{r['run_id']}: no assistant row -- skipped"); continue
        got, _ = replay(split(raw), first_min_chars=37)
        got_n = [(shape_text(t)[:CLAUSE_TEXT_MAX_CHARS], len(shape_text(t)), rs) for t, rs in got]
        want = [(c["text"], c["chars"], c["emit_reason"]) for c in r["clauses"]]
        match = got_n == want
        print(f"{r['run_id']}: calls={r['calls']} match={match}")
        if not match:
            for i in range(max(len(got_n), len(want))):
                g = got_n[i] if i < len(got_n) else None
                w = want[i] if i < len(want) else None
                if g != w:
                    print(f"  !! got={g!r}\n  !! want={w!r}")
        else:
            ok.append(r["run_id"])
    print(f"EXACT[{name}]: {len(ok)} {ok}\n")
