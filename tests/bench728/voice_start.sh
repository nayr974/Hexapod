#!/bin/sh
# Brief 728: the bench voice route, as 714's bench copy: unit bench728-tts, the
# live image BY ID, 127.0.0.1:8017 only, no key; the live server files read-only
# from the repos checkout the live unit mounts; the live voice store COPIED into
# the scratch dir (never mounted from the live path); TTS_REF_CONTEXT_FRAMES=50,
# --max-seq-len 1024, as the live unit. Refuses to start under 36 GiB available;
# a watcher stops the unit (then its container, by name) under 28 GiB.
# $1 = scratch dir. Stop: systemctl --user stop bench728-tts (the unit's own
# ExecStop is docker's --rm on exit), then confirm the container is gone.
set -e
S=$1
LIVE=/home/ryan/repos/Hexapod/deploy/tts-qwen3-vc
IMG=sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16
kb=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)
[ "$kb" -gt 37748736 ] || { echo "MemAvailable ${kb} kB <= 36 GiB; not starting" >&2; exit 1; }
mkdir -p "$S/voice-config" "$S/voice-out"
cp -r /home/ryan/.local/state/hexapod/tts-voices/. "$S/voice-config/"
systemd-run --user --unit=bench728-tts --collect -p WorkingDirectory=/home/ryan \
  /usr/bin/sg docker -c "/usr/bin/docker run --rm --name bench728-tts \
    --device nvidia.com/gpu=all -p 127.0.0.1:8017:8000 \
    -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 \
    --user 1000:1000 -e TTS_VOICE_ROOT=/config -e TTS_REF_CONTEXT_FRAMES=50 \
    -v /home/ryan/.cache/huggingface:/hf:ro \
    -v $S/voice-config:/voices:ro -v $S/voice-config:/config:rw \
    -v $LIVE/run_server.py:/srv/run_server.py:ro \
    -v $LIVE/voice_store.py:/srv/voice_store.py:ro \
    $IMG \
    python3 /srv/run_server.py \
      --model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 \
      --voices /config/voices.json --port 8000 --max-seq-len 1024"
# The watcher, detached as its own unit: under 28 GiB it stops the bench copy.
systemd-run --user --unit=bench728-memwatch --collect -p WorkingDirectory=/home/ryan \
  /bin/sh -c "min=999999999; sleep 2; while systemctl --user is-active --quiet bench728-tts || [ \"\$(systemctl --user is-active bench728-tts)\" = activating ]; do kb=\$(awk '/^MemAvailable:/{print \$2}' /proc/meminfo); [ \$kb -lt \$min ] && min=\$kb; if [ \$kb -lt 29360128 ]; then echo \"\$(date -u +%FT%TZ) MemAvailable \$kb kB < 28 GiB: stopping bench728-tts\" >> $S/memwatch.log; systemctl --user stop bench728-tts; sg docker -c 'docker stop -t 10 bench728-tts'; break; fi; sleep 1; done; echo \"\$(date -u +%FT%TZ) watcher exit; min MemAvailable \$min kB\" >> $S/memwatch.log"
