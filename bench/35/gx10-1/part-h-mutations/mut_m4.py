"""M4: a roster row with no bearing falls back to 0.0 instead of refusing."""
from brain.console import perception_views as pv
_real = pv._located_people
def _lax(snapshot, *, now):
    rows = [dict(r) for r in ((snapshot or {}).get("roster") or []) if isinstance(r, dict)]
    for r in rows:
        r.setdefault("bearing_rad", None)
        if r.get("bearing_rad") is None:
            r["bearing_rad"] = 0.0
    return _real({"roster": rows}, now=now)
pv._located_people = _lax
