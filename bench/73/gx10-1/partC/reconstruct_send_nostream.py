"""Second route for the arm-0 refutation: the same body NON-STREAMED, N=8, and the
classifier driven against the live completion that MUST classify as a promise."""
import json, pathlib, sys, time, httpx
SCR=pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t73")
sys.argv=["x"]
exec(open(SCR/"reconstruct_send.py").read().split("def main()")[0])   # ROOT, metrics, gate, classify
LIVE="Give me a sec — let me actually pull it rather than guess."   # turns row 7306, rcd616dccf825
print("CLASSIFIER CONTROL: the live completion of rcd616dccf825 classifies as",
      repr(classify(LIVE,[])), "(must be 'promise')")
print("CLASSIFIER CONTROL: a tool call classifies as", repr(classify("",[{"name":"web_search"}])))
body=json.load(open(SCR/"arm0.json")); body.pop("stream"); body.pop("stream_options")
out=[]
with httpx.Client() as cl:
    ok=gate(cl); print("GATE OPEN" if ok else "GATE SHUT")
    if not ok: raise SystemExit(2)
    for i in range(1,10):
        m0=metrics(cl)
        r=cl.post(ROOT+"/v1/chat/completions",json=body,timeout=180.0)
        m1=metrics(cl)
        d={k:round(m1.get(k,0)-m0.get(k,0),3) for k in COUNTERS}
        j=r.json(); ch=j["choices"][0]; msg=ch["message"]; u=j["usage"]
        calls=msg.get("tool_calls") or []
        clean=all(abs(d[k]-1)<1e-6 for k in ("q_cnt","p_cnt","i_cnt"))
        cls="tool_call" if calls else classify(msg.get("content") or "",[])
        print(f"arm0-nostream #{i} kept={clean} {cls:9s} finish={ch['finish_reason']} "
              f"prompt={u['prompt_tokens']} cached={(u.get('prompt_tokens_details') or {}).get('cached_tokens')} "
              f"compl={u['completion_tokens']} d(q,p,i)=({d['q_cnt']},{d['p_cnt']},{d['i_cnt']}) | "
              f"{(calls[0]['function']['name'] if calls else (msg.get('content') or '')[:70])!r}")
        out.append({"arm":"arm0-nostream","attempt":i,"kept":clean,"class":cls,
                    "finish":ch["finish_reason"],"usage":u,"deltas":d,
                    "text":msg.get("content") or "","calls":[{"name":c["function"]["name"]} for c in calls]})
        if sum(1 for o in out if o["kept"])>=8: break
    gate(cl)
json.dump(out,open(SCR/"arm0-nostream.json","w"),indent=0)
