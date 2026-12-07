"""BRIEF 868 (uncollected): synthetic pairs for the near-by-meaning floor (NOT his data).

Each page: a longer name and a card (summary + known lines, as
`page_vectors.vector_text` embeds it). Each pair: a turn sharing ONE word of
the name, labelled right (on the page) or wrong (the word in another sense).
Run: HF_HUB_OFFLINE=1 PYTHONPATH=brain/src:mind/src python bench/868/floor_pairs.py
(gx10-2, 2026-12-07, bge-small-en-v1.5 rev 5c38ec7c; output: floor_pairs.out.txt).
The turn is embedded as the warm route embeds it (query=True); the page as
passage text, as the nightly page vector is made.
"""
# ruff: noqa: E501 - the pairs are read as whole lines
from brain.gateway.embed import BgeSmallEmbedder

PAGES = {
    "dragon-shield-sleeves": "Dragon Shield card sleeves\nMatte sleeves that protect trading cards in a deck.\nThey come in packs of one hundred.\nThe black ones show wear at the edges.",
    "apple-orchard-visit": "Apple orchard visit\nA trip to pick apples at a farm outside town in the fall.\nThey picked Honeycrisp and McIntosh.\nThe cider donuts were the best part.",
    "python-asyncio-refactor": "Python asyncio refactor\nMoving the service's blocking calls onto an event loop.\nThe database calls run in worker threads.\nA timeout bounds every network call.",
    "jupiter-moons-documentary": "Jupiter moons documentary\nA film about Europa, Io, Ganymede and Callisto.\nEuropa may hold an ocean under its ice.\nIo has active volcanoes.",
    "garden-tomato-blight": "Garden tomato blight\nThe tomato plants in the back garden got early blight.\nThe lower leaves yellowed with brown rings.\nCopper spray slowed it down.",
    "marathon-training-plan": "Marathon training plan\nA sixteen week plan for a first marathon.\nThe long run grows by a mile each week.\nRest days are Monday and Friday.",
    "coffee-grinder-burrs": "Coffee grinder burrs\nThe burr grinder grinds too fine for the French press.\nThe flat burrs were replaced in the spring.\nA coarser setting fixed the bitterness.",
    "winter-tire-swap": "Winter tire swap\nPutting the snow tires on the car before the first freeze.\nThe shop does it in November.\nThe tread on the old set is worn.",
    "piano-lessons-chopin": "Piano lessons Chopin\nLearning a Chopin nocturne at weekly piano lessons.\nThe left hand arpeggios are hard.\nThe teacher wants slower practice.",
    "bitcoin-price-crash": "Bitcoin price crash\nThe price of bitcoin fell by a third in a week.\nExchanges halted withdrawals.\nHe sold some before the fall.",
}
# (page, turn, right?)
PAIRS = [
    ("dragon-shield-sleeves", "Would you rather be a dragon or a unicorn?", False),
    ("dragon-shield-sleeves", "I watched a movie about a dragon last night.", False),
    ("dragon-shield-sleeves", "My sleeves are getting worn, do you think I should replace them?", True),
    ("dragon-shield-sleeves", "Which sleeves would you put on a commander deck?", True),
    ("apple-orchard-visit", "Should I buy the new Apple laptop or wait?", False),
    ("apple-orchard-visit", "We should go back to that orchard and get more cider.", True),
    ("apple-orchard-visit", "Apple stock went up again today.", False),
    ("python-asyncio-refactor", "I saw a python at the zoo, it was huge.", False),
    ("python-asyncio-refactor", "The python code still blocks the event loop on the database call.", True),
    ("jupiter-moons-documentary", "Do you think there is life in the ocean under Europa's ice?", True),
    ("jupiter-moons-documentary", "The moons were beautiful over the lake last night.", False),
    ("garden-tomato-blight", "Can you give me a recipe with tomato and basil?", False),
    ("garden-tomato-blight", "The tomato leaves are going yellow again with those brown spots.", True),
    ("marathon-training-plan", "I'm going to have a TV marathon this weekend.", False),
    ("marathon-training-plan", "My long run this week is fourteen miles, I'm nervous.", True),
    ("coffee-grinder-burrs", "Want to grab a coffee with me later?", False),
    ("coffee-grinder-burrs", "The coffee tastes bitter again, maybe the grind is off.", True),
    ("winter-tire-swap", "I'm so tired today, I barely slept.", False),
    ("winter-tire-swap", "Winter is coming, I need to book the tire change.", True),
    ("winter-tire-swap", "Winter is my favourite season for reading.", False),
    ("piano-lessons-chopin", "Who wrote that song on the radio, was it Chopin?", False),
    ("piano-lessons-chopin", "My left hand still can't get the nocturne's arpeggios.", True),
    ("bitcoin-price-crash", "The price of eggs is ridiculous now.", False),
    ("bitcoin-price-crash", "Bitcoin dropped again, should I have sold more?", True),
]

emb = BgeSmallEmbedder()
if not emb.available():
    raise SystemExit("no snapshot")
ids = list(PAGES)
pv = dict(zip(ids, emb.encode([PAGES[i] for i in ids]), strict=True))
tv = emb.encode([t for _, t, _ in PAIRS], query=True)
rows = []
for (pid, turn, right), v in zip(PAIRS, tv, strict=True):
    s = sum(a * b for a, b in zip(v, pv[pid], strict=True))
    rows.append((s, right, pid, turn))
for s, right, pid, turn in sorted(rows):
    print(f"{s:.3f} {'RIGHT' if right else 'wrong'} {pid}: {turn}")
r = [s for s, ok, *_ in rows if ok]
w = [s for s, ok, *_ in rows if not ok]
print(f"right min {min(r):.3f} max {max(r):.3f}; wrong min {min(w):.3f} max {max(w):.3f}")
