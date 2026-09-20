# The `video_embeds` chat content part + the `timestamps` metadata field,
# as ONE LAYER on the running image.
#
# Hexapod task 53 D.2 (docs/tasks/53-clip-as-embeddings.md, Part D item 2).
# Written 2026-09-20 on gx10-1. Builds nothing on its own: D.3 runs the build
# and the recreate, at an announced quiet gate. D.2 writes files only.
#
# WHY AN OVERLAY AND NOT A REBUILD: the same reason as
# deploy/qwen38-flash-nvfp4-ple.Dockerfile (results 41, "Part B's build shape").
# vLLM arrives in this image prebuilt; rebuilding it from source to move two
# files would recompile CUDA kernels for most of a 20.7 GB image, on the box
# serving the robot's brain. This adds kilobytes and invalidates nothing. The
# parent tag is untouched and IS the way back.
#
# THE BASE IS LOCAL, AND VERIFIED SO. `docker image inspect
# qwen38-flash-dgx:latest` reports RepoTags [qwen38-flash-dgx:latest] and
# **RepoDigests []** -- an empty RepoDigests means the image has never been
# pulled from or pushed to a registry, so there is no remote it could resolve
# to; the tag exists only in this box's local store, at image id
# sha256:92f31d96618b1f2ba9f81ca3ad98b4de88fe28ee43b26fffb5e61c4ae6849377
# (`docker images --no-trunc qwen38-flash-dgx`, 2026-09-20). A `FROM` on that
# bare tag therefore resolves locally. Build with `--pull=false` if you want the
# belt as well as the braces; there is nothing to pull.
#
# THE BASE IS GUARDED, NOT ASSUMED, AND THERE ARE **TWO** OF THEM. The PLE
# precedent guards one file; this patch pair touches two, and a build that
# applied one to a moved file and the other to a matching one would produce an
# image that imports and mis-serves. Both sha256s are re-checked in the same
# RUN, BOTH before either patch is applied, and either mismatch FAILS THE BUILD.
#
#   docker build -f deploy/qwen38-flash-video-embeds.Dockerfile \
#                -t qwen38-flash-dgx:video-embeds deploy/
#
# No apt, no pip, no network. `git` is absent from the image and `patch` is
# present (the PLE overlay probed this the same way, a throwaway container
# created and never started). `-p1` here, not the PLE overlay's `-p2`, because
# these diffs' paths start `vllm/` and ${SP} is the directory that contains it.
FROM qwen38-flash-dgx:latest

ARG SP=/usr/local/lib/python3.12/dist-packages
# vllm/_version.py in the base reads 0.1.dev20073+g8e685d198.
ARG CHAT_UTILS_SHA256=e77285d290ec7ad0fd8aaff8bcccfa9be3e77ff7fd355a1fb4b77bae0e8686e1
ARG QWEN2_VL_SHA256=a69fc5b564f3670547f690ee3201465b053a8cf81313b2a87c6a6306237ba925

COPY qwen38-flash-video-embeds-chat-utils.patch /tmp/video-embeds-chat-utils.patch
COPY qwen38-flash-video-embeds-qwen2-vl.patch   /tmp/video-embeds-qwen2-vl.patch

RUN set -eu; \
    chat_utils="${SP}/vllm/entrypoints/chat_utils.py"; \
    qwen2_vl="${SP}/vllm/model_executor/models/qwen2_vl.py"; \
    have_cu="$(sha256sum "$chat_utils" | cut -d' ' -f1)"; \
    have_qv="$(sha256sum "$qwen2_vl"  | cut -d' ' -f1)"; \
    moved=0; \
    if [ "$have_cu" != "${CHAT_UTILS_SHA256}" ]; then \
        echo "video_embeds patch: base moved for chat_utils.py." >&2; \
        echo "  expected ${CHAT_UTILS_SHA256}" >&2; \
        echo "  found    ${have_cu}" >&2; \
        moved=1; \
    fi; \
    if [ "$have_qv" != "${QWEN2_VL_SHA256}" ]; then \
        echo "video_embeds patch: base moved for qwen2_vl.py." >&2; \
        echo "  expected ${QWEN2_VL_SHA256}" >&2; \
        echo "  found    ${have_qv}" >&2; \
        moved=1; \
    fi; \
    if [ "$moved" -ne 0 ]; then \
        echo "video_embeds patch: refusing to apply fuzzily. Re-read the image's" >&2; \
        echo "  files and rewrite the patches (task 53 D.2)." >&2; \
        exit 1; \
    fi; \
    patch -p1 -d "${SP}" -i /tmp/video-embeds-chat-utils.patch; \
    patch -p1 -d "${SP}" -i /tmp/video-embeds-qwen2-vl.patch; \
    python3 -c "import ast,sys;\
[ast.parse(open(p).read(), p) for p in sys.argv[1:]];\
print('video_embeds patch: both files parse OK')" "$chat_utils" "$qwen2_vl"; \
    rm -f /tmp/video-embeds-chat-utils.patch /tmp/video-embeds-qwen2-vl.patch
