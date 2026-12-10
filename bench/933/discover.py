import os
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
os.environ["DEPTHAI_TELEMETRY_URL"] = "http://127.0.0.1:9/"
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", {k: os.environ[k] for k in ("DEPTHAI_TELEMETRY","DEPTHAI_AUTOCALIBRATION")})
import time, depthai as dai
print("depthai", dai.__version__)
t=time.time()
devs = dai.Device.getAllAvailableDevices()
print("discovery_s", round(time.time()-t,2), "n", len(devs))
for d in devs:
    print("DEV name=%s state=%s protocol=%s platform=%s status=%s" % (d.name, d.state, d.protocol, d.platform, d.status))
    for a in ("getDeviceId",):
        pass
# no device opened here
try:
    allc = dai.Device.getAllConnectedDevices()
    print("connected_n", len(allc))
except Exception as e: print("connected_err", e)
