"""903: clip name -> (frames, rate, channels, width). Header only, no audio read."""
import os, wave, json, sys
D = "/home/ryan/voice-clips"; out = {}
for n in sorted(os.listdir(D)):
    if not n.endswith("_reachy.wav"): continue
    try:
        with wave.open(os.path.join(D, n), "rb") as w: out[n] = [w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()]
    except Exception as e: out[n] = [None, type(e).__name__]
json.dump(out, open(sys.argv[1], "w")); print(len(out))
