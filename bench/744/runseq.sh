#!/bin/bash
# usage: runseq.sh <name> <set json or -> ; runs steps + render4 for an arm
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/b744; B=/home/ryan/build/wt-744/bench/744; cd $S
T3=$(cat t3.json); T4=$(python3 -c "import json;print(json.dumps(json.load(open('$B/texts4.json'))['texts']))")
n=$1; set=$2
[ "$set" != "-" ] && python3 -I $B/job.py $S 30_set_$n "$set" 3600 | cut -c1-400
python3 -I $B/job.py $S 31_steps_$n '{"job":"steps","mode":"events","texts":'"$T3"',"min_steps":150}' 1800 >/dev/null
python3 -I $B/job.py $S 32_render_$n '{"job":"render","texts":'"$T4"',"ids":["s0","s1","s2","s3"],"tag":"'$n'","ref_ctx":50,"pcm":true}' 1800 >/dev/null
python3 -c "
import json;d=json.load(open('out/res/31_steps_$n.json'));s=d.get('summary',{});r=d['renders']
print('$n',{k:round(v,2) for k,v in s.items()},'xrt',round(sorted(x['xrt'] for x in r)[len(r)//2],2),'fb',round(sorted(x['first_byte_ms'] for x in r)[len(r)//2]),'peak_res',round(d['cuda_peak_reserved_gib'],2), d.get('ok'), (d.get('error') or '')[-300:])"
for i in s0 s1 s2 s3; do cmp -s out/pcm/$n/$i.pcm out/pcm/base/$i.pcm && echo "$n $i identical" || echo "$n $i differs"; done
date -u +%T
