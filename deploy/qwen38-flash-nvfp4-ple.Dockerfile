# The packed-NVFP4 n-gram loader, as ONE LAYER on the running image.
#
# WHY AN OVERLAY AND NOT A REBUILD (results 41, "Part B's build shape"):
# upstream's `COPY src/vllm_ple_mmap.py` is at Dockerfile line 30 of 150, so
# rebuilding from source invalidates every layer after it -- including the CUDA
# kernel compile at line 117 -- for most of a 20.7 GB image, on the box serving
# the robot's brain, against 60 GB free that Part C is already 38.83 GiB short
# of. This adds kilobytes and invalidates nothing. The parent tag is untouched
# and IS the way back.
#
# THE BASE IS GUARDED, NOT ASSUMED. The patch was written against upstream
# bd60fcb1b492ca920f74df7462f05da7b6d98f73, src/vllm_ple_mmap.py sha256
# 95a97c73...f4e90 -- and the file inside this image was read at 2026-09-18
# 01:33:21Z and carries that same sha256. The RUN below re-checks it at build
# time: a base that moved must FAIL THE BUILD, not apply fuzzily.
#
#   docker build -f deploy/qwen38-flash-nvfp4-ple.Dockerfile \
#                -t qwen38-flash-dgx:nvfp4-ple deploy/
#
# `git` is absent from the image and `patch` is present (probed the same way,
# a throwaway container created and never started), hence `patch -p2`.
FROM qwen38-flash-dgx:latest

ARG SP=/usr/local/lib/python3.12/dist-packages
ARG BASE_SHA256=95a97c7333d1ca06e29bac82eac912f1abfec84daaa67202535eb7f01a2f4e90

COPY qwen38-flash-ple-mmap-nvfp4.patch /tmp/ple-nvfp4.patch

RUN set -eu; \
    have="$(sha256sum "${SP}/vllm_ple_mmap.py" | cut -d' ' -f1)"; \
    if [ "$have" != "${BASE_SHA256}" ]; then \
        echo "PLE patch: base moved. expected ${BASE_SHA256}, found ${have}" >&2; \
        exit 1; \
    fi; \
    patch -p2 -d "${SP}" -i /tmp/ple-nvfp4.patch; \
    python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read()); print('PLE patch: parses OK')" "${SP}/vllm_ple_mmap.py"; \
    rm -f /tmp/ple-nvfp4.patch
