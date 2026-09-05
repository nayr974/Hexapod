#!/usr/bin/env bash
# Task 06 Part C: the turn, end to end, for one TTS engine.
#
# A copy of bench/05/run_part_d.sh with THREE functional lines changed, plus
# five label/comment strings that say task 06 instead of task 05:
#
#   1. the adapter-resolution sys.path is bench/06 (so `adapters.qwen3_tts_fq2`
#      resolves; bench/06/adapters/__init__.py extends its package __path__
#      with bench/05/adapters, so the task 05 adapters are still read, not
#      duplicated),
#   2. turn.py is run out of bench/06 (a byte-identical copy of
#      bench/05/turn.py -- turn.py puts its OWN directory first on sys.path
#      and imports `tts_feed`, so run from bench/06 it picks up
#      bench/06/tts_feed.py and hence bench/06/adapters),
#   3. PYTHONDONTWRITEBYTECODE=1 is exported so no __pycache__ lands in
#      bench/05/adapters/.
#
# gpu_sample.sh is still bench/05's and loadgen.py still bench/03's, both
# unmodified. The `box()` Tier A PID is already the ${TIER_A_PID:-4086353}
# form task 05 Part D fixed it to, so both tier PIDs land in box-*.txt.
#
#   bash bench/06/run_part_d.sh <engine> <outdir> [extra turn.py args...]
#
# Three arms, back to back, about 15 minutes of box time:
#
#   1. with-load        the task 03 r6 ambient load running, then 10 turns
#                       30 s apart through the engine   -> <outdir>/with-load
#   2. (load off, 60 s idle)
#   3. idle             the same 10 turns with the box quiet -> <outdir>/idle
#   4. no-tts-with-load the same 10 turns with the load back on and NO
#                       synthesis at all      -> <outdir>/no-tts-with-load
#
# Arms 1 and 4 are the clean pair the brief's second sentence needs: the same
# load, the same request, the only difference being whether Tier A's reply was
# also being synthesised. Arms 1 and 3 are what the load costs the turn.
#
# `bench/05/gpu_sample.sh` (bench/05's, unmodified) runs at 1 Hz across every arm. Neither vLLM tier is
# touched, restarted or reconfigured; the engine's own server must already be
# up before this runs.
#
# THE AMBIENT LOAD, AND WHAT IT ALSO SENDS
# ----------------------------------------
# `bench/03/loadgen.py` has no way to turn its interactive stream off: `--route`
# takes ambient|scene|floor only (`interactive=a` is accepted and ignored,
# `interactive=b` is refused) and the interactive period is a constant, not an
# option (loadgen.py `parse_route_flags`, `stream_plan`). Rather than patch a
# task 03 script that task 03's results depend on, r6 is run AS IS, so the load
# carries its own 30 s interactive fire — priority 0, 150 tokens — on top of
# ambient, scene and floor. Every arm that has the load has that extra fire, so
# the with-load / no-tts-with-load comparison is still like for like; the
# with-load / idle comparison is against a slightly heavier load than "ambient
# only" would have been. Each arm records this in `load-note.txt`.
#
# Environment
# -----------
#   PY            interpreter for turn.py (default python3). Set it to the
#                 engine's venv if its client needs one.
#   PY_LOAD       interpreter for loadgen.py; needs httpx
#                 (default /home/ryan/venvs/vllm/bin/python)
#   TURNS         turns per arm (default 10)
#   PERIOD        seconds between turns (default 30)
#   IDLE          seconds of quiet between arm 1 and arm 3 (default 60)
#   SETTLE        seconds of load before the turns start (default 30)
#   SLACK         seconds of load after the last turn is due (default 90)
#   ENGINE_URL    override the engine server URL the port check probes
#   ADAPTER_OPT   space-separated K=V pairs passed as --adapter-opt each
#   NO_GPU=1      skip the 1 Hz sampler
#   SKIP_LOAD=1   run every arm with no ambient load (a dry check of the
#                 script; the SUMMARY says so)
#   ARMS          space-separated subset of `with-load idle no-tts-with-load`
#                 to run, in that order (default: all three). Added
#                 2026-09-05 for the Part C chunk_size addendum, which reruns
#                 ONLY the with-load arm and reuses Part C's no-TTS numbers.
#                 The SUMMARY.md writer already tolerates a missing arm (its
#                 load() returns None and the cells print as `-`).
set -u

# keeps a __pycache__ out of bench/05/adapters/, which
# bench/06/adapters/__init__.py adds to its own package __path__
export PYTHONDONTWRITEBYTECODE=1

REPO=/home/ryan/Repos/Hexapod
cd "$REPO" || exit 1

E="${1:?usage: run_part_d.sh <engine> <outdir> [extra turn.py args...]}"
OUT="${2:?usage: run_part_d.sh <engine> <outdir> [extra turn.py args...]}"
shift 2
EXTRA=( "$@" )

PY="${PY:-python3}"
PY_LOAD="${PY_LOAD:-/home/ryan/venvs/vllm/bin/python}"
TURNS="${TURNS:-10}"
PERIOD="${PERIOD:-30}"
IDLE="${IDLE:-60}"
SETTLE="${SETTLE:-30}"
SLACK="${SLACK:-90}"
NO_GPU="${NO_GPU:-0}"
SKIP_LOAD="${SKIP_LOAD:-0}"
ARMS="${ARMS:-with-load idle no-tts-with-load}"
want_arm() { case " $ARMS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

OUT=$(readlink -f "$OUT")
mkdir -p "$OUT" || exit 1

# awk, not $(( )), so a fractional --period does not turn into a shell error
LOAD_DUR=$(awk -v s="$SETTLE" -v t="$TURNS" -v p="$PERIOD" -v k="$SLACK" \
    'BEGIN{printf "%d", int(s + t*p + k + 0.999)}')
SAMPLE_S=$(( LOAD_DUR + 60 ))

AOPTS=()
for kv in ${ADAPTER_OPT:-}; do AOPTS+=( --adapter-opt "$kv" ); done

LOADARGS=( "$PY_LOAD" bench/03/loadgen.py --model tier-a
  --route ambient=a --route scene=a --route floor=b
  --interactive-tail-tokens 500 --align-prefix 1600 --priority-mode send
  --duration "$LOAD_DUR" --floor-deadline 30
  --tier-b-base-url http://127.0.0.1:8004/v1 --tier-b-model tier-b )

LOAD_NOTE="bench/03/loadgen.py r6 flags, run AS IS: loadgen has no option to
disable its interactive stream (--route takes ambient|scene|floor only;
interactive=a is accepted and ignored, interactive=b is refused; the
interactive period is the constant PERIOD_INTERACTIVE, not a flag). So this
arm's background load is ambient + scene on Tier A, floor on Tier B, AND
loadgen's own 30 s interactive fire (priority 0, 150 tokens) on Tier A, which
is additional load beyond 'ambient only'. Command:
  ${LOADARGS[*]}"

say() { echo "[$(date -Is)] $*"; }
die() { echo "[$(date -Is)] FATAL: $*" >&2; exit 9; }

# ------------------------------------------------------------------ checks

health_ok() {
  local a b
  a=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8000/health)
  b=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:8004/health)
  say "tier health A=$a B=$b"
  [ "$a" = 200 ] && [ "$b" = 200 ]
}

# The engine's URL, as its own adapter module declares it. Importing an
# adapter is cheap by contract (the engine client is imported inside load(),
# never at module import time), so this costs nothing and cannot be out of
# step with what the adapter will actually connect to.
engine_url() {
  REPO="$REPO" "$PY" - "$E" "${AOPTS[@]}" <<'PYEOF' 2>/dev/null
import importlib, os, sys
sys.path.insert(0, os.path.join(os.environ["REPO"], "bench", "06"))
import adapters as pkg
name = sys.argv[1]
try:
    mod = importlib.import_module("adapters.%s" % pkg.ALIASES.get(name, name))
except Exception as e:
    print("ADAPTER-IMPORT-FAILED %s: %s" % (type(e).__name__, e))
    raise SystemExit(3)
url = None
for kv in sys.argv[2:]:
    if kv.startswith("url="):
        url = kv.split("=", 1)[1]
for attr in ("DEFAULT_URL", "URL", "BASE_URL", "DEFAULT_BASE_URL"):
    if url is None:
        url = getattr(mod, attr, None)
print(url or "")
PYEOF
}

check_engine() {
  local url rc host port code
  if [ -n "${ENGINE_URL:-}" ]; then
    url="$ENGINE_URL"
  else
    url=$(engine_url); rc=$?
    case "$url" in
      ADAPTER-IMPORT-FAILED*) die "adapters/$E.py will not import: $url" ;;
    esac
    [ "$rc" = 0 ] || die "could not resolve the engine URL for '$E' (is there an adapters/$E.py?)"
  fi
  if [ -z "$url" ]; then
    say "engine '$E': the adapter declares no server URL, so it runs in "\
"process (no port to check). turn.py will fail loudly if its model does not load."
    echo "engine=$E url=none (in-process adapter)" > "$OUT/engine-check.txt"
    return 0
  fi
  host=$(printf '%s' "$url" | sed -E 's#^[a-z]+://##; s#/.*$##; s#:.*$##')
  port=$(printf '%s' "$url" | sed -E 's#^[a-z]+://##; s#/.*$##; s#^[^:]*:##; t; s#.*#80#')
  say "engine '$E' server: $url (host=$host port=$port)"
  if ! timeout 5 bash -c "exec 3<>/dev/tcp/$host/$port" 2>/dev/null; then
    die "engine '$E': nothing is listening on $host:$port. Start its server
       first; this script never starts, stops or configures an engine."
  fi
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "${url%/}/v1/models")
  [ "$code" = 000 ] && code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "${url%/}/")
  say "engine '$E' HTTP: $code"
  { echo "engine=$E"; echo "url=$url"; echo "host=$host"; echo "port=$port"
    echo "tcp=open"; echo "http_code=$code"; echo "checked=$(date -Is)"
  } > "$OUT/engine-check.txt"
}

box() {  # box <file> <label>
  { echo "=== $2 $(date -Is) ==="
    echo "-- free -h --"; free -h
    echo "-- /health --"
    for p in 8000 8004; do
      echo "  :$p -> $(curl -s -o /dev/null -w '%{http_code}' --max-time 10 http://127.0.0.1:$p/health)"
    done
    echo "-- tier pids --"; ps -p "${TIER_A_PID:-4086353}","${TIER_B_PID:-1176880}" -o pid,etime,cmd --no-headers 2>/dev/null
    echo "-- nvidia-smi compute-apps --"
    nvidia-smi --query-compute-apps=pid,used_memory --format=csv 2>&1
    echo "-- nvidia-smi head --"; nvidia-smi 2>&1 | head -12
  } > "$1" 2>&1
}

# ------------------------------------------------------------------- arms

GPID=""
start_sampler() {  # start_sampler <dir>
  [ "$NO_GPU" = 1 ] && { say "sampler skipped (NO_GPU=1)"; return 0; }
  nohup bash "$REPO/bench/05/gpu_sample.sh" "$SAMPLE_S" "$1/gpu.csv" \
      > "$1/gpu_sample.log" 2>&1 &
  GPID=$!
  say "sampler 1 Hz pid $GPID -> $1/gpu.csv"
  sleep 1
}
stop_sampler() {
  [ -n "$GPID" ] || return 0
  kill "$GPID" 2>/dev/null; wait "$GPID" 2>/dev/null
  GPID=""
}

LPID=""
start_load() {  # start_load <dir>
  if [ "$SKIP_LOAD" = 1 ]; then
    say "load skipped (SKIP_LOAD=1)"
    echo "SKIPPED (SKIP_LOAD=1)" > "$1/load-note.txt"
    return 0
  fi
  mkdir -p "$1/load"
  printf '%s\n' "$LOAD_NOTE" > "$1/load-note.txt"
  nohup "${LOADARGS[@]}" --out "$1/load" > "$1/load/loadgen.log" 2>&1 &
  LPID=$!
  say "r6 load pid $LPID, ${LOAD_DUR}s -> $1/load"
  # --align-prefix runs before the first fire; give it a moment, then check
  # the process is still alive rather than discovering a dead load at the end.
  sleep 10
  kill -0 "$LPID" 2>/dev/null || {
    say "load exited early; last lines:"; tail -20 "$1/load/loadgen.log" >&2
    die "the r6 load would not start"
  }
}
stop_load() {
  [ -n "$LPID" ] || return 0
  kill "$LPID" 2>/dev/null
  sleep 3
  kill -9 "$LPID" 2>/dev/null
  wait "$LPID" 2>/dev/null
  LPID=""
  say "load stopped"
}

cleanup() { stop_load; stop_sampler; }
trap cleanup EXIT INT TERM

turns() {  # turns <dir> <label> [extra args...]
  local d="$1"; shift
  local label="$1"; shift
  mkdir -p "$d"
  say "turns: $label ($TURNS x ${PERIOD}s) -> $d"
  "$PY" "$REPO/bench/06/turn.py" --turns "$TURNS" --period "$PERIOD" \
      --out "$d" --note "$label" "$@" "${EXTRA[@]}" \
      > "$d/turn.log" 2>&1
  local rc=$?
  say "turns: $label rc=$rc"
  [ $rc = 0 ] || { say "turn.py failed; last lines:"; tail -25 "$d/turn.log" >&2; }
  return $rc
}

arm() {  # arm <dir> <label> <with_load 0|1> [extra turn.py args...]
  local d="$1" label="$2" wl="$3"; shift 3
  mkdir -p "$d"
  health_ok || die "a tier is unhealthy before arm $label"
  box "$d/box-before.txt" "box-before $label"
  start_sampler "$d"
  local t0 t1
  t0=$(date -Is)
  if [ "$wl" = 1 ]; then
    start_load "$d"
    if [ "$SKIP_LOAD" != 1 ]; then
      say "settling ${SETTLE}s under load"
      sleep "$SETTLE"
    fi
  fi
  turns "$d" "$label" "$@"
  local rc=$?
  [ "$wl" = 1 ] && stop_load
  stop_sampler
  t1=$(date -Is)
  box "$d/box-after.txt" "box-after $label"
  { echo "engine=$E"; echo "arm=$label"; echo "with_load=$wl"
    echo "turns=$TURNS"; echo "period=$PERIOD"; echo "started=$t0"
    echo "ended=$t1"; echo "turn_rc=$rc"; echo "py=$PY"
  } > "$d/times.txt"
  return $rc
}

# ------------------------------------------------------------------- main

say "=== task 06 Part C, engine=$E -> $OUT ==="
say "PY=$PY  PY_LOAD=$PY_LOAD  turns=$TURNS period=${PERIOD}s "\
"load_duration=${LOAD_DUR}s"
health_ok || die "Tier A or Tier B is not healthy; nothing was run"
check_engine
box "$OUT/box-start.txt" "box-start"
{ echo "engine=$E"; echo "outdir=$OUT"; echo "started=$(date -Is)"
  echo "py=$PY"; echo "py_load=$PY_LOAD"; echo "turns=$TURNS"
  echo "period=$PERIOD"; echo "idle=$IDLE"; echo "settle=$SETTLE"
  echo "arms=$ARMS"
  echo "slack=$SLACK"; echo "load_duration=$LOAD_DUR"
  echo "extra_turn_args=${EXTRA[*]-}"; echo "adapter_opt=${ADAPTER_OPT:-}"
  echo; printf '%s\n' "$LOAD_NOTE"
} > "$OUT/run-meta.txt"

RC=0
say "arms to run: $ARMS"

if want_arm with-load; then
  arm "$OUT/with-load" "with-load" 1 --engine "$E" "${AOPTS[@]}" || RC=1
fi

if want_arm idle; then
  if want_arm with-load; then say "$IDLE s idle"; sleep "$IDLE"; fi
  arm "$OUT/idle" "idle" 0 --engine "$E" "${AOPTS[@]}" || RC=1
fi

if want_arm no-tts-with-load; then
  arm "$OUT/no-tts-with-load" "no-tts-with-load" 1 --no-tts || RC=1
fi

# --------------------------------------------------------------- SUMMARY.md

say "writing $OUT/SUMMARY.md"
REPO="$REPO" E="$E" OUTDIR="$OUT" "$PY" - <<'PYEOF'
import json, os, sys

out = os.environ["OUTDIR"]
engine = os.environ["E"]
ARMS = [("with-load", "with the r6 ambient load"),
        ("idle", "engine and box idle"),
        ("no-tts-with-load", "with the load, NO synthesis (--no-tts)")]


def load(name):
    p = os.path.join(out, name, "summary.json")
    if not os.path.exists(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print("SUMMARY.md: %s unreadable: %s" % (p, e), file=sys.stderr)
        return None


S = {n: load(n) for n, _d in ARMS}


def g(s, key, q="p50"):
    if not s:
        return None
    st = (s.get("metrics") or {}).get(key)
    if not isinstance(st, dict):
        return None
    return st.get(q)


def f(v, nd=3, unit="s"):
    return "-" if v is None else ("%.*f%s" % (nd, v, unit))


ROWS = [("LLM TTFT", "llm_ttft_s", 3, "s"),
        ("end of prompt -> first sentence complete", "first_sentence_s", 3, "s"),
        ("end of prompt -> first audio", "first_audio_s", 3, "s"),
        ("LLM decode tok/s", "decode_tok_s", 2, ""),
        ("LLM decode tok/s (content window)", "decode_tok_s_content", 2, ""),
        ("last token -> last audio (tail)", "tail_latency_s", 3, "s"),
        ("last token", "last_token_s", 3, "s"),
        ("last audio", "last_audio_s", 3, "s"),
        ("audio per turn", "audio_s", 2, "s"),
        ("completion tokens", "completion_tokens", 1, ""),
        ("prompt tokens", "prompt_tokens", 0, ""),
        ("cached tokens", "cached_tokens", 0, ""),
        ("chunk granularity", "granularity_ms", 1, " ms")]

L = []
L.append("# Task 06 Part C — the turn, end to end: `%s`" % engine)
L.append("")
first = next((S[n] for n, _d in ARMS if S[n]), None)
if first:
    ad = first.get("adapter") or {}
    L.append("Engine `%s` (`%s`), streaming=%s, native rate %s Hz, emotion "
             "control %s, version %s. Tier A `%s` at `%s`, `priority: 0`, "
             "thinking off, `max_tokens %s`, task 03 r6 request "
             "(16k stable prefix aligned to 1600, %s-token volatile tail; "
             "%s)."
             % (engine, first.get("adapter_module"), ad.get("streaming"),
                ad.get("native_rate"), ad.get("emotion_control"),
                ad.get("version"), first.get("model"), first.get("chat_url"),
                first.get("max_tokens"), first.get("tail_tokens"),
                (first.get("align") or {}).get("note")))
    L.append("")
L.append("Reproduce: `bash bench/06/run_part_d.sh %s <outdir>`" % engine)
L.append("")

L.append("## The three arms")
L.append("")
hdr = "| metric (p50 / p95) | " + " | ".join(d for _n, d in ARMS) + " |"
L.append(hdr)
L.append("|---|" + "---|" * len(ARMS))
for label, key, nd, unit in ROWS:
    cells = []
    for n, _d in ARMS:
        p50, p95 = g(S[n], key, "p50"), g(S[n], key, "p95")
        cells.append("%s / %s" % (f(p50, nd, unit), f(p95, nd, unit)))
    L.append("| %s | %s |" % (label, " | ".join(cells)))
cells = []
for n, _d in ARMS:
    s = S[n]
    c = (s or {}).get("counts") or {}
    cells.append("%s scored, %s error, %s no-done"
                 % (c.get("scored", "-"), c.get("error", "-"),
                    c.get("timed_out", "-")))
L.append("| turns | %s |" % " | ".join(cells))
cells = []
for n, _d in ARMS:
    u = ((S[n] or {}).get("metrics") or {}).get("underruns") or {}
    if not u:
        cells.append("-")
    else:
        cells.append("%s of %s turns, %s events, %.3f s (engine %s / %.3f s)"
                     % (u.get("items"), u.get("items_total"), u.get("events"),
                        u.get("total_gap_s", 0.0), u.get("engine_events"),
                        u.get("engine_gap_s", 0.0)))
L.append("| underruns | %s |" % " | ".join(cells))
L.append("")

L.append("## The two sentences the brief asks for")
L.append("")
wl, idl, nt = S["with-load"], S["idle"], S["no-tts-with-load"]
a = g(wl, "first_audio_s")
b = g(idl, "first_audio_s")
L.append("**End of prompt to first audio.** p50 **%s** with the r6 ambient "
         "load and **%s** with the box idle (p95 %s and %s; %s and %s scored "
         "turns)."
         % (f(a), f(b), f(g(wl, "first_audio_s", "p95")),
            f(g(idl, "first_audio_s", "p95")),
            ((wl or {}).get("counts") or {}).get("scored", "-"),
            ((idl or {}).get("counts") or {}).get("scored", "-")))
L.append("")
t_on, t_off = g(wl, "llm_ttft_s"), g(nt, "llm_ttft_s")
d_on, d_off = g(wl, "decode_tok_s"), g(nt, "decode_tok_s")


def delta(on, off, nd=3, unit="s"):
    if on is None or off is None:
        return "-"
    d = on - off
    pctd = (100.0 * d / off) if off else 0.0
    return "%+.*f%s (%+.1f %%)" % (nd, d, unit, pctd)


L.append("**What synthesis costs Tier A.** Under the same load, TTFT p50 is "
         "**%s** with synthesis and **%s** without — %s — and decode is "
         "**%s tok/s** with and **%s tok/s** without — %s."
         % (f(t_on), f(t_off), delta(t_on, t_off),
            f(d_on, 2, ""), f(d_off, 2, ""), delta(d_on, d_off, 2, "")))
L.append("")
L.append("## Inputs")
L.append("")
for n, d in ARMS:
    s = S[n]
    L.append("### `%s` — %s" % (n, d))
    L.append("")
    if not s:
        L.append("No `summary.json`; see `%s/turn.log`." % n)
        L.append("")
        continue
    txt = os.path.join(out, n, "summary.txt")
    L.append("```")
    L.append(open(txt, encoding="utf-8").read().rstrip()
             if os.path.exists(txt) else "(no summary.txt)")
    L.append("```")
    L.append("")
note = os.path.join(out, "with-load", "load-note.txt")
if os.path.exists(note):
    L.append("### The ambient load")
    L.append("")
    L.append("```")
    L.append(open(note, encoding="utf-8").read().rstrip())
    L.append("```")
    L.append("")
    L.append("The `with-load` and `no-tts-with-load` arms carry the identical "
             "load, so the synthesis-cost sentence is a like-for-like pair. "
             "The `idle` arm has no load at all.")
    L.append("")

with open(os.path.join(out, "SUMMARY.md"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(L) + "\n")
print(os.path.join(out, "SUMMARY.md"))
PYEOF

say "=== Part C for $E complete (rc=$RC) -> $OUT/SUMMARY.md ==="
exit "$RC"
