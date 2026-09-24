#!/usr/bin/env bash
# TASK 94 ROUND THREE: regenerate selftest-r3.txt in ONE pass.
#
# Every exit code in that file is the real exit code of the command above it.
# Run it from this directory:   bash receipts-r3.sh > selftest-r3.txt 2>&1
#
# It sends NOTHING: no arm, no request to gx10-2, no model call.  It reads the
# archived rows, drives every new check against them, drives the pre-flight
# must-fail against the two blocks that actually ran, prints the round-three
# sequence offline, and runs the analyser over a fixture.  `set -e` is
# deliberately NOT used: the point is to record the failures, not to stop on
# them.
set -u
PY=/home/ryan/Repos/Hexapod/.venv/bin/python
REPO=/home/ryan/Repos/Hexapod
S3=/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/t94r3
TOOLS=camera,deep_think,enrol_face,mark_moment,note_curiosity,remember_fact,web_fetch,web_search

echo "TASK 94 ROUND THREE: the must-fail / must-pass receipts."
echo "Regenerated in one pass by bench/94/gx10-1/receipts-r3.sh; every exit code below"
echo "is the real exit code of the command above it.  Taken on gx10-1, $(date -u +%Y-%m-%dT%H:%M:%SZ),"
echo "with gx10-2 DOWN and no arm of round three sent."
echo

$PY drive_r3.py; echo "  drive_r3.py EXIT = $?"
echo
echo "=============================================================================="
echo "MARKER SELF-TEST: every marker on a built HIT and a built MISS"
echo "=============================================================================="
$PY markers.py --selftest | tail -4; echo "  markers.py --selftest EXIT = ${PIPESTATUS[0]}"
echo
echo "=============================================================================="
echo "THE TREE BUILDER, DRIVEN: it must reproduce round two's arms byte for byte"
echo "=============================================================================="
$PY style_bench_r3.py --plan; echo "  style_bench_r3.py --plan EXIT = $?"
echo
echo "=============================================================================="
echo "THE PRE-FLIGHT ITSELF, DRIVEN MUST-FAIL: same command, three blocks"
echo "=============================================================================="
for spec in "exemplars-X3.md|MUST PASS (round three)" \
            "exemplars-X.md|MUST FAIL (round two: head marker, tree words)" \
            "exemplars-r1.md|MUST FAIL (round one: the leak that cost two arms)"; do
  f="${spec%%|*}"; lab="${spec#*|}"
  echo; echo "--- $f : $lab"
  $PY exemplar_guard.py "$f" rows.json,rows-r2.json context-blocks.json exemplars-r1.md \
    --tree "$REPO/prompts" --tree /dev/shm/t94-prompts-r3/D \
    --tools "$TOOLS" --baseline-arms ALL --out /tmp/pf-drive > /tmp/pf-out.txt 2>&1
  echo "    EXIT = $?"
  grep -E "^  => " /tmp/pf-out.txt | cut -c1-190
done
echo
echo "A pre-flight that has never refused a block has not been tested.  The two"
echo "must-fail blocks are the two that actually ran.  C1t and C7 are both new and"
echo "each refuses round two's block on its own."
echo
echo "=============================================================================="
echo "analyse_r3.py, DRIVEN over a FIXTURE"
echo "=============================================================================="
echo "!! THE FIXTURE IS NOT A MEASUREMENT.  fixture_r3.py relabels ARCHIVED rows of"
echo "!! rounds one and two into round three's schema so that every path of the"
echo "!! analyser runs with gx10-2 down and no arm sent.  Two of its four 'control"
echo "!! draws' are the T0 decode, which round three does not use, and none of them"
echo "!! were interleaved.  Every number below is a property of the archive, not a"
echo "!! result about round three."
echo
$PY fixture_r3.py; echo "  fixture_r3.py EXIT = $?"
echo
$PY analyse_r3.py "$S3/rows-r3-FIXTURE.json" | sed -n '/THE DRIFT BAND/,$p'
echo "  analyse_r3.py EXIT = ${PIPESTATUS[0]}"
