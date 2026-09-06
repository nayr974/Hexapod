"""Static/behavioural check of the driven TTS session. No robot, no app, no network:
the websocket is a stub. Exercises the two things the accounting depends on."""
import asyncio, json, sys
sys.path.insert(0, "/home/ryan/Repos/RRRobot/robot/src")
from rrrobot.voice import cortex_client as cc

class FakeWS:
    def __init__(self): self.sent = []
    async def send(self, m): self.sent.append(m)
    async def close(self): pass
    def __aiter__(self): return self
    async def __anext__(self): await asyncio.sleep(3600); raise StopAsyncIteration

async def main():
    for driven in (False, True):
        s = cc.CortexTtsSession("ws://x/v1/realtime", "", 16000, lambda: True, driven=driven)
        ws = FakeWS()
        async def connect(*a, **k): return ws
        cc.websockets.connect = connect
        await s._ensure_open()
        await s.send_text("Hello there, this is a sentence. And another one. ")
        await s.flush_sentence()
        await s.send_end()
        frames = [json.loads(m) for m in ws.sent]
        print(f"driven={driven}: frames_sent={s._frames_sent} chars_sent={s._session_chars_sent} "
              f"wire={frames}")
        if driven:
            assert frames == [{"type": "tts", "driven": True}], frames
            assert s._frames_sent == 1, s._frames_sent
            assert s._session_chars_sent == 0
            assert s._end_signaled and s._end_watchdog is not None
        else:
            assert all(f.get("text") for f in frames), frames
            assert s._frames_sent == len(frames) >= 1
        if s._end_watchdog: s._end_watchdog.cancel()
        if s._reader_task: s._reader_task.cancel()
    # a second _ensure_open must not send a second driven request
    s = cc.CortexTtsSession("ws://x/v1/realtime", "", 16000, lambda: True, driven=True)
    ws = FakeWS()
    async def connect(*a, **k): return ws
    cc.websockets.connect = connect
    await s._ensure_open(); s._ws = None; await s._ensure_open()
    assert s._frames_sent == 1, s._frames_sent
    print("second _ensure_open: frames_sent still", s._frames_sent)
    if s._reader_task: s._reader_task.cancel()
    # the factory threads the flag
    c = cc.CortexWebSocketTTSClient("ws://x", "", 16000, driven=True)
    assert c.open_session().driven is True
    assert cc.CortexWebSocketTTSClient("ws://x", "", 16000).open_session().driven is False
    print("factory threads driven: OK")
    print("ALL CHECKS PASS")

asyncio.run(main())
