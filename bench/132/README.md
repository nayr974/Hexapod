# bench/132 -- task 132 B2, the structured gist

* `gist-system-two-lines.patch` -- the prompt, HELD and not applied. gx10-1
  applies it as its own commit at the landing; this box's parser is already in
  the tree and is correct against today's unlined answers.
* `bench_two_lines.py` -- the interleaved old/new bench against Tier B on
  :8004, 40 calls each. Writes a row per call and the two `/metrics` scrapes.
* `two-lines-<stamp>.json` / `.md` -- its output, the record the ceiling is set
  from.

**The frames this bench sends are images of Ryan's home.** They live on
`/dev/shm` for the run and nowhere else, never under the repo, and the removal
is recorded in the results. Nothing here writes a description to disk: the bench
records `completion_tokens`, `finish_reason`, latency, the engine's `_count`
deltas and the PARSED enum and number -- never the sentence.
