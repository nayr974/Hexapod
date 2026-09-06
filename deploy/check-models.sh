#!/usr/bin/env bash
# Verify the model files in deploy/models.lock are on this disk, intact.
#
# Task 07 Part C.2. This is the boot check: before a unit spends three minutes
# loading weights, say whether the weights are the ones that were measured.
#
#   deploy/check-models.sh              size + existence only (fast; the default)
#   deploy/check-models.sh --full       + sha256 over every file (~20 s, 35 GiB)
#   deploy/check-models.sh --lock PATH  check a different lock file
#   deploy/check-models.sh --quiet      only print misses and the summary
#   deploy/check-models.sh --label PRE  only the lock lines whose label starts
#                                       with PRE (e.g. --label stt-)
#
# Exit status:
#   0  every required file present and correct
#   1  at least one required file missing, wrong size, or (with --full) wrong hash
#   2  the lock file itself is missing or unreadable
#
# Files marked 'opt' in the lock (row 3b's tokeniser repo, which no unit
# references) warn on a miss and do not change the exit status.
#
# --label (task 09) is for a unit that wants only its own precondition, not the
# whole box's: deploy/stt-nemo-speech.service runs `--quiet --label stt-` as an
# ExecStartPre, so a missing Tier A weight does not stop the microphone and a
# swapped STT checkpoint does. A prefix that selects NOTHING is a failure, not
# a pass -- it means the caller and the lock disagree about what is in it.
#
# Size-only is the default on purpose: it catches the failures that actually
# happen to a HF cache -- a deleted snapshot, a dangling symlink, a truncated
# download -- in milliseconds, so a unit can afford to run it every start.
# --full catches silent corruption and is what a release or a restore runs.

set -uo pipefail

here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
lock="$here/models.lock"
full=0
quiet=0
want_label=""

while [ $# -gt 0 ]; do
    case "$1" in
        --full)  full=1; shift ;;
        --quiet) quiet=1; shift ;;
        --lock)  lock="${2:?--lock needs a path}"; shift 2 ;;
        --label) want_label="${2:?--label needs a prefix}"; shift 2 ;;
        -h|--help)
            sed -n '2,35p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) echo "check-models: unknown argument: $1 (try --help)" >&2; exit 2 ;;
    esac
done

if [ ! -r "$lock" ]; then
    echo "check-models: FAIL: lock file not readable: $lock" >&2
    echo "check-models: generate it with deploy/gen-models-lock.py" >&2
    exit 2
fi

say () { [ "$quiet" -eq 1 ] || echo "$@"; }

checked=0; ok=0; failed=0; warned=0; bytes=0
start=$(date +%s.%N)

# Fields: path sha256 size req label rel blob
while IFS=$'\t' read -r path sha size req label rel _blob; do
    case "$path" in ''|'#'*) continue ;; esac
    # --label: keep only the lock lines whose label column starts with the
    # requested prefix. `$label` below is the LOCK's field (the read above
    # names it), so the option is held in `$want_label`.
    if [ -n "$want_label" ]; then
        case "$label" in
            "$want_label"*) : ;;
            *) continue ;;
        esac
    fi
    checked=$((checked + 1))

    if [ "$req" = "req" ]; then lvl="FAIL"; else lvl="WARN"; fi
    miss=""

    if [ ! -e "$path" ]; then
        if [ -L "$path" ]; then
            miss="dangling symlink (the HF blob it points at is gone): $(readlink -- "$path")"
        else
            miss="missing"
        fi
    elif [ ! -f "$path" ]; then
        miss="not a regular file"
    elif [ ! -r "$path" ]; then
        miss="not readable"
    else
        have=$(stat -Lc %s -- "$path")
        if [ "$have" != "$size" ]; then
            miss="wrong size: expected $size B, found $have B"
        elif [ "$full" -eq 1 ] && [ "$sha" != "-" ]; then
            got=$(sha256sum --binary -- "$path" | cut -d' ' -f1)
            if [ "$got" != "$sha" ]; then
                miss="sha256 mismatch: expected $sha, found $got"
            fi
        fi
        bytes=$((bytes + have))
    fi

    if [ -n "$miss" ]; then
        echo "check-models: $lvl: $label/$rel: $miss" >&2
        echo "check-models: $lvl:   path: $path" >&2
        if [ "$lvl" = "FAIL" ]; then failed=$((failed + 1)); else warned=$((warned + 1)); fi
    else
        ok=$((ok + 1))
    fi
done < "$lock"

end=$(date +%s.%N)
elapsed=$(awk -v a="$start" -v b="$end" 'BEGIN{printf "%.2f", b-a}')

if [ "$checked" -eq 0 ]; then
    if [ -n "$want_label" ]; then
        echo "check-models: FAIL: no line in $lock has a label starting with" >&2
        echo "check-models: FAIL: '$want_label'. The caller and the lock disagree" >&2
        echo "check-models: FAIL: about what is in it; regenerate with" >&2
        echo "check-models: FAIL: deploy/gen-models-lock.py." >&2
        exit 1
    fi
    echo "check-models: FAIL: $lock has no file lines" >&2
    exit 2
fi

mode=$([ "$full" -eq 1 ] && echo "size + sha256" || echo "size only")
scope=$([ -n "$want_label" ] && echo ", label=$want_label*" || echo "")
say "check-models: $ok/$checked files OK ($mode), $(awk -v b="$bytes" \
    'BEGIN{printf "%.2f", b/1073741824}') GiB, ${elapsed} s, lock=$lock$scope"

if [ "$warned" -gt 0 ]; then
    say "check-models: $warned optional file(s) missing -- not a failure"
fi
if [ "$failed" -gt 0 ]; then
    echo "check-models: FAIL: $failed required file(s) bad. The units in deploy/ will" >&2
    echo "check-models: FAIL: not load what was measured. Do not start them." >&2
    exit 1
fi
exit 0
