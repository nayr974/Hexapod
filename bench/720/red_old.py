"""720: the instance tests' assertions run against a tree's own blocks (no new module).
Usage (from a tree root): python bench/720/red_old.py  -> prints each check's outcome."""
import pathlib, sys
sys.path[:0] = ["brain/src", "mind/src", "body/src", "perception/src", "."]
from mind.common import epoch, iso
from brain.context import blocks
T = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("tests/rules/test_720_a_passing_gesture_is_not_a_thing_to_remark_on.py")
ns = {"__file__": str(T.resolve())}
src = T.read_text().split("@pytest.fixture()")[0].replace("from brain.context import blocks, sighting", "from brain.context import blocks").replace("from brain.social import sight_close\n","").replace("from brain.turn import rows as turn_rows\n","")
exec(src, ns)
now, last = epoch(ns["TURN_TS"]), epoch(ns["LAST_REPLY_TS"])
s = {**ns["INSTANCE_NOTICED"], "recent": [ns["INSTANCE_NOTICED"]]}
print("(1) 20-min notice picked:", blocks.pick_noticed(s, now=now, last_turn_at=last))
text = blocks.render_room(ns["_room"](now), (), now=now, events=ns["_rows"]())
print("(2) toothbrush in room block:", "toothbrush" in text)
print("(2) sitting at a table in block:", "sitting at a table" in text)
line = [l for l in pathlib.Path("prompts/AGENTS.md").read_text().splitlines() if "Treat as background" in l][0]
print("(4) AGENTS names Happening:", "Happening" in line)
