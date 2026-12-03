#!/bin/sh
# Brief 744: the bench copy (the driver), 704's route under its own unit:
# systemd-run --user --unit=bench744-tts --collect around docker run of the LIVE
# image by its pinned id, --network none (the driver serves nothing; it reads job
# files). $1 = scratch dir (a copy of the live voice store in $1/config), $2 = MSL.
set -e
S=$1; MSL=${2:-1024}
WT=/home/ryan/build/wt-744
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 37748736 ] || { echo "MemAvailable ${kb} kB <= 36 GiB; not starting" >&2; exit 1; }
cp $WT/bench/744/bench744.py $S/bench744.py
mkdir -p $S/out $S/inductor
systemd-run --user --unit=bench744-tts --collect -p WorkingDirectory=/home/ryan \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench744-tts \
    --device nvidia.com/gpu=all --network none \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    -e TORCHINDUCTOR_CACHE_DIR=/out/inductor -e TRITON_CACHE_DIR=/out/triton \
    --user 1000:1000 \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/config:/voices:ro -v $S/config:/config:ro -v $S/out:/out:rw \
    -v $S/bench744.py:/bench/bench744.py:ro \
    $IMG \
    python3 /bench/bench744.py \
      /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 $MSL"
