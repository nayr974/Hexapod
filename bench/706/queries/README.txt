Brief 706. gx10-1 reads ran as: ssh ryan@192.168.88.1 'timeout 120 python3 -' < queries/qN.py.txt > NN-*.txt
(the live store opened file:...hexapod.db?mode=ro; indexed reads). Box clock in 01 and 07.
q1 -> 01 (person and presence_sample events), q2 -> 02 (room history candidates), q3 -> 03 (11-29 sources),
q4 -> 04 (gate row and person row shapes), q5 -> 05 (perception event census, gate room values 11-29),
q6 -> 06 (schema), copy.py.txt -> 07 (the ONE /tmp copy on gx10-1: a 36 MB READ-ONLY SUBSET, not the
6.5 GB store, because CLAUDE.md puts a bulk NVMe write on gx10-1 behind the engine stopping and this brief
allows no restart; scp'd to the scratchpad, removed on gx10-1 in the same call, `ls` shows it gone).
q8 -> 09b-key-migrated.jsonl (992 rows, used only by explore4/explore5 on
dryrun.db = the copy plus those rows), q9 -> 09-gate-room-reads.jsonl (every gate room read since 10-25, 29,525; the room field exists from 2026-11-26), q10 -> 10, q11 -> 11 (the 245 deviations and
the expectation-tagged rows), listdev.py.txt formats 11 into 12.
explore*, rules, silence, hourly: the local analysis that chose the rule, on the scratch copies; 08 holds
their output. 13 is the new test file red on the pre-fix code; 14 the tool's dry run on the copy.
AMENDMENT (planning: a silent key closes at its LAST ROW). The first copy was removed at the first build's end, so
q12.py.txt re-read the same rows read-only as stdout (no /tmp copy on gx10-1), cut at that copy's clock
2026-11-30T02:11:24Z -> 19b-reread-rows.jsonl.gz; both.py.txt -> 19 (the agreement and the fold both ways; its
last-row+3600 figures equal the first build's 08/14: 5/542, 801 spans). 20: the new test red on 881dc3814's tool and
the mutations. 21: the dry run with the rule. 22: tests/rules/ in full. 23: the touched tests.
