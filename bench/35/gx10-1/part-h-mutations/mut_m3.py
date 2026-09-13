"""M3: the DETECTOR's alias table applied to the person fold as well, so
`[LOOK:screen]` reaches a person called Laptop."""
from brain.console import perception_views as pv
def _aliased(value):
    base = pv._NORMALISE_RE.sub("_", str(value or "").strip().lower()).strip("_")
    return pv.OBJECT_CLASS_ALIASES.get(base, base)
pv._normalise_token = _aliased
