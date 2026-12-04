"""778b: right context and low boosts (stream mode takes BOOST from the env). 778: the cost and the text of fuller precision, on a loopback stand-in.

usage: bench778.py <scratch> <mode> <port> <label> <out.jsonl>
  mode second : /v1/audio/transcriptions over every clip of 777's sets, one
                warm-up request first (not counted); return time per request.
  mode stream : /v1/realtime per clip at boost 0, PCM fed at real time
                (100 ms frames every 100 ms); first partial from the first
                frame sent, and commit-to-final.
  mode boost  : /v1/realtime over (a)+(b) at boost 0/5/10/20, fed as fast as
                it is taken (777's arms).
Every request goes through tools/benchguard (his onset stops the run; rerun).
"""
import asyncio, json, os, sys, time, urllib.request, wave

S, MODE, PORT, LABEL, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
sys.path.insert(0, S)
import benchguard  # noqa: E402

PHRASES = ["Robot", "Hey Robot", "Hi Robot", "Okay Robot",
           "ryan", "someone", "Allison", "Reachy", "Alec", "John", "DevOps engineer"]
KNOWN = ["2026-12-04T04:47:55.387Z", "2026-12-04T04:49:06.957Z", "2026-12-04T04:49:36.723Z",
         "2026-12-04T04:44:20.448Z"]
sets = json.load(open(os.path.join(S, "sets.json")))
BOOST = float(os.environ.get("BOOST", "0"))


def clips():
    """Every clip once, the known losses first; with its set names and texts."""
    by = {}
    for k in ("a", "b", "trim"):
        for x in sets[k]:
            e = by.setdefault(x["clip"], {"clip": x["clip"], "ts": x["ts"], "sets": [],
                                          "first": None, "stood": x.get("stood")})
            e["sets"].append(k)
            if x.get("first") is not None:
                e["first"] = x["first"]
    order = sorted(by.values(), key=lambda e: (e["ts"] not in KNOWN,
                                               KNOWN.index(e["ts"]) if e["ts"] in KNOWN else 0, e["ts"]))
    return order


def pcm_of(clip):
    w = wave.open(os.path.join(S, "clips", clip.rsplit("/", 1)[1]))
    assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
    return w.readframes(w.getnframes())


def wav(pcm):
    import struct
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) +
            b"data" + struct.pack("<I", len(pcm)) + pcm)


def http_tx(g, pcm):
    b = "----b778"
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nm\r\n"
            f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"u.wav\"\r\n"
            f"Content-Type: audio/wav\r\n\r\n").encode() + wav(pcm) + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/audio/transcriptions", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={b}")
    t0 = time.perf_counter()
    with g.urlopen(req, timeout=60) as r:
        text = json.loads(r.read().decode()).get("text") or ""
    return text, round((time.perf_counter() - t0) * 1000, 2)


async def ws_tx(g, pcm, boost, realtime):
    import websockets
    g.check()
    async with websockets.connect(f"ws://127.0.0.1:{PORT}/v1/realtime", max_size=None) as ws:
        sock = ws.transport.get_extra_info("socket")
        g._register(sock)
        try:
            sess = {"sample_rate": 16000, "automatic_punctuation": True}
            if boost:
                sess["speech_contexts"] = [{"phrases": PHRASES, "boost": boost}]
            await ws.send(json.dumps({"type": "session.update", "session": sess}))
            while True:
                m = json.loads(await asyncio.wait_for(ws.recv(), 10))
                if m.get("type") == "error":
                    return {"error": m}
                if m.get("type") == "session.updated":
                    break
            first = {"t": None, "text": None}
            final = asyncio.get_running_loop().create_future()
            t_start = None

            async def reader():
                while True:
                    m = json.loads(await ws.recv())
                    k = m.get("type")
                    if k == "conversation.item.input_audio_transcription.delta" and first["t"] is None:
                        first["t"] = time.perf_counter()
                        first["text"] = m.get("delta")
                    elif k == "conversation.item.input_audio_transcription.completed":
                        final.set_result((time.perf_counter(), m.get("transcript") or ""))
                        return
                    elif k == "error":
                        final.set_result((time.perf_counter(), "ERROR " + json.dumps(m)[:200]))
                        return

            rt = asyncio.get_running_loop().create_task(reader())
            step = 3200  # 100 ms
            t_start = time.perf_counter()
            for n, i in enumerate(range(0, len(pcm), step)):
                g.check()
                await ws.send(pcm[i:i + step])
                if realtime:
                    delay = t_start + (n + 1) * 0.1 - time.perf_counter()
                    if delay > 0:
                        await asyncio.sleep(delay)
            t_commit = time.perf_counter()
            await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
            t_final, text = await asyncio.wait_for(final, 30)
            rt.cancel()
            return {"text": text,
                    "first_partial_ms": None if first["t"] is None else round((first["t"] - t_start) * 1000, 1),
                    "first_partial_text": first["text"],
                    "commit_to_final_ms": round((t_final - t_commit) * 1000, 1)}
        finally:
            g._forget(sock)


def main():
    g = benchguard.start()
    rows = []
    if MODE == "second":
        order = clips()
        http_tx(g, pcm_of(order[0]["clip"]))  # warm-up, not counted
        for e in order:
            pcm = pcm_of(e["clip"])
            text, ms = http_tx(g, pcm)
            rows.append(dict(e, mode=MODE, label=LABEL, text=text, ms=ms, clip_s=round(len(pcm) / 32000, 3)))
    elif MODE == "stream":
        order = clips()
        asyncio.run(ws_tx(g, pcm_of(order[0]["clip"]), 0, False))  # warm-up
        for e in order:
            pcm = pcm_of(e["clip"])
            r = asyncio.run(ws_tx(g, pcm, BOOST, True))
            rows.append(dict(e, mode=MODE, label=LABEL, boost=BOOST, clip_s=round(len(pcm) / 32000, 3), **r))
    else:
        for boost in (0, 5, 10, 20):
            for set_name in ("a", "b"):
                for x in sets[set_name]:
                    r = asyncio.run(ws_tx(g, pcm_of(x["clip"]), boost, False))
                    rows.append(dict(mode="ws", label=LABEL, boost=boost, set=set_name, ts=x["ts"],
                                     stood=x["stood"], names=x.get("names"), text=r.get("text", "")))
            print(f"arm {boost} done", flush=True)
    g.check()
    with open(OUT, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    g.close()
    print("wrote", len(rows), "rows to", OUT, flush=True)


main()
