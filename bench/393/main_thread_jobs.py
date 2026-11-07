import re,collections,datetime,os
p=os.path.expanduser("~/.local/state/hexapod/log/brain.log")
lines=open(p,errors="replace").read().splitlines()
# window: from the last boot (18:12:01) on
start="2026-11-07 18:13:00"; 
tot=collections.Counter(); n=collections.Counter(); loggers=collections.Counter()
first=last=None
for l in lines:
    if l[:19] < start or not l[:4].isdigit(): continue
    first=first or l[:19]; last=l[:19]
    m=re.search(r"brain\.scheduler: job (\S+) \w+ in (\d+) ms",l)
    if m: tot[m[1]]+=int(m[2]); n[m[1]]+=1
    m=re.match(r"\S+ \S+ (\w+)\s+(\S+):",l)
    if m: loggers[m[2]]+=1
print(first,last)
t0=datetime.datetime.fromisoformat(first); t1=datetime.datetime.fromisoformat(last); s=(t1-t0).total_seconds()
print("span s",s)
for k,v in tot.most_common(15): print(f"{k:40s} n={n[k]:5d} total_ms={v:7d} share={v/1000/s*100:5.2f}%")
print("all jobs share %.2f%%"%(sum(tot.values())/1000/s*100))
for k,v in loggers.most_common(12): print(k,v, "%.2f/s"%(v/s))
