"""Attribute the detect-stage regression under the nvJPEG decoder: where the
device->host round trip's milliseconds actually go. Not a Part C measurement."""
import statistics, time
import numpy as np, cv2
from nvidia import nvimgcodec

frame = open('/home/ryan/bench-archive/31/frame-b1.jpg','rb').read()
dec = nvimgcodec.Decoder()
img = dec.decode(frame)                      # warm
def p50(f, n=30):
    ts=[]
    for _ in range(n):
        t=time.perf_counter(); f(); ts.append((time.perf_counter()-t)*1000)
    return round(statistics.median(ts),3)

print("decode           ", p50(lambda: dec.decode(frame)))
print("decode+.cpu()    ", p50(lambda: np.asarray(dec.decode(frame).cpu())))
host = np.asarray(dec.decode(frame).cpu())
print("host shape", host.shape, host.dtype)
print("numpy [:,:,::-1] ", p50(lambda: np.ascontiguousarray(host[:, :, ::-1])))
print("cv2.cvtColor     ", p50(lambda: cv2.cvtColor(host, cv2.COLOR_RGB2BGR)))
