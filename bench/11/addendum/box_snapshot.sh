#!/usr/bin/env bash
# bench/11/addendum/box_snapshot.sh -- the box, in one file, before or after an arm.
#
#     bash bench/11/addendum/box_snapshot.sh "<heading>" > <arm>/box-before.txt
#
# This is Part F's by-hand `box-before.txt` / `box-after.txt` written down as a
# script so the two addendum arms are snapshotted identically. It reads exactly
# one line of ~/.config/hexapod/brain.env -- the `BRAIN_DECODE_PACING=` anchor,
# with `grep '^BRAIN_DECODE_PACING'` -- and nothing else in that file is read,
# printed or copied. No unit is started, stopped or restarted here.
set -u
HEAD="${1:-box}"
STORE="$HOME/.local/share/hexapod/hexapod.db"

echo "# $HEAD"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo '$ systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc'
systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc
echo
echo '$ free -h'
free -h
echo
echo '$ ss -tn | grep -E "18792|18800"'
ss -tn | grep -E "18792|18800" || echo "(no robot sockets)"
echo
echo '$ pgrep -af "loadgen|gpu_sample|stream_feed|mic_feed|tts_feed|fixture_keepalive"  (ambient load)'
pgrep -af "loadgen|gpu_sample|stream_feed|mic_feed|tts_feed|fixture_keepalive" \
    | grep -v shell-snapshots || echo "(none)"
echo
echo '$ nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv'
nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv
echo
echo '$ grep "^BRAIN_DECODE_PACING=" ~/.config/hexapod/brain.env   (the only key this script reads)'
grep "^BRAIN_DECODE_PACING=" "$HOME/.config/hexapod/brain.env" || echo "(key absent = default off)"
echo
echo '$ curl -s localhost:18792/health'
curl -s -m 5 localhost:18792/health
echo
echo
echo '$ systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp
echo
for u in tier-a-vllm tier-b-vllm stt-nemo-speech tts-qwen3-vc; do
  printf '%s: ' "$u"
  systemctl --user show "$u" -p MainPID -p ActiveEnterTimestamp | tr '\n' ' '
  echo
done
echo
sqlite3 "file:$STORE?mode=ro" "select 'ledger max id: '||coalesce(max(id),0) from ledger;
select 'runs   max id: '||coalesce(max(id),0) from runs;"
