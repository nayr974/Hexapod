#!/usr/bin/env bash
# One full (or --limit N) pass of the task 04 streaming harness over the
# corpus, with the 1 Hz sampler alongside and WER on both sets afterwards.
#
# Usage: bash bench/04/run_pass.sh <engine> <outdir> [extra stream_feed args...]
#   e.g. bash bench/04/run_pass.sh parakeet_cpp bench/04/runs/parakeet-smoke --limit 20
#        bash bench/04/run_pass.sh parakeet_cpp bench/04/runs/parakeet-full
#        bash bench/04/run_pass.sh mock bench/04/runs/dryrun --dry-run --limit 5
#
# <engine> is an adapter name under bench/04/adapters/ (or an alias from
# adapters/__init__.py). Everything after <outdir> is passed to
# stream_feed.py unchanged, so --limit N, --subset under_8s, --gap,
# --adapter-opt k=v all work.
#
# Environment:
#   MANIFEST   corpus manifest      (default bench/04/corpus/manifest.tsv)
#   PY         python for the harness (default python3; stdlib only, so the
#              system python is fine unless the engine client needs a venv —
#              then set PY=/home/ryan/venvs/<engine>/bin/python)
#   WER_PY     python for wer.py    (default $PY)
#   SAMPLE_S   sampler duration cap (default 3600; it is killed when the
#              pass ends, so this is only an upper bound)
#   NO_GPU     1 to skip the sampler (no nvidia-smi on the box)
#
# What it does, in order: free -h before -> start bench/04/gpu_sample.sh at
# 1 Hz -> stream_feed.py -> stop the sampler -> free -h after -> wer.py on
# the hypotheses against the full manifest and against the under-8 s subset
# -> pass-summary.txt. It never touches Tier A or Tier B.
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
B4="$REPO/bench/04"

if [ $# -lt 2 ]; then
  sed -n '2,30p' "$0"
  exit 2
fi

ENGINE="$1"; OUT="$2"; shift 2
case "$OUT" in /*) ;; *) OUT="$REPO/$OUT" ;; esac
MANIFEST="${MANIFEST:-$B4/corpus/manifest.tsv}"
PY="${PY:-python3}"
WER_PY="${WER_PY:-$PY}"
SAMPLE_S="${SAMPLE_S:-3600}"
NO_GPU="${NO_GPU:-0}"

mkdir -p "$OUT"
SUM="$OUT/pass-summary.txt"
say() { echo "[$(date -Is)] $*"; }

if [ ! -f "$MANIFEST" ]; then
  say "ABORT: no manifest at $MANIFEST (set MANIFEST=...)"
  exit 2
fi

# the under-8 s subset as its own manifest, so wer.py needs no subset flag
SUB="$OUT/manifest-under8s.tsv"
awk -F'\t' 'NR==1{for(i=1;i<=NF;i++) if($i=="under_8s") c=i; print; next}
            c && ($c=="1"||tolower($c)=="true"||tolower($c)=="yes"){print}' \
    "$MANIFEST" > "$SUB"
N_FULL=$(( $(wc -l < "$MANIFEST") - 1 ))
N_SUB=$(( $(wc -l < "$SUB") - 1 ))
say "manifest $MANIFEST: $N_FULL rows, $N_SUB under 8 s -> $SUB"

{ echo "=== date -Is ==="; date -Is; echo "=== free -h ==="; free -h;
  echo "=== nvidia-smi ==="; nvidia-smi 2>&1 | head -20; } \
  > "$OUT/free-before.txt" 2>&1
say "free -h before -> $OUT/free-before.txt"

GPID=""
if [ "$NO_GPU" != "1" ]; then
  say "starting gpu_sample.sh ${SAMPLE_S}s -> $OUT/gpu.csv"
  nohup bash "$B4/gpu_sample.sh" "$SAMPLE_S" "$OUT/gpu.csv" \
      > "$OUT/gpu_sample.log" 2>&1 &
  GPID=$!
  sleep 1
fi

START_ISO=$(date -Is)
say "stream_feed: engine=$ENGINE args: $*"
"$PY" "$B4/stream_feed.py" --engine "$ENGINE" --manifest "$MANIFEST" \
    --out "$OUT" --hyp-out "$OUT/hyps.tsv" "$@" \
    > "$OUT/stream_feed.log" 2>&1
RC=$?
END_ISO=$(date -Is)
say "stream_feed exited rc=$RC (log $OUT/stream_feed.log)"

if [ -n "$GPID" ]; then
  kill "$GPID" 2>/dev/null
  wait "$GPID" 2>/dev/null
  say "sampler stopped, $(( $(wc -l < "$OUT/gpu.csv") - 1 )) samples"
fi

{ echo "=== date -Is ==="; date -Is; echo "=== free -h ==="; free -h;
  echo "=== nvidia-smi ==="; nvidia-smi 2>&1 | head -20; } \
  > "$OUT/free-after.txt" 2>&1
say "free -h after -> $OUT/free-after.txt"

# ---------------------------------------------------------------- WER
# wer.py is Part A's script. Its interface as written is
#   python3 wer.py --ref manifest.tsv --hyp hyps.tsv --out per_utt.csv
#                  [--subset under_8s]
# and it reads either the TSV this harness writes (id<TAB>hyp, header
# ignored) or stream_feed.py's utterances.jsonl directly. This driver reads
# --help once rather than assuming: it uses --ref/--manifest, --hyp/--hyps
# and --out/--csv as advertised, uses wer.py's own --subset for the subset
# run when it has one, and otherwise falls back to the under-8 s manifest
# written above. WER_CMD overrides the whole invocation (placeholders
# {manifest} {hyps} {csv}).
WERPY="$B4/wer.py"
WER_HELP=""
[ -f "$WERPY" ] && WER_HELP=$("$WER_PY" "$WERPY" --help 2>&1)

run_wer() {  # run_wer <manifest> <hyps> <csv> <label> [extra wer args...]
  local m="$1" h="$2" c="$3" label="$4"; shift 4
  if [ ! -f "$WERPY" ]; then
    echo "(wer.py not present at $WERPY; WER for $label not computed)"
    return 3
  fi
  if [ -n "${WER_CMD:-}" ]; then
    local cmd="${WER_CMD//\{manifest\}/$m}"; cmd="${cmd//\{hyps\}/$h}"
    cmd="${cmd//\{csv\}/$c}"
    echo "\$ $cmd"; eval "$cmd" 2>&1; return $?
  fi
  local mflag hflag cflag
  case "$WER_HELP" in
    *--ref*)      mflag="--ref" ;;
    *--manifest*) mflag="--manifest" ;;
    *)            mflag="" ;;
  esac
  case "$WER_HELP" in
    *--hyps*) hflag="--hyps" ;;
    *--hyp*)  hflag="--hyp" ;;
    *)        hflag="" ;;
  esac
  case "$WER_HELP" in
    *--out*) cflag="--out" ;;
    *--csv*) cflag="--csv" ;;
    *)       cflag="" ;;
  esac
  local -a argv=("$WER_PY" "$WERPY")
  if [ -n "$mflag" ]; then argv+=("$mflag" "$m"); else argv+=("$m"); fi
  if [ -n "$hflag" ]; then argv+=("$hflag" "$h"); else argv+=("$h"); fi
  [ -n "$cflag" ] && argv+=("$cflag" "$c")
  [ $# -gt 0 ] && argv+=("$@")
  echo "\$ ${argv[*]}"
  "${argv[@]}" 2>&1
  return $?
}

say "wer.py on the full manifest"
run_wer "$MANIFEST" "$OUT/hyps.tsv" "$OUT/wer-full.csv" full \
    > "$OUT/wer-full.txt" 2>&1
RC_WER_FULL=$?
say "wer full rc=$RC_WER_FULL -> $OUT/wer-full.txt"

say "wer.py on the under-8 s subset"
case "$WER_HELP" in
  *--subset*) run_wer "$MANIFEST" "$OUT/hyps.tsv" "$OUT/wer-under8s.csv" \
                  under_8s --subset under_8s > "$OUT/wer-under8s.txt" 2>&1 ;;
  *)          run_wer "$SUB" "$OUT/hyps.tsv" "$OUT/wer-under8s.csv" \
                  under_8s > "$OUT/wer-under8s.txt" 2>&1 ;;
esac
RC_WER_SUB=$?
say "wer under_8s rc=$RC_WER_SUB -> $OUT/wer-under8s.txt"

# ---------------------------------------------------------------- summary
{
  echo "# task 04 pass summary: engine=$ENGINE"
  echo "generated:   $(date -Is)   host $(hostname)"
  echo "outdir:      $OUT"
  echo "command:     bash bench/04/run_pass.sh $ENGINE $OUT $*"
  echo "manifest:    $MANIFEST ($N_FULL rows, $N_SUB under 8 s)"
  echo "started:     $START_ISO"
  echo "ended:       $END_ISO"
  echo "stream_feed: rc=$RC"
  echo
  echo "== metrics (bench/04/stream_feed.py summary.json) =="
  "$PY" - "$OUT/summary.json" <<'PYEOF'
import json, sys
try:
    s = json.load(open(sys.argv[1]))
except Exception as e:
    print("no summary.json: %s" % e); raise SystemExit(0)
m = s["metrics"]; c = s["counts"]
def f(v):
    if v == "n/a": return "n/a"
    if not v.get("n"): return "no samples"
    return ("p50 %.3f s  p95 %.3f s  (n=%d, mean %.3f, max %.3f)"
            % (v["p50"], v["p95"], v["n"], v["mean"], v["max"]))
print("engine            %s (%s), streaming=%s, eou_seen=%s"
      % (s.get("engine"), s.get("adapter_module"), s.get("streaming"),
         s.get("eou_seen")))
print("utterances        %d (ok %d, error %d, timed out %d, finals %d, "
      "partial events %d)" % (c["utterances"], c["ok"], c["error"],
      c["timed_out"], c["with_final"], c["partial_events"]))
print("audio / wall      %.1f s fed, %.1f s wall, load %.1f s"
      % (s.get("audio_s_total") or 0, s.get("wall_s") or 0,
         s.get("load_s") or 0))
print("partial latency   %s" % f(m["partial_latency_s"]))
print("final latency     %s" % f(m["final_latency_s"]))
print("EOU latency       %s" % f(m["eou_latency_s"]))
print("pacing            feed overrun %s" % f(m["pacing"]["feed_overrun_s"]))
PYEOF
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
  echo "== WER, full manifest (rc=$RC_WER_FULL) =="
  cat "$OUT/wer-full.txt"
  echo
  echo "== WER, under-8 s subset (rc=$RC_WER_SUB) =="
  cat "$OUT/wer-under8s.txt"
  echo
  echo "== files =="
  ls -la "$OUT"
} > "$SUM" 2>&1

say "pass-summary -> $SUM"
exit "$RC"
