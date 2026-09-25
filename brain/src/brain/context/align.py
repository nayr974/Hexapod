"""Padding the stable prefix to a whole attention block.

REWRITE-PLAN 6.1: "The hybrid model caches in 1,600-token blocks, so the
stable prefix must end on a block boundary and the volatile tail must be as
short as the rules allow." Task 03 measured the lever: 13,630 -> 14,400
tokens of prefix moved `cached_tokens` p50 from 11,200 to 12,800
(`docs/results/03-layout-and-prefix-levers.md`, Part B).

**The 1,600 in that sentence is not this engine's block.** Tasks 10 and 11
measured every `cached_tokens` Tier A reports to be a multiple of **1,568**
(`docs/results/11-brain-slice-2.md`, D.2 "the engine's cache block is 1,568,
not 1,600"), and the engine says so itself at startup:

    INFO 09-06 05:54:21 [interface.py:911] Setting attention block size to
    1568 tokens to ensure that attention page size is >= mamba page size.

A prefix padded to 1,600 therefore does *not* end on an engine block, and
task 11 Part D's "a prelude change costs exactly one block" proof did not move
`cached_tokens` by exactly one block. So the target is no longer a constant:
`resolve_block_size` asks the engine, in this order --

1. `BRAIN_PREFIX_BLOCK`, if it is set (an operator override, and the only way
   to pin the value when the engine cannot be asked);
2. Tier A's own `/metrics`, which publishes the resolved value as the
   `block_size` label of `vllm:cache_config_info` (vLLM 0.28.0). This is the
   authority: it is what the running engine resolved, not what some earlier
   start of it logged;
3. the unit log (`BRAIN_TIER_A_LOG`), last "Setting attention block size to N
   tokens" line in it, for a box where the engine is down at brain start;
4. `DEFAULT_BLOCK_TOKENS` = 1,568, the measured value on gx10-1, with a
   WARNING -- because a guessed block boundary is a silently uncached prefix.

The source is logged at startup and reported on `/health` (`prefix_block`), so
"which of the four was it" is never a guess.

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

from .blocks import WORDS_PER_TOKEN, TokenCounter

#: What gx10-1's Tier A resolved on 2026-09-06, measured three ways: the
#: engine's own startup line, the `block_size` label on `/metrics`, and every
#: `cached_tokens` in `bench/08/live/20260906T121112Z/prelude-cache.txt` being
#: a multiple of it. The fallback, never the first choice.
DEFAULT_BLOCK_TOKENS = 1568
#: The module-level default for `PrefixAligner` and `ContextAssembler`, so a
#: test or a tier-less start still pads to something the engine would use.
#: The process resolves it per box (`resolve_block_size`).
BLOCK_TOKENS = DEFAULT_BLOCK_TOKENS
MAX_ALIGN_ITERS = 10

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

ALIGN_HEAD = ("\n\n## Block alignment filler\n\n(Padding only, so the stable prefix above ends "
              "on a whole attention block. It carries no instruction and no content; ignore it.)\n")

# Short, common words, one BPE token each, so the count moves in steps of one
# and an exact multiple is reachable. Taken from bench/03/loadgen.py's
# ALIGN_WORDS; the order here is a fixed cycle rather than that script's
# seeded draw, which is deterministic on any machine without carrying an RNG.
ALIGN_WORDS = (
    "the of and to in a is it that for on with as at by from or an be this are was not but they "
    "will can has had one all you we she its their there when what which who how why then than "
    "into over about after before under while some more most other such only own same few both each"
).split()


def align_filler(words: int) -> str:
    """`words` filler words under a labelled header. Deterministic: identical
    text for the same count on every run, process and machine, and
    ``align_filler(w)`` is a prefix of ``align_filler(w + 1)``."""
    if words <= 0:
        return ""
    return ALIGN_HEAD + " ".join(ALIGN_WORDS[i % len(ALIGN_WORDS)] for i in range(words)) + "\n"


# --------------------------------------------------------------------------
# what block to align to
# --------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class BlockSize:
    """The resolved attention block, and which of the four sources said so."""

    #: Tokens per cache block. What `PrefixAligner` pads to.
    tokens: int
    #: `env` | `metrics` | `log` | `default`.
    source: str
    #: Where exactly, in words: the URL, the file and the line, or why not.
    detail: str

    @property
    def measured(self) -> bool:
        """Did the engine say this, or is it the compiled-in fallback?"""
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

    This is the authority when the engine is up: it is what the process
    serving this brain's turns actually resolved, where the unit log is
    whatever the last start of it wrote.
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


def resolve_block_size(
    *,
    override: object = None,
    metrics_url: str | None = None,
    log_path: str | pathlib.Path | None = DEFAULT_TIER_A_LOG,
    timeout: float = 2.0,
    logger: logging.Logger | None = None,
) -> BlockSize:
    """The attention block this box's Tier A caches in, and where it came from.

    Never raises and never blocks longer than `timeout`: a brain that cannot
    reach its engine still starts, on the measured default, with a WARNING
    that says the padding is a guess.
    """
    log = logger or _LOG
    forced = _positive_int(override)
    if forced is not None:
        found = BlockSize(forced, "env", "BRAIN_PREFIX_BLOCK")
    else:
        pair = block_size_from_metrics(metrics_url, timeout=timeout) if metrics_url else None
        source = "metrics"
        if pair is None and log_path:
            pair = block_size_from_log(log_path)
            source = "log"
        if pair is None:
            detail = (
                f"neither {metrics_url or 'no tier A url'}/metrics nor "
                f"{log_path or 'no log path'} named a block size"
            )
            log.warning(
                "prefix block: falling back to the measured default of %d tokens (%s); "
                "set BRAIN_PREFIX_BLOCK if this box's engine uses another",
                DEFAULT_BLOCK_TOKENS, detail,
            )
            return BlockSize(DEFAULT_BLOCK_TOKENS, "default", detail)
        found = BlockSize(pair[0], source, pair[1])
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
    #: instead.** `ALIGN_HEAD` costs 34 real tokens on gx10-1's Tier A (read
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

    @property
    def padding_tokens(self) -> int:
        return self.tokens_after - self.tokens_before


class AlignmentError(RuntimeError):
    """The prefix could not be aligned. A run that says "aligned" and is not
    would be mislabelled (loadgen returns 3 here and refuses to run)."""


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

    def align(self, prefix: str, *, minimum: int = 0) -> AlignedPrefix:
        """Pad `prefix` to a multiple of `block`, of at least `minimum` tokens.

        `minimum` is task 13 Part E's addition and defaults to the behaviour
        every earlier caller has: the next multiple at or above the prefix's
        own count. The history region needs more than that. It re-seals when
        its padding is nearly spent -- which is to say when its text is a few
        dozen tokens short of a block boundary -- so "the next multiple" would
        hand it a seal with no slack that re-sealed again on the following
        turn. `SessionHistory.seal` passes the boundary one whole block above
        the region's current capacity, and gets a block of padding to spend.
        """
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
            self.log.info("prefix alignment: %d tokens, %s", c0, note)
            return AlignedPrefix(prefix, c0, c0, 0, 1, note, block=n, skipped=0, slack=0)
        # One filler word is one token, so this converges in a couple of
        # calls; the ratio is re-measured each time anyway, and an overshoot
        # simply moves the target to the next multiple.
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
        per_word = 1.0 / WORDS_PER_TOKEN
        overhead = max(0, self.count_tokens(prefix + ALIGN_HEAD) - c0)
        first = max(n * math.ceil((c0 + overhead + 1) / n), floor_tokens)
        need = max(1, first - (c0 + overhead))
        words = max(1, int(round(need * WORDS_PER_TOKEN)))
        text, count, used = prefix, c0, 0
        while used < self.max_iters:
            used += 1
            text = prefix + align_filler(words)
            count = self.count_tokens(text)
            if count % n == 0 and count >= floor_tokens:
                break
            if count > c0:
                per_word = max(0.25, (count - c0) / float(words))
            target = max(n * (c0 // n + 1), n * math.ceil(count / n), floor_tokens)
            step = int(round((target - count) / per_word))
            words = max(1, words + (step if step else (1 if target > count else -1)))
        if count % n != 0 or count < floor_tokens:
            raise AlignmentError(
                f"{self.max_iters} token counts did not reach a multiple of {n} "
                f"at or above {floor_tokens} (started at {c0}, last count {count})")
        # -- OBSERVABILITY ONLY, below this line -----------------------------
        # Nothing here feeds a decision: `text`, `count` and `words` are
        # already fixed, and every quantity is arithmetic on numbers this call
        # already had. `reachable` is the LOWEST boundary this call could have
        # sealed at -- the next multiple at or above the base, or the caller's
        # own floor when that is higher. The floor matters: `SessionHistory`
        # seals with `minimum=base + want * block` (`history.py:1810`), so a
        # seal a whole block above the base is that caller getting what it
        # asked for and must not read as a skipped boundary.
        reachable = max(n * math.ceil(c0 / n), floor_tokens)
        skipped = (count - reachable) // n
        slack = max(0, count - c0 - overhead - 1)
        note = (f"{c0} -> {count} tokens, {words} filler words, "
                f"{used + 1} token counts, block {n}, skipped {skipped}, slack {slack}")
        self.log.info("prefix alignment: %s", note)
        if skipped > 0:
            # The whole point of the patch. `trim` is the actionable number:
            # cut that many tokens from the stable prefix and the base falls to
            # `reachable - overhead - 1`, which is the largest base that still
            # seals at `reachable`.
            trim = c0 + overhead + 1 - reachable
            self.log.warning(
                "prefix alignment SKIPPED %d whole %d-token block(s): the base counts "
                "%d, only %d token(s) under the %d boundary, and ALIGN_HEAD costs %d "
                "tokens before the first filler word can be added, so the seal had to "
                "go to %d instead. TRIM %d token(s) from the stable prefix to seal at "
                "%d and stop paying %d cached prefix tokens on every turn.",
                skipped, n, c0, reachable - c0, reachable, overhead, count,
                trim, reachable, count - reachable)
        return AlignedPrefix(text, c0, count, words, used + 1, note,
                             block=n, skipped=skipped, slack=slack)
