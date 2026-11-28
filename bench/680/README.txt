Brief 680 bench, gx10-2 -> gx10-1 Tier A (qwen3.8-flash-next, port 18300 from the
live argv), 2026-11-28T19:35:47Z-19:38:15Z, tree w680 over c9a925a0.

  dump.py OUT.json --days 30 --search 0 --ordinary 20 --followup 0   (read_at 19:35:39.226Z)
  make_copy.py OUT.json MASTER.db
  tests/bench680/replay.py OUT.json MASTER.db replay.jsonl --limit 20

Twenty of his ordinary turns, each replayed in both arms back to back, order
alternated. The sessions are bench-680-{one,two}-<i>. The arms are
one (BRAIN_FIRST_CLAUSE_ONE_REQUEST on) and two (off). Priority 2, over
one multiplexed ssh plus curl. No TTS. The gap is MODELLED: clause 1's voice
request less clause 0's, less results 29's expected audio for clause 0.
Dries inside a clause are not modelled.

                         one (n)            two (n)
requests == 1            20/20              5/20 (no cut: one-clause replies)
submit -> first delta    1528 med (20)      1594 med (20)
cut -> clause 1 request  740 med, 2151 max (12)   2008 med, 3872 max (15)
paired diff, two - one   1085 ms median (10 utterances with clause 1 in both)
request 2 lead           --                 1495 med, 3569 max (15)
modelled gap > 0         1 of 12 (max 371)  7 of 15 (max 1250)
clause 0 same words      0 of 20 pairs: each arm is a fresh sampled
                         generation, so a replay cannot hold the words
                         equal. The test holds them equal for the same
                         text (test_the_first_clause_is_the_same_words_...).

The lead here is larger than 679's live 731 ms because every request goes
through ssh plus curl at priority 2, so the paired difference is the bench's
and not the robot's. Read his first twenty live replies for that.
