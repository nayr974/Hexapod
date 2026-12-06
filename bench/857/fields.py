"""858 for 857: every field name in a bench 1DS store, one example value each,
and a search of every payload for named sensitive values.

    python3 bench/857/fields.py <store dir> [--hostname H] [--machine-id-file F]

Reads a COPY of <store dir>/onnxruntime.db* (sqlite mode=ro). The payload is
Bond compact binary (1DS Common Schema). The `custom` data map's entries are
<len><name> then a value: 'i' <len><string> or '0' <zigzag varint>. The envelope
(ext.*) fields are positional, so they are listed as the strings they carry,
labelled by what they look like. Identifiers (GUIDs, o:/c: ids) are withheld.
"""
import argparse
import collections
import hashlib
import os
import re
import shutil
import sqlite3
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument("store")
ap.add_argument("--hostname", default="")
ap.add_argument("--machine-id-file", default="")
a = ap.parse_args()
tmp = tempfile.mkdtemp()
for f in os.listdir(a.store):
    if f.startswith("onnxruntime.db"):
        shutil.copy(os.path.join(a.store, f), tmp)
c = sqlite3.connect(f"file:{os.path.join(tmp, 'onnxruntime.db')}?mode=ro", uri=True)
rows = [r[0] for r in c.execute("select payload from events")]
c.close()
shutil.rmtree(tmp)


def varint(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return v, i


ID = re.compile(r"^([oc]:[0-9A-Fa-f]{16,}"
                r"|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$")
NAME = re.compile(rb"^[A-Za-z][A-Za-z0-9_.]{2,60}$")
fields = collections.OrderedDict()   # (event, name) -> example
events = collections.Counter()
envelope = collections.OrderedDict()
for p in rows:
    ev = re.findall(rb"[\x20-\x7e]{4,}", p)[1].decode().rstrip("qi")
    events[ev] += 1
    k = p.find(b"\x06custom")
    head, body = (p[:k], p[k + 7:]) if k >= 0 else (p, b"")
    for s in re.findall(rb"[\x20-\x7e]{4,}", head)[2:]:
        t = s.decode()
        t2 = t[1:] if t[:1] in "I)" and len(t) > 30 else t
        lab = ("device id (c:)" if t2.startswith("c:") or "c:" in t[:4] else
               "tenant (o:)" if t2.startswith('"o:') or t2.startswith("o:") else
               "os version" if re.match(r"^\d+\.\d+", t) and "LTS" not in t else
               "os name" if "LTS" in t else "app id (executable path)" if "/" in t else
               "sdk version + install/session ids" if t.startswith("EVT-") else "id")
        envelope.setdefault(lab, "<id withheld>" if lab in ("device id (c:)", "tenant (o:)", "id")
                            or "-" in t and "EVT" in t else t.lstrip(")"))
    i = 0
    while i < len(body):
        n = body[i]
        if 3 <= n <= 60 and i + 1 + n < len(body) and NAME.match(body[i + 1:i + 1 + n]):
            name = body[i + 1:i + 1 + n].decode()
            j = i + 1 + n
            tag = body[j:j + 1]
            if tag == b"i":
                ln, j2 = varint(body, j + 1)
                val = body[j2:j2 + ln].decode("utf-8", "replace")
                i = j2 + ln
                val = "<id withheld>" if ID.match(val) else val[:70]
            elif tag == b"0":
                #: a number; its encoding is not decoded here, so no value is shown
                i = j + 1
                val = "<number>"
            else:
                i += 1
                continue
            fields.setdefault((ev, name), val)
            continue
        i += 1

print(f"# {len(rows)} events: " + ", ".join(f"{e} {n}" for e, n in events.most_common()))
print("# envelope (Common Schema ext, positional; labels by shape):")
for k, v in envelope.items():
    print(f"  {k}: {v}")
print("# custom fields: event.field = example")
for (ev, name), val in fields.items():
    print(f"  {ev}.{name} = {val}")
blob = b"".join(rows)
low = blob.lower()
checks = {"username 'ryan'": [b"ryan"], "home path '/home/'": [b"/home/"],
          "model file name 'model.onnx'": [b"model.onnx"],
          "model path or repo ('bge', 'huggingface', 'snapshots')":
              [b"bge", b"huggingface", b"snapshots"],
          "the command line (the script 'ort_bench', '/bench/')": [b"ort_bench", b"/bench/"],
          "the model's input (token ids 1996/2003/3231 as text)": [b"1996", b"3231"]}
if a.hostname:
    h = a.hostname.encode()
    #: the line `echo $(blkid; hostname)` prints when blkid prints nothing
    hs = [h, h + b"\n", b" " + h, b" " + h + b"\n"]
    checks["hostname, or md5/sha1/sha256 of the blkid+hostname line"] = [h] + [
        x(y).hexdigest().encode() for y in hs for x in (hashlib.md5, hashlib.sha1, hashlib.sha256)]
if a.machine_id_file:
    m = open(a.machine_id_file, "rb").read().strip()
    cands = [m, m + b"\n"]
    checks["machine-id or md5/sha1/sha256 of it"] = [m] + [
        x(y).hexdigest().encode() for y in cands
        for x in (hashlib.md5, hashlib.sha1, hashlib.sha256)]
devf = os.path.join(a.store, "deviceid")
if os.path.exists(devf):
    d = open(devf, "rb").read().strip()
    checks["the deviceid file's value, or md5/sha1/sha256 of it"] = [d] + [
        x(d).hexdigest().encode() for x in (hashlib.md5, hashlib.sha1, hashlib.sha256)]
print("# search of every payload (case-insensitive hex):")
for k, needles in checks.items():
    hit = any(n.lower() in low for n in needles)
    print(f"  {k}: {'FOUND' if hit else 'not found'}")
