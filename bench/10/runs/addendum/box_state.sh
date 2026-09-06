#!/usr/bin/env bash
# bench/10/runs/addendum/box_state.sh -- the box-before / box-after record, one
# script so all three addendum arms record exactly the same things in the same
# order (the first run wrote them by hand, arm by arm).
#
#     bash bench/10/runs/addendum/box_state.sh "<label>" > <arm>/box-before.txt
#
# Read-only: it reads units, memory, sockets, the process table, /health and the
# store's max ids.  The only key it reads out of ~/.config/hexapod/brain.env is
# BRAIN_DECODE_PACING; no other line of that file is read or printed.
set -u
LABEL="${1:-box}"
STORE="$HOME/.local/share/hexapod/hexapod.db"

echo "# $LABEL"
echo "\$ date -u -> $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo '$ systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc'
systemctl --user is-active brain stt-nemo-speech tier-a-vllm tier-b-vllm tts-qwen3-vc
echo
echo '$ free -h'
free -h
echo
echo '$ ss -tn | grep -E "18792|18800"'
ss -tn | grep -E "18792|18800"
echo
# The `grep -v` drops this session's own wrapper shells, whose command lines
# quote the harness path and would otherwise match themselves.
echo '$ pgrep -af "loadgen|gpu_sample|stream_feed|mic_feed|tts_feed|bench" | grep -v shell-snapshots  (ambient load check)'
pgrep -af "loadgen|gpu_sample|stream_feed|mic_feed|tts_feed|bench" \
  | grep -v "shell-snapshots" | grep -v "box_state.sh" \
  || echo "(none -- no ambient load, nothing else on the tiers)"
echo
echo '$ nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv'
nvidia-smi --query-compute-apps=pid,used_memory,name --format=csv 2>/dev/null || echo "(nvidia-smi unavailable)"
echo
echo '$ grep "^BRAIN_DECODE_PACING=" ~/.config/hexapod/brain.env   (the only key this script reads)'
grep "^BRAIN_DECODE_PACING=" "$HOME/.config/hexapod/brain.env" || echo "(key absent = default off)"
echo
echo '$ curl -s localhost:18792/health'
curl -s localhost:18792/health
echo
echo
echo '$ systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp'
systemctl --user show brain -p MainPID -p NRestarts -p ActiveEnterTimestamp
python3 - "$STORE" <<'PY'
import sqlite3, sys
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
for t in ("ledger", "runs"):
    (n,) = db.execute(f"select coalesce(max(id),0) from {t}").fetchone()
    print(f"{t:<6} max id: {n}")
PY
