"""BRIEF 807 (section 9, the agenda): the collect's look reads the pages and
the facts once, and the job's row says what each stage spent.

Live 12-05 `mind_agenda` ran 30 to 55 s a run (04:49Z-11:53Z, the scheduler's
own rows) and was cut once at its 60 s cap (09:14Z, exit 124). Its own row
said nothing of where. Now the end row carries `stages`: each faculty's and
each pass's seconds and rows read (`job_meter.stage`, the store's
`read_clock.counting`), one field on the row the job already writes.

THE SLOW STAGE, on a store seeded to the live counts of what it reads (203
page rows, 567 fact rows, 11 items looked at; gx10-1 mode=ro 12:00Z 12-05):
the look (`agenda.look_before_asking`) read every page row TWICE per item
(`telling._look_page` and `telling.subject_words`, each `pages.all_pages`) and
every fact row once per item (`telling._look_facts`): 10,703 rows for 11
items, of some 14,600 the whole collect read. sqlite3 lets go of the GIL
around every row it steps, so beside the brain's busy threads each row waits
its turn back (799c). Now one collect reads the pages and the facts each in
ONE ROW (an aggregate, `pages.pages_one_read` / `pages.fact_rows_one_read`),
held in the look's cache for every item; both reads seek the state key range.

Each arm was seen RED on 0790ab662 with the stage meter in place (the look
read 10,7xx rows; the job row had no `stages`); the plan arm is 797b's method
on gx10-1's own `sqlite_stat1` (read mode=ro 12:00Z 12-05).
"""

from __future__ import annotations

import asyncio
import time

import pytest
from brain.scheduler import JobLedger, JobsFile, JobSpec, RealTime, Scheduler
from brain.scheduler.ledger import STAGES_FIELD
from brain.store import Store, read_clock

from mind import agenda, pages, telling

pytestmark = pytest.mark.asyncio

TZ = "America/Vancouver"
WRITER = "test-807"
#: gx10-1's live counts, read mode=ro 12:00Z 12-05: page rows, fact rows,
#: and the agenda's items the look reached (4 curiosity, 7 topic).
LIVE_PAGES = 203
LIVE_FACTS = 567
LIVE_LOOKED = 11
#: gx10-1's sqlite_stat1 for state, read mode=ro 12:00Z 12-05.
LIVE_STAT1 = (
    ("state", "state_resolved_at", "5109 1703"),
    ("state", "state_merged_into", "5109 2555"),
    ("state", "state_curiosity_status", "5109 639 1"),
    ("state", "sqlite_autoindex_state_1", "5109 1"),
)


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-807.db") as handle:
        yield handle


def _set(store, key: str, value: dict) -> None:
    store.set("state", key, {"json": value}, writer=WRITER)


def _seed_live_size(store) -> tuple[dict, str]:
    """The look's inputs at live size: the pages, the facts, and the items it
    reaches, each a question of its own (origin `curiosity`, so `ask`). Page
    0 files item 0's key beside a told fact, so the look has one to find.
    Returns the agenda state and the told fact's words."""
    now = time.time()
    for i in range(LIVE_FACTS):
        _set(store, f"fact.ryan.likes.f{i}", {
            "fact": f"he likes the lamp number {i} in the hall", "who": "ryan",
            "at": "2026-12-04T10:00:00Z"})
    told = "he likes the lamp number 1 in the hall"
    for i in range(LIVE_PAGES):
        members = [{"ref": f"curiosity.q{i}", "kind": "curiosity", "standing": "thought",
                    "held": "kept", "at": "2026-12-04T10:00:00Z"}]
        members += [{"ref": f"curiosity.other{i}-{j}", "kind": "curiosity",
                     "standing": "thought", "held": "kept"} for j in range(30)]
        if i == 0:
            members.append({"ref": "fact.ryan.likes.f1", "kind": "fact",
                            "standing": "told", "held": "kept"})
        _set(store, pages.page_key(f"p{i}"), {"id": f"p{i}", "name": f"hall lamp {i}",
                                              "kind": "subject", "members": members})
    items = []
    for i in range(LIVE_LOOKED):
        key = f"curiosity.q{i}"
        _set(store, key, {"question": "which bulb is in the hall lamp?", "kind": "thing",
                          "status": "open", "topic": "hall lamp"})
        items.append({"id": f"curiosity:none:q{i}", "subject": "hall lamp",
                      "origin": "curiosity", "target": None, "best_moment": "any",
                      "value": 5.0, "shelf_life_s": 86400.0, "must_by": None,
                      "why": "", "store_key": key, "topic_key": "", "created_ts": now})
    return {"items": items, "raised": {}}, told


# --------------------------------------------------------- the slow stage


async def test_the_look_reads_the_pages_and_facts_once_a_collect_not_once_an_item(store):
    """At live size the look over its 11 items reads well under one page row
    or fact row per item: the pages and the facts are each ONE ROW for the
    whole collect. RED on 0790ab662: 10,7xx rows (each item read the 203
    pages twice and the 567 facts once)."""
    state, told = _seed_live_size(store)
    with read_clock.counting() as tally:
        looked = agenda.look_before_asking(store, state, now=time.time())
    assert looked == LIVE_LOOKED
    assert tally.rows <= 8 * LIVE_LOOKED, tally.rows
    #: And it still finds what the page files: item 0's told fact.
    first = state["items"][0]
    assert any(k.get("standing") == telling.TOLD and told in str(k.get("text") or "")
               for k in first[agenda.KNOWS_FIELD]), first[agenda.KNOWS_FIELD]


async def test_the_one_reads_are_what_the_many_rows_were(store):
    """The aggregate reads hand back what `all_pages` and `_fact_rows` did,
    in the same order. A row whose json is not an object is left out the
    same way."""
    _seed_live_size(store)
    _set(store, "fact.nobody", {"fact": "no who in this key"})
    assert pages.pages_one_read(store) == pages.all_pages(store)
    assert pages.fact_rows_one_read(store) == pages._fact_rows(store)


async def test_the_one_reads_seek_the_key_range_on_the_live_statistics(store):
    """Plan pin: each one-read seeks `state`'s key index by a range on
    gx10-1's own statistics; neither scans the table."""
    conn = store._conn
    conn.execute("ANALYZE")
    conn.execute("DELETE FROM sqlite_stat1 WHERE tbl = 'state'")
    conn.executemany("INSERT INTO sqlite_stat1 (tbl, idx, stat) VALUES (?, ?, ?)",
                     LIVE_STAT1)
    conn.execute("ANALYZE sqlite_schema")
    for sql, params in (pages.PAGES_ONE_READ, pages.FACTS_ONE_READ):
        plan = " | ".join(str(r[3]) for r in conn.execute("EXPLAIN QUERY PLAN " + sql,
                                                          params))
        assert "SEARCH state USING INDEX sqlite_autoindex_state_1 (key>? AND key<?)" \
            in plan, plan
        assert "SCAN state" not in plan, plan


# ------------------------------------------------------- the job's own row


def _scheduler(store, spec, handler) -> Scheduler:
    return Scheduler(jobs=JobsFile(timezone=TZ, jobs=(spec,)), handlers={spec.name: handler},
                     ledger=JobLedger(store), time=RealTime(TZ))


def _ends(store, name: str) -> list[dict]:
    return [r["json"] for r in store.query("ledger", where={"source": "scheduler"},
                                           order="id")
            if r["json"]["job"] == name and r["json"]["status"] != "running"]


async def test_the_agenda_job_row_carries_each_faculty_seconds_and_rows(store):
    """The real `mind_agenda` handler under the scheduler: its end row has
    `stages`, one line per faculty and pass, each with its seconds and rows
    read. RED on 0790ab662: no such field."""
    from brain.mind_loop.loop import AGENDA_JOB, MindConfig, MindLoop

    state, _told = _seed_live_size(store)
    assert agenda.save(store, state)
    loop = MindLoop(store=store, gateway=object(), config=MindConfig(enabled=True))
    spec = JobSpec(name=AGENDA_JOB, every_s=600, wall_cap_s=60)
    result = await _scheduler(store, spec, loop.tick_agenda).run_job(AGENDA_JOB)

    assert result.status == "success", result.detail
    (end,) = _ends(store, AGENDA_JOB)
    stages = end[STAGES_FIELD]
    for name in ("feed_prep", "load", "rituals", "topics", "goals", "interests",
                 "look", "save"):
        assert set(stages[name]) == {"s", "rows"}, (name, stages[name])
        assert stages[name]["s"] >= 0.0 and stages[name]["rows"] >= 0
    assert stages["load"]["rows"] >= 1
    assert stages["look"]["rows"] <= 8 * LIVE_LOOKED, stages["look"]


async def test_a_run_cut_at_its_cap_still_writes_the_stages_it_finished(store):
    """A job cut at its cap writes the stages it finished on its error row,
    and the one it was in is named in its detail."""
    from brain import job_meter

    def work():
        with job_meter.stage("quick"):
            store.get("state", "nothing")
        with job_meter.stage("slow"):
            time.sleep(0.6)

    async def handler():
        await asyncio.to_thread(work)

    spec = JobSpec(name="t807", every_s=600, wall_cap_s=0.3)
    result = await _scheduler(store, spec, handler).run_job("t807")
    await asyncio.sleep(0.5)

    assert result.status == "error" and "in slow" in result.detail, result.detail
    (end,) = _ends(store, "t807")
    assert end["exit_code"] == 124
    assert set(end[STAGES_FIELD]) == {"quick"}, end[STAGES_FIELD]


async def test_a_job_that_names_no_stage_writes_the_row_it_always_did(store):
    async def handler():
        return None

    spec = JobSpec(name="t807-plain", every_s=600, wall_cap_s=5)
    await _scheduler(store, spec, handler).run_job("t807-plain")
    (end,) = _ends(store, "t807-plain")
    assert STAGES_FIELD not in end
