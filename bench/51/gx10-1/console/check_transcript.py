"""Task 51 item (3) -- the transcript duplicate check.

WHAT THIS EXERCISES. Not a model of the console: the console. The bundle's own
`<script>` is cut out of `console/index.html` verbatim and evaluated under
quickjs on top of `shim.js` (a browser stand-in, nothing more), so the Live
view's `addTurn`, its `seen` dedupe and all four of its handlers are the ones
under test.

And not a model of the brain either. Every event fed in is produced by the real
writers: rows go into a real `brain.store.Store`, whose `register_view_hook`
carries the real `console.events.store_tap`; frames go through the real
`console.events.frame_tap`; the frames themselves come from `brain.body.frames`.
The bytes handed to the page are each `Event.sse()`, parsed by the bundle's own
EventSource listener (`index.html:296-303`). No key read below is written by
this file.

Run:  uv run --with quickjs --project brain python bench/51/gx10-1/console/check_transcript.py
"""

from __future__ import annotations

import json
import pathlib
import os
import re
import sys
import tempfile

import quickjs
from brain.body import frames
from brain.console.events import EventBus, frame_tap, store_tap
from brain.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[4]
#: `CHECK51_BUNDLE` points the same check at the pre-fix bundle, which is
#: how the failures below were shown to be real (see the report).
BUNDLE = pathlib.Path(os.environ.get("CHECK51_BUNDLE") or (ROOT / "console" / "index.html"))
SHIM = pathlib.Path(__file__).with_name("shim.js")
SESSION = "sess-51"
WRITER = "check-51"


# ----------------------------------------------------------- the real writers
def build_events() -> list[str]:
    """Drive the real store + taps; return the SSE frames, in order."""
    bus = EventBus()
    tmp = tempfile.mkdtemp(prefix="check51-")
    store = Store.open(pathlib.Path(tmp) / "brain.sqlite3")
    store.register_view_hook("console.events", store_tap(bus, store),
                             tables=("turns", "jobs", "knobs", "state"))
    broadcast = frame_tap(bus, lambda sid, frame: None)   # downstream: no robot
    seq = [0]

    def user_turn(text: str, run_id: str) -> None:
        """`engine.py:2259` then `:2276-2292`: the row, THEN the frame."""
        seq[0] += 1
        store.append("turns", {"session_id": SESSION, "turn_seq": seq[0], "role": "user",
                               "text": text, "speaker": "speaker_0", "source": "voice",
                               "run_id": run_id}, writer=WRITER)
        broadcast(SESSION, frames.user_message(
            run_id=run_id, text=text, speaker="speaker_0", label="Ryan", seq=seq[0],
            via="voice", trigger="vad", client_msg_id=None))

    def assistant_run(run_id: str, chunks: list[str], *, persist: bool,
                      state: str, reason: str = "") -> None:
        """`_finalize`: the row (`:3944`) BEFORE the terminal frame (`:3963`)."""
        for i, chunk in enumerate(chunks):
            broadcast(SESSION, frames.assistant_delta(run_id, i, chunk))
        if persist:
            seq[0] += 1
            store.append("turns", {"session_id": SESSION, "turn_seq": seq[0],
                                   "role": "assistant", "text": "".join(chunks),
                                   "run_id": run_id}, writer=WRITER)
        broadcast(SESSION, frames.run_state(run_id, state, reason))

    # A -- one utterance.
    user_turn("alpha one", "run-a")
    # B -- one reply.
    assistant_run("run-b", ["bravo ", "reply"], persist=True, state="FINAL")
    # C -- the SAME TEXT SAID TWICE. Two utterances, two rows, two ids.
    user_turn("charlie same", "run-c1")
    user_turn("charlie same", "run-c2")
    # D -- a superseded-merge abort: NO assistant row (`engine.py:3941-3943`).
    assistant_run("run-d", ["delta part"], persist=False,
                  state="ABORTED", reason="superseded-merge")
    # E -- task 48's merge fragments: four rows, four ids, four `turn` events.
    for i in range(4):
        user_turn(f"echo frag {i}", "run-e")

    wire = [ev.sse() for ev in bus.since(None)]
    store.close()
    return wire


def parse_sse(blocks: list[str]) -> list[tuple[str, str, str]]:
    out = []
    for block in blocks:
        eid = re.search(r"^id: (\d+)$", block, re.M)
        name = re.search(r"^event: (.+)$", block, re.M)
        data = re.search(r"^data: (.*)$", block, re.M)
        out.append((name.group(1), eid.group(1) if eid else "0", data.group(1)))
    return out


# --------------------------------------------------------------- the real page
def bundle_script() -> str:
    html = BUNDLE.read_text()
    i = html.index("<script>") + len("<script>")
    return html[i:html.index("</script>", i)]


DRIVER = r"""
(function () {
  // The Live view is what the router picked (location.hash === "#/live").
  const box = (function find(n) {
    if (n.tagName === "SECTION") {
      const h2 = n.childNodes.find(c => c.tagName === "H2");
      if (h2 && h2.textContent === "Transcript") return n;
    }
    for (const c of n.childNodes) { const r = find(c); if (r) return r; }
    return null;
  })(__byId["view"]);
  if (!box) throw new Error("the Transcript card did not render");
  const bubbles = [];
  (function walk(n) {
    if ((n.className || "").split(/\s+/).includes("turn")) {
      const who = n.childNodes[0], txt = n.childNodes[1];
      bubbles.push({ cls: n.className, who: who ? who.textContent : "",
                     text: txt ? txt.textContent : "" });
      return;
    }
    for (const c of n.childNodes) walk(c);
  })(box);
  return JSON.stringify({ bubbles: bubbles, errors: __errors, fetched: __fetched });
})()
"""


def main() -> int:
    wire = parse_sse(build_events())
    ctx = quickjs.Context()
    ctx.eval(SHIM.read_text())
    ctx.eval(bundle_script())
    for _ in range(200):                      # the two backfill promises
        try:
            if not ctx.execute_pending_job():
                break
        except Exception:
            break
    for name, eid, data in wire:
        ctx.eval(f"__es.deliver({json.dumps(name)}, {json.dumps(eid)}, {json.dumps(data)})")
    # F -- a REPLAY of one event already delivered: the dedupe must swallow it.
    first_turn = next(e for e in wire if e[0] == "turn")
    ctx.eval(f"__es.deliver('turn', {json.dumps(first_turn[1])}, {json.dumps(first_turn[2])})")
    for _ in range(200):
        try:
            if not ctx.execute_pending_job():
                break
        except Exception:
            break

    res = json.loads(ctx.eval(DRIVER))
    bubbles = res["bubbles"]
    print(f"events delivered: {len(wire)} (+1 replay)   backfills: {res['fetched']}")
    for b in bubbles:
        print(f"  [{b['cls']:<18}] {b['who']}  |  {b['text']!r}")

    def count(sub: str) -> int:
        return sum(1 for b in bubbles if sub in b["text"])

    checks = [
        ("A  one utterance draws ONE bubble", count("alpha one"), 1),
        ("B  one reply draws ONE bubble", count("bravo reply"), 1),
        ("C  the SAME TEXT twice draws TWO bubbles", count("charlie same"), 2),
        ("D  a merge abort's partial SURVIVES", count("delta part"), 1),
        ("E  task 48's four fragments stay FOUR", count("echo frag"), 4),
        ("F  a replayed row id still dedupes", len(bubbles), 1 + 1 + 2 + 1 + 4),
        ("   no handler threw", len(res["errors"]), 0),
    ]
    ok = True
    print()
    for label, got, want in checks:
        good = got == want
        ok = ok and good
        print(f"{'PASS' if good else 'FAIL'}  {label}: {got} (want {want})")
    # The reply must be whole, not just single.
    reply = [b for b in bubbles if "bravo" in b["text"]]
    whole = len(reply) == 1 and reply[0]["text"] == "bravo reply"
    ok = ok and whole
    print(f"{'PASS' if whole else 'FAIL'}     the reply's text is whole: "
          f"{reply[0]['text']!r}" if reply else "FAIL     no reply bubble")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
