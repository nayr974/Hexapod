"""777 probe: does the streaming model take a boost on HTTP, and what does the WS ack say?

usage: probe.py <scratch> <port> <out.jsonl>
"""
import asyncio, json, os, sys

S, PORT, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
sys.argv = [sys.argv[0], S, "http", str(PORT), OUT]
sys.path.insert(0, S)
import benchguard  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("b777", os.path.join(S, "bench777.py"))
src = open(os.path.join(S, "bench777.py")).read().replace("\nmain()\n", "\n")
b777 = {}
exec(compile(src, "bench777.py", "exec"), b777)

g = benchguard.start()
sets = b777["sets"]
pick = [x for x in sets["a"] if x["ts"] in ("2026-12-04T04:47:55.387Z",)] + sets["a"][1:9]
rows = []
for x in pick:
    pcm = b777["pcm_of"](x["clip"])
    for boost in (0, 5, 20):
        t, _ = b777["http_tx"](g, pcm, boost)
        rows.append(dict(route="http", ts=x["ts"], boost=boost, text=t, stood=x["stood"]))


async def ack():
    import websockets
    async with websockets.connect(f"ws://127.0.0.1:{PORT}/v1/realtime", max_size=None) as ws:
        sock = ws.transport.get_extra_info("socket")
        g._register(sock)
        first = json.loads(await ws.recv())
        await ws.send(json.dumps({"type": "session.update", "session": {
            "sample_rate": 16000, "speech_contexts": [{"phrases": ["Hey Robot"], "boost": 5}]}}))
        m = json.loads(await asyncio.wait_for(ws.recv(), 10))
        g._forget(sock)
        return first, m


rows.append({"route": "ws_ack", "ack": ack and asyncio.run(ack())})
g.check()
with open(OUT, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
for r in rows:
    print(json.dumps(r)[:300])
