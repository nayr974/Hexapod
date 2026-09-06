"""Prove the 10.0.0.42 listeners serve /robot and /v1/realtime.

GX10-side only: the robot is not contacted and is not made to act. The token
is read from the environment and NEVER printed.
"""
import asyncio, json, os, sys, time
import websockets

TOKEN = os.environ["BRAIN_VOICE_TOKEN"]


def ts():
    return time.strftime("%H:%M:%S", time.gmtime())


async def robot_socket(url):
    print(f"[{ts()}] connect {url}  (no token: BRAIN_TOKEN is empty)")
    async with websockets.connect(url, open_timeout=10) as ws:
        print(f"[{ts()}]   open. converge frames pushed by the brain at connect:")
        n = 0
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.5)
                f = json.loads(raw)
                n += 1
                print(f"[{ts()}]     {n}. {json.dumps(f)}")
        except (asyncio.TimeoutError, TimeoutError):
            pass
        print(f"[{ts()}]   {n} converge frame(s) received, then the socket went quiet.")


async def voice_socket(base):
    for label, q in (("no token", ""), ("BAD token", "?token=not-the-token"),
                     ("REAL token", "?token=" + TOKEN)):
        url = base + q
        shown = base + ("?token=<masked>" if label == "REAL token" else q)
        try:
            async with websockets.connect(url, open_timeout=10) as ws:
                print(f"[{ts()}] {shown}  [{label}] -> OPEN")
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                    print(f"[{ts()}]   first frame: {raw[:200]}")
                except (asyncio.TimeoutError, TimeoutError):
                    print(f"[{ts()}]   (no unsolicited frame; the gateway waits for audio)")
        except Exception as exc:
            print(f"[{ts()}] {shown}  [{label}] -> {type(exc).__name__}: {exc}")


async def main():
    await robot_socket("ws://10.0.0.42:18792/robot")
    print()
    await voice_socket("ws://10.0.0.42:18800/v1/realtime")

asyncio.run(main())
