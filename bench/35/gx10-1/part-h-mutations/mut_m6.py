"""M6: a missing ?ref= answered with this API's 422 instead of the old
service's 400."""
from brain.console import api as capi
_real = capi.ConsoleError
class _Mut(_real):
    def __init__(self, status, *a, **k):
        super().__init__(422 if status == 400 else status, *a, **k)
capi.ConsoleError = _Mut
