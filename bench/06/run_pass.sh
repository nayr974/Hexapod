#!/usr/bin/env bash
# One full (or --limit N) pass of the task 05 TTS harness over the text
# manifest, with the 1 Hz sampler alongside and the Part A instruments
# afterwards.
#
# Usage: bash bench/06/run_pass.sh <engine> <outdir> [extra tts_feed args...]
#   e.g. bash bench/06/run_pass.sh kokoro bench/05/runs/kokoro-smoke --limit 5
#        bash bench/06/run_pass.sh kokoro bench/05/runs/kokoro-full
#        bash bench/06/run_pass.sh mock  bench/05/runs/dryrun --dry-run --limit 5
#
# <engine> is an adapter name under bench/05/adapters/ (or an alias from
# adapters/__init__.py). Everything after <outdir> is passed to tts_feed.py
# unchanged, so --limit N, --gap, --adapter-opt k=v, --note all work.
#
# The listening set goes to bench/05/listen/<engine>/NN-<slug>.wav unless
# LISTEN_DIR says otherwise, so the file names are identical across engines
# and Ryan can compare them item by item.
#
# Environment:
#   MANIFEST    text manifest        (default bench/05/text/manifest.tsv)
#   LISTEN_DIR  listening folder     (default bench/05/listen/<engine>)
#   REF         reference voice WAV for fidelity.py (default: the newest
#               bench/05/ref/ref-*.wav Part A wrote, else bench/05/ref)
#   FLOOR       a different speaker's WAV, scored as fidelity's floor
#               (default: bench/05/ref/other-*.wav if there is one)
#   PY          python for the harness (default python3; stdlib only, so the
#               system python is fine unless the engine client needs a venv —
#               then set PY=/home/ryan/venvs/<engine>/bin/python)
#   TOOL_PY     python for fidelity.py / intelligibility.py (default python3)
#   SAMPLE_S    sampler duration cap (default 3600; it is killed when the
#               pass ends, so this is only an upper bound)
#   NO_GPU      1 to skip the sampler (no nvidia-smi on the box)
#   SKIP_TOOLS  1 to skip fidelity and intelligibility entirely
#   FIDELITY_CMD / INTEL_CMD  override the whole invocation; the
#               placeholders {listen} {manifest} {ref} {csv} are substituted
#
# What it does, in order: free -h before -> start bench/05/gpu_sample.sh at
# 1 Hz -> tts_feed.py -> stop the sampler -> free -h after -> fidelity.py
# and intelligibility.py if Part A has written them -> pass-summary.txt. It
# never touches Tier A or Tier B.
set -u

# Task 06 note: this is bench/05/run_pass.sh with four lines changed --
# B6 added, LISTEN_DIR defaults under bench/06/listen/, tts_feed.py comes
# from bench/06/, and the usage header renamed. The manifest, gpu_sample.sh,
# fidelity.py and intelligibility.py are still bench/05's, unmodified.
# PYTHONDONTWRITEBYTECODE keeps a __pycache__ out of bench/05/adapters/,
# which bench/06/adapters/__init__.py adds to its own package __path__.
export PYTHONDONTWRITEBYTECODE=1

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
B5="$REPO/bench/05"
B6="$REPO/bench/06"

if [ $# -lt 2 ]; then
  sed -n '2,40p' "$0"
  exit 2
fi

ENGINE="$1"; OUT="$2"; shift 2
case "$OUT" in /*) ;; *) OUT="$REPO/$OUT" ;; esac
MANIFEST="${MANIFEST:-$B5/text/manifest.tsv}"
LISTEN_DIR="${LISTEN_DIR:-$B6/listen/$ENGINE}"
REF="${REF:-$(ls -1 "$B5"/ref/ref-*.wav 2>/dev/null | head -1)}"
REF="${REF:-$B5/ref}"
FLOOR="${FLOOR:-$(ls -1 "$B5"/ref/other-*.wav 2>/dev/null | head -1)}"
PY="${PY:-python3}"
TOOL_PY="${TOOL_PY:-python3}"
SAMPLE_S="${SAMPLE_S:-3600}"
NO_GPU="${NO_GPU:-0}"
SKIP_TOOLS="${SKIP_TOOLS:-0}"

mkdir -p "$OUT" "$LISTEN_DIR"
SUM="$OUT/pass-summary.txt"
say() { echo "[$(date -Is)] $*"; }

if [ ! -f "$MANIFEST" ]; then
  say "ABORT: no manifest at $MANIFEST (set MANIFEST=...)"
  exit 2
fi
N_ITEMS=$(( $(wc -l < "$MANIFEST") - 1 ))
say "manifest $MANIFEST: $N_ITEMS items; listening set -> $LISTEN_DIR"

{ echo "=== date -Is ==="; date -Is; echo "=== free -h ==="; free -h;
  echo "=== nvidia-smi ==="; nvidia-smi 2>&1 | head -20; } \
  > "$OUT/free-before.txt" 2>&1
say "free -h before -> $OUT/free-before.txt"

GPID=""
if [ "$NO_GPU" != "1" ]; then
  say "starting gpu_sample.sh ${SAMPLE_S}s -> $OUT/gpu.csv"
  nohup bash "$B5/gpu_sample.sh" "$SAMPLE_S" "$OUT/gpu.csv" \
      > "$OUT/gpu_sample.log" 2>&1 &
  GPID=$!
  sleep 1
fi

START_ISO=$(date -Is)
say "tts_feed: engine=$ENGINE args: $*"
"$PY" "$B6/tts_feed.py" --engine "$ENGINE" --manifest "$MANIFEST" \
    --out "$OUT" --listen-dir "$LISTEN_DIR" "$@" \
    > "$OUT/tts_feed.log" 2>&1
RC=$?
END_ISO=$(date -Is)
say "tts_feed exited rc=$RC (log $OUT/tts_feed.log)"

if [ -n "$GPID" ]; then
  kill "$GPID" 2>/dev/null
  wait "$GPID" 2>/dev/null
  say "sampler stopped, $(( $(wc -l < "$OUT/gpu.csv") - 1 )) samples"
fi

{ echo "=== date -Is ==="; date -Is; echo "=== free -h ==="; free -h;
  echo "=== nvidia-smi ==="; nvidia-smi 2>&1 | head -20; } \
  > "$OUT/free-after.txt" 2>&1
say "free -h after -> $OUT/free-after.txt"

# ------------------------------------------------- the Part A instruments
# `bench/05/fidelity.py` (speaker-embedding cosine similarity against the
# reference voice) and `bench/05/intelligibility.py` (every item back
# through the task 04 NeMo-Speech.cpp adapter, scored by bench/04/wer.py)
# are Part A's. This driver does not assume they exist and does not assume
# their flags: if the file is missing it says so and carries on, and if it
# is there it reads `--help` once and uses whichever of the advertised flag
# names it finds — as written they are `--ref/--items/--out/--floor` and
# `--items/--manifest/--out`. FIDELITY_CMD / INTEL_CMD override the whole
# invocation with {listen} {manifest} {ref} {csv} placeholders.
pick() {  # pick <help text> <flag> [flag...]  -> the first flag advertised
  local help="$1"; shift
  local f
  for f in "$@"; do
    case "$help" in *"$f"*) printf '%s' "$f"; return 0 ;; esac
  done
  printf ''
}

run_tool() {  # run_tool <script> <label> <csv> <override cmd> [k=v flags...]
  local script="$1" label="$2" csv="$3" override="$4"; shift 4
  if [ ! -f "$script" ]; then
    echo "($label: $script does not exist yet — Part A has not written it."
    echo " Skipped, not failed. Rerun this pass's instrument column with:"
    echo "   $TOOL_PY $script --items $LISTEN_DIR --manifest $MANIFEST ...)"
    return 3
  fi
  if [ -n "$override" ]; then
    local cmd="${override//\{listen\}/$LISTEN_DIR}"
    cmd="${cmd//\{manifest\}/$MANIFEST}"; cmd="${cmd//\{ref\}/$REF}"
    cmd="${cmd//\{csv\}/$csv}"
    echo "\$ $cmd"; eval "$cmd" 2>&1; return $?
  fi
  local help; help=$("$TOOL_PY" "$script" --help 2>&1)
  local -a argv=("$TOOL_PY" "$script")
  local kv k v flag
  for kv in "$@"; do
    k="${kv%%=*}"; v="${kv#*=}"
    flag=$(pick "$help" ${k//,/ })
    if [ -n "$flag" ]; then argv+=("$flag" "$v"); fi
  done
  echo "\$ ${argv[*]}"
  "${argv[@]}" 2>&1
  return $?
}

RC_FID=3; RC_INT=3
if [ "$SKIP_TOOLS" != "1" ]; then
  say "fidelity.py on $LISTEN_DIR"
  FID_ARGS=("--ref,--reference=$REF"
            "--items,--listen,--dir,--wav-dir=$LISTEN_DIR"
            "--out,--csv=$OUT/fidelity.csv")
  [ -n "$FLOOR" ] && [ -f "$FLOOR" ] && FID_ARGS+=("--floor=$FLOOR")
  run_tool "$B5/fidelity.py" "fidelity" "$OUT/fidelity.csv" \
      "${FIDELITY_CMD:-}" "${FID_ARGS[@]}" \
      > "$OUT/fidelity.txt" 2>&1
  RC_FID=$?
  say "fidelity rc=$RC_FID -> $OUT/fidelity.txt"

  say "intelligibility.py on $LISTEN_DIR"
  run_tool "$B5/intelligibility.py" "intelligibility" \
      "$OUT/intelligibility" "${INTEL_CMD:-}" \
      "--items,--listen,--dir,--wav-dir=$LISTEN_DIR" \
      "--manifest,--ref=$MANIFEST" \
      "--out,--csv=$OUT/intelligibility" \
      > "$OUT/intelligibility.txt" 2>&1
  RC_INT=$?
  say "intelligibility rc=$RC_INT -> $OUT/intelligibility.txt"
else
  echo "(SKIP_TOOLS=1)" > "$OUT/fidelity.txt"
  cp "$OUT/fidelity.txt" "$OUT/intelligibility.txt"
fi

# ---------------------------------------------------------------- summary
{
  echo "# task 05 pass summary: engine=$ENGINE"
  echo "generated:   $(date -Is)   host $(hostname)"
  echo "outdir:      $OUT"
  echo "command:     bash bench/06/run_pass.sh $ENGINE $OUT $*"
  echo "manifest:    $MANIFEST ($N_ITEMS items)"
  echo "listen dir:  $LISTEN_DIR"
  echo "started:     $START_ISO"
  echo "ended:       $END_ISO"
  echo "tts_feed:    rc=$RC"
  echo
  echo "== metrics (bench/05/tts_feed.py summary.txt) =="
  if [ -s "$OUT/summary.txt" ]; then cat "$OUT/summary.txt";
  else echo "(no summary.txt; see $OUT/tts_feed.log)"; fi
  echo
  echo "== listening set =="
  N_WAV=$(find "$LISTEN_DIR" -maxdepth 1 -name '*.wav' 2>/dev/null | wc -l)
  echo "$N_WAV wav in $LISTEN_DIR"
  find "$LISTEN_DIR" -maxdepth 1 -name '*.wav' -printf '%f\t%s\n' 2>/dev/null \
      | sort | head -50
  echo
  echo "== free -h, before and after =="
  echo "-- before --"; sed -n '/=== free -h ===/,/=== nvidia-smi ===/p' \
      "$OUT/free-before.txt" | grep -E '^(Mem|Swap|  *total)' || true
  echo "-- after --";  sed -n '/=== free -h ===/,/=== nvidia-smi ===/p' \
      "$OUT/free-after.txt"  | grep -E '^(Mem|Swap|  *total)' || true
  echo
  echo "== gpu.csv (1 Hz sampler) =="
  if [ -s "$OUT/gpu.csv" ]; then
    "$PY" - "$OUT/gpu.csv" <<'PYEOF'
import csv, math, sys
rows = list(csv.DictReader(open(sys.argv[1])))
def num(col):
    out = []
    for r in rows:
        try: out.append(float(r[col]))
        except (TypeError, ValueError): pass
    return out
def pct(v, q):
    s = sorted(v)
    if not s: return None
    if len(s) == 1: return s[0]
    k = (len(s) - 1) * q; f, c = math.floor(k), math.ceil(k)
    return s[int(k)] if f == c else s[f]*(c-k) + s[c]*(k-f)
p = num("gpu_power_w"); u = num("gpu_util_pct"); ma = num("mem_available_kb")
print("samples           %d" % len(rows))
if p: print("gpu power W       mean %.1f  p90 %.1f  max %.1f"
            % (sum(p)/len(p), pct(p, 0.90), max(p)))
if u: print("gpu util %%        mean %.1f  p90 %.1f  max %.1f"
            % (sum(u)/len(u), pct(u, 0.90), max(u)))
if ma: print("MemAvailable GiB  start %.1f  min %.1f  end %.1f"
             % (ma[0]/1048576, min(ma)/1048576, ma[-1]/1048576))
PYEOF
  else
    echo "(no gpu.csv; NO_GPU=$NO_GPU)"
  fi
  echo
  echo "== fidelity (rc=$RC_FID; 3 = the script does not exist yet) =="
  cat "$OUT/fidelity.txt"
  echo
  echo "== intelligibility (rc=$RC_INT; 3 = the script does not exist yet) =="
  cat "$OUT/intelligibility.txt"
  echo
  echo "== files =="
  ls -la "$OUT"
} > "$SUM" 2>&1

say "pass-summary -> $SUM"
exit "$RC"
