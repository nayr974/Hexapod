#!/bin/bash
# 395 STAGE (ii) UNCONDITIONAL TIER A RESTORE on gx10-1: the way back, as a guard.
#
# Owned by a transient --user timer (hexapod-tier-a-restore-395b) ARMED BEFORE
# the baseline is stopped, so it outlives the session; disarmed only after the
# successor serves, the brain is published on it and the first warm reads at the
# floor. Fired by hand it is the way back line. Form of stage (i)'s restore.sh.
#
# GENERIC SINCE 399: the two containers come from the window's PLAN
# (`RESTORE_PLAN=<plan.json>`, `live_plan.py make_successor_plan`): its
# `candidate_name` is stopped and its `source_name` started, by
# `tools/engine_restore.sh`, which REFUSES (exit 2, nothing written) when the
# plan is missing, the two names are the same, or either container is absent.
# Until 399 this file named both as literals.
#
# What it does, in order, and nothing else:
#   1. stops the successor's policy actor through ITS unit;
#   2-4. `tools/engine_restore.sh --plan "$RESTORE_PLAN"`: the candidate stopped
#      BY EXACT NAME (restart `no` first) -- never rm, never rename -- the source
#      started and waited for on the port in ITS argv, its memwatch relaunched;
#   5. if the window moved the brain's pins, the marker `.pins-moved` in the
#      record holds the way-back values, one KEY=VALUE per line; they are written
#      back with tools/brain_env_set.py ONLY if its BRAIN_ENGINE_CONTAINER is the
#      container just started (else exit 7, pins untouched), and if the brain was
#      restarted onto them (marker .brain-restarted) the revert is published
#      with ONE tools/restart_ordered.py.
# Idempotent: with the source already serving it changes nothing but the pins.
set -uo pipefail
REPO="${RESTORE_REPO:-/home/ryan/Repos/Hexapod}"
REC="${RESTORE_REC:?RESTORE_REC=<the window record dir>}"
log() { echo "$(date -u +%FT%T.%3NZ) restore-395b: $*"; }
[ -n "${RESTORE_PLAN:-}" ] || { log "REFUSED (exit 2): RESTORE_PLAN=<the window's plan.json> is not set; the containers come from the plan, never from this file. NOTHING HAS BEEN STOPPED OR STARTED."; exit 2; }
START=$(python3 -c 'import json,sys; print((json.load(open(sys.argv[1])).get("source_name") or "").lstrip("/"))' "$RESTORE_PLAN" 2>/dev/null) || START=""
T0=$(date +%s)
log "fired (pid $$), plan $RESTORE_PLAN"
#: The two-name refusals are engine_restore.sh's own (`--check-only` runs them
#: and writes nothing), asked BEFORE this script stops anything, so a refused
#: plan leaves even the policy actor running.
bash "$REPO/tools/engine_restore.sh" --plan "$RESTORE_PLAN" --check-only; _ck=$?
[ "$_ck" = 0 ] || exit "$_ck"
u=hexapod-successor-policy
if [ "$(systemctl --user show "$u" -p ActiveState --value 2>/dev/null)" = active ]; then
  systemctl --user stop "$u"; log "unit $u stopped rc=$?"
fi
bash "$REPO/tools/engine_restore.sh" --plan "$RESTORE_PLAN"; _rc=$?
[ "$_rc" = 0 ] || [ "$_rc" = 6 ] || exit "$_rc"
if [ -e "$REC/.pins-moved" ]; then
  _pin_to=$(sed -n 's/^BRAIN_ENGINE_CONTAINER=//p' "$REC/.pins-moved" | tail -n 1)
  if [ "$_pin_to" != "$START" ]; then
    log "  pins NOT written back: .pins-moved names BRAIN_ENGINE_CONTAINER='${_pin_to}', not $START (exit 7)"
    exit 7
  fi
  while IFS= read -r kv; do
    case "$kv" in ''|'#'*) continue ;; esac
    /usr/bin/python3 "$REPO/tools/brain_env_set.py" "${kv%%=*}" "${kv#*=}"
    log "  pin ${kv%%=*} -> ${kv#*=} rc=$?"
  done < "$REC/.pins-moved"
  rm -f "$REC/.pins-moved"
  #: The persistent memwatch watches the PIN, which now names $START.
  if [ "$_rc" = 6 ]; then
    systemctl --user restart hexapod-memwatch.service; log "  persistent memwatch restarted on the moved pin rc=$?"
    _rc=0
  fi
  if [ -e "$REC/.brain-restarted" ]; then
    /usr/bin/python3 "$REPO/tools/restart_ordered.py"; log "  restart_ordered rc=$?"
    rm -f "$REC/.brain-restarted"
  fi
fi
log "done after $(( $(date +%s) - T0 ))s"
exit "$_rc"
