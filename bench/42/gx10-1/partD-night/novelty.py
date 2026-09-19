import sqlite3,json,re,math
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
R=[json.loads(j) for (j,) in c.execute(
  "select json from ledger where writer='perception.sev' "
  "and json_extract(json,'$.event')='sev_event' order by id")]
import importlib.util,sys
sys.path.insert(0,'/home/ryan/Repos/Hexapod/perception/src')
from perception.sev import jaccard, RING_SIZE, RING_DECAY_S, DEDUP_JACCARD, NOVELTY_MIN_RING, NOVELTY_FLOOR
print("RING_SIZE %s  RING_DECAY_S %s  DEDUP_JACCARD %s  NOVELTY_MIN_RING %s  NOVELTY_FLOOR %s"%(
  RING_SIZE,RING_DECAY_S,DEDUP_JACCARD,NOVELTY_MIN_RING,NOVELTY_FLOOR))
print("identity check  novelty + novelty_sim == 1.0 on all rows:",
  all(abs(r['novelty']+r['novelty_sim']-1.0)<=1e-4 for r in R if r['novelty_prior'] is not None))
print("rows with novelty==1.0:",[(r['at'][11:19],r['novelty_prior'],r['text']) for r in R if r['novelty']==1.0])
print("rows with novelty_prior null:",[(r['at'][11:19],r['novelty']) for r in R if r['novelty_prior'] is None])
# decay evidence: raw jaccard vs recorded (post-decay) similarity
ages=[]
for r in R:
    p=r['novelty_prior']
    if not p or r['novelty_sim']<=0: continue
    raw=jaccard(r['text'],p)
    if raw<=0: continue
    f=r['novelty_sim']/raw
    if f<=0 or f>1.0001: continue
    ages.append((-RING_DECAY_S*math.log2(min(f,1.0)),f,raw,r['novelty_sim']))
ages.sort()
def q(v,p):
    v=sorted(v); k=(len(v)-1)*p; f=int(k); return v[f] if f+1>=len(v) else v[f]+(v[f+1]-v[f])*(k-f)
a=[x[0] for x in ages]; fs=[x[1] for x in ages]
print("\nDECAY, reconstructed from raw jaccard vs recorded novelty_sim  n=%d"%len(a))
print("  decay factor 0.5^(age/1800):  min %.4f  p10 %.4f  med %.4f  p90 %.4f  max %.4f"%(min(fs),q(fs,.1),q(fs,.5),q(fs,.9),max(fs)))
print("  implied prior age (s):        min %.0f  p10 %.0f  med %.0f  p90 %.0f  max %.0f"%(min(a),q(a,.1),q(a,.5),q(a,.9),max(a)))
print("  factor==1.0 (prior scored at zero age) n=%d"%sum(1 for f in fs if f>0.999))
print("  factor<0.5 (prior older than one half-life, 1800 s) n=%d = %.1f%%"%(
  sum(1 for f in fs if f<0.5),100*sum(1 for f in fs if f<0.5)/len(fs)))
print("  raw jaccard: min %.3f med %.3f max %.3f"%(min(x[2] for x in ages),q([x[2] for x in ages],.5),max(x[2] for x in ages)))
print("\npassed_floor (novelty>=%.2f):"%NOVELTY_FLOOR, sum(1 for r in R if r['passed_floor']),"/",len(R))
