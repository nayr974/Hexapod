#!/bin/bash
# A.1 end-to-end: a THROWAWAY second brain (own store, own socket, own port),
# SIGTERM it, time the exit. Touches neither the live unit nor the live store.
set -u
S="$1"; WITH_CLIENT="$2"
REPO=/home/ryan/Repos/Hexapod
rm -rf "$S/run"; mkdir -p "$S/run"
env -i HOME=$HOME PATH=$PATH \
  BRAIN_PORT=18999 BRAIN_HOST=127.0.0.1 \
  BRAIN_STORE_PATH="$S/run/throwaway.db" \
  BRAIN_STORE_SOCKET="$S/run/store.sock" \
  BRAIN_VOICE_ENABLED=0 BRAIN_INTEGRATIONS=0 BRAIN_MIND_LOOP=0 \
  BRAIN_PREFIX_WARM=0 \
  "$REPO/.venv/bin/brain" --env-file /dev/null --no-align --prompts "$REPO/prompts" \
  >"$S/run/brain.log" 2>&1 &
PID=$!
for i in $(seq 1 100); do
  curl -sf http://127.0.0.1:18999/health >/dev/null 2>&1 && break
  kill -0 $PID 2>/dev/null || { echo "BRAIN DIED EARLY"; cat "$S/run/brain.log"; exit 2; }
  sleep 0.2
done
echo "brain up, pid $PID, health $(curl -s -o /dev/null -w %{http_code} http://127.0.0.1:18999/health)"
if [ "$WITH_CLIENT" = "client" ]; then
  "$REPO/.venv/bin/python3" - "$S/run/store.sock" <<'PY' &
import socket, sys, time
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1])
print("store-socket client connected (idle, like perception)", flush=True)
time.sleep(120)
PY
  CLIENT=$!
  sleep 1
else
  CLIENT=""
fi
T0=$(date +%s.%N)
kill -TERM $PID
for i in $(seq 1 600); do
  kill -0 $PID 2>/dev/null || break
  sleep 0.1
done
T1=$(date +%s.%N)
if kill -0 $PID 2>/dev/null; then
  echo "RESULT [$WITH_CLIENT] STILL ALIVE after $(echo "$T1-$T0"|bc) s of SIGTERM"
  kill -KILL $PID
else
  wait $PID; RC=$?
  echo "RESULT [$WITH_CLIENT] exited rc=$RC after $(echo "$T1-$T0"|bc) s"
fi
[ -n "$CLIENT" ] && kill $CLIENT 2>/dev/null
echo "--- tail of its log ---"; tail -6 "$S/run/brain.log"
