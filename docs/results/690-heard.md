## 690: a remark it decided to make is heard

Audit row: `docs/architecture/personality.md` section 14, 3.6 "L4 words with caps; the proactive submitter" (replaced).

### (i) The 104 rung-4 acts of 11-15..11-29, through 690's logic

- Read: one read-only ssh read of gx10-1 (`mode=ro`, `query_only`, indexed on `ledger_source_event_id`, `ledger_source_ts`, `runs_run`, `turns_run`), taken 2026-11-29T05:46:54.043Z: `bench/690/dump_39.py.txt` -> `bench/690/dump-39.json`. The same-tick counts: `bench/690/ticks_query.py.txt` -> `ticks.json`.
- Replay: `PYTHONPATH=brain/src:mind/src:body/src:perception/src python bench/690/replay_39.py bench/690/dump-39.json bench/690/ticks.json bench/690/replay-39.json`, this tree's `l4.outcome_of`, `l4.unspeakable`, `l4.UNHEARD`, `rows.L4_W`, `rows.L4_HL_S`.
- Before: delivered 65 of 104 decided.
- After: 94 decided (10 same-want duplicates are no longer decided). 65 heard as before, of 94; 5 more now reach a words call (outcome not replayable); 8 are kept for the next opening; 1 echo is dropped unspoken.

| the 39, then | n | now |
|---|---|---|
| l4 pressure, the same want decided again in the same tick | 10 | not decided (`words_in_flight`) |
| l4 pressure, held by an aborted, errored or echoed call | 5 | reach the words call: that call no longer charges |
| l4 pressure after a heard call (7) or an INSTEAD (2) | 9 | still refused by l4's pressure |
| refused at submit: `speaking` 2, `dropped` 2, `tts_down` 1 | 5 | kept for the next opening, episode charge taken back |
| preempted (`voice_preempt:presence`) | 2 | `aborted`: kept for the next opening, nothing charged |
| engine error (`TierUnavailable`) | 1 | `error`: kept for the next opening, nothing charged |
| directive echo, refused twice | 1 | `echo`: dropped unspoken, not charged, not raised |
| INSTEAD 4, STAY_SILENT 2 | 6 | still the model's own choice, charged as before |

- The 11-26 23:04:24 burst: one tick, several openings; "red box" decided three times and "existence" three. Now: red box once (heard), existence once (still refused by the pressure the heard line left), four not decided.
- The 65 heard, held to the checks with planning's ruling (a ritual's line exempt from the item check only): 52 pass; 13 would now be withheld and asked once more (off_item 10, third_person 2, narration 1). None of the 65 was a ritual's line, so the exemption moves none. The ten off_item include "Morning." (a goal's item, not exempt), "Hey Ryan. [EMOTION:curious]", "I'm trying to remember a thing" and "I'll hold that thought for a bit", and two that a reader may count on their item ("Hey, you've been pretty quiet in there. Good stuff?" for a headphones note; "Where do the headphones live...").
- "Bears on the item" is LOOSER than 660's: `bears_on_exchange`'s share (0.6 of a quote's tokens), turned onto a line and its item, would have refused 56 of these 65 heard lines. The bar built is ONE shared content token (`cooling.tokens`, cut to its first 5 letters) with the item's subject, note, why or cause (`l4.bears_on_item`).
- Planning's ruling: a ritual's line (the morning greeting, welcome back, a goodnight; `l4.GREETING_ORIGINS`) is exempt from that item check and from no other (third person, narration, `tag_alone` and the thinking filter still apply). The night's briefing offer is not exempt. The arrival-wake greeting is a presence turn and never reaches the words job.

### (ii) 632's ten lulls, re-run

- Harness: `tests/bench690/lulls.py` (632's harness to the lull; the words through `l4.words` on an engine with `RemarkHold(speak=l4.speakable, check=l4.check_run)`, as `app.py` wires it; l4's own door opened with `want=1e3`, frame inputs as 632's).
- Unit: `systemd-run --user --unit=bench690-arms --collect -p WorkingDirectory=/home/ryan/build/wt-690 -p EnvironmentFile=.../deploy/gx10-2/box.env -p EnvironmentFile=-~/.config/hexapod/speech-box.env /bin/bash bench690.sh` (`bench/690/bench690.sh.txt`).
- Run: 2026-11-29T06:09:29.200Z to 06:12:18.902Z, level 0.9, sessions `bench-690-*`; dump re-taken read-only 2026-11-29T06:08:23.830Z (`tests/bench645/dump.py dump.json --days 1 --turns-of bench/646/arms-own.jsonl`). Raw: `bench/690/lulls.jsonl`, `journal.txt`.
- Every one of the ten rested on the same item as 632's: "found 1 find a stable ichiko aoba track". Eight turns are 632's; 43891 and 43869 held here (the replies differ run to run) and 43777 and 43752 turned instead.

| # | turn | his turn | outcome | first line, then the second |
|---|---|---|---|---|
| 0 | 43956 | No, I saw a gall. | dropped (off_item, twice) | "I have to be honest here: the note I've been carrying is garbled..." then "Changing the subject -- I found one thing worth saying." |
| 1 | 43954 | ...a seagull in the rear view mirror? | spoken | "On another subject, I found a stable Ichiko Aoba track." |
| 2 | 43949 | Wow, that's a great story. | spoken | "Changing the subject -- I found a stable Ichiko Aoba track I'd been looking for." |
| 3 | 43947 | ...the time a goose stole your sandwich. | dropped (third_person, then off_item) | "...If \"Allison doesn't like you\" has..." then "The goose got the sandwich, by the way." |
| 4 | 43943 | No, I'm not good. | spoken on the retry | "Hey Ryan." (off_item) then "Changing the subject, but I found a stable Ichiko Aoba track for you." |
| 5 | 43915 | Yeah, I'm here a lot. | spoken | "Changing the subject, but I found a stable Ichiko Aoba track." |
| 6 | 43899 | Well you're on an AC... | silent (its own choice) | "" |
| 9 | 43871 | Commute yourself for a while. | spoken | "On another subject, I found a stable Ichiko Aoba track worth keeping for later." |
| 11 | 43777 | We need a radish brush, Reachy. | spoken | "Changing the subject, I found a stable Ichiko Aoba track worth keeping." |
| 12 | 43752 | Yep, no music for now I guess. | recorded spoken: a tag alone | "[EMOTION:thinking]" |

- THIS TABLE PREDATES `tag_alone`. Spoken of ten: 6 lines with words (each said as a change of subject, each on the item), beside 632's 4 of 10. Row #12 was recorded `spoken` and is an emotion tag with no words; 660's `tag_alone` was added to the checks after this run (`l4.UNSPEAKABLE_TAG_ALONE`), so on this tree it is withheld and asked once more. Not re-run.
- 2 dropped unspoken after the second ask (off_item twice; third_person then off_item), 1 its own silence, 0 INSTEAD.
- Nothing of either drop reached the speaker: the hold withheld both attempts (state SILENT, text on the `turns` row).
