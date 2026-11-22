"""586: render docs/results/586-links-11-22.md from bench/586/night-11-22-links.json.
Run: python3 -I bench/586/render.py bench/586/night-11-22-links.json > docs/results/586-links-11-22.md"""
import collections, json, random, re, sys

SEED = 586
D = json.load(open(sys.argv[1]))
N, rows = D["names"], D["rows"]
first = D["first_proposed"]
kept = [x for x in rows if x["event"] == "page.link_kept"]
refused = [x for x in rows if x["event"] == "page.link_refused"]
proposed = [x for x in rows if x["event"] == "page.link_proposed"]
key = lambda x: "|".join(sorted((x["page"], x["other"])))
n = lambda i: N.get(i, i)
cell = lambda s: str(s).replace("|", "/")

PATTERNS = [  # first match wins; surface wording only
    ("`No mention of ... in nicknames`", r"^No mention of .* in nicknames"),
    ("`... not mentioned / documented / supported / present in the current rows`", r"current r"),
    ("`No rows mention / describe / connect ...` or `The rows contain no mention`", r"^No rows |^The rows contain no"),
    ("`No connection to / No relation to / No evidence links ...`", r"^No (connection|relation|evidence)"),
    ("contains `unrelated`, `irrelevant`, `do not relate` or `distinct from`", r"unrelated|irrelevant|do not relate|distinct from"),
    ("`... is a different person` / `not a separate person` / `not identified as`", r"different person|separate person|not identified as"),
]
def pattern(why):
    for label, rx in PATTERNS:
        if re.search(rx, why):
            return label
    return "none of the above"

o = []
w = o.append
w("# 586: the night's links, laid out to be read (11-22)")
w("no-row-moved: a read for 549's go on step 9; serves `personality.md` 7 (the topic pages' links); no faculty changed.")
w("")
w(f"Store: gx10-1 `hexapod.db` opened `mode=ro`, read {D['read_at']} (box clock). Rows: `ledger` where "
  "`source='becoming'` and `json.event IN ('page.link_proposed','page.link_kept','page.link_refused')` "
  "(written by `mind/src/mind/page_links.py`: `propose`, `keep_pair`, `refuse_pair`), the 11-22 night being "
  "`ts >= '2026-11-22T08' AND ts < '2026-11-22T10'`. Raw: `bench/586/night-11-22-links.json` "
  "(queries `bench/586/q_links.py`, `q_pages.py`; this file is `python3 -I bench/586/render.py`).")
w("")
w("## 1. The headline counts, and what the other 21 became")
w("")
w("Query: the rows above, counted by `json.event` (and `json.via` for kept); ledger ids and `ts` from the same rows.")
w("")
w("| event | n | first ts | last ts |")
w("|---|---|---|---|")
for ev, xs in (("page.link_kept", kept), ("page.link_refused", refused), ("page.link_proposed", proposed)):
    w(f"| {ev} | {len(xs)} | {xs[0]['ts']} | {xs[-1]['ts']} |")
via = collections.Counter(x.get("via") for x in kept)
w("")
w(f"- Kept by `via`: shared {via['shared']}, vector {via['vector']}.")
orig = collections.Counter()
for x in kept + refused:
    f = first.get(key(x))
    orig[(x["event"].split("_")[-1], f[:10] if f else "never proposed")] += 1
w("- When each kept or refused pair was FIRST proposed (`min(ts)` of its `page.link_proposed` rows, any night): "
  + "; ".join(f"{ev} {d}: {c}" for (ev, d), c in sorted(orig.items())) + ".")
st = collections.Counter(tuple(v) for v in D["proposed_181_state_now"].values())
w(f"- The 181 proposed were all written at {proposed[0]['ts']}, after the night's last ruling "
  f"({max(x['ts'] for x in kept + refused)}). {sum(key(x) in {key(y) for y in proposed} for x in kept + refused)} of the 160 kept or refused rows is one of the 181. "
  f"The 181 pairs' state on both page rows at the read (`state` key `mind.page.<id>`, `proposals` / `links` / "
  f"`refused_links`): " + ", ".join(f"{a}/{b}: {c}" for (a, b), c in st.items()) + ".")
w("- So 51 + 109 do not come out of 181, and there is no other 21: 181 - 51 - 109 = 21 is arithmetic on two "
  "different populations. The 160 rulings are on earlier nights' proposals (and 30 shared-row keeps); "
  "the 181 wait for the next card writes.")
w("")
w(f"## 2. Every kept pair ({len(kept)})")
w("")
w("Query: `json.event = 'page.link_kept'` in the night; page names from `state` `mind.page.<id>` `.name`. "
  "Columns are the row's `page`, `other`, `via`, `why` and `refs` (count, first three).")
w("")
w("| # | page A | page B | via | why | refs |")
w("|---|---|---|---|---|---|")
for i, x in enumerate(kept, 1):
    refs = x.get("refs") or []
    r = f"{len(refs)}: " + ", ".join(refs[:3]) + (" ..." if len(refs) > 3 else "") if refs else "0"
    w(f"| {i} | {cell(n(x['page']))} | {cell(n(x['other']))} | {x.get('via')} | {cell(x['why'])} | {cell(r)} |")
w("")
sample = random.Random(SEED).sample(sorted(refused, key=lambda x: x["id"]), 30)
sample.sort(key=lambda x: x["id"])
w(f"## 3. Thirty refused pairs, seeded shuffle (seed {SEED})")
w("")
w(f"Query: `json.event = 'page.link_refused'` in the night ({len(refused)} rows), sorted by ledger `id`, then "
  f"`random.Random({SEED}).sample(rows, 30)`, shown in ledger order. `why` is the row's, verbatim.")
w("")
w("| # | ledger id | page A | page B | why |")
w("|---|---|---|---|---|")
for i, x in enumerate(sample, 1):
    w(f"| {i} | {x['id']} | {cell(n(x['page']))} | {cell(n(x['other']))} | {cell(x['why'])} |")
w("")
w("## 4. The count per refusal reason")
w("")
exact = collections.Counter(x["why"] for x in refused)
w(f"Query: the {len(refused)} refused rows grouped by `json.why`, exact text. The reason is free text from the card "
  f"writer, so it is nearly one per row: {len(exact)} distinct texts; "
  f"{sum(1 for c in exact.values() if c > 1)} occur more than once "
  + "(" + "; ".join(f"\"{k}\" x{c}" for k, c in exact.most_common() if c > 1) + "), "
  f"{sum(1 for c in exact.values() if c == 1)} once. "
  f"{sum(1 for x in refused if x['why'] == 'refused')} carry the empty-reason default `refused`.")
w("")
w("By surface wording (regex on `why`, first match wins, in the order listed):")
w("")
w("| wording | n |")
w("|---|---|")
pc = collections.Counter(pattern(x["why"]) for x in refused)
for label, _ in PATTERNS + [("none of the above", "")]:
    w(f"| {label} | {pc[label]} |")
w("")
w("By the page whose write ruled (`json.page`), top ten:")
w("")
w("| page | refused |")
w("|---|---|")
for p, c in collections.Counter(x["page"] for x in refused).most_common(10):
    w(f"| {cell(n(p))} | {c} |")
print("\n".join(o))
