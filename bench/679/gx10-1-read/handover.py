import json, sys, re, datetime as dt, statistics as st
from tokenizers import Tokenizer
tok = Tokenizer.from_file(sys.argv[1])
rows = [json.loads(l) for f in ("rows.jsonl", "rows2.jsonl") for l in open(f)]
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
traces = [r for r in rows if r["_ev"] == "tts_trace" and r.get("session_id") == "reachy"]
pac = {r["run_id"]: r for r in rows if r["_ev"] == "decode_pacing"}
turns = {r["run_id"]: r for r in rows if r["_ev"] == "turn"}
mg = {}
for r in rows:
    if r["_ev"] == "mg" and (r.get("tags") or {}).get("consumer") == "turn":
        mg.setdefault(r["tags"].get("run_id"), {})[r["tags"].get("burst")] = r
TAG = re.compile(r"\[[A-Za-z_]+(?::[^\]]*)?\]")
out = []
for t in traces:
    run = t["run_id"]; cl = t["clauses"]
    if len(cl) < 2: 
        print(run, "one clause"); continue
    t0 = iso(t["t0_ts"])
    raw = (turns.get(run) or {}).get("text") or ""
    b2 = (mg.get(run) or {}).get("2")
    c0, c1 = cl[0], cl[1]
    send_gap = c1["t_first_chunk_ms"] - c0["t_last_chunk_ms"]
    # Pi model: cover = c0 first sent + its audio (after trim) ; chunks
    ch = t["chunks"]
    c0s = [k for k in ch if c0["t_first_chunk_ms"] - .01 <= k[2] <= c0["t_last_chunk_ms"] + .01]
    play_end = None
    clock = None
    for k in c0s:
        clock = max(clock or k[3], k[3]) + k[1] / 48000.0 * 1000
    dry_model = c1["t_first_chunk_ms"] - clock if clock else None
    tagged = bool(TAG.search(raw))
    rec = dict(run=run, ts=t["t0_ts"][11:19], c0_chars=c0["chars"], c0_audio=c0["audio_seconds"], c1_chars=c1["chars"],
               send_gap=round(send_gap), dry_model=round(dry_model) if dry_model is not None else None, tagged=tagged,
               cush0=c0.get("cushion"), cush1=c1.get("cushion"))
    if b2:
        p = pac.get(run, {})
        end = iso(b2["ts"]); start = end - dt.timedelta(milliseconds=b2["total_ms"])
        start_ms = (start - t0).total_seconds() * 1000
        fd = start_ms + b2["ttft_ms"]
        n = b2["completion_tokens"]; per = (b2["total_ms"] - b2["ttft_ms"]) / max(1, n - 1)
        # request 2 text: raw after the head; find head by clause 0 text match on spoken axis
        # approximate: request 1's assistant prefill chars from turn_request is not here; use clause0 text end in raw
        c0t = c0["text"]
        # locate end of clause 0 in raw by its last 6 chars
        key = c0t[-6:]
        k0 = raw.find(key)
        head_end = k0 + len(key) if k0 >= 0 else 0
        rest = raw[head_end:]
        # first spoken char of clause 1: first alnum not inside a tag
        masked = TAG.sub(lambda m: "\0" * len(m.group()), rest)
        m = re.search(r"[A-Za-z0-9]", masked)
        pos = m.start() if m else 0
        pre = rest[:pos]
        pre_tokens = len(tok.encode(pre, add_special_tokens=False).ids) if pre.strip() else 0
        c1_end = masked.find(c1["text"][-4:], pos)
        c1_tokens = len(tok.encode(rest[pos:c1_end + 4], add_special_tokens=False).ids) if c1_end >= 0 else None
        rec.update(fd_ms=round(fd), per_tok=round(per, 1), pre=pre.strip()[:24], pre_tok=pre_tokens,
                   tag_cost=round(pre_tokens * per), c1_tok=c1_tokens,
                   fd_to_c1req=round(c1["t_request_ms"] - fd), c0_req=round(c0["t_request_ms"]), c1_req=round(c1["t_request_ms"]),
                   c0_audio_end=round(clock) if clock else None, ttv1=round(c1["t_first_chunk_ms"] - c1["t_request_ms"]),
                   ttv0=round(c0["t_first_chunk_ms"] - c0["t_request_ms"]), lead=round(fd - c0["t_request_ms"]),
                   hold=p.get("hold_release"))
    out.append(rec)
for r in out: print(json.dumps(r))
def med(x): x=[v for v in x if v is not None]; return (round(st.median(x)), max(x), len(x)) if x else None
print("send_gap", med([r["send_gap"] for r in out]))
print("dry_model>0", sum(1 for r in out if (r["dry_model"] or 0) > 0), "of", len(out))
print("tag_cost (tagged pre>0)", med([r.get("tag_cost") for r in out if r.get("pre_tok")]))
print("fd_to_c1req", med([r.get("fd_to_c1req") for r in out]))
print("per_tok", med([r.get("per_tok") for r in out]))
print("ttv1", med([r.get("ttv1") for r in out]), "ttv0", med([r.get("ttv0") for r in out]), "lead", med([r.get("lead") for r in out]))
tg=[r for r in out if r.get("pre_tok")]
print("tagged-before-c1 n", len(tg))
print("share of fd->c1 request", sorted(round(r["tag_cost"]/r["fd_to_c1req"],2) for r in tg))
print("c1 words cost", med([round(r["c1_tok"]*r["per_tok"]) for r in tg]))
print("tag vs c1 words larger", sum(1 for r in tg if r["tag_cost"]>r["c1_tok"]*r["per_tok"]), "of", len(tg))
dried=[r for r in out if (r["dry_model"] or 0)>0]
print("dried", [(r["run"], r["dry_model"], r.get("tag_cost")) for r in dried])
print("tag >= dry on dried", sum(1 for r in dried if (r.get("tag_cost") or 0)>=r["dry_model"]), "of", len(dried))
