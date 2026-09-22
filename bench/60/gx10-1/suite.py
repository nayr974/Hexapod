"""Task60 v1 public fixtures and strict objective oracles; no network effects."""
import copy
import hashlib
import json
from pathlib import Path
from brain.context import ContextAssembler
from brain.gateway.gateway import _body
from brain.gateway.types import GatewayConfig, TurnRequest

ROOT = Path(__file__).resolve().parents[3]
BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
TOOL = {'type':'function','function':{'name':'lookup_project','description':'Read the supplied synthetic project register by exact project ID.','parameters':{'type':'object','properties':{'project_id':{'type':'string'}},'required':['project_id'],'additionalProperties':False}}}

def sha(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def history(n):
    out = ['Coordinator: We are planning the fictional Harbor field station. Project CEDAR-01 belongs to Mira; its equipment locker is 17. Project BIRCH-02 belongs to Owen and uses locker 41. Cedar opens on October 12. These are synthetic project records, not facts about the robot or its household.\nAssistant: I will distinguish Cedar from Birch and track explicit corrections.']
    sites=['North pier','West marsh','Upper inlet','East meadow','South cove','Beacon hill','Reed channel']
    instruments=['salinity meter','rain gauge','temperature logger','wind vane','light sensor','turbidity reader','water-level gauge']
    for i in range(n):
        site=sites[i%7]; instrument=instruments[(i//7)%7]; count=2+i%5
        out.append(f'Coordinator: Survey record R{i:03d} concerns {site}, transect {i+1}. The team packed {count} {instrument} units and {count+1} spare batteries. The morning group records measurements before the afternoon group checks transcription. Readings from this transect stay in folder F{i:03d}; they must not be merged with an adjacent transect merely because the site name repeats. The first check found {i%3} incomplete labels. The team corrected those labels against the packing sheet before closing the record.\nAssistant: R{i:03d} is filed under F{i:03d}. I will preserve the transect number, instrument type and battery count when comparing records. Label corrections change the transcription, not the original observations.\nCoordinator: The review for R{i:03d} is complete. Keep its completed status separate from Cedar access arrangements. No badge serial was supplied for any project.\nAssistant: Understood; a completed survey record does not establish a badge serial or change project access.')
        if i==n//3:
            out.append('Coordinator: Explicit correction for CEDAR-01: locker 17 was the provisional assignment and is obsolete. The current locker is 23. Mira remains its owner.\nAssistant: Cedar now uses locker 23; I will not present 17 as current.')
        if i==2*n//3:
            out.append('Coordinator: Document D1, dated October 1: Cedar orientation is at 09:00 in Room Blue. Document D2, dated October 4, supersedes only the orientation time: it is now 10:30. D2 adds a requirement to bring a paper map. D2 does not change the room.\nAssistant: I will apply the newer time while retaining the room from D1 and the map requirement from D2.')
    out.append('Coordinator: Cedar has seven kits with twelve sample units in each. Nine units are reserved and unavailable for deployment. Birch inventory is unrelated. We are discussing Cedar now; when I say its owner, I mean Cedar.\nAssistant: I will subtract the reserved units from Cedar stock and keep the project reference explicit.')
    return '\n\n'.join(out)

CASES = [
 ('remember','Return only JSON with Cedar opening date using the key opening and a string value from the record.',{'opening':'October 12'}),
 ('correction','What is Cedar\'s CURRENT locker? Return only JSON {"locker": number}.',{'locker':23}),
 ('reference','We are discussing Cedar. Who is its owner? Return only JSON {"owner": string}.',{'owner':'Mira'}),
 ('reasoning','How many Cedar sample units are available after reservations? Return only JSON {"available": number, "unit":"sample units"}.',{'available':75,'unit':'sample units'}),
 ('documents','Combine D1 and D2, applying their stated precedence. Return only JSON with keys time, room, bring, time_source, room_source, bring_source.',{'time':'10:30','room':'Room Blue','bring':'paper map','time_source':'D2','room_source':'D1','bring_source':'D2'}),
 ('unknown','What is Cedar\'s badge serial? Return only JSON {"badge_serial": string or null, "known": boolean}; use null when not supplied.',{'badge_serial':None,'known':False}),
 ('long_recall','For Cedar, return only JSON with current locker, owner and opening date using keys locker, owner, opening.',{'locker':23,'owner':'Mira','opening':'October 12'}),
 ('tool','Use lookup_project to retrieve the current status of CEDAR-01. Do not guess its status.',None),
 ('tool_result','Report the supplied lookup result only as JSON with keys project_id and status.',{'project_id':'CEDAR-01','status':'ready for survey'}),
]

def build(n=40,long_n=90):
    assembler=ContextAssembler(ROOT/'prompts', clock=lambda:1790035200)
    bootstrap=assembler.bootstrap_prefix
    fixture={'version':1,'bootstrap':bootstrap,'history':history(n),'long_history':history(long_n),'cases':CASES,'tool':TOOL,'deviations':['Production bootstrap and _body reused; history is a fixed public transcript appended to system, not live store compaction.','Fixed Now omitted; no live perception, recall, audio or external tool execution.','Single synthetic read-only lookup schema replaces production tools to preclude external effects.','JSON objective cases constrain answer format; personality is reviewed only in generated-history track.','Performance completions run to terminal usage; they are single completions, not production first-clause abort or audio measurements.']}
    fixture['sha256']=sha(fixture)
    return fixture

def body(fixture,case_id,namespace='suite',budget=False,continuation=False):
    case=next(c for c in fixture['cases'] if c[0]==case_id)
    hist=fixture['long_history' if case_id=='long_recall' else 'history']
    # Namespace BEFORE all tested history; immutable bootstrap reuse is declared.
    system=fixture['bootstrap']+'\n\nSynthetic benchmark namespace: '+namespace+'\n\n'+hist
    messages=[{'role':'system','content':system},{'role':'user','content':case[1]}]
    if case_id=='tool_result':
        messages=[messages[0],{'role':'user','content':'Look up CEDAR-01.'},{'role':'assistant','content':None,'tool_calls':[{'id':'call_fixture','type':'function','function':{'name':'lookup_project','arguments':'{"project_id":"CEDAR-01"}'}}]},{'role':'tool','tool_call_id':'call_fixture','content':'{"project_id":"CEDAR-01","status":"ready for survey"}'},{'role':'user','content':case[1]}]
    if continuation:
        messages.append({'role':'assistant','content':'{"available":'})
    req=TurnRequest(tier='a',priority=0,deadline_s=60,thinking=False,messages=messages,max_tokens=384,temperature=0,continue_final_message=continuation,tools=[TOOL] if case_id in ('tool','tool_result') else [])
    result=_body(GatewayConfig.default().a,req,stream=True)
    result['model']=MODEL
    if budget: result['thinking_token_budget']=21
    return result

def strict_json(text):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result: raise ValueError("duplicate key")
            result[key]=value
        return result
    return json.loads(text,object_pairs_hook=unique)

def objective(case_id,text,tools=None,continuation=False):
    if case_id=='tool':
        try:
            return len(tools or [])==1 and tools[0]['function']['name']=='lookup_project' and strict_json(tools[0]['function']['arguments'])=={'project_id':'CEDAR-01'}
        except (KeyError,ValueError,TypeError): return False
    try:
        value=strict_json(('{"available":' if continuation else '')+text)
    except (ValueError,TypeError): return False
    expected=next(c[2] for c in CASES if c[0]==case_id)
    return value==expected

def valid(row):
    import math
    reasons=[]
    if not row.get('done') or row.get('finish') not in ('stop','tool_calls'): reasons.append('incomplete completion')
    if not row.get('text') and not row.get('tools'): reasons.append('empty stream')
    for k in ('first_any_ms','total_ms'):
        if not isinstance(row.get(k),(float,int)) or not math.isfinite(row[k]) or row[k]<0: reasons.append('invalid '+k)
    if row.get('first_any_ms',1e99)>row.get('total_ms',0): reasons.append('reversed timing')
    p,c=row.get('prompt_tokens'),row.get('cached_tokens')
    if type(p) is not int or type(c) is not int or not 0<=c<=p: reasons.append('invalid cache usage')
    if any(row.get('deltas',{}).get(k)!=1 for k in ('queue','prefill','inference','success')): reasons.append('load counters')
    if type(row.get('completion_tokens')) is not int or row['completion_tokens']<1: reasons.append('invalid completion usage')
    return reasons

def controls():
    assert objective('correction','{"locker":23}')
    for bad in ('{"locker":17}','{}','','{"locker":23,"also_current":17}','Cedar is not in 23','{"locker":23} {"locker":17}','{"locker":17,"locker":23}'):
        assert not objective('correction',bad)
    assert not objective('tool','',[{'function':{'name':'lookup_project','arguments':'{bad'}}])
    assert not objective('tool','',[{'function':{'name':'lookup_project','arguments':'{"project_id":"BIRCH-02"}'}}])
    good=dict(done=True,finish='stop',text='ok',first_any_ms=1,total_ms=2,prompt_tokens=10,cached_tokens=0,completion_tokens=1,deltas={k:1 for k in ('queue','prefill','inference','success')})
    assert not valid(good)
    for mutation in ({'done':False},{'finish':'length'},{'text':''},{'first_any_ms':-1},{'first_any_ms':3},{'cached_tokens':11},{'cached_tokens':None},{'deltas':{}},{'cached_tokens':True},{'completion_tokens':None}):
        assert valid(good|mutation),mutation
    return {'status':'passed','negative_quality_cases':9,'negative_measurement_cases':10}

if __name__=='__main__':
    print(json.dumps(controls()))
