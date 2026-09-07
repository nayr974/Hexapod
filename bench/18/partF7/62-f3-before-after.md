# F3: becoming.comprehend, the night against the re-run

Both rows are the same faculty on the same corpus (service day 2026-09-06) on
the same box and the same Tier A engine. The only difference is the code:
`26d5407` sizes the deadline from the input and takes the streaming path.

| | night, 2026-09-07T08:45Z (90 s constant) | re-run, 2026-09-07T09:36Z (sized + streamed) |
|---|---|---|
| method | complete_json | stream_turn |
| deadline | 90.0 s (`MODEL_TIMEOUT_S`, rules s4) | 326.9 s (90 s floor + est. input x 0.0006 + 1600 x 0.13, clamp 780 s) |
| call wall | 90,003.37 ms, gave up at the deadline | 65,057.61 ms, finish_reason stop |
| deadline used | 100.0 % | 19.9 % (261.8 s unspent) |
| ttft | null (no response) | 442.76 ms |
| prompt tokens | null (unrecoverable) | 52,083, of which 51,744 cached (99.3 %) |
| completion tokens | null | 649 |
| prefix cache hit (vLLM heartbeat) | 93.8 % | not sampled; the ledger's cached_tokens is 99.3 % |
| exemption | past_prefill false at age_s 87.7 | tagged ambient_exempt: past_prefill |
| digest | none written | 8 fields, `state.mind.becoming` at 09:36:57.636Z |

Estimator against the engine's count: the sized deadline of 326.9 s back-solves
to an input estimate of ~48,167 tokens (326.9 = 90 + t x 0.0006 + 208), against
the engine's 52,083 -- the word-budget estimate was 7.5 % low. The 1,600-token
output allowance (208 s of the deadline) was high: the digest was 649 tokens.
Decode rate: 649 tokens in 64.61 s after ttft = 10.05 tok/s, which is the
0.13 s/token constant the deadline is built on, confirmed by the call it sized.

Caveat: the re-run's 0.44 s ttft is a warm prefix cache -- the night's own
failed attempt left the corpus in it. A cold run would add the night's measured
~34 s of prefill, i.e. ~99 s, still 3.3x inside 326.9 s and still outside 90 s.
