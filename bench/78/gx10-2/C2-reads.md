# Part C follow-up: the seed, and the 262 s pair

## (1) The engine exposes NO per-request seed. The RNG is process-global.

Searched `model.py` (55,829 B), `streaming.py` and `sampling.py`, all extracted
from the pinned image.

- **`model.py` and `streaming.py` contain no seeding at all** — no
  `manual_seed`, no `torch.Generator`, no `seed` argument. (`streaming.py:9,36,207`
  match "Generator" only as `typing.Generator`, the return annotation.)
- The only seeding in the whole path is the **server's**, `openai_server.py:106-110`:

```python
def _seed_rng(seed: int) -> None:
    """Seed PyTorch CPU and CUDA RNGs for reproducible sampling."""
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
```

  called at `:374` (streaming path) and `:460` (mp3/zip), inside the lock.

- Randomness is consumed at **`sampling.py:66`**:

```python
return torch.multinomial(F.softmax(logits, dim=-1), 1).squeeze(-1)
```

  **with no `generator=` argument**, so it draws from the process-global default
  generator. `sample_logits` is called from `streaming.py:82, 144, 249, 315`.

**This is why removing the lock destroyed reproducibility completely rather than
partially.** Two concurrent requests do not merely interleave their sampling —
each calls `torch.manual_seed` at the start of its own generation, *resetting the
global stream under the other mid-flight*.

### The smallest patch that would give each request its own generator

Four files, all additive, all defaulting to today's behaviour:

1. **`sampling.py:32-41`** — add `generator: Optional[torch.Generator] = None` to
   `sample_logits`, and pass it at `:66`:
   `torch.multinomial(..., 1, generator=generator)`. `torch.multinomial` accepts
   it directly; `topk`, `sort`, `softmax` and `argmax` are deterministic and need
   nothing.
2. **`streaming.py`** — add the same parameter to `fast_generate_streaming`
   (`:19`) and `parity_generate_streaming` (`:192`), which already thread
   `temperature`, `top_k`, `top_p`, `do_sample` to all four `sample_logits` call
   sites; pass it through at `:82, 144, 249, 315`.
3. **`model.py`** — add it to `generate_voice_clone_streaming` (`:868`) and put it
   in `stream_kwargs` (`:960-975`) beside `do_sample`.
4. **`openai_server.py`** — build one per request instead of calling `_seed_rng`:
   `g = torch.Generator(device=tts_model.device); g.manual_seed(seed)` and pass
   `generator=g`. The generator must be created on the **CUDA** device, since
   that is where `multinomial` runs.

**Cost and risk.** It is a patch to three third-party files rather than one, so
it is a `deploy/` patch applied at run time like the others, and it changes the
sampling call signature in a package we do not own. The default (`generator=None`)
is byte-identical to today, so an unmounted or partially applied patch cannot
alter the voice. **What it does not fix by itself is the CUDA graphs**: the
predictor and talker run captured graphs, and whether the sampling call inside
them honours a passed generator is unread — that is the first thing C.2 would
have to check, not assume.

## (2) The 262 s pair: a runaway generation, cause identified

**Both requests hit `max_new_tokens` exactly.**

    7,864,320 bytes / 2 / 24,000 Hz = 163.84 s of audio
    163.84 s x 12.5 codec steps/s  = 2,048 steps
    model.py:191   max_new_tokens: int = 2048

For clauses of **65 and 64 characters**, which normally render in ~4 s. The
engine never emitted EOS and ran to its cap, twice, in the same pair.

| arm | median audio | max | runaway (>20 s) |
|---|---|---|---|
| lock=whole rep 1 | 3.16 s | 4.56 s | **0 / 12** |
| lock=whole rep 2 | 3.16 s | 4.56 s | **0 / 12** |
| lock=none rep 1 | 4.52 s | **163.84 s** | **2 / 12** |
| lock=none rep 2 | 4.12 s | 6.00 s | 0 / 12 |

**Zero runaways in 24 serialised requests; two in 24 concurrent, both in one
pair.** The 1 Hz record adds nothing to this — the stand-in was resident and the
box was otherwise quiet — and the container log went with the container
(`--rm`), so the chunk cadence inside those 262 s is not recoverable.

### It is the same defect as the reproducibility loss

The mechanism in (1) explains it. `sample_logits` draws from the global RNG while
the *other* request calls `torch.manual_seed` mid-generation, so the token stream
degenerates and the EOS token is never sampled. That both requests of the pair
ran away together, to the identical byte, is what mutual corruption of one shared
stream looks like — not two independent failures.

**So the tail and the seed are one question, not two.** A per-request generator is
the candidate fix for both, and C.2 should measure termination (audio seconds per
request against the ~4 s expectation) as a first-class outcome alongside the
cushion, not only reproducibility.

**Not established:** that the generator fixes it. The runaway is 2 of 24, so C.2's
n = 24 pairs gives 48 concurrent requests and would see ~4 at the observed rate —
enough to notice its absence, not enough to prove it. And if the CUDA graphs
ignore the passed generator, the fix will change nothing while appearing correct.
