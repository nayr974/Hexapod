"""M7b: the flag reads false but the branch runs anyway -- the constant and
the behaviour disagreeing, which is the failure mode a value-only assertion
would miss."""
from brain.console import perception_views as pv
_real = pv.object_bearing
def _forced(*a, **k):
    k["persons"] = True
    return _real(*a, **k)
pv.object_bearing = _forced
