"""M8: `kind` served unconditionally, i.e. OFF is not task 34's document."""
from brain.console import perception_views as pv
_real = pv.object_bearing
def _always_kind(*a, **k):
    out = _real(*a, **k)
    if out.get("found"):
        out.setdefault("kind", "object")
    return out
pv.object_bearing = _always_kind
