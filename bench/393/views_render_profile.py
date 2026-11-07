import sys, time, tempfile, os, cProfile, pstats, io as _io
sys.path[:0] = [f"/home/ryan/Repos/Hexapod/{p}/src" for p in ("brain","perception","mind","body")]
from brain.store.store import Store
from brain.context.views import RenderedViews
s = Store.open_read_only(os.path.expanduser("~/.local/share/hexapod/hexapod.db"))
d = tempfile.mkdtemp(prefix="v393-")
v = RenderedViews.for_store(s, d)
v.render_all()
for name in ("_state", "_entities", "_self_rows", "_render_mind", "_provisional"):
    f = getattr(v, name)
    t0 = time.perf_counter()
    try:
        if name == "_state": f("room_now")
        elif name in ("_render_mind", "_provisional"): f(time.time())
        else: f()
    except Exception as e: print(name, "raised", e)
    print(f"{name:14s} {1000*(time.perf_counter()-t0):7.1f} ms")
pr = cProfile.Profile(); pr.enable(); v.render_all(); pr.disable()
out = _io.StringIO(); pstats.Stats(pr, stream=out).sort_stats("cumulative").print_stats(25); print(out.getvalue()[:6000])
import shutil; shutil.rmtree(d)
