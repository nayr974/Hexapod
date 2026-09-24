"""Drive the three intermittents in-process, with the box's condition on
every single run (task 97 Part C's rule: a pass rate with no condition beside
it is not evidence).

Each run records: pass/fail, the exception if any, wall ms, the minor-fault
delta of the test body, the user/system rusage split, the memcpy GB/s and the
GPU utilisation/power before and after.
"""
import asyncio, importlib.util, os, pathlib, resource, subprocess, sys, time, traceback

REPO = pathlib.Path("/home/ryan/Repos/Hexapod")
os.chdir(REPO)
sys.path.insert(0, str(REPO))
# the conftest wiring the suite does before any module is imported
import tempfile
if not os.environ.get("BRAIN_SPEECH_ONSET_PATH"):
    _root = pathlib.Path(tempfile.mkdtemp(prefix="hexapod-onset-"))
    os.environ["BRAIN_SPEECH_ONSET_PATH"] = str(_root / "speech-onset.json")
    os.environ["PERCEPTION_SEV_ONSET_PATH"] = str(_root / "speech-onset.json")

N = 16 << 20
_s, _d = bytearray(N), bytearray(N)
_vs, _vd = memoryview(_s), memoryview(_d)
_vd[:] = _vs


def gbps(reps=3):
    t0 = time.perf_counter()
    for _ in range(reps):
        _vd[:] = _vs
    dt = time.perf_counter() - t0
    return (reps * N) / dt / 1e9


def gpu():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,power.draw",
                            "--format=csv,noheader,nounits"], capture_output=True,
                           text=True, timeout=5, check=True)
        return r.stdout.strip().replace(", ", "/")
    except Exception:
        return "?"


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, (pathlib.Path(os.environ["DRIVE_ROOT"]) / rel.rsplit("/",1)[-1]) if os.environ.get("DRIVE_ROOT") else (REPO / rel))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


MODS = {}


def warm():
    m = MODS.setdefault("warm", load("tpw", "tests/test_prefix_warm.py"))
    asyncio.run(m.test_the_deferred_warm_is_issued_once_when_the_last_chunk_is_out())


def wsc():
    m = MODS.setdefault("wsc", load("tsw", "tests/body/test_shell_wsclient.py"))
    m.test_the_link_talks_to_a_real_server_end_to_end()


def flush():
    m = MODS.setdefault("flush", load("tvp", "tests/contract/test_voice_protocol_v1.py"))
    from brain.gateway_voice.floor import FLOOR
    FLOOR.clear()
    try:
        m.test_the_flush_hook_speaks_the_clause_the_cutter_is_holding()
    finally:
        FLOOR.clear()


TESTS = {"warm": warm, "wsc": wsc, "flush": flush}


def main():
    which = sys.argv[1]
    reps = int(sys.argv[2])
    fn = TESTS[which]
    out = open(sys.argv[3], "a", buffering=1) if len(sys.argv) > 3 else sys.stdout
    gap = float(os.environ.get("DRIVE_GAP", "0"))
    fn()  # once outside the record: imports, first-touch, module-level state
    for i in range(reps):
        b0, g0 = gbps(), gpu()
        r0 = resource.getrusage(resource.RUSAGE_SELF)
        t0 = time.perf_counter()
        err = ""
        try:
            fn()
            ok = True
        except BaseException as exc:  # noqa: BLE001
            ok = False
            tb = traceback.extract_tb(exc.__traceback__)
            last = tb[-1] if tb else None
            where = f"{last.filename.rsplit(chr(47),1)[-1]}:{last.lineno} {last.line}" if last else "?"
            err = ("".join(traceback.format_exception_only(type(exc), exc)).strip()
                   .replace(chr(10), " | ")[:200]) + " @@ " + where
        dt = time.perf_counter() - t0
        r1 = resource.getrusage(resource.RUSAGE_SELF)
        b1, g1 = gbps(), gpu()
        out.write(f"{time.time():.3f}\t{which}\t{i}\t{'PASS' if ok else 'FAIL'}\t"
                  f"{dt*1000:.1f}\t{r1.ru_minflt - r0.ru_minflt}\t"
                  f"{(r1.ru_utime-r0.ru_utime)*1000:.1f}\t{(r1.ru_stime-r0.ru_stime)*1000:.1f}\t"
                  f"{b0:.1f}\t{b1:.1f}\t{g0}\t{g1}\t{err}\n")
        out.flush()
        if gap: time.sleep(gap)


main()
