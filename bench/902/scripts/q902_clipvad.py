"""902: per-window Silero probabilities over each kept clip, with the repo's own SileroVad
(model half only, `score`), fresh state per clip, CPU, one thread. Reads clips in place on gx10-1;
writes only probabilities (3 dp) keyed by clip file name. No audio leaves this process."""
import sys, os, json, wave, resource
sys.path.insert(0, "/home/ryan/Repos/Hexapod/brain/src")
from brain.gateway_voice.vad import SileroVad, DEFAULT_MODEL_PATH
D = "/home/ryan/voice-clips"
names = sorted(n for n in os.listdir(D) if n.endswith("_reachy.wav"))
out = {}
vad = SileroVad(DEFAULT_MODEL_PATH, num_threads=1)
for n in names:
    try:
        with wave.open(os.path.join(D, n), "rb") as w:
            if w.getframerate() != 16000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
                out[n] = {"skip": "format"}; continue
            pcm = w.readframes(w.getnframes())
    except Exception as e:  # noqa: BLE001
        out[n] = {"skip": type(e).__name__}; continue
    vad.reset()
    probs = [round(p, 3) for _, p in vad.score(pcm)]
    out[n] = {"n": len(probs), "s": len(pcm) / 32000, "p": probs}
    del pcm
json.dump(out, open(sys.argv[1], "w"))
print(len(out), "maxrss_MiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
