#!/bin/sh
# BRIEF 925: one sandboxed run of a script under bench/925 in a --network none
# container on gx10-2, under strace (network, process and file calls), as uid
# 1000, read-only root, /tmp a small tmpfs, four big cores (15-18), 4 GiB cap.
#   $1 = tag (names the strace file), $2 = script under bench/925, rest = its args.
# STRACE_BPF=1: strace stops only on the traced calls (--seccomp-bpf), so the
# timing runs are not slowed by a ptrace stop on every syscall; same trace set.
# Mounts: the worktree read-only (/w), the cactus-compute 4.3.1 wheel's files
# (/pkg), the pinned engine (/engine), the pinned weights (/weights), the
# frames' mode-700 dir (/frames, read-only except for the prep step) and the
# scratch out dir (/out). The image is the local vllm v0.28.0 (Python 3.12,
# pydantic, Pillow, cv2); nothing is pulled.
set -eu
TAG=$1; SCRIPT=$2; shift 2
M=/tmp/claude-1000/-home-ryan/e4d14523-303e-4486-b396-5ac43f029c2b/scratchpad/m925
FR=/home/ryan/bench-archive/perception/yardstick
FRMODE=ro; [ "$TAG" = prep ] && FRMODE=rw
exec /usr/bin/docker run --rm --network none --user 1000:1000 \
  --name bench925-$TAG --read-only --tmpfs /tmp:size=64m,mode=1777 \
  --cpuset-cpus 15-18 --memory 4g --memory-swap 4g \
  --cap-add SYS_PTRACE --security-opt no-new-privileges \
  -e HOME=/tmp -e CACTUS_TELEMETRY=0 -e DO_NOT_TRACK=1 -e HF_HUB_OFFLINE=1 \
  -e CACTUS_LIB_PATH=/engine/libcactus.so -e CACTUS_MIRAGE_WEIGHTS=/weights/mirage.cact \
  -v /home/ryan/build/wt-925:/w:ro -v $M/pkg/x:/pkg:ro -v $M/engine/rt/cactus:/engine:ro \
  -v $M/weights:/weights:ro -v $FR:/frames:$FRMODE -v $M/out:/out:rw \
  -v /usr/bin/strace:/usr/bin/strace:ro \
  --entrypoint /usr/bin/strace \
  sha256:61fc8a896b0a4fbbbdc063bc4b0dbc25ce98e02b5050c24aeb7830ac02039b14 \
  ${STRACE_BPF:+--seccomp-bpf} -f -tt -s 96 -e trace=%network,%process,%file -o /out/strace_$TAG.txt \
  python3 -I /w/bench/925/$SCRIPT "$@"
