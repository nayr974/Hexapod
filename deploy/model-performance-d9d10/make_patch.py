#!/usr/bin/env python3
"""Exact D9/D10 patch against the supplied current D1-D8 review input."""
import difflib
import hashlib
from pathlib import Path

BASE_SHA = '3ac06490d1c79a3b1f8383e9dd83784545796ade618270ee81ebf0e3731c69da'
HERE = Path(__file__).resolve().parent
BASE = Path('/dev/shm/model-performance-d9d10/base.sh')


def patched():
    raw = BASE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE_SHA:
        raise SystemExit('Base launcher hash drift; do not rebase automatically.')
    original = raw.decode()
    text = original

    def replace(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise SystemExit('Patch anchor is not unique: ' + old[:80])
        text = text.replace(old, new)

    replace('set -euo pipefail\n', '''set -euo pipefail
# D9/D10 REVIEW PATCH against supplied D1-D8 source, NOT live-verified here.
# Defaults retain seqs4/batch2048. Expanded pair requires MTP_TOKENS=0:
# MIA_MAX_NUM_SEQS=8 MIA_MAX_NUM_BATCHED_TOKENS=8192.
# start.sh generates both values and capture sizes from its staged .env COPY.
# Expected block 1600 must be read at boot, never forced or assumed here.
# D9_D10_ARGV_ONLY=1 DRY_RUN=1: offline same assembled RUN, no Docker/preflight.
# This patch is NOT launch approval; inherited staging/image-read issues remain.
''')
    old = """D7_CG_MTP0='{"mode":0,"cudagraph_mode":"FULL_DECODE_ONLY","cudagraph_capture_sizes":[1,2,3,4]}'  # start.sh:698-718, CUDAGRAPH_CAPTURE_SIZES=auto at K=0, MAX_NUM_SEQS 4"""
    replace(old, '''D9_HELPER="$REPO_DIR/deploy/model-performance-d9d10/argv.py"
export MTP_TOKENS
export MIA_MAX_NUM_SEQS="${MIA_MAX_NUM_SEQS:-4}"
export MIA_MAX_NUM_BATCHED_TOKENS="${MIA_MAX_NUM_BATCHED_TOKENS:-2048}"
# D7 chose the MTP-off baseline stage above. D9/D10 never rewrite that stage.
if [ "$MIA_MAX_NUM_SEQS" = 8 ] && [ "$STAGE_DIR" = "${STAGE_DIR_MTP3}-mtp0" ]; then
  STAGE_DIR="${STAGE_DIR}-d9d10"
fi
export STAGE_DIR
python3 "$D9_HELPER" validate || exit 2  # before any Docker call or staging
D7_CG_MTP0="$(python3 "$D9_HELPER" cg)" || exit 2''')
    anchor = 'die() { echo "!! $*" >&2; exit "${DIE_RC:-3}"; }'
    replace(anchor, anchor + '''
# Preserve priority, diagnostics and internal loopback for these reviewed profiles.
[ "$D4_LOG_REQUESTS:$D5_PRIORITY:$D8_LOOPBACK_INTERNAL" = 1:1:1 ] \\
  || die "D9/D10 review requires logging, priority and D8 loopback"
case "${D9_D10_ARGV_ONLY:-0}" in
  0) ;;
  1) [ "$MODE" = dry ] || die "D9_D10_ARGV_ONLY requires DRY_RUN=1" ;;
  *) die "D9_D10_ARGV_ONLY must be 0 or 1" ;;
esac
[ -z "${D9_D10_INPUT:-}" ] || [ "${D9_D10_ARGV_ONLY:-0}" = 1 ] \\
  || die "fixture input is allowed only in offline argv-only mode"
''')
    # Replace shell evaluation with a restricted data parser in every mode.
    start = text.index('parse_written() {')
    end = text.index(
        "\n# =====================================================================", start
    )
    text = text[:start] + '''parse_written() {  # parse as data: never source the written command
  local parsed
  parsed="$(python3 "$D9_HELPER" parse "$1")" || die "written argv refused"
  mapfile -d '' -t WRITTEN < <(printf '%s' "$parsed" | python3 "$D9_HELPER" nul)
}
''' + text[end:]
    replace(
        '[ "$v" = 4 ] && ok "--max-num-seqs $v" || fail "--max-num-seqs \'$v\' (4 served)"',
        '[ "$v" = "$MIA_MAX_NUM_SEQS" ] && ok "--max-num-seqs $v" || fail "sequence override mismatch"',
    )
    replace(
        '[ "$v" = 2048 ] && ok "--max-num-batched-tokens $v" || fail "--max-num-batched-tokens \'$v\' (2048 served)"',
        '[ "$v" = "$MIA_MAX_NUM_BATCHED_TOKENS" ] && ok "--max-num-batched-tokens $v" || fail "batch override mismatch"',
    )
    replace('S=1..4)"', 'S=1..$MIA_MAX_NUM_SEQS)"')
    replace(
        "  # start.sh --no-launch, clean environment",
        """  # D9/D10: exactly two known lines, no execution or secret values printed.
  python3 "$D9_HELPER" stage-env "$STAGE_DIR/.env" || die "stage overrides refused"
  echo "   D9/D10 staged profile: seqs=$MIA_MAX_NUM_SEQS batch=$MIA_MAX_NUM_BATCHED_TOKENS; captures=$D7_CG_MTP0 (MTP off)"

  # start.sh --no-launch, clean environment""",
    )
    replace(
        '    if [ -f "$STAGE_DIR/.last_launch.sh" ]; then',
        """    if [ -n "${D9_D10_INPUT:-}" ]; then
      WRITTEN_FILE="$D9_D10_INPUT"
      INPUT_LABEL="OFFLINE HISTORICAL FIXTURE; NOT LIVE-VERIFIED"
    elif [ -f "$STAGE_DIR/.last_launch.sh" ]; then""",
    )
    replace(
        'transform\n\nif [ "$MODE" = dry ]; then',
        """transform
# All paths verify the same RUN array, before printing or Docker execution.
printf '%s\\0' "${RUN[@]}" | python3 "$D9_HELPER" verify || die "assembled argv refused"

if [ "${D9_D10_ARGV_ONLY:-0}" = 1 ]; then
  echo "DRY_RUN=1 ARGV ONLY: same RUN array as launch; no box readiness claim"
  echo "INPUT: $INPUT_LABEL"
  print_argv
  print_diff "$INPUT_LABEL"
  d8_selftest
  [ "$PF_FAILED" = 0 ] || die "listener classifier failed"
  printf 'ARGV_JSON='
  printf '%s\\0' "${RUN[@]}" | python3 -c 'import sys,json; print(json.dumps(sys.stdin.buffer.read().decode().split("\\0")[:-1]))'
  exit 0
fi

if [ "$MODE" = dry ]; then""",
    )
    replace('capture sizes auto at K=0 -> [1,2,3,4] (:698-718);',
            'capture sizes auto at K=0 -> $D7_CG_MTP0 (:698-718);')
    return original, text


if __name__ == '__main__':
    old, new = patched()
    diff = ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                    fromfile='a/deploy/qwen38-mia-recreate.sh',
                    tofile='b/deploy/qwen38-mia-recreate.sh'))
    target = HERE / 'launcher.patch'
    target.write_text(diff)
    print(f'{target}: {len(diff.encode())} bytes; base {BASE_SHA}')
