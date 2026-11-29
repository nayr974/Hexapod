import json,gzip,collections,sys,datetime,csv
from mind.common import slug
from mind.candidates import ref_for
from mind import cooling
SC=sys.argv[1]
A=json.loads(gzip.decompress(open(SC+'/pull.json.gz','rb').read()))
TH=json.loads(gzip.decompress(open(SC+'/pull2.json.gz','rb').read()))
N=json.load(open(SC+'/names.json'))
for e in TH:
    r=((e['j'].get('effect') or {}).get('attention') or {}).get('agenda_ref')
    if r and r not in N:
        N[r]=dict(ident='',subject=e['j'].get('thought',''),raw_subject=e['j'].get('thought',''),origin='connect',via='subconscious.thought',row_id=e['id'],thought_row=e['j'])
# relief
for e in A['ledger']:
    j=e['j']
    if j.get('event')=='mind.relief' and 'ae47d6cb111ff76f' in str(j.get('acted')):
        N.setdefault('ae47d6cb111ff76f',dict(ident='',subject=j.get('topic'),raw_subject=j.get('topic'),origin='relief',via='mind.relief',row_id=e['id']))
    if j.get('event')=='mind.say' and j.get('agenda_ref'):
        N.setdefault(j['agenda_ref'],dict(ident='',subject=j.get('want'),raw_subject=j.get('want'),origin='reaction',via='mind.say',row_id=e['id']))
def ep(ts):
    return datetime.datetime.fromisoformat(ts.replace('Z','+00:00')).timestamp()
T654=ep('2026-11-27T01:17:00Z'); W0=ep(A['W0']+'Z'); NOW=ep(A['now'])
CUR=A['curiosity']
state_items={ref_for(i['id']):i for i in A['state']['mind.agenda']['json']['items']}
ev=collections.defaultdict(list)
for e in A['ledger']:
    j=e['j']
    if e['source']=='social' and j.get('agenda_ref') and str(j.get('event','')).startswith('agenda.'):
        ev[j['agenda_ref']].append((ep(j.get('ts') or e['ts']),j.get('event'),j,e['id']))
refs=set(ev)|set(state_items)
def record_of(r):
    k=(N.get(r) or {}).get('store_key') or (state_items.get(r) or {}).get('store_key') or ''
    for x in ev[r]:
        if x[2].get('topic'): k=k or x[2]['topic']
    return k
def faculty(origin,rec):
    if origin in ('topic','curiosity') and rec:
        o=rec.get('origin'); why=str(rec.get('why') or '')
        if o=='live':
            if 'inner_life idea' in why: return 'inner_life IDEA'
            if 'inner_life' in why: return 'inner_life WONDER'
            q=str(rec.get('question',''))
            if q.startswith('Who is ') and 'to you' in q: return 'people relation'
            return 'live (his question / tool)'
        if o is None:
            return 'note_curiosity tool (%s)'%rec.get('session_id')
        return {'page':'page cards','activity':'seen_activity','subconscious':'subconscious WONDER'}.get(o,o)
    return {'goal':'goals','notice':'notice (scene pass)','connect':'subconscious CONNECT','ritual':'rituals','night':'correspond (night note)','expectation':'expectation','afterthought':'afterthought','relief':'relief','intention':'intentions','reaction':'deliberation reaction (mind.say)'}.get(origin,origin)
def kind(origin,subj,rec):
    if origin=='curiosity': return 'question'
    if origin=='topic':
        k=(rec or {}).get('kind')
        if k in ('loom','reverie','preoccupation'): return 'idea'
        if 'inner_life idea' in str((rec or {}).get('why') or ''): return 'idea'
        return 'question'
    if origin=='goal': return 'finding' if str(subj).startswith(('found ','finished ')) else 'thing to bring up'
    if origin=='ritual': return 'body beat'
    if origin in ('connect','relief'): return 'idea'
    return 'thing to bring up'
RAW={}
for e in TH:
    rr=((e['j'].get('effect') or {}).get('attention') or {}).get('agenda_ref')
    if rr: RAW[rr]=(e['j'].get('thought'),'appraiser row %s'%e['id'])
for e in A['ledger']:
    j=e['j']
    if e['source']=='route' and j.get('agenda_ref'): RAW[j['agenda_ref']]=(j.get('text'),'route mind.notice row %s'%e['id'])
    if j.get('event')=='mind.say' and j.get('agenda_ref'): RAW[j['agenda_ref']]=(j.get('want'),'social mind.say row %s'%e['id'])
rows=[]
for r in refs:
    nm=N.get(r) or {}
    es=sorted(ev[r])
    origin=nm.get('origin') or (es[0][2].get('origin') if es else '') or (state_items.get(r) or {}).get('origin')
    k=record_of(r); rec=(CUR.get(k) or {}).get('json') if k else None
    created=[x for x in es if x[1]=='agenda.created']
    st=state_items.get(r)
    born = min([x[0] for x in created] + ([st['created_ts']] if st else []) ) if (created or st) else (es[0][0] if es else None)
    subj = nm.get('subject') or (st or {}).get('subject') or ''
    words = (rec or {}).get('question') if rec else None
    if origin=='goal': words = nm.get('title') and (('finding of goal: ' if subj.startswith('found') else '')+nm.get('title')) or subj
    if not words: words = nm.get('raw_subject') or subj
    rawrec=''
    if r in RAW and RAW[r][0]: words=RAW[r][0]; rawrec=RAW[r][1]
    # end
    raised=[x for x in es if x[1]=='agenda.raised']
    closed=[x for x in es if x[1]=='agenda.source_closed']
    exp=[x for x in es if x[1]=='agenda.expired']
    if raised: end='raised'; endts=raised[0][0]
    elif closed:
        why=''
        if rec:
            if rec.get('merged_into'): why='merged'
            elif rec.get('retracted_by') is not None or rec.get('archived_why') in ('retracted','forgotten'): why='withdrawn'
            elif rec.get('status')=='resolved': why='resolved'
        end={'merged':'merged','withdrawn':'withdrawn (record retracted)','resolved':'resolved (record closed)'}.get(why,'source closed'); endts=closed[0][0]
    elif st: end='still held'; endts=NOW
    elif exp: end='expired'; endts=exp[-1][0]
    else:
        endts=None
        if rec and rec.get('merged_into'): end='merged'
        elif rec and rec.get('status')=='archived': end='withdrawn (record archived: %s)'%rec.get('archived_why')
        elif rec and rec.get('status')=='resolved': end='resolved (record closed)'
        elif origin=='goal' and str(subj).startswith('found '): end='merged (a newer finding of the same goal)'
        else: end='left with no row'
    if not nm and not rec: words=words or '(unresolved ref)'
    minted = None
    if rec:
        fs=rec.get('first_seen') or rec.get('created_at')
        try: minted=ep(fs) if fs else None
        except Exception: minted=None
    m=minted or born
    rows.append(dict(ref=r,origin=origin,kind=kind(origin,subj,rec),faculty=faculty(origin,rec),
        record=k or rawrec or (nm.get('via','') + (' row %s'%nm.get('row_id') if nm.get('row_id') else '')),
        run_id=(rec or {}).get('run_id',''),subject=subj,name=str(words).replace('\n',' '),
        record_status=(rec or {}).get('status',''),
        born=born,minted=m,after654=bool(m and m>=T654),in_window=bool(born and born>=W0),
        age_h=round(((endts or NOW)-born)/3600,1) if born else None,
        end=end,end_ts=endts,creates=len(created),raises=len(raised),person=(rec or {}).get('person') or nm.get('target')))
rows.sort(key=lambda x:(x['born'] or 0))
json.dump(rows,open(SC+'/items.json','w'))
c=collections.Counter((x['kind']) for x in rows); print(c)
print(collections.Counter(x['faculty'] for x in rows).most_common())
print(collections.Counter(x['end'] for x in rows))
print(sum(1 for x in rows if x['after654']), len(rows), sum(1 for x in rows if not x['in_window']))
print([x for x in rows if x['name']=='(unresolved ref)'][:3])
