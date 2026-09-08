# Read-only: parse /etc/netplan the way `netplan try` does, but decode the
# library's error message with backslashreplace so the real error is shown
# instead of a UnicodeDecodeError. Writes nothing.
import netplan._utils as u
from netplan._utils import ffi
def _safe(function):
    size = 16
    while size < 1048576:
        buf = ffi.new('char[]', size)
        code = function(buf)
        if code == -2:
            size *= 2
            continue
        raw = ffi.string(buf)
        return raw.decode('utf-8', 'backslashreplace') + "  [raw len %d]" % len(raw)
u._string_realloc_call_no_error = _safe
import netplan
p = netplan.Parser()
try:
    import sys; p.load_yaml_hierarchy(sys.argv[1] if len(sys.argv)>1 else '/')
except Exception as e:
    print(type(e).__name__, "->", e)
else:
    print("hierarchy parses OK (the crash is elsewhere in `try`)")
