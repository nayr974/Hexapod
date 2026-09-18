import base64,json,sys,time,urllib.request
D="/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/sev"
URL="http://127.0.0.1:18300/v1/chat/completions"
PROMPT=("Describe what happens in this clip in one sentence, then answer: "
        "does the figure move LEFT-TO-RIGHT or RIGHT-TO-LEFT, and does it GROW or SHRINK? "
        "Answer DIR: <..> SIZE: <..>")
def post(url,body,key=None,timeout=300):
    req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
    if key: req.add_header("Authorization","Bearer "+key)
    t=time.time()
    try:
        r=urllib.request.urlopen(req,timeout=timeout); d=json.loads(r.read())
    except urllib.error.HTTPError as e:
        return time.time()-t, {"ERROR":e.code,"body":e.read()[:600].decode("utf8","replace")}
    return time.time()-t,d
def vid(name):
    b=open(f"{D}/{name}.mp4","rb").read()
    return {"type":"video_url","video_url":{"url":"data:video/mp4;base64,"+base64.b64encode(b).decode()}}
def framelist(n):
    jp=json.load(open(f"{D}/frames16_q65.json"))[:n]
    return [{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+j}} for j in jp]
def run(label,parts,model="qwen3.8-flash-next",url=URL,key=None):
    body={"model":model,"messages":[{"role":"user","content":parts+[{"type":"text","text":PROMPT}]}],
          "max_tokens":120,"temperature":0.2,"chat_template_kwargs":{"enable_thinking":False}}
    dt,d=post(url,body,key)
    if "ERROR" in d:
        print(f"[{label}] {dt:.2f}s HTTP {d['ERROR']}: {d['body'][:300]}"); return
    u=d["usage"]; m=d["choices"][0]["message"]
    txt=((m.get("content") or "")+" |R:"+(m.get("reasoning_content") or "")[:120])[:260].replace("\n"," ")
    print(f"[{label}] {dt:.2f}s prompt={u['prompt_tokens']} completion={u['completion_tokens']} :: {txt}")
    return u,dt
if __name__=="__main__":
    for a in sys.argv[1:]:
        if a.startswith("v:"): run("video "+a[2:], [vid(a[2:])])
        elif a.startswith("f:"): run(f"framelist {a[2:]}", framelist(int(a[2:])))
