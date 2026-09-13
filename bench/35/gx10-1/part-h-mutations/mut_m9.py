"""M9: `kind` never served, i.e. ON does not announce which branch answered."""
from brain.console import perception_views as pv
_real = pv.object_bearing
def _no_kind(*a, **k):
    out = _real(*a, **k)
    out.pop("kind", None)
    return out
pv.object_bearing = _no_kind
