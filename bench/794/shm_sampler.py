# Samples the store's WAL index (the -shm file, read only, no lock taken) every 0.25 s for N seconds:
# mxFrame (frames in the WAL), nBackfill (frames checkpointed into the db), the five read marks.
# Prints one line per change: utc mxFrame nBackfill readmarks io_some_avg10. Run on gx10-1: python3 -I - N
import struct, sys, time, datetime as dt
SHM = "/home/ryan/.local/share/hexapod/hexapod.db-shm"
N = float(sys.argv[1]) if len(sys.argv) > 1 else 1500
end = time.time() + N; last = None
while time.time() < end:
    with open(SHM, "rb") as f:
        b = f.read(136)
    mx, = struct.unpack_from("<I", b, 16)
    nbf, = struct.unpack_from("<I", b, 96)
    rm = struct.unpack_from("<5I", b, 100)
    cur = (mx, nbf, rm)
    if cur != last:
        io = open("/proc/pressure/io").readline().split()[1]
        print(dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S.%f")[:-3], mx, nbf, " ".join(str(x) for x in rm), io, flush=True)
        last = cur
    time.sleep(0.25)
