"""857: onnxruntime 1.29.0 for a while, network-less, for its telemetry.

Run by bench/857/run_bench.sh inside `docker run --network none` under strace.
Loads bge-small's onnx/model.onnx on the CPU provider and runs it once a second
for BENCH_SECONDS, then exits cleanly (a teardown upload would happen here).
BENCH_API=1 calls `onnxruntime.disable_telemetry_events()` before the first
session (the container's ORT_DISABLE_TELEMETRY is set by the runner).
"""
import os
import sys
import time

import numpy as np

#: BENCH_INPROC=early sets ORT_DISABLE_TELEMETRY in-process BEFORE the import
#: (what brain/perception's `ort_quiet` does); =late sets it after the import
#: and before the first session (an import that came some other way first).
if os.environ.get("BENCH_INPROC") == "early":
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
import onnxruntime as ort  # noqa: E402

if os.environ.get("BENCH_INPROC") == "late":
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"

model = sys.argv[1]
seconds = float(os.environ.get("BENCH_SECONDS", "900"))
if os.environ.get("BENCH_API") == "1":
    ort.disable_telemetry_events()
print("onnxruntime", ort.__version__, "switch", os.environ.get("BENCH_SWITCH"),
      "ORT_DISABLE_TELEMETRY", os.environ.get("ORT_DISABLE_TELEMETRY"),
      "inproc", os.environ.get("BENCH_INPROC"), flush=True)
sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
names = [i.name for i in sess.get_inputs()]
ids = np.array([[101, 1996, 2003, 1037, 3231, 102]], dtype=np.int64)
feed = {n: (ids if n == "input_ids" else np.ones_like(ids) if n == "attention_mask"
            else np.zeros_like(ids)) for n in names}
t0 = time.monotonic()
runs = 0
while time.monotonic() - t0 < seconds:
    sess.run(None, feed)
    runs += 1
    time.sleep(1.0)
print("runs", runs, "seconds", round(time.monotonic() - t0, 1), flush=True)
del sess
