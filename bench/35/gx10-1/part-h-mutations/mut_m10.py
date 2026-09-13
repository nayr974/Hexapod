"""M10: the `persons=` override ignored, so a harness cannot hold both states."""
from brain.console import perception_views as pv
_real = pv.object_bearing
def _drop(*a, **k):
    k.pop("persons", None)
    return _real(*a, **k)
pv.object_bearing = _drop
