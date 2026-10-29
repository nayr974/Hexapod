# marker: 290 step 4 gx10-1 DRY RUN of the probe's token persistence (this agent).
# The token VALUE is never printed; only the source, the boolean and the mode.
from __future__ import annotations
import importlib.util, json, os, pathlib, stat, sys

WT = pathlib.Path("/home/ryan/b290s4/wt")
for p in ("brain/src", "mind/src", "perception/src", "body/src"):
    sys.path.insert(0, str(WT / p))
spec = importlib.util.spec_from_file_location(
    "probe_play_walk", WT / "bench/290/gx10-1/probe_play_walk.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
import brain
assert brain.__file__.startswith(str(WT) + "/")

S = pathlib.Path("/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/290-step4")
TOK = S / "fake-roon-probe-token"
if TOK.exists():
    TOK.unlink()
mod.PROBE_TOKEN_PATH = TOK
mod.read_probe_token.__defaults__ = (TOK,)
mod.write_probe_token.__defaults__ = (TOK,)

from brain.integrations.roon import MUSIC_ZONE_KEY, ZONE_DEFAULT
from brain.integrations.secrets import load_integration_env
WANTED = load_integration_env().get(MUSIC_ZONE_KEY) or ZONE_DEFAULT  # never printed
SECRET = "t0k3n-from-the-core-DO-NOT-PRINT"
handed = []

class Api:
    def __init__(self, token):
        handed.append(token)
        self.ready = True
        self.token = SECRET
        self.zones = {"z1": {"display_name": WANTED, "state": "stopped",
                             "now_playing": {}, "outputs": []}}
    def browse_browse(self, opts):
        return {"list": {"title": "x", "count": 0, "level": 0, "hint": ""}}
    def browse_load(self, opts):
        return {"items": [], "list": {"title": "x", "count": 0, "level": 0,
                                      "hint": ""}}
    def stop(self):
        pass

def run(tag, outdir):
    mod.API_FACTORY = lambda appinfo, token, h, p: Api(token)
    rc = mod.main(["--out", str(outdir), "--wait-seconds", "1"])
    rec = json.loads((pathlib.Path(outdir) / "probe_play_walk.json").read_text())
    print(f"{tag}: rc={rc} token_source={rec['token_source']!r} "
          f"token_written={rec.get('token_written')} "
          f"token_path={rec.get('token_path')}")
    body = json.dumps(rec)
    assert SECRET not in body, "THE TOKEN VALUE REACHED THE RECORD"
    return rec

print("--- run 1: no token file (the first run, a click is needed) ---")
r1 = run("run1", S / "tok_1")
assert handed[-1] is None, f"factory was handed {handed[-1]!r}, expected None"
assert r1["token_source"] == "pairing (no token)"
assert r1["token_written"] is True
m = stat.S_IMODE(TOK.stat().st_mode)
print(f"  token file mode = {oct(m)} (0o600 required), bytes={TOK.stat().st_size}")
assert m == 0o600, oct(m)
print("--- run 2: the file is there (one click must last) ---")
r2 = run("run2", S / "tok_2")
assert handed[-1] == SECRET, "the persisted token was NOT passed to the factory"
assert r2["token_source"] == "file"
print("  factory was handed the persisted token: True (value not printed)")
print("--- the negative control: a blank file is not a token ---")
TOK.write_text("   \n")
assert mod.read_probe_token(TOK) is None
assert mod.write_probe_token("", TOK) is False
assert mod.write_probe_token(None, TOK) is False
print("  a blank/absent token reads None and is never written: True")
TOK.unlink()
print("\nTOKEN DRY RUN OK, 0 failures: 2 runs + 3 negative controls; the value "
      "never reached stdout or the record.")
