import sys, time, tempfile, os
sys.path[:0] = [f"/home/ryan/Repos/Hexapod/{p}/src" for p in ("brain","perception","mind","body")]
from brain.store.store import Store
from brain.context.views import RenderedViews
def io():
    d = dict(l.split(": ") for l in open("/proc/self/io").read().splitlines())
    return int(d["rchar"]), int(d["syscr"])
s = Store.open_read_only(os.path.expanduser("~/.local/share/hexapod/hexapod.db"))
d = tempfile.mkdtemp(prefix="v393-")
v = RenderedViews.for_store(s, d)
for i in range(4):
    r0, c0 = io(); t0 = time.perf_counter(); cpu0 = time.process_time()
    v.render_all()
    t1 = time.perf_counter(); cpu1 = time.process_time(); r1, c1 = io()
    print(f"render_all wall {1000*(t1-t0):.1f} ms cpu {1000*(cpu1-cpu0):.1f} ms read {(r1-r0)/1e6:.1f} MB syscr {c1-c0}")
import shutil; shutil.rmtree(d)
