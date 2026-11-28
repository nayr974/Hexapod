"""Brief 674: the per-arm table from <scratch>/out/rows.jsonl and listen.jsonl.

Usage: python3 -I summarize.py <bench674 dir> <scratch dir>
bed = median 10 ms level before the onset, over clips whose onset >= 100 ms;
first10 = median level of each clip's first 10 ms frame.
Listen (head = first 1.0 s from onset-100 ms): `clip` counts a head transcript
whose first word is not the text's first word and does not contain it; `bleed`
counts one with words BEFORE the text's first word.
"""
import array
import json
import math
import re
import statistics as st
import sys
import wave

D, S = sys.argv[1], sys.argv[2]
first_word = [re.findall(r"[a-z']+", t["text"].lower())[0] for t in json.load(open(f"{D}/texts.json"))]
rows = [json.loads(ln) for ln in open(f"{S}/out/rows.jsonl")]
listen = {(r["arm"], r["k"]): r for r in map(json.loads, open(f"{S}/out/listen.jsonl"))}


def levels(path):
    with wave.open(path) as w:
        s = array.array("h"); s.frombytes(w.readframes(w.getnframes()))
    out = []
    for i in range(0, len(s) - 239, 240):
        t = sum(x * x for x in s[i:i + 240]) / 240
        out.append(-120.0 if t <= 0 else 10 * math.log10(t / 32768 ** 2))
    return out


def fmt(x, f="{:.0f}"):
    return "-" if x is None else f.format(x)


arms = list(dict.fromkeys(r["arm"] for r in rows))
print("| arm | onset p50 [min..max] ms | <=100 | <=150 | first byte p50 ms | xrt p50 | bed dB | first10 dB | clip | bleed | Tier B busy |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for a in arms:
    rr = [r for r in rows if r["arm"] == a][-10:]
    on = [r["onset_ms"] for r in rr]
    beds, f10, clip, bleed, n = [], [], 0, 0, 0
    for r in rr:
        L = levels(f"{S}/wav/{a}-{r['k']}.wav")
        f10.append(L[0])
        if r["onset_ms"] >= 100:
            beds.append(st.median(L[: r["onset_ms"] // 10]))
        h = listen.get((a, r["k"]))
        if h:
            n += 1
            hw = re.findall(r"[a-z']+", h["head"].lower())
            fw = first_word[r["k"]]
            if not hw or hw[0] != fw:
                bleed += fw in hw
                clip += fw not in hw
    lst = f"{clip}/{n} | {bleed}/{n}" if n else "- | -"
    print(f"| {a} | {st.median(on):.0f} [{min(on)}..{max(on)}] | {sum(o <= 100 for o in on)} | "
          f"{sum(o <= 150 for o in on)} | {st.median(r['first_byte_ms'] for r in rr):.0f} | "
          f"{st.median(r['xrt'] for r in rr):.2f} | {fmt(st.median(beds) if beds else None)} | "
          f"{st.median(f10):.0f} | {lst} | {sum(1 for r in rr if r['tierb_busy'])}/10 |")
