import os
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
os.environ["DEPTHAI_TELEMETRY_URL"] = "http://127.0.0.1:9/"
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", {k: os.environ[k] for k in ("DEPTHAI_TELEMETRY","DEPTHAI_AUTOCALIBRATION")})
import depthai as dai, time
for addr in ("fe80::46a9:2cff:fe30:6496%enP7s7", "fe80::46a9:2cff:fe30:6496"):
    t=time.time()
    try:
        info = dai.DeviceInfo(addr)
        print("DeviceInfo", addr, "protocol", info.protocol, "state", info.state)
        with dai.Device(info) as dev:
            print("OPENED", dev.getDeviceName(), dev.getPlatformAsString())
    except Exception as e:
        print("FAIL", addr, type(e).__name__, str(e)[:200], round(time.time()-t,1), "s")
