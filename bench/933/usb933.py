import os
os.environ["DEPTHAI_TELEMETRY"] = "0"
os.environ["DEPTHAI_AUTOCALIBRATION"] = "OFF"
os.environ["DEPTHAI_TELEMETRY_URL"] = "http://127.0.0.1:9/"
assert os.environ["DEPTHAI_TELEMETRY"] == "0"
assert os.environ["DEPTHAI_AUTOCALIBRATION"] == "OFF"
print("GUARDS", {k: os.environ[k] for k in ("DEPTHAI_TELEMETRY","DEPTHAI_AUTOCALIBRATION")}, flush=True)
# In-memory stats only; no frame is written, shown or sent. StereoDepth (classic) only; no NeuralDepth; no calib/OS write.
import time, json, numpy as np, depthai as dai
INT = 0.5  # depthai_cli stress_test default dot/flood intensity
logs = []
dev = dai.Device()
dev.addLogCallback(lambda m: logs.append(f"[{m.level}] {m.payload}".strip()))
print(json.dumps({"platform": dev.getPlatformAsString(), "usb_speed": str(dev.getUsbSpeed()),
                  "ir_drivers": [list(map(str, d)) for d in dev.getIrDrivers()]}), flush=True)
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
p.start()
def collect(sec):
    t0 = time.monotonic(); n = 0; lat = []; br = []; fill = []; floor = []
    while time.monotonic() - t0 < sec:
        d = dq.tryGet(); l = lq.tryGet()
        if l is not None:
            br.append(float(l.getFrame().mean()))
        if d is not None:
            n += 1
            lat.append((dai.Clock.now() - d.getTimestamp()).total_seconds() * 1000)
            a = d.getFrame(); v = a[a > 0]
            fill.append(v.size / a.size); floor.append(float(np.percentile(v, 1)) if v.size else 0.0)
        if l is None and d is None: time.sleep(0.002)
    el = time.monotonic() - t0
    f = lambda x: round(float(np.median(x)), 3) if x else None
    return {"depth_fps": round(n / el, 2), "lat_ms_med": f(lat), "lat_ms_p95": round(float(np.percentile(lat, 95)), 1) if lat else None,
            "bright": f(br), "fill": f(fill), "floor_p1_mm": f(floor)}
def setir(dot, flood):
    return dev.setIrLaserDotProjectorIntensity(dot), dev.setIrFloodLightIntensity(flood)
time.sleep(2); print("IR0", setir(0.0, 0.0)); collect(1)
print("STREAM20", json.dumps(collect(20)), flush=True)
print("OFF_A", json.dumps(collect(3)))
print("DOT_SET", setir(INT, 0.0)); time.sleep(0.5); print("DOT_ON", json.dumps(collect(4)))
print("DOT_OFF_SET", setir(0.0, 0.0)); time.sleep(0.5); print("OFF_B", json.dumps(collect(3)))
print("FLOOD_SET", setir(0.0, INT)); time.sleep(0.5); print("FLOOD_ON", json.dumps(collect(4)))
print("BOTH0_SET", setir(0.0, 0.0)); time.sleep(0.5); print("DARK", json.dumps(collect(3)))
p.stop(); dev.close()
print("CLOSED", dev.isClosed())
print("N_LOGS", len(logs))
for x in logs:
    if any(k in x.lower() for k in ("ir ", "power", "profile", "flood", "dot", "laser", "warn", "error")): print("LOG", x[:240])
