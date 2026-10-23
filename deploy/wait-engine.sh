#!/usr/bin/env bash
# Wait for one engine's /health, at the address the brain's own env file says.
#
# Task 19 Part A.1. deploy/brain.service's two readiness barriers used to curl
# `http://127.0.0.1:8013/health` and `http://127.0.0.1:18801/health` literally,
# so the unit could not follow ~/.config/hexapod/brain.env when the speech
# engines moved to gx10-2 (bench/17/speech-box.env). This script is what the
# barriers call instead: it resolves the health URL from the SAME env the brain
# reads, and keeps the barrier's shape -- `--max-time 2` per probe, one probe a
# second, 600 tries, a timeout is a refusal to start.
#
#   deploy/wait-engine.sh tier-a|tier-b|tts|stt   wait, then exit 0
#   deploy/wait-engine.sh tts --print-url         print the URL, probe nothing
#   deploy/wait-engine.sh tts --once              one probe, no sleep
#   deploy/wait-engine.sh stt --tries 60          a shorter barrier
#
# Exit status:
#   0  the engine answered /health
#   1  it did not answer within the barrier
#   2  bad usage, or a service URL with no scheme
#
# ================= HOW THE URL IS RESOLVED =======================
# In order, first hit wins:
#
#   1. the explicit health knob   BRAIN_VOICE_TTS_HEALTH_URL
#                                 BRAIN_VOICE_STT_HEALTH_URL
#                                 BRAIN_TIER_A_HEALTH_URL
#                                 BRAIN_TIER_B_HEALTH_URL
#   2. the service URL the brain itself dials, with the health path derived:
#                                 BRAIN_VOICE_TTS_URL   BRAIN_VOICE_STT_URL
#                                 BRAIN_TIER_A_URL      BRAIN_TIER_B_URL
#   3. the code's own default for that service URL (loopback).
#
# Each is taken from the environment if set there, and otherwise from
# $BRAIN_ENV_FILE (default ~/.config/hexapod/brain.env, systemd's
# EnvironmentFile= shape: KEY=value, no shell, no interpolation, last
# assignment wins). Under systemd both are the same thing -- brain.service's
# EnvironmentFile= has already put the file's keys in this process's
# environment -- and the file is read directly so that a hand run, and
# deploy/speech-arm.sh, resolve the same URL as the unit does.
#
# DERIVING the health URL from the service URL is scheme + authority + /health:
#   http://10.0.0.46:8013            -> http://10.0.0.46:8013/health
#   ws://10.0.0.46:18801/v1/realtime -> http://10.0.0.46:18801/health
# ws becomes http and wss becomes https (the STT engine's WebSocket and its
# health endpoint are the same listener; NeMo-Speech.cpp's `serve` answers GET
# /health with {"status":"ok",...}). Any path, query or fragment is dropped.
#
# WHY DERIVE INSTEAD OF ASKING FOR A FOURTH KNOB. Switching arms has to stay
# the three-line edit that bench/17/speech-box.env is: if the barrier needed
# BRAIN_VOICE_TTS_HEALTH_URL edited in lockstep with BRAIN_VOICE_TTS_URL, a
# copy of those three lines would point the brain at gx10-2 and leave the
# barrier waiting on a loopback engine that is deliberately stopped -- 600 s,
# then a refusal to start. The explicit knobs stay for the engine that ever
# serves health somewhere else than its service URL; nothing needs them today.
# =================================================================

# THE BOUND IS 600 PROBES, NOT 600 SECONDS, AND BOTH LINES NOW PRINT THE CLOCK.
# Task 243's amendment (2026-10-23 21:48Z). This script used to report
# `$((i * interval))` as the time it waited: the sum of its own sleeps, which
# equals wall time only when every probe is instant -- i.e. never in the case
# the refusal exists for. The seven refusals of 2026-10-23 03:52-05:03Z each
# printed "600 s" where systemd's own per-exec stamps give 603.6 s (results
# 243 section 2.7), and a LAN target that drops packets would make each probe
# cost its whole `--max-time` and the same line would still say "600 s" against
# a true ~1806 s. So: `started_epoch` is taken ONCE at entry and every figure
# this script prints is now `now - started_epoch`, with the probe COUNT beside
# it rather than multiplied into it. The two are different quantities and the
# refusal line names both.

set -uo pipefail

# ONE stamp, taken at entry, before any argument is parsed or any file is read:
# every elapsed figure below is a subtraction from this. Epoch seconds, so the
# subtraction is arithmetic and never a `date -d` parse (`date -d "$x +1
# minute"` reads `+1` as a zone, task 112's trap).
started_epoch="$(date -u +%s)"

engine=""
tries=600
interval=1
probe_timeout=2
once=0
print_url=0

usage () { sed -n '2,30p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
    case "$1" in
        tier-a|tier-b|tts|stt) engine="$1"; shift ;;
        --print-url)     print_url=1; shift ;;
        --once)          once=1; shift ;;
        --tries)         tries="${2:?--tries needs a count}"; shift 2 ;;
        --interval)      interval="${2:?--interval needs seconds}"; shift 2 ;;
        --probe-timeout) probe_timeout="${2:?--probe-timeout needs seconds}"; shift 2 ;;
        -h|--help)       usage; exit 0 ;;
        *) echo "wait-engine: unknown argument: $1 (try --help)" >&2; exit 2 ;;
    esac
done

if [ -z "$engine" ]; then
    echo "wait-engine: name one of tier-a, tier-b, tts, stt (try --help)" >&2
    exit 2
fi

ENV_FILE="${BRAIN_ENV_FILE:-$HOME/.config/hexapod/brain.env}"

# One key, from the environment first and the env file second. Never prints the
# file, and never any key but the one asked for: this file is mode 600 and
# holds BRAIN_TOKEN (deploy/brain.service, THE ENVIRONMENT FILE).
env_value () {
    local key="$1" v=""
    v="${!key-}"
    if [ -n "$v" ]; then printf '%s' "$v"; return 0; fi
    [ -r "$ENV_FILE" ] || return 0
    sed -n "s/^[[:space:]]*${key}=//p" "$ENV_FILE" | tail -n 1 \
        | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

# Seconds since entry, from the clock. NOT `i * interval`.
elapsed_s () { printf '%s' "$(( $(date -u +%s) - started_epoch ))"; }

# scheme://authority[/path...] -> scheme://authority/health, ws -> http.
derive_health () {
    local u="$1" scheme rest authority
    case "$u" in
        ws://*)  u="http://${u#ws://}" ;;
        wss://*) u="https://${u#wss://}" ;;
    esac
    case "$u" in
        *://*) ;;
        *) echo "wait-engine: '$1' has no scheme; expected e.g. http://host:port" >&2
           return 2 ;;
    esac
    scheme="${u%%://*}"
    rest="${u#*://}"
    authority="${rest%%/*}"
    authority="${authority%%\?*}"
    authority="${authority%%#*}"
    printf '%s://%s/health' "$scheme" "$authority"
}

# The service URL keys, and the loopback fallbacks THIS SCRIPT carries.
#
# For tts and stt these are still the code's own defaults
# (brain/src/brain/gateway_voice/config.py tts_url, voice stt.DEFAULT_STT_URL).
# For tier-a and tier-b they are NO LONGER: 147 B.2 deleted app.py's
# DEFAULT_TIER_A_URL / DEFAULT_TIER_B_URL, and `Config.from_env` now reads the
# two BRAIN_TIER_*_URL names with no default while `config_from` refuses to
# start without them. The two literals below are kept anyway, because this
# script is a readiness BARRIER and not the brain: it must have something to
# probe when its own env lookup comes up empty, and a barrier that probes the
# wrong port fails closed (the unit does not start) rather than letting a
# misconfigured brain serve. They are this file's fallbacks and must not be
# read as the brain's defaults -- the brain has none.
case "$engine" in
    tier-a) health_key=BRAIN_TIER_A_HEALTH_URL;    url_key=BRAIN_TIER_A_URL
            url_default="http://127.0.0.1:8000" ;;
    tier-b) health_key=BRAIN_TIER_B_HEALTH_URL;    url_key=BRAIN_TIER_B_URL
            url_default="http://127.0.0.1:8004" ;;
    tts)    health_key=BRAIN_VOICE_TTS_HEALTH_URL; url_key=BRAIN_VOICE_TTS_URL
            url_default="http://127.0.0.1:8013" ;;
    stt)    health_key=BRAIN_VOICE_STT_HEALTH_URL; url_key=BRAIN_VOICE_STT_URL
            url_default="ws://127.0.0.1:18801/v1/realtime" ;;
esac

url="$(env_value "$health_key")"
if [ -z "$url" ]; then
    service_url="$(env_value "$url_key")"
    [ -n "$service_url" ] || service_url="$url_default"
    url="$(derive_health "$service_url")" || exit 2
fi

if [ "$print_url" -eq 1 ]; then
    printf '%s\n' "$url"
    exit 0
fi

i=0
while [ "$i" -lt "$tries" ]; do
    i=$((i + 1))
    # EVERY probe carries its own ceiling. `--max-time` bounds the WHOLE
    # operation, name resolution included (curl 8.5.0 here reports AsynchDNS),
    # so no hung endpoint can hold this ExecStartPre open past
    # tries * (probe_timeout + interval). Spelled long so that deleting it is
    # a visible edit; tests/deploy/test_unit_barriers.py asserts it is here.
    if curl -sf --max-time "$probe_timeout" "$url" >/dev/null 2>&1; then
        # One line, so brain.log records WHICH box the barrier cleared against
        # -- the arm the brain came up on is then in the log, not inferred.
        echo "wait-engine: $engine healthy at $url (probe $i, $(elapsed_s) s elapsed)"
        exit 0
    fi
    [ "$once" -eq 1 ] && break
    sleep "$interval"
done

echo "wait-engine: $engine did not answer $url in $(elapsed_s) s elapsed ($i probes at ${interval} s, --max-time ${probe_timeout}); refusing to start (see START ORDER AND THE BARRIER in deploy/brain.service)" >&2
exit 1
