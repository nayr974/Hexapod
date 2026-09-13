"""M2: the object branch never matches -- i.e. the person branch goes first."""
from brain.console import perception_views as pv
pv._located_objects = lambda *a, **k: []
