"""M5: a miss answered 404 instead of 200 with `found: false`."""
from brain.console import perception_views as pv
from brain.console.api import ConsoleError
def _404(*a, **k):
    raise ConsoleError(404, "no located object of that class", None)
pv.object_bearing = _404
