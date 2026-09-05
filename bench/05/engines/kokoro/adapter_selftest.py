"""Exercise bench/05/adapters/kokoro.py against the base.py contract without
the harness, so the adapter is known good before tts_feed.py exists."""
import json, os, sys, time, wave
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from adapters import base
from adapters.kokoro import KokoroAdapter

MAN = "bench/05/text/manifest.tsv"
rows = []
with open(MAN) as f:
    hdr = f.readline().rstrip("\n").split("\t")
    for line in f:
        rows.append(dict(zip(hdr, line.rstrip("\n").split("\t"))))
print("manifest rows:", len(rows))

a = KokoroAdapter()
t = time.time(); detail = a.load(); load_s = time.time() - t
print("LOAD_S %.3f" % load_s)
print("load_detail:", json.dumps(detail, indent=1))
print("info:", json.dumps({k: v for k, v in a.info().items() if k != "load_detail"}, indent=1))

pick = [r for r in rows if r["id"] in ("01", "26", "28", "29")]
os.makedirs("bench/05/engines/kokoro/selftest", exist_ok=True)
for r in pick:
    mapped = a.map_text(r["text_tagged"], r)
    print("\n--- item %s (%s) tags=%r" % (r["id"], r["kind"], r["tags"]))
    print("    tagged : %s" % r["text_tagged"])
    print("    mapped : %s" % mapped)
    print("    plain  : %s" % r["text_plain"])
    print("    map_text == text_plain ? %s" % (mapped == r["text_plain"]))
    print("    tag_map: %s" % json.dumps(a.tag_map(r["tags"])))
    a.open(r)
    t0 = base.now()
    a.feed_text(mapped, True)
    pcm, rate, ttfa = b"", a.native_rate, None
    deadline = time.time() + 60
    done = False
    while not done and time.time() < deadline:
        for e in a.events():
            if e["type"] == "audio":
                if ttfa is None:
                    ttfa = e["wall_s"] - t0
                pcm += e["pcm"]; rate = e["sample_rate"]
            elif e["type"] == "done":
                done = True
        if not done:
            time.sleep(0.005)
    dur = len(pcm) / (rate * 2)
    print("    TTFA %.1f ms  audio %.3f s  rate %d  rtf %.4f"
          % (ttfa * 1000, dur, rate, (ttfa / dur) if dur else float("nan")))
    p = "bench/05/engines/kokoro/selftest/%s-%s.wav" % (r["id"], r["slug"])
    with wave.open(p, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    print("    wrote %s" % p)
    a.close()
a.shutdown()
print("\nself-test ok")
