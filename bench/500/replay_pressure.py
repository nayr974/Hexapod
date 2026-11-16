# Brief 500: replay the dumped turns through mind.subject and print the subject
# pressure a sleeve offer would have met at each robot line (offline, no store).
# PYTHONPATH=mind/src .venv/bin/python bench/500/replay_pressure.py turns.json
import json, sys
from mind import subject
from mind.common import epoch

turns = json.load(open(sys.argv[1]))
for t in turns:
    t["at"] = epoch(t["ts"])
offers = {
    "goal question (sleeve brand)": "Ask Ryan if the 'Mat ones' he is sticking with are Dragon Shield "
                                    "Matte or a different brand, and if he has found a matte sleeve "
                                    "that doesn't attract dust as much",
    "topic 'he says the sleeves are not good'": "he says the sleeves are not good -- static, dust, "
                                                "matte Dragon Shield sleeves",
    "finding (anti-static)": "Matte sleeves hold static; wiping the card before it goes in the sleeve helps",
    "other: houseplant": "Ask him to describe the leaf shape of the tropical houseplant",
    "other: roon": "Ask Ryan what his favorite pressing is from his new Audiophile collection, or which "
                   "artist/album he is currently spinning, when the conversation turns to music",
    "other: VG": "Ask Ryan who 'VG' was on 2026-10-31 and who 'VG' was on 2026-11-1, to confirm if "
                 "they are the same person.",
}

for k, t in enumerate(turns):
    if t["role"] != "assistant":
        continue
    lines = subject.lines_of(turns[:k])
    row = [t["ts"][5:19]]
    for name, text in offers.items():
        p, w = subject.pressure_on(lines, subject.words(text), now=t["at"])
        row.append(f"{p:5.1f}")
    print(" | ".join(row), "|", (t["text"] or "")[:70].replace("\n", " "))
