# Brief 418: pick the 60 from the joined rows (raw/rows.jsonl) and write the set + arm 1/2 texts.
# Run as: python3 -I bench/418/select_set.py bench/418/raw   (system python, stdlib only)
# Population: turns.source IN ('voice','web') on the live session 'reachy' (bench sessions have other ids),
# one turn candidate within 250 ms, len(turns.text) == turn_marks.transcript_chars (the row is this turn's text).
# Order: sha1(clip name), first 60 -- independent of any arm's text.
import hashlib, json, sys, os
raw = sys.argv[1]
rows = [json.loads(l) for l in open(os.path.join(raw, "rows.jsonl"))][1:]
pop = [r for r in rows if r.get("turn_source") in ("voice", "web") and r.get("session_id") == "reachy"
       and r.get("n_turn_candidates") == 1 and len(r.get("turn_text") or "") == r.get("transcript_chars")]
pop.sort(key=lambda r: hashlib.sha1(r["clip"].encode()).hexdigest())
pick = pop[:60]
pick.sort(key=lambda r: r["clip"])
out = []
for r in pick:
    sc, part = r["streaming_chars"], r.get("cut_partial") or ""
    if r["texts_differ"] is False:
        a1, how = r["turn_text"], "equal_to_second_pass"  # texts_differ False: same text up to case/strip
    elif sc is not None and 0 <= sc - len(part) <= 1:
        a1, how = part, "cut_partial_len_match"           # partial at commit, final added <=1 char
    else:
        a1, how = None, "not_on_any_row"                  # the final grew after the commit; text not kept
    out.append({"clip": r["clip"], "turn_id": r["turn_id"], "marks_id": r["marks_id"],
                "arm1_first_pass": a1, "arm1_how": how, "arm2_second_pass": r["turn_text"],
                "reference": r["turn_text"], "reference_note": "second pass verbatim",
                "clip_s": r["second_pass_clip_s"], "lead_s": r["second_pass_lead_s"],
                "marks_ms": r["marks_ms"], "second_pass_ms": r["second_pass_ms"],
                "anchor_ts": r["anchor_ts"], "turn_ts": r["turn_ts"], "marks_ts": r["marks_ts"]})
json.dump(out, open(os.path.join(raw, "set60.json"), "w"), indent=1, ensure_ascii=False)
print("population", len(pop), "picked", len(out),
      {h: sum(1 for o in out if o["arm1_how"] == h) for h in ("equal_to_second_pass", "cut_partial_len_match", "not_on_any_row")})
