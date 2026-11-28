"""BRIEF 661b (3): the Body senses card shows the second disk at all three depths.

The map's figure (the card's `fig`), the summary (`sensesGlance`) and the page
(`sensesBody`) each carry both roots, read from soma's own row as
`/api/mind/affect` serves it (`now["mind.soma"].vitals.disk.value`). The route
is driven for real over a store soma has ticked, so the path the page reads is
the path the server writes.
"""

from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import epoch
from mind.vitals import Reading

from mind import soma, vitals

REPO = Path(__file__).resolve().parents[2]
BUNDLE = REPO / "console" / "index.html"


@pytest.fixture(scope="module")
def script() -> str:
    blocks = re.findall(r"<script>(.*?)</script>", BUNDLE.read_text(encoding="utf-8"), re.S)
    assert len(blocks) == 1
    return blocks[0]


def _fn(script: str, head: str) -> str:
    return script.split(head, 1)[1].split("\n}\n", 1)[0]


def test_the_two_boxes_are_the_vitals_own_keys(script):
    boxes = script.split("const DISK_BOXES = [", 1)[1].split("];", 1)[0]
    assert f'"{vitals.BRAIN_BOX}"' in boxes and f'"{vitals.VOICE_BOX}"' in boxes


def test_all_three_depths_show_both_disks(script):
    glance = _fn(script, "function sensesGlance(")
    body = _fn(script, "function sensesBody(")
    assert "DISK_BOXES.map(" in glance, "the summary does not show the disks"
    assert body.count("DISK_BOXES") >= 2, "the page does not show the disks"
    fig = script.split('["Body senses", {', 1)[1].split("}],", 1)[0]
    assert "disksLine(d)" in fig, "the map's figure does not carry the disks"
    line = script.split("const disksLine = d =>", 1)[1].split("\n};", 1)[0]
    assert "DISK_BOXES.map(" in line
    load = script.split("const sensesLoad = () =>", 1)[1].split("});", 1)[0]
    assert "affectNow()" in load, "the card does not read soma's row"
    #: the summary prints figures and closed words, never the row's prose
    assert not re.search(r"\.reason\b", glance) and not re.search(r"\.line\b", glance)


def test_the_route_serves_the_path_the_page_reads(tmp_path, monkeypatch):
    from brain.console.mind_views import affect

    monkeypatch.setattr(soma, "read_disk", lambda: Reading("ok", "455 GB free", 455.0))
    monkeypatch.setattr(soma, "read_memory", lambda: Reading("ok"))
    monkeypatch.setattr(soma, "_default_probe", lambda: Reading("ok"))
    with Store.open(tmp_path / "hexapod.db") as store:
        store.append("turns", {"session_id": "bench-661b", "turn_seq": 1, "role": "user",
                               "source": "web", "text": "x"}, writer="test.661b")
        stamped = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
        now = _dt.datetime.fromtimestamp(stamped, ZoneInfo("America/Vancouver")).replace(
            hour=12, minute=0, second=0, microsecond=0).timestamp()
        soma.tick(store, now, voice_disk=vitals.read_voice_disk(
            {"disk_root_free_bytes": 300 * 10**9, "disk_root_total_bytes": 916 * 10**9}))
        got = affect(store, days=1)
    disk = got["now"]["mind.soma"]["vitals"]["disk"]
    assert disk["value"]["gx10-2"] == {"status": "ok", "free_gb": 300.0, "total_gb": 916.0}
    assert disk["value"]["gx10-1"] == {"status": "ok", "free_gb": 455.0}
