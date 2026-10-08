#!/usr/bin/env bash
# Point gx10-1's brain at this box's speech engines, or at gx10-2's.
#
# Task 19 Part A.4. The switch is three URLs in ~/.config/hexapod/brain.env and
# one brain restart; what makes it a script rather than a sentence is the rest
# of it -- which local units have to be stopped or started, in which order, and
# the proof afterwards that the brain and the four engines it is now using all
# answer.
#
#   deploy/speech-arm.sh remote --dry-run   print every step, change nothing
#   deploy/speech-arm.sh local              this box's engines, loopback
#   deploy/speech-arm.sh remote             gx10-2's engines at the default host
#   deploy/speech-arm.sh remote --host 10.0.0.45        a named address
#   SPEECH_HOST=10.0.0.45 deploy/speech-arm.sh remote   the same, from the env
#   make speech-remote DRY=1                the same, through the Makefile
#   make speech-remote SPEECH_HOST=10.0.0.45               ... and to a named one
#
# The remote host comes from --host, else $SPEECH_HOST, else $SPEECH_REMOTE_HOST
# (the older name, still honoured), else 10.0.0.45. There is now only ONE link
# to gx10-2 and it is the LAN; the brain's readiness barriers read the three
# keys written below, so they follow the URLs and nothing else has to change.
#
# Exit status: 0 the arm is up and the brain answers; 1 a step failed;
# 2 bad usage or an unreadable env file.
#
# ============== THE FABRIC, AND WHY IT IS NOT HERE ANY MORE ======
# HISTORY, 2026-10-07/08 (task 147): Ryan unplugged the 200G fabric cable --
# "the boxes are back up and running, with the fabric cable removed. Both are
# connected to a small ethernet switch, with the robot and internet also on the
# switch" -- for about 60 W of ambient draw across the two boxes. The /30
# point-to-point link was gx10-1 `192.168.200.1` and gx10-2 `192.168.200.2`, and
# until that day this script offered it as a second arm:
#
#     deploy/speech-arm.sh remote --host 192.168.200.2     # the 200G fabric
#     make speech-remote SPEECH_HOST=192.168.200.2         # the same
#
# Every `192.168.200.x` address is now unreachable: `ip -brief addr` on gx10-1
# holds only enP7s7 192.168.88.1/24 (the Pi head link) and wlP9s9 10.0.0.44/24
# (the LAN). The fabric ADAPTERS are deliberately left alone in software --
# RYAN-DECISIONS 47, his call -- so this is a routing fact, not a device change,
# and the way back is a cable and these two lines.
#   THE LAN DEFAULT ALSO MOVED, and it is the half that would have bitten:
# 10.0.0.46 was gx10-2's address when task 17 Part C.3 wrote
# `bench/17/speech-box.env`, and on 2026-10-08 the speech engines answer at
# 10.0.0.45 (STT ws://10.0.0.45:18801/v1/realtime, TTS http://10.0.0.45:8013,
# Tier B http://10.0.0.45:8004; verified from gx10-1 at 03:46:09Z, /health 200,
# 200 and 401 -- a 401 being up AND authenticated). So a bare `make
# speech-remote` would have written a stale address into brain.env and the
# barrier would have waited 600 s on nothing. Brief 147 called 10.0.0.46 "a LAN
# mode" without re-reading it; it was a DHCP lease that moved. Task 148 pins
# each device's address statically, which is what stops this recurring.
# =================================================================
#
# ==================== WHAT IT EDITS ==============================
# Exactly three keys, by anchor, appended if they are absent, in
# $BRAIN_ENV_FILE (default ~/.config/hexapod/brain.env):
#
#     BRAIN_VOICE_STT_URL   ws://HOST:18801/v1/realtime
#     BRAIN_VOICE_TTS_URL   http://HOST:8013
#     BRAIN_TIER_B_URL      http://HOST:8004
#
# with HOST 127.0.0.1 for `local`, and for `remote` the address resolved above
# -- 10.0.0.45 by default (the speech box's LAN address, read 2026-10-08; see
# THE FABRIC above for the 10.0.0.46 and 192.168.200.2 this line used to
# carry). Each of the three is printed as it is written, so the operator sees
# the host; no other line of the file is ever printed.
#
# WHY THE DEFAULT IS STILL A LITERAL HERE AND NOT READ FROM brain.env, as
# `tools/quiet_gate.py`'s clause 4 now reads it (task 147 Part B.2): this
# script is the WRITER of those three keys. Reading the address out of the file
# it exists to set would be circular -- it would only ever re-write the address
# already there, and `local` could never switch back. The operator's levers are
# `--host`, `$SPEECH_HOST` and `$SPEECH_REMOTE_HOST`, all three above the
# default; the default is only what a bare `remote` means, and it is dated.
# BRAIN_TIER_A_URL IS NEVER TOUCHED: Tier A stays on this box in both arms, and
# task 19 changes no fraction and no model. No other line of that file is read,
# written or printed -- it is mode 600 and holds BRAIN_TOKEN.
#
# The brain's unit reads the same three keys through deploy/wait-engine.sh
# (task 19 Part A.1), so the readiness barriers follow the edit and a restart on
# the remote arm does not wait 600 s on a stopped local engine.
# =================================================================
#
# ================== WHAT IT STARTS AND STOPS =====================
# remote: stops stt-nemo-speech, tts-qwen3-vc, tier-b-vllm -- reverse chain
#         order (deploy/models.md: tier-a -> tier-b -> tts -> stt -> brain,
#         "stop order is the reverse") -- so this box's GPU holds Tier A alone.
#         The brain STAYS UP while they go: brain.service has After= on them and
#         no Requires=, BindsTo= or PartOf=, so nothing propagates to it. The
#         one propagation in the chain runs the other way: tts-qwen3-vc.service
#         has Requires=tier-b-vllm.service, so Tier B's stop takes the TTS
#         container with it, which is why Tier B is stopped last and its stop is
#         not surprised by an already-inactive TTS unit.
# local:  starts tier-b-vllm, then tts-qwen3-vc, then stt-nemo-speech, EACH
#         GATED ON THE PREVIOUS ONE'S /health before the next `start` is issued.
#         Sequential engine start is a requirement on this box, not a
#         preference (docs/results/05-tts-bakeoff.md: two engines forking their
#         workers at once is the failure it names, and CLAUDE.md carries the
#         inherited rule). The units' own ExecStartPre barriers say the same
#         thing; this waits anyway so that a failure is reported here, against
#         the engine that did not come up, and not 600 s later.
# Both arms then `restart brain` and wait for its /health.
# Tier A is never started or stopped here.
# =================================================================

set -uo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
wait_engine="$here/wait-engine.sh"

arm=""
dry=0
host_override=""

ENV_FILE="${BRAIN_ENV_FILE:-$HOME/.config/hexapod/brain.env}"
# SPEECH_HOST is the name the Makefile passes; SPEECH_REMOTE_HOST predates it
# and still works. --host beats both.
# 10.0.0.45 since 2026-10-08, task 147: the LAN is the only link and the
# speech box's address is .45, not the .46 of task 17 Part C.3 (see THE FABRIC,
# AND WHY IT IS NOT HERE ANY MORE in the header).
REMOTE_HOST="${SPEECH_HOST:-${SPEECH_REMOTE_HOST:-10.0.0.45}}"
LOCAL_HOST="127.0.0.1"
# The barrier for an engine that has to load weights; the brain's own start is
# under a second once the barriers clear (task 09 Part B).
ENGINE_TRIES="${SPEECH_ARM_ENGINE_TRIES:-600}"
BRAIN_TRIES="${SPEECH_ARM_BRAIN_TRIES:-120}"

usage () { sed -n '2,25p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        local|remote) arm="$1"; shift ;;
        --dry-run|-n) dry=1; shift ;;
        --host)       host_override="${2:?--host needs an address}"; shift 2 ;;
        --env-file)   ENV_FILE="${2:?--env-file needs a path}"; shift 2 ;;
        -h|--help)    usage; exit 0 ;;
        *) echo "speech-arm: unknown argument: $1 (try --help)" >&2; exit 2 ;;
    esac
done

if [ -z "$arm" ]; then
    echo "speech-arm: say which arm: local or remote (try --help)" >&2
    exit 2
fi

if [ "$arm" = remote ]; then
    host="${host_override:-$REMOTE_HOST}"
else
    host="${host_override:-$LOCAL_HOST}"
fi

say  () { printf '%s\n' "$*"; }
step () { printf '\n== %s\n' "$*"; }

# Every side effect goes through this, so --dry-run is one branch and not a
# second code path that can drift from the real one.
run () {
    if [ "$dry" -eq 1 ]; then
        printf 'would: %s\n' "$*"
        return 0
    fi
    "$@"
}

if [ ! -f "$ENV_FILE" ]; then
    echo "speech-arm: no env file at $ENV_FILE" >&2
    echo "speech-arm: copy deploy/brain.env.example there and chmod 600 it" >&2
    exit 2
fi

# One key, by anchor. Appended if absent. Nothing else in the file is read out
# loud: `grep -q` is silent and sed edits in place.
set_key () {
    local key="$1" value="$2"
    if grep -q "^[[:space:]]*${key}=" "$ENV_FILE"; then
        say "  $key=$value"
        run sed -i "s|^[[:space:]]*${key}=.*|${key}=${value}|" "$ENV_FILE" || return 1
    else
        say "  $key=$value   (appended; the key was not in the file)"
        if [ "$dry" -eq 1 ]; then
            printf 'would: append %s=%s to %s\n' "$key" "$value" "$ENV_FILE"
        else
            printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE" || return 1
        fi
    fi
}

# The brain's own port, from the same file (BRAIN_PORT, 18792 is the body
# contract's). Read with the same one-key discipline as everything else here.
brain_port () {
    local v
    v=$(sed -n 's/^[[:space:]]*BRAIN_PORT=//p' "$ENV_FILE" | tail -n 1 \
        | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/")
    printf '%s' "${v:-18792}"
}

wait_brain () {
    local url="$1" i=0 body=""
    while [ "$i" -lt "$BRAIN_TRIES" ]; do
        i=$((i + 1))
        if body=$(curl -sf -m 5 "$url" 2>/dev/null); then
            case "$body" in
                *'"status":"ok"'*|*'"status": "ok"'*)
                    say "brain: /health ok after $i probe(s)"; return 0 ;;
                *)
                    # 200 with `status: warming` is the prefix-warm turn (task 10
                    # Part A.3), not a failure; keep waiting for `ok`.
                    [ "$i" -eq 1 ] && say "brain: answering, status not ok yet (warming)" ;;
            esac
        fi
        sleep 1
    done
    echo "speech-arm: the brain did not report status ok at $url in $BRAIN_TRIES s" >&2
    return 1
}

report () {
    local port url body
    port=$(brain_port)
    step "the brain, at the arm it is now on"
    url="http://127.0.0.1:${port}/health"
    if body=$(curl -sf -m 5 "$url" 2>/dev/null); then
        printf '%s\n' "$body"
        printf '%s' "$body" | python3 -c 'import json,sys
d = json.load(sys.stdin)
print("brain: status=%s version=%s prefix_tokens=%s session=%s"
      % (d.get("status"), d.get("version"), d.get("prefix_tokens"), d.get("session_id")))' 2>/dev/null
    else
        say "brain: NO ANSWER at $url"
    fi

    step "the four engines, at the addresses this brain is using"
    for e in tier-a tier-b tts stt; do
        url=$("$wait_engine" "$e" --print-url)
        printf '  %-7s %-38s ' "$e" "$url"
        curl -s -m 5 -o /dev/null -w 'http %{http_code}  %{time_total}s\n' "$url" \
            || printf 'NO ANSWER\n'
    done

    step "this box's memory (free -g, and MemFree, which is what CUDA sees)"
    free -g
    grep -E '^(MemTotal|MemFree|MemAvailable|Cached):' /proc/meminfo
    say ""
    say "(task 07 Part A: CUDA's free figure on GB10 follows MemFree; page cache"
    say " is not counted, so MemAvailable is not the number an engine gets.)"
}

say "speech-arm: arm=$arm host=$host env=$ENV_FILE"
[ "$dry" -eq 1 ] && say "speech-arm: DRY RUN -- nothing below is executed"

step "the three URLs in $ENV_FILE"
set_key BRAIN_VOICE_STT_URL "ws://${host}:18801/v1/realtime" || exit 1
set_key BRAIN_VOICE_TTS_URL "http://${host}:8013"            || exit 1
set_key BRAIN_TIER_B_URL    "http://${host}:8004"            || exit 1
say "  (BRAIN_TIER_A_URL untouched: Tier A stays on this box)"
# sed -i writes a new file and GNU sed restores the mode, but this file's 600 is
# the reason it lives outside the repository; assert it rather than trust it.
run chmod 600 "$ENV_FILE"

if [ "$arm" = remote ]; then
    step "stop this box's speech engines (reverse chain order)"
    for u in stt-nemo-speech tts-qwen3-vc tier-b-vllm; do
        run systemctl --user stop "$u" || { echo "speech-arm: stopping $u failed" >&2; exit 1; }
        [ "$dry" -eq 1 ] || say "  stopped $u"
    done
    say "  (brain.service is not coupled to these; it stays up)"
else
    step "start this box's speech engines, sequentially, each gated on /health"
    run "$wait_engine" tier-a --once \
        || say "  WARNING: Tier A is not answering; the chain below will wait on it"
    for pair in "tier-b-vllm tier-b" "tts-qwen3-vc tts" "stt-nemo-speech stt"; do
        set -- $pair
        run systemctl --user start "$1" || { echo "speech-arm: starting $1 failed" >&2; exit 1; }
        [ "$dry" -eq 1 ] || say "  started $1, waiting for its /health"
        run "$wait_engine" "$2" --tries "$ENGINE_TRIES" \
            || { echo "speech-arm: $1 did not become healthy" >&2; exit 1; }
    done
fi

step "restart the brain"
run systemctl --user restart brain.service || { echo "speech-arm: restarting the brain failed" >&2; exit 1; }

if [ "$dry" -eq 1 ]; then
    printf 'would: wait for http://127.0.0.1:%s/health to report status ok\n' "$(brain_port)"
    printf 'would: print the brain /health, the four engines /health and free -g\n'
    say ""
    say "speech-arm: dry run only. Nothing was edited, stopped, started or restarted."
    say "speech-arm: the three URLs above would name host $host."
    exit 0
fi

wait_brain "http://127.0.0.1:$(brain_port)/health" || exit 1
report
say ""
say "speech-arm: the $arm arm is up, on host $host."
