#!/usr/bin/env bash
#
# Task 24 Part E.2 -- single-stream decode, temperature 0, a code prompt and a
# prose prompt, three runs each, max_tokens 400.
#
# Records, per run: prompt and completion tokens from the server's own usage
# block, wall time, output tokens per second, and the DELTA across the run of
# the two spec-decode counters the recipe names --
#   vllm:spec_decode_num_draft_tokens_total
#   vllm:spec_decode_num_accepted_tokens_total
# whose ratio is the draft acceptance (docs/DFLASH2-SPECULATIVE-DECODING.md:118-121:
# "acceptance ratio from /metrics (spec_decode_num_accepted_tokens_total /
# ..._num_draft_tokens_total) around 0.6-0.8. A ratio near 0.15 means the aux
# capture or the mHC contraction is wrong -- it degrades silently, it does not
# crash."). The recipe's headline is 46.9 tok/s at 74.1 % acceptance.
#
# NOT probes/bench_c1c6.py: that harness sends temperature 1.0 / top_p 0.95 and
# no chat_template_kwargs (bench_c1c6.py:29-31), which is the recipe's own
# comparable shape but not the brief's. This is the brief's shape.
#
# The first inference JIT-compiles _prepare_dflash_inputs_kernel and
# mhc_pre_big_fuse_with_norm_tilelang, so a cold run reads ~10 tok/s low
# (DFLASH2-SPECULATIVE-DECODING.md:127-129). One short warm-up request is sent
# and discarded before the timed runs; --no-warmup skips it.
#
# Read-only against the server; the only writes are the CSV and the raw
# responses under bench/24/gx10-1/.
#
# Usage:  ./decode-bench.sh [--no-warmup] [--runs N] [--max-tokens N]
set -eu

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../env.sh disable=SC1091
. "$HERE/../env.sh" 1
URL="${BENCH_URL:-http://${HEAD_IP}:${PORT}}"   # BENCH_URL only for testing the harness offline

RUNS=3
MAXTOK=400
WARMUP=1
while [ $# -gt 0 ]; do
  case "$1" in
    --no-warmup)  WARMUP=0; shift ;;
    --runs)       RUNS="$2"; shift 2 ;;
    --max-tokens) MAXTOK="$2"; shift 2 ;;
    *) echo "usage: $(basename "$0") [--no-warmup] [--runs N] [--max-tokens N]" >&2; exit 2 ;;
  esac
done

TS="$(date -u +%Y%m%dT%H%M%SZ)"
CSV="$HERE/decode-bench-results.csv"
RAWDIR="$HERE/decode-bench-raw"
mkdir -p "$RAWDIR"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT INT TERM
SESSION="$TMP/session.csv"

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

PY='
import json, sys, urllib.request, os, statistics

CDRAFT = "vllm:spec_decode_num_draft_tokens_total"
CACCEPT = "vllm:spec_decode_num_accepted_tokens_total"

def metrics(url):
    d = a = float("nan")
    try:
        txt = urllib.request.urlopen(url + "/metrics", timeout=10).read().decode()
        for line in txt.splitlines():
            if line.startswith("#"):
                continue
            name = line.split("{")[0].split(" ")[0]
            if name == CDRAFT:
                d = float(line.split()[-1])
            elif name == CACCEPT:
                a = float(line.split()[-1])
    except Exception:
        pass
    return d, a

cmd = sys.argv[1]

if cmd == "metrics":
    d, a = metrics(sys.argv[2])
    print("%r %r" % (d, a))

elif cmd == "payload":
    src, maxtok, out = sys.argv[2], int(sys.argv[3]), sys.argv[4]
    prompt = open(src).read().strip()
    body = {"model": "glm-5.3-flash",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": maxtok,
            "temperature": 0,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": False}}
    with open(out, "w") as f:
        json.dump(body, f)

elif cmd == "report":
    (resp_f, t0, t1, d0, a0, d1, a1, label, run, csv_f, session_f,
     url, maxtok) = sys.argv[2:15]
    t0, t1 = float(t0), float(t1)
    d0, a0, d1, a1 = (float(x) for x in (d0, a0, d1, a1))
    wall = t1 - t0
    pt = ct = 0
    finish = "?"
    err = ""
    try:
        d = json.load(open(resp_f))
        u = d.get("usage", {})
        pt = u.get("prompt_tokens") or 0
        ct = u.get("completion_tokens") or 0
        finish = d["choices"][0].get("finish_reason", "?")
    except Exception as e:
        err = str(e)[:120]
    dd = d1 - d0
    da = a1 - a0
    acc = (da / dd) if dd and dd == dd else float("nan")
    tps = (ct / wall) if wall > 0 else 0.0
    row = "%s,%s,%s,%d,%d,%.3f,%.2f,%s,%s,%s,%s,%s,%s,0" % (
        __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        label, run, pt, ct, wall, tps,
        ("%.0f" % dd) if dd == dd else "",
        ("%.0f" % da) if da == da else "",
        ("%.4f" % acc) if acc == acc else "",
        finish, url, maxtok)
    new = not os.path.exists(csv_f) or os.path.getsize(csv_f) == 0
    with open(csv_f, "a") as f:
        if new:
            f.write("utc,prompt,run,prompt_tokens,completion_tokens,wall_s,tok_per_s,"
                    "draft_delta,accept_delta,acceptance,finish_reason,url,max_tokens,temperature\n")
        f.write(row + "\n")
    with open(session_f, "a") as f:
        f.write(row + "\n")
    print("  %-5s run %s: %4d prompt tok, %4d out tok, %7.3f s, %6.2f tok/s, "
          "drafted %s accepted %s -> acceptance %s, finish=%s%s" % (
          label, run, pt, ct, wall, tps,
          ("%.0f" % dd) if dd == dd else "n/a",
          ("%.0f" % da) if da == da else "n/a",
          ("%.1f%%" % (100 * acc)) if acc == acc else "n/a",
          finish, ("  ERR " + err) if err else ""))

elif cmd == "summary":
    session_f = sys.argv[2]
    rows = [l.strip().split(",") for l in open(session_f) if l.strip()]
    by = {}
    for r in rows:
        by.setdefault(r[1], []).append(r)
    print()
    print("  %-6s %5s  %-18s %-18s %-18s" % ("prompt", "runs", "tok/s mean (min-max)", "wall s mean", "acceptance mean"))
    for label, rs in by.items():
        tps = [float(r[6]) for r in rs]
        wall = [float(r[5]) for r in rs]
        accs = [float(r[9]) for r in rs if r[9]]
        print("  %-6s %5d  %6.2f (%.2f-%.2f)   %8.3f          %s" % (
            label, len(rs), statistics.mean(tps), min(tps), max(tps),
            statistics.mean(wall),
            ("%.1f%%" % (100 * statistics.mean(accs))) if accs else "n/a"))
    alltps = [float(r[6]) for r in rows]
    allacc = [float(r[9]) for r in rows if r[9]]
    print()
    print("  all runs: %.2f tok/s mean%s" % (
        statistics.mean(alltps),
        (", %.1f%% acceptance mean" % (100 * statistics.mean(allacc))) if allacc else ""))
    print("  recipe (RedHatAI checkpoint, warm, code prompt): 46.9 tok/s at 74.1 % acceptance")
    print("  acceptance near 0.15 would mean the aux capture or the mHC contraction is wrong")
'

py() { uv run --no-project python -c "$PY" "$@"; }

# ------------------------------------------------------------------ pre-flight
HCODE="$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$URL/health" 2>/dev/null || true)"
echo "$(now) GET $URL/health -> ${HCODE:-000}"
if [ "${HCODE:-000}" != "200" ]; then
  echo "the head is not serving; not benching" >&2
  exit 1
fi
for p in code prose; do
  [ -f "$HERE/prompts/$p.txt" ] || { echo "missing $HERE/prompts/$p.txt" >&2; exit 3; }
done

echo "$(now) decode bench: $RUNS runs x {code, prose}, temperature 0, max_tokens $MAXTOK, stream off, enable_thinking false"
echo "$(now) prompts: $HERE/prompts/{code,prose}.txt   csv: $CSV   raw: $RAWDIR"

if [ "$WARMUP" = 1 ]; then
  py payload "$HERE/prompts/code.txt" 32 "$TMP/warm.json"
  echo "$(now) warm-up request (32 tokens, discarded) ..."
  curl -s "$URL/v1/chat/completions" -H 'Content-Type: application/json' \
       -d @"$TMP/warm.json" -o "$TMP/warm.resp.json" || true
  echo "$(now) warm-up done"
fi

# --------------------------------------------------------------------- the runs
for LABEL in code prose; do
  py payload "$HERE/prompts/$LABEL.txt" "$MAXTOK" "$TMP/$LABEL.json"
  R=1
  while [ "$R" -le "$RUNS" ]; do
    read -r D0 A0 <<< "$(py metrics "$URL")"
    T0="$(date -u +%s.%N)"
    RESP="$RAWDIR/$TS.$LABEL.$R.json"
    curl -s "$URL/v1/chat/completions" -H 'Content-Type: application/json' \
         -d @"$TMP/$LABEL.json" -o "$RESP" || true
    T1="$(date -u +%s.%N)"
    read -r D1 A1 <<< "$(py metrics "$URL")"
    py report "$RESP" "$T0" "$T1" "$D0" "$A0" "$D1" "$A1" "$LABEL" "$R" "$CSV" "$SESSION" "$URL" "$MAXTOK"
    R=$(( R + 1 ))
  done
done

py summary "$SESSION"
echo
echo "$(now) done. rows appended to $CSV ; raw responses in $RAWDIR/$TS.*.json"
