"""BRIEF 720's bench: the three populations, chosen from the two arms' rendered lines.

INSTANCE: turns 47792, 47794, 47796. GESTURE: a reply whose pre-720 prompt carried a
camera line 720 withholds, and whose words use it (a content stem of a withheld line, not
in his turn and not in a line 720 keeps). LASTING: a reply whose 720 prompt still carries
a camera line and whose words use it the same way. Thirty of each, newest first. A
harness, not a test.  Usage: choose.py DUMP.json OLD.json NEW.json OUT.json
"""
import json
import sys

from brain.context import sighting as S

INSTANCE = (47792, 47794, 47796)


MIN_STEM = 5
GENERIC = frozenset("""turn move hand head take look line says answer list using computer
sitting seat chair desk room frame camera holding hold puts place right left side back
still again something thing time keep said tell told sound reach object light lined
person stand shelves shelf""".split())


def uses(reply, line, his):
    """Does `reply` use `line`: two content stems of it, or one distinctive one
    (`MIN_STEM` letters or more, not generic), none of them in his turn?"""
    st = {s for s in S.stems(line) if s not in GENERIC} - his
    hit = {s for s in st if S.overlaps(reply, [s])}
    return len(hit) >= 2 or any(len(s) >= MIN_STEM for s in hit), sorted(hit)


def camera_lines(p):
    out = []
    for ln in p["room"].splitlines():
        if ln.startswith("Scene (vlm, "):
            out.append(ln.split("): ", 1)[1])
            continue
        for pre in ("- seen steadily (", "Doing (sev, "):
            if ln.startswith(pre):
                out.append(ln.split("): ", 1)[1])
                break
        else:
            if ln.startswith("- seen "):
                out.append(ln.split(": ", 1)[1])
            elif ln.startswith("- ") and ln.rstrip().endswith(" ago)"):
                out.append(ln[2:].rsplit(" (", 1)[0])
    if p["noticed"] and "camera" in p["noticed"].split(":", 1)[0]:
        out.append(p["noticed"].split("): ", 1)[-1].split(": ", 1)[-1])
    return out


def main():
    dump, old, new = (json.load(open(a)) for a in sys.argv[1:4])
    pops = {"instance": [], "gesture": [], "lasting": []}
    for it in sorted(dump["items"], key=lambda i: i["turn"], reverse=True):
        k = str(it["turn"])
        o, n = camera_lines(old[k]), camera_lines(new[k])
        his = S.stems((it.get("his") or {}).get("text"))
        withheld = [x for x in o if x not in n]
        kept = list(n)
        uw = [(x, h) for x in withheld for ok, h in [uses(it["reply"], x, his)] if ok]
        uk = [(x, h) for x in kept for ok, h in [uses(it["reply"], x, his)] if ok]
        rec = {"turn": it["turn"], "withheld": withheld, "kept": kept,
               "used_withheld": uw, "used_kept": uk}
        if it["turn"] in INSTANCE:
            pops["instance"].append(rec)
        elif rec["used_withheld"] and len(pops["gesture"]) < 30:
            pops["gesture"].append(rec)
        elif rec["used_kept"] and not withheld and len(pops["lasting"]) < 30:
            pops["lasting"].append(rec)
    json.dump(pops, open(sys.argv[4], "w"), indent=1)
    print({k: len(v) for k, v in pops.items()})


if __name__ == "__main__":
    main()
