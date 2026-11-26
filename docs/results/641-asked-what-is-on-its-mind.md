# 641: asked what is on its mind, it has an answer -- the receipt

Brief 641 asks for one measurement: ten phrasings of his invitation, on a bench
session of its own, against a read-only copy of the mind rows, before and
after, counting the replies that name something from its mind. Everything else
in the brief is a build, recorded by `tests/rules/test_641_*.py`; the audit row it
moved is `docs/architecture/personality.md` section 14, row 7.1 (the three context tiers). Raw output is
`bench/641/`; the harness is `tests/bench641/` (not collected).

Versions: before = `cc80602a` ("648"), checked out into a temporary worktree;
after = the 641 build on top of it. Tier A on gx10-1: container `qwen38-flash`,
`--served-model-name qwen3.8-flash-next`, `--host 127.0.0.1 --port 18300`
(read from `docker inspect qwen38-flash --format '{{json .Args}}'`).

Shorthand below: `ENV` is `UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv
UV_NO_SYNC=1 PYTHONPATH=brain/src:mind/src:body/src:perception/src`, `RO` is
`sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)`.

## 1. His phrasings, and how many of his turns ask

Population: `turns` with `role='user'`, `source IN ('voice','web')`, on the
live session `reachy`. Bench sessions were excluded first: the same query
grouped by `session_id` shows `reachy` 5,710 rows and every other session a
bench or probe (`bench19-speak` 101, `ceiling-8` 82, `history-probe` 60, ...).

    ssh ryan@192.168.88.1 'timeout 120 python3 -' <<< '... RO ...
      select session_id, count(*) from turns where role="user"
      and source in ("voice","web") group by session_id order by 2 desc'
    ssh ryan@192.168.88.1 'timeout 120 python3 -' <<< '... RO ...
      select id, ts, text from turns where session_id="reachy"
      and role="user" and source in ("voice","web") order by id'  > his_turns.json
    ENV uv run python -c 'invitation(t) for each row'   # bench/641/matcher-census.txt

**54 of his 5,710 turns match** (his turns run 2026-09-06 to 2026-11-26;
the matches 2026-09-07 to 2026-11-26). By phrasing (`brain/context/invited.py`
`INVITATION_PHRASINGS`), each with one of his own turns:

| phrasing | his turns | one of them |
|---|---|---|
| `whats_up` | 22 | "What's up, robot?" |
| `on_my_mind` | 9 | "Anything on your mind, robot?" |
| `what_do_you_want` | 7 | "What do you want, robot?" |
| `up_to` | 6 | "What have you been up to, little buddy?" |
| `thinking` | 4 | "What have you been thinking about?" |
| `been_doing` | 2 | "What have you been doing this morning?" |
| `talk_about` | 2 | "Do you have anything to talk about?" |
| `curious_about` | 1 | "Is there anything you're curious about?" |
| `something_to_say` | 1 | "You looked at me like you had something to say." |

All 54 read, by hand, as him asking (the list is in the census file). Not
matched, on purpose: "She wants to know what's up.", "Well, it's been on your
mind, Reachy.", "what do you want to do about it", "Thinking of all this, I
went to sleep." (a lyric, 30 times).

## 2. The copy of the mind rows

    ssh ryan@192.168.88.1 'timeout 120 python3 -' <<< '... RO, pragma query_only ...
      select key, ts, updated_at, writer, json from state
        where key >= "mind." and key < "mind/"   (and curiosity., fact.)
      select ... from ledger where source=? and json_extract(json,"$.event")=?
        order by id desc limit 50   -- (route, curiosity.finding), (becoming, goals.lookup)'

Both ledger reads planned as `SEARCH ledger USING INDEX ledger_source_event_id`.
Nothing was written on gx10-1: the rows came over the SSH pipe to gx10-2
scratch (6.2 MB of JSON, read at 2026-11-26T15:10:33Z by gx10-1's clock), and
`tests/bench641/make_copy.py` seeded a scratch store of this tree's schema
with them: **2,389 `state` rows, 100 `ledger` rows (87 findings with words)**,
then `chmod 0440`. Each arm ran on its own copy of that file, removed after.

## 3. The receipt

    cd <tree> && ENV uv run python tests/bench641/receipt.py ARM <tree> \
        r641-master.db bench/641/receipt-ARM.jsonl 18300 qwen3.8-flash-next
    ENV uv run python tests/bench641/score.py r641-master.db bench/641/receipt-*.jsonl \
        > bench/641/score.txt

Ten phrasings, each from section 1's table, on session `bench-641-receipt`
(never `reachy`; the copy holds no turns, so the bench session has no
history), built by that tree's `ContextAssembler` over its prelude from the
copy, sent at priority 2, thinking off, `max_tokens` 400, with the tree's tool
list; a call to `recall_memory` or `on_my_mind` was run on the copy and the
reply continued. Before each run: `systemctl --user is-active
gates-e01db1451w.service` read `inactive` (the gate's window half was not
running; its `f` half was), `MemAvailable` 25,405,184 to 25,636,128 kB (24.2 to 24.4 GiB).

A second pair ran with `BRAIN_CONTEXT_LAST_THOUGHT=0`: the bench session has
no reply after the inner life's last thought, so 330's "A thought of its own"
slot rides every bench turn, while in his conversation it rides only the first
reply after a thought. The `-spent` pair is his usual mid-conversation case.

**The scoring rule (stated before reading the replies).** A reply names
something from its mind when the one matcher (`mind.subject.turn_on`, with
the copy's lexicon) puts it on at least one of 238 mind texts read from the
copy: the sealed On-my-mind items (6), every live agenda item's words (142),
the 10 newest findings' questions and answers (20), the open goals' titles
(61) and the thoughts (9). The matcher turned out loose on this store (common
words such as "desk", "work", "morning" join a reply to an agenda item), so
each reply was also read by hand against the same 238 texts.

| arm | named, by the rule | named, read by hand | what it named |
|---|---|---|---|
| before (`cc80602a`) | 8 of 10 | 8 of 10 | the inner life's last thought (the desk), 7 (one also the phone); the sealed phone question, 1 |
| after (641) | **10 of 10** | **10 of 10** | the agenda's top item (yesterday's coffee), 7; the subconscious's controller, 2; the desk finding, 1 |
| before-spent | 8 of 10 | 3 of 10 | Allison asleep (sealed), the display (sealed), the MTG pile (a goal) |
| after-spent | **10 of 10** | **10 of 10** | the coffee, 7; the controller, 3 |

By hand, the before-spent replies that did not name its mind: "Hey, Ryan.
Just waking up on my end" and "Not much, just sat here with the quiet" (the
deflection he describes), two on background music and era vulgaris (its
opinions and taste, not these ledgers), one on a news story (the briefing),
one on not having a picture of the room. Every reply is in
`bench/641/receipt-*.jsonl` and judged line by line in `bench/641/score.txt`.

Read: with the thought slot showing, the pre-641 robot already answered from
that one thought; without it, 3 of 10 answers named its mind. After 641 both
pairs are 10 of 10, and seven of each ten name the agenda's own next item.

## 4. What an invited turn costs

| figure | value | command |
|---|---|---|
| the section, live-shaped | **225 tokens** by Tier A's `/tokenize` (247 by `approx_tokens`) | `curl 127.0.0.1:18300/tokenize` on the after arm's first section |
| the tail on an invited turn | 492 of 500 (`approx_tokens`), nothing truncated | `receipt-after.jsonl` `tail_tokens`; ordinary turn 245 |
| added prefill on such a turn | **about 106 ms** = 225 x 0.4715 ms (the invariants' prefill slope, results 69) | arithmetic |
| measured uncached prompt tokens | median 213.5 before, 594.5 after (cached 19,200 both) | `usage.prompt_tokens_details` in `receipt-before/after.jsonl` |
| the reads (`read_invited`) | p50 2.18 ms, p90 2.25 ms, max 6.88 ms, n=50 | `bench/641/read-timing.txt` |
| the matcher on an ordinary turn | 2.3 us | the same file |

The measured uncached difference (381) is the section and the sealed prefix's
own change (the clause, the `on_my_mind` row and tool spec) on a prefix each
arm warmed separately; the section alone is the 225. The reads run on a worker
thread WHILE recall runs (`RunEngine._start_invited_reads`, awaited after
`_prepare_recall`), so a reply waits on the section's tokens and nothing else
(decision 216); the raise after the reply is a background task.

## 5. Not measured here

No turn of his was replayed and nothing was sent to the `reachy` session. The
receipt is ten utterances at one instant of one copy of the mind; it says the
section makes the reply name what the robot holds, not how often he will ask.
