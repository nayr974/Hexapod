import os, sys
MODE = sys.argv[1]           # import | net | usb
SW = sys.argv[2]             # new | old
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
NEW = {"DEPTHAI_TELEMETRY_URL": "http://127.0.0.1:9/",
       "DEPTHAI_DISABLE_STARTUP_NOTIFICATIONS": "1",
       "DEPTHAI_STARTUP_NOTIFICATIONS_URL": "http://127.0.0.1:9/",
       "DEPTHAI_DISABLE_FEEDBACK": "1",
       "DEPTHAI_DISABLE_CRASHDUMP_COLLECTION": "1",
       "DEPTHAI_ZOO_INTERNET_CHECK": "0",
       "DEPTHAI_HUB_EVENTS_BASE_URL": "http://127.0.0.1:9"}
if SW == "new":
    os.environ.update(NEW)
    for k, v in NEW.items(): assert os.environ[k] == v
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", SW, {k: os.environ.get(k) for k in ["DEPTHAI_TELEMETRY", "DEPTHAI_AUTOCALIBRATION"] + list(NEW)}, flush=True)
import time, json, numpy as np, depthai as dai
print("imported", dai.__version__, flush=True)
if MODE == "import":
    time.sleep(5); sys.exit(0)
if MODE == "net":
    info = dai.DeviceInfo("192.168.88.4")
else:
    us = [d for d in dai.Device.getAllAvailableDevices() if d.protocol == dai.XLinkProtocol.X_LINK_USB_EP]
    assert us, "no USB device"; info = us[0]
dev = dai.Device(info)
print("opened", dev.getDeviceInfo().name, str(dev.getDeviceInfo().protocol), flush=True)
p = dai.Pipeline(dev)
L = p.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_B)
R = p.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_C)
lo = L.requestOutput((640, 400), type=dai.ImgFrame.Type.GRAY8, fps=30)
ro = R.requestOutput((640, 400), type=dai.ImgFrame.Type.GRAY8, fps=30)
st = p.create(dai.node.StereoDepth); st.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.DEFAULT)
lo.link(st.left); ro.link(st.right)
dq = st.depth.createOutputQueue(maxSize=4, blocking=False)
p.start()
print("IR0", dev.setIrLaserDotProjectorIntensity(0.0), dev.setIrFloodLightIntensity(0.0))
t0 = time.monotonic(); n = 0; lat = []
while time.monotonic() - t0 < 10:
    d = dq.tryGet()
    if d is None: time.sleep(0.002); continue
    n += 1; lat.append((dai.Clock.now() - d.getTimestamp()).total_seconds() * 1000)
print("RUN", json.dumps({"fps": round(n / (time.monotonic() - t0), 1), "lat_med": round(float(np.median(lat)), 1)}))
p.stop(); dev.close(); print("CLOSED", dev.isClosed())
