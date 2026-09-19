import sqlite3,json
c=sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro',uri=True)
R=[json.loads(j) for (j,) in c.execute("select json from ledger where writer='perception.sev' and json_extract(json,'$.event')='sev_event' order by id limit 156")]
def line(r):
    print('  %s  sal %.4f  nov %.4f  mnorm %.4f (motion %.1f)  vl %.2f  %s  trig=%s  conf=%s' % (
        r['at'][11:23], r['salience'], r['novelty'], r['motion_norm'], r['motion'], r['vl_score'],
        'EMIT' if r['emitted'] else 'no  ', r['trigger'], r['confirm_via']))
    print('     text : %r' % r['text'])
    print('     doing: %r' % r['doing'])
print("=== TEN HIGHEST SALIENCE ===")
for r in sorted(R,key=lambda r:-r['salience'])[:10]: line(r)
print()
above=sorted([r for r in R if r['salience']>=0.30],key=lambda r:r['salience'])[:5]
below=sorted([r for r in R if r['salience']<0.30],key=lambda r:-r['salience'])[:5]
print("=== FIVE NEAREST ABOVE 0.30 ===")
for r in above: line(r)
print("=== FIVE NEAREST BELOW 0.30 ===")
for r in below: line(r)
