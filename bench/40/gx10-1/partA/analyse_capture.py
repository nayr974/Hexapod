"""Three readings on one capture: level, Silero offline, and the window's own clock.

The capture is a recording of Ryan's room taken for this measurement (task 40,
the deaf-robot diagnosis). It is kept under ~/bench-archive/40/ with its
sha256, never under bench/.
"""
import sys, wave
import numpy as np
from brain.gateway_voice.vad import load_vad

path = sys.argv[1]
start_iso = sys.argv[2] if len(sys.argv) > 2 else "?"
w = wave.open(path); n = w.getnframes(); ch = w.getnchannels(); sr = w.getframerate()
a = np.frombuffer(w.readframes(n), "<i2").reshape(-1, ch)
mono = a.mean(axis=1).astype(np.int16)
f = mono.astype(np.float32) / 32768.0
print("capture: %s  %d frames, %d ch, %d Hz, %.1f s, starts %s" % (path.split("/")[-1], n, ch, sr, n / sr, start_iso))

# level over 1-second windows, so speech is visible against room tone
sec = sr
rows = []
for i in range(0, len(f) - sec + 1, sec):
    seg = f[i:i+sec]
    rms = float(np.sqrt((seg*seg).mean())); peak = float(np.abs(seg).max())
    rows.append((i//sec, rms, peak, 20*np.log10(max(rms,1e-9))))
loud = sorted(rows, key=lambda r: -r[1])[:6]
print("\nLEVEL, 1 s windows (the six loudest):")
print("  t(s)   rms       peak      dBFS")
for t, rms, peak, db in sorted(loud):
    print("  %4d   %.5f   %.5f   %6.1f" % (t, rms, peak, db))
allrms = np.array([r[1] for r in rows])
print("  whole capture: rms %.5f (%.1f dBFS), peak %.5f, quietest second %.1f dBFS" % (
    float(np.sqrt((f*f).mean())), 20*np.log10(max(float(np.sqrt((f*f).mean())),1e-9)),
    float(np.abs(f).max()), 20*np.log10(max(float(allrms.min()),1e-9))))

# Silero offline on the same PCM, the same way the gateway feeds it
v = load_vad()
print("\nSILERO OFFLINE on this PCM (threshold %.2f, min_speech %d samples):" % (v.threshold, v.min_speech_samples))
probs = []; events = []
raw = mono.tobytes()
for i in range(0, len(raw), 1024):
    for e in v.feed(raw[i:i+1024]):
        events.append((e.kind, round(e.at, 2)))
    probs.append(v.last_prob)
p = np.array(probs)
print("  events: %s" % (events if events else "NONE"))
print("  prob p50 %.4f  p90 %.4f  p99 %.4f  max %.4f   windows over 0.5: %d of %d" % (
    float(np.median(p)), float(np.percentile(p,90)), float(np.percentile(p,99)), float(p.max()),
    int((p >= 0.5).sum()), len(p)))
