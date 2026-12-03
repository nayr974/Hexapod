"""Brief 744 (from 704) host side: drop one job file for the bench driver and wait for its
result. usage: python3 -I job.py <scratch> <name> '<json spec>' [timeout_s]"""
import json, os, sys, time
S, name, spec = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
to = float(sys.argv[4]) if len(sys.argv) > 4 else 1800
res = f"{S}/out/res/{name}.json"
if os.path.exists(res):
    os.remove(res)
tmp = f"{S}/out/cmd/.{name}.tmp"
json.dump(spec, open(tmp, "w"))
os.rename(tmp, f"{S}/out/cmd/{name}.json")
t = time.time()
while not os.path.exists(res):
    if time.time() - t > to:
        sys.exit(f"timeout waiting for {name}")
    time.sleep(0.5)
r = json.load(open(res))
print(json.dumps({k: v for k, v in r.items() if k not in ("steps", "rows", "codec", "table")})[:3000])
