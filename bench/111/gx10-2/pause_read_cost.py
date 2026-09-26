"""Task 111 D.7: does moving the pause file off tmpfs cost anything to read?

The reader re-reads it on EVERY tick, and `PauseState.read_us` is measured by
the reader itself, so the claim is checkable rather than asserted. Both
locations, same file contents, after a warm-up read so the comparison is
page-cache against page-cache -- which is the honest comparison, because the
tick's read is never the first one.
"""
import os, statistics, sys, tempfile

sys.path.insert(0, "perception/src")
from perception.sev import PauseReader, set_pause  # noqa: E402

N = 2000
out = {}
for label, base in (
    ("tmpfs  ($XDG_RUNTIME_DIR)", os.environ.get("XDG_RUNTIME_DIR", "/dev/shm")),
    ("nvme   (~/.local/state)", os.path.expanduser("~/.local/state")),
):
    d = tempfile.mkdtemp(prefix="d7-", dir=base)
    path = os.path.join(d, "sev-pause")
    set_pause(True, path=path, why="d7 measurement", for_s=600)
    r = PauseReader(path)
    for _ in range(50):
        r.read()                      # warm the cache; the tick is never first
    us = []
    for _ in range(N):
        us.append(r.read().read_us)
    out[label] = us
    os.unlink(path)
    os.rmdir(d)

print(f"{N} reads each, read_us as the reader measures it:\n")
print(f"{'where':28} {'p50':>8} {'p90':>8} {'max':>8}")
for label, us in out.items():
    us.sort()
    print(f"{label:28} {statistics.median(us):8.2f} "
          f"{us[int(0.9 * len(us))]:8.2f} {us[-1]:8.2f}")
