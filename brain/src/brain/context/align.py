"""Padding the stable prefix to a whole attention block.

REWRITE-PLAN 6.1: "The hybrid model caches in 1,600-token blocks, so the
stable prefix must end on a block boundary and the volatile tail must be as
short as the rules allow." Task 03 measured the lever: 13,630 -> 14,400
tokens of prefix moved `cached_tokens` p50 from 11,200 to 12,800
(`docs/results/03-layout-and-prefix-levers.md`, Part B).

**TASK 11 (2026-09-06) SAID THE 1,600 IN THAT SENTENCE WAS NOT THIS ENGINE'S
BLOCK.** On the vLLM 0.28.0 engine of the day it was not: tasks 10 and 11
measured every `cached_tokens` Tier A reported to be a multiple of **1,568**
(`docs/results/11-brain-slice-2.md`, D.2 "the engine's cache block is 1,568,
not 1,600"), the engine's own startup line said 1568, and `/metrics` published
1568 on the `block_size` label of `vllm:cache_config_info`. On that engine all
three instruments agreed, so `resolve_block_size` ranked them -- env pin, then
`/metrics` ("the authority"), then the unit log, then a compiled-in 1,568 --
and a brain with no pin still started on a number.

**CORRECTED 2026-09-25. ON THE ENGINE THIS BRAIN NOW SERVES, ALL THREE OF
THOSE RANKS ARE WRONG, AND `/metrics` IS THE WORST OF THEM.** The engine is
the Qwen3-8B flash build (`deploy/qwen38-flash-*`), and it caches in
**1,600**-token blocks. Two instruments, neither of them `/metrics`:

1. **The engine's own startup line.** `Setting attention block size to 1600
   tokens` -- the same line `LOG_BLOCK_RE` below matches, from this engine's
   serve.
2. **The cache's own hit granularity.** Every non-zero `cached_tokens` this
   engine has reported since its serve line -- **n = 2,201** -- has a GCD of
   exactly **1,600**, with **zero** violations of `% 1600 == 0`. The cache
   hits in 1,600-token steps, which is what "the block" means.

**And `/metrics` says 4.** The live `vllm:cache_config_info` line carries
`block_size="4"`, which `METRICS_BLOCK_RE` matches exactly and which is not
this engine's cache block by either instrument above. A brain that trusted
"the authority" would pad the stable prefix to a multiple of 4 -- i.e. would
not align it at all -- and the seal would land inside a real block, so a fixed
fraction of the prompt is re-prefilled on every single call. That is task 55
Part D, in full, and it would be silent: the padding still "works", the log
line still prints a tidy `N -> M`, and only `cached_tokens` would say.
1,568 is worse again: it is the value task 11 proved right for an engine that
is gone and this file kept as a fallback, so an unpinned brain would have
mis-aligned against a number no instrument on this box reports.

**So there is exactly one source now, and it is not a source the brain can be
wrong about quietly: `BRAIN_PREFIX_BLOCK`, required.** No default, no
`/metrics` fallback, no log fallback. `resolve_block_size` raises
`BlockSizeUnset` when it is absent or not a positive integer, the brain
refuses to start, and the refusal names the variable -- because the operator
who hits it needs to be told what to set, not sent to read this file. The
number to set on gx10-1 is **1600**, and `deploy/brain.env.example` carries it
uncommented for exactly this reason.

`block_size_from_metrics` and `block_size_from_log` are KEPT as readers, and
they are still worth having: they are how a human asks the engine what it
claims. They are no longer how the brain decides. Do not re-promote either
one to a fallback without re-running instrument 2 above on the engine of the
day -- the GCD of the cache's own hits is the only one of the three that
cannot be a stale label.

The source is logged at startup and reported on `/health` (`prefix_block`), so
"where did this number come from" is never a guess.

The count comes from Tier A's own tokenizer, once at startup, exactly as
`bench/03/loadgen.py:align_prefix` counted it: POST {root}/tokenize -- on the
root app, not under /v1 -- with the **messages** form, `add_generation_prompt`
false, `add_special_tokens` false, and the same
`chat_template_kwargs.enable_thinking = false` the interactive turn sends.
`bench/03/logs/preconditions.md`: "the two forms count different things ...
Whichever form the load generator uses to build the request is the form it
must use to count, or the padding will be off by the template."
"""

from __future__ import annotations

import dataclasses
import logging
import math
import os
import pathlib
import re
import threading
from collections.abc import Callable

from .blocks import WORDS_PER_TOKEN, TokenCounter

#: THE 1,568 THAT USED TO LIVE HERE IS GONE (2026-09-25). `DEFAULT_BLOCK_TOKENS
#: = 1568` was the production fallback -- the number an unpinned brain aligned
#: to with a WARNING. It was right for the 2026-09-06 engine and is wrong for
#: this one (see the module docstring: the cache hits in 1,600-token steps,
#: n = 2,201, GCD 1,600), and a fallback is exactly the shape of mistake that
#: does not announce itself. There is no fallback now: `resolve_block_size`
#: raises without `BRAIN_PREFIX_BLOCK`.
#:
#: This one remains, and it is a STAND-IN FOR TESTS AND HAND-BUILT ALIGNERS
#: ONLY -- the keyword default of `PrefixAligner(block=...)` and
#: `ContextAssembler(block=...)`, so a unit test can build one without an
#: engine. THE BRAIN NEVER REACHES IT: `app.py` passes
#: `resolve_block_size(...).tokens` explicitly, and that call raises rather
#: than returning anything. 1,600 because that is what this box's engine
#: caches in; if it is ever the number a running brain used, something above
#: it stopped passing `block=` and that is the bug.
BLOCK_TOKENS = 1600

#: BRIEF 405: THE BUDGET IS TWO HALVES, THE ESTIMATES AND A WALK.
#:
#: Until 405 this was one number, 10, and every count was an estimate step.
#: On 2026-11-08 under Gemma 4 (block 32) the boot seal and four reseals spent
#: all ten without landing ("10 token counts did not reach a multiple of 32
#: (started at 14846, last count 14910)"). The live `/tokenize` showed the
#: filler was not the cause -- all 63 words cost one token in every position
#: -- the search was: its per-word estimate was `(count - base) / words`,
#: which carries the 33-token header, so at one word it read 35 tokens a word
#: and the steps crept 1, 2, 3, 4, 5, 5, 4, 3, 2 to two tokens short.
#:
#: `ALIGN_ESTIMATE_ITERS` is the old ten, kept for the estimate steps. The
#: walk then moves one filler unit a count and needs at most one block of
#: them, because the filler is measured to cost exactly one token a unit
#: (`measure_filler`): 32 on Gemma. `ALIGN_WALK_MAX` bounds it on a big block,
#: where the estimates have already come within a unit or two and 64 is far
#: more than a walk there takes; the walk's own bound is
#: `min(block, ALIGN_WALK_MAX)`. `MAX_ALIGN_ITERS` is their sum and is the
#: most counts the loop can make, never what it usually makes (two to four).
ALIGN_ESTIMATE_ITERS = 10
ALIGN_WALK_MAX = 64
MAX_ALIGN_ITERS = ALIGN_ESTIMATE_ITERS + ALIGN_WALK_MAX

#: BRIEF 436: WHAT AN ELASTIC CUT LEAVES THE SEAL. The warning's `trim` is the
#: least cut that seals at the lower boundary, and it leaves that seal with
#: zero slack -- one more token of prompt and it skips again. The elastic span
#: is shortened by `trim + ALIGN_SLACK`, so the re-aligned seal reports
#: `slack == ALIGN_SLACK`; the span's budget is `ALIGN_HEAD` (measured, with
#: the filler's closing) plus this, which is the largest cut any skip needs.
#: 13 is the brief's number: 7 under a 1,600 boundary with a 34-token header
#: trims 28 + 13 = 41.
ALIGN_SLACK = 13


@dataclasses.dataclass(frozen=True)
class ElasticSpan:
    """BRIEF 436: the stable prefix's one elastic span, as its renderer sees it.

    `render(k)` is the WHOLE prefix with the span's last `k` droppable parts
    left out (`render(0)` is the prefix as written); `parts` is how many it
    has. The words are the prompt author's (`context.bootstrap.render_elastic`
    reads the marker), so a cut never invents or rewrites text.
    """

    render: Callable[[int], str]
    parts: int
    #: Where the span lives, for the line and `/health.context.seal`.
    name: str = ""

#: `BRAIN_TIER_A_LOG`'s default: where `deploy/tier-a-vllm.service` sends the
#: engine's stdout ("WHERE THIS UNIT LOGS").
DEFAULT_TIER_A_LOG = "~/.local/state/hexapod/log/tier-a-vllm.log"

#: The engine's startup line, verbatim on this box:
#: "Setting attention block size to 1568 tokens to ensure that attention page
#: size is >= mamba page size."
LOG_BLOCK_RE = re.compile(r"Setting attention block size to (\d+) tokens")
#: `vllm:cache_config_info{...,block_size="1568",...}` on `/metrics`. The
#: label boundary matters: the same line carries `mamba_block_size="16"`,
#: `user_specified_block_size="False"` and `_block_size_resolved="True"`.
METRICS_BLOCK_RE = re.compile(r'[{,]block_size="(\d+)"')

_LOG = logging.getLogger(__name__)

#: THE FILLER'S HEADER, AND SINCE BRIEF 383 THE ONLY ONE.
#:
#: Until 383 the header ended "It carries no instruction and no content;
#: ignore it.)", and under the `per_turn` layout the newest unsealed lines of
#: the conversation are appended AFTER the padding (`history.py`,
#: `SessionHistory.per_turn_body`), so the last instruction the model read
#: before his newest words told it to ignore what followed. Gx10-2's read of
#: the 2026-11-07 04:19Z exchange found exactly that shape on every turn, and
#: Ryan's report was "it often acts like it has no idea what was just said by
#: it or to it". Task 110 B.1 had built this text as a candidate behind
#: `BRAIN_ALIGN_HEAD_CONTINUES`, which was absent live; 383 RETIRES THE SWITCH
#: rather than defaulting it, so there is one header and no arm.
#:
#: **BRIEF 384 (the planning session's addition): THE SENTENCE NAMES WHAT IS
#: ABOVE AND WHAT FOLLOWS.** 383's text said the lines above were "your own
#: recent speech", which under `per_turn` is false -- the sealed region holds
#: both sides of the conversation -- and pointed at padding rather than at
#: the newest lines. The sentence inside the parentheses is now planning's,
#: verbatim; the frame around it (the title, the parentheses) is unchanged.
#:
#: **ITS TOKEN LENGTH IS 33, ONE UNDER THE 34 IT WAS, AND THAT IS THE WHOLE
#: COST ARGUMENT.** It sits INSIDE every filler run, so its length is what the
#: filler must make up for; a header that crosses a block boundary is not
#: free, one token shorter is one filler word more, which is. 34 does not fit
#: the fixed sentence in the unchanged frame; 33 is the nearest, counted
#: 2026-11-07 under Qwen3.5-4B, Qwen3.8-Flash-Next-NVFP4, Qwen3.6-35B-A3B-NVFP4
#: and Qwen3.8-27B-NVFP4 (34 each for 383's text and the retired one), held by
#: `test_the_header_holds_its_token_length`.
ALIGN_HEAD = (
    "\n\n## Block alignment filler\n\n(The lines above are the conversation so far, both "
    "sides, in order; the sealed part ends here and the newest lines follow.)\n")


def align_head() -> str:
    """The header the filler uses. One header since brief 383; kept as a
    function because `align_filler` and the bench scripts call it."""
    return ALIGN_HEAD

# Short, common words, one BPE token each, so the count moves in steps of one
# and an exact multiple is reachable. Taken from bench/03/loadgen.py's
# ALIGN_WORDS; the order here is a fixed cycle rather than that script's
# seeded draw, which is deterministic on any machine without carrying an RNG.
ALIGN_WORDS = tuple((
    "the of and to in a is it that for on with as at by from or an be this are was not but they "
    "will can has had one all you we she its their there when what which who how why then than "
    "into over about after before under while some more most other such only own same few both each"
).split())


def align_filler(words: int, units: tuple[str, ...] | None = None) -> str:
    """`words` filler units under a labelled header. Deterministic: identical
    text for the same count and units on every run, process and machine, and
    ``align_filler(w)`` is a prefix of ``align_filler(w + 1)``.

    `units` is the cycle `measure_filler` kept for this tokenizer (brief 405);
    `None` is `ALIGN_WORDS`, which is what every tokenizer measured so far
    keeps whole."""
    if words <= 0:
        return ""
    cycle = units or ALIGN_WORDS
    return align_head() + " ".join(cycle[i % len(cycle)] for i in range(words)) + "\n"


# --------------------------------------------------------------------------
# brief 405: the filler measured once per tokenizer, and the search counted
# --------------------------------------------------------------------------

#: Fewer one-token words than this and the filler falls back to a unit cycle
#: (the brief's number).
FILLER_MIN_UNITS = 8

#: The fallbacks, in order, each measured the same way before it is used. A
#: space-separated letter costs one Gemma token; a space-separated DIGIT costs
#: TWO (the space and the digit, measured 2026-11-08 on gx10-1's `/tokenize`),
#: so the letters come first and the digits are only the last thing tried.
FALLBACK_CYCLES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("letters", tuple("abcdefghijklmnopqrstuvwxyz")),
    ("digits", tuple("0123456789")),
)


@dataclasses.dataclass(frozen=True)
class FillerUnits:
    """The filler cycle a tokenizer was measured to count one token a unit.

    `source`: `words` (all of `ALIGN_WORDS`), `words-kept` (the subset that
    cost one, re-measured as a cycle), `letters` / `digits` (a fallback),
    `unproven` (nothing measured clean; `ALIGN_WORDS` is used and the walk is
    all that lands it), or `unmeasured` (a counter with no `tokenizer_id`:
    the tests' stubs, never the live counter).
    """

    units: tuple[str, ...]
    source: str
    tokenizer: str | None = None
    #: positions measured, and how many of them cost exactly one token
    positions: int = 0
    one_token: int = 0
    #: `/tokenize` counts the measurement spent
    calls: int = 0
    #: What the filler costs beyond `ALIGN_HEAD` and its units: the closing
    #: newline, ONE token on Gemma 4 (head 33, one word 35). The first
    #: estimate adds it; before 405 it did not, so a base whose
    #: `base + head + 1` sat on a boundary overshot it by one -- the opening
    #: move of every live failure. 0 when unmeasured, the stubs' old shape.
    closing: int = 0

    def as_dict(self) -> dict[str, object]:
        return {"tokenizer": self.tokenizer, "source": self.source,
                "units": len(self.units), "positions": self.positions,
                "one_token": self.one_token, "calls": self.calls,
                "closing": self.closing}


UNMEASURED = FillerUnits(ALIGN_WORDS, "unmeasured")

#: One measurement per tokenizer per process: the boot measures, every seal
#: after it reads this. Keyed by the counter's `tokenizer_id` (the engine's
#: model name, `tier_a_counter`), so a different model name measures again.
_FILLER_BOOK: dict[str, FillerUnits] = {}
_BOOK_LOCK = threading.Lock()
_SEARCH: dict[str, object] = {}


def _fresh_search() -> dict[str, object]:
    return {"aligns": 0, "already_aligned": 0, "landed": 0, "landed_by_walk": 0,
            "walk_steps": 0, "walk_steps_max": 0, "retargets": 0, "failures": 0,
            "last": None}


def reset_filler_book() -> None:
    """Forget every measurement and zero the search counters (tests only)."""
    with _BOOK_LOCK:
        _FILLER_BOOK.clear()
        _SEARCH.clear()
        _SEARCH.update(_fresh_search())


reset_filler_book()


def _unit_costs(count_tokens: TokenCounter, cycle: tuple[str, ...]
                ) -> tuple[list[int], int, int]:
    """Each unit's marginal cost IN PLACE: `count(head + u1 .. uK + "\n")` for
    K = 1 .. len + 1, differenced. Entry j is unit `j`'s cost after unit
    `j - 1`; unit 0's is read at the wrap, after the cycle's last unit, which
    is where it sits in every filler longer than one cycle. Also returns the
    first count, from which `measure_filler` reads the closing cost."""
    seq = list(cycle) + [cycle[0]]
    counts = [count_tokens(ALIGN_HEAD + " ".join(seq[:k]) + "\n")
              for k in range(1, len(seq) + 1)]
    deltas = [b - a for a, b in zip(counts, counts[1:], strict=False)]   # units 1 .. len-1, then 0
    return [deltas[-1]] + deltas[:-1], len(counts), counts[0]


def measure_filler(count_tokens: TokenCounter, tokenizer: str,
                   logger: logging.Logger | None = None) -> FillerUnits:
    """Brief 405 (1): measure the filler once against the live tokenizer.

    Keeps the `ALIGN_WORDS` whose marginal cost is exactly one token where
    they sit; when fewer than `FILLER_MIN_UNITS` qualify, or the kept subset
    does not count one a unit as a cycle of its own, falls back to the letter
    cycle and then the digit cycle, each measured the same way. Logged ONCE,
    with its counts. 64 counts of a short text on the live tokenizer, which
    is also what it costs when every word qualifies, as all 63 do on Gemma 4.
    """
    log = logger or _LOG
    head = count_tokens(ALIGN_HEAD)

    def closing(first: int) -> int:
        # one unit costs one token by the time this is asked
        return max(0, first - head - 1)

    costs, calls, first = _unit_costs(count_tokens, ALIGN_WORDS)
    calls += 1
    kept = tuple(w for w, c in zip(ALIGN_WORDS, costs, strict=True) if c == 1)
    found: FillerUnits | None = None
    if len(kept) == len(ALIGN_WORDS):
        found = FillerUnits(ALIGN_WORDS, "words", tokenizer, len(costs), len(kept), calls,
                            closing(first))
    elif len(kept) >= FILLER_MIN_UNITS:
        again, more, first = _unit_costs(count_tokens, kept)
        calls += more
        if all(c == 1 for c in again):
            found = FillerUnits(kept, "words-kept", tokenizer, len(costs), len(kept), calls,
                                closing(first))
    if found is None:
        for name, cycle in FALLBACK_CYCLES:
            unit_costs, more, first = _unit_costs(count_tokens, cycle)
            calls += more
            if all(c == 1 for c in unit_costs):
                found = FillerUnits(cycle, name, tokenizer, len(costs), len(kept), calls,
                                    closing(first))
                break
    if found is None:
        found = FillerUnits(ALIGN_WORDS, "unproven", tokenizer, len(costs), len(kept), calls)
        log.warning(
            "prefix filler: measured once against %s: %d of %d filler words cost exactly "
            "one token in place, and neither the letter nor the digit cycle counts one a "
            "unit (%d token counts); the walk alone lands the seal, costs %s",
            tokenizer, len(kept), len(costs), calls, sorted(set(costs)))
        return found
    log.info(
        "prefix filler: measured once against %s: %d of %d filler words cost exactly one "
        "token in place (%d token counts); filler units: %s (%d), closing %d token(s)",
        tokenizer, len(kept), len(costs), calls, found.source, len(found.units),
        found.closing)
    return found


def filler_for(count_tokens: TokenCounter, logger: logging.Logger | None = None) -> FillerUnits:
    """The measured filler for this counter's tokenizer, measuring it once.

    A counter without `tokenizer_id` is a stub and gets `ALIGN_WORDS`
    unmeasured, so no test's call count moves. The lock is held across the
    measurement: the boot and a reseal's worker thread asking at once measure
    once, not twice.
    """
    tokenizer = getattr(count_tokens, "tokenizer_id", None)
    if not tokenizer:
        return UNMEASURED
    with _BOOK_LOCK:
        known = _FILLER_BOOK.get(tokenizer)
        if known is None:
            known = measure_filler(count_tokens, tokenizer, logger)
            _FILLER_BOOK[tokenizer] = known
        return known


def alignment_health() -> dict[str, object]:
    """`/health.prefix_alignment`: the filler measurement and the search.

    `filler.measurements` is how many tokenizers were measured this process
    (1 after a healthy boot, never one per seal); `filler` names the latest.
    `search` counts every `PrefixAligner.align` since boot: `landed_by_walk`
    and `walk_steps_max` say how often and how far the one-unit walk had to
    go, `retargets` how often a count passed its boundary and settled on the
    next, and `failures` is the number that used to be a WARNING per seal.
    """
    with _BOOK_LOCK:
        latest = list(_FILLER_BOOK.values())[-1] if _FILLER_BOOK else UNMEASURED
        filler = dict(latest.as_dict(), measurements=len(_FILLER_BOOK))
        search = dict(_SEARCH)
    return {"filler": filler, "search": search}


def _note_search(**changes: object) -> None:
    with _BOOK_LOCK:
        for key, value in changes.items():
            if key == "last":
                _SEARCH["last"] = value
            elif key == "walk_steps_max":
                _SEARCH[key] = max(int(_SEARCH[key]), int(value))  # type: ignore[arg-type]
            else:
                _SEARCH[key] = int(_SEARCH[key]) + int(value)  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# what block to align to
# --------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class BlockSize:
    """The resolved attention block, and which source said so.

    Since 2026-09-25 there is only one source that a running brain can reach:
    `source` is always `"env"`. The field is kept -- `/health` publishes it as
    `prefix_block.source` and readers of that row, live and archived, expect
    it -- and it now says something worth saying: any value but `"env"` on a
    live `/health` means something re-promoted a fallback.
    """

    #: Tokens per cache block. What `PrefixAligner` pads to.
    tokens: int
    #: `env`. (`metrics` | `log` | `default` were the other three until
    #: 2026-09-25; nothing produces them now.)
    source: str
    #: Where exactly, in words: the URL, the file and the line, or why not.
    detail: str

    @property
    def measured(self) -> bool:
        """Did something outside this file say this, or is it a fallback?

        Always true now: the only way to get a `BlockSize` is the env pin, and
        an absent pin raises instead of returning one. Kept because
        `/health`'s shape is read by archived benches.
        """
        return self.source != "default"

    def as_dict(self) -> dict[str, object]:
        return {"tokens": self.tokens, "source": self.source, "detail": self.detail}


def _positive_int(value: object) -> int | None:
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def block_size_from_metrics(base_url: str, *, timeout: float = 2.0) -> tuple[int, str] | None:
    """Tier A's resolved block size from `GET {root}/metrics`.

    vLLM 0.28.0 publishes it as a *label* on the `vllm:cache_config_info`
    gauge, beside the KV pool size and the prefix-caching flag::

        vllm:cache_config_info{_block_size_resolved="True",block_size="1568",
        cache_dtype="fp8",enable_prefix_caching="True",...} 1.0

    **THIS IS NOT THE AUTHORITY AND IT IS NOT READ AT STARTUP ANY MORE**
    (2026-09-25). It was both until then, on the argument that it is what the
    running process resolved where the unit log is what some earlier start
    wrote. The argument is sound and the label is still wrong: this engine
    publishes `block_size="4"` while its cache demonstrably hits in
    1,600-token steps (module docstring, instrument 2). Kept as a reader --
    this is how you ask the engine what it claims -- and `resolve_block_size`
    no longer calls it.
    """
    import httpx

    url = base_url.rstrip("/").removesuffix("/v1") + "/metrics"
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(url)
        response.raise_for_status()
        body = response.text
    except Exception as exc:  # noqa: BLE001 - an engine that is down is not an error here
        _LOG.debug("prefix block: %s did not answer (%s)", url, exc)
        return None
    for line in body.splitlines():
        if not line.startswith("vllm:cache_config_info"):
            continue
        found = METRICS_BLOCK_RE.search(line)
        if found:
            return int(found.group(1)), f"{url}, vllm:cache_config_info block_size label"
    return None


#: TASK 46 ITEM 3. The two engine counters the periodic warm reads around its
#: own call, so `uncached` on the warm's row is MEASURED and not inferred from
#: `cached_tokens`. Spelled once here because two spellings of a metric name
#: are two readers with no writer, which is `row_keys.py`'s whole subject --
#: `bench/46/gx10-1/sweep.py` matches the same two names by the same prefix.
PREFIX_CACHE_QUERIES = "vllm:prefix_cache_queries_total"
PREFIX_CACHE_HITS = "vllm:prefix_cache_hits_total"

#: TASK 49 PART C. The two histograms that separate front-end time from engine
#: time with no code change on the engine side: what the engine itself measured
#: from its own accept to its own first token, and how much of that was spent
#: WAITING. Part C found `/metrics` scraped six times inside a five-second
#: stall, two of those scrapes bracketing a request's whole TTFT, and this
#: histogram fetched twice and discarded at the point of reading. Spelled once
#: here, for the same reason the two counters above are: two spellings of a
#: metric name are two readers with no writer.
TTFT_HISTOGRAM = "vllm:time_to_first_token_seconds"
QUEUE_TIME_HISTOGRAM = "vllm:request_queue_time_seconds"

#: What `metrics_totals` keeps by default. A caller wanting another series
#: passes its bare name; nothing else on the page is parsed.
DEFAULT_HISTOGRAMS = (TTFT_HISTOGRAM, QUEUE_TIME_HISTOGRAM)


@dataclasses.dataclass(frozen=True)
class HistogramTotals:
    """A Prometheus histogram's `_sum` and `_count`, as the engine published.

    Both halves or neither: a sum with no count is a number with no divisor,
    which is exactly the "reader whose key has no writer" this module refuses
    elsewhere, so `parse_metrics_totals` drops a half-series rather than
    reporting it.
    """

    sum: float
    count: float

    @property
    def mean(self) -> float | None:
        """Seconds per observation, or `None` when nothing was observed."""
        return self.sum / self.count if self.count > 0 else None

    def as_dict(self) -> dict[str, float | None]:
        return {"sum": self.sum, "count": self.count, "mean": self.mean}


@dataclasses.dataclass(frozen=True)
class MetricsTotals:
    """Everything one `/metrics` scrape was asked to keep. Never raises.

    ADDITIVE. `counters` is byte-for-byte what `prefix_cache_totals` has
    always returned -- that function is now this one's `.counters`, over the
    same single GET -- and `histograms` is the part task 49 Part C found was
    already on the wire and thrown away at the point of reading.
    """

    queries: float | None
    hits: float | None
    histograms: dict[str, HistogramTotals]

    @property
    def counters(self) -> tuple[float, float] | None:
        """`(queries_total, hits_total)`, or `None` if either is absent.

        `None` rather than a zero, because a zero is a reading and an absence
        is not -- the contract `prefix_cache_totals` has had since task 46.
        """
        if self.queries is None or self.hits is None:
            return None
        return self.queries, self.hits

    def histogram(self, name: str) -> HistogramTotals | None:
        """One retained histogram, or `None` if this body did not carry it."""
        return self.histograms.get(name)


def _metrics_url(base_url: str) -> str:
    """`{root}/metrics` -- the root app, not under `/v1`."""
    return base_url.rstrip("/").removesuffix("/v1") + "/metrics"


def _scrape_metrics(base_url: str, *, timeout: float, what: str) -> str | None:
    """The body of `GET {root}/metrics`, or `None`. Never raises.

    The ONE place this module opens that URL for counters. An engine that is
    down is not an error here.
    """
    import httpx

    url = _metrics_url(base_url)
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(url)
        response.raise_for_status()
        return response.text
    except Exception as exc:  # noqa: BLE001 - an engine that is down is not an error here
        _LOG.debug("%s: %s did not answer (%s)", what, url, exc)
        return None


def parse_metrics_totals(body: str, *,
                         histograms: tuple[str, ...] | None = None
                         ) -> MetricsTotals:
    """Parse ONE already-fetched `/metrics` body. Pure, and never raises.

    Cost: one pass over the body, one `str.rpartition` and at most one
    `str.split("{")` per non-comment line, and -- for the histogram halves --
    a `_sum`/`_count` suffix test that only runs on lines whose bare name ends
    in one of those two suffixes. The `_bucket` lines, which are the bulk of a
    histogram (24 of the 27 lines each of these two occupies on gx10-1's
    page), are rejected by that suffix test without any further work. Nothing
    outside the counters and the requested `histograms` is parsed at all.

    FAIL SOFT, and deliberately: a body that is empty, truncated, HTML, or
    simply missing the histogram yields a `MetricsTotals` with whatever it
    *did* carry and no exception. Alignment runs on the startup path, and a
    raise there is an outage.

    The name is matched EXACTLY on the metric, so `vllm:gpu_prefix_cache_*`
    cannot be read as the counters and `vllm:time_to_first_token_seconds_created`
    -- a gauge sharing the histogram's prefix -- cannot be read as its sum.
    Labelled series (`name{...} value`) are accepted.
    """
    wanted = DEFAULT_HISTOGRAMS if histograms is None else tuple(histograms)
    keep = frozenset(wanted)
    sums: dict[str, float] = {}
    counts: dict[str, float] = {}
    queries = hits = None
    for line in body.splitlines():
        if not line or line.startswith("#") or " " not in line:
            continue
        name, _, value = line.rpartition(" ")
        name = name.split("{", 1)[0].strip()
        if name in (PREFIX_CACHE_QUERIES, PREFIX_CACHE_HITS):
            try:
                number = float(value)
            except ValueError:
                continue
            if name == PREFIX_CACHE_QUERIES:
                queries = number
            else:
                hits = number
            continue
        if name.endswith("_sum"):
            base, into = name[:-4], sums
        elif name.endswith("_count"):
            base, into = name[:-6], counts
        else:
            continue
        if base not in keep:
            continue
        try:
            into[base] = float(value)
        except ValueError:
            continue
    kept = {name: HistogramTotals(sum=sums[name], count=counts[name])
            for name in wanted if name in sums and name in counts}
    return MetricsTotals(queries=queries, hits=hits, histograms=kept)


def metrics_totals(base_url: str, *, timeout: float = 2.0,
                   histograms: tuple[str, ...] | None = None
                   ) -> MetricsTotals | None:
    """One scrape of `GET {root}/metrics`, keeping counters AND histograms.

    TASK 49 PART C's fix: **keep what is already being fetched.** This costs
    exactly the HTTP request `prefix_cache_totals` was already making -- it IS
    that request, with the histogram lines no longer discarded -- so a caller
    that wants the engine's own TTFT alongside the cache counters reads both
    from one body and adds nothing to the wire.

    `None` only when the engine did not answer. A body that answered but
    carried no histogram returns a `MetricsTotals` whose `histograms` is
    empty, not `None`: the engine was reachable, and that is itself a reading.
    """
    body = _scrape_metrics(base_url, timeout=timeout, what="metrics totals")
    if body is None:
        return None
    return parse_metrics_totals(body, histograms=histograms)


def prefix_cache_totals(base_url: str, *, timeout: float = 2.0
                        ) -> tuple[float, float] | None:
    """`(queries_total, hits_total)` from `GET {root}/metrics`. Never raises.

    The same URL derivation and the same "an engine that is down is not an
    error here" contract as `block_size_from_metrics` above; this is the other
    pair of numbers on the same page.

    `None` when the engine did not answer OR when either counter is absent --
    never a zero, because a zero is a reading and an absence is not.

    The name is matched EXACTLY on the metric, not by `startswith`, so the
    per-device `vllm:gpu_prefix_cache_*` gauges some builds also publish
    cannot be read as these. Labelled series (`name{...} value`) are accepted:
    this engine publishes these two bare today, and a build that starts
    labelling them should not silently stop being measurable.

    TASK 49 PART C: unchanged in signature, return shape and every `None`
    case -- it is now `metrics_totals(...).counters` over the SAME single GET,
    so the histogram lines this used to discard are available to callers that
    want them without a second scrape, and callers that do not want them see
    no difference at all.
    """
    totals = metrics_totals(base_url, timeout=timeout)
    if totals is None:
        return None
    return totals.counters


def block_size_from_log(path: str | pathlib.Path) -> tuple[int, str] | None:
    """The **last** "Setting attention block size to N tokens" in the unit log.

    Last, not first: the file is `append:` and never rotated
    (`deploy/tier-a-vllm.service`), so it holds one such line per start of the
    engine since the box was built, and only the newest describes what is
    running now.
    """
    file = pathlib.Path(os.path.expanduser(str(path)))
    try:
        text = file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        _LOG.debug("prefix block: %s could not be read (%s)", file, exc)
        return None
    found = None
    for line in text.splitlines():
        match = LOG_BLOCK_RE.search(line)
        if match:
            found = (int(match.group(1)), line.strip())
    if found is None:
        return None
    return found[0], f"{file}, last matching line: {found[1]}"


#: The name, spelled once. The refusal below has to carry it and so does
#: every test that drives the refusal; two spellings of a required variable
#: are an operator told to set something that is not read.
PREFIX_BLOCK_ENV = "BRAIN_PREFIX_BLOCK"

#: What to set it to on gx10-1, in the refusal, so the operator does not have
#: to find this file to learn the number. See the module docstring for the two
#: instruments that establish it.
GX10_1_BLOCK_TOKENS = 1600


class BlockSizeUnset(RuntimeError):
    """`BRAIN_PREFIX_BLOCK` is absent or not a positive integer.

    A refusal to start, deliberately. Every other outcome this function could
    have -- a default, a `/metrics` label, a stale log line -- is a number the
    brain would align to and be wrong about SILENTLY, which is task 55 Part D.
    Failing loudly at startup costs one restart; aligning to the wrong block
    costs a fixed fraction of every prompt, forever, with no log line saying
    so.
    """


def resolve_block_size(
    *,
    override: object = None,
    logger: logging.Logger | None = None,
) -> BlockSize:
    """The attention block this box's engine caches in. **One source.**

    `override` is `BRAIN_PREFIX_BLOCK`'s value. A positive integer is the
    answer; anything else -- unset, empty, `"big"`, `"0"`, `"-1"` -- raises
    `BlockSizeUnset` naming the variable.

    CHANGED 2026-09-25. This used to take `metrics_url`, `log_path` and
    `timeout`, rank four sources and never raise. It now takes neither URL nor
    path, because on this engine `/metrics` reports `block_size="4"` against a
    cache that hits in 1,600-token steps and the compiled-in 1,568 is a dead
    engine's number: three of the four ranks were wrong and the ranking hid
    it. `block_size_from_metrics` and `block_size_from_log` are still exported
    for a human asking the engine what it claims.
    """
    log = logger or _LOG
    forced = _positive_int(override)
    if forced is None:
        raise BlockSizeUnset(
            f"{PREFIX_BLOCK_ENV} is not set (got {override!r}); it is REQUIRED and the "
            f"brain will not start without it. Set {PREFIX_BLOCK_ENV} to this engine's "
            f"attention block size -- {GX10_1_BLOCK_TOKENS} on gx10-1 -- in the brain's "
            f"environment file (~/.config/hexapod/brain.env; the template is "
            f"deploy/brain.env.example). There is deliberately no default and no "
            f"/metrics fallback: this engine's /metrics reports block_size=\"4\", which "
            f"is not its cache block, and a prefix padded to the wrong block is "
            f"re-prefilled on every call with nothing in the log to say so."
        )
    found = BlockSize(forced, "env", PREFIX_BLOCK_ENV)
    log.info("prefix block: %d tokens (source %s: %s)", found.tokens, found.source, found.detail)
    return found


@dataclasses.dataclass(frozen=True)
class AlignedPrefix:
    """The result of one startup alignment.

    The last three fields are OBSERVABILITY, added 2026-09-25 (task 104's
    addendum). They are computed from numbers this alignment already had --
    no extra `count_tokens` call, no branch that reads them -- and they exist
    because the log line could not distinguish a clean landing from a wasted
    block: `13412 -> 14400` and `14380 -> 16000` are the same shape of line,
    and only arithmetic against a block size the line did not carry separates
    them. They default so that an `AlignedPrefix` built by hand (a test's
    stand-in seal) stays valid.
    """

    text: str
    tokens_before: int
    tokens_after: int
    filler_words: int
    calls: int
    note: str
    #: The block this seal was padded to. On the line so a reader of one line
    #: can check its arithmetic without the config that produced it. `0` means
    #: "not recorded", which only a hand-built `AlignedPrefix` can be.
    block: int = 0
    #: How many whole blocks this seal went PAST the lowest boundary it could
    #: have reached. Zero is the only good value and the usual one.
    #:
    #: `align_filler(0)` is the empty string, so a base that is not already on
    #: a boundary cannot be moved at all without paying `ALIGN_HEAD` first, and
    #: `align` then aims at the first boundary strictly above
    #: `base + ALIGN_HEAD + 1`. **The last `ALIGN_HEAD` tokens below every
    #: boundary therefore cannot reach that boundary and pay the next one
    #: instead.** `ALIGN_HEAD` cost 34 real tokens on gx10-1's Tier A (33 since
    #: brief 384's sentence) (read
    #: three ways out of three live alignment lines with three different
    #: filler counts: 1551-1517, 1569-1535, 815-781, all 34), so at
    #: `block=1600` the trap is a 34-token window in 1,600 (2.1 %) and a base
    #: that lands in it costs +1,600 cached prefix tokens on every turn, for
    #: as long as the prompt sits there. Confirmed again 2026-09-25: all 37
    #: distinct alignment lines in a 4 MB tail of `brain.log` read 34, across
    #: filler counts from 367 to 1,552.
    skipped: int = 0
    #: How many tokens the base may still grow before the seal moves up a
    #: block: `tokens_after - tokens_before - ALIGN_HEAD - 1`, and exactly 0
    #: on the early return, which is the cliff edge and not the ideal case.
    slack: int = 0
    #: BRIEF 405: the filler cycle this seal was padded with, so a caller that
    #: re-renders the filler from a word count (`SessionHistory.region_text`'s
    #: `lines` layout) renders the same units the count was taken of.
    units: tuple[str, ...] = ALIGN_WORDS
    #: BRIEF 436: tokens the elastic span gave up so this seal could land on
    #: the lower boundary (0 when nothing was cut), and how many of its parts
    #: were dropped to do it, so the caller renders the same text.
    elastic_trimmed: int = 0
    elastic_drop: int = 0
    #: BRIEF 616: the `prompt_key` of the counter that counted `tokens_after`
    #: of `text` (`tokenizer.tier_a_counter`), "" when it carried none. A
    #: counter with the same key counts `text` as `tokens_after` exactly, so a
    #: re-count of it is answered here and not by `/tokenize`.
    counted_by: str = ""

    @property
    def padding_tokens(self) -> int:
        return self.tokens_after - self.tokens_before


class AlignmentError(RuntimeError):
    """The prefix could not be aligned. A run that says "aligned" and is not
    would be mislabelled (loadgen returns 3 here and refuses to run)."""


#: BRIEF 417: THE SEAL'S USER TURN, THE ONE EVERY BOOT RENDER CARRIES.
#:
#: This template answers `400 "No user query found in messages."` to a
#: message list with no user turn, and the engine logs a jinja2 traceback of
#: about 25 lines for each one (416: two at every brain boot, about 26 on
#: 2026-11-08), which hides a boot's real errors. The floor of a render is
#: therefore the system message plus THIS turn -- `assembly.SEALED_TAIL_TOKENS`
#: above the seal -- and it is the same dict in the prefix count
#: (`tokenizer.tier_a_counter`) and in the warm (`assembly.build`'s sealed
#: shape), so the count is of the conversation the engine renders.
SEAL_USER_TURN: dict[str, str] = {"role": "user", "content": ""}

#: What this template does NOT take as a user query: a tool result carried in
#: a user message (`<tool_response>`), which its "last user query" scan skips.
_TOOL_RESPONSE = "<tool_response>"


def seal_user_turn() -> dict[str, str]:
    """A fresh copy of `SEAL_USER_TURN`, so no caller can mutate the constant."""
    return dict(SEAL_USER_TURN)


class NoUserTurnError(RuntimeError):
    """BRIEF 417: a boot render with no user turn, refused before it was sent."""


def refuse_without_user_turn(messages: object, *, caller: str,
                             logger: logging.Logger | None = None) -> None:
    """Raise `NoUserTurnError`, after ONE WARNING naming `caller`, unless
    `messages` carries a user turn this template counts as a query.

    The refusal is in the brain and the render is never sent: the engine
    would answer 400 and log the traceback brief 417 exists to remove.
    """
    for message in messages if isinstance(messages, list | tuple) else ():
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str) and content.lstrip().startswith(_TOOL_RESPONSE):
            continue
        return
    count = len(messages) if isinstance(messages, list | tuple) else 0
    (logger or _LOG).warning(
        "render refused: %s would send %d message(s) with no user turn, which "
        "this chat template answers 400 \"No user query found\" with a jinja2 "
        "traceback in the engine log; not sent", caller, count)
    raise NoUserTurnError(f"{caller}: no user turn in the render")


class StaleAlignmentError(AlignmentError):
    """An `AlignedPrefix` whose recorded size is not what its text counts NOW.

    Task 70 Part A.3. `AlignedPrefix.tokens_after` is a measurement of
    `AlignedPrefix.text` taken by one counter at one instant, and a counter
    carries the rendered tool specs (`Brain.prefix_token_counter`), so the
    SAME text counts differently once a family arrives or leaves. Anything
    that stacks on top of the prefix -- the history region -- subtracts that
    recorded size from its own count to get its size, so a subtraction across
    two tool sets records a region larger than it is and pads it to a boundary
    the engine never sees: 1,453 tokens re-prefilled on every request of a
    warm family, for two days, at about 677 ms a turn (the boot log of
    2026-09-22, `docs/tasks/70-tail-and-floor.md`).

    Raised rather than papered over, because the seal's own bytes are the
    durable half: a region sealed against a base that has moved keeps those
    bytes for ever, while a refusal costs one reseal that the next signal --
    or `realign_and_rewarm`'s own re-seal -- takes again against a base that
    is real.
    """


class PrefixAligner:
    """Pads a stable prefix until `count_tokens` reports a multiple of `block`.

    `count_tokens` is injected: `tokenizer.tier_a_counter()` in the process,
    a word-budget stub in the tests.
    """

    def __init__(self, count_tokens: TokenCounter, *, block: int = BLOCK_TOKENS,
                 max_iters: int = MAX_ALIGN_ITERS, logger: logging.Logger | None = None) -> None:
        self.count_tokens = count_tokens
        self.block = block
        self.max_iters = max_iters
        self.log = logger or _LOG

    def align(self, prefix: str, *, minimum: int = 0,
              elastic: ElasticSpan | None = None) -> AlignedPrefix:
        """Pad `prefix` to a multiple of `block`, of at least `minimum` tokens.

        `minimum` is task 13 Part E's addition and defaults to the behaviour
        every earlier caller has: the next multiple at or above the prefix's
        own count. The history region needs more than that. It re-seals when
        its padding is nearly spent -- which is to say when its text is a few
        dozen tokens short of a block boundary -- so "the next multiple" would
        hand it a seal with no slack that re-sealed again on the following
        turn. `SessionHistory.seal` passes the boundary one whole block above
        the region's current capacity, and gets a block of padding to spend.

        BRIEF 436: `elastic` is the stable prefix's one elastic span, with
        `elastic.render(0) == prefix`. When the first pass skips a block that
        is not structural, the span is cut by the warning's trim plus
        `ALIGN_SLACK` (within its budget) and the prefix aligned ONCE more, so
        the seal lands on the lower boundary; the WARNING is left for the skip
        the span cannot absorb, and says so.
        """
        first, line, trim, structural, head = self._search(prefix, minimum)
        result, reason = first, ""
        if elastic is not None and first.skipped > 0 and not structural:
            result, reason = self._absorb(first, trim, head, minimum, elastic)
        if elastic is not None:
            line += f", elastic_trimmed {result.elastic_trimmed}"
            if result is not first:
                line = (f"{result.note}, elastic_trimmed {result.elastic_trimmed} "
                        f"(first pass {first.tokens_before} -> {first.tokens_after} skipped "
                        f"{first.skipped}; {result.elastic_drop} part(s) of the elastic span"
                        f"{' in ' + elastic.name if elastic.name else ''} dropped)")
        self.log.info("prefix alignment: %s", line)
        if result.skipped > 0 and not structural:
            self._warn_skipped(result, trim, head, reason or (
                "" if elastic is None else "the elastic span cannot absorb it"))
        key = getattr(self.count_tokens, "prompt_key", "")
        if isinstance(key, str) and key:
            result = dataclasses.replace(result, counted_by=key)
        return result

    def _absorb(self, first: AlignedPrefix, trim: int, head: int, minimum: int,
                elastic: ElasticSpan) -> tuple[AlignedPrefix, str]:
        """BRIEF 436: cut the elastic span by `trim + ALIGN_SLACK` and re-align
        once. Returns the first pass and why, when the span cannot do it."""
        c0, need = first.tokens_before, trim + ALIGN_SLACK
        budget = head + ALIGN_SLACK
        if elastic.parts <= 0:
            return first, "the elastic span cannot absorb it (it has no droppable part)"

        def cut(k: int) -> int:
            return c0 - self.count_tokens(elastic.render(k))

        most = cut(elastic.parts)
        if most < need:
            return first, (f"the elastic span cannot absorb it (it sheds at most {most} "
                           f"of the {need} token(s) needed)")
        lo, hi = 1, elastic.parts           # the fewest parts whose cut reaches `need`
        while lo < hi:
            mid = (lo + hi) // 2
            if cut(mid) >= need:
                hi = mid
            else:
                lo = mid + 1
        trimmed = cut(lo)
        if trimmed > budget:
            return first, (f"the elastic span cannot absorb it (its smallest cut that "
                           f"reaches {need} is {trimmed}, over its {budget}-token budget)")
        second, _line, _trim, _structural, _head = self._search(elastic.render(lo), minimum)
        if second.skipped > 0:
            return first, (f"the elastic span cannot absorb it (cut by {trimmed}, the "
                           f"re-align still skipped {second.skipped})")
        return dataclasses.replace(second, elastic_trimmed=trimmed, elastic_drop=lo), ""

    def _warn_skipped(self, out: AlignedPrefix, trim: int, head: int, reason: str) -> None:
        # The whole point of the 2026-09-25 patch. `trim` is the actionable
        # number: cut that many tokens from the stable prefix and the base falls
        # to `reachable - head - 1`, the largest base that still seals at
        # `reachable`. `head` is `ALIGN_HEAD` plus the filler's measured
        # closing (436: without it the live TRIM 26 was one short).
        c0, n, count = out.tokens_before, out.block, out.tokens_after
        reachable = count - out.skipped * n
        self.log.warning(
            "prefix alignment SKIPPED %d whole %d-token block(s): the base counts "
            "%d, only %d token(s) under the %d boundary, and ALIGN_HEAD costs %d "
            "tokens before the first filler word can be added, so the seal had to "
            "go to %d instead. TRIM %d token(s) from the stable prefix to seal at "
            "%d and stop paying %d cached prefix tokens on every turn.%s",
            out.skipped, n, c0, reachable - c0, reachable, head, count,
            trim, reachable, count - reachable, f" ({reason})" if reason else "")

    def _search(self, prefix: str, minimum: int
                ) -> tuple[AlignedPrefix, str, int, bool, int]:
        """One alignment, NOT logged: the seal, its INFO line (after
        "prefix alignment: "), the trim a skip names, whether a skip is
        structural, and the header's measured cost."""
        n, c0 = self.block, self.count_tokens(prefix)
        floor_tokens = n * math.ceil(max(0, minimum) / n)
        if c0 % n == 0 and c0 >= floor_tokens:
            # ZERO SLACK, AND THE LINE SAYS SO. This branch used to log
            # "already a multiple; no filler added", which reads like the ideal
            # case and is the cliff edge: the seal is the base itself, so ONE
            # more token of prompt puts the base one above a boundary, and the
            # next seal pays `ALIGN_HEAD` and a whole block for it. The
            # overhead is deliberately NOT measured here -- that would be a
            # second `count_tokens` call, which on the box is an HTTP POST to
            # the engine, and this branch's whole contract is that it costs one.
            note = (f"already a multiple of {n}; no filler added, block {n}, "
                    f"skipped 0, SLACK 0 -- one more token of prompt costs a "
                    f"whole {n}-token block")
            _note_search(aligns=1, already_aligned=1)
            return (AlignedPrefix(prefix, c0, c0, 0, 1, note, block=n, skipped=0, slack=0),
                    f"{c0} tokens, {note}", 0, False, 0)
        # BRIEF 405: A SEARCH THAT ENDS. The estimate steps aim at the
        # boundary using the filler's MARGINAL cost -- the slope between the
        # last two filler counts, or, before there are two, the first count
        # less the base AND the header -- never `(count - base) / words`,
        # which carried the 33-token header and read 35 tokens a word at one
        # word under Gemma's 32-token block. Once an estimate would move one
        # unit or less, or the estimates are spent, the search WALKS: one
        # unit a count, which on a filler measured to cost one token a unit
        # (`filler_for`) reaches every count, bounded by the block. A count
        # past its boundary settles on the next multiple and never reverses.
        #
        # The first estimate subtracts what `ALIGN_HEAD` itself costs. Without
        # that, a prefix needing `k` tokens of padding gets `k` filler *words*
        # plus a ~30-token header, lands `k + 30` tokens above `c0`, misses the
        # multiple from above and is pushed to the *next* one -- a whole wasted
        # block. That is invisible when the prefix is aligned once
        # at startup and it pays for itself in cache either way, but task 11
        # Part D aligns twice (the bootstrap files, then the prelude on its own
        # boundary) and the wasted block would land between them, so the daily
        # prelude rebuild would re-warm two blocks instead of one.
        filler = filler_for(self.count_tokens, self.log)
        units = filler.units
        measured = filler.source not in ("unmeasured", "unproven")
        per_word = 1.0 if measured else 1.0 / WORDS_PER_TOKEN
        overhead = max(0, self.count_tokens(prefix + ALIGN_HEAD) - c0)
        fixed = overhead + filler.closing
        first = max(n * math.ceil((c0 + fixed + 1) / n), floor_tokens)
        need = max(1, first - (c0 + fixed))
        words = max(1, int(round(need / per_word)))
        estimate_budget = min(ALIGN_ESTIMATE_ITERS, self.max_iters)
        walk_budget = max(0, min(n, ALIGN_WALK_MAX, self.max_iters - estimate_budget))
        text, count, used = prefix, c0, 0
        estimates = walks = retargets = 0
        walking = False
        previous: tuple[int, int] | None = None
        target = first
        while True:
            used += 1
            text = prefix + align_filler(words, units)
            count = self.count_tokens(text)
            if count % n == 0 and count >= floor_tokens:
                break
            if previous is not None and words != previous[0]:
                slope = (count - previous[1]) / float(words - previous[0])
            else:
                slope = (count - c0 - fixed) / float(words)
            if slope > 0:
                per_word = min(4.0, max(0.5, slope))
            if count > target:
                retargets += 1
            target = max(n * math.ceil(count / n), floor_tokens)
            step = int(round((target - count) / per_word))
            if not walking and (step <= 1 or estimates >= estimate_budget):
                walking = True
            if walking:
                if walks >= walk_budget:
                    break
                walks += 1
                step = 1
            else:
                estimates += 1
            previous = (words, count)
            words = max(1, words + step)
        if count % n != 0 or count < floor_tokens:
            _note_search(aligns=1, failures=1, retargets=retargets, walk_steps=walks,
                         walk_steps_max=walks,
                         last={"base": c0, "count": count, "counts": used + 2,
                               "estimates": estimates, "walks": walks, "landed": False})
            raise AlignmentError(
                f"{used} token counts did not reach a multiple of {n} "
                f"at or above {floor_tokens} (started at {c0}, last count {count}; "
                f"{estimates} estimate step(s) of {estimate_budget}, {walks} walk step(s) "
                f"of {walk_budget}, filler {filler.source})")
        _note_search(aligns=1, landed=1, landed_by_walk=1 if walks else 0,
                     retargets=retargets, walk_steps=walks, walk_steps_max=walks,
                     last={"base": c0, "count": count, "counts": used + 2,
                           "estimates": estimates, "walks": walks, "landed": True})
        # -- OBSERVABILITY ONLY, below this line -----------------------------
        # Nothing here feeds a decision: `text`, `count` and `words` are
        # already fixed, and every quantity is arithmetic on numbers this call
        # already had. `reachable` is the LOWEST boundary this call could have
        # sealed at -- the next multiple at or above the base, or the caller's
        # own floor when that is higher. The floor matters: `SessionHistory`
        # seals with `minimum=base + want * block` (`history.py:1827`), so a
        # seal a whole block above the base is that caller getting what it
        # asked for and must not read as a skipped boundary.
        reachable = max(n * math.ceil(c0 / n), floor_tokens)
        skipped = (count - reachable) // n
        slack = max(0, count - c0 - overhead - 1)
        note = (f"{c0} -> {count} tokens, {words} filler words, "
                f"{used + 1} token counts, block {n}, skipped {skipped}, slack {slack}")
        if walks:
            # 405: the walk is the search's last resort inside one block; the
            # line says when it ran, so a tokenizer that needs it is visible.
            note += f", walked {walks} unit(s) after {estimates} estimate step(s)"
        #: 395 stage (ii): A SKIP THE HEADER ALONE FORCES IS NOT A TRIM TO
        #: MAKE. Invariant 14's warning is for `block > ALIGN_HEAD`, where a
        #: base inside the header's window below a boundary pays one whole
        #: block it could have avoided by trimming (34 tokens in 1,600 on the
        #: Qwen engine). When the header costs a block or more -- Gemma 4's
        #: 32-token block against a ~33-token header -- EVERY base not already
        #: on a boundary skips, the trim it names cannot exist in general, and
        #: the cost is under two blocks of 32 tokens. Under per_turn that is
        #: every seal, so the WARNING would be every turn and would swamp the
        #: restart step's first-minute WARNING count. Logged at INFO, with the
        #: same numbers, and named as structural.
        structural = overhead + 1 >= n
        if structural and skipped > 0:
            note += f" (structural: ALIGN_HEAD {overhead} >= block {n} - 1)"
        # BRIEF 436: the trim counts the filler's closing too -- the search's
        # `fixed` does -- or the cut it names lands one token short.
        trim = c0 + fixed + 1 - reachable if skipped > 0 and not structural else 0
        aligned = AlignedPrefix(text, c0, count, words, used + 1, note,
                                block=n, skipped=skipped, slack=slack, units=units)
        return aligned, note, trim, structural, fixed
