import json,datetime,collections
D='/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/700/'
W0='2026-11-16T00:00:00'; W1='2026-11-29T21:19:06'
CUT687='2026-11-29T04:29:36'
def ep(ts):
    return datetime.datetime.fromisoformat(ts.replace('Z','+00:00')).timestamp()
d1=json.load(open(D+'d1.json')); d2=json.load(open(D+'d2.json')); d3=json.load(open(D+'d3.json'))
TH=[r for r in d1['thoughts'] if W0<=r['ts']<W1]
cited={int(k):v for k,v in d1['cited'].items()}
TURNS=d2['turns']; TBYID={t['id']:t for t in TURNS}
