"""Does BRAIN_FIRST_CLAUSE_RELEASE=event actually wake the hold early?"""
import asyncio, importlib.util, json, os, sys, time, tempfile
from pathlib import Path
REPO = Path("/home/ryan/Repos/Hexapod"); sys.path.insert(0, str(REPO))
spec = importlib.util.spec_from_file_location("A", "/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arms.py")
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
from brain.turn import engine as E
from brain.turn.pacing import RELEASE_EVENT, SpeechProgress

log = []
T0 = [None]
def st(): return round(time.monotonic() - T0[0], 4) if T0[0] else None

_aw = E.RunEngine._audio_waiter
def audio_waiter(self, progress):
    w = _aw(self, progress)
    log.append(("_audio_waiter", st(), "None" if w is None else "waiter", id(progress)))
    return w
E.RunEngine._audio_waiter = audio_waiter

_wake = E._AudioWaiter.wake
def wake(self):
    log.append(("waiter.wake", st(), "armed" if self._fire is not None else "NOT-ARMED"))
    return _wake(self)
E._AudioWaiter.wake = wake

_arm = E._AudioWaiter.arm
def arm(self, fire):
    log.append(("waiter.arm", st(), fire is not None, self._fired))
    return _arm(self, fire)
E._AudioWaiter.arm = arm

_note = SpeechProgress.note_first_audio_sent
def note(self):
    log.append(("note_first_audio_sent", st(), id(self), len(self._audio_waiters)))
    return _note(self)
SpeechProgress.note_first_audio_sent = note

_add = SpeechProgress.add_first_audio_waiter
def add(self, w):
    r = _add(self, w)
    log.append(("add_first_audio_waiter", st(), id(self), "already" if r else "registered"))
    return r
SpeechProgress.add_first_audio_waiter = add

import traceback
_reset = SpeechProgress.reset
def reset(self, *a, **k):
    log.append(("reset", st(), id(self), len(self._audio_waiters),
                [f"{f.filename.rsplit('/',1)[-1]}:{f.lineno}:{f.name}" for f in traceback.extract_stack()[-5:-1]]))
    return _reset(self, *a, **k)
SpeechProgress.reset = reset

_disc = SpeechProgress.discard_first_audio_waiter
def disc(self, w):
    log.append(("discard", st(), id(self),
                [f"{f.filename.rsplit('/',1)[-1]}:{f.lineno}:{f.name}" for f in traceback.extract_stack()[-5:-1]]))
    return _disc(self, w)
SpeechProgress.discard_first_audio_waiter = disc


async def main():
    T0[0] = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/dev/shm") as d:
        r = await A.one_arm("probe", Path(d), lookahead=1, sink_rate=A.H.LIVE_SINK_RATE,
                            trim_head=True, ttft_s=0.563, release=RELEASE_EVENT)
    for row in log:
        print(row)
    print("reqs", r["t_requests"], "audio.start", r["t_audio_start"], "tool", r["t_tool_ran"])

asyncio.run(main())
