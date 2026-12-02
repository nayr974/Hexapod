"""Brief 737: loads the gx10-1 dumps named in QUERIES.sql (uncollected bench helper)."""
import json,collections,os
import os
S=os.environ['DUMP']  # dump dir (ledger.json, state.json, turns.json)
L=json.load(open(S+'/ledger.json'))
for r in L:
    try: r['j']=json.loads(r['json'])
    except Exception: r['j']={}
    r['e']=r['j'].get('event','') if isinstance(r['j'],dict) else ''
def ev(e,writer=None,source=None):
    return [r for r in L if r['e']==e and (writer is None or r['writer']==writer) and (source is None or r['source']==source)]
C=collections.Counter
ST={r['key']:r for r in json.load(open(S+'/state.json'))}
for r in ST.values():
    try: r['j']=json.loads(r['json'])
    except Exception: r['j']={}
T=json.load(open(S+'/turns.json'))
TID={t['id']:t for t in T}
