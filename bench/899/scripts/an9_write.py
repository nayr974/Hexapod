import json,collections,os,io
from datetime import datetime
OUT='/home/ryan/build/wt-899/bench/899'; os.makedirs(OUT,exist_ok=True)
P=lambda s: datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
T={t['run']:t for t in json.load(open('tt.json'))}; A={a['run']:a for a in json.load(open('attr2.json'))}; S=json.load(open('spec.json'))['spec']
d=json.load(open('q899_out.json')); bands=json.load(open('bands.json')); miss=json.load(open('head_miss.json'))
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; f=int(k); return xs[f]+(xs[min(f+1,len(xs)-1)]-xs[f])*(k-f)
parts=sorted({k for a in A.values() for k in a['attr']}|{k for a in A.values() for k in a['present']})
# turns.tsv
with open(OUT+'/turns.tsv','w') as f:
    hdr=['run_id','ts','spec_outcome','spec_differs','spec_block','req_to_first_delta_ms','gw_ttft_ms','gw_start_minus_turn_request_ms','hub_ms','prompt_tokens','cached_tokens','uncached','residual_ms','overlap_consumers']+['unc_'+k.replace(' ','_') for k in parts]+['present_'+k.replace(' ','_') for k in parts]
    f.write('\t'.join(hdr)+'\n')
    for r,t in sorted(T.items(),key=lambda kv:kv[1]['ts']):
        a=A.get(r); s=S.get(r) if isinstance(S.get(r),dict) else {}
        hub=(t['derived']-t['ttft']-t['gw_after_tr_ms']) if t['derived'] is not None and t['ttft'] is not None else None
        row=[r,t['ts'],s.get('outcome','none'),s.get('differs'),s.get('block'),t['derived'],t['ttft'],t['gw_after_tr_ms'],hub,t['p'],t['c'],t['unc'],a['res'] if a else None,'|'.join(sorted({o['name'] for o in t['ov']}))]
        row+=[(a['attr'].get(k,0) if a else None) for k in parts]+[(a['present'].get(k,0) if a else None) for k in parts]
        f.write('\t'.join('' if v is None else (('%.1f'%v) if isinstance(v,float) else str(v)) for v in row)+'\n')
o=io.StringIO(); w=lambda *x: print(*x,file=o)
w('# 899 request -> first token, decomposed. Window %s .. %s (UTC), gx10-1 store mode=ro.'%(d['T0'],d['now'][:19]))
w('# Q = queried from rows; D = derived (arithmetic on queried figures).')
w('population: turn_marks session reachy, speech_end_to_first_heard_ms>0: %d runs (Q).'%d['n_marks'])
w('  excluded: 202 runs whose first Tier A row is TierUnavailable, all 2026-12-06 (Tier A outage; answered elsewhere) (Q).')
w('  Tier A turns 716; with gateway ttft 700; with ttft+usage (prompt,cached) 676 = decomposition set (Q).')
w('')
w('## totals (676 set)')
w('req->first_delta = anchor_ts+marks_ms.first_delta - turn_request.ts: p50 859 p90 1676 ms (Q; pooled 700: p50 859 p90 1656)')
w('gateway ttft_ms (first request row of run, tags.run_id): p50 754 p90 1423 (Q, n 700)')
w('gateway start - turn_request ts: p50 1 p90 9 ms (Q); NEGATIVE on adopted speculation (p50 -315) (Q)')
w('hub = first_delta - gateway first token: p50 87 p90 354 ms (Q) -- not decomposed by any row')
w('')
w('## slope and floor')
w('idle turns (no other Tier A row overlapping submit..first token, no error), n 441 with unc<=4000:')
w('  Theil-Sen ttft = 345.4 + 0.5014*uncached ms (D from Q rows); OLS n 442: 371.2 + 0.5436 (D)')
w('  doc (2026-09-23 engine): 237.9 + 0.4715')
w('bins (Q): unc 0-400 n44 p50 495 | 400-600 n113 613 | 600-800 n135 699 | 800-1000 n49 762 | 1000-1400 n57 928 | 1400-2000 n25 1199 | 2000-4000 n18 1566')
w('floor: warm rows (consumer warm) uncached<=40 with no other Tier A in flight: n 7404, ttft p10 234 p50 276 p90 566 min 148 (Q)')
w('  turn intercept above warm floor: 345.4-276 = 69 ms (D)')
w('')
w('## uncached tokens by part (676 set; attribution walks back from prompt end, cache boundary = cached_tokens)')
w('%-28s %9s %9s %9s %9s %7s'%('part','present_mean','unc_mean','unc_p50','unc_p90','share'))
tot=sum(a['unc'] for a in A.values())
for k in parts:
    pr=[a['present'].get(k,0) for a in A.values()]; un=[a['attr'].get(k,0) for a in A.values()]
    w('%-28s %9.1f %9.1f %9.0f %9.0f %6.1f%%'%(k,sum(pr)/len(pr),sum(un)/len(un),q(un,.5),q(un,.9),100*sum(un)/tot))
w('uncached total mean %.1f p50 %.0f p90 %.0f (Q: prompt_tokens-cached_tokens); parts tokenized with the model tokenizer.json offline (Q)'%(tot/len(A),q([a['unc'] for a in A.values()],.5),q([a['unc'] for a in A.values()],.9)))
w('history rows uncached: warm completed since previous his-turn row n 323 mean 34 p50 5 p90 24; not n 353 mean 278 p50 207 p90 628 (gap p50 7.2 s) (Q)')
w('')
w('## cached head')
w('head cached to within one block (miss<1600): 665/676 = 98.4%% (Q). head miss >=1 block: 11 (1.6%%).')
w('  every miss 0.1-9.2 s after a reachy history_reseed; warm before it AmbientAborted 8, CancelledError 1, completed 2 (Q):')
for m in miss: w('   ',json.dumps(m))
R=[r for r in d['reseeds'] if r.get('session_id')=='reachy']
w('reachy history_reseed rows in window: %s (Q)'%dict(collections.Counter(r.get('reason') for r in R)))
w('brain_started rows in window: %d (Q)'%sum(1 for b in d['boots'] if b['event']=='brain_started'))
n04=[t for t in T.values() if '11:55'<=t['ts'][11:16]<='12:30']
w('04:00 America/Vancouver = 12:00Z: answered Tier A turns 11:55-12:30Z: %d; head misses among them 0 (Q)'%len(n04))
prev=None; ch=[]
for t in sorted(T.values(),key=lambda t:t['start']):
    if prev and t['tools_sha']!=prev: ch.append(t['run'])
    prev=t['tools_sha']
w('tools_sha change between consecutive answered turns: %d; head misses on those turns: %d (Q)'%(len(ch),sum(1 for r in ch if r in A and A[r]['attr'].get('head_miss(>=1 block)',0))))
w('head partial last block (cache boundary <1600 tokens before head end): mean 79 tokens/turn (Q)')
w('')
w('## Tier A contention (other Tier A gateway row overlapping submit..first token), 676 set (Q)')
w('consumer               turns  %turns  residual p50  p90   (residual = ttft-345.4-0.5014*unc, D)')
w('speculative (own run\'s aborted spec, CancelledError) 180  26.6%   158   616')
w('inner_turn (reachy-iv, priority 2; 41/43 AmbientAborted) 43  6.4%   96   619')
w('warm                                                 14  2.1%   93  1542')
w('idle (none)                                         442 65.4%    0   213 (mean 61)')
w('pages.card, pages.digest, pages.same, pages.position.*, subconscious_look, mind.taste_verdict, briefing*, nightly: 0 overlaps (Q)')
w('')
w('## speculation by arm (Tier A turns, Q): outcome n | ttft p50/p90 | req->first_delta p50/p90')
w('none 348 | 726/1294 | 862/1761 ; adopted 158 | 704/1227 | 563/1130 (lead p50 288.5) ; aborted 210 | 940/1626 | 1012/1812')
w('aborted causes: prompt_differs 209, not_ready 1; differs/block: late_tail/room 115, base_not_taken/room 73, late_tail/late_context 7, other 14')
day=collections.Counter((t['ts'][:10],(S[r].get('outcome') if isinstance(S.get(r),dict) else 'none')) for r,t in T.items())
w('by day (adopted/aborted/none): '+'; '.join('%s %d/%d/%d'%(dd,day[(dd,'adopted')],day[(dd,'aborted')],day[(dd,'none')]) for dd in sorted({k[0] for k in day})))
w('')
w('## decomposition as a sum (means of turns in each band of req->first_delta; components sum to the band mean exactly) (D)')
for b,v in bands.items():
    w('-- %s n %d mean %.0f'%(b,v['n'],v['mean_D']))
    for k,x in sorted(v['parts'].items(),key=lambda kv:-abs(kv[1])): w('   %-62s %7.1f'%(k,x))
w('')
w('## counterfactuals on the same rows (D): pooled req->first_delta p50 859 p90 1676')
for line in ['C1 adopt spec across room/late-tail difference (187 eligible): p50 719 (-140) p90 1470 (-207)',
 'C2 history rows cached before next turn (warm after the reply lands): p50 791 (-68) p90 1512 (-164)',
 'C1+C2: p50 652 (-208) p90 1280 (-396)',
 'C5 late memory out of the tail: p50 766 (-93) p90 1598 (-78)',
 'C4 self block out of the tail: p50 807 (-52) p90 1642 (-34)',
 'C3 no wait behind inner turn/warm: p50 852 (-7) p90 1641 (-35)']: w(line)
open(OUT+'/decomposition.txt','w').write(o.getvalue())
print(o.getvalue()[:400])
