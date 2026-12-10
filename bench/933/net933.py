import os
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
os.environ["DEPTHAI_TELEMETRY_URL"] = "http://127.0.0.1:9/"
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", {k: os.environ[k] for k in ("DEPTHAI_TELEMETRY","DEPTHAI_AUTOCALIBRATION")}, flush=True)
# In-memory stats only; classic StereoDepth; emitters set to 0; no calib/OS write.
import time, json, numpy as np, depthai as dai
t = time.time(); devs = dai.Device.getAllAvailableDevices()
print("discovery_s", round(time.time()-t, 2), "n", len(devs))
for d in devs: print("DEV name=%s state=%s protocol=%s platform=%s" % (d.name, d.state, d.protocol, d.platform))
dev = dai.Device(dai.DeviceInfo("192.168.88.4"))
print(json.dumps({"opened_name": dev.getDeviceInfo().name, "protocol": str(dev.getDeviceInfo().protocol), "usb_speed": str(dev.getUsbSpeed())}), flush=True)
p = dai.Pipeline(dev)
L = p.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_B)
R = p.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_C)
for c in (L, R): c.initialControl.setManualExposure(10000, 400)
lo = L.requestOutput((640, 400), type=dai.ImgFrame.Type.GRAY8, fps=30)
ro = R.requestOutput((640, 400), type=dai.ImgFrame.Type.GRAY8, fps=30)
st = p.create(dai.node.StereoDepth); st.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.DEFAULT)
lo.link(st.left); ro.link(st.right)
lq = st.rectifiedLeft.createOutputQueue(maxSize=4, blocking=False)
dq = st.depth.createOutputQueue(maxSize=4, blocking=False)
p.start(); time.sleep(2)
print("IR0", dev.setIrLaserDotProjectorIntensity(0.0), dev.setIrFloodLightIntensity(0.0))
t0 = time.monotonic(); n = 0; lat = []; br = []
while time.monotonic() - t0 < 20:
    d = dq.tryGet(); l = lq.tryGet()
    if l is not None: br.append(float(l.getFrame().mean()))
    if d is not None:
        n += 1; lat.append((dai.Clock.now() - d.getTimestamp()).total_seconds() * 1000)
    if l is None and d is None: time.sleep(0.002)
el = time.monotonic() - t0
print("NET20", json.dumps({"depth_fps": round(n/el, 2), "lat_ms_med": round(float(np.median(lat)), 1), "lat_ms_p95": round(float(np.percentile(lat, 95)), 1), "bright": round(float(np.median(br)), 1)}))
p.stop(); dev.close(); print("CLOSED", dev.isClosed())
