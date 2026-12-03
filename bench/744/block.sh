#!/bin/bash
# block.sh <tag> <tb: 0|1> : render his 47 clauses on the bench copy as tag; with tb=1, Tier B
# kept busy by one bench call at a time (5600 words, 150 tokens) for the block's length.
S=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/b744; B=/home/ryan/build/wt-744/bench/744; cd $S
tag=$1; tb=$2
$S/quiet.sh >/dev/null || { echo "HOLD: he spoke"; exit 1; }
rm -f $S/stop_tb_$tag
if [ "$tb" = 1 ]; then python3 -I $B/tierb_loop.py $S/stop_tb_$tag $S/raw/E/loop_$tag 5600 150 & LP=$!; sleep 0.5; fi
echo "$tag start $(date -u +%T)"
python3 -I $B/arms.py $S $S/clause_texts20.json 70 '{"'$tag'":{"schedule":[8],"ref_ctx":50}}' 1 pcm > $S/raw/E/arms_$tag.log 2>&1
touch $S/stop_tb_$tag
[ "$tb" = 1 ] && wait $LP
echo "$tag end $(date -u +%T)"
