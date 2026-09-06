import re, datetime as dt
P="bench/09/partD/pi-app-log-excerpt.txt"
rows=[]
for l in open(P,errors="replace"):
    m=re.match(r"^2026-09-06T\d\d:\d\d:\d\d\+01:00 \| (\d\d:\d\d:\d\d\.\d\d\d) \[(\w+)\] ([\w.]+)(?: \[audio\])?: (.*)$",l.rstrip())
    if not m: continue
    hh=dt.datetime.strptime("2026-09-06 "+m.group(1),"%Y-%m-%d %H:%M:%S.%f")-dt.timedelta(hours=1)  # BST->UTC
    rows.append((hh,m.group(2),m.group(3),m.group(4)))
def f(t): return t.strftime("%H:%M:%S.%f")[:-3]
begins=[(t,re.search(r"seq=(\w+)-stream",msg).group(1)) for t,lv,lg,msg in rows if msg.startswith("dispatch: stream begin")]
ends=[(t,re.search(r"seq=(\w+)-stream",msg).group(1)) for t,lv,lg,msg in rows if msg.startswith("dispatch: stream end")]
sends=[(t,msg) for t,lv,lg,msg in rows if "cortex tts send_text frame" in msg]
buf=[(t,int(re.search(r"~(\d+) ms queued",msg).group(1)), "thinking=yes" in msg) for t,lv,lg,msg in rows if msg.startswith("speaker-buffer:")]
summ=[]
for t,lv,lg,msg in rows:
    m=re.search(r"ws-speak summary seq=(\w+)-stream: wall=([\d.]+)s first_text_at=(\d+)ms spoken=(\d+) chars underrun_chunks=(\d+) buffered_at_end=(\d+) ws_arrival\[chunks=(\d+) slow=(\d+) max_gap=(\d+)ms behind=(\d+)ms\]",msg)
    if m: summ.append((t,)+m.groups())
print("PI SUMMARIES (UTC end time)")
for s in summ: print(f(s[0]),s[1:])
print()
print("PER SEQ")
for t0,seq in begins:
    te=[t for t,s in ends if s==seq]
    S=[x for x in summ if x[1]==seq][0]
    end=S[0]; wall=float(S[2])
    start=end-dt.timedelta(seconds=wall)
    ss=[ (t,m) for t,m in sends if start-dt.timedelta(seconds=1)<=t<=end]
    firstsend=ss[0][0] if ss else None
    # first non-empty non-thinking speaker buffer after firstsend
    fb=[ (t,ms) for t,ms,th in buf if (not th) and firstsend and t>firstsend and t<=end+dt.timedelta(seconds=4)]
    print(seq,"begin",f(t0),"streamend",f(te[0]) if te else "-","wall_start",f(start),"end",f(end),
          "textframes",len(ss),"first_text",f(firstsend) if firstsend else "-",
          "first_buf",(f(fb[0][0])+" ("+str(fb[0][1])+"ms)") if fb else "-",
          "underruns",S[5],"behind",S[10],"maxgap",S[9],"slow",S[8],"chunks",S[7],"spoken",S[4])
    for t,m in ss: print("      text",f(t),m[:110])
