"""881 (2): house words and names. Clips of his (the 313 + his unjoined clips with text) where
either arm or the live text names one: the robot (Reachy and the forms fixups.py writes over
to it, "VG"), "robot", Allison, Rosa, Ryan. Writes blind house items (X/Y by a seeded coin).
Usage: python3 -I house.py <analysis-dir>"""
import json, os, random, re, sys, collections as C
OUT = sys.argv[1]
rows = json.load(open(os.path.join(OUT, 'texts.json')))
items = {i['id']: i for i in json.load(open(os.path.join(OUT, 'blind_items.json')))}
HW = {
 'robot name': r"\b(reachy|richie|ritchie|reachie|rachine|ricci|reggie|richia|ricie|v\.? ?g\b|vee ?gee)",
 'robot': r"\brobot",
 'Allison': r"\b(allison|alison|alisen|alsen)",
 'Rosa': r"\b(rosa|rosar|rose)\b",
 'Ryan': r"\b(ryan|brian)\b",
}
HIS = {'his_addressed_face', 'his_addressed_unbound', 'his_overheard_face'}
rng = random.Random(8812)
out, key = [], {}
for x in rows:
    if not (x['group'] in HIS or (x['group'] == 'nojoin' and (x['a'] or x['b']))):
        continue
    for name, rx in HW.items():
        if not any(re.search(rx, (s or '').lower()) for s in (x['a'], x['b'], x['live_text'])):
            continue
        iid = f"h{len(out)+1:03d}"
        flip = rng.random() < 0.5
        X, Y = (x['b'], x['a']) if flip else (x['a'], x['b'])
        key[iid] = {'file': x['file'], 'word': name, 'X': 'B' if flip else 'A', 'Y': 'A' if flip else 'B', 'group': x['group']}
        out.append({'id': iid, 'word': name, 'seconds': x['dur'], 'X': X, 'Y': Y})
json.dump(out, open(os.path.join(OUT, 'house_items.json'), 'w'), indent=1)
json.dump(key, open(os.path.join(os.path.dirname(OUT), 'keys', 'house_key.json'), 'w'), indent=0)
print(len(out), dict(C.Counter(k['word'] for k in key.values())))
