"""899 gather: read-only (mode=ro). Emits numbers only: no turn text."""
import sqlite3, json, sys, re
from datetime import datetime, timedelta, timezone
TOK = "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd/tokenizer.json"
from tokenizers import Tokenizer
tk = Tokenizer.from_file(TOK)
def ntok(s): return len(tk.encode(s, add_special_tokens=False).ids) if s else 0
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
c = db.cursor()
now = datetime.now(timezone.utc)
T0 = (now - timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%S')
T0b = (now - timedelta(days=7, minutes=30)).strftime('%Y-%m-%dT%H:%M:%S')
out = {"now": now.isoformat(), "T0": T0}
# 1 turn_marks
marks = {}
for ts, j in c.execute("select ts,json from ledger where source='gateway' and ts>=? and writer='brain.gateway_voice' and json like '%\"turn_marks\"%'", (T0,)):
    d = json.loads(j)
    if d.get("event") != "turn_marks" or d.get("session_id") != "reachy": continue
    v = d.get("speech_end_to_first_heard_ms")
    if not v or v <= 0 or not d.get("run_id"): continue
    m = d.get("marks_ms") or {}
    marks[d["run_id"]] = {"ts": ts, "anchor_ts": d.get("anchor_ts"), "anchor": d.get("anchor"), "fd": m.get("first_delta"),
                          "se2h": v, "words": d.get("transcript_words"), "chars": d.get("transcript_chars")}
out["n_marks"] = len(marks)
runs = set(marks)
# 2 turn_request, commit_to_submit, decode_pacing, history_reseed, boots
HEAD = [("room", ("## Room model", "Seen by the camera", "Happening (")),
        ("page", ("## What I know about", "## What I keep pages on")),
        ("late", ("## Looked up for this turn", "Looked up in memory")),
        ("findings", ("Things I looked up or worked out",)),
        ("recall", ("## Recall",)), ("ask_working", ("What I have worked out on something",)),
        ("ask_which", ("He may have taken back",)),
        ("self", ("## Self (live)",)), ("thought", ("## A thought of its own",)),
        ("on_my_mind", ("## On my mind",)), ("thread", ("## Where we are, as I read it",)),
        ("own_line", ("## What I said to him, unprompted",)), ("log_check", ("## What the record holds",)),
        ("invited", ("## He asked what is on my mind",)), ("recap", ("The last thing said",)),
        ("held", ("Said to me while my thinking",)), ("prelude", ("## Daily prelude",))]
def klass(p):
    for name, pre in HEAD:
        if any(p.startswith(x) for x in pre): return name
    if p.startswith("## "): return "hdr:" + p[3:23]
    return None
SC = "--- system_context ---"
def wrap(role, content): return f"<|im_start|>{role}\n{content}<|im_end|>\n"
GEN = "<|im_start|>assistant\n<think>\n\n</think>\n\n"
reqs, cts, dps, reseeds, boots = {}, {}, {}, [], []
for i, ts, w, j in c.execute("select id,ts,writer,json from ledger where source='gateway' and ts>=? and writer in ('brain.turn','brain.context.history','brain.app')", (T0,)):
    if w == 'brain.app':
        if '"brain_started"' in j or '"engine_boot_verified"' in j:
            d = json.loads(j); boots.append({"ts": ts, "event": d.get("event")})
        continue
    if w == 'brain.context.history':
        if '"history_reseed"' in j:
            d = json.loads(j)
            reseeds.append({"ts": ts, **{k: v for k, v in d.items() if isinstance(v, (int, float, bool)) or (isinstance(v, str) and len(v) < 40 and k not in ('text',))}})
        continue
    if '"run_id"' not in j: continue
    if '"turn_request"' in j:
        d = json.loads(j)
        if d.get("event") != "turn_request" or d.get("run_id") not in runs or d.get("request_index") != 1: continue
        r = {"id": i, "ts": ts, "tool_count": d.get("tool_count"), "tools_sha": d.get("tools_sha"), "system_sha": d.get("system_sha"),
             "priority": d.get("priority"), "directive_chars": d.get("directive_chars"), "room": d.get("room_block"),
             "n_hist_ids": len(d.get("history_row_ids") or []), "fold": {k: v for k, v in (d.get("fold") or {}).items() if isinstance(v, (int, float, bool))},
             "msg_roles": [(m.get("role"), m.get("chars")) for m in (d.get("messages") or []) if isinstance(m, dict)]}
        tail = d.get("tail")
        if isinstance(tail, dict) and tail.get("messages") is not None:
            msgs = tail["messages"]; r["keep"] = tail.get("keep")
            hist = msgs[:-1]; last = msgs[-1] if msgs else None
            r["hist_tok"] = [ntok(wrap(m.get("role"), m.get("content") or "")) if isinstance(m.get("content"), str) else None for m in hist]
            r["hist_roles"] = [m.get("role") for m in hist]
            parts = {}
            if last and isinstance(last.get("content"), str):
                body = last["content"]; dc = d.get("directive_chars") or 0
                k = body.find(SC)
                if dc and k >= 0:
                    pre = body[:k]; dend = k + len(SC) + 1 + dc
                    parts["directive"] = ntok(body[k:dend]); words = body[dend:]
                else:
                    pre, _, words = body.rpartition("\n\n")
                    if not pre: pre, words = "", body
                parts["his_words"] = ntok(words); r["his_words_chars"] = len(words.strip())
                cur = "unlabelled"
                for p in pre.split("\n\n"):
                    if not p.strip(): continue
                    kk = klass(p.lstrip())
                    if kk: cur = kk
                    parts[cur] = parts.get(cur, 0) + ntok(p)
                r["last_role"] = last.get("role")
                r["last_total"] = ntok(wrap(last.get("role"), body)); r["gen"] = ntok(GEN)
            r["parts"] = parts
        else:
            r["tail_state"] = None if tail is None else tail.get("withheld", "nomsgs")
        reqs[d["run_id"]] = r
    elif '"commit_to_submit"' in j:
        d = json.loads(j)
        if d.get("event") == "commit_to_submit" and d.get("run_id") in runs and d["run_id"] not in cts:
            cts[d["run_id"]] = {"ts": ts, "ms": d.get("ms"), "admitted_ms": d.get("admitted_ms"), "legs": d.get("legs")}
    elif '"decode_pacing"' in j:
        d = json.loads(j)
        if d.get("event") == "decode_pacing" and d.get("run_id") in runs:
            dps[d["run_id"]] = {k: d.get(k) for k in ("requests", "one_request", "prompt_tokens", "cached_tokens", "completion_tokens", "first_clause_cut_ms")}
out.update(reqs=reqs, cts=cts, dps=dps, reseeds=reseeds, boots=boots)
# 3 model_gateway rows, tier a (+b for reference counts)
gw = []
for i, ts, j in c.execute("select id,ts,json from ledger where source='model_gateway' and ts>=?", (T0b,)):
    d = json.loads(j)
    if isinstance(d, str): d = json.loads(d)
    if d.get("tier") not in ("a",): continue
    t = d.get("tags") or {}
    gw.append({"id": i, "ts": ts, "m": d.get("method"), "pr": d.get("priority"), "ttft": d.get("ttft_ms"), "tot": d.get("total_ms"),
               "p": d.get("prompt_tokens"), "c": d.get("cached_tokens"), "o": d.get("completion_tokens"), "err": d.get("error"),
               "ab_in": d.get("aborted_in"), "ab_by": d.get("aborted_by"), "cons": t.get("consumer"), "comp": t.get("component"),
               "run": t.get("run_id"), "sess": t.get("session"), "sys": d.get("system_sha"), "per": d.get("periodic"),
               "wp": d.get("warm_pass"), "wps": d.get("warm_pass_state"), "unc": d.get("uncached"), "rid": d.get("request_id")})
out["gw"] = gw
json.dump(out, sys.stdout)
