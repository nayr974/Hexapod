#!/bin/bash
# marker: 290 step 4 gx10-1 gated restart (this agent, scratch /290-step4).
# ONE statement: git status + the quiet gate RE-READ bare + mechanical assertions + the restart.
# The gate's verdict is never inside a pipeline: it runs bare to a file and $? is captured.
# A ruled exception on CLAUSE 2 ONLY, on the exact pair of run_ids, is the one crossing allowed here.
set -u
REPO=/home/ryan/Repos/Hexapod
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
OUT="$1"
DRY="${DRY_RUN:-0}"
EXPECT_IDS='16872|r0b1f05db9d85
16874|re6c3d352e49c'
EXPECT_BREAKDOWN="{'ENGINE-SIDE TierUnavailable (tier a)': 2, 'not engine-side AmbientHeld': 4}"

echo "---- chain start $(date -u +%Y-%m-%dT%H:%M:%S.%3NZ) (gx10-1, Etc/UTC) DRY_RUN=$DRY"

# (0) the tree the restart publishes
cd "$REPO" || exit 90
DIRTY=$(git status --porcelain | wc -l)
HEADH=$(git rev-parse HEAD)
TREEID=$(git rev-parse HEAD^{tree})
echo "live tree HEAD=$HEADH  tree=$TREEID  dirty-lines=$DIRTY"
if [ "$DIRTY" -ne 0 ]; then echo "STOP: live tree not clean ($DIRTY lines)"; exit 91; fi
git merge-base --is-ancestor 33c978ece98077527951e676a03556c48ce49cad HEAD || { echo "STOP: 33c978ec is not an ancestor of live HEAD"; exit 92; }
echo "ASSERT ok: 33c978ec --is-ancestor HEAD"

# (1) the gate, bare, re-read immediately before the restart
"$REPO/.venv/bin/python" "$REPO/tools/quiet_gate.py" --window-seconds 900 > "$OUT" 2>&1
GRC=$?
echo "GATE exit=$GRC  verdict-file=$OUT"
grep -E '^CLAUSE [0-9]  (OPEN|SHUT)' "$OUT"
NOPEN=$(grep -c -E '^CLAUSE [0-9]  OPEN' "$OUT" || true)
NSHUT=$(grep -c -E '^CLAUSE [0-9]  SHUT' "$OUT" || true)
echo "clause census: OPEN=$NOPEN SHUT=$NSHUT (of 5)"
if [ $((NOPEN + NSHUT)) -ne 5 ]; then echo "STOP: $((NOPEN+NSHUT)) clause lines, expected 5"; exit 93; fi

if [ "$GRC" -eq 0 ]; then
  if [ "$NSHUT" -ne 0 ]; then echo "STOP: exit 0 with $NSHUT shut clauses"; exit 94; fi
  echo "GATE OPEN -- no exception needed"
else
  if [ "$GRC" -ne 1 ]; then echo "STOP: gate exit $GRC is not 0 (OPEN) or 1 (SHUT)"; exit 95; fi
  if [ "$NSHUT" -ne 1 ]; then echo "STOP: $NSHUT shut clauses; no ruling covers more than CLAUSE 2 alone"; exit 96; fi
  SHUTNO=$(grep -E '^CLAUSE [0-9]  SHUT' "$OUT" | sed -E 's/^CLAUSE ([0-9]).*/\1/')
  echo "the one SHUT clause is CLAUSE $SHUTNO"
  if [ "$SHUTNO" != "2" ]; then echo "STOP: CLAUSE $SHUTNO is shut, not CLAUSE 2 -- no ruling covers that"; exit 97; fi
  GOT_BREAK=$(grep -F 'breakdown (class names and counts' "$OUT" | sed -E 's/^.*never the text\): //')
  echo "breakdown read : $GOT_BREAK"
  echo "breakdown ruled: $EXPECT_BREAKDOWN"
  if [ "$GOT_BREAK" != "$EXPECT_BREAKDOWN" ]; then echo "STOP: breakdown differs from the ruled one"; exit 98; fi
  GOT_IDS=$(sqlite3 "$DB" "SELECT id || '|' || run_id FROM runs WHERE state='ERROR' AND ts >= '2026-10-26T04:57:55.290Z' AND error NOT LIKE '%AmbientHeld%' ORDER BY id;")
  echo "engine-side ERROR rows since the bound, read in this call:"; echo "$GOT_IDS"
  if [ "$GOT_IDS" != "$EXPECT_IDS" ]; then echo "STOP: the engine-side ERROR set is not the ruled pair"; exit 99; fi
  echo "ASSERT ok: the ruled pair EXACTLY -- 16872 r0b1f05db9d85, 16874 re6c3d352e49c, both inside 280's Tier A outage [2026-10-26T03:34:24, 2026-10-26T05:06:56] (gates280.log), 63 s before its serve line 2026-10-26T05:06:56.590Z"
  echo "RULED EXCEPTION on CLAUSE 2 ONLY, crossed deliberately and recorded."
fi

# (2) the restart -- ONE unit (no perception/ path in the span)
PRE_CHILD=$(pgrep -P "$(systemctl --user show -p MainPID --value brain.service)" | head -1)
echo "child before the restart: $PRE_CHILD"
if [ "$DRY" = "1" ]; then
  echo "DRY_RUN: argv would be: systemctl --user restart brain.service"
  echo "---- chain end (dry) $(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
  exit 0
fi
echo "RESTART issued at $(date -u +%Y-%m-%dT%H:%M:%S.%3NZ): systemctl --user restart brain.service"
systemctl --user restart brain.service
RRC=$?
echo "RESTART returned $RRC at $(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
[ "$RRC" -eq 0 ] || { echo "STOP: restart exit $RRC"; exit "$RRC"; }
echo "---- chain end $(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)"
