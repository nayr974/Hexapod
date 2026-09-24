"""MUST-FAIL RECEIPTS for the three waits fixed in task 97 C.2.

Each fixed loop is driven against a mutation of the PRODUCTION behaviour it is
there to observe. A wait that has been widened into a conjunction must still
exhaust its (unchanged) budget and still fail when the behaviour is absent --
otherwise the fix would have retired the signal (CLAUDE.md: a check is seen to
fail before it is trusted).
"""
import asyncio, importlib.util, os, pathlib, sys, tempfile, time, traceback

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
os.chdir(REPO); sys.path.insert(0, str(REPO))
if not os.environ.get("BRAIN_SPEECH_ONSET_PATH"):
    r = pathlib.Path(tempfile.mkdtemp(prefix="hexapod-onset-"))
    os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(r / "speech-onset.json")
    os.environ["PERCEPTION_SEV_ONSET_PATH"] = str(r / "speech-onset.json")


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec); sys.modules[name] = mod
    spec.loader.exec_module(mod); return mod


def report(label, fn, must_fail=True):
    t0 = time.perf_counter()
    try:
        fn()
        print(f"  {label}: passed" if not must_fail else
              f"  {label}: *** PASSED -- THE RECEIPT IS NOT EARNED ***")
    except BaseException as exc:  # noqa: BLE001
        tb = traceback.extract_tb(exc.__traceback__)[-1]
        print(f"  {label}: FAILED as it must after {(time.perf_counter()-t0)*1000:.0f} ms "
              f"-- {type(exc).__name__} @ {tb.filename.rsplit('/',1)[-1]}:{tb.lineno} "
              f"{(tb.line or '').strip()[:70]}")


# ---------------------------------------------------------------- prefix warm
tpw = load("tpw", "tests/test_prefix_warm.py")
T_WARM = tpw.test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out
print("tests/test_prefix_warm.py::test_the_deferred_warm_is_issued_once_...")
report("control (unmutated, must PASS)", lambda: asyncio.run(T_WARM()), must_fail=False)

from brain.scheduler.hold import SpeechHold
_release = SpeechHold.release
SpeechHold.release = lambda self, why="": None            # M1: the hold never lets go
report("M1 the release does nothing", lambda: asyncio.run(T_WARM()))
SpeechHold.release = _release

_init = tpw.WarmGateway.__init__
def _failing(self, fail=None):
    _init(self, fail=RuntimeError("the engine refused the warm"))
tpw.WarmGateway.__init__ = _failing                        # M2: issued, never ok
report("M2 the warm is issued and fails", lambda: asyncio.run(T_WARM()))
tpw.WarmGateway.__init__ = _init

# ------------------------------------------------------------------- wsclient
tsw = load("tsw", "tests/body/test_shell_wsclient.py")
T_WS = tsw.test_the_link_talks_to_a_real_server_end_to_end
print("\ntests/body/test_shell_wsclient.py::test_the_link_talks_to_a_real_server_end_to_end")
report("control (unmutated, must PASS)", T_WS, must_fail=False)

from body.shell.link import BrainLink
_start = BrainLink.start
def _once(self, *a, **k):
    inner = self._connect
    seen = []
    def connect(*args, **kwargs):
        if seen:                                           # M1: never reconnects
            raise OSError("mutation: the body does not reconnect")
        seen.append(1)
        return inner(*args, **kwargs)
    self._connect = connect
    return _start(self, *a, **k)
BrainLink.start = _once
report("M1 the body never reconnects", T_WS)
BrainLink.start = _start

# ------------------------------------------------------------- voice protocol
tvp = load("tvp", "tests/contract/test_voice_protocol_v1.py")
T_FL = tvp.test_the_flush_hook_speaks_the_clause_the_cutter_is_holding
from brain.gateway_voice.floor import FLOOR
from brain.turn.pacing import PROGRESS, SpeechProgress


def flush_test():
    FLOOR.clear(); PROGRESS.clear()
    try:
        T_FL()
    finally:
        FLOOR.clear(); PROGRESS.clear()


print("\ntests/contract/test_voice_protocol_v1.py::test_the_flush_hook_speaks_the_clause_...")
report("control (unmutated, must PASS)", flush_test, must_fail=False)

_rf = SpeechProgress.request_flush
SpeechProgress.request_flush = lambda self, *, owned=False: True   # M1: says yes, does nothing
report("M1 request_flush releases nothing", flush_test)
SpeechProgress.request_flush = _rf

from brain.gateway_voice.tts import StubTtsEngine
_stream = StubTtsEngine.stream


async def _silent(self, text, instruct=None):            # M2: spoken, not recorded
    async for chunk in _stream(self, text, instruct):
        yield chunk
    self.requests = [r for r in self.requests if r[0] != text]


StubTtsEngine.stream = _silent
report("M2 the released clause never reaches the TTS", flush_test)
StubTtsEngine.stream = _stream
