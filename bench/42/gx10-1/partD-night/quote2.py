import sqlite3,json
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
R=[json.loads(j) for (j,) in c.execute(
  "select json from ledger where writer='perception.sev' "
  "and json_extract(json,'$.event')='sev_event' order by id")]
def line(r,pfx="  "):
    a=r['actor'] or {}
    print('%s%s  sal %.4f  nov %.4f  vl %.2f  mnorm %.4f  %s  trig=%s  actor=%s/%.2f  shift %.2f'%(
        pfx,r['at'][11:23],r['salience'],r['novelty'],r['vl_score'],r['motion_norm'],
        'EMIT' if r['emitted'] else 'no',r['trigger'],a.get('name'),a.get('confidence') or 0,
        r['egomotion']['shift_px']))
    print('%s   text : %r'%(pfx,r['text']))
    print('%s   doing: %r'%(pfx,r['doing']))
print("=== TEN HIGHEST SALIENCE, ALL %d ROWS ==="%len(R))
top=sorted(R,key=lambda r:-r['salience'])[:10]
for i,r in enumerate(top,1): print(" %2d."%i); line(r)
print("\n=== TOP TEN vs THRESHOLDS ===")
for t in (0.25,0.30,0.35,0.40):
    print("  %.2f keeps %d/10  drops: %s"%(t,sum(1 for r in top if r['salience']>=t),
      [round(r['salience'],4) for r in top if r['salience']<t] or 'none'))
for t in (0.25,0.30,0.35,0.40):
    print("\n=== STRADDLE BAND AT %.2f  (5 just above / 5 just below) ==="%t)
    ab=sorted([r for r in R if r['salience']>=t],key=lambda r:r['salience'])[:5]
    be=sorted([r for r in R if r['salience']<t],key=lambda r:-r['salience'])[:5]
    print("  -- just above (kept) --")
    for r in ab: line(r,"    ")
    print("  -- just below (dropped) --")
    for r in be: line(r,"    ")
