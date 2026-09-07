# Task 14 Part F.6: the cancellation probe

Does vLLM abort a **non-streaming** request when the client cancels it?

The yield rule's second half aborts an in-flight ambient Tier A call when a
voice turn is admitted. A streaming call is aborted by closing the stream
(task 11, `chat.abort`). `complete` and `complete_json` — the appraiser and the
history summariser — are not streaming, so the only lever is cancelling the
pending request, and the question is whether that reaches the engine or whether
the tokens keep being generated with nobody listening. If they do, the two
consumers have to move to the streaming path for the abort to be real.

Versions and the box: `00-versions.txt`. Script: `cancel_probe.py`.

## The three runs

| file | arm | command |
|---|---|---|
| `01-cancel-arm.json` | cancel, from a busy engine | `uv run python bench/14/partF6/cancel_probe.py --arm cancel --watch 20` |
| `02-cancel-and-control.json` | cancel + control, both from idle | `uv run python bench/14/partF6/cancel_probe.py --arm both --watch 25 --wait-idle` |
| `03-cancel-clean.json` | cancel, from idle | `uv run python bench/14/partF6/cancel_probe.py --arm cancel --watch 20 --wait-idle` |

Each arm is **one** request: priority 1, `max_tokens` 300, `temperature` 0,
thinking off, 65 prompt tokens, to `tier-a` on `127.0.0.1:8000`. The cancel arm
cancels the `httpx` future at 1.0 s and then samples
`vllm:num_requests_running` every 0.5 s.

## The numbers

| | `01` | `02` | `03` |
|---|---|---|---|
| at (UTC) | 02:02:44 | 02:04:04 | 02:05:39 |
| running before | 1 | 0 | 0 |
| cancelled at | 1.011 s | 1.011 s | 1.011 s |
| running back to baseline | **3.568 s** | **6.104 s** | **4.593 s** |
| i.e. after the cancel | **2.56 s** | **5.09 s** | **3.58 s** |

**The control**, same request, not cancelled (`02-cancel-and-control.json`):
**48.79 s**, 300 completion tokens, `finish_reason: "length"`, 65 prompt
tokens — 6.1 tok/s under the load the box was carrying.

## The answer

**vLLM aborts a cancelled non-streaming request.** The uncancelled call needs
48.8 s; every cancelled one is off the engine within 2.6–5.1 s of the cancel.
Cancelling the pending `httpx` POST closes the connection and the engine stops
on the disconnect, exactly as it does for a closed stream.

So the abort is real on the non-streaming path, and the appraiser and the
summariser stay on `complete_json` / `complete`. The gateway cancels the
request's own future rather than the caller's task
(`ModelGateway._post`, `_Ambient`), so the caller sees `AmbientAborted` and not
a `CancelledError` it must guess the meaning of.

**Caveats.** The box was serving task 15's ten-turn run on the robot
throughout, so the gauge carries other requests: `01` starts from a baseline of
1 and `03` sees a second request arrive at 2.5 s. That is why three runs are
recorded rather than one, and why the claim is made against the **48.8 s
control** rather than against a clean zero — no arrangement of the other
traffic makes a still-computing 300-token request disappear from the gauge
inside five seconds. The few seconds between the cancel and the gauge falling
are vLLM's own disconnect detection, and they are the reason the abort is
worth measuring rather than assuming.
