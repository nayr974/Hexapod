import os
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
os.environ["DEPTHAI_TELEMETRY_URL"] = "http://127.0.0.1:9/"
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", {k: os.environ[k] for k in ("DEPTHAI_TELEMETRY","DEPTHAI_AUTOCALIBRATION")})
import depthai as dai  # no device opened
for m in dir(dai.DeviceBase):
    if any(s in m.lower() for s in ("ir","power","profile","usb","state")) and not m.startswith("_"):
        doc=(getattr(dai.DeviceBase,m).__doc__ or "").strip().replace("\n"," ")[:400]
        print("M",m,"::",doc)
print([m for m in dir(dai) if "ir" in m.lower() or "power" in m.lower()])
print([m for m in dir(dai.node.StereoDepth.PresetMode) if not m.startswith("_")])
print([m for m in dir(dai.node) if not m.startswith("_")])
