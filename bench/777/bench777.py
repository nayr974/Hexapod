"""777 step 0: word boosting on the two listens' models, on a loopback stand-in.

usage: bench777.py <scratch> <mode> <port> <out.jsonl>
  mode = http   : /v1/audio/transcriptions, arms boost 0/5/10/20 over sets a+b
  mode = ws     : /v1/realtime, the same arms over sets a+b
  mode = trim   : /v1/audio/transcriptions boost 0, the trim set kept vs first 0.5 s cut
Every request goes through tools/benchguard (his onset stops the run).
"""
import asyncio, json, os, sys, time, urllib.request, wave

S, MODE, PORT, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
sys.path.insert(0, S)
import benchguard  # noqa: E402

PHRASES = ["Robot", "Hey Robot", "Hi Robot", "Okay Robot",
           "ryan", "someone", "Allison", "Reachy", "Alec", "John", "DevOps engineer"]
ARMS = [0, 5, 10, 20]
sets = json.load(open(os.path.join(S, "sets.json")))


def pcm_of(clip):
    w = wave.open(os.path.join(S, "clips", clip.rsplit("/", 1)[1]))
    assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
    return w.readframes(w.getnframes())


def wav(pcm):
    import struct
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) +
            b"data" + struct.pack("<I", len(pcm)) + pcm)


def http_tx(g, pcm, boost):
    b = "----b777"
    parts = [("model", "parakeet-tdt-0.6b-v2.q8_0")]
    if boost:
        parts.append(("speech_contexts", json.dumps([{"phrases": PHRASES, "boost": boost}])))
    body = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                    for k, v in parts)
    body += (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"u.wav\"\r\n"
             f"Content-Type: audio/wav\r\n\r\n").encode() + wav(pcm) + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/audio/transcriptions", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    t0 = time.monotonic()
    with g.urlopen(req, timeout=60) as r:
        text = json.loads(r.read().decode()).get("text") or ""
    return text, round((time.monotonic() - t0) * 1000, 1)


async def ws_tx(g, pcm, boost):
    import websockets
    t0 = time.monotonic()
    g.check()
    async with websockets.connect(f"ws://127.0.0.1:{PORT}/v1/realtime", max_size=None) as ws:
        sock = ws.transport.get_extra_info("socket")
        g._register(sock)
        try:
            sess = {"sample_rate": 16000, "automatic_punctuation": True}
            if boost:
                sess["speech_contexts"] = [{"phrases": PHRASES, "boost": boost}]
            await ws.send(json.dumps({"type": "session.update", "session": sess}))
            ack = None
            while ack is None:
                m = json.loads(await asyncio.wait_for(ws.recv(), 10))
                if m.get("type") in ("session.updated", "error"):
                    ack = m
            if ack.get("type") == "error":
                return "ERROR " + json.dumps(ack)[:200], 0.0
            step = 3200  # 100 ms frames
            for i in range(0, len(pcm), step):
                g.check()
                await ws.send(pcm[i:i + step])
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            while True:
                m = json.loads(await asyncio.wait_for(ws.recv(), 30))
                if m.get("type") == "conversation.item.input_audio_transcription.completed":
                    return m.get("transcript") or m.get("text") or "", round((time.monotonic() - t0) * 1000, 1)
                if m.get("type") == "error":
                    return "ERROR " + json.dumps(m)[:200], 0.0
        finally:
            g._forget(sock)


def main():
    g = benchguard.start()
    rows = []
    if MODE in ("http", "ws"):
        for boost in ARMS:
            for set_name in ("a", "b"):
                for x in sets[set_name]:
                    pcm = pcm_of(x["clip"])
                    if MODE == "http":
                        text, ms = http_tx(g, pcm, boost)
                    else:
                        text, ms = asyncio.run(ws_tx(g, pcm, boost))
                    rows.append(dict(mode=MODE, boost=boost, set=set_name, ts=x["ts"], stood=x["stood"],
                                     names=x.get("names"), text=text, ms=ms))
            print(f"arm {boost} done", flush=True)
    else:
        for x in sets["trim"]:
            pcm = pcm_of(x["clip"])
            kept, ms1 = http_tx(g, pcm, 0)
            cut065, _ = http_tx(g, pcm[11200:], 0)  # cut 0.35 s: 0.65 s of pre-roll left
            cut, ms2 = http_tx(g, pcm[16000:], 0)  # cut 0.5 s = 16000 bytes at 16 kHz s16
            rows.append(dict(mode="trim", ts=x["ts"], voiced=x["voiced"], first=x["first"], stood=x["stood"],
                             echo=x["echo"], kept=kept, pre065=cut065, trimmed=cut,
                             clip_s=round(len(pcm) / 32000, 2)))
    g.check()
    with open(OUT, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    g.close()
    print("wrote", len(rows), "rows to", OUT)


main()
