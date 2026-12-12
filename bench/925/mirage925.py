"""BRIEF 925: Cactus-Compute/mirage on the yardstick (runs ONLY in the sandbox,
`sh bench/925/run925.sh <tag> mirage925.py <mode> ...`: --network none, strace).

The package is cactus-compute 4.3.1 (its wheel's files at /pkg), the engine
libcactus.so 4.2.2 for manylinux2014_aarch64 (/engine, CACTUS_LIB_PATH), the
weights mirage.cact at the package's own pin (/weights, CACTUS_MIRAGE_WEIGHTS).
With both overrides set the package never calls `fetch` (no hf_hub_download, no
`_register_download`) and the Mirage path never calls `_telemetry.track`;
CACTUS_TELEMETRY=0 is set as well.

INPUT: the bytes the gist sends (prep925.py: `downscale_jpeg`, 640 px, q85),
decoded to RGB by the package's own `_image`.

FIXED BEFORE ANY SCORED RUN (decision 371: nothing fitted to his sample).
Mirage takes no free-text instruction: `describe()` (its default sections) and
`extract(form)` (ordered fields: enum, bounded integer, text). So the gist's
instruction is carried as far as that interface allows, its words unchanged:
  - the one-line description: `describe()` with no options, its scene text;
  - the closed lines: one form, the gist's own three field names, in its order,
    each field's `description` the gist's own words for it:
      people_in_frame: integer 0..9   ("how many people are in the frame")
      activity: enum, the gist's seven  ("one of idle, desk, ..., unknown")
      interruptible: enum 0.0, 0.1 .. 1.0 (the gist's line verbatim)
    then the same bins as 787: free >= 0.67, occupied <= 0.33, else partly;
    people 0/1/2+; activity as said (`unknown` scored wrong). A field whose
    `value` is null (the engine's abstain, "-", won) is NO ANSWER, scored wrong.
  The probe (one frame) showed the engine accepts a field `description` and
  that it changes nothing (identical probabilities with and without), so the
  scored run uses the form WITH the gist's words.

Modes:
  probe <id>            one frame: describe() raw and the form, printed
  run <threads> <out>   every item, then the black and darkened frames
"""
import json
import os
import resource
import sys
import time

sys.path.insert(0, "/pkg")

T_IMPORT0 = time.perf_counter()
import cactus  # noqa: E402
from cactus.agent import mirage as _m  # noqa: E402

ACTIVITIES = ["idle", "desk", "eating", "talking", "moving", "resting", "unknown"]
INTER_LINE = ("a number from 0 to 1, how free the person looks to be interrupted right now "
              "(1 is free, 0 is deeply occupied)")
FORM_DESC = {
    "people_in_frame": {"type": "integer", "minimum": 0, "maximum": 9,
                        "description": "how many people are in the frame"},
    "activity": {"enum": ACTIVITIES,
                 "description": "one of idle, desk, eating, talking, moving, resting, unknown"},
    "interruptible": {"enum": [round(i / 10, 1) for i in range(11)], "description": INTER_LINE},
}
FORM_BARE = {k: {kk: vv for kk, vv in v.items() if kk != "description"}
             for k, v in FORM_DESC.items()}
ITEMS = "/out/items925.json"
G640 = "/frames/g640"


def rss_kb(field="VmRSS"):
    for line in open("/proc/self/status"):
        if line.startswith(field + ":"):
            return int(line.split()[1])
    return None


def inter_bin(x):
    if x is None:
        return None
    x = float(x)
    return "free" if x >= 0.67 else "occupied" if x <= 0.33 else "partly"


def people(v):
    if v is None:
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return "2+" if n >= 2 else str(n)


def scene_text(d):
    """The one-line description from describe()'s default output. Mirage writes
    no sentence (the probe: `scene` is {setting, lighting, atmosphere}, then
    `objects`, `regions`, `events`), so the line is built mechanically, fixed
    before the scored run: "scene: <setting>, <lighting>, <atmosphere>;
    objects: <names>; regions: <names>; events: <names or texts>"."""
    if not isinstance(d, dict):
        return None
    sc = d.get("scene") if isinstance(d.get("scene"), dict) else {}
    parts = ["scene: " + ", ".join(str(v) for v in sc.values())]
    for key in ("objects", "regions", "events"):
        names = []
        for o in d.get(key) or []:
            if isinstance(o, dict):
                names.append(str(o.get("name") or o.get("text") or o.get("description") or o))
            else:
                names.append(str(o))
        parts.append(f"{key}: " + (", ".join(names) if names else "none"))
    return "; ".join(parts)


def form_values(r):
    """extract()'s answer: a dict of field -> value, possibly nested."""
    if isinstance(r, dict) and isinstance(r.get("form"), dict):
        r = r["form"]
    out = {}
    for k in FORM_DESC:
        v = r.get(k) if isinstance(r, dict) else None
        if isinstance(v, dict):
            probs = v.get("probabilities") or {}
            ranked = sorted(((p, c) for c, p in probs.items() if c != "-"), reverse=True)
            out[k + ":best"] = [ranked[0][1], round(ranked[0][0], 3)] if ranked else None
            out[k + ":abstain"] = round(probs["-"], 3) if "-" in probs else None
            v = v.get("value", v.get("answer"))
        out[k] = v
    return out


def probe(cid):
    m = cactus.Mirage()
    jpg = open(f"{G640}/{cid}.jpg", "rb").read()
    print("DESCRIBE", json.dumps(m.describe(jpg))[:3000])
    for name, form in (("desc", FORM_DESC), ("bare", FORM_BARE)):
        try:
            print("FORM", name, json.dumps(m.extract(jpg, form))[:1500])
        except Exception as e:  # noqa: BLE001
            print("FORM", name, "ERROR", type(e).__name__, str(e)[:300])


def one(m, form, img, **kw):
    t0 = time.perf_counter()
    d = m.describe(img, **kw)
    t1 = time.perf_counter()
    f = m.extract(img, form, **kw)
    t2 = time.perf_counter()
    v = form_values(f)
    return {"people": people(v["people_in_frame"]), "doing": v["activity"],
            "interruptible": inter_bin(v["interruptible"]) if v["interruptible"] is not None else None,
            "inter_raw": v["interruptible"], "description": scene_text(d),
            # SECONDARY, not the score: the engine's `value` is null when its
            # abstain mass ("-") wins; these say what it would have picked.
            "doing_best": v.get("activity:best"), "doing_abstain": v.get("activity:abstain"),
            "people_best": v.get("people_in_frame:best"),
            "inter_best": v.get("interruptible:best"),
            "describe_ms": round((t1 - t0) * 1000, 1), "form_ms": round((t2 - t1) * 1000, 1)}


def run(threads, out, form_name, limit=None):
    from PIL import Image, ImageEnhance
    form = FORM_DESC if form_name == "desc" else FORM_BARE
    cactus.set_threads(threads)
    rss0 = rss_kb()
    t0 = time.perf_counter()
    m = cactus.Mirage()
    load_ms = (time.perf_counter() - t0) * 1000
    rss_loaded = rss_kb()
    items = json.load(open(ITEMS))[:limit]
    with open(out, "w") as fo:
        for it in items:
            jpg = open(f"{G640}/{it['clip']}.jpg", "rb").read()
            row = {"arm": "mirage", "clip": it["clip"], "kind": it["kind"], "error": None}
            try:
                row.update(one(m, form, jpg))
            except Exception as e:  # noqa: BLE001
                row["error"] = f"{type(e).__name__}: {str(e)[:250]}"
            fo.write(json.dumps(row) + "\n")
            fo.flush()
        # the dark frame and the black frame, made in memory only
        import io
        black = Image.new("RGB", (640, 480))
        row = {"arm": "mirage", "clip": "synthetic-black-640x480", "kind": "dark", "error": None}
        row.update(one(m, form, black))
        fo.write(json.dumps(row) + "\n")
        for it in items[:10] if limit is None else []:
            img = Image.open(io.BytesIO(open(f"{G640}/{it['clip']}.jpg", "rb").read())).convert("RGB")
            img = ImageEnhance.Brightness(img).enhance(0.05)
            row = {"arm": "mirage", "clip": it["clip"] + ":dark5", "kind": "dark", "error": None}
            row.update(one(m, form, img))
            fo.write(json.dumps(row) + "\n")
    ru = resource.getrusage(resource.RUSAGE_SELF)
    print(json.dumps({"threads": threads, "form": form_name, "items": len(items),
                      "load_ms": round(load_ms, 1), "rss_before_load_kb": rss0,
                      "rss_after_load_kb": rss_loaded, "rss_end_kb": rss_kb(),
                      "hwm_kb": rss_kb("VmHWM"), "ru_maxrss_kb": ru.ru_maxrss,
                      "cpu_user_s": round(ru.ru_utime, 1), "cpu_sys_s": round(ru.ru_stime, 1),
                      "cactus": cactus.__version__, "engine_lib": os.environ.get("CACTUS_LIB_PATH")}))


if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe(sys.argv[2])
    else:
        lim = int(sys.argv[5]) if len(sys.argv) > 5 else None
        run(int(sys.argv[2]), sys.argv[3], sys.argv[4], lim)
