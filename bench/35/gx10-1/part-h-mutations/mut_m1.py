"""M1: Part H removed -- the roster is never located (task 34's behaviour)."""
from brain.console import perception_views as pv
pv._located_people = lambda snapshot, *, now: []
