#!/bin/sh
# Task 158 H1: the readiness barrier for decision-d3-flash.service.
#
# IT DRIVES A REAL QUESTION, NOT /health. `/health` answers 200 as soon as the
# listener binds; it cannot tell a server that loaded its decision head from
# one that did not. This posts a `choice` with two named options and requires
# a probability back FOR A NAMED OPTION, so a start that cannot decide fails
# and Restart=always retries it instead of leaving a port that answers
# nothing useful. The barrier is the brief's acceptance test run at every
# start.
#
# THE KEY IS READ FROM THE ENVIRONMENT AND NEVER PUT ON A COMMAND LINE: curl's
# argv is world-readable in /proc, so the header goes in through a file
# descriptor (`--config -`) and the value never appears in `ps`.
#
# IT ALSO ASSERTS THE 401. An unauthenticated :8020 is the wrong service, not
# a degraded one (see the unit's header and the 2026-09-25 00:07Z Tier B
# swap), and the unit's ExecStartPre cannot see what the server did with the
# key -- only a probe can.
set -eu

ADDR=${HEXAPOD_BIND_ADDR:?HEXAPOD_BIND_ADDR is not set}
PORT=8020
URL="http://${ADDR}:${PORT}/v1/systemone"
KEY=${LLAMA_API_KEY:?LLAMA_API_KEY is not set}

BODY='{"state":"The readiness barrier is asking whether this server can decide.",
       "questions":{"ready":{"type":"choice",
         "instructions":"Is this server able to answer a decision question?",
         "criteria":{"yes":null,"no":null}}}}'

# 1. The listener, with a bounded wait. llama.cpp mmaps the weights and
#    results 157 measured 3.16 s cold, so 60 s is ~19x the measured load and
#    still bounded -- TimeoutStartSec=180 is the outer bound.
i=0
while [ "$i" -lt 120 ]; do
  if curl -fsS --max-time 2 -o /dev/null "http://${ADDR}:${PORT}/health" 2>/dev/null; then
    break
  fi
  i=$((i + 1))
  sleep 0.5
done
[ "$i" -lt 120 ] && echo "ready: listener up after $(awk "BEGIN{print $i*0.5}") s" || {
  echo "READINESS FAILED: no listener on ${ADDR}:${PORT} in 60 s" >&2; exit 1; }

# 2. UNKEYED MUST BE 401. Checked BEFORE the keyed call, so a server that
#    ignored the key cannot be certified by the keyed call succeeding.
unkeyed=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 \
            -H 'Content-Type: application/json' -d "$BODY" "$URL" || echo 000)
if [ "$unkeyed" != "401" ]; then
  echo "READINESS FAILED: unkeyed POST returned ${unkeyed}, wanted 401 -- the server is NOT keyed" >&2
  exit 1
fi
echo "ready: unkeyed POST -> 401"

# 3. The real question. The key reaches curl through stdin, never argv.
out=$(printf 'header = "Authorization: Bearer %s"\n' "$KEY" \
      | curl -sS --max-time 20 --config - \
             -H 'Content-Type: application/json' -d "$BODY" "$URL") || {
  echo "READINESS FAILED: the keyed question did not complete" >&2; exit 1; }

# 4. A PROBABILITY FOR A NAMED OPTION, asserted by a parser and not by grep.
#    `answers.ready.probabilities.yes` must be a number in [0,1] and the
#    vector must sum to 1. A grep for "probabilities" would pass on an error
#    body that happened to contain the word.
echo "$out" | /usr/bin/python3 -c '
import json, sys
d = json.load(sys.stdin)
p = d["answers"]["ready"]["probabilities"]
assert set(p) == {"yes", "no"}, f"options came back as {sorted(p)}"
for k, v in p.items():
    assert isinstance(v, (int, float)) and 0.0 <= v <= 1.0, f"{k}={v!r} is not a probability"
total = sum(p.values())
assert abs(total - 1.0) < 1e-3, f"the vector sums to {total!r}, not 1"
yes, no = p["yes"], p["no"]
print("ready: decided, p(yes)=%.4f p(no)=%.4f sum=%.6f" % (yes, no, total))
' || { echo "READINESS FAILED: no usable probability vector came back" >&2; exit 1; }
